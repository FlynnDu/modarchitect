# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 12:11
# @Author  : Codex
# @File    : observation_alignment.py
"""明确回顾性表格研究的样本配对与缺行策略，禁止隐式填补目标。"""

from typing import Annotated, Literal

from pydantic import Field, model_serializer

from ..model_center.definitions import Code, Contract, Text


class PastInput(Contract):
    """人工输入的有限过去窗口；依据和允许时效由研究者明确声明。"""

    variable_code: Code
    max_age_days: Annotated[int, Field(strict=True, ge=1, le=366)]
    rationale: Text


class ScaleAggregation(Contract):
    """显式将同一采样位置内多个独立样株观测按声明算子聚合到样方目标尺度。"""

    variable_code: Code
    source_scale: Literal["plant"] = "plant"
    target_scale: Literal["quadrat"] = "quadrat"
    operation: Literal["mean", "median", "sum", "min", "max"] = "mean"
    min_samples: Annotated[int, Field(strict=True, ge=1, le=200)] = 1
    rationale: Text


class ObservationAlignment(Contract):
    """只服务回顾性、无未来输入的表格建模；不授予历史起报预测资格。"""

    version: Literal["1.0"] = "1.0"
    purpose: Literal["retrospective"] = "retrospective"
    incomplete_rows: Literal["reject", "exclude"] = "reject"
    past_inputs: Annotated[tuple[PastInput, ...], Field(max_length=100)] = ()
    scale_aggregations: Annotated[tuple[ScaleAggregation, ...], Field(max_length=100)] = ()

    @model_serializer(mode="wrap")
    def serialize_alignment(self, handler) -> dict:
        """未声明显式跨尺度聚合时保持历史合同键集合与摘要不变。"""
        result = handler(self)
        if not self.scale_aggregations:
            result.pop("scale_aggregations", None)
        return result


def supports_past_inputs(definition: dict, code: str | None = None, *, exclude_only: bool = False) -> bool:
    """判断回顾性观测表是否允许排除缺行或对准确人工输入声明过去窗口。"""
    recipes = definition["input_recipes"].values()
    if (definition["purpose"] not in {"train", "fit", "explore"}
            or not any(row["kind"] == "observations" for row in recipes)
            or any(row["kind"] not in {"observations", "configuration"} for row in recipes)):
        return False
    if exclude_only:
        return True
    return (
        definition.get("objective") != "treatment_effect"
        and code not in definition["evaluation"]["target_codes"]
        and any(row["kind"] == "observations" and code in row.get("variable_codes", ()) for row in recipes)
        and any(row["variable_code"] == code and row["source"] == "manual" and row["unit_kind"] in {"point", "field_season"}
                for row in definition["collection_requirements"])
    )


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
        if not supports_past_inputs(definition, code):
            raise ValueError("Past inputs require non-target manual point or field observations")
    agg_rules = policy.get("scale_aggregations") or ()
    agg_codes = [row["variable_code"] for row in agg_rules]
    if len(set(agg_codes)) != len(agg_codes):
        raise ValueError("Scale aggregation input rules must be unique")
    if agg_rules:
        target_kinds = {requirements[code]["unit_kind"] for code in targets if code in requirements}
        if not target_kinds or not target_kinds <= {"point", "quadrat"} or "quadrat" not in target_kinds:
            raise ValueError("Plant-to-quadrat scale aggregation requires a quadrat target scale")
        for row in agg_rules:
            code = row["variable_code"]
            req = requirements.get(code)
            if (code not in needed or code in targets or not req
                    or req["source"] != "manual" or req["unit_kind"] != row["source_scale"]):
                raise ValueError("Scale aggregation requires a non-target manual plant observation input")
