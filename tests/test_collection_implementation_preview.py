# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 20:00
# @Author  : Codex
# @File    : test_collection_implementation_preview.py
"""实际人员分派、无写入预览、摘要确认与本地映射资格边界。"""

from copy import deepcopy
from uuid import uuid4

import pytest

from test_collection_tasks_api import maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_direct_business_application import direct as direct, preview_and_bind, open_calendar
from test_research_application_portal import BASE, WRITE, portal as portal
from test_study_collection_loop import _record_exchange


def assigned_payload(direct):
    """为每项每个位置指定实际人员，沿真实需求构造任务绑定。"""
    client, saved, _, original = direct
    body = deepcopy(original)
    for item in body["collection_locations"]:
        item["collectors"] = [{"point_ref": point, "collector_ref": "business-collector-A"} for point in item["point_refs"]]
    _, payload = preview_and_bind(client, saved, body)
    return client, saved, payload


def test_preview_is_read_only_paginated_and_matches_actual_calendar(direct):
    """预览全量同一摘要，确认后数量、位置及真实任务人员一致。"""
    client, saved, payload = assigned_payload(direct)
    path = BASE + "/plans/" + saved["design_id"] + "/collection-preview"
    assert client.get(BASE).json()["items"] == []
    first = client.post(path + "?limit=7", headers=WRITE, json=payload).raise_for_status().json()
    assert first["total"] == 40 and first["manual_count"] == 40 and first["automatic_count"] == 0
    assert first["model_data_coverage"]["planned_rows"] == first["model_data_coverage"]["complete_rows"] == 20
    assert first["model_data_coverage"]["incomplete_rows"] == 0
    assert first["creates_records"] is False and len(first["items"]) == 7 and first["has_more"]
    collected = []
    for offset in range(0, first["total"], 7):
        page = client.post(path + "?limit=7&offset=" + str(offset), headers=WRITE, json=payload).raise_for_status().json()
        assert page["preview_sha256"] == first["preview_sha256"]
        assert page["model_data_coverage"] == first["model_data_coverage"]
        collected.extend(page["items"])
    assert len(collected) == 40 and {row["collector_ref"] for row in collected} == {"business-collector-A"}
    assert client.get(BASE).json()["items"] == []
    payload["preview_sha256"] = first["preview_sha256"]
    result, prefix, rows = open_calendar(client, saved, payload)
    assert result["application"]["settings_json"]["occurrence_count"] == len(collected)
    assert len(rows) == 40
    detail = client.get(prefix + "/collection-tasks/" + rows[0]["task_id"]).raise_for_status().json()
    assert detail["collector_ref"] == "business-collector-A"


def test_changed_preview_or_conflicting_point_personnel_cannot_write(direct):
    """变更人员后旧摘要不能下达，跨规则人员不能违背逐点封存。"""
    client, saved, payload = assigned_payload(direct)
    path = BASE + "/plans/" + saved["design_id"]
    preview = client.post(path + "/collection-preview", headers=WRITE, json=payload).raise_for_status().json()
    wrong = deepcopy(payload)
    wrong["collection"]["bindings"][0]["collector_ref"] = "different-person"
    assert client.post(path + "/collection-preview", headers=WRITE, json=wrong).status_code == 422
    for item in payload["study"]["collection_locations"]:
        for person in item.get("collectors", ()):
            person["collector_ref"] = "different-person"
    for binding in payload["collection"]["bindings"]:
        binding["collector_ref"] = "different-person"
    payload["preview_sha256"] = preview["preview_sha256"]
    response = client.post(path + "/activate", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload)
    assert response.status_code == 409 and client.get(BASE).json()["items"] == []


def test_formal_business_requirements_preview_and_implementation_share_the_contract(direct):
    """正式服务Key可完整预览与实施，工作区Cookie不能冒充企业接口。"""
    from modarchitect.contracts.research.drafts import draft_file

    client, saved, payload = assigned_payload(direct)
    client.app.state.authentication_mode = "api_key"
    headers = {"X-Modarchitect-Api-Key": AUTH["X-MLGrowth-Business-Key"]}
    definition = deepcopy(saved["configuration"]["definition"])
    definition["business_context"]["provider_name"] = "engineering"
    source = client.post("/api/v1/research/design-saves", headers={**headers, "Idempotency-Key": str(uuid4())},
                         json={"configuration": draft_file(definition), "provider_name": "engineering", "company_id": 1}).raise_for_status().json()
    published = client.post("/api/v1/research/design-drafts/" + source["design_id"] + "/publish", headers=headers,
                            params={"provider_name": "engineering", "company_id": 1}, json={"expected_revision": source["revision"]}).raise_for_status().json()
    payload["study"].update(design_id=source["design_id"], design_version_id=published["design_version_id"], provider_name="engineering")
    # 新版本规则身份不依赖方案UUID，几何和逐点人员保持准确原合同。
    response = client.post("/api/v1/research/studies/collection-requirements", headers=headers, json=payload["study"]).raise_for_status()
    _record_exchange("POST", "/api/v1/research/studies/collection-requirements", payload["study"], response)
    required = response.json()
    assert required["design_id"] == source["design_id"]
    assert client.post("/api/v1/research/studies/collection-preview", json=payload).status_code == 401
    assert client.post("/api/v1/research/studies/collection-preview", headers=headers, json=payload).status_code == 422
    assert {rule["rule_code"] for rule in required["manual_rules"]} == {row["rule_code"] for row in payload["collection"]["bindings"]}
    for binding in payload["collection"]["bindings"]:
        binding["field_ref"] = required["objects"][0]["object"]["field_ref"]
    response = client.post("/api/v1/research/studies/collection-preview", headers=headers, json=payload)
    assert response.status_code == 200, response.text
    _record_exchange("POST", "/api/v1/research/studies/collection-preview", payload, response)
    preview = response.json()
    assert client.post("/api/v1/research/studies/collection-preview?provider_name=engineering&company_id=2", headers=headers, json=payload).status_code == 422
    payload["preview_sha256"] = preview["preview_sha256"]
    response = client.post("/api/v1/research/studies/implement", headers={**headers, "Idempotency-Key": str(uuid4())}, json=payload).raise_for_status()
    _record_exchange("POST", "/api/v1/research/studies/implement", payload, response)
    result = response.json()
    assert result["application"]["settings_json"]["occurrence_count"] == preview["total"]


def test_local_form_defaults_are_shared_across_plans_and_versions_in_private_mode(direct, monkeypatch):
    """统一默认值不随方案版本变化，原访问和执行边界保留。"""
    from modarchitect.contracts.research.business_context import DirectStudyStart

    client, saved, version, body = direct
    initial = DirectStudyStart.model_validate({**body, "design_id": str(uuid4()), "design_version_id": str(uuid4())})
    client.app.state.implementation_defaults = initial
    path = BASE + "/plans/" + saved["design_id"]
    response = client.get(path).raise_for_status()
    assert response.headers["cache-control"] == "no-store"
    expected = initial.model_dump(mode="json", exclude={"design_id", "design_version_id", "collection_locations"})
    assert response.json()["implementation_defaults"] == expected
    assert client.get(BASE).raise_for_status().json()["items"] == []
    another = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                          json={"definition": saved["configuration"]["definition"]}).raise_for_status().json()
    client.post("/api/v1/workspace/plans/" + another["design_id"] + "/publish", headers=WRITE,
                json={"expected_revision": another["revision"]}).raise_for_status()
    assert client.get(BASE + "/plans/" + another["design_id"]).raise_for_status().json()["implementation_defaults"] == expected
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "0")
    assert "implementation_defaults" not in client.get(path).raise_for_status().json()
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "1")
    client.cookies.clear()
    client.get("/api/v1/workspace/session").raise_for_status()
    assert client.get(path).status_code == 404


def test_engineering_qualification_is_exact_and_never_opens_business_execution(direct, monkeypatch):
    """真实草稿行仅在受控本地指纹匹配时获得模拟资格，改字段和正式业务均不放行。"""
    from modarchitect.collection_execution import execution_rows
    from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore

    client, _, _, _ = direct
    engine = client.app.state.research_runtime.designs.store.engine
    rows = [dict(row) for row in CollectionCatalogStore(engine).read(["sampling_indicator:canopy_cover@1.1.0"])
            if row["item_code"] == "manual_obs_potato"]
    assert len(rows) == 1 and not rows[0]["eligible_for_new_plan"]
    context = {"business_binding": {"name": "simulation"}, "evidence_kind": "engineering_simulation"}
    qualified = execution_rows(rows, context)
    assert qualified[0]["eligible_for_new_plan"] and qualified[0]["state"] == rows[0]["state"]
    assert qualified[0]["execution_evidence"]["kind"] == "engineering_simulation"
    assert not execution_rows(rows, {**context, "evidence_kind": "business"})[0]["eligible_for_new_plan"]
    changed = [{**rows[0], "unit_code": "unknown"}]
    assert not execution_rows(changed, context)[0]["eligible_for_new_plan"]
    rejected = [{**rows[0], "binding_state": "rejected"}]
    assert not execution_rows(rejected, context)[0]["eligible_for_new_plan"]
    monkeypatch.delenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION")
    assert not execution_rows(rows, context)[0]["eligible_for_new_plan"]


@pytest.mark.parametrize("failure", ["unknown_point", "duplicate_point", "blank_collector"])
def test_invalid_point_personnel_are_rejected_before_preview(direct, failure):
    """人员必须准确对应已接入的位置，不接受空人或重复绑定。"""
    client, saved, payload = assigned_payload(direct)
    item = payload["study"]["collection_locations"][0]
    if failure == "unknown_point":
        item["collectors"][0]["point_ref"] = "UNKNOWN"
    elif failure == "duplicate_point":
        item["collectors"].append(deepcopy(item["collectors"][0]))
    else:
        item["collectors"][0]["collector_ref"] = " "
    response = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=payload["study"])
    assert response.status_code == 422 and client.get(BASE).json()["items"] == []


def test_plan_person_is_a_default_and_direct_implementation_can_explicitly_reassign(direct):
    """本次人员替换不改原计划，任务和预览均使用显式选择。"""
    client, saved, _, original = direct
    definition = deepcopy(saved["configuration"]["definition"])
    for setting in definition["collection_plan"]:
        setting.update(assignment="specified_collector", collector_ref="planned-person")
    source = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": definition}).raise_for_status().json()
    version = client.post("/api/v1/workspace/plans/" + source["design_id"] + "/publish", headers=WRITE, json={"expected_revision": source["revision"]}).raise_for_status().json()
    body = {**original, "design_id": source["design_id"], "design_version_id": version["design_version_id"]}
    _, payload = preview_and_bind(client, source, body)
    for binding in payload["collection"]["bindings"]:
        binding["collector_ref"] = "selected-person"
    path = BASE + "/plans/" + source["design_id"] + "/collection-preview"
    preview = client.post(path, headers=WRITE, json=payload).raise_for_status().json()
    assert {row["collector_ref"] for row in preview["items"]} == {"selected-person"}
    assert client.get(BASE + "/plans/" + source["design_id"]).json()["definition"]["collection_plan"][0]["collector_ref"] == "planned-person"
    payload["collection"]["bindings"][0]["collector_ref"] = "another-person"
    assert client.post(path, headers=WRITE, json=payload).status_code == 422
