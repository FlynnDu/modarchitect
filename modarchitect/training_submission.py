# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 19:48
# @Author  : Codex
# @File    : training_submission.py
"""复用实际训练指纹，只读判断新提交并统一重复训练原因。"""

from uuid import UUID

from .contracts.identifiers import identity_sha256
from .contracts.research.training_submission import TrainingSubmissionState
from .persistence.design_store import DesignConflict

UNCHANGED_MESSAGE = "当前数据集较上轮训练的数据集快照未发生变化，发起训练失败"
INITIAL_MESSAGE = "该研究已发起首轮训练；后续训练请明确采用训练范围后发起。"


class TrainingSubmissionConflict(DesignConflict):
    """公开提示由API映射，内部异常日志保留稳定英文原因。"""

    def __init__(self, state: TrainingSubmissionState):
        """携带原运行身份，不额外读取快照或运行成果。"""
        super().__init__("Training submission rejected: " + state.code)
        self.state = state


def scope_request_identity(study_id: UUID, input_sha256: str, include_diagnostics: bool) -> tuple[str, str]:
    """预检和实际封存共用原身份公式，不改变历史幂等键。"""
    digest = identity_sha256({"study_id": str(study_id), "training_input": input_sha256,
        "operation": "train", "include_training_diagnostics": include_diagnostics})
    return "scope-training:" + digest, digest


def blocked_training_submission(run: dict, *, initial: bool = False) -> TrainingSubmissionState:
    """重复实际输入与首轮入口限制分别说明，不误报数据未变化。"""
    return TrainingSubmissionState(can_submit_training=False, has_new_training_input=None if initial else False,
        code="initial_training_already_started" if initial else "training_input_unchanged",
        message=INITIAL_MESSAGE if initial else UNCHANGED_MESSAGE,
        training_endpoint="initial-training" if initial else "scope-training",
        existing_run_id=run["run_id"], existing_run_status=run["status"],
        existing_dataset_snapshot_id=run["dataset_snapshot_id"])


def inspect_training_submission(loop, owner, study_id: UUID, evidence: dict, dataset: dict | None) -> TrainingSubmissionState:
    """复用本次已算摘要；至多一次索引运行元数据查询，不加载大JSON。"""
    scoped = bool(dataset and dataset["content_json"].get("training_scope"))
    endpoint = "scope-training" if scoped else "initial-training"
    if evidence["status"] != "ready":
        return TrainingSubmissionState(can_submit_training=False, has_new_training_input=None,
            code=evidence["status"], message=evidence["message"], training_endpoint=endpoint)
    study, _ = loop.studies.applied(owner, study_id)
    if scoped:
        key, _ = scope_request_identity(study_id, evidence["training_input_sha256"], True)
        previous = loop.studies.runtime.store.training_reference(owner, study["design_id"], request_key=key)
        if previous:
            return blocked_training_submission(previous)
    else:
        application = loop.store.read(owner, study_id)
        if application["settings_json"].get("daily_training_time"):
            return TrainingSubmissionState(can_submit_training=False, has_new_training_input=None,
                code="scheduled_training_managed", message="该研究由每日训练计划推进，请查看当日训练状态。",
                training_endpoint=endpoint)
        if application["run_id"]:
            previous = loop.studies.runtime.store.training_reference(owner, study["design_id"], run_id=application["run_id"])
            if previous is None:
                raise LookupError("Initial training run was not found")
            return blocked_training_submission(previous, initial=True)
    return TrainingSubmissionState(can_submit_training=True, has_new_training_input=True,
        code="ready", message=evidence["message"], training_endpoint=endpoint)
