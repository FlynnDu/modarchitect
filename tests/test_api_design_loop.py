# -*- coding: utf-8 -*-
# @Time    : 2026/11/16 21:14
# @Author  : Codex
# @File    : test_api_design_loop.py
"""按业务转接文档验证开放设计、正式检查保存及重新查询的完整链路。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from modarchitect.api import create_app
from modarchitect.catalog import component
from modarchitect.collection_catalog import plan_selection
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.plans import ResearchPlan
from modarchitect.system_inputs import seal_input_sources
from modarchitect.validation import check_definition, compile_plan

API = "/api/v1/research"
ROOT = Path(__file__).parents[1]


def test_pending_indicator_survives_draft_and_requires_binding_at_confirmation():
    """未接入的卫星指标保留取数属性，完整检查拦截，报告归组保留该指标。"""
    catalog = "/api/v1/model-center"
    key = "variable_source:sentinel2_ndre_neighborhood@1.0.0"
    with TestClient(create_app()) as client:
        templates = json.loads((ROOT / "modarchitect/contracts/study-templates-archive-v4.json").read_bytes())
        plan = next(row["definition"] for row in templates if row["id"] == "soil-weather-satellite-lai")
        plan["crop_code"] = "maize"
        configured = client.post(catalog + "/research-inputs/configure", json={
            "key": key, "selectors": {"spatial_aggregation": "median"},
        }).raise_for_status().json()
        code = configured["variable"]["code"]
        plan["variables"].append(configured["variable"])
        plan["collection_requirements"].append(configured["requirement"])
        plan["pending_input_bindings"] = [code]
        draft = client.post("/designer/validate", json=plan).raise_for_status().json()
        restored = client.post("/designer/import", json=draft["configuration"]).raise_for_status().json()
        assert restored["configuration"]["definition"]["pending_input_bindings"] == [code]
        issue = restored["check"]["issues"][0]
        assert issue["type"] == "pending_input_binding"
        assert issue["path"] == ["variables", len(plan["variables"]) - 1]
        with pytest.raises(ValueError, match="waiting for a model input"):
            compile_plan(ResearchPlan.model_validate(plan), adopted=True)

        target_plan = deepcopy(plan)
        target = client.post(catalog + "/research-inputs/configure", json={
            "key": "sampling_indicator:height_cm@1.0.0", "role": "target",
        }).raise_for_status().json()
        target_plan["variables"].append(target["variable"])
        target_plan["collection_requirements"].append(target["requirement"])
        target_plan["pending_input_bindings"] = ["height_cm"]
        target_plan["evaluation"]["target_codes"] = []
        assert client.post("/designer/validate", json=target_plan).raise_for_status().json()["check"]["issues"][0]["type"] == "pending_input_binding"

        del plan["pending_input_bindings"]
        plan["report"] = {"schema_version": "1.0", "summaries": [{"variable_code": code, "operation": "mean", "period": "week"}]}
        assert client.post("/designer/validate", json=plan).raise_for_status().json()["check"]["valid"]
        assert "pending_input_bindings" not in ResearchPlan.model_validate(plan).model_dump(mode="json")
        assert code not in plan["input_recipes"]["regression_config"]["value"]["features"]
        assert any(item.key == key and item.source_binding.selectors == {"spatial_aggregation": "median"}
                   for item in plan_selection(plan).indicators)


def all_indicator_design(client: TestClient) -> dict:
    """从公开目录为每个已启用变量选一个准确的观测合同。"""
    plan = json.loads((ROOT / "modarchitect/web/designer/system-study.json").read_bytes())["definition"]
    catalog = client.get("/api/v1/model-center/research-inputs").json()
    plan["schema_version"] = "1.5"
    plan["name"] = "多来源指标联合研究（设计验收）"
    plan["variables"], plan["collection_requirements"] = [], []
    adopted_codes = set()
    for entry in (item for item in catalog["items"] if item["selectable"]):
        code = entry["variable"]["code"]
        if code in adopted_codes:
            continue
        selectors = {key: value["enum"][0] for key, value in entry["source"]["selection_schema"]["properties"].items()}
        result = client.post("/api/v1/model-center/research-inputs/configure", json={"key": entry["key"], "selectors": selectors, "role": "target" if code == "lai" else "covariate"})
        assert result.status_code == 200, result.text
        configured = result.json()
        plan["variables"].append(configured["variable"])
        plan["collection_requirements"].append(configured["requirement"])
        adopted_codes.add(code)
    codes = [item["code"] for item in plan["variables"]]
    assert len(set(codes)) == len(codes) == 137
    for recipe in plan["input_recipes"].values():
        if recipe["kind"] == "observations":
            recipe["variable_codes"] = codes
        else:
            recipe["value"] = {"features": [code for code in codes if code != "lai"], "targets": ["lai"], "training_end": "2026-05-10"}
    plan["evaluation"]["target_codes"] = ["lai"]
    return plan


def deferred_model_design(plan: dict) -> dict:
    """保留真实时序端口，未来资料使用typed deferred引用，不伪装成普通表。"""
    draft = deepcopy(plan)
    model = component("lstm", 1).definition
    node = draft["composition"]["nodes"][0]
    node["component"] = {"code": model.code, "revision": 1}
    setting = next(binding["source"]["port"] for binding in node["bindings"] if binding["port"] == "request")
    dataset = next(port for port in model.inputs if port.code == "dataset")
    draft["composition"]["inputs"].append({"code": "sequence_data", "name": "时序资料（待接入）", "data_type": dataset.data_type.model_dump(mode="json"), "role": "context"})
    draft["input_recipes"]["sequence_data"] = {"kind": "deferred", "variable_codes": ["temperature_mean_daily", "lai"]}
    request = next(port for port in model.inputs if port.code == "request")
    next(port for port in draft["composition"]["inputs"] if port["code"] == setting)["data_type"] = request.data_type.model_dump(mode="json")
    draft["input_recipes"][setting]["value"] = {"features": ["temperature_mean_daily"], "target": "lai", "cutoff": "2026-05-10T23:59:59+08:00", "seed": 17}
    node["bindings"] = [{"port": "request", "source": {"node": None, "port": setting}}, {"port": "dataset", "source": {"node": None, "port": "sequence_data"}}]
    for port in list(draft["composition"]["inputs"]):
        if port["code"] not in {setting, "sequence_data"}:
            draft["composition"]["inputs"].remove(port)
            del draft["input_recipes"][port["code"]]
    draft["composition"]["outputs"] = [{"code": port.code, "source": {"node": node["code"], "port": port.code}} for port in model.outputs]
    return draft


def test_design_accepts_all_indicators_and_future_typed_model_but_execution_refuses() -> None:
    """设计未要求取数和制品就绪；运行边界继续拒绝计划来源及待实现适配。"""
    with TestClient(create_app()) as client:
        plan = all_indicator_design(client)
    assert check_definition(plan)["valid"]
    future = deferred_model_design(plan)
    assert check_definition(future)["valid"], check_definition(future)
    with pytest.raises(ValueError, match="adapter|field-season"):
        compile_plan(ResearchPlan.model_validate(future))
    source = next(requirement for requirement in plan["collection_requirements"] if requirement["variable_code"] == "height_cm")
    variable = next(item for item in plan["variables"] if item["code"] == source["variable_code"])
    table = {"columns": [{"code": variable["code"], "name": variable["name"], "unit": variable["unit"], "value_kind": "observed"}], "rows": [{"object": {"field_ref": "test", "crop_code": "potato", "season_ref": "2026"}, "business_date": "2026-05-01", "values": {variable["code"]: 0.5}}], "source_sha256": ["0" * 64]}
    manifest = seal_input_sources(plan, table, "user_supplied", "acceptance")
    assert manifest["sha256"]


@pytest.fixture
def business_client():
    """复用已确认的隔离库，以业务Key访问独立的随机验收企业范围。"""
    database = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not database:
        pytest.skip("An isolated PostgreSQL database is required")
    scope = {"provider_name": "design-loop-" + uuid4().hex[:10], "company_id": 1}
    with TestClient(create_app(database_url=database, api_key="design-loop-only", authentication_mode="api_key")) as client:
        client.headers["X-Modarchitect-Api-Key"] = "design-loop-only"
        yield client, scope


def confirmed_collection_items(items: list[dict]) -> list[dict]:
    """人工项明确采用固定间隔和模拟采集人员，自动项仍由平台调度。"""
    return [{"item_code": item["item_code"], "item_version": item["item_version"],
             **({"interval_days": 3, "assignment": "specified_collector", "collector_ref": "design-loop-collector"}
                if not item["is_automatic"] else {})} for item in items]


def test_pending_indicator_can_be_saved_as_draft_and_report_still_gets_collection_item(business_client):
    """草稿可重开待绑定指标，正式发布受阻，改为汇总后按真实目录生成卫星采集项。"""
    client, scope = business_client
    plan = client.get(API + "/study-templates/soil-weather-lai").raise_for_status().json()["definition"]
    plan["crop_code"] = "maize"
    key = "variable_source:sentinel2_ndre_neighborhood@1.0.0"
    configured = client.post("/api/v1/model-center/research-inputs/configure", json={
        "key": key, "selectors": {"spatial_aggregation": "median"},
    }).raise_for_status().json()
    code = configured["variable"]["code"]
    plan["variables"].append(configured["variable"])
    plan["collection_requirements"].append(configured["requirement"])
    plan["pending_input_bindings"] = [code]
    form = client.post(API + "/configurations/draft", json=plan).raise_for_status().json()
    response = client.post(API + "/design-drafts", params=scope, headers={"Idempotency-Key": str(uuid4())}, json=form)
    assert response.status_code == 201, response.text
    saved = response.json()
    path = API + "/design-drafts/" + saved["design_id"]
    reopened = client.get(path, params=scope).raise_for_status().json()
    assert reopened["configuration"]["definition"]["pending_input_bindings"] == [code]
    assert client.post(path + "/check", params=scope).raise_for_status().json()["issues"][0]["type"] == "pending_input_binding"
    assert client.post(path + "/publish", params=scope, json={"expected_revision": saved["revision"]}).status_code == 422

    del plan["pending_input_bindings"]
    plan["report"] = {"schema_version": "1.0", "summaries": [{"variable_code": code, "operation": "mean", "period": "week"}]}
    selection = plan_selection(plan).model_dump(mode="json")
    result = client.post("/api/v1/model-center/collection-items/resolve", json=selection).raise_for_status().json()
    assert result["unresolved"] == []
    items = [item for category in result["categories"] for item in category["items"]]
    satellite = next(item for item in items if item["item_code"] == "third_party_satellite")
    assert satellite["is_automatic"] and any(indicator["key"] == key for indicator in satellite["indicators"])
    plan["collection_plan"] = confirmed_collection_items(items)
    complete = client.post(API + "/configurations/draft", json=plan).raise_for_status().json()
    client.put(path, params=scope, json={"expected_revision": saved["revision"], "configuration": complete}).raise_for_status()
    assert client.post(path + "/check", params=scope).raise_for_status().json()["valid"]


def test_study_versions_are_assigned_and_reserved_per_design(business_client) -> None:
    """名称随准确快照固定，改稿不改变已应用版本。"""
    client, scope = business_client
    template = client.get(API + "/study-templates/soil-weather-lai").raise_for_status().json()["definition"]
    template["crop_code"] = "maize"
    preview = client.post("/api/v1/model-center/collection-items/resolve", json=plan_selection(template).model_dump(mode="json")).raise_for_status().json()
    assert preview["unresolved"] == []
    template["collection_plan"] = confirmed_collection_items([item for category in preview["categories"] for item in category["items"]])
    draft_file = client.post(API + "/configurations/draft", json=template).json()

    def save(body: dict, key: str | None = None):
        """用业务保存协议持久化当前草稿。"""
        return client.post(API + "/design-saves", headers={"Idempotency-Key": key or str(uuid4())}, json={**scope, **body})

    receipt = save({"configuration": draft_file}).raise_for_status().json()
    path = API + "/design-drafts/" + receipt["design_id"]

    def publish(revision):
        """确认待应用方案的实际版本。"""
        return client.post(path + "/publish", params=scope, json={"expected_revision": revision}).raise_for_status().json()

    original = publish(1)
    assert original["version_name"] == "1.0.0"
    assert original["definition"]["research_plan"]["layout"]["study_template"] == template["layout"]["study_template"]
    assert publish(1) == original
    template["name"] = "修改后的农学方案"
    changed = client.post(API + "/configurations/draft", json=template).json()
    opened = client.post(API + "/design-versions/" + original["design_version_id"] + "/drafts", params=scope,
                         headers={"Idempotency-Key": str(uuid4())}).raise_for_status().json()
    update = {"design_id": receipt["design_id"], "expected_revision": opened["revision"], "configuration": changed}
    invalid = save({**update, "version_name": "两行\n版本"})
    assert invalid.status_code == 422 and invalid.json()["issues"][0]["path"][-1] == "version_name"
    occupied = save({**update, "version_name": "1.0.0"})
    assert occupied.status_code == 409 and occupied.json()["issues"][0]["path"] == ["version_name"]

    key = str(uuid4())
    second = save({**update, "version_name": " 春季采样基线 "}, key).raise_for_status().json()
    assert save({**update, "version_name": " 春季采样基线 "}, key).json() == second
    confirm = publish(second["revision"])
    assert confirm["version_name"] == "春季采样基线"
    assert confirm["design_version_id"] != original["design_version_id"]
    assert client.get(path, params=scope).json()["latest_version"]["version_name"] == "春季采样基线"
    assert client.get(API + "/design-versions/" + original["design_version_id"] + "/configuration", params=scope).status_code == 200

    custom = save({"configuration": changed, "version_name": "春季采样基线"}).raise_for_status().json()
    own_version = client.post(API + "/design-drafts/" + custom["design_id"] + "/publish", params=scope,
                              json={"expected_revision": custom["revision"]}).raise_for_status().json()
    assert own_version["version_name"] == confirm["version_name"]
    opened = client.post(API + "/design-versions/" + confirm["design_version_id"] + "/drafts", params=scope,
                         headers={"Idempotency-Key": str(uuid4())}).raise_for_status().json()
    update["expected_revision"] = opened["revision"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        changes = list(pool.map(lambda name: save({**update, "version_name": name}), ("处理组 A", "处理组 B")))
    assert sorted(response.status_code for response in changes) == [200, 409]
    current = client.get(path, params=scope).json()
    assert current["version_name"] in {"处理组 A", "处理组 B"}
    template["question"] = "评估不同地块上的泛化效果"
    next_file = client.post(API + "/configurations/draft", json=template).json()
    cleared = save({**update, "expected_revision": current["revision"], "configuration": next_file,
                    "version_name": None}).raise_for_status().json()
    assert publish(cleared["revision"])["version_name"] == "1.0.2"
    old = client.get(API + "/design-versions/" + original["design_version_id"], params=scope).raise_for_status().json()
    assert old == original
    assert client.get(path, params={**scope, "company_id": 2}).status_code == 404


@pytest.mark.parametrize("future_model", [False, True])
def test_check_save_query_and_graph_references_share_one_validated_definition(business_client, future_model: bool) -> None:
    """正式保存重验，错误不落库，成功回执可重放，查询可复原全部节点和连线。"""
    client, scope = business_client
    templates = client.get(API + "/study-templates")
    assert templates.status_code == 200 and len(templates.json()["items"]) == 24
    assert client.get(API + "/study-templates/soil-weather-lai").status_code == 200
    plan = all_indicator_design(client)
    if future_model:
        plan = deferred_model_design(plan)
    plan["responsible_user_id"] = "9007199254740993"
    configuration = client.post(API + "/configurations/draft", json=plan).json()
    checked = client.post(API + "/configurations/check", json=configuration)
    assert checked.status_code == 200 and checked.json()["valid"], checked.text
    pending = deepcopy(plan)
    parameter_port = next(binding["source"]["port"] for binding in pending["composition"]["nodes"][0]["bindings"] if binding["port"] == "request")
    pending["input_recipes"][parameter_port] = {"kind": "deferred"}
    pending_file = client.post(API + "/configurations/draft", json=pending).json()
    pending_check = client.post(API + "/configurations/check", json=pending_file).json()
    assert not pending_check["valid"] and pending_check["issues"][0]["type"] == "incomplete_configuration"
    pending_key = str(uuid4())
    pending_save = client.post(API + "/design-saves", headers={"Idempotency-Key": pending_key}, json={**scope, "configuration": pending_file})
    assert pending_save.status_code == 422 and pending_save.json()["issues"] == pending_check["issues"]
    assert client.get(API + "/design-saves/" + pending_key, params=scope).status_code == 404
    unregistered = deepcopy(plan)
    index = next(i for i, item in enumerate(unregistered["collection_requirements"])
                 if item["variable_code"] == "temperature_mean_daily")
    unregistered["collection_requirements"][index].pop("catalog_binding")
    unregistered_file = client.post(API + "/configurations/draft", json=unregistered).json()
    unregistered_check = client.post(API + "/configurations/check", json=unregistered_file).json()
    assert unregistered_check["issues"][0]["type"] == "unregistered_indicator"
    assert unregistered_check["issues"][0]["path"] == ["collection_requirements", index, "catalog_binding"]
    unregistered_key = str(uuid4())
    rejected_indicator = client.post(API + "/design-saves", headers={"Idempotency-Key": unregistered_key}, json={**scope, "configuration": unregistered_file})
    assert rejected_indicator.status_code == 422
    assert rejected_indicator.json()["issues"] == unregistered_check["issues"]
    assert client.get(API + "/design-saves/" + unregistered_key, params=scope).status_code == 404
    if not future_model:
        overlap = deepcopy(plan)
        request = next(recipe for recipe in overlap["input_recipes"].values() if recipe.get("kind") == "configuration" and "targets" in recipe.get("value", {}))
        request["value"]["features"].append(request["value"]["targets"][0])
        invalid_configuration = client.post(API + "/configurations/draft", json=overlap).json()
        overlap_result = client.post(API + "/configurations/check", json=invalid_configuration).json()
        assert not overlap_result["valid"]
        assert overlap_result["issues"][0]["type"] == "input_target_overlap"
        overlap_key = str(uuid4())
        rejected_overlap = client.post(API + "/design-saves", headers={"Idempotency-Key": overlap_key}, json={**scope, "configuration": invalid_configuration})
        assert rejected_overlap.status_code == 422
        assert rejected_overlap.json()["issues"] == overlap_result["issues"]
        assert client.get(API + "/design-saves/" + overlap_key, params=scope).status_code == 404
    invalid = deepcopy(plan)
    invalid["composition"]["nodes"][0]["bindings"] = []
    bad = client.post(API + "/configurations/draft", json=invalid).json()
    issues = client.post(API + "/configurations/check", json=bad).json()["issues"]
    assert issues[0]["node"] == plan["composition"]["nodes"][0]["code"] and issues[0]["port"]
    key = str(uuid4())
    rejected = client.post(API + "/design-saves", headers={"Idempotency-Key": key}, json={**scope, "configuration": bad})
    assert rejected.status_code == 422 and rejected.json()["issues"] == issues
    assert client.get(API + "/design-saves/" + key, params=scope).status_code == 404
    assert not client.get(API + "/design-drafts", params=scope).json()["items"]
    body = {**scope, "configuration": configuration}
    saved = client.post(API + "/design-saves", headers={"Idempotency-Key": key}, json=body)
    assert saved.status_code == 200, saved.text
    receipt = saved.json()
    assert set(receipt) == {"design_id", "revision", "configuration_sha256"}
    assert client.post(API + "/design-saves", headers={"Idempotency-Key": key}, json=body).json() == receipt
    reopened = client.get(API + "/design-drafts/" + receipt["design_id"], params=scope).json()
    assert reopened["configuration"] == configuration and reopened["configuration_sha256"] == identity_sha256(configuration)
    assert reopened["configuration"]["definition"]["composition"] == plan["composition"]
    assert reopened["configuration"]["definition"]["responsible_user_id"] == "9007199254740993"
    assert "sampling_selection" not in reopened["configuration"]["definition"]
    assert client.get(API + "/report-tasks", params=scope).json() == {"items": []}
    assert client.get(API + "/design-drafts", params=scope).json()["items"][0]["design_id"] == receipt["design_id"]
    assert client.get(API + "/design-drafts").status_code == 422
    assert client.get(API + "/design-drafts/" + receipt["design_id"]).status_code == 422
    assert client.get(API + "/design-drafts/" + receipt["design_id"], params={**scope, "company_id": 2}).status_code == 404
    assert client.get(API + "/study-templates").json() == templates.json()
    assert client.get(API + "/study-templates/" + receipt["design_id"]).status_code == 404


def test_invalid_indicator_and_parameter_issues_locate_the_original_fields() -> None:
    """指标科学单位和方法参数错误分别定位，不能只返回笼统错误。"""
    with TestClient(create_app()) as client:
        plan = all_indicator_design(client)
    bad = deepcopy(plan)
    bad["variables"][0]["unit"] = "wrong_unit"
    issue = check_definition(bad)["issues"][0]
    assert issue["path"] == ["variables", 0, "unit"]
    bad = deepcopy(plan)
    config = next(recipe for recipe in bad["input_recipes"].values() if recipe["kind"] == "configuration")
    config["value"]["training_end"] = "invalid-date"
    issue = check_definition(bad)["issues"][0]
    assert issue["path"][-1] == "training_end" and issue["node"]
