# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 12:11
# @Author  : Codex
# @File    : observation_alignment.py
"""明确回顾性表格研究的样本配对与缺行策略，禁止隐式填补目标。"""

from typing import Annotated, Literal

from pydantic import Field

from ..model_center.components import Code, Contract, Text


class PastInput(Contract):
    """人工输入的有限过去窗口；依据和允许时效由研究者明确声明。"""

    variable_code: Code
    max_age_days: Annotated[int, Field(strict=True, ge=1, le=366)]
    rationale: Text


class ObservationAlignment(Contract):
    """只服务回顾性、无未来输入的表格建模；不授予历史起报预测资格。"""

    version: Literal["1.0"] = "1.0"
    purpose: Literal["retrospective"] = "retrospective"
    incomplete_rows: Literal["reject", "exclude"] = "reject"
    past_inputs: Annotated[tuple[PastInput, ...], Field(max_length=100)] = ()
