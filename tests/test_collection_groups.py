# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 22:07
# @Author  : Codex
# @File    : test_collection_groups.py
"""联合采集表单、品种阶段与历史Excel沿真实API和低权限数据库的正反例。"""

from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from io import BytesIO
from uuid import UUID, uuid4

from openpyxl import load_workbook
import pytest

from modarchitect.crop_growth_stages import CropGrowthStages
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.system_inputs import configure_input
from modarchitect.collection_groups import collection_group_id, combined_form
from modarchitect.collection_group_spreadsheets import CollectionGroupSpreadsheets
from modarchitect.collection_forms import LEGACY_ENTRY, RESULT_ENTRY
from test_annual_collection_application import publish_annual
from test_annual_collection_schedule import variety_boundary
from test_collection_tasks_api import maize as maize
from test_design_api import live_design_api as live_design_api
from test_direct_business_application import direct as direct, preview_and_bind
from test_research_application_portal import BASE, WRITE, portal as portal
from test_growth_research_catalog import confirm_template_collection
from test_four_crop_acceptance import approved_fixture

HEADERS = {"X-Collection-Request": "1"}


@pytest.fixture
def grouped(direct, monkeypatch):
    """模拟上游品种时长，共用同一明确样方P01，两种测量来源保持独立身份。"""
    client, original, _, body = direct
    original = deepcopy(original)
    plan = original["configuration"]["definition"]
    inputs = [configure_input("sampling_indicator:canopy_cover@1.1.0", {}), configure_input("sampling_indicator:tuber_dm_kg_ha@1.1.0", {}, "target")]
    plan.update(crop_code="potato", variables=[i["variable"] for i in inputs], collection_requirements=[i["requirement"] for i in inputs])
    plan["input_recipes"]["observations"]["variable_codes"] = ["canopy_cover", "tuber_dm_kg_ha"]
    config = next(recipe["value"] for recipe in plan["input_recipes"].values() if recipe["kind"] == "configuration" and "features" in recipe["value"])
    config.update(features=["canopy_cover"], targets=["tuber_dm_kg_ha"])
    plan["evaluation"]["target_codes"] = ["tuber_dm_kg_ha"]
    body = {**body, "crop_variety_no": "sim-potato"}
    template, registration = variety_boundary(monkeypatch, "potato")
    template["stages"]["crop_observation_stages"][2]["bbch_code"] = "40"
    template["template_sha256"] = identity_sha256({k: v for k, v in template.items() if k != "template_sha256"})
    registration["template_sha256"] = template["template_sha256"]
    monkeypatch.setattr("modarchitect.collection_catalog.read_crop_growth_stages", lambda crop: CropGrowthStages(
        crop_code=crop, status="approved", template_sha256=template["template_sha256"], items=template["stages"]["crop_observation_stages"]))
    approved_fixture(monkeypatch, "potato", plan)
    confirm_template_collection(client, plan)
    for item in plan["collection_plan"]:
        item["local_time"] = "09:00"
    body["collection_locations"] = [{"item_code": item["item_code"], "item_version": item["item_version"], "point_refs": ["P01"]} for item in plan["collection_plan"]]
    selected = {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]}
    saved, body = publish_annual(client, original, body, [{"start_month_day": "04-01", "end_month_day": "05-04"}], selected)
    body["sampling_points"][0]["geometry"] = {"type": "Polygon", "coordinates": [[[116.001, 39.001], [116.005, 39.001], [116.005, 39.005], [116.001, 39.005], [116.001, 39.001]]]}
    checked = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body)
    assert checked.status_code == 200, checked.text
    _, payload = preview_and_bind(client, saved, body)
    for binding in payload["collection"]["bindings"]:
        if binding.get("sample_refs"):
            binding["sample_refs"] = ["P01"]
    applied = client.post(BASE + "/plans/" + saved["design_id"] + "/activate", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload).raise_for_status().json()
    study_id = applied["study"]["study_id"]
    ticket = client.post(BASE + "/studies/" + study_id + "/open", headers=WRITE).raise_for_status().json()["ticket"]
    client.post("/api/v1/collection-workspace/sessions", headers=HEADERS, json={"ticket": ticket}).raise_for_status()
    prefix = "/api/v1/collection-workspace/studies/" + study_id
    events = client.get(prefix + "/collection-calendar?start_date=2025-04-24&end_date=2025-05-04&limit=200").raise_for_status().json()["items"]
    return client, prefix, events


def form_payload(detail, day="2025-04-24"):
    """按冻结字段构造明确模拟的最终指标值，不提交原始测量或证据。"""
    measurements, context = {}, {}
    for code, field in detail["form"]["fields"].items():
        if code in detail["form"]["calculations"]:
            continue
        if field["unit"]:
            measurements[code] = {"value": 0.5 if field["unit"] == "fraction" else 1, "unit": field["unit"]}
        else:
            context[code] = "sample-1"
    return {"event_ids": detail["event_ids"], "observations": [{"record_ref": "simulated-row", "observed_at": day + "T09:00:00+08:00",
            "evidence_refs": [], "measurements": measurements, "context": context}]}


def assert_pending(client, prefix, events):
    """拒绝后逐一确认没有任何部分回执。"""
    for event in events:
        detail = client.get(prefix + "/collection-tasks/" + event["task_id"]).raise_for_status().json()
        assert detail["status"] == "pending" and detail["submission"] is None


def test_reference_stage_group_atomic_submission_and_replay(grouped):
    """计划阶段直接下达，联合录入一次产生全部准确来源回执，重放不增加记录。"""
    client, prefix, events = grouped
    assert len(events) == 6 and len({e["collection_group_id"] for e in events}) == 3
    assert all(e["status"] == "pending" and e["stage_json"] is None for e in events)
    assert all(e["planned_growth_stage"]["basis"] == "variety_reference_days" for e in events)
    url = prefix + "/collection-calendar/" + events[0]["event_id"]
    detail = client.get(url + "/form").raise_for_status().json()
    assert len(detail["event_ids"]) == 2 and detail["planned_growth_stage"]["stages"][0]["start_date"] == "2025-04-24"
    body = form_payload(detail)
    headers = {**HEADERS, "Idempotency-Key": str(uuid4())}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(url + "/submission", headers=headers, json=body).raise_for_status().json(), range(2)))
    assert results[0] == results[1]
    result = results[0]
    assert len(result["receipts"]) == 2
    assert client.post(url + "/submission", headers=headers, json=body).json() == result
    changed = deepcopy(body)
    changed["observations"][0]["measurements"]["canopy_cover_point"]["value"] = 0.7
    assert client.post(url + "/submission", headers=headers, json=changed).status_code == 409
    assert client.get(url + "/form").json()["event_ids"] == []


@pytest.mark.parametrize("failure", ["missing", "range", "negative", "unit", "extra", "null", "member", "foreign", "future", "format"])
def test_invalid_group_never_partially_accepts(grouped, failure):
    """各入口真实冻结约束均生效，前端绕过不能形成半张合格表单。"""
    client, prefix, events = grouped
    url = prefix + "/collection-calendar/" + events[0]["event_id"]
    detail = client.get(url + "/form").json()
    body = form_payload(detail)
    observation = body["observations"][0]
    values = observation["measurements"]
    if failure == "missing":
        values.pop("canopy_cover_point")
    elif failure == "range":
        values["canopy_cover_point"]["value"] = 1.5
    elif failure == "negative":
        values["tuber_dm_kg_ha_quadrat"]["value"] = -1
    elif failure == "unit":
        values["canopy_cover_point"]["unit"] = "percent"
    elif failure == "extra":
        values["sampled_area_m2"] = {"value": 10, "unit": "m2"}
    elif failure == "null":
        values["tuber_dm_kg_ha_quadrat"]["value"] = None
    elif failure == "member":
        body["event_ids"].pop()
    elif failure == "foreign":
        body["event_ids"][0] = events[-1]["event_id"]
    elif failure == "future":
        observation["observed_at"] = "2099-04-24T09:00:00+08:00"
    else:
        body["entry_format"] = "unverified_override"
    response = client.post(url + "/submission", headers={**HEADERS, "Idempotency-Key": str(uuid4())}, json=body)
    assert response.status_code == 422, response.text
    assert_pending(client, prefix, events)


def workbook_bytes(workbook):
    """保存用户填写的隔离工作簿，保持真实上传入口。"""
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_group_excel_auto_dates_columns_and_whole_batch_rollback(grouped):
    """无需参数导出真实三次采集，第二行错误整批拒绝，修复后预检与幂等导入。"""
    client, prefix, events = grouped
    choices = client.get(prefix + "/collection-import/items").raise_for_status().json()["items"]
    assert len(choices) == 1 and choices[0]["pending_groups"] == choices[0]["ready_groups"] == 3
    selected = {key: choices[0][key] for key in ("item_code", "item_version", "form_code", "form_version")}
    assert client.get(prefix + "/collection-import/group-template", params={"item_code": selected["item_code"]}).status_code == 422
    download = client.get(prefix + "/collection-import/group-template", params=selected).raise_for_status()
    workbook = load_workbook(BytesIO(download.content))
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    assert sheet.max_row == 5 and sheet.protection.sheet and sheet.row_dimensions[1].hidden
    assert [sheet.cell(row, keys.index("business_date") + 1).value for row in range(3, 6)] == ["2025-04-24", "2025-04-29", "2025-05-04"]
    assert {key for key in keys if key.startswith("value:")} == {"value:canopy_cover_point", "value:tuber_dm_kg_ha_quadrat"}
    assert workbook["_合同"].cell(1, 1).value == "manual-group-excel-v3"
    assert "observed_on" in keys and "observed_at" not in keys and "evidence_refs" not in keys
    assert {"sample_ref", "field_ref", "variety_no", "form_code", "form_version", "window_start", "window_end"} <= set(keys)
    for number in range(3, 6):
        event_id = sheet.cell(number, 1).value
        detail = client.get(prefix + "/collection-calendar/" + event_id + "/form").json()
        payload = form_payload(detail, sheet.cell(number, 2).value)["observations"][0]
        for code, value in payload["measurements"].items():
            sheet.cell(number, keys.index("value:" + code) + 1).value = value["value"]
        for code, value in payload["context"].items():
            sheet.cell(number, keys.index("value:" + code) + 1).value = value
        assert sheet.cell(number, keys.index("observed_on") + 1).value is None
        sheet.cell(number, keys.index("observed_on") + 1).value = sheet.cell(number, 2).value
    cell = sheet.cell(4, keys.index("value:canopy_cover_point") + 1)
    cell.value = 2
    headers = {**HEADERS, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    path = prefix + "/collection-import/groups"
    rejected = client.post(path + "?preview=false", headers=headers, content=workbook_bytes(workbook))
    assert rejected.status_code == 422 and "Excel row 4" in rejected.text, rejected.text
    assert_pending(client, prefix, events)
    cell.value = 0.5
    content = workbook_bytes(workbook)
    preview = client.post(path, headers=headers, content=content).raise_for_status().json()
    assert preview["preview"] and preview["tasks"] == 3 and preview["receipts"] == []
    assert preview["items"] == [{**selected, "display_name": choices[0]["display_name"]}]
    assert_pending(client, prefix, events)
    result = client.post(path + "?preview=false", headers=headers, content=content).raise_for_status().json()
    assert len(result["receipts"]) == 6
    assert client.post(path + "?preview=false", headers=headers, content=content).json() == result
    assert client.get(prefix + "/collection-import/group-template").status_code == 422
    assert client.get(prefix + "/collection-import/items").json()["items"] == []


def test_partial_legacy_group_only_completes_remaining_members(grouped):
    """旧接口已验收一项时只补剩余项，原回执不被重新提交覆盖。"""
    client, prefix, events = grouped
    event = next(row for row in events if row["rule"]["indicators"][0]["field_code"] == "canopy_cover_point")
    url = prefix + "/collection-calendar/" + event["event_id"]
    detail = client.get(url + "/form").json()
    original = form_payload(detail)["observations"][0]
    original["evidence_refs"] = ["legacy-test-reference"]
    task = client.get(prefix + "/collection-tasks/" + event["task_id"]).json()
    raw = task["rule"]["form_contract"]["fields"].keys() - task["rule"]["form_contract"]["calculations"].keys()
    observation = {**original, "measurements": {k: v for k, v in original["measurements"].items() if k in raw},
                   "context": {k: v for k, v in original["context"].items() if k in raw}}
    legacy = {key: task.get(key) for key in ("object", "point_ref", "sample_ref", "variety_no")}
    response = client.post(prefix + "/collection-tasks/" + event["task_id"] + "/submission", headers={**HEADERS, "Idempotency-Key": "legacy"}, json={**legacy, "observations": [observation]}).raise_for_status().json()
    remaining = client.get(url + "/form").json()
    assert len(remaining["event_ids"]) == 1
    accepted = client.post(url + "/submission", headers={**HEADERS, "Idempotency-Key": "finish-group"}, json=form_payload(remaining)).raise_for_status().json()
    assert len(accepted["receipts"]) == 1
    assert client.get(prefix + "/collection-tasks/" + event["task_id"]).json()["submission"]["submission_id"] == response["submission_id"]


@pytest.mark.parametrize("entry_format", [LEGACY_ENTRY, RESULT_ENTRY])
def test_previous_group_excel_contracts_keep_exact_replay(grouped, entry_format):
    """旧v1/v2文件沿原表头、时刻和记录协议验收，重复上传仍返回同一回执。"""
    client, prefix, events = grouped
    rows, entries, seen = [], [], set()
    for item in events:
        row = {"event_id": UUID(item["event_id"]), "study_id": item["study_id"],
               "business_date": date.fromisoformat(item["business_date"]),
               "scheduled_at": datetime.fromisoformat(item["scheduled_at"]),
               "spec": {"rule": item["rule"], "request": {key: item.get(key) for key in
                        ("field_ref", "point_ref", "sample_ref", "variety_no", "collector_ref")}}}
        rows.append(row)
        if item["collection_group_id"] not in seen:
            seen.add(item["collection_group_id"])
            detail = client.get(prefix + "/collection-calendar/" + item["event_id"] + "/form",
                                params={"entry_format": entry_format}).raise_for_status().json()
            entries.append((row, detail))
    content = CollectionGroupSpreadsheets.workbook(UUID(prefix.rsplit("/", 1)[-1]), entries,
                                                  combined_form(rows, entry_format), entry_format, date_only=False)
    workbook = load_workbook(BytesIO(content))
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    assert "observed_at" in keys and "evidence_refs" in keys and "observed_on" not in keys
    expected_version = "manual-group-excel-v1" if entry_format == LEGACY_ENTRY else "manual-group-excel-v2"
    assert workbook["_合同"].cell(1, 1).value == expected_version
    for number, (_, detail) in enumerate(entries, 3):
        observation = form_payload(detail, sheet.cell(number, 2).value)["observations"][0]
        for code, value in observation["measurements"].items():
            sheet.cell(number, keys.index("value:" + code) + 1).value = value["value"]
        for code, value in observation["context"].items():
            sheet.cell(number, keys.index("value:" + code) + 1).value = value
        sheet.cell(number, keys.index("evidence_refs") + 1).value = "legacy-measurement-evidence"
    content = workbook_bytes(workbook)
    path = prefix + "/collection-import/groups?preview=false"
    headers = {**HEADERS, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    result = client.post(path, headers=headers, content=content).raise_for_status().json()
    assert result["tasks"] == 3 and len(result["receipts"]) == 6 and len(result["items"]) == 1
    assert client.post(path, headers=headers, content=content).raise_for_status().json() == result


@pytest.mark.parametrize("failure", ["date", "identity", "sample", "form_version", "window", "missing", "negative", "formula", "foreign_member", "repeat_group", "date_missing", "metadata"])
def test_group_excel_rejects_tampered_or_incomplete_rows(grouped, failure):
    """模板身份、表头之外的隐藏成员和质量同样不可信，失败不写任何组。"""
    import json

    client, prefix, events = grouped
    workbook = load_workbook(BytesIO(client.get(prefix + "/collection-import/group-template").raise_for_status().content))
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    detail = client.get(prefix + "/collection-calendar/" + sheet.cell(3, 1).value + "/form").json()
    observation = form_payload(detail)["observations"][0]
    for code, value in observation["measurements"].items():
        sheet.cell(3, keys.index("value:" + code) + 1).value = value["value"]
    for code, value in observation["context"].items():
        sheet.cell(3, keys.index("value:" + code) + 1).value = value
    sheet.cell(3, keys.index("observed_on") + 1).value = sheet.cell(3, 2).value
    if failure == "date":
        sheet.cell(3, 2).value = "2025-04-01"
    elif failure == "identity":
        sheet.cell(3, 4).value = "foreign-point"
    elif failure in {"sample", "form_version", "window"}:
        code = {"sample": "sample_ref", "form_version": "form_version", "window": "window_end"}[failure]
        sheet.cell(3, keys.index(code) + 1).value = "tampered"
    elif failure == "date_missing":
        sheet.cell(3, keys.index("observed_on") + 1).value = None
    elif failure == "metadata":
        workbook["_合同"].cell(3, 1).value = 123
    elif failure == "missing":
        sheet.cell(3, keys.index("value:canopy_cover_point") + 1).value = None
    elif failure == "negative":
        sheet.cell(3, keys.index("value:tuber_dm_kg_ha_quadrat") + 1).value = -10
    elif failure == "formula":
        sheet.cell(3, keys.index("value:canopy_cover_point") + 1).value = "=1/2"
    else:
        meta = workbook["_合同"]
        value = json.loads(meta.cell(5, 1).value)
        if failure == "foreign_member":
            value["event_ids"][0] = str(uuid4())
            meta.cell(5, 1).value = json.dumps(value)
        else:
            meta.cell(6, 1).value = meta.cell(5, 1).value
    response = client.post(prefix + "/collection-import/groups?preview=false", headers={**HEADERS, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}, content=workbook_bytes(workbook))
    assert response.status_code == 422, response.text
    assert_pending(client, prefix, events)


def test_group_api_preserves_authorization(grouped):
    """其他事件和未授权会话不能读取联合表单或导出研究历史数据。"""
    client, prefix, events = grouped
    assert client.get(prefix + "/collection-calendar/" + str(uuid4()) + "/form").status_code == 404
    client.cookies.clear()
    assert client.get(prefix + "/collection-calendar/" + events[0]["event_id"] + "/form").status_code == 401
    assert client.get(prefix + "/collection-import/group-template").status_code == 401


def test_group_identity_keeps_independent_samples_and_boundaries():
    """只有明确同一位置样方与点位观测归组，独立样本及时间人员版本改变不合并。"""
    event = {"study_id": "study", "business_date": date(2026, 10, 11), "scheduled_at": datetime(2026, 10, 11, 1, tzinfo=timezone.utc),
             "spec": {"rule": {"item_code": "manual", "item_version": "1", "form_code": "form", "form_version": "1", "unit_kind": "point"},
                      "request": {"field_ref": "field", "point_ref": "P01", "variety_no": "v", "collector_ref": "a", "sample_ref": None}}}
    original = collection_group_id(event)
    quadrat = deepcopy(event)
    quadrat["spec"]["rule"]["unit_kind"] = "quadrat"
    quadrat["spec"]["request"]["sample_ref"] = "P01"
    assert collection_group_id(quadrat) == original
    for section, key, value in [("request", "sample_ref", "Q1"), ("request", "collector_ref", "b"), ("request", "point_ref", "P02"),
                                ("rule", "form_version", "2"), ("rule", "unit_kind", "plant")]:
        changed = deepcopy(quadrat)
        changed["spec"][section][key] = value
        assert collection_group_id(changed) != original
