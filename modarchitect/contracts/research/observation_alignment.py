# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 12:11
# @Author  : Codex
# @File    : observation_alignment.py
"""明确回顾性表格研究的样本配对与缺行策略，禁止隐式填补目标。"""

from typing import Annotated, Literal

from pydantic import Field

from ..model_center.definitions import Code, Contract, Text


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


def validate_alignment(definition: dict) -> None:
    """明确限制为普通观测表，目标、第三方来源及独立子样不得跨日替代。"""
    policy = definition.get("observation_alignment")
    if policy is None:
        return
    if definition["purpose"] not in {"train", "fit", "explore"}:
        raise ValueError("Retrospective alignment requires a tabular modelling plan")
    if definition.get("objective") == "treatment_effect" and policy["past_inputs"]:
        raise ValueError("管理处理效果研究须保持准确同日输入，不能用未核验处理事件的过去值替代")
    recipes = list(definition["input_recipes"].values())
    if not any(row["kind"] == "observations" for row in recipes) or any(row["kind"] not in {"observations", "configuration"} for row in recipes):
        raise ValueError("Temporal alignment is unavailable for native or sequence model inputs")
    needed = {code for row in recipes if row["kind"] == "observations" for code in row.get("variable_codes", ())}
    requirements = {row["variable_code"]: row for row in definition["collection_requirements"]}
    targets = set(definition["evaluation"]["target_codes"])
    codes = [row["variable_code"] for row in policy["past_inputs"]]
    if len(set(codes)) != len(codes):
        raise ValueError("Temporal alignment input rules must be unique")
    for code in codes:
        req = requirements.get(code)
        if code not in needed or code in targets or not req or req["source"] != "manual" or req["unit_kind"] not in {"point", "field_season"}:
            raise ValueError("Past inputs require non-target manual point or field observations")
