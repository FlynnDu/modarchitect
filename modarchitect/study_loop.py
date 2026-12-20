# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:20
# @Author  : Codex
# @File    : study_loop.py
"""研究采集日历到首轮训练的编排，不复制录入、取数或数值算法。"""

from datetime import date, timedelta
from uuid import UUID

from .collection_archives import requires_unique_sample_per_date, sample_identity_mode
from .collection_coverage import planned_model_coverage, require_activatable_coverage
from .observation_alignment import default_alignment_settings, excludes_incomplete
from .collection_tasks import BUSINESS_ZONE, CollectionTaskRequest, ResearchCollectionTasks, _freeze_rules
from .collection_schedule import planned_growth_stage
from .collection_groups import collection_group_id, sampling_occurrence
from .contracts.identifiers import identity_sha256
from .input_sources.contracts import AcquisitionWindow
from .persistence.design_store import DesignConflict
from .persistence.study_loop_store import StudyLoopStore
from .runtime.contracts import ObservationTable
from .runtime.preparation import ExecutionRejected, prepare_observations
from .runtime.service import execution_profiles
from .runtime.store import now
from .runtime.training_readiness import training_readiness
from .study_calendar import RULE_VIEW_ONLY_KEYS, ActivateCollection, StageConfirmation, automatic_rules, expand_calendar, rule_dates
from .contracts.research.business_context import has_collection_scope


def _present_manual_rules(rules: list[dict]) -> list[dict]:
    """为前端与业务端透出破坏性样本约束及固定计划日期，不改变冻结规则身份。"""
    presented = []
    for rule in rules:
        base = {key: value for key, value in rule.items() if key not in RULE_VIEW_ONLY_KEYS}
        dates = [day.isoformat() for day in rule_dates(base)] if base.get("interval_days") else []
        presented.append({**base, "requires_unique_sample_per_date": requires_unique_sample_per_date(base),
                          "sample_identity_mode": sample_identity_mode(base), "planned_dates": dates})
    return presented


class StudyCollectionLoop:
    """只组合已有领域入口，日历状态追随不可变任务和来源回执。"""

    def __init__(self, studies):
        """沿同一数据库、授权及组件配置装配闭环。"""
        self.studies = studies
        self.manual = ResearchCollectionTasks(studies)
        self.store = StudyLoopStore(studies.runtime.designs.store)
        from .persistence.training_scope_store import TrainingScopeStore

        self.scopes = TrainingScopeStore(studies.runtime.designs.store, studies.runtime.overview_studies)

    @staticmethod
    def binding_issue(study: dict, version: dict) -> dict | None:
        """旧错误绑定可查看，执行入口返回同一明确阻断原因。"""
        from .crop_varieties import VarietyStagesUnavailable, require_study_variety

        try:
            require_study_variety(study["context_json"], version["definition"]["research_plan"].get("crop_code"))
        except (ValueError, VarietyStagesUnavailable) as exc:
            return {"status": "waiting_binding", "reason": str(exc),
                    "message": "实施作物与品种尚未通过校验，不能采集或训练。请修正实际品种后重新实施；历史记录保留。"}
        return None

    def requirements(self, owner, study_id: UUID) -> dict:
        """返回实际绑定所需的准确规则、已选对象和点位。"""
        study, version = self.studies.applied(owner, study_id)
        definition = version["definition"]["research_plan"]
        if any(row["source"] not in {"manual", "third_party"} for row in definition["collection_requirements"]):
            raise ValueError("This collection channel has no executable task adapter")
        if not has_collection_scope(study["context_json"]):
            raise ValueError("Collection application requires an authorized business study")
        plan = self.manual.store.plan(owner, study_id)
        try:
            applied = self.store.read(owner, study_id)["settings_json"]
        except LookupError:
            applied = None
        if applied is not None:
            return {"study_id": study_id, **self.binding_context(study), "field_assignments": (study["context_json"].get("application_origin") or {}).get("field_assignments"), "manual_rules": _present_manual_rules(plan["rules"]) if plan else [],
                    "automatic_rules": applied["automatic_rules"], "objects": study["context_json"]["objects"],
                    "sampling_points": study["context_json"].get("sampling_points", []),
                    "growth_stage_templates": applied["growth_stage_templates"]}
        return self.rules_for(study, definition, plan)

    def rules_for(self, study: dict, definition: dict, plan: dict | None = None) -> dict:
        """未落库的实施预检与实际实例沿同一目录、尺度和阶段合同生成规则。"""
        if any(row["source"] not in {"manual", "third_party"} for row in definition["collection_requirements"]):
            raise ValueError("This collection channel has no executable task adapter")
        rules = (plan["rules"] if plan else _freeze_rules(self.manual.catalog, study, definition)) if any(
            row["source"] == "manual" for row in definition["collection_requirements"]) else []
        automatic = automatic_rules(self.manual.catalog, study, definition)
        stage_templates = {}
        if any(rule.get("growth_stages") for rule in rules):
            from .crop_growth_stages import read_crop_growth_stages

            crop = definition["crop_code"]
            snapshot = study["context_json"].get("variety_stage_schedule")
            catalog = snapshot["stage_catalog"] if snapshot else read_crop_growth_stages(crop).model_dump(mode="json")
            if catalog["status"] != "approved" or any(rule["growth_stages"]["template_sha256"] != catalog["template_sha256"]
                    for rule in rules if rule.get("growth_stages")):
                raise ValueError("Collection stages require the approved exact crop stage template")
            stage_templates[crop] = catalog
        return {"study_id": study.get("study_id"), **self.binding_context(study), "field_assignments": (study["context_json"].get("application_origin") or {}).get("field_assignments"), "manual_rules": _present_manual_rules(rules), "automatic_rules": automatic,
                "objects": study["context_json"]["objects"], "sampling_points": study["context_json"].get("sampling_points", []),
                "growth_stage_templates": stage_templates}

    @staticmethod
    def binding_context(study: dict) -> dict:
        """绑定表单读取同一已封存的品种、逐项位置与基础信息。"""
        context = study["context_json"]
        return {key: context[key] for key in ("collection_locations", "crop_variety_no", "business_binding", "business_context", "variety_stage_schedule") if key in context}

    def activate(self, owner, study_id: UUID, body: ActivateCollection) -> dict:
        """先完整核对所有绑定，原子保存日历后再恢复式下达可执行任务。"""
        study, version = self.studies.applied(owner, study_id, for_execution=True)
        from .contracts.research.collection_application import validate_dataset_role_training

        validate_dataset_role_training(study["context_json"], body)
        digest = identity_sha256(body.model_dump(mode="json", exclude={"daily_training_time"} if body.daily_training_time is None else set()))
        try:
            previous = self.store.read(owner, study_id)
        except LookupError:
            previous = None
        if previous is not None:
            if previous["request_sha256"] != digest:
                raise DesignConflict("Applied collection settings are immutable")
            self.store.request_initial_dispatch(owner, study_id)
            self.store.manual_dispatch.request(owner, study_id)
            return self.view(owner, study_id)
        if body.auto_train and version["definition"]["research_plan"]["purpose"] != "train":
            raise ValueError("Automatic initial training requires a training research plan")
        required = self.requirements(owner, study_id)
        origin = study["context_json"].get("application_origin")
        if origin is not None and origin.get("field_assignments"):
            from .contracts.research.application_access import require_assigned_collection

            for binding in body.bindings:
                require_assigned_collection(origin["field_assignments"], binding.field_ref, binding.variety_no, collector_ref=binding.collector_ref)
        definition = version["definition"]["research_plan"]
        occurrences = expand_calendar(study, required["manual_rules"], required["automatic_rules"], body, definition=definition)
        coverage = planned_model_coverage(definition, study["context_json"], occurrences)
        require_activatable_coverage(definition, coverage)
        with self.store.store.transaction(owner) as tx:
            if required["manual_rules"]:
                stored_rules = [{key: value for key, value in rule.items() if key not in RULE_VIEW_ONLY_KEYS}
                                for rule in required["manual_rules"]]
                self.manual.store.save_plan(owner, study, stored_rules, transaction=tx)
            self.store.activate(owner, study, digest, {**body.model_dump(mode="json"), **default_alignment_settings(coverage),
                                                     **({"collection_timing": version["definition"]["research_plan"]["collection_timing"]} if version["definition"]["research_plan"].get("collection_timing") else {}),
                                                     "occurrence_count": len(occurrences),
                                                     "automatic_rules": required["automatic_rules"],
                                                     "growth_stage_templates": required["growth_stage_templates"]}, occurrences, transaction=tx)
        return self.view(owner, study_id)

    def materialize(self, owner, study_id: UUID, *, limit=500) -> int:
        """按封存品种日程下达；旧无时长依据的阶段安排仍等待原实测证据。"""
        study, version = self.studies.applied(owner, study_id, for_execution=True)
        count = 0
        cursor = None
        offset = 0
        use_pushdown = isinstance(self.store, StudyLoopStore)
        while count < limit:
            page_size = min(500, max(20, limit - count))
            if use_pushdown:
                rows = self.store.pending_manual_events(
                    owner, study_id, study["observation_start"], study["observation_end"],
                    after=cursor, limit=page_size,
                )
            else:
                rows = self.store.list_events(
                    owner, study_id, study["observation_start"], study["observation_end"],
                    offset=offset, limit=500, kind="manual",
                )
            if not rows:
                break
            cursor = (rows[-1]["business_date"], rows[-1]["event_id"])
            if use_pushdown:
                ready = [row for row in rows if not (row["status"] == "awaiting_stage" and row["stage_json"] is None
                    and planned_growth_stage(study["context_json"], row["spec"]["rule"], row["business_date"]) is None)]
                for index in range(0, min(len(ready), limit - count), 20):
                    chunk = ready[index:index + min(20, limit - count)]
                    self.manual.issue_events(owner, study_id, chunk, study_version=(study, version))
                    count += len(chunk)
                if count >= limit:
                    return count
                if len(rows) < page_size:
                    break
                continue
            for row in rows:
                if row.get("task_id") is not None or row["status"] == "not_applicable":
                    continue
                if (row["status"] == "awaiting_stage" and row["stage_json"] is None
                        and planned_growth_stage(study["context_json"], row["spec"]["rule"], row["business_date"]) is None):
                    continue
                request = {**row["spec"]["request"]}
                if row["stage_json"]:
                    request["growth_stage"] = row["stage_json"]
                task = self.manual.issue(owner, study_id, CollectionTaskRequest.model_validate(request))
                self.store.link(owner, study_id, row["event_id"], task_id=task["task_id"], status="issued")
                count += 1
                if count >= limit:
                    return count
            if len(rows) < 500:
                break
            offset += 500
        return count

    def confirm_stage(self, owner, study_id: UUID, event_id: UUID, body: StageConfirmation) -> dict:
        """同地块同日使用一致的实测物候，不允许预测未来阶段或覆盖证据。"""
        self.studies.applied(owner, study_id, for_execution=True)
        event = self.store.event(owner, study_id, event_id)
        if event["kind"] != "manual" or not event["spec"]["rule"].get("growth_stages"):
            raise ValueError("This calendar event does not require an observed growth stage")
        if event["business_date"] > now().astimezone(BUSINESS_ZONE).date():
            raise ValueError("Future growth stages cannot be confirmed as observations")
        obj = event["spec"]["request"]
        study, _ = self.studies.applied(owner, study_id)
        crop = next(row["object"]["crop_code"] for row in study["context_json"]["objects"] if row["object"]["field_ref"] == obj["field_ref"])
        catalog = self.store.read(owner, study_id)["settings_json"]["growth_stage_templates"][crop]
        selected = event["spec"]["rule"]["growth_stages"]
        if catalog["status"] != "approved" or catalog["template_sha256"] != selected["template_sha256"] or body.code not in {stage["code"] for stage in catalog["items"]}:
            raise ValueError("Observed growth stage does not match the approved frozen crop template")
        stage = body.model_dump(mode="json")
        self.store.confirm_stages(owner, study_id, obj["field_ref"], event["business_date"], stage)
        return self.event_view(owner, self.store.event(owner, study_id, event_id))

    @staticmethod
    def _assemble_event_view(row: dict, task_entry: tuple[dict, dict | None] | None = None, acquisition: dict | None = None) -> dict:
        """统一单条与批量事件的投影结构，保证字段口径完全一致。"""
        spec = row["spec"]
        result = {key: row[key] for key in ("event_id", "study_id", "kind", "business_date", "scheduled_at", "status", "stage_json")}
        result["calendar_date"] = row["scheduled_at"].astimezone(BUSINESS_ZONE).date()
        if spec.get("collection_window"):
            result["collection_window"] = spec["collection_window"]
        if row.get("superseded_by"):
            result["superseded_by"] = row["superseded_by"]
        result.update(rule=spec["rule"], object=spec.get("object"), collector_ref=spec.get("collector_ref"))
        if spec.get("business_context"):
            result.update(business_context=spec["business_context"], geometry=spec["geometry"])
        if row["kind"] == "manual":
            result.update(spec["request"])
            if task_entry is not None:
                task_row, receipt = task_entry
                scope = task_row["scope"]
                result.update(
                    task_id=row["task_id"],
                    status="completed" if receipt is not None else "pending",
                    submission=receipt,
                    object=scope["object"],
                    planned_growth_stage=scope.get("planned_growth_stage"),
                )
            result["collection_group_id"] = collection_group_id(row)
            result["calendar_group_id"] = sampling_occurrence(row)
        elif acquisition is not None:
            result.update(acquisition=acquisition, status="completed" if acquisition["status"] == "succeeded" else acquisition["status"])
        return result

    def event_view(self, owner, row: dict) -> dict:
        """任务完成和自动取数状态直接读取原回执，不维护第二份完成标记。"""
        if row["kind"] == "manual":
            task_entry = None
            if row["task_id"]:
                task = self.manual.detail(owner, row["study_id"], row["task_id"])
                task_entry = ({"scope": {"object": task["object"], "planned_growth_stage": task.get("planned_growth_stage")}}, task["submission"])
            return self._assemble_event_view(row, task_entry=task_entry)
        acquisition = None
        if row.get("effective_acquisition_id") or row["acquisition_id"]:
            acquisition_id = row.get("effective_acquisition_id") or row["acquisition_id"]
            acquisition = self.studies.runtime.sources.read(owner, acquisition_id, study_id=row["study_id"])
        return self._assemble_event_view(row, acquisition=acquisition)

    def event_views(self, owner, study_id: UUID, rows: list[dict]) -> list[dict]:
        """批量加载当页事件的原回执与自动取数状态，消除逐项数据库往返。"""
        if not rows:
            return []
        rules_by_code, tasks_by_id, acquisitions_by_id = self.store.hydrate_events(owner, study_id, rows)
        result = []
        for row in rows:
            if row["kind"] == "manual":
                task_entry = None
                if row["task_id"]:
                    task_entry = tasks_by_id.get(row["task_id"])
                    if task_entry is None:
                        raise LookupError("Collection task was not found")
                    if task_entry[0]["rule_code"] not in rules_by_code:
                        raise LookupError("Collection rule was not found")
                result.append(self._assemble_event_view(row, task_entry=task_entry))
            else:
                acquisition = None
                acquisition_id = row.get("effective_acquisition_id") or row["acquisition_id"]
                if acquisition_id:
                    acquisition = acquisitions_by_id.get(acquisition_id)
                    if acquisition is None:
                        raise LookupError("Input acquisition was not found")
                result.append(self._assemble_event_view(row, acquisition=acquisition))
        return result

    def calendar(self, owner, study_id: UUID, start: date, end: date, *, offset=0, limit=100, kind=None) -> dict:
        """最多一个季度的稳定分页日历，返回下一页偏移而不隐式截断。"""
        study, _ = self.studies.applied(owner, study_id)
        application = self.store.read(owner, study_id)
        calendar_start = min(study["observation_start"], application["created_at"].astimezone(BUSINESS_ZONE).date())
        calendar_end = max(study["observation_end"] + timedelta(days=1), application["created_at"].astimezone(BUSINESS_ZONE).date())
        if not calendar_start <= start <= end <= calendar_end or (end - start).days > 92:
            raise ValueError("Calendar range must be inside the study and at most 93 days")
        rows = self.store.calendar_events(owner, study_id, start, end, offset=offset, limit=limit + 1, kind=kind)
        return {"items": self.event_views(owner, study_id, rows[:limit]),
                "next_offset": offset + limit if len(rows) > limit else None}

    def view(self, owner, study_id: UUID, *, include_dispatch=True) -> dict:
        """实施和训练摘要只公开业务身份，不返回内部执行主体。"""
        row = self.store.read(owner, study_id)
        if row["settings_json"].get("daily_training_time"):
            cycles = self.store.daily_cycles(owner, study_id, limit=1)
            if cycles:
                row.update({key: cycles[0][key] for key in ("dataset_id", "run_id", "model_id", "training_json")})
        result = {key: row[key] for key in ("study_id", "status", "settings_json", "dataset_id", "run_id", "model_id", "training_json", "created_at", "updated_at")}
        if include_dispatch and isinstance(self.store, StudyLoopStore):
            result["dispatch"] = self.store.manual_dispatch.progress(owner, [study_id])[study_id]
        return result

    def dashboard(self, owner, study_id: UUID, *, include_results: bool = True) -> dict:
        """读取实际训练事件及原始成员，模型状态保留在原模型接口。"""
        study, version = self.studies.applied(owner, study_id)
        result = {"study_id": study_id, "name": version["definition"]["research_plan"]["name"],
                  "purpose": version["definition"]["research_plan"]["purpose"],
                  "observation_start": study["observation_start"], "observation_end": study["observation_end"]}
        if include_results:
            from .independent_validation import validation_view

            result.update(dataset_summary=None, training_summary=None,
                          independent_validation=validation_view(self.studies.runtime, owner, {}, {}))
        if study["context_json"].get("business_binding"):
            result.update(name=study["context_json"]["business_context"]["name"], business_context=study["context_json"]["business_context"],
                          geometry=study["context_json"]["geometry"], evidence_kind=study["context_json"]["evidence_kind"])
        try:
            application = self.view(owner, study_id)
        except LookupError:
            return {**result, "application": None, "training": {"status": "not_applied", "message": "尚未实施采集计划。"}}
        result["application"] = application
        result["calendar_start"] = min(study["observation_start"], application["created_at"].astimezone(BUSINESS_ZONE).date())
        result["calendar_end"] = max(study["observation_end"] + timedelta(days=1), application["created_at"].astimezone(BUSINESS_ZONE).date())
        scope = self.scopes.read(owner, study_id) if include_results else None
        if scope:
            from .training_scope import validate_members

            validate_members(self.studies, owner, study_id, tuple(UUID(value) for value in scope["scope_json"]["study_ids"]),
                             tuple(UUID(value) for value in scope["scope_json"].get("independent_test_study_ids", [])))
            result["training_scope"] = {"scope_id": scope["scope_id"], "scope_sha256": scope["scope_sha256"],
                                        "study_ids": scope["scope_json"]["study_ids"], "validation_basis": scope["scope_json"]["validation_basis"]}
            if scope["scope_json"].get("exploration"):
                result["training_scope"]["exploration"] = scope["scope_json"]["exploration"]
            if scope["scope_json"].get("independent_test_study_ids"):
                result["training_scope"]["independent_test_study_ids"] = scope["scope_json"]["independent_test_study_ids"]
            recent = self.scopes.latest_run(owner, study_id, scope["scope_id"])
            application = {**application, "run_id": None, "dataset_id": None, "model_id": None,
                           "training_json": {"status": "collecting_data", "scope_id": str(scope["scope_id"]),
                                             "message": "训练范围已采用，等待此范围的资料检查与运行。"}}
            if recent:
                application = {**application, "run_id": recent["run_id"], "dataset_id": recent["dataset_snapshot_id"], "model_id": recent["model_id"],
                               "training_json": {"status": "queued", "scope_id": str(scope["scope_id"])}}
        result["application"] = application
        result["training"] = application["training_json"]
        issue = self.binding_issue(study, version)
        if issue:
            result["binding_issue"] = issue
            if not application["run_id"]:
                result["training"] = issue
        result["daily_training"] = self.store.daily_cycles(owner, study_id)
        if application["run_id"]:
            run = self.studies.read_run(owner, study_id, application["run_id"])
            result["run"] = {key: run[key] for key in ("run_id", "status", "scheduler_id", "created_at", "updated_at", "error")}
            result["training"] = {**result["training"], "status": run["status"]}
            if include_results:
                dataset = self.studies.read_dataset(owner, study_id, application["dataset_id"])
                result["observations"] = dataset["observations"]
                from .growth_pipeline import training_summaries

                definition = dataset.get("training_scope", {}).get("definition", version["definition"]["research_plan"])
                result.update(training_summaries(self.studies.runtime, owner, run, dataset, definition))
            if include_results and run["result_json"]:
                result["results"] = {key: run["result_json"][key] for key in ("outputs", "metrics", "receipts", "training_diagnostics")
                                     if key in run["result_json"]}
            if include_results:
                from .training_report import training_configuration

                result["training_detail"] = {
                    "nodes": training_configuration(self.studies.runtime.store.run_plan(owner, run["run_id"]), run["result_json"]),
                    "dataset": {"dataset_id": application["dataset_id"], "data_kind": dataset["data_kind"],
                                "source_count": len(dataset.get("source_snapshot_ids", [])),
                                "through_date": dataset.get("collection_through_date")},
                    "history": self.scopes.training_history(owner, study_id, scope["scope_id"] if scope else None),
                }
        return result

    def source_data(self, owner, study_id: UUID, event_id: UUID) -> dict:
        """已成功自动采集才提供只读来源记录，不用空值或占位数值填表。"""
        self.studies.applied(owner, study_id)
        event = self.store.event(owner, study_id, event_id)
        if event["kind"] != "automatic":
            raise ValueError("This event is not an automatic source collection")
        state = self.event_view(owner, event)
        acquisition = state.get("acquisition")
        if not acquisition or acquisition["status"] != "succeeded":
            return {"event_id": event_id, "status": state["status"], "forms": []}
        snapshots = self.studies.runtime.sources.resolve(owner, tuple(UUID(value) for value in acquisition["snapshot_ids"]), study_id=study_id)
        from .input_sources.contracts import source_table

        return {"event_id": event_id, "status": "completed", "forms": [
            {"snapshot_id": row["snapshot_id"], "binding": row["snapshot"]["binding"],
             "observations": source_table(row["snapshot"], {str(event["business_date"])}),
             "static_record": row["snapshot"].get("static_record"),
             "reference_windows": row["snapshot"]["request"].get("reference_windows", []),
             "acquired_at": row["snapshot"]["acquired_at"], "quality": row["snapshot"]["quality"]} for row in snapshots]}

    def acquire_event(self, owner, study_id: UUID, event: dict, key: str) -> dict:
        """首取与明确重试共用冻结对象、需求和日期，不接受客户端改来源。"""
        if event["status"] == "superseded":
            raise ValueError("This legacy collection event has been superseded")
        rule = event["spec"]["rule"]
        windows = (rule.get("execution_windows") or [{"start_date": rule["window_start"], "end_date": rule["window_end"]}]
                   ) if rule.get("acquisition_mode") == "static_reference_v2" else ()
        body = AcquisitionWindow(object=event["spec"]["object"], start_date=event["business_date"], end_date=event["business_date"],
                                 requirements=tuple(rule["requirements"]), reference_windows=windows)
        return self.studies.acquire(owner, study_id, body, key)

    def enqueue_due(self, owner, study: dict, through) -> bool:
        """首次补投和定时采集共用到期选择、原来源队列与幂等身份。"""
        study_id = study["study_id"]
        instant = min(through, now())
        if isinstance(self.store, StudyLoopStore):
            pending = self.store.due_automatic_events(
                owner, study_id, study["observation_start"], study["observation_end"], instant, limit=51,
            )
        else:
            events = self.store.list_events(
                owner, study_id, study["observation_start"], study["observation_end"],
                offset=0, limit=20001, kind="automatic",
            )
            pending = [
                event for event in events
                if event["scheduled_at"] <= instant and event["acquisition_id"] is None and event.get("status") != "superseded"
            ]
        for event in pending[:50]:
            acquisition = self.acquire_event(owner, study_id, event, "calendar:" + str(event["event_id"]))
            self.store.link(owner, study_id, event["event_id"], acquisition_id=UUID(acquisition["acquisition_id"]), status="queued")
        return len(pending) > 50

    def dispatch_initial(self) -> dict:
        """消费持久实施请求，只下达原截止时刻前的自动项，不触发训练或失败重试。"""
        from .business import BusinessUnavailable
        from .persistence.collection_catalog_store import CollectionCatalogUnavailable

        entry = self.store.claim_initial_dispatch()
        if entry is None:
            return {"advanced": False}
        owner, study_id, cutoff, lease = entry
        try:
            row = self.store.read(owner, study_id)
            more = False
            if row["status"] == "active":
                study, version = self.studies.applied(owner, study_id, for_execution=True)
                issue = self.binding_issue(study, version)
                if issue:
                    raise ValueError(issue["reason"])
                more = self.enqueue_due(owner, study, cutoff)
        except (ValueError, LookupError, BusinessUnavailable, CollectionCatalogUnavailable):
            self.store.finish_initial_dispatch(owner, study_id, lease, done=False, blocked=True)
            return {"advanced": False, "study_id": str(study_id), "status": "blocked"}
        self.store.finish_initial_dispatch(owner, study_id, lease, done=not more)
        return {"advanced": True, "study_id": str(study_id), "has_pending_work": more}

    def dispatch_manual(self) -> dict:
        """独立消费手工待下发信号，每次仅推进有界批次，不等待自动来源环境。"""
        from sqlalchemy.exc import OperationalError
        from .contracts.enterprise.identity import EnterpriseAccessError
        from .business import BusinessUnavailable

        entry = self.store.manual_dispatch.claim()
        if entry is None:
            return {"advanced": False}
        owner, study_id, lease = entry
        try:
            application = self.store.read(owner, study_id)
            if application["status"] != "active":
                self.store.manual_dispatch.finish(owner, study_id, lease)
                return {"advanced": False, "study_id": str(study_id), "status": "inactive"}
            issued = self.materialize(owner, study_id, limit=20)
        except (ValueError, LookupError, EnterpriseAccessError, BusinessUnavailable, OperationalError):
            self.store.manual_dispatch.finish(owner, study_id, lease, failed=True)
            return {"advanced": False, "study_id": str(study_id), "status": "failed"}
        self.store.manual_dispatch.finish(owner, study_id, lease, more=issued == 20)
        return {"advanced": True, "study_id": str(study_id), "issued_count": issued, "has_pending_work": issued == 20}

    def retry_source(self, owner, study_id: UUID, event_id: UUID, previous_id: UUID) -> dict:
        """只重试已明确失败或取消的尝试；结果未知必须先对账，历史不覆盖。"""
        self.studies.applied(owner, study_id)
        event = self.store.event(owner, study_id, event_id)
        if event["kind"] != "automatic" or event["scheduled_at"] > now():
            raise ValueError("Only due automatic collection events can be retried")
        prior = self.store.retry_for(owner, study_id, event_id, previous_id)
        if prior is not None:
            return {"event_id": event_id, "previous_acquisition_id": previous_id,
                    "acquisition": self.studies.runtime.sources.read(owner, prior["acquisition_id"], study_id=study_id)}
        if (event.get("effective_acquisition_id") or event["acquisition_id"]) != previous_id:
            raise DesignConflict("Source retry predecessor is no longer current")
        previous = self.studies.runtime.sources.read(owner, previous_id, study_id=study_id)
        if previous["status"] not in {"failed", "cancelled"}:
            raise DesignConflict("Only a confirmed failed or cancelled acquisition can be retried; reconcile unknown results first")
        key = "calendar-retry:" + identity_sha256([str(event_id), str(previous_id)])
        acquisition = self.acquire_event(owner, study_id, event, key)
        self.store.append_retry(owner, study_id, event_id, previous_id, UUID(acquisition["acquisition_id"]))
        return {"event_id": event_id, "previous_acquisition_id": previous_id, "acquisition": acquisition}

    def advance(self, owner, study_id: UUID, *, through=None, train=True, scheduled=False, collect=True, recover=False) -> dict:
        """按真实调度时刻推进到期自动项，并恢复已完成首轮运行的模型保存。"""
        row = self.store.read(owner, study_id)
        if row["status"] != "active":
            return self.view(owner, study_id)
        study, version = self.studies.applied(owner, study_id)
        issue = self.binding_issue(study, version)
        if issue:
            self.store.training(owner, study_id, issue)
            self.store.ticked(owner, study_id)
            return self.view(owner, study_id)
        issued = self.materialize(owner, study_id)
        instant = min(through or now(), now())
        can_collect = collect or (recover and bool(row["settings_json"].get("collection_timing")))
        more = self.enqueue_due(owner, study, instant) if scheduled and can_collect else False
        retries = []
        if scheduled and collect and row["settings_json"].get("collection_timing"):
            retries = self.store.retry_candidates(owner, study_id, instant)
            for retry in retries:
                self.retry_source(owner, study_id, retry["event_id"], retry["previous_id"])
        if train and row["settings_json"]["auto_train"]:
            if row["settings_json"].get("daily_training_time"):
                if scheduled:
                    from .daily_training import advance_daily_training

                    advance_daily_training(self, owner, study_id, instant)
            elif study_id in self.studies.runtime.overview_studies:
                current = self.studies.runtime.overviews.training_summary(owner, study_id)
                if current.get("data", {}).get("status") == "ready":
                    self.start_training(owner, study_id, expected_generation=current["generation"])
            else:
                self.start_training(owner, study_id)
        self.store.ticked(owner, study_id)
        return {**self.view(owner, study_id), "has_pending_work": more or len(retries) == 50 or issued == 500}

    def collection_progress(self, owner, study_id: UUID, start: date, end: date) -> tuple[list, list, list]:
        """就绪与失败诊断共享必需任务状态及真实来源判定，不把报告项当训练阻断。"""
        rows = self.store.progress(owner, study_id, start, end) if start <= end else []
        blocked, sources = [], []
        for event in rows:
            if event["spec"]["rule"].get("use") == "report":
                continue
            state = ("completed" if event["submission_id"] or event["source_status"] == "succeeded" else
                     event["source_status"] or event["status"])
            if state not in {"completed", "not_applicable", "superseded"}:
                blocked.append({"event_id": str(event["event_id"]), "status": state, "business_date": event["business_date"].isoformat()})
            if event["source_status"] == "succeeded":
                sources.extend(event["snapshot_ids"])
        return rows, blocked, sources

    def readiness(self, owner, study_id: UUID, *, through_date: date | None = None, _member_only: bool = False,
                  _growth_sources: list[dict] | None = None) -> tuple[dict, dict | None]:
        """只读检查统一输出三组数和门槛，内部成员构表不提前施加联合训练门槛。"""
        evidence, dataset = self._readiness(owner, study_id, through_date=through_date, _member_only=_member_only,
                                            _growth_sources=_growth_sources)
        if _member_only:
            return evidence, dataset
        from .dataset_snapshots import describe_readiness

        return describe_readiness(self, owner, study_id, evidence, dataset, through_date), dataset

    def _readiness(self, owner, study_id: UUID, *, through_date: date | None = None, _member_only: bool = False,
                   _growth_sources: list[dict] | None = None) -> tuple[dict, dict | None]:
        """只采用结束业务日和全部应完成模型任务；未来日历不会影响当前训练。"""
        if not _member_only:
            scope = self.scopes.read(owner, study_id)
            if scope is not None:
                from .training_scope import scope_readiness

                return scope_readiness(self, owner, study_id, scope, through_date)
        study, version = self.studies.applied(owner, study_id)
        if not _member_only and study["context_json"].get("dataset_role") == "independent_test":
            return {"status": "independent_test_only", "message": "该实施仅供独立测试，请在训练地块的范围中采用。"}, None
        issue = self.binding_issue(study, version)
        if issue:
            return issue, None
        end = min(study["observation_end"], now().astimezone(BUSINESS_ZONE).date() - timedelta(days=1))
        if through_date is not None:
            if not study["observation_start"] <= through_date <= end:
                raise ValueError("Training cutoff requires a closed business date inside the study")
            end = through_date
        if end < study["observation_start"]:
            return {"status": "collecting_data", "message": "尚无已结束的采集业务日，尚未开始训练。"}, None
        rows, blocked, sources = self.collection_progress(owner, study_id, study["observation_start"], end)
        definition = version["definition"]["research_plan"]
        from .cleaning import uses_cleaning_pipeline

        uses_cleaning = uses_cleaning_pipeline(definition)
        if _growth_sources is not None and (not _member_only or blocked or end != study["observation_end"]):
            return {"status": "waiting_collection", "message": "马铃薯探索训练需要本季采集计划结束且必需任务全部完成。"}, None
        if not uses_cleaning and blocked and not excludes_incomplete(self.studies.collection_dataset_definition(owner, study, definition)):
            return {"status": "waiting_collection", "through_date": end.isoformat(), "blocked_count": len(blocked),
                    "blocked": blocked[:50], "message": "当前截止日前仍有必需采集待完成，尚未开始训练。"}, None
        try:
            source_uuids = tuple(UUID(value) for value in dict.fromkeys(sources))
            content = None
            if uses_cleaning and _growth_sources is None:
                try:
                    _, content = self.studies.asset_dataset_content(
                        owner, study_id, source_uuids, through_date=end, enforce_min_rows=not _member_only,
                    )
                except ValueError:
                    if not any(event["kind"] == "manual" for event in rows):
                        raise
            if content is None:
                _, content = self.studies.dataset_content(owner, study_id, source_uuids,
                                              None, "user_supplied", use_collection_tasks=any(event["kind"] == "manual" for event in rows),
                                              **({"growth_sources": _growth_sources} if _growth_sources is not None else {}),
                                              through_date=end if any(event["kind"] == "manual" for event in rows) else None)
            if _member_only:
                return {"status": "ready", "through_date": end.isoformat()}, {"content_json": content}
            prepared = prepare_observations(definition, "train", ObservationTable.model_validate(content["observations"]),
                                             "user_supplied", owner.subject, execution_profiles,
                                             alignment_evidence=content.get("observation_alignment"),
                                             scientific_contexts=content.get("scientific_contexts", ()),
                                             field_units=content.get("field_units", ()), sampling_observations=content.get("sampling_observations", ()),
                                             source_snapshots=self.studies.runtime.sources.resolve(owner, tuple(UUID(value) for value in content["source_snapshot_ids"]), study_id=study_id))
            from .runtime.training_diagnostics import enable_training_diagnostics

            try:
                enable_training_diagnostics(prepared.payload)
            except ValueError as exc:
                return {"status": "waiting_execution", "reason": str(exc),
                        "message": "当前训练或拟合诊断制品尚未就绪，尚未开始训练。"}, None
            evidence = {**training_readiness(prepared.payload), "through_date": end.isoformat(),
                        "dataset_sha256": identity_sha256({**content, "study_id": str(study_id)})}
            if definition.get("collection_timing"):
                from .datasets import training_input_digest

                evidence["training_input_sha256"] = training_input_digest(content)
            if blocked:
                evidence["pending_collection_count"] = len(blocked)
            return evidence, {"content_json": content}
        except ExecutionRejected as exc:
            return {"status": "insufficient_data", "through_date": end.isoformat(), "issues": exc.issues,
                    "message": "数据尚未满足当前计算方式的训练和留出要求。"}, None
        except ValueError as exc:
            return {"status": "waiting_data", "through_date": end.isoformat(), "reason": str(exc),
                    "message": "采集资料尚不能组成完整训练样本。"}, None

    def pause(self, owner, study_id: UUID) -> dict:
        """核验归属后停用后台采集、清洗与概览刷新，不可变科研证据保持完整可读。"""
        self.studies.store.read(owner, study_id)
        return self.store.pause(owner, study_id)

    def start_training(self, owner, study_id: UUID, *, reject_duplicates=False, expected_generation=None) -> dict:
        """首轮检查、冻结和队列绑定一体化，重复推进复用相同运行。"""
        from .dataset_snapshots import enqueue_training, training_view

        study, _ = self.studies.applied(owner, study_id)
        if study["context_json"].get("dataset_role") == "independent_test":
            if study_id in self.studies.runtime.overview_studies:
                raise ValueError("Independent test studies cannot start training")
            return training_view(self, owner, study_id, self.readiness(owner, study_id)[0])
        row = self.store.read(owner, study_id)
        if row["status"] != "active":
            raise DesignConflict("Study is paused and cannot start new training")
        published = expected_generation is not None or study_id in self.studies.runtime.overview_studies
        if row["settings_json"].get("daily_training_time") and not published:
            from .daily_training import advance_daily_training

            advance_daily_training(self, owner, study_id, now())
            return training_view(self, owner, study_id)
        if published or self.scopes.read(owner, study_id) is not None:
            from .training_scope import start_scope_training

            result = start_scope_training(self, owner, study_id, reject_duplicates=reject_duplicates,
                                          expected_generation=expected_generation)
            if result["status"] == "succeeded":
                model = self.studies.save_model(owner, study_id, result["run_id"], "研究范围模型")
                result["model_id"] = model["model_id"]
            return result
        if row["run_id"]:
            if reject_duplicates:
                from .training_submission import TrainingSubmissionConflict, blocked_training_submission

                previous = self.studies.runtime.store.training_reference(owner, study["design_id"], run_id=row["run_id"])
                if previous is None:
                    raise LookupError("Initial training run was not found")
                raise TrainingSubmissionConflict(blocked_training_submission(previous, initial=True))
            if row["model_id"] is not None and row["training_json"].get("status") == "succeeded":
                return training_view(self, owner, study_id)
            run = self.studies.read_run(owner, study_id, row["run_id"])
            model_id = row["model_id"]
            if run["status"] == "succeeded" and model_id is None:
                model = self.studies.save_model(owner, study_id, row["run_id"], "研究首轮模型")
                model_id = UUID(str(model["model_id"]))
            self.store.training(owner, study_id, {**row["training_json"], "status": run["status"], "run_id": str(row["run_id"]), "error": run["error"]},
                                run_id=row["run_id"], model_id=model_id)
            return training_view(self, owner, study_id)
        evidence, dataset = self.readiness(owner, study_id)
        if evidence["status"] != "ready":
            return training_view(self, owner, study_id, evidence)
        submitted = enqueue_training(self, owner, study, evidence, dataset, initial=True, reject_duplicates=reject_duplicates)
        return training_view(self, owner, study_id, submitted)
