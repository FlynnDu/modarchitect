# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:36
# @Author  : Codex
# @File    : training_scope.py
"""同一准确方案的显式训练成员与合并规则，单实施授权边界仍逐项执行。"""

from copy import deepcopy
from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator

from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Contract, ComponentReference
from .runtime.contracts import ObservationTable
from .datasets import record_key


class TrainingScopeRequest(Contract):
    """选择本轮参与实施，指定新训练方法需要另行准确合同核验。"""

    study_ids: Annotated[tuple[UUID, ...], Field(min_length=1, max_length=32)]
    method: ComponentReference | None = None
    expected_scope_id: UUID | None = None

    @model_validator(mode="after")
    def unique_members(self):
        """成员顺序无语义，重复成员不能重复计数。"""
        if len(set(self.study_ids)) != len(self.study_ids):
            raise ValueError("Training scope members must be unique")
        return self


def validate_members(studies, owner, anchor_id: UUID, member_ids: tuple[UUID, ...]) -> tuple[dict, dict, list[dict]]:
    """每次采用与执行重新校验成员，不以同名或同模板替代授权及准确版本。"""
    anchor, version = studies.applied(owner, anchor_id, for_execution=True)
    if anchor_id not in member_ids:
        raise ValueError("Training scope must include its owning study")
    members = []
    origin = anchor["context_json"].get("application_origin", {}).get("workspace")
    if hasattr(owner, "collection_study_id"):
        if owner.collection_study_id != anchor_id or (len(member_ids) > 1 and
                (not origin or owner.workspace_subject != origin)):
            raise LookupError("Training scope is outside this collection session")
    for identity in sorted(member_ids, key=str):
        member, _ = studies.applied(owner, identity, for_execution=True)
        if (member["design_id"] != anchor["design_id"] or member["design_version_id"] != anchor["design_version_id"]
                or member["context_json"].get("application_origin", {}).get("workspace") != origin):
            raise ValueError("Training members require the same authorized workspace and exact study version")
        members.append(member)
    return anchor, version, members


def training_definition(studies, owner, version: dict, method: ComponentReference | None) -> dict:
    """显式训练采用仅允许准确兼容修订，不改研究及已封存模型。"""
    definition = deepcopy(version["definition"]["research_plan"])
    if method is None:
        return definition
    from .catalog import catalog
    from .study_templates import check_study_methods

    candidates = [node for node in definition["composition"]["nodes"] if node["component"]["code"] == method.code]
    entry = catalog().get((method.code, method.revision))
    if len(candidates) != 1 or entry is None or not entry.available_for_new_design:
        raise ValueError("Training method must identify one compatible existing node")
    node = candidates[0]
    previous = node["component"]["revision"]
    if previous != method.revision and previous not in entry.definition.configuration.get("new_design_compatible_revisions", []):
        raise ValueError("Training method is not a declared compatible revision")
    node["component"] = method.model_dump(mode="json")
    check_study_methods(definition, studies.runtime.designs.store.engine, version["definition"]["research_plan"])
    return definition


def combine_members(parts: list[tuple[dict, dict]], scope: dict, through_date: str) -> dict:
    """合并已各自验收的资料，拒绝同一对象日样本及原记录重复计数。"""
    rows, seen, sources, submissions, members, alignments = [], set(), set(), set(), [], []
    columns = parts[0][1]["observations"]["columns"]
    fingerprints = {column["code"]: column for column in columns}
    for study, content in parts:
        table = content["observations"]
        if ({column["code"]: column for column in table["columns"]} != fingerprints
                or content["data_kind"] != "user_supplied"):
            raise ValueError("Training members have incompatible columns, units or evidence kind")
        member_sources = set(content["source_snapshot_ids"])
        member_submissions = set(content.get("collection_submission_ids", []))
        if sources & member_sources or submissions & member_submissions:
            raise ValueError("Training members repeat original source or collection records")
        for row in table["rows"]:
            key = record_key(row)
            if key in seen:
                raise ValueError("Training members repeat the same object-date-sample")
            seen.add(key)
            rows.append(row)
        sources.update(member_sources)
        submissions.update(member_submissions)
        members.append({"study_id": str(study["study_id"]), "design_version_id": str(study["design_version_id"]),
                        "content_sha256": identity_sha256(content), "source_snapshot_ids": sorted(member_sources),
                        "collection_submission_ids": sorted(member_submissions), "rows": len(table["rows"]),
                        "context_sha256": identity_sha256(study["context_json"]),
                        "collection_through_date": content.get("collection_through_date"),
                        "business_context": content.get("business_context"), "geometry": content.get("geometry"),
                        "sampling_points": content.get("sampling_points", [])})
        if content.get("observation_alignment"):
            alignments.append(content["observation_alignment"])
    table = ObservationTable.model_validate({"columns": columns, "rows": rows}).sealed()
    result = {"format": "research_dataset_v1", "data_kind": "user_supplied", "observations": table,
              "source_snapshot_ids": sorted(sources), "collection_submission_ids": sorted(submissions),
              "collection_through_date": through_date,
              "training_scope": {"scope_id": str(scope["scope_id"]), "scope_sha256": scope["scope_sha256"],
                                 "definition": scope["scope_json"]["definition"], "members": members,
                                 "validation_basis": "temporal_holdout_only"}}
    if alignments:
        policy = alignments[0]["policy"]
        if len(alignments) != len(parts) or any(item["policy"] != policy for item in alignments):
            raise ValueError("Training members have incompatible observation pairing policies")
        result["observation_alignment"] = {**alignments[0], "values": [value for item in alignments for value in item["values"]],
            "excluded_source_values": [value for item in alignments for value in item.get("excluded_source_values", [])]}
    return result


def resolve_dataset_sources(studies, owner, anchor_id: UUID, content: dict) -> list[dict]:
    """由服务端封存成员逐项解析来源，禁止把客户端列表当授权并取消study隔离。"""
    scope = content.get("training_scope")
    if scope is None:
        return studies.runtime.sources.resolve(owner, tuple(UUID(value) for value in content["source_snapshot_ids"]), study_id=anchor_id)
    members = scope["members"]
    from .persistence.training_scope_store import TrainingScopeStore

    stored = TrainingScopeStore(studies.runtime.designs.store).read(owner, anchor_id, UUID(scope["scope_id"]))
    if (stored["scope_sha256"] != scope["scope_sha256"] or stored["scope_json"]["definition"] != scope["definition"]
            or set(stored["scope_json"]["study_ids"]) != {member["study_id"] for member in members}):
        raise ValueError("Dataset training scope differs from the adopted record")
    _, _, authorized = validate_members(studies, owner, anchor_id, tuple(UUID(member["study_id"]) for member in members))
    contexts = {str(member["study_id"]): identity_sha256(member["context_json"]) for member in authorized}
    result = []
    for member in members:
        if contexts[member["study_id"]] != member["context_sha256"]:
            raise ValueError("Training member context differs from the frozen dataset")
        result.extend(studies.runtime.sources.resolve(owner, tuple(UUID(value) for value in member["source_snapshot_ids"]), study_id=UUID(member["study_id"])))
    if sorted(row["snapshot_id"] for row in result) != sorted(content["source_snapshot_ids"]):
        raise ValueError("Training scope sources differ from its frozen members")
    return result


def adopt_scope(loop, owner, study_id: UUID, body: TrainingScopeRequest) -> dict:
    """确认后追加范围；所有成员先授权，方法先检查，不执行采集或模型训练。"""
    anchor, version, members = validate_members(loop.studies, owner, study_id, body.study_ids)
    definition = training_definition(loop.studies, owner, version, body.method)
    for member in members:
        loop.store.read(owner, member["study_id"])
    content = {"format": "study_training_scope_v1", "design_version_id": str(anchor["design_version_id"]),
               "study_ids": sorted(str(value) for value in body.study_ids), "definition": definition,
               "validation_basis": "temporal_holdout_only"}
    return loop.scopes.save(owner, anchor, content, body.expected_scope_id)


def start_scope_training(loop, owner, study_id: UUID) -> dict:
    """封存当前已采用范围的资料并幂等提交，API只负责授权和协议。"""
    study, _ = loop.studies.applied(owner, study_id, for_execution=True)
    if loop.scopes.read(owner, study_id) is None:
        raise ValueError("Adopt an explicit training scope before requesting scope training")
    evidence, dataset = loop.readiness(owner, study_id)
    if evidence["status"] != "ready":
        return evidence
    return enqueue_scope_training(loop, owner, study, evidence, dataset)


def enqueue_scope_training(loop, owner, study: dict, evidence: dict, dataset: dict) -> dict:
    """页面与定时共用封存路径；运行身份由真实训练输入决定，沿用首次数据集。"""
    from .contracts.research.study_execution import StudyExecution

    study_id = study["study_id"]
    sealed = loop.studies.runtime.datasets.store.save(owner, study["design_id"], dataset["content_json"], study_id=study_id)
    run = loop.studies.run(owner, study_id, StudyExecution(dataset_snapshot_id=sealed["dataset_id"], operation="train", include_training_diagnostics=True),
        "scope-training:" + identity_sha256([evidence["training_scope"]["scope_id"], evidence["training_input_sha256"]]))
    if run["dataset_snapshot_id"] != sealed["dataset_id"]:
        sealed = loop.studies.runtime.datasets.store.read(owner, run["dataset_snapshot_id"])
    return {**evidence, "dataset_sha256": sealed["content_sha256"],
            "through_date": sealed["content_json"]["collection_through_date"],
            "status": run["status"], "run_id": run["run_id"], "dataset_snapshot_id": run["dataset_snapshot_id"]}


def scope_readiness(loop, owner, study_id: UUID, scope: dict, through_date=None) -> tuple[dict, dict | None]:
    """先逐实施执行原采集质量检查，再统一划分训练，单成员不足不阻断合法汇集。"""
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    BUSINESS_ZONE = ZoneInfo("Asia/Shanghai")
    from .runtime.store import now
    from .runtime.preparation import ExecutionRejected, prepare_observations
    from .runtime.service import execution_profiles
    from .runtime.training_readiness import training_readiness
    from .runtime.training_diagnostics import enable_training_diagnostics
    from .datasets import training_input_digest
    from .system_inputs import seal_input_sources

    _, _, members = validate_members(loop.studies, owner, study_id, tuple(UUID(value) for value in scope["scope_json"]["study_ids"]))
    cutoff = through_date or now().astimezone(BUSINESS_ZONE).date() - timedelta(days=1)
    parts, waiting = [], []
    for member in members:
        end = min(cutoff, member["observation_end"])
        if end < member["observation_start"]:
            waiting.append({"study_id": str(member["study_id"]), "status": "collecting_data"})
            continue
        status, dataset = loop.readiness(owner, member["study_id"], through_date=end, _member_only=True)
        if dataset is None:
            waiting.append({"study_id": str(member["study_id"]), **status})
        else:
            parts.append((member, dataset["content_json"]))
    if waiting:
        return {"status": "waiting_collection", "members": waiting, "message": "所选实施仍有未就绪资料，未静默排除成员。"}, None
    try:
        content = combine_members(parts, scope, cutoff.isoformat())
        sources = resolve_dataset_sources(loop.studies, owner, study_id, content)
        definition = scope["scope_json"]["definition"]
        content["input_sources"] = seal_input_sources(definition, content["observations"], "user_supplied", owner.subject, source_snapshots=sources)
        prepared = prepare_observations(definition, "train", ObservationTable.model_validate(content["observations"]),
            "user_supplied", owner.subject, execution_profiles, source_snapshots=sources, alignment_evidence=content.get("observation_alignment"))
        enable_training_diagnostics(prepared.payload)
        evidence = {**training_readiness(prepared.payload), "through_date": cutoff.isoformat(),
                    "dataset_sha256": identity_sha256(content), "training_input_sha256": training_input_digest(content),
                    "training_scope": {"scope_id": str(scope["scope_id"]), "members": content["training_scope"]["members"],
                                       "validation_basis": "temporal_holdout_only"}}
        return evidence, {"content_json": content}
    except ExecutionRejected as exc:
        return {"status": "insufficient_data", "issues": exc.issues, "message": "联合资料尚未满足准确训练合同。"}, None
    except ValueError as exc:
        return {"status": "waiting_data", "reason": str(exc), "message": "所选实施资料不能安全汇集或当前制品未就绪。"}, None
