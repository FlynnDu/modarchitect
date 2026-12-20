# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 12:58
# @Author  : Codex
# @File    : test_study_updates.py
"""既有成员授权、观测事件、真实后台和冻结的 PostgreSQL 联验。"""

from datetime import datetime, timedelta
import os
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from batch_shared_fixtures import HEADERS, SCOPE, post, research_client as research_client
from modarchitect.api import create_app
from modarchitect.persistence.base import internal_principal
from modarchitect.persistence.collection_tables import applications
from modarchitect.persistence.collection_task_store import CollectionTaskStore
from modarchitect.persistence.overview_store import current
from test_dataset_snapshot_prebuild import ready_client as ready_client, stored_counts
from test_independent_test_pipeline import get, implement_fields
from test_shared_collection_datasets import collect_model_inputs
from test_research_runtime import WORKER, ScientificRunner, calculate_next


@pytest.fixture
def active(ready_client, monkeypatch):
    """真实实施和范围，不用代次、成员或发布结果替身。"""
    client = ready_client
    _, ids, site = implement_fields(client, count=2)
    for field in (site, site + 1):
        collect_model_inputs(client, field)
    anchor = "/studies/" + ids[0]
    monkeypatch.setenv("MODARCHITECT_OVERVIEW_STUDIES", ids[0])
    for flag in ("READINESS_REFRESH", "READINESS_DIRECT", "GROWTH_DIRECT"):
        monkeypatch.setenv("MODARCHITECT_" + flag, "1")
    app = create_app(database_url=os.environ["MODARCHITECT_TEST_DATABASE_URL"],
                     api_key=HEADERS["X-Modarchitect-Api-Key"], authentication_mode="api_key")
    with TestClient(app) as enabled:
        assert get(enabled, anchor + "/published-overview", view="overview").json() == {"status": "pending_refresh"}
        scope = post(enabled, anchor + "/training-scope", {
            "study_ids": ids[:1], "independent_test_study_ids": ids[1:],
        }).raise_for_status().json()
        yield enabled, anchor, ids, scope


def test_registered_study_requires_published_generation_and_real_freeze(active, monkeypatch):
    """当前代次未发布、对不上或没有指定时拒绝，成功和重放共用一个冻结运行。"""
    client, anchor, ids, _ = active
    service = client.app.state.research_runtime.overviews
    read = anchor + "/published-overview"
    assert get(client, read, view="readiness").json() == {"status": "pending_refresh"}
    train = anchor + "/scope-training"
    with monkeypatch.context() as guard:
        from modarchitect.studies import ResearchStudies

        guard.setattr(ResearchStudies, "dataset_content", lambda *_a, **_kw: pytest.fail("用户直接请求构表"))
        assert post(client, anchor + "/datasets", {"use_collection_tasks": True}).status_code == 409
        assert get(client, anchor + "/training-readiness").status_code == 409
    assert post(client, train, {"expected_generation": 1}).status_code == 409
    assert service.dispatch()["status"] == "published"
    result = get(client, read, view="readiness").raise_for_status().json()
    assert result["data"]["dataset_summary"]["independent_test_rows"] == 12
    generation = result["generation"]
    assert get(client, anchor + "/training-scope").json()["overview_generation"] == generation
    assert post(client, train, {}).status_code == 409
    assert post(client, train, {"expected_generation": generation + 1}).status_code == 409
    assert stored_counts(client, anchor) == (0, 0, 0)
    body = {"expected_generation": generation}
    from modarchitect.study_loop import StudyCollectionLoop

    with monkeypatch.context() as scoped:
        scoped.setattr(StudyCollectionLoop, "readiness", lambda *_a, **_kw: pytest.fail("提交时重复构表"))
        accepted = post(client, train, body).raise_for_status().json()
    assert accepted["dataset_sha256"] == result["data"]["dataset_sha256"]
    assert accepted["overview_generation"] == generation
    assert stored_counts(client, anchor) == (1, 1, 1)
    assert post(client, train, body).status_code == 409
    assert stored_counts(client, anchor) == (1, 1, 1)
    finished, _ = calculate_next(client, ScientificRunner())
    assert finished["run_id"] == accepted["run_id"] and finished["status"] == "succeeded"
    dataset = anchor + "/datasets/" + accepted["dataset_snapshot_id"]
    frozen = get(client, dataset).raise_for_status().json()
    assert frozen["overview"]["generation"] == generation
    with monkeypatch.context() as guard:
        guard.setattr(StudyCollectionLoop, "readiness", lambda *_a, **_kw: pytest.fail("运行状态改变触发构表"))
        assert service.dispatch()["status"] == "idle"
        same = get(client, read, view="overview").raise_for_status().json()
        assert same["generation"] == generation
        assert same["data"]["readiness"]["can_submit_training"] is False
        assert same["data"]["readiness"]["built_at"] == result["data"]["built_at"]
        # 本例两地的季次均已结束。次日复核相同窗口时沿用发布材料，不创建新代。
        from modarchitect import study_overviews

        tomorrow = study_overviews.now() + timedelta(days=1)
        guard.setattr(study_overviews, "now", lambda: tomorrow)
        assert service.dispatch()["status"] == "idle"
        renewed = get(client, read, view="readiness").raise_for_status().json()
        assert renewed["generation"] == generation
        assert renewed["data"]["built_at"] == result["data"]["built_at"]
        assert renewed["data"]["checked_at"] > result["data"]["checked_at"]
    _, change = revision_case(client, ids[0], frozen)
    assert post(client, anchor + "/observation-revisions", {**change, "value": 7.0}).status_code == 201
    assert service.dispatch()["status"] == "published"
    revised = get(client, read, view="overview").raise_for_status().json()
    assert revised["generation"] == generation + 1
    assert revised["data"]["growth"]["dataset_card"]["has_newer_observations"] is True
    assert revised["data"]["readiness"]["can_submit_training"] is True
    assert get(client, dataset).json() == frozen
    assert post(client, anchor + "/runs", {"dataset_snapshot_id": accepted["dataset_snapshot_id"],
                                           "operation": "train"}).status_code == 409


def background_owner():
    """沿用测试企业范围构造内部调度上下文。"""
    return internal_principal({"source": SCOPE["provider_name"], "company_id": SCOPE["company_id"], "subject": "business_api"})


def published_content(client, identity):
    """独立读取隔离库已发布的全量内容，检查观测血缘。"""
    with client.app.state.research_runtime.designs.store.transaction(background_owner()) as tx:
        return tx.connection.scalar(select(current.c.content_json).where(current.c.study_id == UUID(identity)))


def revision_case(client, study_id, content):
    """由实际回执构造单个可修订字段，不传任务、日期或角色。"""
    submission = content["collection_submission_ids"][0]
    path = "/studies/%s/collection-submissions/%s" % (study_id, submission)
    record = get(client, path).raise_for_status().json()["records"][0]
    code = next(iter(record["measurements"]))
    return path, {"study_id": study_id, "submission_id": submission, "field_code": code,
                  "observation_id": record["source_observation_id"], "revision": 2,
                  "value": record["measurements"][code]["value"], "reason": "重新核对原始测量"}


def test_real_revision_event_invalidation_and_void(active, monkeypatch):
    """独立修订不派训。同值修订也留痕，作废后不得退回旧值。"""
    client, anchor, ids, _ = active
    dispatch = "/internal/v1/collection-calendar/overview-dispatch"
    assert client.post(dispatch).status_code in (401, 403)
    assert client.post(dispatch, headers=WORKER).raise_for_status().json()["status"] == "disabled"
    from modarchitect import study_loop_routes
    from modarchitect.persistence.base import now

    def verify(identity, *, purpose):
        assert identity == "987" and purpose == "overview"
        return now()

    monkeypatch.setattr(study_loop_routes, "require_collection_instance", verify)
    trigger = "/internal/v1/collection-calendar/trigger"
    body = {"purpose": "overview", "scheduler_instance_id": "987", "paginated": True}
    assert client.post(trigger, json=body).status_code in (401, 403)
    page = client.post(trigger, headers=WORKER, json=body).raise_for_status().json()
    assert page["items"][0]["status"] == "published" and page["next_after_study_id"] == ids[0]
    assert client.post(trigger, headers=WORKER, json=body).json()["items"][0]["status"] == "idle"
    assert client.post(trigger, headers=WORKER, json={**body, "after_study_id": ids[0]}).json()["done"]
    service = client.app.state.research_runtime.overviews
    read = anchor + "/published-overview"
    before = get(client, read, view="readiness").raise_for_status().json()
    overview = get(client, read, view="overview").raise_for_status().json()
    assert overview["data"]["readiness"] == before["data"] and overview["generation"] == before["generation"]
    assert set(overview["study_ids"]) == set(ids) and "can_start_training" not in overview["data"]["growth"]["training_card"]
    original = published_content(client, ids[0])
    path = anchor + "/observation-revisions"
    page = get(client, path).raise_for_status().json()
    assert len(page["items"]) == 48 and page["next"] is None
    assert page["scope_id"] == overview["scope_id"] and set(page["study_ids"]) == set(ids)
    assert get(client, path, company_id=2).status_code in (403, 404, 409)
    _, test = revision_case(client, ids[1], original["independent_test"])
    assert post(client, path, {**test, "scope_id": ids[0]}).status_code == 409
    test["scope_id"] = page["scope_id"]
    assert post(client, path, {**test, "study_id": ids[0]}).status_code in (404, 409, 422)
    assert post(client, path, {**test, "revision": 3}).status_code == 409
    assert post(client, path, {**test, "value": 5}).status_code == 201
    assert get(client, read, view="readiness").json() == {"status": "pending_refresh"}
    assert post(client, anchor + "/scope-training", {"expected_generation": before["generation"]}).status_code == 409
    assert stored_counts(client, anchor) == (0, 0, 0)
    assert service.dispatch()["status"] == "published"
    updated = get(client, read, view="readiness").json()
    assert updated["generation"] == before["generation"] + 1
    assert updated["data"]["dataset_sha256"] != before["data"]["dataset_sha256"]
    assert updated["data"]["training_input_sha256"] == before["data"]["training_input_sha256"]
    receipt, body = revision_case(client, ids[0], original)
    frozen = get(client, receipt).json()
    saved = post(client, path, body).raise_for_status().json()
    assert post(client, path, body).json() == saved
    assert post(client, path, {**body, "reason": "不同正文"}).status_code == 409
    assert service.dispatch()["status"] == "published"
    revised = get(client, read, view="readiness").json()
    assert revised["data"]["training_input_sha256"] != before["data"]["training_input_sha256"]
    assert get(client, receipt).json() == frozen
    assert post(client, path, {**body, "revision": 3, "value": None}).status_code == 201
    void = next(row for row in get(client, path).json()["items"] if row["submission_id"] == body["submission_id"])
    assert void["value"] is None and void["revision"] == 3
    assert service.dispatch()["status"] == "published"
    voided = get(client, read, view="readiness").json()
    assert voided["data"]["status"] != "ready"
    assert post(client, anchor + "/initial-training", {"expected_generation": voided["generation"]}).status_code == 409
    assert stored_counts(client, anchor) == (0, 0, 0)


def test_late_publish_cutoff_revoke_and_shutdown(active, monkeypatch):
    """构表过程中发生修订，晚到发布失效。跨企业、暂停成员和停刷都不能提交。"""
    from modarchitect import overview_refresh

    client, anchor, ids, _ = active
    runtime = client.app.state.research_runtime
    service = runtime.overviews
    owner = background_owner()
    read = anchor + "/published-overview"
    train = anchor + "/scope-training"
    assert service.dispatch()["status"] == "published"
    receipt, body = revision_case(client, ids[0], published_content(client, ids[0]))
    path = anchor + "/observation-revisions"
    first = post(client, path, {**body, "value": 5}).raise_for_status().json()
    build = overview_refresh.build_overview
    history = [first]

    def change_during_build(*args):
        """复现旧代计算完成但尚未发布时的新修订。"""
        result = build(*args)
        history.append(post(client, path, {**body, "revision": 3, "value": 7}).raise_for_status().json())
        return result

    with monkeypatch.context() as local:
        local.setattr(overview_refresh, "build_overview", change_during_build)
        assert service.dispatch()["status"] == "superseded"
    assert get(client, read, view="readiness").json() == {"status": "pending_refresh"}
    assert service.dispatch()["status"] == "published"
    latest = get(client, read, view="readiness").json()
    generation = {"expected_generation": latest["generation"]}
    assert latest["generation"] == 3
    code = body["field_code"]
    for change, expected in zip(history, [5, 7], strict=True):
        row = get(client, receipt).json()
        row.update(study_id=UUID(row["study_id"]), submission_id=UUID(row["submission_id"]))
        with service.store.transaction(owner) as tx:
            CollectionTaskStore.apply_revisions(tx, [row], datetime.fromisoformat(change["available_at"]))
        assert row["records"][0]["measurements"][code]["value"] == expected
    assert get(client, read, view="growth", company_id=2).status_code in (403, 404, 409)
    with monkeypatch.context() as local:
        local.setattr(service, "refresh", False)
        assert service.dispatch()["status"] == "disabled"
        assert post(client, train, generation).status_code == 409
    with monkeypatch.context() as local:
        local.setattr(runtime, "overview_studies", frozenset())
        assert post(client, train, {}).status_code == 409
    with service.store.transaction(owner) as tx:
        tx.connection.execute(update(applications).where(applications.c.study_id == UUID(ids[1])).values(status="paused"))
    assert get(client, read, view="growth").status_code == 409
    assert post(client, train, generation).status_code == 409
    assert post(client, path, {**body, "revision": 4}).status_code == 409
    assert stored_counts(client, anchor) == (0, 0, 0)


def test_observation_binding_has_no_collection_side_effects(ready_client, monkeypatch):
    """按明确版本和用途绑定，不给旧日历、计划或执行索引写入任何占位记录。"""
    from uuid import uuid4
    from batch_shared_fixtures import binding, publish
    from modarchitect.persistence.collection_tables import events, execution_index, plans, tasks
    from modarchitect.persistence.schema import studies

    saved, version = publish(ready_client)
    study = binding(saved, version)
    for item in study["collection_locations"]:
        item.pop("collectors")
    payload = {"workspace_id": "31", "mode": "observations", "study": study}
    path = "/studies/bind"
    key = str(uuid4())
    study["dataset_role"] = "independent_test"
    monkeypatch.setenv("MODARCHITECT_BIND_VERSIONS", "")
    assert post(ready_client, path, payload, key=key).status_code == 403
    monkeypatch.setenv("MODARCHITECT_BIND_VERSIONS", f'{uuid4()}, {study["design_version_id"]} ')
    receipt = path + "/receipt"
    assert post(ready_client, receipt, payload, key=key).status_code == 404
    bound = post(ready_client, path, payload, key=key).raise_for_status().json()
    assert bound["dataset_role"] == "independent_test" and bound["revision"] == 1
    assert bound["workspace_id"] == "31" and bound["mode"] == "observations"
    for field in ("provider_name", "company_id", "site_id", "entity_id", "entity_info_id"):
        assert bound["study"]["business_context"][field] == study[field]
    assert post(ready_client, path, payload, key=key).json() == bound
    assert post(ready_client, receipt, payload, key=key).raise_for_status().json() == bound
    assert post(ready_client, receipt, payload, key=str(uuid4())).status_code == 404
    changed = {**payload, "study": {**study, "harvest_date": "2025-08-03"}}
    assert post(ready_client, receipt, changed, key=key).status_code == 409
    assert post(ready_client, receipt, {**payload, "workspace_id": "32"}, key=key).status_code == 409
    assert post(ready_client, receipt, payload, key=key, company=2).status_code in (403, 404, 422)
    monkeypatch.setenv("MODARCHITECT_BIND_VERSIONS", "")
    assert post(ready_client, receipt, payload, key=key).status_code == 403
    monkeypatch.setenv("MODARCHITECT_BIND_VERSIONS", study["design_version_id"])
    assert post(ready_client, path, {**payload, "workspace_id": "32"}, key=key).status_code == 409
    study["dataset_role"] = "train"
    assert post(ready_client, receipt, payload, key=key).status_code == 409
    assert post(ready_client, path, payload, key=key).status_code == 409
    study.pop("dataset_role")
    assert post(ready_client, path, payload).status_code == 422
    identity = UUID(bound["study"]["study_id"])
    assert post(ready_client, "/studies/%s/collection-plan" % identity, {}).status_code == 409
    with ready_client.app.state.research_runtime.designs.store.transaction(background_owner()) as tx:
        rows = tx.connection.scalars(select(studies.c.study_id).where(studies.c.design_id == UUID(saved["design_id"])))
        assert list(rows) == [identity]
        for table in (plans, tasks, events, applications, execution_index):
            assert not tx.connection.scalar(select(table.c.study_id).where(table.c.study_id == identity))

def test_unscheduled_design_save_publish_and_bind(ready_client, monkeypatch):
    """真实保存、恢复、发布和绑定不依赖排班。关闭时仍可回读，旧实施拒绝接管。"""
    from uuid import uuid4
    from batch_shared_fixtures import binding, plan_case
    from modarchitect.contracts.research.drafts import draft_file

    client = ready_client
    plan = plan_case()
    old = plan.copy()
    refs = [{key: row[key] for key in ("item_code", "item_version")} for row in plan.pop("collection_plan")]
    for key in ("observation_windows", "collection_timing"):
        plan.pop(key)
    plan.update(design_mode="observations", dataset_policy={
        "version": "1.0", "dictionary_version": "2.0.0-draft.3", "row_unit": "point_day",
        "time_basis": "same_day", "invalid_rows": "reject", "item_refs": refs,
    }, observation_alignment={"version": "1.0", "incomplete_rows": "reject"})
    request = str(uuid4())
    configuration = post(client, "/configurations/draft", plan).raise_for_status().json()
    payload = {"configuration": configuration, **SCOPE}
    assert post(client, "/design-saves", payload, key=request).status_code == 403
    monkeypatch.setenv("MODARCHITECT_OBSERVATION_DESIGNS", "1")
    assert post(client, "/configurations/check", configuration).raise_for_status().json()["valid"]
    validation = post(client, "/plans/validate", plan).raise_for_status().json()
    assert validation["plan_sha256"] and len(validation["collection_requirements"]) == len(refs)
    historical = post(client, "/design-saves", {**SCOPE, "configuration": draft_file(old)}, key=str(uuid4())).raise_for_status().json()
    history_path = "/design-drafts/" + historical["design_id"]
    version = {"expected_revision": historical["revision"]}
    original = post(client, history_path + "/publish", version).raise_for_status().json()
    switch = {**payload, **version, "design_id": historical["design_id"]}
    assert post(client, "/design-saves", switch, key=str(uuid4())).status_code == 409
    assert get(client, history_path).json()["configuration"]["definition"] == old
    assert post(client, history_path + "/publish", version).json() == original
    assert not {"design_mode", "dataset_policy"} & original["definition"]["research_plan"].keys()
    for change in ({"design_mode": "unknown"}, {"collection_plan": []}, {"collection_timing": {"version": "2.0"}},
                   {"crop_code": None}, {"dataset_policy": {**plan["dataset_policy"], "item_refs": refs[:1]}}):
        invalid = {**payload, "configuration": draft_file({**plan, **change})}
        assert post(client, "/design-saves", invalid).status_code in (400, 422)
    saved = post(client, "/design-saves", payload, key=request).raise_for_status().json()
    assert get(client, "/design-saves/" + request).json() == saved
    assert post(client, "/design-saves", payload, key=request).json() == saved
    path = "/design-drafts/" + saved["design_id"]
    assert get(client, path).json()["configuration"]["definition"] == plan
    body = {"expected_revision": saved["revision"]}
    published = post(client, path + "/publish", body).raise_for_status().json()
    assert post(client, path + "/publish", body).json() == published
    frozen = published["definition"]["research_plan"]
    assert frozen["dataset_policy"]["item_refs"] == refs
    assert not {"collection_plan", "collection_timing", "observation_windows"} & frozen.keys()
    study = binding({**saved, "configuration": {"definition": old}}, published)
    for row in study["collection_locations"]:
        row.pop("collectors")
    study["dataset_role"] = "train"
    assert post(client, "/studies", study).status_code == 409
    monkeypatch.setenv("MODARCHITECT_BIND_VERSIONS", published["design_version_id"])
    bound = post(client, "/studies/bind", {"study": study, "workspace_id": "31", "mode": "observations"})
    assert bound.status_code == 201, bound.text
    monkeypatch.delenv("MODARCHITECT_OBSERVATION_DESIGNS")
    assert post(client, path + "/publish", body).json() == published
