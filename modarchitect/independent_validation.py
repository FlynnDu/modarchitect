# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 22:16
# @Author  : Codex
# @File    : independent_validation.py
"""训练完成后显式提交冻结独立地块的只读推理，结果沿原运行链封存。"""

from uuid import UUID

from sqlalchemy import select

from .contracts.identifiers import identity_sha256
from .runtime.contracts import ObservationTable
from .runtime.preparation import prepare_growth_validation, prepare_prediction
from .runtime.profiles import profiles
from .runtime.store import runs


def validation_key(run_id) -> str:
    """训练运行已绑定唯一快照，同次独立评分不随请求键或实时资料变化。"""
    return "independent-validation:" + str(run_id)


def validation_run(runtime, owner, run_id, *, design_id=None, summary=False):
    """仅查询当前受权训练对应的独立推理，不把普通预测混入。"""
    with runtime.designs.store.transaction(owner) as tx:
        query = select(runs.c.run_id).where(runs.c.request_key == validation_key(run_id))
        if design_id is not None:
            query = query.where(runs.c.design_id == design_id)
        identity = tx.connection.scalar(query)
    if identity is None:
        return None
    if summary:
        from .persistence.growth_pipeline_store import GrowthPipelineStore

        return GrowthPipelineStore(runtime.designs.store).run_summary(owner, identity)
    return runtime.store.read(owner, identity)


def validation_view(runtime, owner, training: dict, content: dict, *, summary=False) -> dict:
    """无配置明确标识；有配置但未触发或运行中只返回 pending，不伪造误差。"""
    partition = content.get("independent_test")
    base = {"status": "not_configured", "independent_test_rows": 0, "fields": [], "metrics": None,
            "recommendation": "未指定独立验证地块，当前仅包含训练与时间留出验证。"}
    if not partition:
        return base
    names = [(member.get("business_context") or {}).get("name", member["study_id"]) for member in partition["members"]]
    base.update(status="pending", independent_test_rows=partition["rows"], fields=names,
                recommendation="训练成功后提交独立验证；仅使用冻结测试地块进行只读评分。")
    run = validation_run(runtime, owner, training["run_id"], design_id=training.get("design_id"), summary=summary)
    if run is None:
        return base
    base.update(run_id=run["run_id"], training_run_id=training["run_id"])
    if run["status"] == "failed":
        return {**base, "status": "failed", "recommendation": "独立推理失败，请检查准确模型与封存输入合同。"}
    if run["status"] == "succeeded":
        evidence = (run["result_json"] or {}).get("independent_validation")
        if not evidence:
            raise ValueError("Independent validation run has no frozen evaluation evidence")
        return {**base, **evidence, "run_id": run["run_id"], "evaluated_at": run["updated_at"],
                "recommendation": "独立误差只适用于本次冻结地块与观测范围；不作为已证明的普遍田间效果。"}
    return base


def start_validation(studies, owner, study_id: UUID, run_id: UUID) -> dict:
    """成功训练→准确模型→原生预测准备→原队列；事务外准备，短事务原子封存入队。"""
    runtime = studies.runtime
    study, _ = studies.applied(owner, study_id, for_execution=True)
    training = studies.read_run(owner, study_id, run_id)
    if training["kind"] != "train" or training["status"] != "succeeded":
        raise ValueError("Independent validation requires successful training")
    content = runtime.datasets.resolve(owner, training["dataset_snapshot_id"])
    partition = content.get("independent_test")
    if not partition:
        return validation_view(runtime, owner, training, content)
    existing = validation_run(runtime, owner, run_id)
    if existing:
        return validation_view(runtime, owner, training, content)
    from .training_scope import resolve_dataset_sources

    sources = []
    resolve_dataset_sources(studies, owner, study_id, content, independent_sources=sources)
    saved = studies.save_model(owner, study_id, run_id, "独立验证候选模型")
    if "exploration" in content:
        if (saved["study_id"] != study_id or saved["run_id"] != run_id
                or saved["design_version_id"] != study["design_version_id"]
                or saved["dataset_snapshot_id"] != training["dataset_snapshot_id"]
                or saved["model_sha256"] != identity_sha256(training["result_json"]["pipeline"])):
            raise ValueError("探索模型必须来自同一次训练及其原始冻结快照。")
        prepared = prepare_growth_validation(saved, content, owner.subject, profiles(), sources)
    else:
        prepared = prepare_prediction(saved, ObservationTable.model_validate(partition["observations"]),
                                      content["data_kind"], owner.subject, profiles(), sources)
    declaration = {"training_run_id": str(run_id), "dataset_snapshot_id": str(training["dataset_snapshot_id"]),
                   "model_id": str(saved["model_id"]), "model_sha256": saved["model_sha256"],
                   "partition_sha256": identity_sha256(partition), "fields": [
                       (member.get("business_context") or {}).get("name", member["study_id"]) for member in partition["members"]]}
    frozen = {"format": "research_dataset_v1", "data_kind": content["data_kind"],
              "observations": partition["observations"], "source_snapshot_ids": partition["source_snapshot_ids"],
              "independent_validation": declaration}
    if "exploration" in content:
        declaration.update(training_projection_sha256=identity_sha256(content["exploration"]),
                           projection_sha256=identity_sha256(partition["exploration"]))
        frozen["exploration"] = partition["exploration"]
    # 预测专用快照不能经普通训练入口进入拟合，原训练快照和模型均不更新。
    with runtime.designs.store.transaction(owner) as tx:
        dataset = runtime.datasets.store.save(owner, study["design_id"], frozen, study_id=study_id, transaction=tx)
        payload = {**prepared.payload, "independent_validation": declaration,
                   "dataset_snapshot_id": str(dataset["dataset_id"]), "request_sha256": identity_sha256(declaration)}
        runtime.store.enqueue(owner, study["design_id"], study["design_version_id"], "predict", validation_key(run_id),
                              payload, study_id=study_id, dataset_snapshot_id=dataset["dataset_id"], transaction=tx)
    return validation_view(runtime, owner, training, content)
