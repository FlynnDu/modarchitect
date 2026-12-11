# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 19:48
# @Author  : Codex
# @File    : training_submission.py
"""训练提交资格与明确冲突的公开反馈，不替代科学资料资格。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class TrainingSubmissionState(BaseModel):
    """同一输入身份的轻量预检及事务内拒绝结果。"""

    can_submit_training: bool
    has_new_training_input: bool | None
    code: str
    message: str
    training_endpoint: Literal["scope-training", "initial-training"]
    existing_run_id: UUID | None = None
    existing_run_status: str | None = None
    existing_dataset_snapshot_id: UUID | None = None


class TrainingSubmissionConflictResponse(BaseModel):
    """409保留通用冲突正文；训练重复额外给出稳定原因与原身份。"""

    detail: str
    code: str | None = None
    created: bool | None = None
    training_submission: TrainingSubmissionState | None = None
