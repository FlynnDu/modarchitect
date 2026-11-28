# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 00:31
# @Author  : Codex
# @File    : test_collection_safety_matrix.py
"""跨采集周期与实际构表的一致性反例，不用单项通过代替关系链验收。"""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from modarchitect.collection_schedule import annual_windows
from modarchitect.collection_coverage import planned_model_coverage
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.observation_products import daily_model_table
from modarchitect.runtime.contracts import ObservationTable
from modarchitect.runtime.dataset_routes import CreateDataset
from modarchitect.study_calendar import ActivateCollection, expand_calendar


@pytest.mark.parametrize(("first", "last", "start", "end", "expected"), [
    ("02-01", "02-29", "2027-02-01", "2027-03-05", [(date(2027, 2, 1), date(2027, 2, 28))]),
    ("02-29", "03-05", "2027-02-01", "2027-03-10", [(date(2027, 3, 1), date(2027, 3, 5))]),
    ("12-01", "02-29", "2026-12-01", "2027-03-05", [(date(2026, 12, 1), date(2027, 2, 28))]),
    ("02-29", "02-29", "2027-01-01", "2027-12-31", []),
    ("02-01", "02-29", "2028-02-01", "2028-03-05", [(date(2028, 2, 1), date(2028, 2, 29))]),
], ids=["CAL-05-february", "CAL-05-start-boundary", "CAL-05-cross-year", "CAL-05-leap-only", "CAL-05-leap-year"])
def test_leap_boundary_keeps_existing_days_inside_annual_range(first, last, start, end, expected):
    """闰日缺失不等于整段观察期不存在，只执行实际属于月日范围的合法日期。"""
    assert annual_windows([{"start_month_day": first, "end_month_day": last}], date.fromisoformat(start), date.fromisoformat(end)) == expected


def scheduled_observations(plan, table):
    """将明确模拟的四作物资料声明为计划和日值，保留各方法样本及父级背景。"""
    requirements = {row["variable_code"]: row for row in plan["collection_requirements"]}
    indexed, objects = {}, {}
    for row in table["rows"]:
        obj, sample = row["object"], row["sample"]
        objects[obj["field_ref"]] = obj
        for code, value in row["values"].items():
            kind = requirements[code]["unit_kind"]
            sample_ref = sample["point_ref"] if kind == "point" else sample["sample_ref"]
            key = (obj["field_ref"], obj["season_ref"], row["business_date"], sample["point_ref"], sample_ref, code)
            record = {"object": obj, "business_date": row["business_date"], "variety_no": sample["variety_no"],
                      "point_ref": sample["point_ref"], "sample_ref": sample_ref, "variable_code": code,
                      "unit_kind": kind, "value": value, "submission_ids": ["simulated-receipt"]}
            if key in indexed:
                assert indexed[key] == record
            indexed[key] = record
    products = {"issues": [], "daily": list(indexed.values())}
    return {"objects": [{"object": obj} for obj in objects.values()]}, products


def events_from_daily(products):
    """测试输入仅声明未来任务身份，不用虚拟数值冒充采集预览验收。"""
    return [{"kind": "manual", "business_date": date.fromisoformat(row["business_date"]), "spec": {
        "request": {"field_ref": row["object"]["field_ref"], **{key: row[key] for key in ("point_ref", "sample_ref", "variety_no")}},
        "rule": {"indicators": [{"variable": {"code": row["variable_code"]}}]}}} for row in products["daily"]]


@pytest.mark.parametrize(("crop", "expected_rows"), [("potato", 32), ("sugarbeet", 32), ("maize", 32), ("tomato", 24)])
@pytest.mark.parametrize("case", ["complete", "reordered", "missing_input", "other_variety", "fewer_targets"])
def test_four_crop_preview_and_real_pairing_agree(crop, expected_rows, case):
    """四种真实指标组合做预览与构表对照；错身份/缺项拒绝，高频因素不造目标。"""
    from test_four_crop_acceptance import organ_case

    plan, source = organ_case(crop)
    context, products = scheduled_observations(plan, source)
    first_day = min(row["business_date"] for row in source["rows"])
    target = plan["evaluation"]["target_codes"][0]
    feature = next(row["variable_code"] for row in plan["collection_requirements"] if row["variable_code"] != target)
    affected = sum(row["business_date"] == first_day for row in source["rows"])
    if case == "reordered":
        products["daily"].reverse()
    elif case in {"missing_input", "fewer_targets"}:
        removed = feature if case == "missing_input" else target
        products["daily"] = [row for row in products["daily"] if not (row["variable_code"] == removed and row["business_date"] == first_day)]
    elif case == "other_variety":
        for row in products["daily"]:
            if row["variable_code"] == feature and row["business_date"] == first_day:
                row["variety_no"] = "other-variety"
    coverage = planned_model_coverage(plan, context, events_from_daily(products))
    if case in {"missing_input", "other_variety"}:
        assert coverage["planned_rows"] == expected_rows
        assert coverage["incomplete_rows"] == affected
        with pytest.raises(ValueError, match="does not cover"):
            daily_model_table(plan, products)
    else:
        table, _ = daily_model_table(plan, products)
        expected = expected_rows - affected if case == "fewer_targets" else expected_rows
        assert len(table.rows) == coverage["complete_rows"] == coverage["planned_rows"] == expected
        assert coverage["status"] == "covered" and coverage["incomplete_rows"] == 0
        actual = {row.business_date.isoformat() for row in table.rows}
        assert actual == {row["business_date"] for row in coverage["days"]}
        expected_members = [row for row in source["rows"] if case != "fewer_targets" or row["business_date"] != first_day]
        actual_members = {identity_sha256({key: row[key] for key in ("object", "business_date", "sample")}): row
                          for row in table.sealed()["rows"]}
        expected_by_identity = {identity_sha256({key: row[key] for key in ("object", "business_date", "sample")}): row
                                for row in expected_members}
        assert actual_members == expected_by_identity


@pytest.mark.parametrize("year", [2027, 2028])
@pytest.mark.parametrize(("first", "last"), [("02-01", "02-29"), ("02-29", "03-05"), ("12-01", "02-29"), ("02-29", "02-28")])
def test_annual_ranges_equal_calendar_membership_specification(year, first, last):
    """以逐日月日成员资格独立复算，不复用生产端边界展开算法。"""
    start, end = date(year, 1, 1), date(year, 12, 31)
    days = [start + timedelta(days=index) for index in range((end - start).days + 1)]
    expected = {day for day in days if (first <= day.strftime("%m-%d") <= last if first <= last
                                      else day.strftime("%m-%d") >= first or day.strftime("%m-%d") <= last)}
    windows = annual_windows([{"start_month_day": first, "end_month_day": last}], start, end)
    actual = {a + timedelta(days=index) for a, b in windows for index in range((b - a).days + 1)}
    assert actual == expected


def test_source_and_observation_budgets_reject_overflow_without_truncation():
    """公开请求合同允许准确上限，超限拒绝，不能仅处理开头的来源或观测行。"""
    refs = [str(uuid4()) for _ in range(1801)]
    assert len(CreateDataset(source_snapshot_ids=refs[:1800]).source_snapshot_ids) == 1800
    with pytest.raises(ValueError, match="1800"):
        CreateDataset(source_snapshot_ids=refs)
    obj = {"field_ref": "simulated-field", "crop_code": "maize", "season_ref": "simulated-season"}
    rows = [{"object": obj, "business_date": (date(2020, 1, 1) + timedelta(days=day)).isoformat(),
             "values": {"lai": 2.0}} for day in range(5001)]
    columns = [{"code": "lai", "name": "叶面积指数", "unit": "m2_m2", "value_kind": "observed"}]
    assert len(ObservationTable(columns=columns, rows=rows[:5000]).rows) == 5000
    with pytest.raises(ValueError, match="5000"):
        ObservationTable(columns=columns, rows=rows)


def test_calendar_budget_keeps_all_events_or_rejects_the_application():
    """自动日历达到20000条仍保留全部身份，超过上限不得返回被截断的成功安排。"""
    context = {"objects": [{"object": {"field_ref": "simulated-field-" + str(index),
                "crop_code": "maize", "season_ref": "simulated-season"}} for index in range(200)]}
    rule = {"rule_code": "simulated-weather", "window_start": "2025-01-01", "window_end": "2025-04-10",
            "interval_days": 1, "local_time": "06:00"}
    events = expand_calendar({"context_json": context}, [], [rule], ActivateCollection())
    assert len(events) == len({row["identity_sha256"] for row in events}) == 20000
    with pytest.raises(ValueError, match="20000"):
        expand_calendar({"context_json": context}, [], [{**rule, "window_end": "2025-04-11"}], ActivateCollection())
