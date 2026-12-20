# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:48
# @Author  : Antigravity
# @File    : routes.py
"""暴露农学清洗算子注册表、预设模板与规则干跑校验 API。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from .registry import classify_variable_tier, cleaning_catalog_payload
from .spec import CleaningPipelineSpec

router = APIRouter(prefix="/api/v1/model-center", tags=["cleaning-rules"])


class CleaningSpecValidateRequest(BaseModel):
    """清洗规则在线校验请求体。"""

    model_config = ConfigDict(extra="forbid")

    cleaning_spec: CleaningPipelineSpec
    variables: list[dict[str, Any]] = Field(default_factory=list)


@router.get("/cleaning-operators")
def list_cleaning_operators() -> dict[str, Any]:
    """返回平台统一的清洗预设、算子注册表与三档防泄漏说明。"""
    return cleaning_catalog_payload()


@router.post("/cleaning-rules/validate")
def validate_cleaning_rule(body: CleaningSpecValidateRequest) -> dict[str, Any]:
    """核验清洗管道配置与变量红/黄/绿三档护栏是否冲突。"""
    body.cleaning_spec.validate_against_variables(body.variables)
    tiers = {
        str(v["code"]): classify_variable_tier(
            str(v["code"]),
            str(v.get("role", "")),
            str(v.get("source_channel", "")),
        )
        for v in body.variables
        if v.get("code")
    }
    return {
        "valid": True,
        "spec": body.cleaning_spec.model_dump(mode="json"),
        "variable_tiers": tiers,
    }
