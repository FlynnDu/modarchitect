# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:45
# @Author  : Antigravity
# @File    : pipeline.py
"""6 阶段可复现农学宽表 ETL 清洗执行器，支持零重叠锚点回溯、慢变特征跨季、周期/季次时间轴与血缘审计。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import math
from statistics import mean, median, pstdev
from typing import Any

from .registry import classify_variable_tier
from .spec import (
    CleaningPipelineSpec,
    FeatureCleaningRule,
    GREEN_TRAIN_ONLY_POLICIES,
    ScaleAggregation,
    TimeAxis,
    WINDOW_OP_TO_AGG,
    YELLOW_MISSING_POLICIES,
)

_SLOW_BACKGROUND_KEYWORDS = (
    "soil_n",
    "soil_p",
    "soil_k",
    "soil_ph",
    "soil_om",
    "organic",
    "nitrate",
    "ammonium",
    "bulk_density",
    "texture",
    "basal_",
)


def _is_slow_background_feature(code: str) -> bool:
    """识别慢变土壤理化/底肥背景属性（不含高频土壤含水率/电导率）。"""
    norm = (code or "").strip().lower()
    if "moist" in norm or "vwc" in norm:
        return False
    return "soil" in norm or any(token in norm for token in _SLOW_BACKGROUND_KEYWORDS)


@dataclass
class ExclusionReport:
    """清洗各阶段丢弃、跨日对齐、目标行保护与补值计数，支持海豚任务审计。"""

    total_raw_records: int = 0
    dropped_void_or_future: int = 0
    deduplicated_records: int = 0
    dropped_bounds_values: int = 0
    flagged_outliers: int = 0
    aligned_cells: int = 0
    season_carried_cells: int = 0
    imputed_cells: int = 0
    preserved_partial_rows: int = 0
    dropped_incomplete_rows: int = 0
    retained_rows: int = 0
    fallback_to_plot_grain: bool = False
    deferred_train_imputers: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_raw_records": self.total_raw_records,
            "dropped_void_or_future": self.dropped_void_or_future,
            "deduplicated_records": self.deduplicated_records,
            "dropped_bounds_values": self.dropped_bounds_values,
            "flagged_outliers": self.flagged_outliers,
            "aligned_cells": self.aligned_cells,
            "season_carried_cells": self.season_carried_cells,
            "imputed_cells": self.imputed_cells,
            "preserved_partial_rows": self.preserved_partial_rows,
            "dropped_incomplete_rows": self.dropped_incomplete_rows,
            "retained_rows": self.retained_rows,
            "fallback_to_plot_grain": self.fallback_to_plot_grain,
            "deferred_train_imputers": dict(self.deferred_train_imputers),
        }


@dataclass
class CleaningResult:
    """宽表清洗输出：标准化行集、时间轴语义、逐格血缘与剔除审计报告。"""

    rows: list[dict[str, Any]]
    cell_lineage: list[dict[str, str]]
    report: ExclusionReport
    time_axis: TimeAxis = "day"
    blocked_reason: str | None = None
    source_records: list[dict[str, Any]] = field(default_factory=list)


def _aggregate(values: list[float], method: ScaleAggregation) -> float:
    if method == "median":
        return float(median(values))
    if method == "std":
        return 0.0 if len(values) <= 1 else float(pstdev(values))
    if method == "sum":
        return float(sum(values))
    if method == "max":
        return float(max(values))
    if method == "min":
        return float(min(values))
    return float(mean(values))


def _collapse_window(
    pts: list[tuple[date, float]],
    eff_op: str,
    fallback_agg: ScaleAggregation,
) -> float:
    """统一执行时间窗口内多条观测聚合（最近实测或指定统计算子）。"""
    if eff_op == "asof_latest":
        latest_d = max(d for d, _ in pts)
        return _aggregate([v for d, v in pts if d == latest_d], fallback_agg)
    return _aggregate([v for _, v in pts], WINDOW_OP_TO_AGG.get(eff_op, fallback_agg))


def _to_date(value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    return date.fromisoformat(str(value)[:10])


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return num


class CleaningEngine:
    """无状态 6 阶段农学 ETL 清洗引擎，供海豚构表与干跑预览共用。"""

    def __init__(self, *, trace_sources: bool = False, prediction_window: tuple[date, date] | None = None):
        """应用取数可追踪实际入选日期，预测窗口只约束无标签锚点，训练沿用原行为。"""
        self.trace_sources = trace_sources
        self.prediction_window = prediction_window

    def _trace(self, row: dict, code: str, dates, *, latest=False, broadcast=False) -> None:
        """沿实际聚合分支保留来源日期及点位，最近值只记录胜出日。"""
        if self.trace_sources:
            point = "" if broadcast else row["point_ref"]
            days = set(dates)
            row.setdefault("_sources", {})[code] = [(point, day) for day in ([max(days)] if latest else sorted(days))]

    def run(
        self,
        observations: list[dict[str, Any]],
        spec: CleaningPipelineSpec,
        variables: list[dict[str, Any]],
        *,
        as_of: datetime | None = None,
    ) -> CleaningResult:
        spec.validate_against_variables(variables)
        time_axis = spec.resolved_time_axis()
        report = ExclusionReport(total_raw_records=len(observations))
        var_codes = [str(v["code"]) for v in variables if v.get("code")]
        var_meta = {str(v["code"]): v for v in variables if v.get("code")}
        target_codes = {
            code for code, meta in var_meta.items() if str(meta.get("role", "")).lower() in {"target", "validation"}
        }

        # Stage 1: 溯源与可见性过滤（剔除作废与晚于 as_of 的未来记录）
        eligible: list[dict[str, Any]] = []
        for obs in observations:
            if str(obs.get("void_reason") or "").strip():
                report.dropped_void_or_future += 1
                continue
            avail = obs.get("available_at")
            if as_of is not None and isinstance(avail, datetime) and avail > as_of:
                report.dropped_void_or_future += 1
                continue
            eligible.append(obs)

        # Stage 2: 同槽位修订去重
        deduped = self._deduplicate(eligible, spec, report)

        # Stage 3: 物理值域校验与异常标记/剔除
        screened = self._screen_bounds(deduped, spec, report)

        # Stage 4: 时空粒度对齐、零重叠回溯窗口与时间轴元数据生成
        rows, lineage = self._align_and_pivot(screened, spec, var_codes, var_meta, report)

        # Stage 5: 黄线受控插值 + 绿线训练期延迟记录（红线零插值）
        self._apply_imputation(rows, lineage, spec, var_meta, report)

        # Stage 6: 完整度门禁（reject / exclude / preserve_target）
        final_rows: list[dict[str, Any]] = []
        final_lineage: list[dict[str, str]] = []
        for row, lin in zip(rows, lineage):
            missing_targets = [code for code in target_codes if row.get(code) is None]
            missing_cols = [
                code
                for code in var_codes
                if row.get(code) is None and code not in report.deferred_train_imputers
            ]
            if spec.incomplete_rows == "preserve_target":
                if missing_targets or (not target_codes and len(missing_cols) == len(var_codes)):
                    report.dropped_incomplete_rows += 1
                    continue
                if missing_cols:
                    report.preserved_partial_rows += 1
                final_rows.append(row)
                final_lineage.append(lin)
                continue
            if missing_cols:
                report.dropped_incomplete_rows += 1
                if spec.incomplete_rows == "reject":
                    report.retained_rows = 0
                    return CleaningResult(
                        rows=[],
                        cell_lineage=[],
                        report=report,
                        time_axis=time_axis,
                        blocked_reason=f"存在缺失指标行（{', '.join(missing_cols)}），按 reject 策略停止构表",
                    )
                continue
            final_rows.append(row)
            final_lineage.append(lin)

        report.retained_rows = len(final_rows)
        return CleaningResult(rows=final_rows, cell_lineage=final_lineage, report=report, time_axis=time_axis,
                              source_records=screened if self.trace_sources else [])

    def _deduplicate(
        self,
        records: list[dict[str, Any]],
        spec: CleaningPipelineSpec,
        report: ExclusionReport,
    ) -> list[dict[str, Any]]:
        buckets: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
        for rec in records:
            slot = (
                int(rec.get("site_id") or 0),
                str(rec.get("point_ref") or ""),
                _to_date(rec["observed_on"]),
                str(rec.get("item_code") or ""),
                str(rec.get("sample_ref") or ""),
            )
            buckets[slot].append(rec)
        kept: list[dict[str, Any]] = []
        for group in buckets.values():
            if len(group) == 1:
                kept.append(group[0])
                continue
            if spec.deduplication == "mean_same_slot":
                merged = dict(group[-1])
                all_keys = {k for r in group for k in (r.get("measurements_json") or r.get("measurements") or {})}
                merged_vals: dict[str, Any] = {}
                for key in all_keys:
                    nums = [
                        v
                        for r in group
                        if (v := _as_float((r.get("measurements_json") or r.get("measurements") or {}).get(key))) is not None
                    ]
                    if nums:
                        merged_vals[key] = float(mean(nums))
                merged["measurements_json"] = merged_vals
                if self.trace_sources:
                    merged["_members"] = group
                kept.append(merged)
                report.deduplicated_records += len(group) - 1
            else:
                if spec.deduplication == "latest_available":
                    winner = max(
                        group,
                        key=lambda r: (
                            str(r.get("available_at") or ""),
                            int(r.get("revision") or 1),
                        ),
                    )
                else:
                    winner = max(
                        group,
                        key=lambda r: (
                            int(r.get("revision") or 1),
                            str(r.get("available_at") or ""),
                        ),
                    )
                kept.append(winner)
                report.deduplicated_records += len(group) - 1
        return kept

    def _screen_bounds(
        self,
        records: list[dict[str, Any]],
        spec: CleaningPipelineSpec,
        report: ExclusionReport,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for rec in records:
            raw_m = rec.get("measurements_json") or rec.get("measurements") or {}
            cleaned_m: dict[str, Any] = {}
            for code, raw_val in raw_m.items():
                val = _as_float(raw_val)
                if val is None:
                    continue
                rule = spec.feature_rules.get(code)
                policy = rule.outlier_policy if rule and rule.outlier_policy else spec.outlier_policy
                out_of_bounds = (
                    rule is not None
                    and (
                        (rule.min_bound is not None and val < rule.min_bound)
                        or (rule.max_bound is not None and val > rule.max_bound)
                    )
                )
                if out_of_bounds:
                    if policy == "physical_bounds_reject":
                        report.dropped_bounds_values += 1
                        continue
                    report.flagged_outliers += 1
                cleaned_m[code] = val
            cloned = dict(rec)
            cloned["measurements_json"] = cleaned_m
            out.append(cloned)
        return out

    def _align_and_pivot(
        self,
        records: list[dict[str, Any]],
        spec: CleaningPipelineSpec,
        var_codes: list[str],
        var_meta: dict[str, dict[str, Any]],
        report: ExclusionReport,
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        effective_spec = spec
        if spec.row_grain in {"point_day", "quadrat_day"} and records:
            has_any_point = any(str(r.get("point_ref") or "").strip() for r in records)
            if not has_any_point:
                effective_spec = spec.model_copy(update={"row_grain": "plot_day"})
                report.fallback_to_plot_grain = True
        align = effective_spec.time_alignment
        if effective_spec.row_grain != "field_season" and align.anchor_mode == "target_driven":
            return self._align_target_driven(records, effective_spec, var_codes, var_meta, report)
        if effective_spec.row_grain != "field_season" and align.anchor_mode == "calendar_grid" and align.bucket_days > 1:
            return self._align_calendar_grid(records, effective_spec, var_codes, report)
        return self._align_same_day_or_season(records, effective_spec, var_codes)

    def _align_same_day_or_season(
        self,
        records: list[dict[str, Any]],
        spec: CleaningPipelineSpec,
        var_codes: list[str],
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        point_grain = spec.row_grain in {"point_day", "quadrat_day"}
        is_season = spec.row_grain == "field_season"
        row_buckets: dict[tuple[Any, ...], dict[str, list[tuple[date, float]]]] = defaultdict(lambda: defaultdict(list))
        plot_broadcast: dict[tuple[int, date], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        row_meta: dict[tuple[Any, ...], dict[str, Any]] = {}
        season_dates: dict[tuple[Any, ...], list[date]] = defaultdict(list)

        for rec in records:
            site_id = int(rec.get("site_id") or 0)
            point_ref = str(rec.get("point_ref") or "")
            obs_date = _to_date(rec["observed_on"])
            season_ref = str(rec.get("season_ref") or "")
            measurements = rec.get("measurements_json") or {}
            if point_grain and not point_ref:
                for code, val in measurements.items():
                    if code in var_codes:
                        plot_broadcast[(site_id, obs_date)][code].append(float(val))
                continue
            if is_season:
                key = (site_id, season_ref, "")
                season_dates[key].append(obs_date)
            elif spec.row_grain == "plot_day":
                key = (site_id, "", obs_date.isoformat())
            else:
                key = (site_id, point_ref, obs_date.isoformat())
            row_meta.setdefault(
                key,
                {
                    "site_id": site_id,
                    "field_ref": str(rec.get("field_ref") or ""),
                    "point_ref": point_ref if point_grain else "",
                    "sample_ref": str(rec.get("sample_ref") or point_ref) if point_grain else "",
                    "unit_kind": str(rec.get("unit_kind") or ("quadrat" if spec.row_grain == "quadrat_day" else "point")) if point_grain else "field_season",
                    "crop_variety_no": str(rec.get("crop_variety_no") or ""),
                    "season_ref": season_ref,
                    "time_axis": "season" if is_season else "day",
                    "observed_on": "" if is_season else obs_date.isoformat(),
                    "crop_code": str(rec.get("crop_code") or ""),
                },
            )
            for code, val in measurements.items():
                if code in var_codes:
                    row_buckets[key][code].append((obs_date, float(val)))

        rows: list[dict[str, Any]] = []
        lineage: list[dict[str, str]] = []
        for key in sorted(row_buckets.keys()):
            meta = dict(row_meta[key])
            if is_season and season_dates[key]:
                meta["period_start"] = min(season_dates[key]).isoformat()
                meta["period_end"] = max(season_dates[key]).isoformat()
            lin: dict[str, str] = {}
            bucket = row_buckets[key]
            b_vals = (
                plot_broadcast.get((meta["site_id"], date.fromisoformat(meta["observed_on"])))
                if point_grain and meta["observed_on"]
                else None
            )
            for code in var_codes:
                rule = spec.feature_rules.get(code)
                agg = rule.scale_aggregation if rule and rule.scale_aggregation else spec.default_scale_aggregation
                pts = bucket.get(code)
                if pts:
                    if is_season:
                        eff_op = (
                            spec.time_alignment.default_window_op
                            if not rule or rule.align_op == "inherit"
                            else rule.align_op
                        )
                        meta[code] = _collapse_window(pts, eff_op, agg)
                    else:
                        meta[code] = _aggregate([v for _, v in pts], agg)
                    lin[code] = "observed"
                    if self.trace_sources:
                        self._trace(meta, code, (day for day, _ in pts), latest=is_season and eff_op == "asof_latest")
                elif b_vals and b_vals.get(code):
                    meta[code] = _aggregate(b_vals[code], agg)
                    lin[code] = "observed_broadcast"
                    self._trace(meta, code, [date.fromisoformat(meta["observed_on"])], broadcast=True)
                else:
                    meta[code] = None
                    lin[code] = "missing"
            rows.append(meta)
            lineage.append(lin)
        return rows, lineage

    def _align_target_driven(
        self,
        records: list[dict[str, Any]],
        spec: CleaningPipelineSpec,
        var_codes: list[str],
        var_meta: dict[str, dict[str, Any]],
        report: ExclusionReport,
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """以目标变量实测日作为锚点，默认截断于上次目标日之后(T_prev, T]防重叠，慢变土壤允许季次内沿用。"""
        point_grain = spec.row_grain in {"point_day", "quadrat_day"}
        align = spec.time_alignment
        target_codes = {
            code for code, meta in var_meta.items() if str(meta.get("role", "")).lower() in {"target", "validation"}
        }

        series: dict[tuple[int, str, str], list[tuple[date, str, float]]] = defaultdict(list)
        anchors: dict[tuple[int, str, date], dict[str, Any]] = {}

        for rec in records:
            site_id = int(rec.get("site_id") or 0)
            point_ref = str(rec.get("point_ref") or "") if point_grain else ""
            obs_date = _to_date(rec["observed_on"])
            season_ref = str(rec.get("season_ref") or "")
            crop_code = str(rec.get("crop_code") or "")
            measurements = rec.get("measurements_json") or {}
            has_target = False
            for code, val in measurements.items():
                if code not in var_codes:
                    continue
                series[(site_id, point_ref, code)].append((obs_date, season_ref, float(val)))
                if code in target_codes:
                    has_target = True
            if (has_target or not target_codes) and (not point_grain or point_ref):
                anchor_day = obs_date
                if self.prediction_window and not target_codes:
                    start, end = self.prediction_window
                    # 单日预测以指定日期起报。回溯资料只参与取值，不能截断首个窗口。
                    anchor_day = end if start == end else obs_date
                    if not start <= anchor_day <= end:
                        continue
                anchors.setdefault(
                    (site_id, point_ref, anchor_day),
                    {
                        "site_id": site_id,
                        "field_ref": str(rec.get("field_ref") or ""),
                        "point_ref": point_ref,
                        "sample_ref": str(rec.get("sample_ref") or point_ref) if point_grain else "",
                        "unit_kind": str(rec.get("unit_kind") or ("quadrat" if spec.row_grain == "quadrat_day" else "point")) if point_grain else "field_season",
                        "crop_variety_no": str(rec.get("crop_variety_no") or ""),
                        "season_ref": season_ref,
                        "time_axis": "day",
                        "observed_on": anchor_day.isoformat(),
                        "crop_code": crop_code,
                    },
                )

        previous: dict[tuple[int, str], date] = {}
        rows: list[dict[str, Any]] = []
        lineage: list[dict[str, str]] = []
        for anchor_key in sorted(anchors.keys()):
            site_id, point_ref, anchor_date = anchor_key
            prev_anchor = previous.get((site_id, point_ref))
            meta = dict(anchors[anchor_key])
            anchor_season = str(meta.get("season_ref") or "")
            default_start = anchor_date - timedelta(days=align.default_lookback_days)
            if align.non_overlapping and prev_anchor is not None:
                default_start = max(default_start, prev_anchor + timedelta(days=1))
            meta["window_start"] = default_start.isoformat()
            meta["window_end"] = anchor_date.isoformat()

            lin: dict[str, str] = {}
            for code in var_codes:
                is_target = code in target_codes
                is_slow = (not is_target) and align.season_carry_slow_features and _is_slow_background_feature(code)
                rule = spec.feature_rules.get(code)
                agg = rule.scale_aggregation if rule and rule.scale_aggregation else spec.default_scale_aggregation
                eff_op = "same_day" if is_target else (
                    align.default_window_op if not rule or rule.align_op == "inherit" else rule.align_op
                )
                lookback = 0 if eff_op == "same_day" else (
                    rule.lookback_days if rule and rule.lookback_days is not None else align.default_lookback_days
                )
                future_tol = 0 if is_target or eff_op == "same_day" else align.allow_future_days
                lag = 0 if is_target or not rule else rule.lag_days
                win_end = anchor_date - timedelta(days=lag) + timedelta(days=future_tol)
                win_start = anchor_date - timedelta(days=lag) - timedelta(days=lookback)
                if align.non_overlapping and prev_anchor is not None and not is_target and not is_slow and eff_op != "same_day":
                    win_start = max(win_start, prev_anchor + timedelta(days=1))

                def _select_pts(pool_point: str, start_d: date | None) -> list[tuple[date, float]]:
                    pts = []
                    for d, s_ref, v in series.get((site_id, pool_point, code), ()):
                        if d > win_end:
                            continue
                        if start_d is not None and d < start_d:
                            continue
                        if start_d is None and anchor_season and s_ref and s_ref != anchor_season:
                            continue
                        pts.append((d, v))
                    return pts

                local_pts = _select_pts(point_ref, win_start)
                used_broadcast = False
                used_season_carry = False
                if not local_pts and point_grain and point_ref:
                    local_pts = _select_pts("", win_start)
                    used_broadcast = bool(local_pts)
                if not local_pts and is_slow:
                    local_pts = _select_pts(point_ref, None)
                    if not local_pts and point_grain and point_ref:
                        local_pts = _select_pts("", None)
                        used_broadcast = bool(local_pts)
                    used_season_carry = bool(local_pts)

                if not local_pts:
                    meta[code] = None
                    lin[code] = "missing"
                    continue

                same_day_vals = [v for d, v in local_pts if d == anchor_date]
                if eff_op == "same_day":
                    meta[code] = _aggregate(same_day_vals, agg) if same_day_vals else None
                    lin[code] = ("observed_broadcast" if used_broadcast else "observed") if same_day_vals else "missing"
                    if same_day_vals:
                        self._trace(meta, code, [anchor_date], broadcast=used_broadcast)
                elif eff_op == "asof_latest" or used_season_carry:
                    latest_date = max(d for d, _ in local_pts)
                    self._trace(meta, code, [latest_date], broadcast=used_broadcast)
                    meta[code] = _collapse_window(local_pts, "asof_latest", agg)
                    if latest_date == anchor_date:
                        lin[code] = "observed_broadcast" if used_broadcast else "observed"
                    elif used_season_carry:
                        lin[code] = "aligned_season_carry"
                        report.season_carried_cells += 1
                    else:
                        lin[code] = "aligned_asof"
                        report.aligned_cells += 1
                else:
                    meta[code] = _collapse_window(local_pts, eff_op, agg)
                    self._trace(meta, code, (d for d, _ in local_pts), broadcast=used_broadcast)
                    if all(d == anchor_date for d, _ in local_pts):
                        lin[code] = "observed_broadcast" if used_broadcast else "observed"
                    else:
                        lin[code] = "aligned_window"
                        report.aligned_cells += 1

            # 无标签推理的候选日期可能只有一项特征，残缺行不能截断下一次有效预测的回溯窗口。
            if not self.prediction_window or all(meta[code] is not None for code in var_codes):
                previous[site_id, point_ref] = anchor_date
            rows.append(meta)
            lineage.append(lin)
        return rows, lineage

    def _align_calendar_grid(
        self,
        records: list[dict[str, Any]],
        spec: CleaningPipelineSpec,
        var_codes: list[str],
        report: ExclusionReport,
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """按固定观察周期（互不相交的 period 桶）合并观测，显式输出 period_index/start/end。"""
        if not records:
            return [], []
        point_grain = spec.row_grain in {"point_day", "quadrat_day"}
        bucket_days = spec.time_alignment.bucket_days
        min_date = min(_to_date(r["observed_on"]) for r in records)
        row_buckets: dict[tuple[int, str, int], dict[str, list[tuple[date, float]]]] = defaultdict(lambda: defaultdict(list))
        plot_buckets: dict[tuple[int, int], dict[str, list[tuple[date, float]]]] = defaultdict(lambda: defaultdict(list))
        slow_season_series: dict[tuple[int, str, str, str], list[tuple[date, float]]] = defaultdict(list)
        row_meta: dict[tuple[int, str, int], dict[str, Any]] = {}

        for rec in records:
            site_id = int(rec.get("site_id") or 0)
            point_ref = str(rec.get("point_ref") or "") if point_grain else ""
            obs_date = _to_date(rec["observed_on"])
            season_ref = str(rec.get("season_ref") or "")
            period_idx = ((obs_date - min_date).days // bucket_days) + 1
            period_start = min_date + timedelta(days=(period_idx - 1) * bucket_days)
            period_end = period_start + timedelta(days=bucket_days - 1)
            measurements = rec.get("measurements_json") or {}
            if spec.time_alignment.season_carry_slow_features:
                for code, val in measurements.items():
                    if code in var_codes and _is_slow_background_feature(code):
                        slow_season_series[(site_id, point_ref, season_ref, code)].append((obs_date, float(val)))
            if point_grain and not point_ref:
                for code, val in measurements.items():
                    if code in var_codes:
                        plot_buckets[(site_id, period_idx)][code].append((obs_date, float(val)))
                continue
            key = (site_id, point_ref, period_idx)
            row_meta.setdefault(
                key,
                {
                    "site_id": site_id,
                    "field_ref": str(rec.get("field_ref") or ""),
                    "point_ref": point_ref,
                    "sample_ref": str(rec.get("sample_ref") or point_ref) if point_grain else "",
                    "unit_kind": str(rec.get("unit_kind") or ("quadrat" if spec.row_grain == "quadrat_day" else "point")) if point_grain else "field_season",
                    "crop_variety_no": str(rec.get("crop_variety_no") or ""),
                    "season_ref": season_ref,
                    "time_axis": "period",
                    "period_index": period_idx,
                    "period_start": period_start.isoformat(),
                    "period_end": period_end.isoformat(),
                    "period_label": f"第 {period_idx} 期 ({period_start.isoformat()}~{period_end.isoformat()})",
                    "observed_on": period_end.isoformat(),
                    "crop_code": str(rec.get("crop_code") or ""),
                },
            )
            for code, val in measurements.items():
                if code in var_codes:
                    row_buckets[key][code].append((obs_date, float(val)))

        rows: list[dict[str, Any]] = []
        lineage: list[dict[str, str]] = []
        for key in sorted(row_buckets.keys()):
            site_id, point_ref, period_idx = key
            meta = dict(row_meta[key])
            period_end = date.fromisoformat(meta["period_end"])
            season_ref = str(meta.get("season_ref") or "")
            lin: dict[str, str] = {}
            b_plot = plot_buckets.get((site_id, period_idx)) if point_grain else None
            for code in var_codes:
                rule = spec.feature_rules.get(code)
                eff_op = spec.time_alignment.default_window_op if not rule or rule.align_op == "inherit" else rule.align_op
                agg = rule.scale_aggregation if rule and rule.scale_aggregation else spec.default_scale_aggregation
                pts = row_buckets[key].get(code)
                used_broadcast = False
                used_season_carry = False
                if not pts and b_plot and b_plot.get(code):
                    pts = b_plot[code]
                    used_broadcast = True
                if not pts and spec.time_alignment.season_carry_slow_features and _is_slow_background_feature(code):
                    carry_pts = [
                        (d, v)
                        for d, v in slow_season_series.get((site_id, point_ref, season_ref, code), ())
                        if d <= period_end
                    ]
                    if not carry_pts and point_grain and point_ref:
                        carry_pts = [
                            (d, v)
                            for d, v in slow_season_series.get((site_id, "", season_ref, code), ())
                            if d <= period_end
                        ]
                        used_broadcast = bool(carry_pts)
                    if carry_pts:
                        pts = carry_pts
                        used_season_carry = True
                if not pts:
                    meta[code] = None
                    lin[code] = "missing"
                    continue
                meta[code] = _collapse_window(
                    pts,
                    "asof_latest" if used_season_carry else eff_op,
                    agg,
                )
                self._trace(meta, code, (d for d, _ in pts), latest=used_season_carry or eff_op == "asof_latest",
                            broadcast=used_broadcast)
                if used_season_carry:
                    lin[code] = "aligned_season_carry"
                    report.season_carried_cells += 1
                elif all(d == period_end for d, _ in pts):
                    lin[code] = "observed_broadcast" if used_broadcast else "observed"
                else:
                    lin[code] = "aligned_window"
                    report.aligned_cells += 1
            rows.append(meta)
            lineage.append(lin)
        return rows, lineage

    def _apply_imputation(
        self,
        rows: list[dict[str, Any]],
        lineage: list[dict[str, str]],
        spec: CleaningPipelineSpec,
        var_meta: dict[str, dict[str, Any]],
        report: ExclusionReport,
    ) -> None:
        if spec.row_grain == "field_season":
            return
        series_indices: dict[tuple[int, str], list[int]] = defaultdict(list)
        for idx, row in enumerate(rows):
            series_indices[(int(row["site_id"]), str(row.get("point_ref") or ""))].append(idx)

        for code, rule in spec.feature_rules.items():
            if code not in var_meta:
                continue
            if rule.missing_policy in GREEN_TRAIN_ONLY_POLICIES:
                report.deferred_train_imputers[code] = rule.missing_policy
                continue
            if rule.missing_policy not in YELLOW_MISSING_POLICIES:
                continue
            tier = classify_variable_tier(
                code,
                str(var_meta[code].get("role", "")),
                str(var_meta[code].get("source_channel", "")),
            )
            if tier != "controlled_physical":
                continue
            for indices in series_indices.values():
                ordered = sorted(indices, key=lambda i: rows[i]["observed_on"])
                self._impute_series(rows, lineage, ordered, code, rule, report)

    def _impute_series(
        self,
        rows: list[dict[str, Any]],
        lineage: list[dict[str, str]],
        ordered: list[int],
        code: str,
        rule: FeatureCleaningRule,
        report: ExclusionReport,
    ) -> None:
        dates = [date.fromisoformat(rows[i]["observed_on"]) for i in ordered]
        vals = [rows[i].get(code) for i in ordered]
        for pos, row_idx in enumerate(ordered):
            if vals[pos] is not None:
                continue
            prev_pos = next((j for j in range(pos - 1, -1, -1) if vals[j] is not None), None)
            if rule.missing_policy == "ffill_limit":
                if prev_pos is not None and (dates[pos] - dates[prev_pos]).days <= rule.max_gap_days:
                    rows[row_idx][code] = vals[prev_pos]
                    if self.trace_sources:
                        rows[row_idx].setdefault("_sources", {})[code] = rows[ordered[prev_pos]]["_sources"][code]
                    lineage[row_idx][code] = "imputed"
                    report.imputed_cells += 1
                continue
            next_pos = next((j for j in range(pos + 1, len(ordered)) if vals[j] is not None), None)
            if prev_pos is None or next_pos is None:
                continue
            span = (dates[next_pos] - dates[prev_pos]).days
            if span <= 0 or span > rule.max_gap_days:
                continue
            ratio = (dates[pos] - dates[prev_pos]).days / span
            interpolated = float(vals[prev_pos]) + (float(vals[next_pos]) - float(vals[prev_pos])) * ratio
            rows[row_idx][code] = round(interpolated, 6)
            if self.trace_sources:
                rows[row_idx].setdefault("_sources", {})[code] = (
                    rows[ordered[prev_pos]]["_sources"][code] + rows[ordered[next_pos]]["_sources"][code])
            lineage[row_idx][code] = "imputed"
            report.imputed_cells += 1
