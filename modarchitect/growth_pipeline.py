# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 22:18
# @Author  : Codex
# @File    : growth_pipeline.py
"""科研成长路线从准确冻结数据与模型运行只读聚合，不触发训练或评分。"""

from uuid import UUID

from .dataset_partitions import dataset_summary
from .dataset_snapshot_history import snapshot_history
from .independent_validation import validation_view
from .persistence.growth_pipeline_store import GrowthPipelineStore
from .read_context import source_scope


def primary_metric(result: dict | None, independent: dict) -> dict | None:
    """优先独立测试；逐目标标明单位和参考集合，不平均不同指标。"""
    if independent["status"] == "completed":
        values, basis = independent.get("metric_details", []), "independent_validation"
    else:
        values = [row for node in (result or {}).get("training_diagnostics", {}).values() for row in node.get("holdout_metrics", [])]
        basis = "dev_validation"
        if not values:
            values = (result or {}).get("metrics", [])
    for row in values:
        if row.get("status") == "evaluated":
            code = "mae" if row.get("mae") is not None else "r2"
            if row.get(code) is not None:
                return {"code": code, "value": row[code], "target": row["target"], "unit": row["unit"],
                        "basis": basis, "rows": row["rows"], "reference_sha256": row.get("paired_reference_sha256")}
    return None


def metric_delta(current: dict | None, previous: dict | None) -> float | None:
    """只有同口径、同目标/单位、同参考集合才比较，零分母或缺证据返回空。"""
    if not current or not previous or previous["value"] == 0 or not current.get("reference_sha256"):
        return None
    keys = ("code", "target", "unit", "basis", "reference_sha256")
    if any(current[key] != previous[key] for key in keys):
        return None
    return (current["value"] - previous["value"]) / abs(previous["value"]) * 100


def training_summaries(runtime, owner, run: dict, dataset: dict, definition: dict, *, summary_view=False) -> dict:
    """dashboard 与方案聚合共享冻结行数及独立结果，不读实时训练行。"""
    summary = dataset_summary(dataset, definition)
    independent = validation_view(runtime, owner, run, dataset, summary=summary_view)
    members = dataset.get("training_scope", {}).get("members", [])
    names = [(row.get("business_context") or {}).get("name", row["study_id"]) for row in members]
    if not names and dataset.get("business_context"):
        names = [dataset["business_context"]["name"]]
    training = {"run_id": run["run_id"], "training_rows": summary["training_rows"],
                **({"exploration": dataset["exploration"]["profile"]} if dataset.get("exploration") else {}),
                "dev_validation_rows": summary["dev_validation_rows"], "training_fields": names,
                "validation_basis": dataset.get("training_scope", {}).get("validation_basis", "temporal_holdout_only")}
    return {"dataset_summary": summary, "training_summary": training, "independent_validation": independent}


def _published_readiness(runtime, owner, study_id: UUID, scope: dict | None) -> dict:
    """只认本次授权的同一采用和版本，未发布时保留历史卡片并等待调度。"""
    if not scope:
        return {"status": "not_configured", "message": "请先确认训练地块和清洗范围。"}
    published = runtime.overviews.read(owner, study_id, "readiness") if runtime.overviews else {}
    if (published.get("status") == "current" and published.get("study_id") == study_id
            and published.get("scope_id") == scope["scope_id"]
            and published.get("design_version_id") == scope["scope_json"]["design_version_id"]):
        return published["data"]
    return {"status": "pending_refresh", "message": "当前范围的清洗结果尚未发布，请等待后台刷新。"}


def growth_pipeline(loop, owner, design_id: UUID, *, design_version_id: UUID | None = None,
                    study_id: UUID | None = None, summary_view=False, prepared=None,
                    checks: dict[str, str] | None = None) -> dict:
    """方案、版本和研究过滤均在准确授权内；查询无写入或投递副作用。"""
    runtime = loop.studies.runtime
    runtime.designs.read(owner, design_id)
    if design_version_id:
        version = runtime.designs.version(owner, version_id=design_version_id)
        if version["design_id"] != design_id:
            raise LookupError("Design version was not found")
    if study_id:
        study, _ = loop.studies.applied(owner, study_id)
        if study["design_id"] != design_id or (design_version_id and study["design_version_id"] != design_version_id):
            raise LookupError("Research study was not found")
    store = GrowthPipelineStore(runtime.designs.store)
    snapshots, training = store.records(owner, design_id, summary=summary_view)
    history = [] if prepared is not None else snapshot_history(runtime.designs.store, owner, design_id, version_id=design_version_id,
        study_id=study_id, records=(snapshots, training))
    codes = {row["dataset_id"]: "D%02d" % (index + 1) for index, row in enumerate(snapshots)}
    successful = [row for row in training if row["status"] == "succeeded"]
    versions = {row["run_id"]: "V%s" % (index + 1) for index, row in enumerate(successful)}
    by_snapshot = {row["dataset_id"]: row for row in snapshots}
    requested = {item["latest_run_id"]: item for item in history[-4:]
                 if item["latest_run_status"] == "succeeded"} if checks is not None else {}

    def frozen_snapshot(identity):
        """复用本次历史查询已校验的原件或投影，避免卡片再次读取同一快照。"""
        row = by_snapshot.get(identity)
        if row is None or (summary_view and row["content_json"].get("training_scope", {}).get("exploration")
                           and "exploration" not in row["content_json"]):
            by_snapshot[identity] = runtime.datasets.store.read(owner, identity)
        return by_snapshot[identity]

    def checked_training(run_id):
        """卡片和历史共用受权投影、冻结分区校验及已物化的来源标识。"""
        run = store.run_summary(owner, run_id) if summary_view else runtime.store.read(owner, run_id)
        frozen = frozen_snapshot(run["dataset_snapshot_id"])
        member_id = run["study_id"]
        if frozen["study_id"] != member_id:
            raise LookupError("Training run and frozen dataset do not match")
        content = frozen["content_json"]
        if content.get("training_scope"):
            from .training_scope import resolve_dataset_sources

            with source_scope(content["training_scope"], remember=True):
                resolve_dataset_sources(loop.studies, owner, member_id, content)
        item = requested.pop(run_id, None)
        if (item and run["status"] == "succeeded" and run["kind"] == "train" and run["result_sha256"]
                and all(run[key] == item[key] for key in ("study_id", "design_id", "design_version_id", "dataset_snapshot_id"))):
            base = f"research/studies/{member_id}/"
            checks[base + f"datasets/{run['dataset_snapshot_id']}"] = frozen["content_sha256"]
            checks[base + f"runs/{run_id}"] = run["result_sha256"]
        return run, content

    def selected(row):
        """序号分配后过滤，不使同一快照在不同入口拥有不同编号。"""
        return (study_id is None or row["study_id"] == study_id) and (design_version_id is None or row["design_version_id"] == design_version_id)

    snapshots = [row for row in snapshots if selected(row)]
    training = [row for row in training if selected(row)]
    if prepared is not None:
        from .dataset_snapshots import matches_training_scope

        if not study_id or not summary_view:
            raise ValueError("Prepared overview requires an exact study and summary view")
        scope = loop.scopes.read(owner, study_id)
        snapshots = [row for row in snapshots if matches_training_scope(scope, row["content_json"].get("training_scope"))]
        eligible = {row["dataset_id"] for row in snapshots}
        training = [row for row in training if row["dataset_snapshot_id"] in eligible]
    latest = training[-1] if training else None
    snapshot = snapshots[-1] if snapshots else None
    empty_independent = {"status": "not_configured", "independent_test_rows": 0, "independent_fields": [], "metrics": None,
                         "recommendation": "未指定独立验证地块，当前仅包含训练与时间留出验证。"}
    result = {"summary": {"version_stage": "none", "snapshot_code": None, "snapshot_status": "none", "training_rows": 0,
                          "dev_validation_rows": 0, "independent_test_rows": 0, "iteration_count": len([row for row in training if row["status"] == "succeeded"]),
                          "primary_metric": None, "delta_vs_previous": None},
              "dataset_card": {"dataset_id": None, "snapshot_code": None, "status": "none", "frozen_at": None,
                               "total_rows": 0, "training_rows": 0, "dev_validation_rows": 0, "independent_test_rows": 0,
                               "unmatched_count": 0, "organization_unit": None, "organization_unit_label": None,
                               "has_newer_observations": False, "recommendation": "完成合规采集后冻结数据集。"},
              "training_card": {"run_id": None, "dataset_snapshot_code": None, "run_status": None, "model_id": None,
                                "model_version_code": None, "model_stage": None, "training_rows": 0, "dev_validation_rows": 0,
                                "training_fields": [], "validation_basis": "temporal_holdout_only", "can_start_training": False,
                                "recommendation": "先选择训练地块并检查资料。"},
              "independent_validation_card": empty_independent, "dataset_snapshots": history}
    if snapshot:
        frozen = frozen_snapshot(snapshot["dataset_id"])
        content = frozen["content_json"]
        _, version = loop.studies.applied(owner, frozen["study_id"])
        definition = content.get("training_scope", {}).get("definition", version["definition"]["research_plan"])
        summary = dataset_summary(content, definition)
        member_ids = [UUID(row["study_id"]) for row in content.get("training_scope", {}).get("members", [])]
        member_ids += [UUID(row["study_id"]) for row in content.get("independent_test", {}).get("members", [])]
        newer = store.has_newer_observations(owner, member_ids or [frozen["study_id"]], frozen["created_at"])
        result["dataset_card"] = {**summary, "dataset_id": frozen["dataset_id"], "snapshot_code": codes[frozen["dataset_id"]],
                                  "status": "frozen", "frozen_at": frozen["created_at"], "has_newer_observations": newer,
                                  "recommendation": "有新观测，可检查并冻结新快照；历史统计保持原样。" if newer else "数据已冻结，可用于准确范围的训练。"}
        result["summary"].update(snapshot_code=codes[frozen["dataset_id"]], snapshot_status="frozen", **{
            key: summary[key] for key in ("training_rows", "dev_validation_rows", "independent_test_rows")})
    if latest and latest["dataset_snapshot_id"] is None:
        # v0.5.28工作区运行可能只有封存运行输入，没有研究实施快照；不可拿实时数据补号。
        run = store.run_summary(owner, latest["run_id"]) if summary_view else runtime.store.read(owner, latest["run_id"])
        result["training_card"].update(run_id=run["run_id"], run_status=run["status"], model_id=latest["model_id"],
            model_version_code=versions.get(run["run_id"]), model_stage="candidate" if run["status"] == "succeeded" else None,
            training_rows=None, dev_validation_rows=None,
            recommendation="历史运行未绑定研究数据集快照，数量未知；可从原运行接口查看准确成果。")
        result["summary"].update(version_stage=result["training_card"]["model_stage"] or "none",
                                  primary_metric=primary_metric(run["result_json"], empty_independent))
    elif latest:
        run, content = checked_training(latest["run_id"])
        _, version = loop.studies.applied(owner, latest["study_id"])
        definition = content.get("training_scope", {}).get("definition", version["definition"]["research_plan"])
        details = training_summaries(runtime, owner, run, content, definition, summary_view=summary_view)
        independent = details["independent_validation"]
        metric = primary_metric(run["result_json"], independent)
        previous = next((row for row in reversed(training[:-1]) if row["status"] == "succeeded"), None)
        old_metric = None
        if previous:
            prior, prior_content = checked_training(previous["run_id"])
            old_metric = primary_metric(prior["result_json"], validation_view(runtime, owner, prior, prior_content, summary=summary_view))
        result["training_card"].update(**details["training_summary"], dataset_snapshot_code=codes.get(run["dataset_snapshot_id"]),
            run_status=run["status"], model_id=latest["model_id"], model_version_code=versions.get(run["run_id"]),
            model_stage="candidate" if run["status"] == "succeeded" else None,
            recommendation="独立测试地块不能用于拟合或调参；新训练使用新的冻结输入。")
        result["independent_validation_card"] = {**independent, "independent_fields": independent["fields"]}
        result["summary"].update(version_stage=result["training_card"]["model_stage"] or "none",
                                  primary_metric=metric, delta_vs_previous=metric_delta(metric, old_metric))
    for run_id in tuple(requested):
        try:
            checked_training(run_id)
        except (LookupError, ValueError):
            # 无法确认的历史仍交由调用方逐项回读，按原规则处理撤权和冲突。
            continue
    anchor_id = study_id or (latest["study_id"] if latest else None) or (snapshot["study_id"] if snapshot else None)
    if anchor_id:
        from .cleaning import uses_cleaning_pipeline
        from .dataset_snapshots import unchanged_snapshot_readiness

        if prepared is None:
            if anchor_id in runtime.overview_studies:
                from .persistence.base import DesignConflict

                raise DesignConflict("Use the published overview for this study")
            scope = loop.scopes.read(owner, anchor_id)
            plan = (scope["scope_json"]["definition"] if scope else
                    loop.studies.applied(owner, anchor_id)[1]["definition"]["research_plan"])
            if uses_cleaning_pipeline(plan):
                evidence = _published_readiness(runtime, owner, anchor_id, scope)
                preview = evidence.get("dataset_summary") if evidence["status"] == "ready" else None
            else:
                if summary_view and snapshot and snapshot["content_json"].get("training_scope", {}).get("exploration"):
                    qualification_snapshot = frozen_snapshot(snapshot["dataset_id"])
                else:
                    qualification_snapshot = runtime.datasets.store.read(owner, snapshot["dataset_id"]) if summary_view and snapshot else snapshot
                evidence = unchanged_snapshot_readiness(loop, owner, anchor_id, qualification_snapshot, latest, scope,
                    newer=result["dataset_card"]["has_newer_observations"])
                evidence, preview = (evidence, None) if evidence is not None else loop.readiness(owner, anchor_id)
        else:
            evidence, preview = prepared
        result["training_card"]["can_start_training"] = evidence["status"] == "ready"
        result["training_card"]["recommendation"] = (
            "当前范围资料已就绪，发起训练将一体化冻结并绑定运行；历史快照仅供回查。"
            if evidence["status"] == "ready" else evidence["message"])
        if scope and scope["scope_json"].get("exploration"):
            result["training_card"]["exploration"] = scope["scope_json"]["exploration"]
            result["training_card"]["recommendation"] = "仅供阶段测产探索与封存地块验证，不用于未来预测。" + result["training_card"]["recommendation"]
        if not latest and scope and scope["scope_json"].get("independent_test_study_ids"):
            result["independent_validation_card"].update(status="pending", recommendation="已选择独立测试地块，等待冻结资料与成功训练。")
        if not snapshot and preview:
            summary = evidence["dataset_summary"]
            result["dataset_card"].update(**summary, status="draft_preview", recommendation="当前为只读预览，尚未冻结。")
            result["summary"].update(snapshot_status="draft_preview", **{key: summary[key] for key in ("training_rows", "dev_validation_rows", "independent_test_rows")})
    return {**result, **({"view": "summary"} if summary_view else {})}
