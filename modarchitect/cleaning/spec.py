# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:41
# @Author  : Antigravity
# @File    : spec.py
"""声明式农学 ETL 清洗管道契约（CleaningPipelineSpec v2）、时间轴语义与三档防泄漏护栏。"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

VariableGuardrailTier = Literal["forbidden", "controlled_physical", "train_fit_only"]
RowGrain = Literal["point_day", "quadrat_day", "plot_day", "field_season"]
TimeBasis = Literal["same_day", "window_aggregate"]
TimeAxis = Literal["day", "period", "season"]
AnchorMode = Literal["same_day", "target_driven", "calendar_grid"]
ScaleAggregation = Literal["mean", "median", "std", "sum", "max", "min"]
WindowOp = Literal[
    "asof_latest",
    "window_mean",
    "window_median",
    "window_std",
    "window_sum",
    "window_max",
    "window_min",
]
AlignOp = Literal[
    "inherit",
    "same_day",
    "asof_latest",
    "window_mean",
    "window_median",
    "window_std",
    "window_sum",
    "window_max",
    "window_min",
]
DeduplicationPolicy = Literal["latest_revision", "latest_available", "mean_same_slot"]
OutlierPolicy = Literal["none", "physical_bounds_reject", "physical_bounds_flag", "iqr_flag"]
IncompleteRowsPolicy = Literal["exclude", "reject", "preserve_target"]

WINDOW_OP_TO_AGG: dict[str, ScaleAggregation] = {
    "window_mean": "mean",
    "window_median": "median",
    "window_std": "std",
    "window_sum": "sum",
    "window_max": "max",
    "window_min": "min",
}
MissingPolicy = Literal[
    "none",
    "linear_gap",
    "ffill_limit",
    "satellite_smooth",
    "train_median",
    "train_mean",
    "knn_imputer",
]

YELLOW_MISSING_POLICIES: frozenset[str] = frozenset({"linear_gap", "ffill_limit", "satellite_smooth"})
GREEN_TRAIN_ONLY_POLICIES: frozenset[str] = frozenset({"train_median", "train_mean", "knn_imputer"})


class TimeAlignmentRule(BaseModel):
    """跨采集项、跨日期观测的时间轴锚定与回溯窗口对齐规则（默认零重叠且严禁偷看未来）。"""

    model_config = ConfigDict(extra="forbid")

    anchor_mode: AnchorMode = "target_driven"
    bucket_days: Annotated[int, Field(ge=1, le=30)] = 7
    default_lookback_days: Annotated[int, Field(ge=0, le=90)] = 7
    default_window_op: WindowOp = "asof_latest"
    allow_future_days: Annotated[int, Field(ge=0, le=3)] = 0
    non_overlapping: bool = True
    season_carry_slow_features: bool = True

    @model_validator(mode="after")
    def _validate_alignment(self) -> "TimeAlignmentRule":
        if self.anchor_mode == "same_day" and self.allow_future_days > 0:
            raise ValueError("same_day alignment cannot allow future days")
        return self


class FeatureCleaningRule(BaseModel):
    """单指标级清洗、时间回溯对齐、聚合、异常与受控补值规则。"""

    model_config = ConfigDict(extra="forbid")

    align_op: AlignOp = "inherit"
    lookback_days: Annotated[int, Field(ge=0, le=90)] | None = None
    missing_policy: MissingPolicy = "none"
    max_gap_days: Annotated[int, Field(ge=0, le=14)] = 0
    scale_aggregation: ScaleAggregation | None = None
    outlier_policy: OutlierPolicy | None = None
    min_bound: float | None = None
    max_bound: float | None = None
    lag_days: Annotated[int, Field(ge=0, le=30)] = 0

    @model_validator(mode="after")
    def _validate_rule(self) -> "FeatureCleaningRule":
        if self.missing_policy in YELLOW_MISSING_POLICIES and self.max_gap_days < 1:
            raise ValueError("Controlled physical interpolation requires max_gap_days between 1 and 14")
        if self.missing_policy == "none" and self.max_gap_days > 0:
            raise ValueError("max_gap_days must be 0 when missing_policy is none")
        if self.min_bound is not None and self.max_bound is not None and self.min_bound > self.max_bound:
            raise ValueError("min_bound must be less than or equal to max_bound")
        return self


class CleaningPipelineSpec(BaseModel):
    """6 阶段可复现农学宽表清洗管道契约。"""

    model_config = ConfigDict(extra="forbid")

    version: Literal["2.0"] = "2.0"
    preset_id: Literal["strict_research", "standard_field", "continuous_iot", "custom"] = "standard_field"
    row_grain: RowGrain = "point_day"
    time_basis: TimeBasis = "same_day"
    time_alignment: TimeAlignmentRule = Field(
        default_factory=lambda: TimeAlignmentRule(anchor_mode="same_day", default_lookback_days=0)
    )
    deduplication: DeduplicationPolicy = "latest_revision"
    default_scale_aggregation: ScaleAggregation = "mean"
    outlier_policy: OutlierPolicy = "physical_bounds_reject"
    incomplete_rows: IncompleteRowsPolicy = "exclude"
    min_required_rows: Annotated[int, Field(ge=1, le=100000)] = 10
    feature_rules: dict[str, FeatureCleaningRule] = Field(default_factory=dict)

    def resolved_time_axis(self) -> TimeAxis:
        """返回宽表行的时间维度语义：日(day) / 观察周期(period) / 种植季(season)。"""
        if self.row_grain == "field_season":
            return "season"
        if self.time_alignment.anchor_mode == "calendar_grid" and self.time_alignment.bucket_days > 1:
            return "period"
        return "day"

    def validate_against_variables(self, variables: list[dict]) -> None:
        """结合研究变量角色与物理属性强制校验红/黄/绿三档补值红线。"""
        from .registry import classify_variable_tier

        var_map = {str(v.get("code", "")): v for v in variables if v.get("code")}
        for code, rule in self.feature_rules.items():
            var = var_map.get(code)
            if var is None:
                continue
            tier = classify_variable_tier(code, str(var.get("role", "")), str(var.get("source_channel", "")))
            if tier == "forbidden" and rule.missing_policy != "none":
                raise ValueError(
                    f"Variable '{code}' is a target/event/precipitation field and strictly forbids interpolation ({rule.missing_policy})"
                )
            if tier != "controlled_physical" and rule.missing_policy in YELLOW_MISSING_POLICIES:
                raise ValueError(
                    f"Variable '{code}' does not support continuous physical interpolation ({rule.missing_policy})"
                )
