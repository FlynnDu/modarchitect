# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:53
# @Author  : Codex
# @File    : test_training_scope.py
"""真实API验收显式成员、准确方法、并发采用、数据合并及独立运行。"""

from copy import deepcopy
from uuid import uuid4

import pytest

from modarchitect.training_scope import combine_members
from test_collection_tasks_api import _study, _approved_for_test, maize as maize
from test_design_api import AUTH, ROOT, SELECTION, live_design_api as live_design_api
from test_study_collection_loop import _application, _calendar, _submit_model
from test_research_runtime import WORKER, profiles_file, ScientificRunner, calculate_next


def test_explicit_scope_joins_authorized_studies_and_runs_new_contract(maize, monkeypatch, tmp_path):
    """原单实施不变；只有明确采用的同版本成员进入新快照与新线性制品。"""
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    _approved_for_test(monkeypatch)
    original = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    version = maize.get(original, headers=AUTH).raise_for_status().json()["design_version_id"]
    paths = []
    for field in ("field-a", "field-b"):
        created = maize.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
            "design_version_id": version, "observation_start": "2025-04-01", "observation_end": "2025-05-01",
            "fields": {"selection": {**SELECTION, "crop_code": "maize"}, "field_refs": [field]}, "point_refs": []}).raise_for_status().json()
        path = ROOT + "/studies/" + created["study_id"]
        maize.post(path + "/collection-application", headers=AUTH, json={**_application(maize, path), "auto_train": False}).raise_for_status()
        for event in _calendar(maize, path):
            if event["rule"]["use"] == "model":
                _submit_model(maize, path, event).raise_for_status()
        paths.append(path)
    anchor = paths[0]
    ids = [path.rsplit("/", 1)[1] for path in paths]
    assert maize.get(anchor + "/training-scope", headers=AUTH).json()["scope"] is None
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "scope-test-session-key-1234567890123456789")
    ticket = maize.post(anchor + "/viewer-sessions", headers=AUTH, json={"access": "manage"}).raise_for_status().json()
    maize.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"}, json={"ticket": ticket["ticket"]}).raise_for_status()
    page = "/api/v1/collection-workspace/studies/" + ids[0]
    page_headers = {"X-Collection-Request": "1"}
    candidates = maize.get(page + "/training-scope").raise_for_status().json()["candidates"]
    assert [item["study_id"] for item in candidates] == ids[:1]
    body = {"study_ids": ids, "method": {"code": "multivariate_linear_training", "revision": 3}}
    selected = maize.post(anchor + "/training-scope", headers=AUTH, json=body).raise_for_status().json()
    assert maize.get(page + "/training-scope").status_code == 404
    assert maize.post(page + "/training-scope", headers=page_headers, json=body).status_code == 404
    assert maize.post(page + "/scope-training", headers=page_headers).status_code == 404
    outsider = {**AUTH, "X-Enterprise-Delegation": "other-company"}
    assert maize.get(anchor + "/training-scope", headers=outsider).status_code == 404
    assert maize.post(anchor + "/scope-training", headers=outsider).status_code == 404
    assert maize.post(anchor + "/training-scope", headers=AUTH, json=body).json()["scope_id"] == selected["scope_id"]
    assert maize.post(anchor + "/training-scope", headers=AUTH, json={**body, "study_ids": ids[:1]}).status_code == 409
    assert maize.post(anchor + "/training-scope", headers=AUTH, json={**body, "study_ids": [ids[0], str(uuid4())]}).status_code in {403, 404}
    readiness = maize.get(anchor + "/training-readiness", headers=AUTH).raise_for_status().json()
    assert readiness["status"] == "ready", readiness
    assert len(readiness["training_scope"]["members"]) == 2
    run = maize.post(anchor + "/scope-training", headers=AUTH).raise_for_status().json()
    for endpoint in ("/scope-training", "/initial-training"):
        duplicate = maize.post(anchor + endpoint, headers=AUTH)
        assert duplicate.status_code == 409
        assert duplicate.json()["training_submission"]["existing_run_id"] == run["run_id"]
    manual = maize.post(anchor + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
        "dataset_snapshot_id": run["dataset_snapshot_id"], "operation": "train", "include_training_diagnostics": True}).raise_for_status().json()
    assert manual["run_id"] == run["run_id"]
    from datetime import datetime
    from uuid import UUID
    from zoneinfo import ZoneInfo
    from sqlalchemy import select
    from modarchitect.runtime.store import queue, internal_principal
    from modarchitect.studies import ResearchStudies
    from modarchitect.study_loop import StudyCollectionLoop
    from modarchitect import daily_training

    runtime = maize.app.state.research_runtime
    with runtime.store.store.engine.connect() as connection:
        owner = internal_principal(connection.execute(select(queue.c.owner_json).where(
            queue.c.run_id == UUID(run["run_id"]))).scalar_one())
    previous = runtime.datasets.store.read(owner, UUID(run["dataset_snapshot_id"]))
    later = deepcopy(previous["content_json"])
    later["collection_through_date"] = "2025-05-02"
    frozen = runtime.datasets.store.save(owner, previous["design_id"], later, study_id=UUID(ids[0]))
    replay = maize.post(anchor + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
        "dataset_snapshot_id": str(frozen["dataset_id"]), "operation": "train", "include_training_diagnostics": True}).raise_for_status().json()
    assert replay["run_id"] == run["run_id"] and replay["dataset_snapshot_id"] == run["dataset_snapshot_id"]
    loop = StudyCollectionLoop(ResearchStudies(runtime))
    original_read = loop.store.read
    instant = datetime(2025, 5, 2, 10, tzinfo=ZoneInfo("Asia/Shanghai"))

    def scheduled_settings(principal, identity, **transaction_options):
        """只提供独立的调度时钟边界，成员、数据集和运行仍走实际数据库。"""
        value = original_read(principal, identity, **transaction_options)
        return {**value, "created_at": instant.replace(month=4, day=1),
            "settings_json": {**value["settings_json"], "auto_train": True, "daily_training_time": "09:00"}}

    monkeypatch.setattr(loop.store, "read", scheduled_settings)
    monkeypatch.setattr(daily_training, "now", lambda: instant)
    daily_training.advance_daily_training(loop, owner, UUID(ids[0]), instant)
    cycle = loop.store.daily_cycles(owner, UUID(ids[0]), limit=1)[0]
    assert str(cycle["run_id"]) == run["run_id"] and str(cycle["dataset_id"]) == run["dataset_snapshot_id"]
    saved = maize.get(anchor + "/datasets/" + run["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    assert {row["object"]["field_ref"] for row in saved["observations"]["rows"]} == {"field-a", "field-b"}
    assert saved["training_scope"]["definition"]["composition"]["nodes"][-1]["component"]["revision"] == 3
    assert maize.get(anchor + "/datasets/" + run["dataset_snapshot_id"], headers=outsider).status_code == 404
    result, _ = calculate_next(maize, ScientificRunner())
    assert result["status"] == "succeeded", result
    model = maize.post(anchor + "/scope-training/" + str(run["run_id"]) + "/model", headers=AUTH).raise_for_status().json()
    assert model["model_id"]
    dashboard = maize.get(anchor + "/training", headers=AUTH).raise_for_status().json()
    assert dashboard["run"]["run_id"] == str(run["run_id"])
    assert dashboard["training"]["status"] == "succeeded"
    assert dashboard["application"]["model_id"] == model["model_id"]
    detail = dashboard["training_detail"]
    assert detail["dataset"]["dataset_id"] == run["dataset_snapshot_id"]
    assert detail["nodes"][-1]["component"] == {"code": "multivariate_linear_training", "revision": 3}
    assert detail["nodes"][-1]["configurations"][0]["values"]["features"]
    assert detail["nodes"][-1]["learned_coefficients"][0]["terms"]
    assert detail["history"][0]["run_id"] == run["run_id"]
    assert "pipeline" not in str(detail) and "dispatch_token" not in str(detail)
    changed = maize.post(anchor + "/training-scope", headers=AUTH, json={**body, "study_ids": ids[:1], "expected_scope_id": selected["scope_id"]}).raise_for_status().json()
    assert changed["scope_id"] != selected["scope_id"]
    refreshed = maize.get(anchor + "/training", headers=AUTH).raise_for_status().json()
    assert "run" not in refreshed and refreshed["application"]["model_id"] is None
    assert maize.get(anchor + "/datasets/" + run["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()["training_scope"]["scope_id"] == selected["scope_id"]
    assert maize.get(page + "/training-scope").status_code == 200
    next_run = maize.post(anchor + "/scope-training", headers=AUTH).raise_for_status().json()
    assert next_run["run_id"] != run["run_id"] and next_run["dataset_snapshot_id"] != run["dataset_snapshot_id"]
    completed, _ = calculate_next(maize, ScientificRunner())
    assert completed["status"] == "succeeded"
    next_model = maize.post(anchor + "/scope-training/" + next_run["run_id"] + "/model", headers=AUTH).raise_for_status().json()
    prediction = maize.post(anchor + "/predictions", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
        "model_id": next_model["model_id"], "dataset_snapshot_id": next_run["dataset_snapshot_id"]}).raise_for_status().json()
    for expected_status in ("queued", "succeeded"):
        if expected_status == "succeeded":
            predicted, _ = calculate_next(maize, ScientificRunner())
            assert predicted["status"] == "succeeded" and predicted["run_id"] == prediction["run_id"]
        dashboard = maize.get(anchor + "/training", headers=AUTH).raise_for_status().json()
        assert dashboard["run"]["run_id"] == next_run["run_id"]
        assert dashboard["application"]["model_id"] == next_model["model_id"]
        assert dashboard["results"]["training_diagnostics"]
        assert len(dashboard["training_detail"]["history"]) == 1
        assert dashboard["training_detail"]["history"][0]["run_id"] == next_run["run_id"]


@pytest.mark.parametrize("workspace,allowed", [(None, False), ("other", False), ("A", True)])
def test_collection_session_joint_scope_requires_verified_workspace(workspace, allowed):
    """单研究凭证不授予跨实施权；已签名同工作区身份才允许联合成员。"""
    from types import SimpleNamespace
    from modarchitect.training_scope import validate_members

    anchor_id, member_id = uuid4(), uuid4()
    anchor = {"design_id": uuid4(), "design_version_id": uuid4(), "context_json": {"application_origin": {"workspace": "A"}}}
    service = SimpleNamespace(applied=lambda owner, identity, **kw: (anchor, {}))
    owner = SimpleNamespace(collection_study_id=anchor_id, workspace_subject=workspace)
    if allowed:
        assert len(validate_members(service, owner, anchor_id, (anchor_id, member_id))[2]) == 2
    else:
        with pytest.raises(LookupError):
            validate_members(service, owner, anchor_id, (anchor_id, member_id))


@pytest.mark.parametrize("failure", ["duplicate_object", "duplicate_source", "different_unit", "synthetic"])
def test_scope_merge_rejects_conflicts_before_training(failure):
    """副本不是独立样本，错误单位与模拟标签不可借联合范围变为真实资料。"""
    base = {"data_kind": "user_supplied", "source_snapshot_ids": [str(uuid4())],
            "observations": {"columns": [{"code": "x", "name": "x", "unit": "1", "value_kind": "observed"}],
                "rows": [{"object": {"field_ref": "A", "crop_code": "maize", "season_ref": "2025"}, "business_date": "2025-05-01", "values": {"x": 1.0}}]}}
    other = deepcopy(base)
    other["source_snapshot_ids"] = [str(uuid4())]
    other["observations"]["rows"][0]["object"]["field_ref"] = "B"
    if failure == "duplicate_object":
        other["observations"]["rows"][0]["object"]["field_ref"] = "A"
    elif failure == "duplicate_source":
        other["source_snapshot_ids"] = base["source_snapshot_ids"]
    elif failure == "different_unit":
        other["observations"]["columns"][0]["unit"] = "percent"
    else:
        other["data_kind"] = "synthetic"
    studies = [{"study_id": uuid4(), "design_version_id": uuid4(), "context_json": {}} for _ in range(2)]
    with pytest.raises(ValueError):
        combine_members(list(zip(studies, [base, other], strict=True)), {"scope_id": uuid4(), "scope_sha256": "x", "scope_json": {"definition": {}}}, "2025-05-01")


@pytest.mark.parametrize("defect", ["version", "design", "workspace", "omitted_anchor"])
def test_scope_members_require_exact_research_and_workspace(defect):
    """相同模板或显示名不能代替同一准确研究版本和授权工作区。"""
    from types import SimpleNamespace
    from modarchitect.training_scope import validate_members

    anchor_id, member_id = uuid4(), uuid4()
    anchor = {"design_id": uuid4(), "design_version_id": uuid4(), "context_json": {"application_origin": {"workspace": "A"}}}
    member = deepcopy(anchor)
    if defect == "version":
        member["design_version_id"] = uuid4()
    elif defect == "design":
        member["design_id"] = uuid4()
    elif defect == "workspace":
        member["context_json"]["application_origin"]["workspace"] = "B"
    service = SimpleNamespace(applied=lambda owner, identity, **kw: (anchor if identity == anchor_id else member, {}))
    with pytest.raises(ValueError):
        validate_members(service, object(), anchor_id, (member_id,) if defect == "omitted_anchor" else (anchor_id, member_id))
