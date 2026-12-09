# -*- coding: utf-8 -*-
# @Time    : 2026/12/09 18:00
# @Author  : Codex
# @File    : collection_frequency_diagnostics.py
"""诊断跨采集项的周期与同日覆盖，只提供显式配对操作建议。"""

from math import lcm

from .collection_schedule import manual_interval
from .contracts.research.observation_alignment import supports_past_inputs


_FAST_MICROCLIMATE = frozenset({
    "canopy_ppfd_observed",
    "canopy_air_co2_ppm",
    "root_zone_temperature_10cm",
    "substrate_water_content_observed",
    "greenhouse_air_temperature",
    "greenhouse_relative_humidity",
    "greenhouse_root_zone_water_content",
    "greenhouse_canopy_temperature",
    "greenhouse_canopy_air_temperature_difference",
})
_SLOW_PAST_INPUTS = frozenset({
    "soil_nitrate_n_0_20cm",
    "soil_olsen_p_0_20cm",
    "soil_exchangeable_k_0_20cm",
})
_FAST_CAUTION = "这类原位读数随光照、通风、温度或灌溉快速变化。优先同步实测；跨日采用须验证代表性并填写依据。"


def draft_schedules(definition: dict, items) -> list[dict]:
    """从已解析的准确目录分组读取编辑中计划的固定采样间隔。"""
    settings = {(row["item_code"], row["item_version"]): row for row in definition.get("collection_plan") or ()}
    requirements = {row["catalog_binding"]["contract_sha256"]: row for row in definition["collection_requirements"]
                    if row.get("catalog_binding") and row["source"] == "manual"}
    result = []
    for item in items:
        setting = settings.get((item.item_code, item.item_version))
        if item.is_automatic or not setting or setting.get("enabled") is False:
            continue
        for indicator in item.indicators:
            requirement = requirements.get(indicator.source_binding.contract_sha256)
            if not requirement:
                continue
            try:
                days = manual_interval(definition, setting, requirement.get("interval_days"))
            except ValueError:
                # 未填写间隔的草稿仍由原计划校验提示。
                continue
            if type(days) is not int or days < 1:
                continue
            result.append({"item_code": item.item_code, "item_version": item.item_version,
                           "interval_days": days, "variable_codes": [requirement["variable_code"]]})
    return result


def _cadence_estimate(reference_interval: int, periods) -> dict:
    """无地块日历时按共同起日计算长期每月、首窗口和目标覆盖估计。"""
    cycle = lcm(*periods)
    return {
        "basis": "common_start_periodic",
        "reference_target_interval_days": reference_interval,
        "overlap_cycle_days": cycle,
        "expected_overlaps_per_30_days": 30 / cycle,
        "aligned_first_30_days_count": 1 + 29 // cycle,
        "estimated_target_overlap_rate": reference_interval / cycle,
    }


def _cadence_warning(estimate: dict | None) -> str:
    """预警同时说明估计假设、可行修改和多地块联合训练的作用。"""
    if estimate:
        text = (
            "固定频率存在错配。按同日起采且阶段窗口有交集估算，每 %s 天重合 1 次，"
            "长期平均每 30 天约 %.2f 次，首 30 天有 %s 次，占参考目标采集日约 %.2f%%。"
        ) % (
            estimate["overlap_cycle_days"], estimate["expected_overlaps_per_30_days"],
            estimate["aligned_first_30_days_count"], 100 * estimate["estimated_target_overlap_rate"],
        )
    else:
        text = "采集安排存在错配。请结合各项周期、起点与阶段窗口核对可用的同日观测。"
    return text + (
        "可统一频率和起点，或按倍数设置间隔并同日起采，例如 3 天与 6 天。"
        "单地块有效样本不足时，可联合多个具备独立采样证据的地块训练，并逐块核对实际同日覆盖。"
    )


def frequency_alignment(
    definition: dict, schedules: list[dict], *, coverage: dict | None = None, nominal: dict | None = None,
) -> dict:
    """启用的人工周期项按指标端口比较，地块上下文存在时使用已展开的同日统计。"""
    targets = set(definition["evaluation"]["target_codes"])
    needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
              for code in recipe.get("variable_codes", ())}
    requirements = {row["variable_code"]: row for row in definition["collection_requirements"]}
    names = {row["code"]: row["name"] for row in definition["variables"]}
    scheduled = {code: row for row in schedules if type(row["interval_days"]) is int and row["interval_days"] > 0
                 for code in row["variable_codes"]}
    target_days = {scheduled[code]["interval_days"] for code in targets & scheduled.keys()}
    reference_interval = min(target_days, default=None)
    target_interval = reference_interval if len(target_days) == 1 else None
    periods = {scheduled[code]["interval_days"] for code in needed & scheduled.keys()}
    estimate = (_cadence_estimate(reference_interval, periods | target_days)
                if reference_interval and needed and (needed | targets) <= scheduled.keys() else None)
    nominal = nominal or {}
    target_dates = nominal.get("target_dates")
    window = nominal.get("window_pairing") or {}
    window_target_dates = window.get("target_dates")
    mismatch = []
    comparisons = (needed - targets) & scheduled.keys()
    if len(target_days) > 1:
        comparisons |= {code for code in targets & scheduled.keys() if scheduled[code]["interval_days"] != reference_interval}
    for code in sorted(comparisons):
        schedule = scheduled[code]
        interval = schedule["interval_days"]
        overlap = nominal.get("input_overlap_dates", {}).get(code)
        if not target_days or (
            target_days == {interval} and (overlap is None or overlap == target_dates
                                           or code not in nominal.get("date_gap_inputs", ()))
        ):
            continue
        pair_estimate = _cadence_estimate(reference_interval, (*target_days, interval))
        window_overlap = window.get("input_overlap_dates", {}).get(code)
        requirement = requirements[code]
        catalog_code = (requirement.get("catalog_binding") or {}).get("code")
        mismatch.append({
            "variable_code": code, "name": names.get(code, code),
            "item_code": schedule["item_code"], "item_version": schedule["item_version"],
            "input_interval_days": interval,
            "overlap_cycle_days": pair_estimate["overlap_cycle_days"],
            "cadence_estimate": pair_estimate,
            "estimated_overlap_days": overlap,
            "overlap_rate": overlap / target_dates if overlap is not None and target_dates else None,
            **({"window_overlap_days": window_overlap,
                "window_overlap_rate": window_overlap / window_target_dates if window_target_dates else None}
               if window_overlap is not None else {}),
            "temporal_volatility": "fast_microclimate" if catalog_code in _FAST_MICROCLIMATE else "slow",
        })
    result = {
        "status": "mismatched" if mismatch else "aligned",
        "basis": "bound_calendar" if coverage is not None else "draft_intervals",
        "target_interval_days": target_interval, "target_days": target_dates,
        "estimated_overlap_days": nominal.get("same_day_dates"),
        "same_day_rows": nominal.get("same_day_rows"),
        "incomplete_rows_policy": (coverage or {}).get("incomplete_policy",
                                                       (definition.get("observation_alignment") or {}).get("incomplete_rows", "reject")),
        "mismatched_inputs": mismatch, "suggestions": [],
    }
    if estimate:
        result["cadence_estimate"] = estimate
    if mismatch:
        if coverage is None and estimate is None:
            item = mismatch[0]
            warning = "以下仅估算%s与目标的固定周期。%s" % (item["name"], _cadence_warning(item["cadence_estimate"]))
        else:
            warning = _cadence_warning(estimate if coverage is None else None)
        result["warning"] = warning
        result["suggestions"] = _suggestions(definition, mismatch, nominal, requirements, warning)
    if window:
        result["completion_window"] = _same_day_summary(window)
    if coverage is not None:
        result["coverage"] = {
            key: coverage[key] for key in ("basis", "complete_rows", "complete_dates", "same_day_rows",
                                          "past_input_rows", "incomplete_rows", "can_activate", "feasibility", "paired_threshold_summary", "incomplete_policy_source")
            if key in coverage
        }
    return result


def _same_day_summary(pairing: dict) -> dict:
    """只展示可同步取得的来源日期及各变量规格门槛。"""
    thresholds = pairing.get("same_day_threshold_summary")
    rows = pairing.get("same_day_rows")
    return {
        "same_day_dates": pairing.get("same_day_dates"),
        "same_day_rows": rows,
        "threshold_summary": thresholds,
        "meets_sampling_thresholds": (rows > 0 and all(row["met_by_this_study"] for row in thresholds)) if thresholds else None,
    }


def _suggestions(definition: dict, mismatch: list[dict], nominal: dict, requirements: dict, warning: str) -> list[dict]:
    """先同步真实测量，再报告缺行排除和逐指标过去窗口的适用边界。"""
    suggestions = [
        {"action": "sync_intervals", "message": warning},
        {"action": "exclude_incomplete", "message": "仅采用满足全部配对条件的目标行，构表保留缺行原因。需另核验训练门槛。",
         "available": supports_past_inputs(definition, exclude_only=True),
         **_same_day_summary(nominal)},
    ]
    candidates = []
    for row in mismatch:
        code = row["variable_code"]
        if not supports_past_inputs(definition, code):
            continue
        catalog_code = (requirements[code].get("catalog_binding") or {}).get("code")
        fast = row["temporal_volatility"] == "fast_microclimate"
        slow = catalog_code in _SLOW_PAST_INPUTS
        caution = _FAST_CAUTION if fast else None if slow else "当前指标没有已核对的跨日时效依据，请先验证有效间隔。"
        candidates.append({
            "variable_code": code,
            "suggested_max_age_days": 1 if slow else None,
            **({"caution": caution} if caution else {}),
        })
    if candidates:
        suggestions.append({
            "action": "configure_past_inputs",
            "message": "逐项核定可接受的最大日龄并填写依据，只采用同一生育期内更早的实测输入。缓变项可从 1 天评估。",
            "inputs": candidates,
            **({"caution": _FAST_CAUTION} if any(row["temporal_volatility"] == "fast_microclimate" for row in mismatch) else {}),
        })
    return suggestions
