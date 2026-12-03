# -*- coding: utf-8 -*-
# @Time    : 2026/11/6 16:12
# @Author  : feidu
# @File    : report_layout.py
"""从已登记输出端口编译报告展示计划；不解释数据、不执行计算。"""

from typing import Annotated, Literal

from pydantic import Field, model_serializer

from modarchitect.contracts.model_center.definitions import (
    Code,
    Contract,
)
from .collection_settings import ReportSummary


class ReportOptions(Contract):
    """只允许调整标题和报告所选输出顺序，科学组件和必读说明独立。"""

    schema_version: Literal["1.0"] = "1.0"
    title: Annotated[str, Field(min_length=1, max_length=128, pattern=r"\S")] | None = (
        None
    )
    outputs: Annotated[tuple[Code, ...], Field(min_length=1, max_length=64)] | None = (
        None
    )
    summaries: Annotated[tuple[ReportSummary, ...], Field(max_length=100)] | None = None

    @model_serializer(mode="wrap")
    def serialize_options(self, handler) -> dict:
        """历史报告不补汇总空键。"""
        result = handler(self)
        if self.summaries is None:
            result.pop("summaries", None)
        return result
