# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 00:38
# @Author  : Codex
# @File    : test_flow_presentation.py
"""核验流程显示由准确方案投影，展示不改计算节点及冻结定义。"""

from copy import deepcopy

from fastapi.testclient import TestClient

from modarchitect.api import create_app
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.drafts import draft_file
from modarchitect.inspection import inspect_definition
from modarchitect.study_templates import template, template_view


def test_flow_copy_is_shared_by_http_inspection_and_keeps_exact_definition():
    """正式检查三入口输出同一平台文案，数据接入只引用准确观测输入。"""
    plan = template_view(template("soil-weather-satellite-lai"), include_definition=True)["definition"]
    before = deepcopy(plan)
    with TestClient(create_app(api_key="flow-presentation-test")) as client:
        headers = {"X-Modarchitect-Api-Key": "flow-presentation-test"}
        inspected = client.post("/api/v1/research/definitions/inspect", headers=headers,
                                json=plan).raise_for_status().json()
        checked = client.post("/designer/validate", json=plan).raise_for_status().json()["inspection"]
        configuration = client.post("/api/v1/research/configurations/check", headers=headers,
                                    json=draft_file(plan)).raise_for_status().json()["inspection"]
    flow = inspected["flow_presentation"]
    assert flow == checked["flow_presentation"] == configuration["flow_presentation"]
    assert flow["definition_sha256"] == identity_sha256(plan)
    assert flow["schema_version"] == "1.0" and flow["kind"] == "research_flow"
    stages = {entry["code"]: entry for entry in flow["stages"]}
    assert stages["dataset"]["title"] == "训练与验证数据"
    assert stages["evaluation"]["title"] == "预测效果检验"
    entry = stages["data-entry:observations"]
    assert entry["kind"] == "data_entry" and entry["input_code"] == "observations"
    assert entry["title"] == "数据接入与样本构建" and "来源" in entry["description"]
    assert not {"status", "count", "rows", "execution"} & set(entry)
    assert inspected["checks"]["execution"]["status"] == "not_checked"
    assert plan == before and "flow_presentation" not in draft_file(plan)["definition"]
    assert len(plan["composition"]["nodes"]) == 1


def test_non_temporal_invalid_and_analysis_plans_do_not_invent_data_entry():
    """分析、非时间划分及非法方案不获得普通训练接入阶段。"""
    plan = template_view(template("soil-weather-satellite-lai"), include_definition=True)["definition"]
    plan["evaluation"]["split_unit"] = "field_season"
    inspected = inspect_definition(plan).model_dump(mode="json")
    assert not any(stage["kind"] in {"data_entry", "partition"}
                   for stage in (inspected["flow_presentation"] or {}).get("stages", []))
    plan["purpose"] = "explore"
    inspected = inspect_definition(plan).model_dump(mode="json")
    assert inspected["flow_presentation"] is None
    assert inspect_definition({}).flow_presentation is None


def test_flow_display_labels_follow_exact_plan_without_changing_its_identity():
    """用户命名只作用于其准确计算节点，另一份方案取得不同展示摘要。"""
    plan = template_view(template("soil-weather-satellite-lai"), include_definition=True)["definition"]
    original = inspect_definition(plan).model_dump(mode="json")["flow_presentation"]
    changed = deepcopy(plan)
    node = changed["composition"]["nodes"][0]["code"]
    changed["layout"]["node_labels"] = {node: "指定的模型训练名称"}
    updated = inspect_definition(changed).model_dump(mode="json")["flow_presentation"]
    assert updated["definition_sha256"] != original["definition_sha256"]
    assert next(stage for stage in updated["stages"] if stage["code"] == "node:" + node)["title"] == "指定的模型训练名称"
    assert inspect_definition(plan).model_dump(mode="json")["flow_presentation"] == original
