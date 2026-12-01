# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 17:46
# @Author  : Codex
# @File    : test_manual_completion_window.py
"""人工全天窗口、实测归日与历史兼容的行为验收。"""

from copy import deepcopy
from datetime import date

import pytest

from modarchitect.collection_schedule import collection_dates, manual_collection_window
from modarchitect.collection_tasks import CollectionSubmission, _validate_records
from modarchitect.contracts.research.collection_settings import PlannedCollectionItem
from modarchitect.observation_products import collection_products


def rule_case():
    """构造明确模拟的单点株高合同，日期预期独立于实现。"""
    variable = {"code": "height", "name": "株高", "definition_version": "1.0.0", "description": "模拟实测株高",
                "value_type": "number", "unit": "cm", "role": "target", "minimum": 0.0}
    return {"rule_code": "manual_test", "unit_kind": "point", "interval_days": 3,
            "window_start": "2025-11-10", "window_end": "2025-11-20", "completion_window": {"duration_days": 3},
            "indicators": [{"field_code": "height", "code": "height", "variable": variable, "unit": "cm",
                            "validation_schema": {"type": "number", "minimum": 0}, "requirement": {"method": {"evidence_required": False}}}]}


def submission(*moments):
    """每个时刻均是一条明确模拟的完整观测。"""
    return CollectionSubmission.model_validate({"object": {"field_ref": "f", "crop_code": "maize", "season_ref": "s"},
        "point_ref": "p", "variety_no": "v", "observations": [
            {"record_ref": "sim-%s" % i, "observed_at": moment, "measurements": {"height": {"value": 12.0, "unit": "cm"}}}
            for i, moment in enumerate(moments)]})


@pytest.mark.parametrize("duration", [None, 1, 3])
def test_optional_duration_and_legacy_roundtrip(duration):
    """旧配置不增字段，新全天允许留空且拒绝残留计划时刻。"""
    old = PlannedCollectionItem(item_code="item", item_version="1", local_time="06:00").model_dump(mode="json")
    assert "completion_window" not in old
    assert PlannedCollectionItem.model_validate(old).model_dump(mode="json") == old
    new = PlannedCollectionItem(item_code="item", item_version="1", completion_window={"duration_days": duration})
    rule = {**rule_case(), "completion_window": new.completion_window.model_dump()}
    assert manual_collection_window(rule, date(2025, 11, 10)) == {"start_date": "2025-11-10", "end_date": "2025-11-%02d" % (9 + (duration or 1))}
    with pytest.raises(ValueError, match="All-day"):
        PlannedCollectionItem(item_code="item", item_version="1", local_time="06:00", completion_window={})


@pytest.mark.parametrize("duration", [0, -1, 367, True, 1.5, "3"])
def test_invalid_duration(duration):
    """不接受越界天数、浮点数、布尔值或数字字符串。"""
    with pytest.raises(ValueError):
        PlannedCollectionItem(item_code="item", item_version="1", completion_window={"duration_days": duration})


@pytest.mark.parametrize("first,last,expected", [("2025-12-31", "2026-01-10", "2026-01-02"), ("2024-02-28", "2024-03-10", "2024-03-01"), ("2025-11-19", "2025-11-20", "2025-11-20")])
def test_cross_boundary_and_clipped_window(first, last, expected):
    """窗口含首尾，跨年闰日自然推进，结束不越过允许日段。"""
    rule = {**rule_case(), "window_start": first, "window_end": last}
    assert manual_collection_window(rule, date.fromisoformat(first))["end_date"] == expected
    rule["execution_windows"] = [{"start_date": first, "end_date": first}, {"start_date": last, "end_date": last}]
    assert manual_collection_window(rule, date.fromisoformat(first))["end_date"] == first


def test_actual_date_is_saved_and_frequency_stays_fixed():
    """10日任务在12日测量仍是同一任务，日值为12日，下一次仍13日。"""
    rule = rule_case()
    original = deepcopy(rule)
    body = submission("2025-11-12T08:00:00+08:00")
    records = _validate_records(rule, date(2025, 11, 10), body)
    accepted = [{"rule_code": "manual_test", "business_date": date(2025, 11, 10), "records": records, "submission_id": "receipt", "scope": {"object": body.object.model_dump(), "point_ref": "p", "variety_no": "v"}}]
    products = collection_products({"report": None}, {"rules": [rule]}, accepted)
    assert products["daily"][0]["business_date"] == "2025-11-12"
    assert collection_dates(rule)[:2] == [date(2025, 11, 10), date(2025, 11, 13)]
    assert rule == original
    old = {key: value for key, value in rule.items() if key != "completion_window"}
    with pytest.raises(ValueError, match="assigned business date"):
        _validate_records(old, date(2025, 11, 10), body)


@pytest.mark.parametrize("moments", [("2025-11-09T23:59:00+08:00",), ("2025-11-13T00:00:00+08:00",), ("2099-11-10T09:00:00+08:00",), ("2025-11-10T09:00:00+08:00", "2025-11-12T09:00:00+08:00")])
def test_outside_future_and_mixed_dates_rejected(moments):
    """窗口不放宽未来日期或多日混填；一天的多条独立观测仍可完整提交。"""
    with pytest.raises(ValueError):
        _validate_records(rule_case(), date(2025, 11, 10), submission(*moments))
    records = _validate_records(rule_case(), date(2025, 11, 10), submission("2025-11-12T09:00:00+08:00", "2025-11-12T10:00:00+08:00"))
    assert len(records) == 2


def test_blank_duration_allows_backfill_of_that_day_only():
    """留空的当天任务可迟交当天测量，但不能把次日采样伪装为当天。"""
    rule = {**rule_case(), "completion_window": {"duration_days": None}}
    assert len(_validate_records(rule, date(2025, 11, 10), submission("2025-11-10T00:00:00+08:00"))) == 1
    with pytest.raises(ValueError):
        _validate_records(rule, date(2025, 11, 10), submission("2025-11-11T00:00:00+08:00"))


@pytest.mark.parametrize("duration", [None, 1, 3])
def test_new_fixed_schedule_has_no_overlap_and_uses_actual_day(duration):
    """间隔三天最多覆盖11至13日；14日只属于下一任务，留空仅当天。"""
    setting = PlannedCollectionItem(item_code="item", item_version="1", interval_days=3,
                                    completion_window={"duration_days": duration})
    setting.validate_fixed_schedule()
    assert "frequency_mode" not in setting.model_dump(mode="json")
    rule = {**rule_case(), "window_start": "2025-10-11", "window_end": "2025-10-20",
            "completion_window": {"duration_days": duration}}
    first, second = collection_dates(rule)[:2]
    assert (first, second) == (date(2025, 10, 11), date(2025, 10, 14))
    assert manual_collection_window(rule, first)["end_date"] == ("2025-10-13" if duration == 3 else "2025-10-11")
    with pytest.raises(ValueError):
        _validate_records(rule, first, submission("2025-10-14T08:00:00+08:00"))
    assert len(_validate_records(rule, second, submission("2025-10-14T08:00:00+08:00"))) == 1


@pytest.mark.parametrize("fields", [
    {"interval_days": 3, "completion_window": {"duration_days": 4}},
    {"interval_days": None},
    {"frequency_mode": "event"},
    {"frequency_mode": "inherit"},
])
def test_old_schedules_remain_readable_but_cannot_be_newly_saved(fields):
    """旧事件和重叠配置可准确回读，新保存规则明确拒绝且不静默裁剪。"""
    setting = PlannedCollectionItem(item_code="item", item_version="1", **fields)
    before = setting.model_dump(mode="json")
    assert PlannedCollectionItem.model_validate(before).model_dump(mode="json") == before
    with pytest.raises(ValueError):
        setting.validate_fixed_schedule()
    if fields.get("completion_window"):
        rule = {**rule_case(), **fields}
        assert manual_collection_window(rule, date(2025, 11, 10))["end_date"] == "2025-11-13"
