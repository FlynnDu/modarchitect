# -*- coding: utf-8 -*-
# @Time    : 2026/11/3 17:33
# @Author  : feidu
# @File    : components.py
"""模型设计的组件、端口与发布合同；原语定义位于 definitions 以避免契约循环。"""

from typing import Annotated

from pydantic import Field, model_validator

from .definitions import (
    Code,
    ComponentDefinition,
    ComponentReference,
    Composition,
    Contract,
    DataType,
    DesignNode,
    DesignOutput,
    ExternalInput,
    Implementation,
    InputBinding,
    KernelBlocker,
    OutputView,
    Port,
    Revision,
    SourceReference,
    Text,
)

__all__ = [
    "Code",
    "ComponentDefinition",
    "ComponentReference",
    "Composition",
    "Contract",
    "DataType",
    "DesignNode",
    "DesignOutput",
    "DesignPublication",
    "ExternalInput",
    "Implementation",
    "InputBinding",
    "KernelBlocker",
    "OutputView",
    "Port",
    "Revision",
    "SourceReference",
    "Text",
]


class DesignPublication(Contract):
    name: Annotated[str, Field(min_length=1, max_length=128, pattern=r"\S")]
    description: Annotated[str, Field(max_length=4000)] = ""
    revision: Revision
    composition: Composition
    research_plan: dict | None = None

    @model_validator(mode="after")
    def validate_research_plan(self):
        """新完整配置与原准确组合同源；延迟导入避免合同定义形成循环。"""
        if self.research_plan is not None:
            from modarchitect.contracts.research.plans import ResearchPlan

            plan = ResearchPlan.model_validate(self.research_plan)
            if plan.composition != self.composition or plan.name != self.name:
                raise ValueError("Research plan differs from its published composition")
        return self

    def publication_payload(self) -> dict:
        """旧版本不新增null键，保持原始发布内容及幂等摘要不变。"""
        exclude = {"research_plan"} if self.research_plan is None else set()
        return self.model_dump(mode="json", exclude=exclude)
