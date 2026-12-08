# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 16:57
# @Author  : Codex
# @File    : batch_implementation.py
"""固定批次方案身份与逐地块原合同，确认回执和实时状态分别表达。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_serializer, model_validator

from ..model_center.components import Contract
from .business_context import DirectStudyBinding
from .collection_application import ActivateCollection


class BatchRequirementEntry(Contract):
    """条目标识只用于稳定映射，不能覆盖批次准确方案身份。"""

    client_item_id: Annotated[
        str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
    ]
    study: DirectStudyBinding
    dataset_role: Literal["train", "independent_test"] | None = None

    @model_serializer(mode="wrap")
    def original_fields(self, handler) -> dict:
        """缺省用途不影响旧批次序列与摘要。"""
        result = handler(self)
        if self.dataset_role is None:
            result.pop("dataset_role", None)
        return result

    @model_validator(mode="after")
    def consistent_role(self):
        """条目和单地块双处声明须一致，不静默覆盖用途。"""
        if self.dataset_role and self.study.dataset_role and self.dataset_role != self.study.dataset_role:
            raise ValueError("Batch and study dataset roles differ")
        return self


class BatchImplementationEntry(BatchRequirementEntry):
    """各地块沿原日历绑定实际人员、样本和自动训练设置。"""

    collection: ActivateCollection

    @model_validator(mode="after")
    def no_test_training(self):
        """测试地块只采集，不能自拟合或设置训练时刻。"""
        if (self.dataset_role or self.study.dataset_role) == "independent_test" and (
                self.collection.auto_train or self.collection.daily_training_time is not None):
            raise ValueError("Independent test fields cannot enable automatic training")
        return self


class BatchRequirements(Contract):
    """首期一个有界批次只采用一份明确发布版本。"""

    design_id: UUID
    design_version_id: UUID
    entries: Annotated[
        tuple[BatchRequirementEntry, ...], Field(min_length=1, max_length=100)
    ]

    @model_validator(mode="after")
    def unique_members(self):
        """批内真实地块周期不能通过改品种或日期重复提交。"""
        if len({row.client_item_id for row in self.entries}) != len(self.entries):
            raise ValueError("Batch client item identifiers must be unique")
        identities = [
            (
                row.study.provider_name,
                row.study.company_id,
                row.study.site_id,
                row.study.entity_id,
                row.study.entity_info_id,
            )
            for row in self.entries
        ]
        if len(set(identities)) != len(identities):
            raise ValueError(
                "A real business field-season can occur only once within one batch"
            )
        return self


class BatchPreview(BatchRequirements):
    """预览要求逐地块全部绑定，分页参数不进入该合同。"""

    entries: Annotated[
        tuple[BatchImplementationEntry, ...], Field(min_length=1, max_length=100)
    ]


class BatchConfirmation(BatchPreview):
    """正式确认必须携带全批准确预览摘要。"""

    preview_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class BatchReceiptEntry(Contract):
    """不可变的条目到研究实例映射，不复制实时训练/采集状态。"""

    client_item_id: str
    study_id: UUID
    observation_start: date
    observation_end: date


class BatchReceipt(Contract):
    """数据库确认的固定回执，实时执行状态由status_url回读。"""

    batch_id: UUID
    design_id: UUID
    design_version_id: UUID
    preview_sha256: str
    status: Literal["implemented"] = "implemented"
    status_url: str
    entries: tuple[BatchReceiptEntry, ...]
