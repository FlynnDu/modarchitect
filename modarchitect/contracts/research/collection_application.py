# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 16:59
# @Author  : Codex
# @File    : collection_application.py
"""单地块及批次共用的纯采集绑定合同，不依赖日历执行或持久化模块。"""

from datetime import date
from typing import Annotated

from pydantic import Field, model_validator

from ..model_center.components import Code, Contract, Text
from .business_context import BusinessName

MAX_CALENDAR_OCCURRENCES = 20_000


def validate_dataset_role_training(context: dict, collection) -> None:
    """研究用途限制训练安排，田间采集合同不受分区影响。"""
    if context.get("dataset_role") == "independent_test" and (collection.auto_train or collection.daily_training_time is not None):
        raise ValueError("Independent test fields cannot enable automatic training")


class CalendarBinding(Contract):
    """实际执行单元的品种、人员和独立样本，不从几何位置猜测样本。"""

    rule_code: Code
    field_ref: Text
    point_ref: Text | None = None
    variety_no: Text
    collector_ref: BusinessName
    sample_refs: Annotated[tuple[Text, ...], Field(max_length=100)] = ()
    samples_by_date: Annotated[
        dict[date, Annotated[tuple[Text, ...], Field(min_length=1, max_length=100)]],
        Field(max_length=731),
    ] = Field(default_factory=dict)
    local_time: (
        Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")] | None
    ) = None
    event_dates: Annotated[tuple[date, ...], Field(max_length=731)] = ()

    @model_validator(mode="after")
    def unique_members(self):
        """同一真实样本和事件日期不得重复安排。"""
        if len(set(self.sample_refs)) != len(self.sample_refs) or len(
            set(self.event_dates)
        ) != len(self.event_dates):
            raise ValueError("Calendar samples and event dates must be unique")
        if (
            self.sample_refs
            and self.samples_by_date
            or any(
                len(set(refs)) != len(refs) for refs in self.samples_by_date.values()
            )
        ):
            raise ValueError(
                "Choose repeated samples or unique per-date sample assignments"
            )
        return self


class ActivateCollection(Contract):
    """固定所有人工执行绑定；自动项沿准确来源和地块规则展开。"""

    bindings: Annotated[tuple[CalendarBinding, ...], Field(max_length=5000)] = ()
    auto_train: bool = True
    daily_training_time: (
        Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")] | None
    ) = None

    @model_validator(mode="after")
    def training_schedule(self):
        """每日时刻只在开启自动训练时有效，历史缺省仍为首轮训练。"""
        if self.daily_training_time is not None and not self.auto_train:
            raise ValueError("Daily training requires automatic training")
        return self
