# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 22:14
# @Author  : Codex
# @File    : test_annual_collection_schedule.py
"""年度观察周期、品种参考阶段及日历落地范围的正反例。"""

from copy import deepcopy
from datetime import date

import httpx
import pytest

from modarchitect.collection_schedule import annual_windows, collection_dates, date_allowed, schedule_windows
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.crop_varieties import read_variety_stage_schedule
from modarchitect.crop_varieties import VarietyStageAnchorRequired, VarietyStagesUnavailable


WINDOWS = [{"start_month_day": "03-01", "end_month_day": "05-24"},
           {"start_month_day": "07-18", "end_month_day": "09-28"},
           {"start_month_day": "12-01", "end_month_day": "02-28"}]


@pytest.mark.parametrize("year", [2026, 2027, 2028])
def test_shared_windows_are_reusable_and_keep_gaps(year):
    """同一方案换年份仍展开跨年范围，不能把跨度内空白月作为执行期。"""
    periods = annual_windows(WINDOWS, date(year, 1, 1), date(year, 12, 31))
    spring = ([(date(year, 1, 1), date(year, 2, 28)), (date(year, 3, 1), date(year, 5, 24))]
              if year == 2028 else [(date(year, 1, 1), date(year, 5, 24))])
    assert periods == spring + [(date(year, 7, 18), date(year, 9, 28)), (date(year, 12, 1), date(year, 12, 31))]


@pytest.mark.parametrize("rows", [
    [{"start_month_day": "02-30", "end_month_day": "03-01"}],
    [{"start_month_day": "2026-03-01", "end_month_day": "05-24"}],
    [WINDOWS[0], WINDOWS[0]],
    [WINDOWS[2], {"start_month_day": "01-01", "end_month_day": "02-01"}],
])
def test_invalid_or_overlapping_periods_are_rejected(rows):
    """非法月日、带年份、重叠和跨年重复均明确拒绝。"""
    with pytest.raises(ValueError):
        annual_windows(rows, date(2026, 1, 1), date(2027, 12, 31))


def test_leap_day_does_not_silently_shift():
    """仅闰日的窗口不暗改成二月二十八日。"""
    rows = [{"start_month_day": "02-29", "end_month_day": "02-29"}]
    assert annual_windows(rows, date(2027, 1, 1), date(2027, 12, 31)) == []
    assert annual_windows(rows, date(2028, 1, 1), date(2028, 12, 31)) == [(date(2028, 2, 29), date(2028, 2, 29))]


def variety_boundary(monkeypatch, crop="potato"):
    """模拟上游传输，完整走实际登记摘要、模板验证和日期推算。"""
    stages = [{"code": code, "name": code} for code in ["sowing", "vegetative", "organ_growth"]]
    durations = {"sowing": 8, "vegetative": 15, "organ_growth": 60}
    template = {"crop_code": crop, "template_version": "test.1", "stages": {"crop_observation_stages": stages, "crop_observation_stages_status": "approved"},
                "request_schema": {"properties": {"stage_durations_days": {"type": "object", "required": list(durations),
                    "additionalProperties": False, "properties": {code: {"type": "integer", "minimum": 1} for code in durations}}}}}
    template["template_sha256"] = identity_sha256(template)
    registration = {"variety_no": "sim-" + crop, "crop_code": crop, "template_version": "test.1", "template_sha256": template["template_sha256"],
                    "stage_durations_days": durations, "reference_growth_cycle_days": 83, "stage_durations_sha256": identity_sha256(durations)}
    monkeypatch.setenv("MODARCHITECT_MLGROWTH_URL", "https://stage-fixture.invalid")

    def get(url, **kwargs):
        """仅两个准确地址可调用，不允许客户端控制目标路径或模板版本。"""
        if url.endswith("/variety-template"):
            assert kwargs["params"] == {"template_version": "test.1"}
            value = template
        else:
            assert url.endswith("/api/crops/varieties/sim-" + crop)
            value = registration
        return httpx.Response(200, json=deepcopy(value), request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    return template, registration


@pytest.mark.parametrize("crop", ["potato", "sugarbeet", "maize", "tomato"])
def test_reference_stages_intersect_shared_windows_and_frequency(monkeypatch, crop):
    """四作物同一日期算法，模拟23天后形成目标器官；不硬编码作物分支。"""
    template, _ = variety_boundary(monkeypatch, crop)
    snapshot = read_variety_stage_schedule(crop, "sim-" + crop, date(2026, 11, 27), template["template_sha256"])
    assert snapshot["stages"][2]["start_date"] == "2026-12-20"
    assert snapshot["stages"][2]["end_date"] == "2027-02-17"
    selected = {"growth_stages": {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]}}
    result = schedule_windows({"observation_windows": WINDOWS}, {"variety_stage_schedule": snapshot}, selected, date(2026, 11, 27), date(2027, 5, 27))
    rule = {"window_start": "2026-12-20", "window_end": "2027-02-17", "interval_days": 5, **result}
    days = collection_dates(rule)
    assert len(days) == 12 and days[0] == date(2026, 12, 20) and days[-1] == date(2027, 2, 13)
    assert not date_allowed(rule, date(2026, 12, 19)) and not date_allowed(rule, date(2026, 12, 21))
    assert snapshot["basis"] == "variety_reference_days"


@pytest.mark.parametrize("mutation", ["crop", "variety", "template", "digest", "missing", "boolean", "negative"])
def test_invalid_variety_reference_is_never_used(monkeypatch, mutation):
    """错身份、版本、摘要、缺失或非整数天数不降级成全周期排程。"""
    template, registration = variety_boundary(monkeypatch)
    if mutation == "crop":
        registration["crop_code"] = "maize"
    elif mutation == "variety":
        registration["variety_no"] = "wrong"
    elif mutation == "template":
        template["stages"]["crop_observation_stages"].reverse()
    elif mutation == "digest":
        registration["stage_durations_sha256"] = "f" * 64
    elif mutation == "missing":
        registration.pop("stage_durations_days")
    else:
        registration["stage_durations_days"]["sowing"] = True if mutation == "boolean" else -1
    with pytest.raises(ValueError):
        read_variety_stage_schedule("potato", "sim-potato", date(2026, 11, 27), template["template_sha256"])


def test_disconnected_windows_reanchor_and_reject_gap_events():
    """两个窗口分别从首日重复，手工事件也不能插入间隙。"""
    definition = {"observation_windows": [{"start_month_day": "04-01", "end_month_day": "04-06"}, {"start_month_day": "04-10", "end_month_day": "04-15"}]}
    windows = schedule_windows(definition, {}, {}, date(2026, 4, 1), date(2026, 4, 30))
    rule = {"window_start": "2026-04-01", "window_end": "2026-04-15", "interval_days": 5, **windows}
    assert [day.day for day in collection_dates(rule)] == [1, 6, 10, 15]
    with pytest.raises(ValueError):
        collection_dates({**rule, "interval_days": None}, (date(2026, 4, 8),))
    assert schedule_windows({}, {}, {}, date(2026, 4, 1), date(2026, 4, 30)) == {}


@pytest.mark.parametrize("month", ["01", "08"])
def test_stage_outside_window_is_rejected_instead_of_emitting_empty_ranges(monkeypatch, month):
    """预计阶段在窗口之前或之后均无可执行日期，不能封存倒置区间。"""
    template, _ = variety_boundary(monkeypatch)
    snapshot = read_variety_stage_schedule("potato", "sim-potato", date(2026, 4, 1), template["template_sha256"])
    chosen = {"growth_stages": {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]}}
    plan = {"observation_windows": [{"start_month_day": month + "-01", "end_month_day": month + "-28"}]}
    with pytest.raises(ValueError, match="没有交集"):
        schedule_windows(plan, {"variety_stage_schedule": snapshot}, chosen, date(2026, 1, 1), date(2026, 12, 31))


def test_only_intersecting_windows_are_kept(monkeypatch):
    """跨年三窗口中只保留实际有阶段交集的一段。"""
    template, _ = variety_boundary(monkeypatch)
    snapshot = read_variety_stage_schedule("potato", "sim-potato", date(2026, 4, 1), template["template_sha256"])
    setting = {"growth_stages": {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]}}
    assert schedule_windows({"observation_windows": WINDOWS}, {"variety_stage_schedule": snapshot}, setting, date(2026, 1, 1), date(2026, 12, 31)) == {
        "execution_windows": [{"start_date": "2026-04-24", "end_date": "2026-05-24"}]}


def test_zero_day_cycle_reference_and_unsupported_anchor(monkeypatch):
    """新版同日起点允许零天，但独立周期不能偷用播种日期锚定。"""
    template, registration = variety_boundary(monkeypatch)
    template["production_profile"] = {"cycles": [{"code": "field", "stages": template["stages"]["crop_observation_stages"]}]}
    stage_schema = template["request_schema"]["properties"]["stage_durations_days"]
    stage_schema["properties"]["sowing"]["minimum"] = 0
    template["request_schema"]["properties"]["reference_cycles"] = {
        "type": "object", "properties": {"field": stage_schema}, "required": ["field"], "additionalProperties": False}
    registration["reference_cycles"] = {"field": {"sowing": 0, "vegetative": 15, "organ_growth": 60}}
    registration["reference_cycles_sha256"] = identity_sha256(registration["reference_cycles"])
    registration["reference_cycle_totals_days"] = {"field": 75}
    template.pop("template_sha256")
    registration["template_sha256"] = template["template_sha256"] = identity_sha256(template)
    snapshot = read_variety_stage_schedule("potato", "sim-potato", date(2026, 4, 1), template["template_sha256"])
    assert snapshot["stages"][0]["same_day_onset"] and snapshot["stages"][1]["start_date"] == "2026-04-01"
    setting = {"growth_stages": {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["sowing"]}}
    assert schedule_windows({"observation_windows": WINDOWS}, {"variety_stage_schedule": snapshot}, setting, date(2026, 4, 1), date(2026, 8, 1)) == {
        "execution_windows": [{"start_date": "2026-04-01", "end_date": "2026-04-01"}]}
    registration["reference_cycle_totals_days"]["field"] = 74
    with pytest.raises(ValueError, match="时长"):
        read_variety_stage_schedule("potato", "sim-potato", date(2026, 4, 1), template["template_sha256"])
    template["production_profile"]["cycles"].append({"code": "second", "stages": []})
    template.pop("template_sha256")
    registration["template_sha256"] = template["template_sha256"] = identity_sha256(template)
    with pytest.raises(VarietyStageAnchorRequired, match="起始日期"):
        read_variety_stage_schedule("potato", "sim-potato", date(2026, 4, 1), template["template_sha256"])


def test_upstream_unavailable_never_falls_back_to_fake_durations(monkeypatch):
    """上游404即使在显式模拟部署也不生成假品种日历。"""
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "1")
    monkeypatch.setattr(httpx, "get", lambda url, **kwargs: httpx.Response(404, request=httpx.Request("GET", url)))
    with pytest.raises(VarietyStagesUnavailable):
        read_variety_stage_schedule("potato", "missing", date(2026, 4, 1), "a" * 64)
