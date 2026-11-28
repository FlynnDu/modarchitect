# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 15:18
# @Author  : Codex
# @File    : application_access.py
"""业务端授予浏览器的有限应用范围与真实品种、人员分配合同。"""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..model_center.components import Code, Contract, Text
from .field_selection import FieldSelectionQuery


class ApplicationCollector(Contract):
    """业务端已核验的人员引用与显示名。"""

    ref: Text
    name: Text


class ApplicationFieldAssignment(Contract):
    """真实地块种植的品种及允许分配的人员，不由浏览器自报。"""

    field_ref: Text
    crop_code: Code
    season_ref: Text
    variety_no: Text
    collectors: Annotated[tuple[ApplicationCollector, ...], Field(max_length=20)] = ()

    @model_validator(mode="after")
    def unique_collectors(self):
        """同一业务人员在选项中只出现一次。"""
        if len({item.ref for item in self.collectors}) != len(self.collectors):
            raise ValueError("Application collector references must be unique")
        return self


class ApplicationGrant(Contract):
    """持服务Key的业务后端签发，不接受前端直接声明企业权限。"""

    field_assignments: Annotated[tuple[ApplicationFieldAssignment, ...], Field(min_length=1, max_length=30)]
    selection: FieldSelectionQuery | None = None
    evidence_kind: Literal["business", "engineering_simulation"] = "business"

    @model_validator(mode="after")
    def unique_fields(self):
        """每块地只绑定一个当前品种。"""
        if len({item.field_ref for item in self.field_assignments}) != len(self.field_assignments):
            raise ValueError("Application field assignments must be unique")
        return self


def require_assigned_collection(assignments: list[dict], field_ref: str, variety_no: str, *, collector_ref: str | None = None, season_ref: str | None = None) -> None:
    """应用、下达和旧任务入口共用真实品种及人员校验。"""
    assigned = next((item for item in assignments if item["field_ref"] == field_ref), None)
    if assigned is None or assigned["variety_no"] != variety_no or (season_ref is not None and assigned["season_ref"] != season_ref):
        raise ValueError("Collection variety differs from the business field assignment")
    if collector_ref is not None and collector_ref not in {item["ref"] for item in assigned["collectors"]}:
        raise ValueError("Collection assignee is outside the business field assignment")
