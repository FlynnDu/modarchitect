# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 23:45
# @Author  : Codex
# @File    : test_collection_date_entry.py
"""实际采集日期、旧时刻回执及单任务三代Excel协议的无库行为验收。"""

from copy import deepcopy
from datetime import date, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from uuid import UUID

from openpyxl import load_workbook
import pytest

from modarchitect.collection_forms import LEGACY_ENTRY, RESULT_ENTRY, entry_form
from modarchitect.collection_schedule import collection_dates, record_business_date
from modarchitect.collection_spreadsheets import parse_observation, parse_rows, template_bytes
from modarchitect.collection_tasks import BUSINESS_ZONE, CollectionSubmission, DateTaskObservation, ResearchCollectionTasks, TaskObservation, _validate_records
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.observation_products import collection_products
from test_manual_completion_window import rule_case


STUDY_ID = UUID("00000000-0000-7000-8000-000000000001")
TASK_ID = UUID("00000000-0000-7000-8000-000000000002")


def date_rule():
    """明确模拟单点株高，沿用已验收窗口并补齐最终值合同所需名称。"""
    rule = rule_case()
    rule["display_name"] = "模拟株高采集"
    rule["indicators"][0]["name"] = "株高"
    return rule


def date_payload(*days):
    """以独立记录身份模拟最终值日期录入，不伪造具体测量时刻。"""
    return {"object": {"field_ref": "f", "crop_code": "maize", "season_ref": "s"},
            "point_ref": "p", "variety_no": "v", "entry_format": RESULT_ENTRY,
            "observations": [{"record_ref": "sim-%s" % i, "observed_on": day,
                              "measurements": {"height": {"value": 12.0, "unit": "cm"}}} for i, day in enumerate(days)]}


def task_case():
    """单任务固定身份仍按计划日解释，允许实际日另行填写。"""
    payload = date_payload("2025-11-12")
    return {"task_id": TASK_ID, "business_date": "2025-11-10", "object": payload["object"],
            "point_ref": "p", "variety_no": "v", "collector_ref": "collector",
            "collection_window": {"start_date": "2025-11-10", "end_date": "2025-11-12"}}


def save_workbook(workbook):
    """只序列化本例内的模拟工作簿，不写数据库或文件。"""
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def fill_workbook(workbook, values):
    """按机器列名填写，避免列数变化掩盖协议兼容问题。"""
    sheet = workbook["采集填报"]
    for key, cell in zip((cell.value for cell in sheet[1]), sheet[3]):
        if key in values:
            cell.value = values[key]


def test_date_record_preserves_actual_day_and_no_fake_time():
    """10日任务在12日完成，资料归12日，下一任务仍13日且无伪造时刻。"""
    rule = date_rule()
    original = deepcopy(rule)
    body = CollectionSubmission.model_validate(date_payload("2025-11-12"))
    assert isinstance(body.observations[0], DateTaskObservation)
    records = _validate_records(rule, date(2025, 11, 10), body)
    expected = {**date_payload("2025-11-12")["observations"][0], "entry_format": RESULT_ENTRY,
                "entry_contract_sha256": entry_form(rule)["sha256"]}
    assert records == [expected]
    accepted = [{"rule_code": rule["rule_code"], "business_date": date(2025, 11, 10), "records": records,
                 "submission_id": "sim-receipt", "scope": {"object": body.object.model_dump(), "point_ref": "p", "variety_no": "v"}}]
    assert collection_products({"report": None}, {"rules": [rule]}, accepted)["daily"][0]["business_date"] == "2025-11-12"
    assert collection_dates(rule)[:2] == [date(2025, 11, 10), date(2025, 11, 13)]
    assert rule == original


@pytest.mark.parametrize("day", ["2025-11-09", "2025-11-13"])
def test_date_outside_completion_window_is_rejected(day):
    """窗口边界含首尾，前后一天均不允许借用这次任务。"""
    with pytest.raises(ValueError, match="assigned business date"):
        _validate_records(date_rule(), date(2025, 11, 10), CollectionSubmission.model_validate(date_payload(day)))


def test_future_date_is_rejected_even_inside_window():
    """即使计划覆盖明天，也不能提前录入尚未实际发生的观测。"""
    today = datetime.now(BUSINESS_ZONE).date()
    tomorrow = today + timedelta(days=1)
    rule = {**date_rule(), "window_start": today.isoformat(), "window_end": (today + timedelta(days=2)).isoformat()}
    with pytest.raises(ValueError, match="assigned business date"):
        _validate_records(rule, today, CollectionSubmission.model_validate(date_payload(tomorrow.isoformat())))
    assert _validate_records(rule, today, CollectionSubmission.model_validate(date_payload(today.isoformat())))[0]["observed_on"] == today.isoformat()


def test_one_occurrence_does_not_mix_dates_and_blank_duration_is_one_day():
    """同日多个独立样本允许；不同日不混进同次完成，留空天数仅当天。"""
    with pytest.raises(ValueError, match="one actual sampling date"):
        _validate_records(date_rule(), date(2025, 11, 10), CollectionSubmission.model_validate(date_payload("2025-11-10", "2025-11-12")))
    assert len(_validate_records(date_rule(), date(2025, 11, 10), CollectionSubmission.model_validate(date_payload("2025-11-12", "2025-11-12")))) == 2
    for rule in ({**date_rule(), "completion_window": {"duration_days": None}},
                 {key: value for key, value in date_rule().items() if key != "completion_window"}):
        assert len(_validate_records(rule, date(2025, 11, 10), CollectionSubmission.model_validate(date_payload("2025-11-10")))) == 1
        with pytest.raises(ValueError, match="assigned business date"):
            _validate_records(rule, date(2025, 11, 10), CollectionSubmission.model_validate(date_payload("2025-11-11")))


def test_actual_date_selects_its_frozen_growth_stage():
    """使用模拟存储返回的冻结日程，实际阶段依据12日而不是计划开始的10日。"""
    rule = date_rule()
    body = CollectionSubmission.model_validate(date_payload("2025-11-12"))
    snapshot = {"template_sha256": "a" * 64, "durations_sha256": "b" * 64, "variety_no": "v", "sowing_date": "2025-11-01",
                "stages": [{"code": "early", "duration_days": 2, "start_date": "2025-11-10", "end_date": "2025-11-11"},
                           {"code": "later", "duration_days": 3, "start_date": "2025-11-12", "end_date": "2025-11-14"}]}
    task = {"rule_code": rule["rule_code"], "business_date": date(2025, 11, 10),
            "scope": {"object": body.object.model_dump(mode="json"), "point_ref": "p", "variety_no": "v"}}
    service = ResearchCollectionTasks.__new__(ResearchCollectionTasks)
    service.store = SimpleNamespace(task=lambda *args: (task, None))
    service.studies = SimpleNamespace(applied=lambda *args, **kwargs: ({"context_json": {"variety_stage_schedule": snapshot}}, None))
    _, records = service.validate_submission(None, STUDY_ID, TASK_ID, body, {"rules": [rule]})
    assert records[0]["planned_growth_stage"]["business_date"] == "2025-11-12"
    assert [stage["code"] for stage in records[0]["planned_growth_stage"]["stages"]] == ["later"]
    rule["growth_stages"] = {"template_sha256": snapshot["template_sha256"], "stage_codes": ["early"]}
    with pytest.raises(ValueError, match="permitted frozen growth-stage"):
        service.validate_submission(None, STUDY_ID, TASK_ID, body, {"rules": [rule]})


@pytest.mark.parametrize("day", [None, True, 1731369600, "20251112", "2025-11-12T00:00:00", "2025-11-12T09:00:00+08:00", datetime(2025, 11, 12)])
def test_date_contract_rejects_missing_coerced_or_truncated_time(day):
    """API日期协议不能把数字、完整时刻或无日期隐式变成日期。"""
    with pytest.raises(ValueError):
        CollectionSubmission.model_validate(date_payload(day))


@pytest.mark.parametrize("extra", [{"evidence_refs": []}, {"evidence_refs": ["old"]}, {"observed_at": "2025-11-12T09:00:00+08:00"}])
def test_date_contract_has_no_supplementary_record_or_timestamp(extra):
    """新日期JSON禁止旧附加字段，不能静默丢弃调用方以为已保存的数据。"""
    payload = date_payload("2025-11-12")
    payload["observations"][0].update(extra)
    with pytest.raises(ValueError):
        CollectionSubmission.model_validate(payload)


def test_date_contract_requires_explicit_result_protocol():
    """原始协议仍需时刻和原始证据，不能利用新日期字段绕开旧规程。"""
    for entry in (None, LEGACY_ENTRY):
        payload = date_payload("2025-11-12")
        if entry is None:
            payload.pop("entry_format")
        else:
            payload["entry_format"] = entry
        with pytest.raises(ValueError, match="indicator_results_v1"):
            CollectionSubmission.model_validate(payload)


@pytest.mark.parametrize("evidence", [[], ["original-note"]])
def test_old_timestamp_serialization_and_digest_remain_exact(evidence):
    """旧时刻回执保留空证据数组、原时区和摘要，历史任务归日语义不重写。"""
    old = {"record_ref": "original", "observed_at": "2025-11-11T20:00:00Z", "evidence_refs": evidence,
           "measurements": {"height": {"value": 12.0, "unit": "cm"}}}
    expected_hash = identity_sha256(old)
    row = TaskObservation.model_validate(old)
    assert row.model_dump(mode="json") == old
    payload = {**date_payload("2025-11-12"), "observations": [old]}
    body = CollectionSubmission.model_validate(payload)
    assert isinstance(body.observations[0], TaskObservation)
    assert identity_sha256(body.observations[0].model_dump(mode="json")) == expected_hash
    assert record_business_date(date_rule(), date(2025, 11, 10), old) == date(2025, 11, 12)
    assert record_business_date({}, date(2025, 11, 10), old) == date(2025, 11, 10)


@pytest.mark.parametrize("entry_format", [LEGACY_ENTRY, RESULT_ENTRY])
@pytest.mark.parametrize("evidence", [[], ["original-note"]])
def test_frozen_date_protocol_rejects_legacy_but_unmarked_window_keeps_digest(entry_format, evidence):
    """新冻结规则拒绝完整旧载荷；已有无标记全天规则按原记录和摘要精确重放。"""
    old_rule = date_rule()
    payload = date_payload("2025-11-12")
    payload["entry_format"] = entry_format
    payload["observations"] = [{"record_ref": "original", "observed_at": "2025-11-11T20:00:00Z", "evidence_refs": evidence,
                                "measurements": {"height": {"value": 12.0, "unit": "cm"}}}]
    body = CollectionSubmission.model_validate(payload)
    original_rule = deepcopy(old_rule)
    original = _validate_records(old_rule, date(2025, 11, 10), body)
    digest = identity_sha256(original)
    marked = {**deepcopy(old_rule), "entry_protocol": "date_results_v1"}
    with pytest.raises(ValueError, match="requires date_results_v1"):
        _validate_records(marked, date(2025, 11, 10), body)
    marked.pop("entry_protocol")
    replay = _validate_records(marked, date(2025, 11, 10), body)
    assert replay == original and identity_sha256(replay) == digest
    assert marked == old_rule == original_rule
    assert replay[0]["observed_at"] == "2025-11-11T20:00:00Z" and replay[0]["evidence_refs"] == evidence
    current = _validate_records({**old_rule, "entry_protocol": "date_results_v1"}, date(2025, 11, 10),
                                CollectionSubmission.model_validate(date_payload("2025-11-12")))
    assert current[0]["observed_on"] == "2025-11-12" and not {"observed_at", "evidence_refs"} & current[0].keys()


def test_v3_workbook_has_date_only_and_backfill_date_is_blank():
    """新模板没有时刻与补充列，已结束窗口的真实采集日期由填表人明确提供。"""
    rule = date_rule()
    workbook = load_workbook(BytesIO(template_bytes(STUDY_ID, rule, [task_case()])))
    assert workbook["_合同"].cell(1, 1).value == "manual-task-excel-v3"
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    assert "observed_on" in keys and not {"observed_at", "evidence_refs"} & set(keys)
    assert sheet.cell(3, keys.index("observed_on") + 1).value is None
    fill_workbook(workbook, {"record_ref": "sim-v3", "observed_on": date(2025, 11, 12), "value:height": 12})
    grouped, skipped, entry_format = parse_rows(save_workbook(workbook), STUDY_ID, rule)
    assert entry_format == RESULT_ENTRY and skipped == 0
    observation = grouped[TASK_ID][0][1]
    assert observation == {"record_ref": "sim-v3", "observed_on": "2025-11-12",
                           "measurements": {"height": {"value": 12, "unit": "cm"}}, "context": {}}
    body = CollectionSubmission.model_validate({**date_payload("2025-11-12"), "observations": [observation]})
    assert _validate_records(rule, date(2025, 11, 10), body)[0]["observed_on"] == "2025-11-12"


def test_v3_export_defaults_today_only_within_its_own_window():
    """默认今天必须属于该任务，而非用计划日或下一天伪造采集日期。"""
    today = datetime.now(BUSINESS_ZONE).date()
    task = task_case()
    task["collection_window"] = {"start_date": (today - timedelta(days=1)).isoformat(), "end_date": (today + timedelta(days=1)).isoformat()}
    book = load_workbook(BytesIO(template_bytes(STUDY_ID, date_rule(), [task])))
    keys = [cell.value for cell in book["采集填报"][1]]
    assert book["采集填报"].cell(3, keys.index("observed_on") + 1).value == today.isoformat()
    task["collection_window"] = {"start_date": (today + timedelta(days=1)).isoformat(), "end_date": (today + timedelta(days=3)).isoformat()}
    book = load_workbook(BytesIO(template_bytes(STUDY_ID, date_rule(), [task])))
    assert book["采集填报"].cell(3, keys.index("observed_on") + 1).value is None


@pytest.mark.parametrize("day", [None, True, 123, "20251112", "2025-11-12T00:00:00", datetime(2025, 11, 12, 9)])
def test_excel_date_parser_rejects_missing_or_ambiguous_dates(day):
    """日期单元格可用Excel日期类型，不能携带时刻或省略真实日期。"""
    with pytest.raises(ValueError):
        parse_observation({"record_ref": "sim-date", "observed_on": day, "value:height": 12}, entry_form(date_rule())["fields"], date_only=True)


@pytest.mark.parametrize("entry_format,version", [(LEGACY_ENTRY, "manual-task-excel-v1"), (RESULT_ENTRY, "manual-task-excel-v2")])
def test_old_workbooks_keep_headers_and_observation_payload(entry_format, version):
    """旧v1/v2按原表头及原时刻证据解析，重放资料不会被改成新日期字段。"""
    rule = date_rule()
    workbook = load_workbook(BytesIO(template_bytes(STUDY_ID, rule, [task_case()], entry_format, date_only=False)))
    assert workbook["_合同"].cell(1, 1).value == version
    assert [cell.value for cell in workbook["采集填报"][1]] == ["task_id", "business_date", "crop_code", "field_ref", "season_ref", "point_ref", "sample_ref", "variety_no", "collector_ref", "record_ref", "observed_at", "evidence_refs", "value:height"]
    fill_workbook(workbook, {"record_ref": "sim-legacy", "observed_at": "2025-11-12 09:00:00", "evidence_refs": "old-a\nold-b", "value:height": 12})
    grouped, skipped, actual_entry_format = parse_rows(save_workbook(workbook), STUDY_ID, rule)
    assert actual_entry_format == entry_format and skipped == 0
    expected = {"record_ref": "sim-legacy", "observed_at": "2025-11-12T09:00:00+08:00", "evidence_refs": ["old-a", "old-b"],
                "measurements": {"height": {"value": 12.0, "unit": "cm"}}}
    observation = grouped[TASK_ID][0][1]
    assert observation == {**expected, "context": {}}
    body = CollectionSubmission.model_validate({**date_payload("2025-11-12"), "entry_format": entry_format, "observations": [observation]})
    assert identity_sha256(body.observations[0].model_dump(mode="json")) == identity_sha256(expected)


@pytest.mark.parametrize("change", ["version", "column", "label"])
def test_v3_cannot_relabel_itself_as_an_old_workbook(change):
    """隐藏版本和机器列、中文单位须一起吻合，不能通过改标题降级协议。"""
    rule = date_rule()
    workbook = load_workbook(BytesIO(template_bytes(STUDY_ID, rule, [task_case()])))
    fill_workbook(workbook, {"record_ref": "sim-v3", "observed_on": "2025-11-12", "value:height": 12})
    if change == "version":
        workbook["_合同"].cell(1, 1, "manual-task-excel-v2")
    else:
        workbook["采集填报"].cell(1 if change == "column" else 2, 11, "observed_at")
    with pytest.raises(ValueError, match="columns or units"):
        parse_rows(save_workbook(workbook), STUDY_ID, rule)
