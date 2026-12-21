# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:36
# @Author  : Codex
# @File    : training_scope.py
"""同一准确方案的显式训练成员与合并规则，单实施授权边界仍逐项执行。"""

from copy import deepcopy
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_serializer, model_validator

from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Contract, ComponentReference
from .runtime.contracts import ObservationTable
from .datasets import record_key
from .read_context import source_reuse_enabled, source_scope


class TrainingScopeRequest(Contract):
    """选择本轮参与实施，指定新训练方法需要另行准确合同核验。"""

    study_ids: Annotated[tuple[UUID, ...], Field(min_length=1, max_length=32)]
    method: ComponentReference | None = None
    expected_scope_id: UUID | None = None
    independent_test_study_ids: Annotated[tuple[UUID, ...], Field(max_length=32)] = ()
    exploration: Literal["potato_growth_v1"] | None = Field(default=None,
        description="仅限符合条件的马铃薯探索训练，需一块训练田与一块独立测试田。省略沿用普通规则。")

    @model_serializer(mode="wrap")
    def original_fields(self, handler) -> dict:
        """旧请求省略空测试成员，保留原始请求摘要。"""
        result = handler(self)
        if not self.independent_test_study_ids:
            result.pop("independent_test_study_ids", None)
        if self.exploration is None:
            result.pop("exploration", None)
        return result

    @model_validator(mode="after")
    def unique_members(self):
        """成员顺序无语义，重复成员不能重复计数。"""
        if len(set(self.study_ids)) != len(self.study_ids):
            raise ValueError("Training scope members must be unique")
        if len(set(self.independent_test_study_ids)) != len(self.independent_test_study_ids) or set(self.study_ids) & set(self.independent_test_study_ids):
            raise ValueError("Training and independent test members must be unique and disjoint")
        if self.exploration and (self.method or len(self.study_ids) != 1 or len(self.independent_test_study_ids) != 1):
            raise ValueError("马铃薯探索训练只接受原方法、一块训练田和一块独立测试田。")
        return self


def validate_members(studies, owner, anchor_id: UUID, member_ids: tuple[UUID, ...], independent_test_ids: tuple[UUID, ...] = ()) -> tuple[dict, dict, list[dict]]:
    """逐个复核工作区和准确版本，返回训练成员及独立测试成员，保持两组顺序。"""
    identities = sorted((*member_ids, *independent_test_ids), key=str)
    # 委托采集先按单实施凭证校验工作区。写入与停用读复用时保留逐个读取。
    batch = {}
    if source_reuse_enabled() and len(identities) > 1 and not hasattr(owner, "collection_study_id"):
        ordered = (anchor_id, *(identity for identity in identities if identity != anchor_id))
        batch, version = studies.applied_members(owner, ordered)
        anchor = batch[anchor_id]
    else:
        anchor, version = studies.applied(owner, anchor_id, for_execution=True)
    if anchor_id not in member_ids:
        raise ValueError("Training scope must include its owning study")
    if set(member_ids) & set(independent_test_ids):
        raise ValueError("Training and independent test members must be disjoint")
    members = []
    origin = anchor["context_json"].get("application_origin", {}).get("workspace")
    if hasattr(owner, "collection_study_id"):
        if owner.collection_study_id != anchor_id or (len(member_ids) + len(independent_test_ids) > 1 and
                (not origin or owner.workspace_subject != origin)):
            raise LookupError("Training scope is outside this collection session")
    tests = []
    for identity in identities:
        member = batch[identity] if batch else (
            anchor if identity == anchor_id else studies.applied(owner, identity, for_execution=True)[0])
        if (member["design_id"] != anchor["design_id"] or member["design_version_id"] != anchor["design_version_id"]
                or member["context_json"].get("application_origin", {}).get("workspace") != origin):
            raise ValueError("Training members require the same authorized workspace and exact study version")
        if identity in member_ids:
            if member["context_json"].get("dataset_role") == "independent_test":
                raise ValueError("Independent test studies cannot be training members")
            members.append(member)
        else:
            tests.append(member)
    from .dataset_partitions import validate_partition_fields

    validate_partition_fields(members, tests)
    return anchor, version, members + tests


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


def combine_members(parts: list[tuple[dict, dict]], scope: dict, through_date: str, independent_parts: list[tuple[dict, dict]] = (),
                    *, require_cutoff: bool = True) -> dict:
    """合并已各自验收的资料，拒绝同一对象日样本及原记录重复计数。"""
    rows, seen, sources, submissions, members, alignments = [], {}, set(), set(), [], []
    original_sources, lineage, scientific = {}, {}, {}
    field_units, sampling_observations = {}, {}
    columns = parts[0][1]["observations"]["columns"]
    fingerprints = {column["code"]: column for column in columns}
    for study, content in parts:
        table = content["observations"]
        if ({column["code"]: column for column in table["columns"]} != fingerprints
                or content["data_kind"] != "user_supplied"):
            raise ValueError("Training members have incompatible columns, units or evidence kind")
        member_sources = set(content["source_snapshot_ids"])
        member_submissions = set(content.get("collection_submission_ids", []))
        own_lineage = content.get("collection_lineage", {}).get("values", [])
        own_originals = {(record_key(value["target"]), value["variable_code"]): identity_sha256(
            sorted(value["source_observations"], key=lambda row: identity_sha256(row))) for value in own_lineage}
        if sources & member_sources or (submissions & member_submissions and not own_originals):
            raise ValueError("Training members repeat original source or collection records")
        for row in table["rows"]:
            key = record_key(row)
            if key in seen:
                if row != seen[key] or any((key, code) not in own_originals or
                        original_sources.get((key, code)) != own_originals[key, code] for code in fingerprints):
                    raise ValueError("Training members repeat the same object-date-sample without identical canonical original evidence")
            else:
                seen[key] = row
                rows.append(row)
            for code in fingerprints:
                if (key, code) in own_originals:
                    original_sources[key, code] = own_originals[key, code]
        for value in own_lineage:
            key = (record_key(value["target"]), value["variable_code"])
            entry = lineage.setdefault(key, deepcopy(value))
            if identity_sha256(entry["source_observations"]) != identity_sha256(value["source_observations"]):
                raise ValueError("Combined collection lineage has conflicting original revisions")
            for path in value["adoption_paths"]:
                if path not in entry["adoption_paths"]:
                    entry["adoption_paths"].append(path)
        for entry in content.get("field_units", []):
            field_units[identity_sha256(entry)] = entry
        for entry in content.get("sampling_observations", []):
            sampling_observations[identity_sha256(entry)] = entry
        for context in content.get("scientific_contexts", []):
            scientific[identity_sha256(context)] = context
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
    if profile := scope["scope_json"].get("exploration"):
        if len(parts) != 1 or parts[0][1].get("exploration", {}).get("profile") != profile:
            raise ValueError("探索范围与成员数据不一致。")
        result["training_scope"]["exploration"] = profile
        result["exploration"] = parts[0][1]["exploration"]
    if lineage:
        result["collection_lineage"] = {"format": "shared_collection_lineage_v1", "values": list(lineage.values())}
    if field_units:
        result["field_units"] = list(field_units.values())
    if sampling_observations:
        result["sampling_observations"] = list(sampling_observations.values())
    if scientific:
        result["scientific_contexts"] = [scientific[key] for key in sorted(scientific)]
    if alignments:
        policy = alignments[0]["policy"]
        if len(alignments) != len(parts) or any(item["policy"] != policy for item in alignments):
            raise ValueError("Training members have incompatible observation pairing policies")
        result["observation_alignment"] = {**alignments[0], "values": [value for item in alignments for value in item["values"]],
            "excluded_source_values": [value for item in alignments for value in item.get("excluded_source_values", [])]}
    if independent_parts:
        from .dataset_partitions import validate_partition_fields, validate_partition_originals, partition_unmatched, dataset_summary

        validate_partition_fields([row[0] for row in parts], [row[0] for row in independent_parts])
        test = combine_members(independent_parts, scope, through_date)
        validate_partition_originals(result, test)
        if test["observations"]["columns"] != columns:
            raise ValueError("Independent test columns differ from training columns")
        result["independent_test"] = {key: test[key] for key in (
            "observations", "source_snapshot_ids", "collection_submission_ids", "field_units", "observation_alignment", "collection_lineage", "exploration") if key in test}
        result["independent_test"].update(members=test["training_scope"]["members"], rows=len(test["observations"]["rows"]), unmatched_count=partition_unmatched(independent_parts))
        result["training_scope"]["validation_basis"] = "independent_fields_and_temporal_holdout"
        result["dataset_summary"] = dataset_summary(result, scope["scope_json"]["definition"])
        result["dataset_summary"]["unmatched_count"] = partition_unmatched(parts) + partition_unmatched(independent_parts)
        if require_cutoff and result["dataset_summary"]["training_cutoff"] is None:
            raise ValueError("Independent dataset summary requires an unambiguous training cutoff")
        if profile and (cutoff := result["dataset_summary"]["training_cutoff"]):
            rows = result["exploration"]["rows"]
            fitting = {row["soil_observation_id"] for row in rows if row["business_date"] <= cutoff}
            if any(row["business_date"] > cutoff and row["soil_observation_id"] in fitting for row in rows):
                raise ValueError("同一土壤原始观测不能同时用于拟合和时间留出。")
    return result


def resolve_dataset_sources(studies, owner, anchor_id: UUID, content: dict, *,
                            independent_sources: list[dict] | None = None) -> list[dict]:
    """由服务端封存成员逐项解析来源，禁止把客户端列表当授权并取消study隔离。"""
    scope = content.get("training_scope")
    if scope is None:
        if "exploration" in content:
            raise ValueError("探索数据必须绑定已采用的训练范围。")
        return studies.runtime.sources.resolve(owner, tuple(UUID(value) for value in content["source_snapshot_ids"]), study_id=anchor_id)
    members = scope["members"]
    from .persistence.training_scope_store import TrainingScopeStore

    stored = TrainingScopeStore(studies.runtime.designs.store).read(owner, anchor_id, UUID(scope["scope_id"]))
    if (stored["scope_sha256"] != scope["scope_sha256"] or stored["scope_json"]["definition"] != scope["definition"]
            or set(stored["scope_json"]["study_ids"]) != {member["study_id"] for member in members}):
        raise ValueError("Dataset training scope differs from the adopted record")
    independent = content.get("independent_test", {}).get("members", [])
    independent_ids = tuple(UUID(member["study_id"]) for member in independent)
    if set(stored["scope_json"].get("independent_test_study_ids", [])) != {str(value) for value in independent_ids}:
        raise ValueError("Dataset independent members differ from the adopted record")
    _, version, authorized = validate_members(studies, owner, anchor_id, tuple(UUID(member["study_id"]) for member in members), independent_ids)
    profile = stored["scope_json"].get("exploration")
    if (profile != scope.get("exploration") or any(part.get("exploration", {}).get("profile") != profile
            for part in (content, content.get("independent_test", {})))):
        raise ValueError("封存数据的探索规则与采用记录不一致。")
    if profile:
        from .potato_growth import build_growth
        from .dataset_partitions import validate_partition_originals

        if scope["definition"] != _growth_plan(version, authorized, independent_ids, profile):
            raise ValueError("探索训练的准确合同已变化。")
        validate_partition_originals(content, content["independent_test"])
    contexts = {str(member["study_id"]): identity_sha256(member["context_json"]) for member in authorized}
    result = []
    for member in [*members, *independent]:
        if contexts[member["study_id"]] != member["context_sha256"]:
            raise ValueError("Training member context differs from the frozen dataset")
        raw = member["source_snapshot_ids"]
        ids = raw
        if profile:
            partition = content if member in members else content["independent_test"]
            if sorted(raw) != sorted(partition["source_snapshot_ids"]):
                raise ValueError("探索分区原始来源与封存成员不一致。")
            ids = dict.fromkeys([*raw, *partition["exploration"]["source_snapshot_ids"]])
        resolved = studies.runtime.sources.resolve(owner, tuple(UUID(value) for value in ids), study_id=UUID(member["study_id"]))
        if profile:
            study = next(row for row in authorized if str(row["study_id"]) == member["study_id"])
            rebuilt = build_growth(scope["definition"], study, partition, resolved)
            if identity_sha256(rebuilt) != identity_sha256(partition["exploration"]):
                raise ValueError("马铃薯探索特征无法由原始观测和已授权气象快照重现。")
            resolved = [row for row in resolved if row["snapshot_id"] in raw]
        if member in members:
            result.extend(resolved)
        elif independent_sources is not None:
            independent_sources.extend(resolved)
    if independent_sources is not None and sorted(row["snapshot_id"] for row in independent_sources) != sorted(
            content.get("independent_test", {}).get("source_snapshot_ids", [])):
        raise ValueError("独立验证来源与封存成员不一致。")
    if sorted(row["snapshot_id"] for row in result) != sorted(content["source_snapshot_ids"]):
        raise ValueError("Training scope sources differ from its frozen members")
    return result


def _growth_plan(version, members, test_ids, profile):
    """仅在准确马铃薯合同及两个独立地块角色都满足时生成范围内规则。"""
    from .potato_growth import PROFILE, growth_definition

    if (profile != PROFILE or len(members) != 2 or len(test_ids) != 1 or any(
            row["context_json"].get("dataset_role") != ("independent_test" if row["study_id"] in test_ids else "train")
            for row in members)):
        raise ValueError("探索训练必须使用已指定训练和独立测试角色的两个地块。")
    return growth_definition(version["definition"]["research_plan"])


def adopt_scope(loop, owner, study_id: UUID, body: TrainingScopeRequest) -> dict:
    """确认后追加范围；所有成员先授权，方法先检查，不执行采集或模型训练。"""
    anchor, version, participants = validate_members(loop.studies, owner, study_id, body.study_ids, body.independent_test_study_ids)
    definition = training_definition(loop.studies, owner, version, body.method)
    uses_cleaning = (
        definition.get("design_mode") == "observations"
        or definition.get("cleaning_spec") is not None
        or definition.get("dataset_policy") is not None
    )
    if not uses_cleaning:
        for member in participants:
            loop.store.read(owner, member["study_id"])
    scheduled = uses_cleaning or study_id in loop.studies.runtime.overview_studies
    if body.exploration:
        definition = _growth_plan(version, participants, body.independent_test_study_ids, body.exploration)
    elif body.independent_test_study_ids and not scheduled:
        # 日构建范围在后台 combine_members 逐原件核验，登记阶段不读取完整观测。
        from .dataset_partitions import validate_partition_originals

        ready = {}
        for identity in (*body.study_ids, *body.independent_test_study_ids):
            _, dataset = loop.readiness(owner, identity, _member_only=True)
            if dataset:
                ready[identity] = dataset["content_json"]
        for train_id in body.study_ids:
            for test_id in body.independent_test_study_ids:
                if train_id in ready and test_id in ready:
                    validate_partition_originals(ready[train_id], ready[test_id])
    content = {"format": "study_training_scope_v1", "design_version_id": str(anchor["design_version_id"]),
               "study_ids": sorted(str(value) for value in body.study_ids), "definition": definition,
               "validation_basis": "temporal_holdout_only"}
    if body.independent_test_study_ids:
        content.update(independent_test_study_ids=sorted(str(value) for value in body.independent_test_study_ids),
                       validation_basis="independent_fields_and_temporal_holdout")
    if body.exploration:
        content["exploration"] = body.exploration
        if scheduled:
            return loop.scopes.save(owner, anchor, content, body.expected_scope_id)
        previous = loop.scopes.read(owner, study_id)
        if previous and previous["scope_json"] == content:
            return loop.scopes.save(owner, anchor, content, body.expected_scope_id)
        # 采用前跑同一条只读构表与就绪检查，未通过不留下已激活的半成品。
        candidate = {"scope_id": UUID(int=0), "scope_json": content, "scope_sha256": identity_sha256(content)}
        status, _ = scope_readiness(loop, owner, study_id, candidate)
        if status["status"] != "ready":
            reason = status.get("reason") or next((item["reason"] for item in status.get("members", []) if item.get("reason")), None)
            raise ValueError("未采用马铃薯探索训练规则。" + (reason or status["message"]))
    return loop.scopes.save(owner, anchor, content, body.expected_scope_id)


def start_scope_training(loop, owner, study_id: UUID, *, reject_duplicates=False, expected_generation=None) -> dict:
    """封存当前已采用范围的资料并幂等提交，API只负责授权和协议。"""
    from .dataset_snapshots import enqueue_training

    study, _ = loop.studies.applied(owner, study_id, for_execution=True)
    evidence = dataset = None
    if expected_generation is None and study_id not in loop.studies.runtime.overview_studies:
        if loop.scopes.read(owner, study_id) is None:
            raise ValueError("Adopt an explicit training scope before requesting scope training")
        evidence, dataset = loop.readiness(owner, study_id)
        if evidence["status"] != "ready":
            return evidence
    return enqueue_training(loop, owner, study, evidence, dataset, expected_generation=expected_generation,
                            reject_duplicates=reject_duplicates)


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
    from .dataset_partitions import PartitionViolation

    test_ids = tuple(UUID(value) for value in scope["scope_json"].get("independent_test_study_ids", []))
    _, version, members = validate_members(loop.studies, owner, study_id, tuple(UUID(value) for value in scope["scope_json"]["study_ids"]), test_ids)
    profile = scope["scope_json"].get("exploration")
    if profile and scope["scope_json"]["definition"] != _growth_plan(version, members, test_ids, profile):
        raise ValueError("探索规则与原方案不匹配。")
    training_sources = []
    cutoff = through_date or now().astimezone(BUSINESS_ZONE).date() - timedelta(days=1)
    parts, independent_parts, waiting = [], [], []
    for member in members:
        end = min(cutoff, member["observation_end"])
        if end < member["observation_start"]:
            waiting.append({"study_id": str(member["study_id"]), "status": "collecting_data"})
            continue
        window = []
        with source_scope(scope, remember=True):
            status, dataset = loop.readiness(owner, member["study_id"], through_date=end, _member_only=True,
                                             **({"_growth_sources": window} if profile else {}))
        if dataset is None:
            waiting.append({"study_id": str(member["study_id"]), **status})
        else:
            (independent_parts if member["study_id"] in test_ids else parts).append((member, dataset["content_json"]))
            if profile and member["study_id"] not in test_ids:
                raw = set(dataset["content_json"]["source_snapshot_ids"])
                training_sources.extend(row for row in window if row["snapshot_id"] in raw)
    if waiting:
        return {"status": "waiting_collection", "members": waiting, "message": "所选实施仍有未就绪资料，未静默排除成员。"}, None
    try:
        content = combine_members(parts, scope, cutoff.isoformat(), independent_parts)
        definition = scope["scope_json"]["definition"]
        raw_spec = definition.get("cleaning_spec")
        if isinstance(raw_spec, dict):
            min_rows = int(raw_spec.get("min_required_rows") or 0)
            if len(content["observations"]["rows"]) < min_rows:
                raise ValueError(f"联合清洗后有效样本行仅 {len(content['observations']['rows'])} 条，低于最低门槛 {min_rows} 条")
        # 联合训练仍重新核验每位成员，仅读取本轮同一主体和范围已校验的不可变快照。
        with source_scope(scope):
            sources = training_sources if profile else resolve_dataset_sources(loop.studies, owner, study_id, content)
        content["input_sources"] = seal_input_sources(definition, content["observations"], "user_supplied", owner.subject, source_snapshots=sources)
        prepared = prepare_observations(definition, "train", ObservationTable.model_validate(content["observations"]),
            "user_supplied", owner.subject, execution_profiles, source_snapshots=sources,
            exploration=content.get("exploration"),
            alignment_evidence=content.get("observation_alignment"), scientific_contexts=content.get("scientific_contexts", ()),
            field_units=content.get("field_units", ()), sampling_observations=content.get("sampling_observations", ()))
        enable_training_diagnostics(prepared.payload)
        evidence = {**training_readiness(prepared.payload), "through_date": cutoff.isoformat(),
                    "dataset_sha256": identity_sha256(content), "training_input_sha256": training_input_digest(content),
                    "training_scope": {"scope_id": str(scope["scope_id"]), "members": content["training_scope"]["members"],
                                       "validation_basis": content["training_scope"]["validation_basis"]}}
        if profile:
            evidence["training_scope"]["exploration"] = profile
        return evidence, {"content_json": content}
    except ExecutionRejected as exc:
        return {"status": "insufficient_data", "issues": exc.issues, "message": "联合资料尚未满足准确训练合同。"}, None
    except PartitionViolation:
        raise
    except ValueError as exc:
        return {"status": "waiting_data", "reason": str(exc), "message": "所选实施资料不能安全汇集或当前制品未就绪。"}, None
