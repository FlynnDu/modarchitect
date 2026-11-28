# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 23:51
# @Author  : Codex
# @File    : test_collection_result_entry.py
"""最终指标录入的全作物表单、历史协议和归档语义验收。"""

from copy import deepcopy
from datetime import date, datetime
from io import BytesIO
from uuid import UUID

from openpyxl import load_workbook
import pytest

from modarchitect.collection_forms import _contracts, _schema, entry_form, validate_form_record, LEGACY_ENTRY, RESULT_ENTRY
from modarchitect.collection_tasks import CollectionSubmission, _validate_records
from modarchitect.collection_spreadsheets import template_bytes
from modarchitect.collection_group_spreadsheets import CollectionGroupSpreadsheets
from test_collection_groups import grouped as grouped, form_payload, HEADERS, workbook_bytes
from test_collection_groups import direct as direct, portal as portal, maize as maize, live_design_api as live_design_api


@pytest.mark.parametrize("form_code", sorted(_contracts()[0]["forms"]))
def test_every_crop_form_selects_only_final_indicator_fields(form_code):
    """每种作物逐数值字段及支持尺度验收；未选测量、面积或样品编号不强制填写。"""
    catalog, recipes = _contracts()
    form = catalog["forms"][form_code]
    raw = {"fields": {row["code"]: {"name": row["label"], "unit": row.get("unit_code"), "schema": _schema(row)} for row in form["fields"]},
           "calculations": recipes.get(form_code, {}), "validation_rules": form["conditional_validation"]}
    for field in form["fields"]:
        if not field.get("unit_code"):
            continue
        for scale in field["scales"]:
            indicator = {"field_code": field["code"]}
            before = deepcopy(raw)
            rule = {"unit_kind": scale, "form_contract": raw, "indicators": [indicator]}
            result = entry_form(rule)
            assert set(result["fields"]) == {field["code"]} and result["calculations"] == {}
            assert raw == before and entry_form(rule, LEGACY_ENTRY) == before
            if field.get("read_only"):
                assert "参考换算" in result["fields"][field["code"]]["guidance"]


def test_direct_archive_marks_actual_validation_and_legacy_remains_reproducible(grouped):
    """直接记录保留协议及摘要，旧称重记录继续复算并保留支持测量，不伪造历史证据。"""
    client, prefix, events = grouped
    event = next(row for row in events if row["rule"]["indicators"][0]["field_code"] == "tuber_dm_kg_ha_quadrat")
    task = client.get(prefix + "/collection-tasks/" + event["task_id"]).raise_for_status().json()
    assert set(task["entry_form"]["fields"]) == {"tuber_dm_kg_ha_quadrat"}
    scope = {key: task.get(key) for key in ("object", "point_ref", "sample_ref", "variety_no")}
    observation = {"record_ref": "simulated-final-value", "observed_at": event["business_date"] + "T09:00:00+08:00",
                   "measurements": {"tuber_dm_kg_ha_quadrat": {"value": 4321, "unit": "kg_ha"}}}
    body = CollectionSubmission.model_validate({**scope, "entry_format": RESULT_ENTRY, "observations": [observation]})
    records = _validate_records(task["rule"], date.fromisoformat(event["business_date"]), body)
    assert records[0]["entry_format"] == RESULT_ENTRY and len(records[0]["entry_contract_sha256"]) == 64
    assert records[0]["measurements"] == observation["measurements"] and "support_measurements" not in records[0]
    legacy = client.get(prefix + "/collection-calendar/" + event["event_id"] + "/form?entry_format=" + LEGACY_ENTRY).json()
    payload = form_payload(legacy, event["business_date"])
    payload.update(entry_format=LEGACY_ENTRY)
    payload["observations"][0]["evidence_refs"] = ["simulated-original-record"]
    response = client.post(prefix + "/collection-calendar/" + event["event_id"] + "/submission",
                           headers={**HEADERS, "Idempotency-Key": "legacy-raw"}, json=payload)
    assert response.status_code == 200, response.text


def test_previously_downloaded_single_task_workbook_still_accepts_raw_values(grouped):
    """旧v1原始字段Excel依版本解释，新v2不冒认旧工作簿合同。"""
    client, prefix, events = grouped
    event = next(row for row in events if row["rule"]["indicators"][0]["field_code"] == "tuber_dm_kg_ha_quadrat")
    task = client.get(prefix + "/collection-tasks/" + event["task_id"]).json()
    rule = task["rule"]
    workbook = load_workbook(BytesIO(template_bytes(UUID(prefix.split("/")[-1]), rule, [task], LEGACY_ENTRY)))
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    data = {"record_ref": "legacy-excel", "observed_at": event["business_date"] + "T09:00:00+08:00", "evidence_refs": "legacy-reference"}
    data.update({"value:" + code: 1 if field["unit"] else "sample-1" for code, field in rule["form_contract"]["fields"].items()
                 if code not in rule["form_contract"]["calculations"]})
    for key, cell in zip(keys, sheet[3]):
        if key in data:
            cell.value = data[key]
    url = prefix + "/collection-import?rule_code=" + rule["rule_code"] + "&preview=false"
    headers = {**HEADERS, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    response = client.post(url, headers=headers, content=workbook_bytes(workbook))
    assert response.status_code == 200, response.text
    assert client.post(url, headers=headers, content=workbook_bytes(workbook)).json() == response.json()


def test_final_selected_pairs_keep_quality_rules():
    """当鲜干重本身均为已选指标时仍执行大小约束，未选伙伴不引入额外必填。"""
    fields = {code: {"name": code, "unit": "g", "schema": {"type": "number", "minimum": 0}} for code in ("fresh", "dry")}
    rule = {"form_contract": {"fields": fields, "calculations": {}, "validation_rules": [{"rule": "lte", "left": "dry", "right": "fresh", "when_present": True}]},
            "indicators": [{"field_code": code} for code in fields]}
    with pytest.raises(ValueError, match="exceeds"):
        validate_form_record(entry_form(rule), {"fresh": {"value": 2, "unit": "g"}, "dry": {"value": 3, "unit": "g"}}, {})
    rule["indicators"] = [{"field_code": "dry"}]
    assert validate_form_record(entry_form(rule), {"dry": {"value": 3, "unit": "g"}}, {})[0] == {"dry": 3}


def test_previous_group_workbook_replays_without_rewriting_its_receipts(grouped):
    """旧联合v1文件仍走原始协议及原幂等摘要；升级不导致历史文件重传冲突。"""
    client, prefix, events = grouped
    first = events[0]
    detail = client.get(prefix + "/collection-calendar/" + first["event_id"] + "/form?entry_format=" + LEGACY_ENTRY).json()
    event = {**first, "business_date": date.fromisoformat(first["business_date"]),
             "scheduled_at": datetime.fromisoformat(first["scheduled_at"]), "spec": {"request": first, "rule": first["rule"]}}
    content = CollectionGroupSpreadsheets.workbook(UUID(prefix.split("/")[-1]), [(event, detail)], detail["form"], LEGACY_ENTRY)
    workbook = load_workbook(BytesIO(content))
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    observation = form_payload(detail, first["business_date"])["observations"][0]
    values = {"evidence_refs": "legacy-reference", **{"value:" + key: value["value"] for key, value in observation["measurements"].items()},
              **{"value:" + key: value for key, value in observation["context"].items()}}
    for key, cell in zip(keys, sheet[3]):
        if key in values:
            cell.value = values[key]
    headers = {**HEADERS, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    url = prefix + "/collection-import/groups?preview=false"
    response = client.post(url, headers=headers, content=workbook_bytes(workbook))
    assert response.status_code == 200, response.text
    assert client.post(url, headers=headers, content=workbook_bytes(workbook)).json() == response.json()
