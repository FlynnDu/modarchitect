# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 15:00
# @Author  : Codex
# @File    : dataset_snapshots.py
"""只读训练检查、同事务冻结运行与训练快照历史，不开放外部快照训练。"""

from datetime import timedelta
from uuid import UUID

from .contracts.research.study_execution import StudyExecution
from .dataset_partitions import dataset_summary, validate_partition_originals
from .dataset_snapshot_history import snapshot_history
from .persistence.base import DesignConflict, now
from .runtime.contracts import ObservationTable
from .runtime.preparation import prepare_observations
from .runtime.service import execution_profiles
from .runtime.training_diagnostics import enable_training_diagnostics
from .runtime.training_readiness import training_readiness, training_thresholds
from .study_calendar import BUSINESS_ZONE
from .studies import scope_training_identity
from .training_scope import combine_members, resolve_dataset_sources, validate_members


def matches_training_scope(current, frozen) -> bool:
    """当前概览和冻结共用准确采用身份，包含角色与规则的摘要。"""
    if not current or not frozen:
        return not current and not frozen
    return str(current["scope_id"]) == frozen.get("scope_id") and current["scope_sha256"] == frozen.get("scope_sha256")


def _match_scope(current, frozen):
    """冻结事务内复核最新采用，不以旧范围绕过当前选择。"""
    if not matches_training_scope(current, frozen):
        raise DesignConflict("Dataset training scope differs from the currently adopted scope")


def list_snapshots(loop, owner, study_id, *, summary=False) -> dict:
    """仅列已关联训练运行的历史；设计内编号后过滤实施。"""
    study, _ = loop.studies.applied(owner, study_id)
    items = snapshot_history(loop.studies.runtime.designs.store, owner, study["design_id"], study_id=study_id, summary=summary)
    return {"items": items, "total": len(items), **({"view": "summary"} if summary else {})}


def _closed_members(loop, owner, study, scope, end):
    """只读取得准确范围已结束任务与来源，阻断资格仍由readiness决定。"""
    members = [study]
    if scope:
        body = scope["scope_json"]
        _, _, members = validate_members(loop.studies, owner, study["study_id"],
            tuple(UUID(value) for value in body["study_ids"]),
            tuple(UUID(value) for value in body.get("independent_test_study_ids", [])))
    blocked, contexts = [], []
    for member in members:
        cutoff = min(end, member["observation_end"])
        events, missing, sources = loop.collection_progress(owner, member["study_id"], member["observation_start"], cutoff)
        blocked.extend({**row, "study_id": str(member["study_id"])} for row in missing)
        contexts.append((member, cutoff, events, sources))
    return blocked, contexts


def _diagnostic_content(loop, owner, scope, contexts, end):
    """仅提取已验收完整行；诊断资料不允许流入冻结提交。"""
    training, independent = [], []
    independent_ids = set(scope["scope_json"].get("independent_test_study_ids", [])) if scope else set()
    for member, cutoff, events, sources in contexts:
        if cutoff < member["observation_start"]:
            continue
        try:
            _, content = loop.studies.dataset_content(owner, member["study_id"],
                tuple(UUID(value) for value in dict.fromkeys(sources)), None, "user_supplied",
                use_collection_tasks=any(row["kind"] == "manual" for row in events),
                through_date=cutoff if any(row["kind"] == "manual" for row in events) else None,
                diagnostic_complete_rows=True,
                **({"growth_sources": []} if scope and scope["scope_json"].get("exploration") else {}))
        except ValueError:
            continue
        (independent if str(member["study_id"]) in independent_ids else training).append((member, content))
    if not training:
        if not independent:
            return None
        # 无训练资料仍可如实统计已采用的独立分区，不把测试行改成训练行。
        group = combine_members(independent, scope, end.isoformat())
        return {"observations": {"columns": group["observations"]["columns"], "rows": []},
                "independent_test": {"observations": group["observations"]}}
    return combine_members(training, scope, end.isoformat(), independent, require_cutoff=False) if scope else training[0][1]


def _summary(content, definition):
    """沿冻结统计口径计算；空资料为零，不能确定日期划分则保持未知。"""
    if content is None:
        return {"total_rows": 0, "training_rows": 0, "dev_validation_rows": 0, "independent_test_rows": 0,
            "unmatched_count": 0, "organization_unit": None, "organization_unit_label": None, "training_cutoff": None}
    summary = dict(dataset_summary(content, definition))
    if not content["observations"]["rows"]:
        summary.update(training_rows=0, dev_validation_rows=0)
        test = content.get("independent_test", {}).get("observations", {})
        if test.get("rows"):
            unit = dataset_summary({"observations": test}, definition)
            summary.update({key: unit[key] for key in ("organization_unit", "organization_unit_label")})
    return summary


def describe_readiness(loop, owner, study_id, evidence, dataset, through_date=None):
    """所有调用方共享纯只读摘要；不以raw blocked推翻权威状态。"""
    study, version = loop.studies.applied(owner, study_id)
    scope = loop.scopes.read(owner, study_id)
    end = through_date or min(study["observation_end"], now().astimezone(BUSINESS_ZONE).date() - timedelta(days=1))
    if evidence.get("through_date"):
        from datetime import date

        end = date.fromisoformat(evidence["through_date"])
    content = dataset["content_json"] if dataset else None
    blocked = []
    if evidence["status"] != "ready":
        blocked, contexts = _closed_members(loop, owner, study, scope, end)
        if content is None:
            content = _diagnostic_content(loop, owner, scope, contexts, end)
    definition = (content or {}).get("training_scope", {}).get("definition",
        scope["scope_json"]["definition"] if scope else version["definition"]["research_plan"])
    summary = _summary(content, definition)
    if evidence["status"] == "independent_test_only":
        summary.update(training_rows=0, dev_validation_rows=0, independent_test_rows=summary["total_rows"], training_cutoff=None)
    thresholds = training_thresholds(definition)
    nodes = evidence.get("nodes", [])
    if not nodes and content and content["observations"]["rows"]:
        try:
            nodes = training_readiness({"plan": definition, "observations": content["observations"],
                "training_cutoff": summary["training_cutoff"], "scientific_contexts": content.get("scientific_contexts", ())})["nodes"]
        except ValueError:
            pass
    if nodes:
        thresholds.update(minimum_required_training_rows=max(
            (row.get("minimum_training_rows", 0) for row in nodes), default=None),
            minimum_required_dev_validation_rows=max((row.get("minimum_holdout_rows", 0) for row in nodes), default=None))
    basis = (content or {}).get("training_scope", {}).get("validation_basis",
        scope["scope_json"].get("validation_basis", "temporal_holdout_only") if scope else "temporal_holdout_only")
    result = {**evidence, **summary, **thresholds, "dataset_summary": summary, "validation_basis": basis}
    if evidence["status"] == "ready":
        return result
    result.update(valid_rows=summary["total_rows"], available_training_rows=summary["training_rows"],
        available_dev_validation_rows=summary["dev_validation_rows"], available_independent_test_rows=summary["independent_test_rows"],
        blocked_count=len(blocked) if evidence["status"] == "waiting_collection" else 0,
        blocked=blocked[:50] if evidence["status"] == "waiting_collection" else [])
    if evidence["status"] in {"independent_test_only", "collecting_data"}:
        return result
    if result["blocked_count"]:
        result["message"] = "截至 %s 仍有 %s 项必需采集待完成，当前可组成 %s 条有效观测，暂不支持发起训练。" % (
            end, result["blocked_count"], result["valid_rows"])
    else:
        counts = {key: ("待确定" if value is None else value) for key, value in summary.items()}
        result["message"] = ("当前数据源只有 %(total_rows)s 条有效数据（训练 %(training_rows)s 组、开发验证 %(dev_validation_rows)s 组、"
            "独立测试 %(independent_test_rows)s 组），不够支持发起训练。") % counts
        if thresholds["minimum_required_training_rows"] is not None:
            result["message"] += "至少需训练 %s 组、开发验证 %s 组；仍须满足采样、来源和可辨识性要求。" % (
                thresholds["minimum_required_training_rows"], thresholds["minimum_required_dev_validation_rows"])
    return result


def training_metadata(loop, owner, study_id, run):
    """只从实际运行绑定快照读回三组数与编号，禁止使用实时预览替代历史。"""
    from .persistence.summary_store import COUNTS

    entry = next(row for row in list_snapshots(loop, owner, study_id, summary=True)["items"]
                 if row["dataset_snapshot_id"] == run["dataset_snapshot_id"])
    summary = {key: entry[key] for key in (*COUNTS, "organization_unit", "organization_unit_label", "training_cutoff")}
    return {**{key: value for key, value in entry.items() if key != "status"}, "dataset_summary": summary,
            "dataset_sha256": entry["content_sha256"], "training_status": run["status"]}


def training_view(loop, owner, study_id, evidence=None):
    """保留旧首轮view；失败诊断只在响应中输出，不落库等待状态。"""
    view = loop.view(owner, study_id)
    if view["run_id"]:
        run = loop.studies.read_run(owner, study_id, view["run_id"])
        return {**view, **training_metadata(loop, owner, study_id, run)}
    if view["training_json"].get("status") == "no_new_data":
        previous = next((row for row in loop.store.daily_cycles(owner, study_id, limit=100) if row["run_id"]), None)
        if previous:
            run = loop.studies.read_run(owner, study_id, previous["run_id"])
            return {**view, **training_metadata(loop, owner, study_id, run), "training_status": "no_new_data"}
    evidence = evidence or loop.readiness(owner, study_id)[0]
    return {**view, **{key: value for key, value in evidence.items() if key != "status"},
        "training_status": evidence["status"], "training_json": evidence, "readiness": evidence}


def enqueue_training(loop, owner, study, evidence, dataset, *, initial=False, scheduled_date=None,
                     reject_duplicates=False, expected_generation=None):
    """同一授权事务提交快照、运行、队列和绑定；重放先查运行，失败全回滚。"""
    storage = loop.studies.runtime.datasets.store
    from .persistence.training_scope_store import registered_scope

    study_id = study["study_id"]
    runtime = loop.studies.runtime
    with storage.store.transaction(owner) as tx:
        tx.lock_design(study["design_id"])
        application = loop.store.read(owner, study_id, transaction=tx, lock=True)
        published_overview = (
            study_id in runtime.overview_studies
            or (runtime.overviews is not None and runtime.overviews.refresh and registered_scope(tx, study_id) is not None)
        )
        if published_overview:
            evidence, content = runtime.overviews.training_material(tx, study_id, expected_generation)
        elif expected_generation is not None or registered_scope(tx, study_id):
            raise DesignConflict("Published training is disabled for this study")
        else:
            content = dataset["content_json"]
        _match_scope(loop.scopes.read_in(tx, study_id), content.get("training_scope"))
        run, sealed = None, None
        if initial and application["run_id"]:
            run = loop.studies.read_run(owner, study_id, application["run_id"])
        if scheduled_date is not None:
            cycle = loop.store.daily_training(owner, study_id, scheduled_date, {"status": "preparing"}, transaction=tx)
            if cycle["run_id"]:
                run = loop.studies.read_run(owner, study_id, cycle["run_id"])
        if run is None and content.get("training_scope"):
            key, digest = scope_training_identity(study_id, content, True)
            run = loop.studies.runtime.store.replay(owner, study["design_id"], key, digest, transaction=tx)
        if run is not None and reject_duplicates:
            from .training_submission import TrainingSubmissionConflict, blocked_training_submission

            raise TrainingSubmissionConflict(blocked_training_submission(run, initial=not bool(content.get("training_scope"))))
        if run is None:
            if initial and application["dataset_id"]:
                sealed = storage.read(owner, application["dataset_id"], transaction=tx)
                _, _, prior = frozen_readiness(loop, owner, study_id, sealed["dataset_id"])
                if prior["status"] != "ready":
                    return describe_readiness(loop, owner, study_id, prior, {"content_json": sealed["content_json"]})
            else:
                sealed = storage.save(owner, study["design_id"], content, study_id=study_id, transaction=tx)
            key = "daily-training:" + scheduled_date.isoformat() if scheduled_date else "initial-training"
            run = loop.studies.run(owner, study_id, StudyExecution(dataset_snapshot_id=sealed["dataset_id"],
                operation="train", include_training_diagnostics=True), key, transaction=tx)
            if run["dataset_snapshot_id"] != sealed["dataset_id"]:
                raise DesignConflict("Training run differs from the newly frozen dataset")
        progress = {**evidence, "status": run["status"], "run_id": str(run["run_id"])}
        if initial:
            loop.store.training(owner, study_id, progress, dataset_id=run["dataset_snapshot_id"], run_id=run["run_id"], transaction=tx)
        if scheduled_date is not None:
            loop.store.daily_training(owner, study_id, scheduled_date, progress,
                dataset_id=run["dataset_snapshot_id"], run_id=run["run_id"], transaction=tx)
    metadata = training_metadata(loop, owner, study_id, run)
    return {**evidence, **metadata, "status": run["status"], "run_id": run["run_id"]}


def frozen_readiness(loop, owner, study_id, snapshot_id, *, sealed=None):
    """复用同次受权查询的原件时仍复核身份/SHA；当前范围与资格继续完整校验。"""
    study, version = loop.studies.applied(owner, study_id, for_execution=True)
    if study["context_json"].get("dataset_role") == "independent_test":
        raise ValueError("Independent test studies cannot initiate training")
    if sealed is None:
        sealed = loop.studies.runtime.datasets.store.read(owner, snapshot_id)
    else:
        from .contracts.identifiers import identity_sha256

        if sealed["dataset_id"] != snapshot_id or identity_sha256(sealed["content_json"]) != sealed["content_sha256"]:
            raise DesignConflict("Research dataset checksum or identity differs")
    if sealed["study_id"] != study_id or sealed["design_id"] != study["design_id"]:
        raise DesignConflict("Dataset belongs to a different research study or design version")
    content = sealed["content_json"]
    if content.get("independent_validation"):
        raise ValueError("Independent validation snapshots cannot enter training")
    scope = loop.scopes.read(owner, study_id)
    frozen_scope = content.get("training_scope")
    _match_scope(scope, frozen_scope)
    if frozen_scope:
        if scope["scope_json"]["design_version_id"] != str(study["design_version_id"]):
            raise DesignConflict("Dataset belongs to a different design version")
        validate_partition_originals(content, content.get("independent_test", {}))
    sources = resolve_dataset_sources(loop.studies, owner, study_id, content)
    definition = frozen_scope["definition"] if frozen_scope else version["definition"]["research_plan"]
    prepared = prepare_observations(definition, "train", ObservationTable.model_validate(content["observations"]),
        content["data_kind"], owner.subject, execution_profiles, source_snapshots=sources,
        exploration=content.get("exploration"),
        alignment_evidence=content.get("observation_alignment"), scientific_contexts=content.get("scientific_contexts", ()),
        field_units=content.get("field_units", ()), sampling_observations=content.get("sampling_observations", ()))
    enable_training_diagnostics(prepared.payload)
    evidence = training_readiness(prepared.payload)
    return study, sealed, evidence


def unchanged_snapshot_readiness(loop, owner, study_id, snapshot, run, scope, *, newer):
    """仅对完整不变的人工封存范围复核资格，未知或变化时回退原实时检查。"""
    if (newer or snapshot is None or run is None or snapshot["study_id"] != study_id
            or run["study_id"] != study_id or run["dataset_snapshot_id"] != snapshot["dataset_id"]):
        return None
    content = snapshot["content_json"]
    if not {"source_snapshot_ids", "data_kind", "observations"} <= content.keys():
        return None
    if content.get("source_snapshot_ids") or content.get("independent_test", {}).get("source_snapshot_ids"):
        return None
    from .contracts.identifiers import identity_sha256
    from .observation_alignment import excludes_incomplete
    from .study_loop import now as current_time

    try:
        _match_scope(scope, content.get("training_scope"))
        if scope:
            if "members" not in content["training_scope"]:
                return None
            body = scope["scope_json"]
            _, version, members = validate_members(loop.studies, owner, study_id,
                tuple(UUID(value) for value in body["study_ids"]),
                tuple(UUID(value) for value in body.get("independent_test_study_ids", [])))
            frozen_members = {row["study_id"]: row for row in [
                *content["training_scope"]["members"], *content.get("independent_test", {}).get("members", [])]}
        else:
            study, version = loop.studies.applied(owner, study_id, for_execution=True)
            members, frozen_members = [study], {str(study_id): content}
        yesterday = current_time().astimezone(BUSINESS_ZONE).date() - timedelta(days=1)
        for member in members:
            frozen = frozen_members.get(str(member["study_id"]))
            end = min(yesterday, member["observation_end"])
            if (not frozen or frozen.get("collection_through_date") != end.isoformat()
                    or (scope and frozen.get("context_sha256") != identity_sha256(member["context_json"]))
                    or loop.binding_issue(member, version)):
                return None
            events, blocked, _ = loop.collection_progress(owner, member["study_id"], member["observation_start"], end)
            if any(row["kind"] != "manual" and row["spec"]["rule"].get("use") != "report" for row in events):
                return None
            definition = loop.studies.collection_dataset_definition(owner, member, version["definition"]["research_plan"])
            if blocked and not excludes_incomplete(definition):
                return None
        _, _, evidence = frozen_readiness(loop, owner, study_id, snapshot["dataset_id"], sealed=snapshot)
        return evidence if evidence["status"] == "ready" else None
    except ValueError:
        # 范围、绑定、制品或封存资格变化时，由原实时入口返回其准确状态/错误。
        return None
