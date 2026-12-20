# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:24
# @Author  : Codex
# @File    : collection_settings.py
"""研究方案确认的采样安排和独立报告汇总。"""

from calendar import isleap
from collections.abc import Iterable
from datetime import date
from uuid import UUID
from typing import Annotated, Literal, get_args

from pydantic import Field, model_serializer, model_validator

from ..model_center.definitions import Code, Contract, Text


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


class ManualCompletionWindow(Contract):
    """人工一次采集的全天完成窗口；天数留空表示仅计划当天。"""

    duration_days: Annotated[int | None, Field(strict=True, ge=1, le=366)] = None


class CollectionItemReference(Contract):
    """只指定准确采集项版本，不接受客户端声明映射或资格。"""

    item_code: Code
    item_version: Annotated[str, Field(min_length=1, max_length=128)]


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
    frequency_mode: Literal["inherit", "interval", "event"] | None = Field(default=None, description="历史频率模式；新人工配置直接填写 interval_days，不再选择事件日期或继承模式。")
    completion_window: ManualCompletionWindow | None = None

    @model_serializer(mode="wrap")
    def keep_original_format(self, handler) -> dict:
        """未配置新约束的旧采样项保留原字段和摘要。"""
        value = handler(self)
        for key in ("execution_window", "growth_stages", "frequency_mode", "completion_window"):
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
        if self.completion_window is not None and self.local_time is not None:
            raise ValueError("All-day manual collection cannot specify a planned time")
        return self

    def validate_fixed_schedule(self) -> None:
        """仅验证新写入人工计划，历史反序列化及冻结任务不改变原有语义。"""
        if self.frequency_mode not in {None, "interval"}:
            raise ValueError("New manual collection plans require a fixed interval, not event or inherited frequency")
        if self.interval_days is None:
            raise ValueError("Manual collection requires an explicit sampling interval")
        duration = (self.completion_window.duration_days or 1) if self.completion_window is not None else 1
        if duration > self.interval_days:
            raise ValueError("Manual completion duration must not exceed sampling interval (duration_days=%s, interval_days=%s)" % (duration, self.interval_days))


class CollectionTiming(Contract):
    """版本化采集策略；新版人工逐项设置，旧版保留统一间隔继承。"""

    version: Literal["1.0", "2.0"] = "1.0"
    manual_interval_days: Annotated[int | None, Field(strict=True, ge=1, le=366)] = None

    @model_validator(mode="after")
    def valid_policy(self):
        """旧版必须有统一间隔，新版禁止隐藏的全局人工默认值。"""
        if (self.version == "1.0") != (self.manual_interval_days is not None):
            raise ValueError("Only collection timing 1.0 requires a shared manual interval")
        return self

    @model_serializer(mode="wrap")
    def serialize_policy(self, handler) -> dict:
        """保留旧版完整合同，新版仅携带明确版本。"""
        value = handler(self)
        if self.manual_interval_days is None:
            value.pop("manual_interval_days", None)
        return value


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
    purpose: Literal["collection", "maintenance", "overview"] = "collection"
    after_study_id: UUID | None = None
    paginated: bool = False


def merge_windows(windows: list[tuple[date, date]]) -> list[tuple[date, date]]:
    """相邻允许日段保持连续频率，交叠只生成一次任务。"""
    result = []
    for start, end in sorted(windows):
        if result and (start - result[-1][1]).days <= 1:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def annual_windows(raw: list, start: date, end: date) -> list[tuple[date, date]]:
    """展开种植期涉及的年份，跨年首段从前一年开始，缺闰日不伪造日期。"""
    windows = tuple(AnnualObservationWindow.model_validate(row) for row in raw)
    validate_observation_windows(windows)
    result = []
    for year in range(max(1, start.year - 1), end.year + 1):
        for window in windows:
            try:
                last_year = year + (window.start_month_day > window.end_month_day)
                first_day = "03-01" if window.start_month_day == "02-29" and not isleap(year) else window.start_month_day
                last_day = "02-28" if window.end_month_day == "02-29" and not isleap(last_year) else window.end_month_day
                first = date.fromisoformat("%04d-%s" % (year, first_day))
                last = date.fromisoformat("%04d-%s" % (last_year, last_day))
            except ValueError:
                continue
            if max(start, first) <= min(end, last):
                result.append((max(start, first), min(end, last)))
    return merge_windows(result)
