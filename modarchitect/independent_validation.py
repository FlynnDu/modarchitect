# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 22:16
# @Author  : Codex
# @File    : independent_validation.py
"""训练完成后显式提交冻结对照或外部实测的只读推理，分开封存评分。"""

from uuid import UUID

from sqlalchemy import select

from .cleaning.application import asset_application_data, require_dates_after_cutoff
from .contracts.identifiers import identity_sha256
from .persistence.design_store import DesignConflict
from .runtime.contracts import IndependentValidationRequest, ObservationTable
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


def start_validation(studies, owner, study_id: UUID, run_id: UUID,
                     body: IndependentValidationRequest | None = None, key: str | None = None) -> dict:
    """成功训练→准确模型→原生预测准备→原队列；事务外准备，短事务原子封存入队。"""
    runtime = studies.runtime
    study, _ = studies.applied(owner, study_id, for_execution=True)
    training = studies.read_run(owner, study_id, run_id)
    if training["kind"] != "train" or training["status"] != "succeeded":
        raise ValueError("Independent validation requires successful training")
    content = runtime.datasets.resolve(owner, training["dataset_snapshot_id"])
    if body and body.mode != "frozen":
        return _start_external(studies, owner, study, training, content, body, key)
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


def require_untrained_sites(content: dict, sites: tuple[int, ...]) -> None:
    """只信任原训练成员及冻结物理地块身份，不能从哈希 field_ref 猜测地块编号。"""
    scope = content.get("training_scope")
    members = scope.get("members", []) if scope is not None else [content]
    training_sites = set()
    for member in members:
        site = (member.get("business_context") or {}).get("site_id") or member.get("site_id")
        if type(site) is int and site > 0:
            training_sites.add(site)
        elif scope is not None or site is not None:
            raise DesignConflict("原训练地块身份不完整，无法证明外部地块独立。")
    for field in content.get("field_units", []):
        identity = field.get("physical_field_identity")
        if identity and len(identity) == 5:
            if not str(identity[-1]).isdecimal() or int(identity[-1]) <= 0:
                raise DesignConflict("原训练地块身份不完整，无法证明外部地块独立。")
            training_sites.add(int(identity[-1]))
    if not training_sites or not members:
        raise DesignConflict("无法核实原训练地块，禁止自动外部验证。")
    if training_sites.intersection(sites):
        raise DesignConflict("所选地块包含原训练地块，独立验证要求地块完全互斥。")


def _start_external(studies, owner, study: dict, training: dict, content: dict,
                    body: IndependentValidationRequest, key: str | None) -> dict:
    """按训练身份和请求键幂等封存独立评价，不改写原冻结对照组。"""
    study_id, run_id = study["study_id"], training["run_id"]
    if body.mode == "asset_pool_plot":
        require_untrained_sites(content, body.site_ids)
    digest = identity_sha256([str(study_id), str(run_id), body.model_dump(mode="json")])
    request_key = "external-validation:" + identity_sha256([str(run_id), key or digest])
    run = studies.runtime.store.replay(owner, study["design_id"], request_key, digest)
    label = "外部手填实测验证（不覆盖原训练与冻结对照证据）" if body.mode == "manual_external_table" else "资产池未训练地块验证"
    if run is None:
        saved = studies.save_model(owner, study_id, run_id, "外部验证候选模型")
        if body.mode == "manual_external_table":
            frozen = {"format": "research_dataset_v2", "data_kind": "external_observed",
                      "observations": body.observations.sealed(), "source_snapshot_ids": []}
            require_dates_after_cutoff(frozen["observations"], saved["model_json"])
        else:
            frozen = asset_application_data(studies.runtime, owner, saved["model_json"]["plan"], body.site_ids,
                                            body.start_date, body.end_date, validation=True,
                                            model_json=saved["model_json"])
        prepared = prepare_prediction(saved, ObservationTable.model_validate(frozen["observations"]),
                                      frozen["data_kind"], owner.subject, profiles(), [], external_validation=True)
        declaration = {"validation_mode": body.mode, "source_label": label, "training_run_id": str(run_id),
                       **({"site_ids": list(body.site_ids)} if body.site_ids else {}),
                       "training_dataset_snapshot_id": str(training["dataset_snapshot_id"]),
                       "model_id": str(saved["model_id"]), "model_sha256": saved["model_sha256"],
                       "target_codes": saved["model_json"]["plan"]["evaluation"]["target_codes"],
                       "reference_sha256": identity_sha256(frozen["observations"])}
        frozen.update(prediction_input=True, external_validation=declaration)
        inputs = {**prepared.payload, "external_validation": declaration, "source_label": label}
        run = studies.enqueue_prediction(owner, study, frozen, inputs, request_key, digest)
    report = (run["result_json"] or {}).get("external_validation")
    if run["status"] == "succeeded" and not report:
        raise ValueError("External validation run lacks evidence")
    return {"run_id": run["run_id"], "training_run_id": run_id, "dataset_snapshot_id": run["dataset_snapshot_id"],
            "validation_mode": body.mode, "status": "failed" if run["status"] == "failed" else "pending",
            "source_label": label, "metrics": None, **(report or {})}
