# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 22:03
# @Author  : Codex
# @File    : collection_schedule.py
"""人工和自动采集共用的年度观察窗口、预计物候交集和冻结日期校验。"""

from calendar import isleap
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .contracts.research.collection_settings import AnnualObservationWindow, validate_observation_windows
from .contracts.research.business_context import collection_season


def manual_interval(definition: dict, setting: dict, fallback: int | None) -> int | None:
    """新版严格采用单项频率，旧版继承和原指标频率保留原意。"""
    timing = definition.get("collection_timing")
    if timing and timing.get("version") == "2.0" and setting.get("frequency_mode") not in {None, "interval", "event"}:
        raise ValueError("Manual collection requires an explicit per-item frequency")
    if setting.get("frequency_mode") == "event":
        return None
    if timing is None or timing.get("version") == "2.0":
        interval = setting.get("interval_days")
        if timing and interval is None:
            raise ValueError("Manual interval collection requires a per-item interval")
        return interval or fallback
    return setting.get("interval_days") or timing["manual_interval_days"]


def planned_growth_stage(context: dict, rule: dict, day: date) -> dict | None:
    """从封存品种日程回读允许阶段，作为计划依据而非实际物候证据。"""
    snapshot = context.get("variety_stage_schedule")
    selected = rule.get("growth_stages")
    if not snapshot or (selected and snapshot["template_sha256"] != selected["template_sha256"]):
        return None
    stages = [row for row in snapshot["stages"]
              if (row["duration_days"] > 0 or row.get("same_day_onset"))
              and row["start_date"] <= day.isoformat() <= row["end_date"]
              and (not selected or row["code"] in selected["stage_codes"])]
    if not stages:
        return None
    return {"basis": "variety_reference_days", "business_date": day.isoformat(), "stages": stages,
            **{key: snapshot[key] for key in ("sowing_date", "variety_no", "template_sha256", "durations_sha256")}}


def annual_windows(raw: list, start: date, end: date) -> list[tuple[date, date]]:
    """展开种植期涉及的年份，跨年首段从前一年开始，缺闰日不伪造日期。"""
    windows = tuple(AnnualObservationWindow.model_validate(row) for row in raw)
    validate_observation_windows(windows)
    result = []
    for year in range(max(1, start.year - 1), end.year + 1):
        for window in windows:
            try:
                last_year = year + (window.start_month_day > window.end_month_day)
                # 非闰年仍保留区间内存在的日期；单独02-29得到倒置边界，自然为空。
                first_day = "03-01" if window.start_month_day == "02-29" and not isleap(year) else window.start_month_day
                last_day = "02-28" if window.end_month_day == "02-29" and not isleap(last_year) else window.end_month_day
                first = date.fromisoformat("%04d-%s" % (year, first_day))
                last = date.fromisoformat("%04d-%s" % (last_year, last_day))
            except ValueError:
                continue
            if max(start, first) <= min(end, last):
                result.append((max(start, first), min(end, last)))
    return merge_windows(result)


def merge_windows(windows: list[tuple[date, date]]) -> list[tuple[date, date]]:
    """相邻允许日段保持连续频率，交叠只生成一次任务。"""
    result = []
    for start, end in sorted(windows):
        if result and (start - result[-1][1]).days <= 1:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def schedule_windows(definition: dict, context: dict, setting: dict, start: date, end: date, *, align_manual: bool = False) -> dict:
    """新年度计划求交并封存；旧规则不增字段，保持既有摘要与频率相位。"""
    if definition.get("observation_windows") is None:
        if (definition.get("collection_timing") or {}).get("version") == "2.0":
            raise ValueError("Save annual observation windows before scheduling collection")
        return {}
    windows = annual_windows(definition["observation_windows"], start, end)
    stages = setting.get("growth_stages") or {}
    if stages.get("mode") == "selected":
        snapshot = context.get("variety_stage_schedule")
        if not snapshot or snapshot["template_sha256"] != stages["template_sha256"]:
            raise ValueError("缺少与计划阶段版本一致的品种参考时长，无法生成预计采集日期。")
        chosen = [row for row in snapshot["stages"] if row["code"] in stages["stage_codes"]]
        if set(stages["stage_codes"]) != {row["code"] for row in chosen}:
            raise ValueError("所选阶段与品种参考周期不一致。")
        windows = merge_windows([(max(first, date.fromisoformat(stage["start_date"])), min(last, date.fromisoformat(stage["end_date"])))
                                 for first, last in windows for stage in chosen if (stage["duration_days"] > 0 or stage.get("same_day_onset"))
                                 and max(first, date.fromisoformat(stage["start_date"])) <= min(last, date.fromisoformat(stage["end_date"]))])
    if not windows:
        raise ValueError("观察周期、生育阶段与指标允许窗口没有交集，无法生成采集任务。请核对计划与品种时长。")
    result = [{"start_date": first.isoformat(), "end_date": last.isoformat()} for first, last in windows]
    if align_manual and definition.get("collection_timing"):
        season_start, season_end = collection_season(context)
        shared = annual_windows(definition["observation_windows"], season_start, season_end)
        for row in result:
            first = date.fromisoformat(row["start_date"])
            row["sampling_anchor"] = next(a.isoformat() for a, b in shared if a <= first <= b)
    return {"execution_windows": result}


def date_allowed(rule: dict, day: date) -> bool:
    """录入、手动任务与事件日期按同一冻结多段范围检查，禁止穿过窗口间隙。"""
    windows = rule.get("execution_windows") or [{"start_date": rule["window_start"], "end_date": rule["window_end"]}]
    return any(date.fromisoformat(row["start_date"]) <= day <= date.fromisoformat(row["end_date"])
               and (not rule["interval_days"] or (day - date.fromisoformat(row.get("sampling_anchor", row["start_date"]))).days % rule["interval_days"] == 0)
               for row in windows)


def manual_collection_window(rule: dict, day: date) -> dict | None:
    """推导一次全天采集的含首尾窗口，在允许日段末尾截断，不越过阶段或季节。"""
    policy = rule.get("completion_window")
    if policy is None:
        return None
    windows = rule.get("execution_windows") or [{"start_date": rule["window_start"], "end_date": rule["window_end"]}]
    end = next(date.fromisoformat(row["end_date"]) for row in windows
               if date.fromisoformat(row["start_date"]) <= day <= date.fromisoformat(row["end_date"]))
    length = policy.get("duration_days") or 1
    end = day + timedelta(days=min(length - 1, (end - day).days))
    return {"start_date": day.isoformat(), "end_date": end.isoformat()}


def observation_business_date(record: dict) -> date:
    """真实日期直接归日；旧观测时刻仍按北京时间解释，不补造新时刻。"""
    if "observed_on" in record:
        return date.fromisoformat(record["observed_on"])
    return datetime.fromisoformat(record["observed_at"]).astimezone(ZoneInfo("Asia/Shanghai")).date()


def record_business_date(rule: dict, planned_day: date, record: dict) -> date:
    """新全天合同按实际北京时间归日，历史回执保持原任务日期解释。"""
    if "observed_on" not in record and rule.get("completion_window") is None:
        return planned_day
    return observation_business_date(record)


def collection_dates(rule: dict, events: tuple[date, ...] = ()) -> list[date]:
    """每个不连续窗口从首个有效日按频率执行，事件也必须落在有效交集内。"""
    interval = rule["interval_days"]
    if interval is None:
        if not events or any(not date_allowed(rule, day) for day in events):
            raise ValueError("Event-based collection requires explicit dates inside its execution window")
        return sorted(events)
    if events:
        raise ValueError("Fixed interval collection does not accept event dates")
    windows = rule.get("execution_windows") or [{"start_date": rule["window_start"], "end_date": rule["window_end"]}]
    result = []
    for row in windows:
        first, last = date.fromisoformat(row["start_date"]), date.fromisoformat(row["end_date"])
        anchor = date.fromisoformat(row.get("sampling_anchor", row["start_date"]))
        offset = (-(first - anchor).days) % interval
        result.extend(first + timedelta(days=n) for n in range(offset, (last - first).days + 1, interval))
    if not result:
        raise ValueError("No collection date matches the shared interval inside the allowed windows")
    return result
