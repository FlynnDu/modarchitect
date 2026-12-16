# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 15:56
# @Author  : Codex
# @File    : study_execution.py
"""研究实例执行请求契约，供研究执行与训练范围模块共享。"""

from typing import Literal
from uuid import UUID

from pydantic import model_serializer

from ..model_center.definitions import Contract
from .sharing import ShareAuthorization


class StudyExecution(Contract):
    """实施运行基于一个确定数据集。"""

    dataset_snapshot_id: UUID
    operation: Literal["train", "analyze", "simulate", "calibrate"]
    include_training_diagnostics: bool = False
    share_authorization: ShareAuthorization | None = None

    @model_serializer(mode="wrap")
    def retain_original_request(self, handler):
        """未采用训练诊断的历史请求保留原幂等摘要。"""
        value = handler(self)
        if self.share_authorization is None:
            value.pop("share_authorization", None)
        if not self.include_training_diagnostics:
            value.pop("include_training_diagnostics", None)
        return value
