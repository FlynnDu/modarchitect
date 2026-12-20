# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 00:39
# @Author  : Codex
# @File    : test_collection_safety_api.py
"""经真实任务回执验收补录、并发封存和研究隔离，不替换质量或持久化逻辑。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import os
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.exc import DBAPIError

from modarchitect.input_sources.service import execute_acquisition
from modarchitect.persistence.source_store import dispatch
from modarchitect.persistence.dataset_store import datasets as stored_datasets
from modarchitect.contracts.identifiers import identity_sha256
from test_collection_tasks_api import _approved_for_test, _study, maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_input_acquisition import weather_response
from test_research_runtime import profiles_file
from manual_dispatch_fixtures import materialize_study
from test_study_collection_loop import _application, _submit_model


def model_events(client, study, end):
    """在实例日期范围内逐页读取任务，不将夹具固定的长窗口越界请求混入验收。"""
    materialize_study(client, study.rsplit("/", 1)[-1])
    rows, offset = [], 0
    while offset is not None:
        response = client.get(study + "/collection-calendar", headers=AUTH, params={
            "start_date": "2025-04-01", "end_date": end, "limit": 3, "offset": offset})
        assert response.status_code == 200, response.text
        page = response.json()
        rows.extend(row for row in page["items"] if row["rule"]["use"] == "model")
        offset = page["next_offset"]
    return rows


def test_concurrent_freezing_and_late_receipts_preserve_dataset_identity(maize, monkeypatch, tmp_path):
    """同内容并发构建唯一；未提交任务不能消失；补录新快照不改旧内容和归属。"""
    _approved_for_test(monkeypatch)
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-04-10", component_revision=2)
    maize.post(study + "/collection-application", headers=AUTH,
               json={**_application(maize, study), "auto_train": False}).raise_for_status()
    rows = model_events(maize, study, "2025-04-10")
    assert len(rows) == 8
    early = [row for row in rows if row["business_date"] <= "2025-04-04"]
    for row in early:
        _submit_model(maize, study, row).raise_for_status()
    with monkeypatch.context() as clock:
        clock.setattr("modarchitect.study_loop.now", lambda: datetime(2025, 4, 1, 12, tzinfo=timezone.utc))
        readiness = maize.get(study + "/training-readiness", headers=AUTH).raise_for_status().json()
        assert readiness["status"] == "collecting_data"
        assert maize.get(study + "/training-readiness", headers=AUTH,
                         params={"through_date": "2025-04-01"}).status_code == 422
        clock.setattr("modarchitect.study_loop.now", lambda: datetime(2025, 4, 4, 16, tzinfo=timezone.utc))
        readiness = maize.get(study + "/training-readiness", headers=AUTH).raise_for_status().json()
        assert readiness["status"] == "insufficient_data" and readiness["through_date"] == "2025-04-04"
        assert maize.get(study + "/training-readiness", headers=AUTH,
                         params={"through_date": "2025-04-05"}).status_code == 422
    datasets = study + "/datasets"
    body = {"use_collection_tasks": True, "through_date": "2025-04-04"}

    def freeze(_):
        """通过公开API同时请求同一组已验收资料。"""
        return maize.post(datasets, headers=AUTH, json=body).raise_for_status().json()["dataset_snapshot_id"]

    with ThreadPoolExecutor(max_workers=3) as executor:
        identities = list(executor.map(freeze, range(3)))
    assert len(set(identities)) == 1
    old_path = datasets + "/" + identities[0]
    old = maize.get(old_path, headers=AUTH).raise_for_status().json()
    assert len(old["observations"]["rows"]) == 4
    assert len(old["collection_submission_ids"]) == 4
    assert maize.post(datasets, headers=AUTH, json={"use_collection_tasks": True}).status_code == 422
    for cutoff in ("2025-03-31", "2025-04-11"):
        assert maize.post(datasets, headers=AUTH, json={**body, "through_date": cutoff}).status_code == 422
    for row in rows:
        if row not in early:
            _submit_model(maize, study, row).raise_for_status()
    new_id = maize.post(datasets, headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()["dataset_snapshot_id"]
    new = maize.get(datasets + "/" + new_id, headers=AUTH).raise_for_status().json()
    assert new_id != identities[0] and new["sha256"] != old["sha256"]
    assert len(new["observations"]["rows"]) == len(new["collection_submission_ids"]) == 8
    assert maize.get(old_path, headers=AUTH).raise_for_status().json() == old
    assert freeze(None) == identities[0]
    other = _study(maize, ["lai"], ["agb_kg_ha"], revised=True)
    assert maize.get(other + "/datasets/" + identities[0], headers=AUTH).status_code == 404
    for actor in ("other-company", "colleague"):
        assert maize.get(old_path, headers={**AUTH, "X-Enterprise-Delegation": actor}).status_code == 404
    run = maize.post(other + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                     json={"dataset_snapshot_id": identities[0], "operation": "train"})
    assert run.status_code == 409, run.text


def test_irrelevant_source_is_authorized_before_dataset_selection(maize, monkeypatch):
    """别的研究的报告来源即使不会进入模型，也不得通过筛选绕过归属校验。"""
    _approved_for_test(monkeypatch)
    monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-04-01")
    maize.post(study + "/collection-application", headers=AUTH,
               json={**_application(maize, study), "auto_train": False}).raise_for_status()
    for row in model_events(maize, study, "2025-04-01"):
        _submit_model(maize, study, row).raise_for_status()
    peer = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, weather_report=True)
    obj = maize.get(peer, headers=AUTH).raise_for_status().json()["objects"][0]
    acquired = maize.post(peer + "/input-acquisitions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                          json={"object": obj, "start_date": "2025-04-01", "end_date": "2025-04-03"}).raise_for_status().json()
    identity = UUID(acquired["acquisition_id"])
    sources = maize.app.state.research_runtime.sources
    with sources.store.engine.connect() as connection:
        token = connection.execute(select(dispatch.c.dispatch_token).where(dispatch.c.acquisition_id == identity)).scalar_one()
    claim = sources.claim(identity, token)

    def provider(request):
        """仅模拟外部天气HTTP，真实适配器和封存流程不变。"""
        assert request.url.host == "archive-api.open-meteo.com"
        return httpx.Response(200, json=weather_response(date(2025, 4, 1), date(2025, 4, 3)))

    snapshots = execute_acquisition(claim["input"], lambda: None, transport=httpx.MockTransport(provider))
    [snapshot_id] = sources.complete(identity, UUID(claim["attempt_id"]), {"snapshots": snapshots}, None)["snapshot_ids"]
    body = {"use_collection_tasks": True, "source_snapshot_ids": [snapshot_id]}
    response = maize.post(study + "/datasets", headers=AUTH, json=body)
    assert response.status_code == 404, response.text
    # 失败后移除越权引用可以正常构表；拒绝不能损伤合法回执。
    result = maize.post(study + "/datasets", headers=AUTH,
                        json={"use_collection_tasks": True}).raise_for_status().json()
    saved = maize.get(study + "/datasets/" + result["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    assert len(saved["observations"]["rows"]) == 2 and saved["source_snapshot_ids"] == []


def test_stored_dataset_corruption_blocks_read_and_training(maize, monkeypatch):
    """只在一次性验收库模拟存储损坏，读取与训练均核验摘要且修复前不准使用。"""
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-04-01")
    maize.post(study + "/collection-application", headers=AUTH,
               json={**_application(maize, study), "auto_train": False}).raise_for_status()
    for row in model_events(maize, study, "2025-04-01"):
        _submit_model(maize, study, row).raise_for_status()
    identity = UUID(maize.post(study + "/datasets", headers=AUTH,
                               json={"use_collection_tasks": True}).raise_for_status().json()["dataset_snapshot_id"])
    path = study + "/datasets/" + str(identity)
    before = maize.get(path, headers=AUTH).raise_for_status().json()
    # 管理员仅用于制造损坏；正常构建、读取、运行仍使用低权限API身份。
    engine = create_engine(os.environ["MODARCHITECT_TEST_FORM_DATABASE_URL"], hide_parameters=True)
    try:
        with engine.connect() as connection:
            original = dict(connection.execute(select(stored_datasets).where(stored_datasets.c.dataset_id == identity)).mappings().one())
        # 清洗矩阵独立存储，损坏留在快照中的回执引用，生成列由数据库重算。
        original.pop("training_scope_id")
        assert original["material_id"] and original["content_json"]["collection_submission_ids"]
        altered = {**original["content_json"], "collection_submission_ids": []}
        with pytest.raises(DBAPIError, match="Frozen research evidence cannot be changed"):
            with engine.begin() as connection:
                connection.execute(update(stored_datasets).where(stored_datasets.c.dataset_id == identity).values(content_json=altered))
        # 原行不可更新；仅在隔离库模拟损坏的新增备份记录，正常API仍须拒绝使用。
        corrupt_id = uuid4()
        with engine.begin() as connection:
            connection.execute(insert(stored_datasets).values({**original, "dataset_id": corrupt_id,
                "content_json": altered, "content_sha256": identity_sha256({"invalid_backup": str(corrupt_id)})}))
        assert maize.get(study + "/datasets/" + str(corrupt_id), headers=AUTH).status_code == 409
        response = maize.post(study + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                              json={"dataset_snapshot_id": str(corrupt_id), "operation": "train"})
        assert response.status_code == 409 and "checksum" in response.json()["detail"]
    finally:
        engine.dispose()
    assert maize.get(path, headers=AUTH).raise_for_status().json() == before
