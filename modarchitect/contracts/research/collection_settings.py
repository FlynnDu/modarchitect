# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:24
# @Author  : Codex
# @File    : collection_settings.py
"""研究方案确认的采样安排和独立报告汇总。"""

from collections.abc import Iterable
from datetime import date
from uuid import UUID
from typing import Annotated, Literal, get_args

from pydantic import Field, model_serializer, model_validator

from ..model_center.components import Code, Contract, Text


DailyAggregation = Literal["mean", "max", "min", "median", "std"]
ReportAggregation = Literal["mean", "median"]
StageDigest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


def daily_aggregation_options(source: str, unit_kind: str, variable_code: str) -> tuple[DailyAggregation, ...]:
    """列出当前可将同日人工记录归为一个观测值的方式。"""
    return get_args(DailyAggregation) if (source == "manual" and unit_kind in {"point", "plant", "quadrat", "field_season"}
                                          and variable_code != "irrigation_depth_daily") else ()


def require_crop_match(crop_code: str | None, object_crops: Iterable[str]) -> None:
    """新版计划应用和资料采用遵守所选作物，旧计划继续按原合同处理。"""
    if crop_code is not None and any(actual != crop_code for actual in object_crops):
        raise ValueError("Applied object crop differs from the research crop")


class PlannedCollectionItem(Contract):
    """对一项准确版本的采集项确认日程与业务侧分配意图。"""

    item_code: Code
    item_version: Text
    enabled: bool = True
    interval_days: Annotated[int | None, Field(strict=True, ge=1, le=366)] = None
    local_time: Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")] | None = None
    assignment: Literal["field_manager", "specified_collector"] = "field_manager"
    collector_ref: Text | None = None
    execution_window: "CollectionDateWindow | None" = None
    growth_stages: "GrowthStageSelection | None" = None
    frequency_mode: Literal["inherit", "interval", "event"] | None = None

    @model_serializer(mode="wrap")
    def keep_original_format(self, handler) -> dict:
        """未配置新约束的旧采样项保留原字段和摘要。"""
        value = handler(self)
        for key in ("execution_window", "growth_stages", "frequency_mode"):
            if getattr(self, key) is None:
                value.pop(key, None)
        return value

    @model_validator(mode="after")
    def valid_assignment(self):
        """指定人员时记录业务身份，按地块分配时在实际对象上解析。"""
        if (self.assignment == "specified_collector") != (self.collector_ref is not None):
            raise ValueError("Collection assignment does not match the collector reference")
        if self.frequency_mode is not None and ((self.frequency_mode == "interval") != (self.interval_days is not None)):
            raise ValueError("Explicit interval requires interval mode; inherited and event modes must omit interval")
        return self


class CollectionTiming(Contract):
    """统一人工采样网格与平台日取数策略；缺省字段不迁移旧计划。"""

    version: Literal["1.0"] = "1.0"
    manual_interval_days: Annotated[int, Field(strict=True, ge=1, le=366)]


class CollectionDateWindow(Contract):
    """北京时间业务日的包含首尾日期范围。"""

    start_date: date
    end_date: date

    @model_validator(mode="after")
    def ordered(self):
        """同一天可以执行，两端必须按时间顺序填写。"""
        if self.start_date > self.end_date:
            raise ValueError("Collection execution dates are reversed")
        return self


class AnnualObservationWindow(Contract):
    """无年份的包含首尾月日窗口；十二月至二月等范围自然跨年。"""

    start_month_day: Annotated[str, Field(pattern=r"^\d{2}-\d{2}$")]
    end_month_day: Annotated[str, Field(pattern=r"^\d{2}-\d{2}$")]

    @model_validator(mode="after")
    def valid_month_days(self):
        """用闰年核验月日，实际年份只展开区间内确实存在的日期。"""
        for value in (self.start_month_day, self.end_month_day):
            date.fromisoformat("2000-" + value)
        return self


def validate_observation_windows(windows: tuple[AnnualObservationWindow, ...]) -> None:
    """按完整闰年检查覆盖，拒绝跨年重叠及重复日程。"""
    covered = set()
    origin = date(2000, 1, 1)
    for window in windows:
        start = (date.fromisoformat("2000-" + window.start_month_day) - origin).days
        end = (date.fromisoformat("2000-" + window.end_month_day) - origin).days
        days = set(range(start, end + 1)) if start <= end else set(range(start, 366)) | set(range(end + 1))
        if covered & days:
            raise ValueError("Annual observation windows must not overlap")
        covered.update(days)


class StageSubset(Contract):
    """选定阶段必须能回查 MLGrowth 来源版本。"""

    mode: Literal["selected"]
    template_sha256: StageDigest
    stage_codes: Annotated[tuple[Code, ...], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def unique_codes(self):
        """一个阶段在同一规则中只能选一次。"""
        if len(set(self.stage_codes)) != len(self.stage_codes):
            raise ValueError("Collection growth stages must be unique")
        return self


class FullGrowthCycle(Contract):
    """计划使用适用规程覆盖的全周期，无额外阶段筛选。"""

    mode: Literal["all"]


GrowthStageSelection = Annotated[StageSubset | FullGrowthCycle, Field(discriminator="mode")]


class ReportSummary(Contract):
    """采集后仅用于展示的观测指标及汇总口径。"""

    variable_code: Code
    operation: ReportAggregation = "mean"
    period: Literal["day", "week"] = "week"


class CollectionSchedulerInstance(Contract):
    """海豚内置实例编号；逻辑时刻由 API 回读真实调度实例确定。"""

    scheduler_instance_id: Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]
    purpose: Literal["collection", "maintenance"] = "collection"
    after_study_id: UUID | None = None
    paginated: bool = False
