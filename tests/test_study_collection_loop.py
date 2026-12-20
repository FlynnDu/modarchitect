# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:24
# @Author  : Codex
# @File    : test_study_collection_loop.py
"""应用日历、完整录入、截止日构表和首轮训练的正反例。"""

from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from uuid import uuid4
import json
import os
from pathlib import Path

import httpx
import pytest

from modarchitect.crop_growth_stages import CropGrowthStages, CropObservationStage
from modarchitect.input_sources.service import execute_acquisition
from modarchitect.persistence.source_store import dispatch
from sqlalchemy import select
from test_collection_tasks_api import _actual_values, _approved_for_test, _study, maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_research_runtime import WORKER, ScientificRunner, calculate_next, profiles_file
from test_input_acquisition import weather_response
from manual_dispatch_fixtures import materialize_study


def _record_exchange(method, path, request, response):
    """仅显式验收目录记录无凭据协议，普通pytest不写交付文件。"""
    directory = os.getenv("MODARCHITECT_ACCEPTANCE_REPORT_DIR")
    if not directory:
        return
    destination = Path(directory) / "calendar-extra-exchanges.json"
    captured = json.loads(destination.read_bytes()) if destination.exists() else {"exchanges": []}
    captured["exchanges"].append({"method": method, "path": path, "request": request,
                                  "status": response.status_code, "response": response.json()})
    destination.write_text(json.dumps(captured, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _application(client, study):
    """按平台返回的实际绑定合同构造企业应用请求。"""
    required = client.get(study + "/collection-application/requirements", headers=AUTH).raise_for_status().json()
    bindings = []
    for rule in required["manual_rules"]:
        for entry in required["objects"]:
            obj = entry["object"]
            points = [None] if rule["unit_kind"] == "field_season" else [
                p["point_ref"] for p in required["sampling_points"] if p["object"] == obj]
            for point in points:
                bindings.append({"rule_code": rule["rule_code"], "field_ref": obj["field_ref"], "point_ref": point,
                                 "variety_no": "maize-demo", "collector_ref": "collector-01",
                                 **({"sample_refs": [point]} if rule["unit_kind"] == "quadrat" else {})})
    return {"bindings": bindings}


def _calendar(client, study):
    """先显式推进后台步骤，再逐页GET核对完整日历；GET本身不驱动物化。"""
    from manual_dispatch_fixtures import materialize_study

    materialize_study(client, study.rsplit("/", 1)[-1])
    rows, offset = [], 0
    while offset is not None:
        result = client.get(study + "/collection-calendar", headers=AUTH, params={
            "start_date": "2025-04-01", "end_date": "2025-05-01", "offset": offset, "limit": 7,
        }).raise_for_status().json()
        rows.extend(result["items"])
        offset = result["next_offset"]
    return rows


def _submit_model(client, study, row, *, incomplete=False):
    """本轮只替换真实田间数据边界，完整字段及提交校验仍由平台执行。"""
    day = row["business_date"]
    index = int(day[-2:])
    fields = {}
    for item in row["rule"]["indicators"]:
        fields[item["field_code"]] = (1.0 + index / 20 if item["variable"]["unit"] == "m2_m2" else 800 + index * 12,
                                      item["variable"]["unit"])
    if incomplete:
        fields.pop(next(iter(fields)))
    payload = _actual_values(**fields)
    payload.update(object=row["object"], point_ref=row.get("point_ref"), variety_no=row["variety_no"])
    payload["observations"][0].update(record_ref=str(uuid4()), observed_at=day + "T10:00:00+08:00")
    return client.post(study + "/collection-tasks/" + row["task_id"] + "/submission", json=payload,
                       headers={**AUTH, "Idempotency-Key": str(uuid4())})


@pytest.mark.parametrize("ingestion", ["json", "excel"])
def test_application_calendar_and_initial_training_are_recoverable(maize, monkeypatch, tmp_path, ingestion):
    """完整链路及缺字段拒绝、报告不阻塞、首轮仅一次和真实模型保存。"""
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    body = _application(maize, study)
    missing = deepcopy(body)
    missing["bindings"].pop()
    assert maize.post(study + "/collection-application", headers=AUTH, json=missing).status_code == 422
    assert maize.get(study + "/collection-application", headers=AUTH).status_code == 404
    applied = maize.post(study + "/collection-application", headers=AUTH, json=body).raise_for_status().json()
    assert applied["settings_json"]["occurrence_count"] > 20
    assert maize.post(study + "/collection-application", headers=AUTH, json=body).status_code == 201
    different = deepcopy(body)
    different["bindings"][0]["variety_no"] = "different-variety"
    assert maize.post(study + "/collection-application", headers=AUTH, json=different).status_code == 409
    rows = _calendar(maize, study)
    assert len(rows) == applied["settings_json"]["occurrence_count"]
    assert len({row["event_id"] for row in rows}) == len(rows)
    model_rows = [row for row in rows if row["rule"]["use"] == "model"]
    assert all(row["task_id"] and row["status"] == "pending" for row in model_rows)
    assert maize.post(study + "/initial-training", headers=AUTH).json()["run_id"] is None
    assert _submit_model(maize, study, model_rows[0], incomplete=True).status_code == 422
    assert maize.get(study + "/training-readiness", headers=AUTH).json()["status"] == "waiting_collection"
    first_days = set(sorted({row["business_date"] for row in model_rows})[:2])
    for row in model_rows:
        if row["business_date"] in first_days:
            _submit_model(maize, study, row).raise_for_status()
    early = maize.get(study + "/training-readiness", headers=AUTH, params={"through_date": max(first_days)}).raise_for_status().json()
    assert early["status"] == "insufficient_data", early
    for row in model_rows:
        if row["business_date"] not in first_days:
            if ingestion == "json":
                _submit_model(maize, study, row).raise_for_status()
    if ingestion == "excel":
        from io import BytesIO
        from openpyxl import load_workbook
        from modarchitect.collection_spreadsheets import MEDIA_TYPE

        # 动态下载尚未完成任务，沿原真实记录构造规则填入同一模型数值。
        for rule_code in {row["rule"]["rule_code"] for row in model_rows}:
            path = study + "/collection-import"
            response = maize.get(path + "/template", headers=AUTH, params={"rule_code": rule_code, "start_date": "2025-04-01", "end_date": "2025-05-01"}).raise_for_status()
            book = load_workbook(BytesIO(response.content))
            sheet = book["采集填报"]
            for cells in sheet.iter_rows(min_row=3):
                task = maize.get(study + "/collection-tasks/" + cells[0].value, headers=AUTH).raise_for_status().json()
                day = (date.fromisoformat(task["business_date"]) - date(2025, 4, 1)).days
                keys = [cell.value for cell in sheet[1]]
                values = {"record_ref": "simulated-excel-" + task["task_id"], "observed_on": task["business_date"]}
                for indicator in task["rule"]["indicators"]:
                    values["value:" + indicator["field_code"]] = 1.0 + day * 0.1 if indicator["code"] == "lai" else 100.0 + day * 10
                for key, cell in zip(keys, cells):
                    if key in values:
                        cell.value = values[key]
            output = BytesIO()
            book.save(output)
            for preview in (True, False):
                result = maize.post(path, params={"rule_code": rule_code, "preview": str(preview).lower()}, headers={**AUTH, "Content-Type": MEDIA_TYPE}, content=output.getvalue())
                assert result.status_code == 200, result.text
    ready = maize.get(study + "/training-readiness", headers=AUTH).raise_for_status().json()
    assert ready["status"] == "ready", ready
    def start_training(_):
        """模拟页面重试与调度同时触发，不得重复创建首轮运行。"""
        return maize.post(study + "/initial-training", headers=AUTH)

    with ThreadPoolExecutor(max_workers=3) as executor:
        starts = list(executor.map(start_training, range(3)))
    assert sorted(response.status_code for response in starts) == [202, 409, 409]
    started = next(response.json() for response in starts if response.status_code == 202)
    assert started["run_id"]
    assert {response.json()["training_submission"]["existing_run_id"] for response in starts
            if response.status_code == 409} == {started["run_id"]}
    assert maize.post(study + "/initial-training", headers=AUTH).json()["training_submission"]["existing_run_id"] == started["run_id"]
    dispatch_next = maize.app.state.research_runtime.store.next_dispatch

    def named_dispatch():
        """实际RLS队列携带本实施名称，计算输入和原领取协议不变。"""
        job = dispatch_next()
        assert job["workflow_scope"]["study_id"] == study.split("/")[-1]
        assert job["workflow_scope"]["name"] and job["workflow_scope"]["activity"] == "模型训练"
        return job

    monkeypatch.setattr(maize.app.state.research_runtime.store, "next_dispatch", named_dispatch)
    calculate_next(maize, ScientificRunner())
    finished = maize.post(study + "/collection-application/advance", headers=AUTH).raise_for_status().json()
    assert finished["model_id"] and finished["training_json"]["status"] == "succeeded"
    run = maize.get(study + "/runs/" + started["run_id"], headers=AUTH).raise_for_status().json()
    assert run["result_json"]["metrics"][0]["rows"] > 0
    diagnostic = next(iter(run["result_json"]["training_diagnostics"].values()))
    assert diagnostic["training_metrics"][0]["rows"] > 0
    assert diagnostic["holdout_metrics"][0]["rows"] > 0
    assert diagnostic["baseline"]["method"] == "training_target_mean"
    assert diagnostic["overfitting_assessment"] == "requires_independent_validation"


@pytest.mark.parametrize("change", ["point", "duplicate", "sample", "time"])
def test_calendar_rejects_scope_and_binding_substitution(maize, monkeypatch, change):
    """未授权点位、重复绑定、伪样本及不符冻结时间在写入前拒绝。"""
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01")
    body = _application(maize, study)
    if change == "point":
        body["bindings"][0]["point_ref"] = "other-field-point"
    elif change == "duplicate":
        body["bindings"].append(body["bindings"][0])
    elif change == "sample":
        body["bindings"][0]["sample_refs"] = ["unrequested-sample"]
    else:
        body["bindings"][0]["local_time"] = "23:00"
    assert maize.post(study + "/collection-application", headers=AUTH, json=body).status_code == 422
    assert maize.get(study + "/collection-application", headers=AUTH).status_code == 404


def test_automatic_calendar_waits_for_verified_tick_and_provider_receipt(maize, monkeypatch):
    """业务恢复不伪造定时触发；实际适配器取得快照后日历才显示完成。"""
    from uuid import UUID

    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, weather_report=True, end="2025-05-01")
    body = {**_application(maize, study), "auto_train": False}
    maize.post(study + "/collection-application", headers=AUTH, json=body).raise_for_status()
    maize.post(study + "/collection-application/advance", headers=AUTH).raise_for_status()
    initial = [row for row in _calendar(maize, study) if row["kind"] == "automatic"]
    assert initial and all(row["status"] == "planned" and "acquisition" not in row for row in initial)
    sources = maize.app.state.research_runtime.sources
    with sources.store.engine.connect() as connection:
        prior_jobs = set(connection.execute(select(dispatch.c.acquisition_id)).scalars())
    # 仅隔离海豚核验传输；API、持久队列、适配器和验收仍运行实际实现。
    monkeypatch.setattr("modarchitect.study_loop_routes.require_collection_instance", lambda *args: None)
    tick = {"scheduler_instance_id": "123", "scheduled_at": datetime.now(timezone.utc).replace(second=0, microsecond=0).isoformat()}
    from sqlalchemy import func
    from modarchitect.persistence.study_loop_store import execution_index

    # 全局时钟按20项轮转，已有研究不能让本例依赖“第一次回调必命中”。
    with sources.store.engine.connect() as connection:
        study_count = connection.execute(select(func.count()).select_from(execution_index)).scalar_one()
    for _ in range((study_count + 19) // 20):
        advanced = maize.post("/internal/v1/collection-calendar/tick", headers=WORKER, json=tick).raise_for_status().json()
        current = next((row for row in advanced["items"] if row["study_id"] == study.rsplit("/", 1)[-1]), None)
        if current:
            assert current["status"] == "advanced", current
            break
    else:
        pytest.fail("Collection clock did not reach this study within one full rotation")
    queued = [row for row in _calendar(maize, study) if row["kind"] == "automatic"]
    assert all(row["status"] == "queued" for row in queued)
    ids = {row["event_id"]: row["acquisition"]["acquisition_id"] for row in queued}
    maize.post("/internal/v1/collection-calendar/tick", headers=WORKER, json=tick).raise_for_status()
    assert {row["event_id"]: row["acquisition"]["acquisition_id"] for row in _calendar(maize, study) if row["kind"] == "automatic"} == ids
    event = queued[0]
    identity = UUID(event["acquisition"]["acquisition_id"])
    queued_job = sources.next_dispatch()
    from modarchitect.persistence.source_store import acquisitions

    # 全局时钟也会推进本隔离库内其他研究；核验实际返回任务的归属。
    dispatched_id = UUID(queued_job["acquisition_id"])
    with sources.store.transaction(sources._owner(dispatched_id)) as tx:
        actual_study = tx.connection.execute(select(acquisitions.c.study_id).where(acquisitions.c.acquisition_id == dispatched_id)).scalar_one()
    assert queued_job["workflow_scope"]["study_id"] == str(actual_study)
    assert "采集" in queued_job["workflow_scope"]["activity"]
    assert queued_job["workflow_scope"]["name"]
    with sources.store.engine.connect() as connection:
        token = connection.execute(select(dispatch.c.dispatch_token).where(dispatch.c.acquisition_id == identity)).scalar_one()
    claim = sources.claim(identity, token)
    retry_path = study + "/collection-calendar/" + event["event_id"] + "/retry"
    assert maize.post(retry_path, headers=AUTH, json={"previous_acquisition_id": str(identity)}).status_code == 409
    sources.complete(identity, UUID(claim["attempt_id"]), None, "Simulated provider interruption")
    from datetime import timedelta
    from modarchitect.persistence.study_loop_store import StudyLoopStore

    loop_store = StudyLoopStore(sources.store)
    owner = sources._owner(identity)
    study_id = UUID(study.rsplit("/", 1)[-1])
    instant = datetime.now(timezone.utc)
    assert loop_store.retry_candidates(owner, study_id, instant) == []
    next_day = instant + timedelta(days=1)
    assert loop_store.retry_candidates(owner, study_id, next_day) == [{"event_id": UUID(event["event_id"]), "previous_id": identity}]
    assert loop_store.retry_candidates(owner, study_id, instant + timedelta(days=16)) == []
    retry_response = maize.post(retry_path, headers=AUTH, json={"previous_acquisition_id": str(identity)}).raise_for_status()
    _record_exchange("POST", retry_path, {"previous_acquisition_id": str(identity)}, retry_response)
    retried = retry_response.json()
    retry_id = retried["acquisition"]["acquisition_id"]
    assert retry_id != str(identity)
    assert loop_store.retry_candidates(owner, study_id, next_day) == []
    assert maize.post(retry_path, headers=AUTH, json={"previous_acquisition_id": str(identity)}).json()["acquisition"]["acquisition_id"] == retry_id
    assert maize.post(retry_path, headers=AUTH, json={"previous_acquisition_id": str(uuid4())}).status_code == 409
    with sources.store.engine.connect() as connection:
        token = connection.execute(select(dispatch.c.dispatch_token).where(dispatch.c.acquisition_id == UUID(retry_id))).scalar_one()
    claim = sources.claim(UUID(retry_id), token)

    def provider(request):
        """只替换提供商 HTTP；准确来源合同和字段映射继续执行。"""
        assert request.url.host == "archive-api.open-meteo.com"
        day = date.fromisoformat(event["business_date"])
        return httpx.Response(200, json=weather_response(day, day))

    snapshots = execute_acquisition(claim["input"], lambda: None, transport=httpx.MockTransport(provider))
    sources.complete(UUID(retry_id), UUID(claim["attempt_id"]), {"snapshots": snapshots}, None)
    complete = next(row for row in _calendar(maize, study) if row["event_id"] == event["event_id"])
    assert complete["status"] == "completed" and complete["acquisition"]["snapshot_ids"]
    assert complete["acquisition"]["acquisition_id"] == retry_id
    data_path = study + "/collection-calendar/" + event["event_id"] + "/source-data"
    _record_exchange("GET", data_path, None, maize.get(data_path, headers=AUTH).raise_for_status())
    assert maize.post(retry_path, headers=AUTH, json={"previous_acquisition_id": retry_id}).status_code == 409
    from modarchitect.persistence.study_loop_store import events

    with sources.store.engine.connect() as connection:
        # 管理连接不可越过 RLS；原身份由同一企业事务核对。
        assert connection.execute(select(events.c.event_id)).first() is None
    assert maize.get(study + "/input-acquisitions/" + str(identity), headers=AUTH).json()["status"] == "failed"
    from concurrent.futures import ThreadPoolExecutor
    from modarchitect.persistence.study_loop_store import execution_index, StudyLoopStore
    from modarchitect.runtime.store import internal_principal

    with sources.store.engine.connect() as connection:
        owner = internal_principal(connection.execute(select(execution_index).where(
            execution_index.c.study_id == UUID(study.rsplit("/", 1)[-1]))).mappings().one())
    cancelled = queued[1]
    cancelled_id = UUID(cancelled["acquisition"]["acquisition_id"])
    sources.cancel(owner, cancelled_id)
    cancelled_path = study + "/collection-calendar/" + cancelled["event_id"] + "/retry"

    def retry_cancelled(_):
        """并发重试同一前次身份也只能建立一个新尝试。"""
        return maize.post(cancelled_path, headers=AUTH, json={"previous_acquisition_id": str(cancelled_id)}).raise_for_status().json()["acquisition"]["acquisition_id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert len(set(pool.map(retry_cancelled, range(2)))) == 1
    # 本测试故意只完成一项；取消其余自有队列，避免污染后续独立来源调度用例。
    for row in StudyLoopStore(sources.store).list_events(owner, UUID(study.rsplit("/", 1)[-1]), date(2025, 4, 1), date(2025, 5, 1), limit=20000, kind="automatic"):
        acquisition_id = row["effective_acquisition_id"]
        if acquisition_id and sources.read(owner, acquisition_id)["status"] == "queued":
            sources.cancel(owner, acquisition_id)
    # 本例触发的全局tick产生的其他隔离研究队列也由本例收尾。
    with sources.store.engine.connect() as connection:
        created_jobs = set(connection.execute(select(dispatch.c.acquisition_id)).scalars()) - prior_jobs
    for acquisition_id in created_jobs:
        scope = sources._owner(acquisition_id)
        if sources.read(scope, acquisition_id)["status"] in {"queued", "dispatching", "submitted"}:
            sources.cancel(scope, acquisition_id)


def test_observed_stage_applies_atomically_to_field_day_and_rejects_future(maize, monkeypatch):
    """同日同地块的所有单元共用真实阶段，非适用阶段留证而不制造采集记录。"""
    stages = CropGrowthStages(crop_code="maize", status="approved", template_version="test.1", template_sha256="a" * 64,
                              items=(CropObservationStage(code="leaf_development", name="展叶期", bbch_code="13"),
                                     CropObservationStage(code="sowing", name="播种期", bbch_code="00")))
    monkeypatch.setattr("modarchitect.collection_catalog.read_crop_growth_stages", lambda _: stages)
    monkeypatch.setattr("modarchitect.crop_growth_stages.read_crop_growth_stages", lambda _: stages)
    _approved_for_test(monkeypatch)
    subset = {"mode": "selected", "template_sha256": "a" * 64, "stage_codes": ["leaf_development"]}
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, component_revision=2, end="2025-05-01",
                   points=["field-a-point", "field-b-point"], indicator_versions={"lai": "1.1.0", "agb_kg_ha": "1.1.0"},
                   collection_overrides={"manual": {"growth_stages": subset}})
    maize.post(study + "/collection-application", headers=AUTH, json={**_application(maize, study), "auto_train": False}).raise_for_status()
    rows = _calendar(maize, study)
    event = rows[0]
    assert event["status"] == "awaiting_stage" and "task_id" not in event
    dispatch = maize.get(study + "/collection-application", headers=AUTH).raise_for_status().json()["dispatch"]
    assert dispatch["status"] == "waiting_stage" and dispatch["awaiting_stage_count"] > 0
    assert dispatch["pending_executable_count"] == 0 and dispatch["last_error"] is None
    observed = {"code": "leaf_development", "evidence_ref": "observed-field-day-01"}
    from test_collection_tasks_api import _order

    bypass = _order(event["rule"], field_ref=event["field_ref"], point_ref=event["point_ref"],
                    sample_ref=event.get("sample_ref"), business_date=event["business_date"], growth_stage=observed)
    assert maize.post(study + "/collection-tasks", headers=AUTH, json=bypass).status_code == 422
    path = study + "/collection-calendar/" + event["event_id"] + "/observed-stage"
    with monkeypatch.context() as future_clock:
        future_clock.setattr("modarchitect.study_loop.now", lambda: datetime(2025, 3, 31, tzinfo=timezone.utc))
        assert maize.post(path, headers=AUTH, json=observed).status_code == 422
    stage_response = maize.post(path, headers=AUTH, json=observed).raise_for_status()
    _record_exchange("POST", path, observed, stage_response)
    confirmed = stage_response.json()
    assert confirmed["status"] == "planned" and "task_id" not in confirmed
    dispatch = maize.get(study + "/collection-application", headers=AUTH).raise_for_status().json()["dispatch"]
    assert dispatch["pending_executable_count"] > 0
    assert maize.post(path, headers=AUTH, json=observed).status_code == 200
    assert maize.post(path, headers=AUTH, json={**observed, "code": "sowing"}).status_code == 409
    related = [row for row in _calendar(maize, study) if row["business_date"] == event["business_date"] and row["field_ref"] == event["field_ref"]]
    assert all(row["stage_json"] == observed and row["task_id"] for row in related)
    other = next(row for row in _calendar(maize, study) if row["business_date"] != event["business_date"])
    other_path = study + "/collection-calendar/" + other["event_id"]
    maize.post(other_path + "/observed-stage", headers=AUTH, json={"code": "sowing", "evidence_ref": "actual-sowing"}).raise_for_status()
    form = maize.get(other_path + "/form", headers=AUTH).raise_for_status().json()
    assert form["event_ids"] == [] and not form["can_submit"]
    assert all(row["status"] == "not_applicable" for row in form["members"])


def test_existing_task_study_is_not_silently_adopted_into_calendar(maize, monkeypatch):
    """旧任务继续可读，但新日历不静默接管已有证据；新实例才可冻结完整安排。"""
    from test_collection_tasks_api import _order

    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01")
    rule = next(row for row in maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()["rules"] if row["unit_kind"] == "field_season")
    task = maize.post(study + "/collection-tasks", headers=AUTH, json=_order(rule)).raise_for_status().json()
    assert maize.post(study + "/collection-application", headers=AUTH, json={**_application(maize, study), "auto_train": False}).status_code == 409
    assert maize.get(study + "/collection-tasks/" + task["task_id"], headers=AUTH).json()["task_id"] == task["task_id"]


@pytest.mark.parametrize("failure", ["business", "catalog", "scope"])
def test_one_study_dependency_failure_does_not_starve_other_calendar_work(failure):
    """单研究外部授权/目录故障保留阻塞状态，其余研究仍按实际分钟推进。"""
    from types import SimpleNamespace
    from modarchitect.business import BusinessUnavailable
    from modarchitect.persistence.collection_catalog_store import CollectionCatalogUnavailable
    from modarchitect.study_loop_routes import advance_scheduled_studies

    first, second = uuid4(), uuid4()
    completed, blocked = [], []

    def advance(owner, study_id, **kwargs):
        """只替换两个研究的依赖，检查真实有界驱动分支。"""
        if study_id == first:
            raise {"business": BusinessUnavailable, "catalog": CollectionCatalogUnavailable, "scope": ValueError}[failure]("isolated test dependency")
        completed.append(study_id)

    service = SimpleNamespace(store=SimpleNamespace(due_studies=lambda: [("one", first), ("two", second)],
                                                   ticked=lambda owner, identity: blocked.append(identity)), advance=advance)
    result = advance_scheduled_studies(service, datetime.now(timezone.utc))
    assert completed == [second] and blocked == [first]
    assert [row["status"] for row in result["items"]] == ["blocked", "advanced"]


def test_collection_page_sessions_are_scoped_and_read_only_by_default(maize, monkeypatch):
    """页面不需要业务服务密钥；伪造、跨研究、只读写入和缺同源头明确拒绝。"""
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "isolated-session-signing-" * 3)
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01")
    identity = study.rsplit("/", 1)[-1]
    base = "/api/v1/collection-workspace/studies/" + identity
    minted = maize.post(study + "/viewer-sessions", headers=AUTH, json={}).raise_for_status()
    assert minted.headers["cache-control"] == "no-store"
    ticket = minted.json()["ticket"]
    endpoint = "/api/v1/collection-workspace/sessions"
    headers = {"X-Collection-Request": "1"}
    assert maize.post(endpoint, headers=headers, json={"ticket": ticket + "1"}).status_code == 401
    assert maize.post(endpoint, json={"ticket": ticket}).status_code == 403
    exchanged = maize.post(endpoint, headers=headers, json={"ticket": ticket}).raise_for_status()
    assert exchanged.json()["access"] == "read"
    cookie = exchanged.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and identity in cookie
    assert maize.get(base + "/session").json()["access"] == "read"
    assert maize.get(base + "/training").json()["study_id"] == identity
    assert maize.get(base.replace(identity, str(uuid4())) + "/training").status_code == 401
    assert maize.post(base + "/initial-training", headers=headers).status_code == 403
    manage = maize.post(study + "/viewer-sessions", headers=AUTH, json={"access": "manage"}).raise_for_status().json()
    maize.post(endpoint, headers=headers, json={"ticket": manage["ticket"]}).raise_for_status()
    assert maize.post(base + "/collection-application", json=_application(maize, study)).status_code == 403
    applied = maize.post(base + "/collection-application", headers=headers, json={**_application(maize, study), "auto_train": False})
    assert applied.status_code == 201, applied.text
    from manual_dispatch_fixtures import materialize_study

    materialize_study(maize, study.rsplit("/", 1)[-1])


@pytest.mark.parametrize("crop", ["potato", "sugarbeet", "maize", "tomato"])
def test_four_crops_apply_daily_real_sample_lists_and_train_from_task_receipts(live_design_api, monkeypatch, tmp_path, crop):
    """四类作物逐日期使用实际样本清单，日期结果录入到自动首轮训练和拟合诊断。"""
    from modarchitect.collection_forms import RESULT_ENTRY
    from test_four_crop_acceptance import adopt_methods, apply_study, approved_fixture, confirm_template_collection, crop_gateway, organ_case, potato_stage_fixture, submission
    from test_milestone_acceptance import _profiles

    client, state = live_design_api
    crop_gateway(monkeypatch, state, crop)
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "four-crop-profiles.json")))
    definition, table = organ_case(crop)
    [method] = [item for item in _profiles(client) if item["component"] == {"code": "random_forest_training", "revision": 2}]
    [configured] = adopt_methods(client, [{"id": "calendar-" + crop, "definition": definition}], [method])
    definition = configured["definition"]
    for requirement in definition["collection_requirements"]:
        requirement["interval_days"] = 1

    def confirm_daily_collection(actual_client, plan):
        """仍解析真实准确采集项，但本例逐日样本须显式采用各人工项的一天间隔。"""
        confirm_template_collection(actual_client, plan)
        for item in plan["collection_plan"]:
            if item.get("interval_days") is not None:
                item["interval_days"] = 1
                item["completion_window"] = {"duration_days": 1}

    monkeypatch.setattr("test_four_crop_acceptance.confirm_template_collection", confirm_daily_collection)
    if crop == "potato":
        potato_stage_fixture(monkeypatch)
    study = apply_study(client, definition, max(row["business_date"] for row in table["rows"]))
    approved_fixture(monkeypatch, crop, definition)
    response = client.get(study + "/collection-application/requirements", headers=AUTH)
    assert response.status_code == 200, response.text
    required = response.json()
    assert {rule["interval_days"] for rule in required["manual_rules"]} == {1}
    bindings = []
    for rule in required["manual_rules"]:
        for obj in required["objects"]:
            selected = [row for row in table["rows"] if row["object"] == obj["object"]]
            per_day = {}
            for row in selected:
                per_day.setdefault(row["business_date"], []).append(row["sample"]["sample_ref"])
            bindings.append({"rule_code": rule["rule_code"], "field_ref": obj["object"]["field_ref"],
                             "point_ref": selected[0]["sample"]["point_ref"], "variety_no": selected[0]["sample"]["variety_no"],
                             "collector_ref": "simulated-collector",
                             **({"samples_by_date": per_day} if rule["unit_kind"] != "point" else {})})
    body = {"bindings": bindings, "auto_train": True}
    applied = client.post(study + "/collection-application", headers=AUTH, json=body)
    assert applied.status_code == 201, applied.text
    materialize_study(client, study.rsplit("/", 1)[-1])
    end = max(row["business_date"] for row in table["rows"])
    rows = client.get(study + "/collection-calendar", headers=AUTH, params={"start_date": "2025-04-01", "end_date": end, "limit": 200}).raise_for_status().json()["items"]
    if crop == "potato":
        identities = {(row["field_ref"], row["business_date"]): row for row in rows}
        for event in identities.values():
            client.post(study + "/collection-calendar/" + event["event_id"] + "/observed-stage", headers=AUTH,
                        json={"code": "tuber_formation", "evidence_ref": "simulated-" + event["business_date"]}).raise_for_status()
        materialize_study(client, study.rsplit("/", 1)[-1])
        rows = client.get(study + "/collection-calendar", headers=AUTH, params={"start_date": "2025-04-01", "end_date": end, "limit": 200}).raise_for_status().json()["items"]
    for index, task in enumerate(rows):
        actual = next(row for row in table["rows"] if row["business_date"] == task["business_date"] and row["object"] == task["object"]
                      and (task["rule"]["unit_kind"] == "point" or row["sample"]["sample_ref"] == task["sample_ref"]))
        payload = submission(actual, task["rule"], RESULT_ENTRY)
        record = payload["observations"][0]
        record.pop("observed_at")
        record.pop("evidence_refs")
        record["observed_on"] = task["business_date"]
        if index == 0:
            invalid = deepcopy(payload)
            invalid["observations"][0]["measurements"].pop(next(iter(invalid["observations"][0]["measurements"])))
            assert client.post(study + "/collection-tasks/" + task["task_id"] + "/submission", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=invalid).status_code == 422
        submitted = client.post(study + "/collection-tasks/" + task["task_id"] + "/submission",
                                headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=payload)
        assert submitted.is_success, submitted.text
    ready = client.get(study + "/training-readiness", headers=AUTH).raise_for_status().json()
    assert ready["status"] == "ready", ready
    queued = client.post(study + "/collection-application/advance", headers=AUTH).raise_for_status().json()
    assert queued["run_id"]
    calculate_next(client, ScientificRunner())
    finished = client.post(study + "/collection-application/advance", headers=AUTH).raise_for_status().json()
    assert finished["model_id"] and finished["training_json"]["status"] == "succeeded"
    dashboard = client.get(study + "/training", headers=AUTH).raise_for_status().json()
    assert dashboard["results"]["training_diagnostics"] and len(dashboard["observations"]["rows"]) == len(table["rows"])


def test_daily_pagination_issues_all_backlog_once_in_postgres(maize, monkeypatch):
    """新版实际接口跨50项续批；重放不复制来源任务，错误Worker凭据被拒绝。"""
    from uuid import UUID
    from modarchitect.persistence.study_loop_store import StudyLoopStore, execution_index
    from modarchitect.runtime.store import internal_principal

    monkeypatch.setenv('MODARCHITECT_WORKER_KEY', WORKER['X-Research-Worker-Key'])
    _approved_for_test(monkeypatch)
    study = _study(maize, ['lai'], ['agb_kg_ha'], revised=True, weather_report=True, end='2025-06-01',
                   collection_timing={'version': '1.0', 'manual_interval_days': 3})
    maize.post(study + '/collection-application', headers=AUTH,
               json={**_application(maize, study), 'auto_train': False}).raise_for_status()
    sources = maize.app.state.research_runtime.sources
    identity = UUID(study.rsplit('/', 1)[-1])
    with sources.store.engine.connect() as connection:
        owner = internal_principal(connection.execute(select(execution_index).where(execution_index.c.study_id == identity)).mappings().one())
    monkeypatch.setattr(StudyLoopStore, 'next_study', lambda self, after: (owner, identity) if after is None else None)
    logical = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    monkeypatch.setattr('modarchitect.study_loop_routes.require_collection_instance', lambda *args, **kwargs: logical)
    endpoint = '/internal/v1/collection-calendar/trigger'
    body = {'scheduler_instance_id': '123', 'paginated': True}
    assert maize.post(endpoint, headers={'X-Research-Worker-Key': 'incorrect'}, json=body).status_code == 401
    calls = 0
    while True:
        result = maize.post(endpoint, headers=WORKER, json=body).raise_for_status().json()
        calls += 1
        if result['done']:
            break
        assert calls < 10
        body['after_study_id'] = result['next_after_study_id']
    rows = StudyLoopStore(sources.store).list_events(owner, identity, date(2025, 4, 1), date(2025, 6, 1), limit=20000, kind='automatic')
    assert len(rows) > 50 and all(row['acquisition_id'] for row in rows)
    original_ids = {row['acquisition_id'] for row in rows}
    assert len(original_ids) == len(rows) and calls > 2
    maize.post(endpoint, headers=WORKER, json={**body, 'after_study_id': None}).raise_for_status()
    replay = StudyLoopStore(sources.store).list_events(owner, identity, date(2025, 4, 1), date(2025, 6, 1), limit=20000, kind='automatic')
    assert {row['acquisition_id'] for row in replay} == original_ids
    for acquisition_id in original_ids:
        sources.cancel(owner, acquisition_id)
