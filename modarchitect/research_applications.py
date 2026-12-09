# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 15:18
# @Author  : Codex
# @File    : research_applications.py
"""直接业务快照及历史企业绑定，复用原计划、任务与训练规则。"""

from copy import deepcopy
from dataclasses import dataclass
from uuid import UUID

from .collection_workspace import issue_ticket
from .collection_catalog import plan_selection, resolve_collection_items
from .contracts.identifiers import identity_sha256
from .contracts.research.application_access import require_assigned_collection
from .contracts.research.drafts import draft_file
from .contracts.research.business_context import DirectStudyStart, plan_execution_period
from .contracts.research.collection_application import ActivateCollection
from .contracts.research.plans import sampling_points_required
from .study_calendar import expand_calendar, RULE_VIEW_ONLY_KEYS
from .study_loop import StudyCollectionLoop
from .collection_coverage import require_activatable_coverage
from .observation_alignment import default_alignment_settings
from .collection_task_preview import preview_collection
from .persistence.design_store import DesignConflict
from .collection_deduplication import deduplication_warnings


class CollectionCoverageBlocked(ValueError):
    """确认继续使用已有拒绝消息，批量预览还能读取已通过授权的诊断。"""

    def __init__(self, message: str, preview: dict):
        """保留可展示的覆盖失败证据，供批量响应使用。"""
        super().__init__(message)
        self.preview = preview


@dataclass(frozen=True)
class PreparedImplementation:
    """单/批入口共用的已核验实施，不含连接或隐式写入。"""

    body: DirectStudyStart
    source: dict
    context: dict
    required: dict
    collection: ActivateCollection
    preview: dict
    occurrences: list[dict]


def _require_direct_access(owner, business, grant: dict, design_id: UUID, body: DirectStudyStart) -> None:
    """首次实施和幂等回放都核验当前主体与准确方案路径。"""
    mode = grant.get("mode")
    permitted = (mode in {"local_simulation", "workspace_direct"} and owner.company.source == "modarchitect_workspace") or (
        mode == "business_direct" and owner.company.source != "modarchitect_workspace")
    if not permitted or business != owner:
        raise ValueError("Direct implementation is not authorized for this principal")
    if body.design_id != design_id:
        raise ValueError("Implementation request and path must identify the same saved research plan")


class ResearchApplications:
    """本地模拟保留工作区隔离，历史企业入口保留原授权边界。"""

    def __init__(self, studies):
        """沿原服务装配，无第二套任务或训练状态。"""
        self.studies = studies
        self.loop = StudyCollectionLoop(studies)

    def source(self, owner, design_id: UUID, version_id: UUID | None = None) -> dict:
        """只读自己的准确发布版本，草稿不取得实施资格。"""
        return self.studies.runtime.designs.implementation_version(owner, design_id, version_id)

    def fields(self, owner, business, grant: dict, design_id: UUID, query) -> list[dict]:
        """业务实时核权与短期实施授权的地块范围取交集。"""
        if "field_assignments" not in grant:
            raise ValueError("Field lookup requires a business application grant")
        source = self.source(owner, design_id)
        plan = source["definition"]["research_plan"]
        if query.crop_code != plan["crop_code"]:
            raise ValueError("Field search crop differs from the published research")
        allowed = {(row["field_ref"], row["season_ref"]) for row in grant["field_assignments"] if row["crop_code"] == query.crop_code}
        return [field.model_dump(mode="json") for field in self.studies.runtime.designs.gateway.resolve(business, query).candidates
                if (field.context.units[0].field_ref, field.context.units[0].season_ref) in allowed]

    def preview(self, owner, business, grant: dict, design_id: UUID, body) -> tuple[dict, dict, dict]:
        """真正范围及规则预检，不写占位实例，不提前批准未接通关系。"""
        if isinstance(body, DirectStudyStart):
            _require_direct_access(owner, business, grant, design_id, body)
            source = self.source(owner, design_id, body.design_version_id)
            plan = source["definition"]["research_plan"]
            context = self.studies.prepare_context(owner, body.model_copy(update={"design_version_id": source["design_version_id"]}), plan)
            if grant.get("mode") == "local_simulation":
                context["evidence_kind"] = "engineering_simulation"
            start, end = plan_execution_period(plan, context)
            required = self.loop.rules_for({"study_id": None, "context_json": context, "observation_start": start, "observation_end": end}, plan)
            required.pop("study_id")
            required.update(business_context=context["business_context"], business_binding=context["business_binding"], geometry=context["geometry"],
                            design_id=design_id, design_version_id=source["design_version_id"],
                            observation_start=start.isoformat(), observation_end=end.isoformat(), evidence_kind=context["evidence_kind"])
            if context.get("variety_stage_schedule"):
                required["variety_stage_schedule"] = context["variety_stage_schedule"]
            if context.get("harvest_date_derivation"):
                required["harvest_date_derivation"] = context["harvest_date_derivation"]
            return source, context, required
        if grant.get("mode") in {"local_simulation", "workspace_direct"}:
            raise ValueError("Direct implementation requires business context and geometry")
        source = self.source(owner, design_id, body.design_version_id)
        plan = source["definition"]["research_plan"]
        context = self.studies.prepare_context(business, body, plan)
        assignments = {row["field_ref"]: row for row in grant["field_assignments"]}
        for item in context["objects"]:
            obj = item["object"]
            assigned = assignments.get(obj["field_ref"])
            if assigned is None or assigned["crop_code"] != obj["crop_code"] or assigned["season_ref"] != obj["season_ref"]:
                raise ValueError("Selected field is outside the business application grant")
        temporary = {"study_id": None, "context_json": context, "observation_start": body.observation_start,
                     "observation_end": body.observation_end}
        required = self.loop.rules_for(temporary, plan)
        required.pop("study_id")
        required["field_assignments"] = [assignments[item["object"]["field_ref"]] for item in context["objects"]]
        return source, context, required

    def task_preview(self, owner, business, grant: dict, design_id: UUID, body, collection, *, offset=0, limit=200) -> dict:
        """复用相同预检与展开规则，不创建研究、日历、任务或取数。"""
        source, context, required = self.preview(owner, business, grant, design_id, body)
        occurrences = expand_calendar({"study_id": None, "context_json": context}, required["manual_rules"],
                                      required["automatic_rules"], collection, definition=source["definition"]["research_plan"])
        checked = preview_collection(source, context, required, collection, offset=offset, limit=limit, occurrences=occurrences)
        checked["deduplication_warnings"] = deduplication_warnings(
            self.studies.runtime.designs.store, business, context, occurrences)
        return checked

    def prepare_direct(self, owner, business, grant: dict, design_id: UUID, body, collection, *, include_warnings=False) -> PreparedImplementation:
        """先完整核验冻结对象与日历，再允许调用方选择单次或全批短事务。"""
        source, context, required = self.preview(owner, business, grant, design_id, body)
        definition = source["definition"]["research_plan"]
        if collection.auto_train and definition["purpose"] != "train":
            raise ValueError("Automatic initial training requires a training research plan")
        occurrences = expand_calendar({"study_id": None, "context_json": context},
            required["manual_rules"], required["automatic_rules"], collection, definition=definition)
        checked = preview_collection(source, context, required, collection, limit=1, occurrences=occurrences)
        if include_warnings:
            checked["deduplication_warnings"] = deduplication_warnings(
                self.studies.runtime.designs.store, business, context, occurrences)
        try:
            require_activatable_coverage(definition, checked["model_data_coverage"])
        except ValueError as error:
            raise CollectionCoverageBlocked(str(error), checked) from error
        return PreparedImplementation(body.model_copy(update={"design_version_id": source["design_version_id"]}),
            source, context, required, collection, checked, occurrences)

    def write_prepared(self, owner, prepared: PreparedImplementation, key: str, transaction) -> dict:
        """只在调用方已有受权事务写入全部成员；不等待外部网络或执行任务。"""
        source, required, collection = prepared.source, prepared.required, prepared.collection
        definition = source["definition"]["research_plan"]
        context = {**deepcopy(prepared.context),
                   "implementation_collection_sha256": identity_sha256(collection.model_dump(mode="json")),
                   "implementation_preview_sha256": prepared.preview["preview_sha256"]}
        origin = {"workspace": owner.subject, "source_design_id": str(source["design_id"]),
                  "source_version_id": str(source["design_version_id"]), "source_sha256": source["contract_sha256"],
                  "source_name": definition["name"], "source_version_name": source["version_name"],
                  "evidence_kind": context["evidence_kind"]}
        study = self.studies.create(owner, prepared.body, key, origin=origin,
                                    prepared_context=context, transaction=transaction)
        if required["manual_rules"]:
            rules = [{k: v for k, v in rule.items() if k not in RULE_VIEW_ONLY_KEYS}
                     for rule in required["manual_rules"]]
            self.loop.manual.store.save_plan(owner, study, rules, transaction=transaction)
        digest = identity_sha256(collection.model_dump(mode="json", exclude={"daily_training_time"}
                                  if collection.daily_training_time is None else set()))
        settings = {**collection.model_dump(mode="json"), "occurrence_count": len(prepared.occurrences),
                    **default_alignment_settings(prepared.preview["model_data_coverage"]),
                    "automatic_rules": required["automatic_rules"], "growth_stage_templates": required["growth_stage_templates"]}
        if definition.get("collection_timing"):
            settings["collection_timing"] = definition["collection_timing"]
        self.loop.store.activate(owner, study, digest, settings, prepared.occurrences, transaction=transaction)
        return study

    def activate(self, owner, business, grant: dict, design_id: UUID, body, collection, key: str, *, preview_sha256=None) -> dict:
        """完整预检后采用准确版本，实例和下达均可通过原请求键恢复。"""
        request_key = "browser-application:" + identity_sha256([owner.subject, str(design_id), key])
        if isinstance(body, DirectStudyStart):
            _require_direct_access(owner, business, grant, design_id, body)
            previous = self.studies.store.find_request(owner, design_id, request_key)
            if previous:
                if body.design_version_id is None:
                    body = body.model_copy(update={"design_version_id": previous["design_version_id"]})
                frozen = previous["context_json"]
                if frozen.get("implementation_collection_sha256"):
                    from .studies import study_view

                    if (identity_sha256(body.model_dump(mode="json")) != frozen.get("submitted_binding_sha256", frozen["business_binding_sha256"])
                            or identity_sha256(collection.model_dump(mode="json")) != frozen["implementation_collection_sha256"]
                            or preview_sha256 is not None and preview_sha256 != frozen["implementation_preview_sha256"]):
                        raise DesignConflict("Implementation retry differs from the frozen request")
                    self.loop.activate(owner, previous["study_id"], collection)
                    return {"study": study_view(previous), "application": self.loop.view(owner, previous["study_id"])}
        if isinstance(body, DirectStudyStart):
            prepared = self.prepare_direct(owner, business, grant, design_id, body, collection)
            if preview_sha256 is not None and preview_sha256 != prepared.preview["preview_sha256"]:
                raise DesignConflict("Collection preview changed; generate and confirm the current preview")
            with self.studies.runtime.designs.store.transaction(owner) as tx:
                study = self.write_prepared(owner, prepared, request_key, tx)
            self.loop.materialize(owner, study["study_id"], limit=500)
            return {"study": study, "application": self.loop.view(owner, study["study_id"])}
        source, context, required = self.preview(owner, business, grant, design_id, body)
        checked = preview_collection(source, context, required, collection, limit=1)
        if preview_sha256 is not None and preview_sha256 != checked["preview_sha256"]:
            raise DesignConflict("Collection preview changed; generate and confirm the current preview")
        plan = source["definition"]["research_plan"]
        require_activatable_coverage(plan, checked["model_data_coverage"])
        for binding in collection.bindings:
            require_assigned_collection(required["field_assignments"], binding.field_ref, binding.variety_no, collector_ref=binding.collector_ref)
        expand_calendar({"study_id": None, "context_json": context}, required["manual_rules"], required["automatic_rules"], collection, definition=plan)
        adoption_key = "application-adoption:" + identity_sha256([owner.subject, str(source["design_version_id"])])
        draft, _ = self.studies.runtime.designs.create(business, adoption_key, draft_file(plan), version_name=source["version_name"])
        target = self.studies.runtime.designs.publish(business, draft["design_id"], draft["revision"])
        origin = {"workspace": owner.subject, "source_design_id": str(design_id), "source_version_id": str(source["design_version_id"]),
                  "source_sha256": source["contract_sha256"], "source_name": plan["name"], "source_version_name": source["version_name"],
                  "field_assignments": required["field_assignments"], "evidence_kind": grant["evidence_kind"]}
        request = body.model_copy(update={"design_version_id": target["design_version_id"]})
        study = self.studies.create(business, request, "browser-application:" + identity_sha256([owner.subject, str(design_id), key]), origin=origin)
        self.loop.activate(business, study["study_id"], collection)
        return {"study": study, "application": self.loop.view(business, study["study_id"])}

    def listing(self, owner, business) -> dict:
        """独立实施列表使用原研究及日历状态，不按页面点击推算执行进度。"""
        rows = self.studies.store.applications(business, None if owner.audience == "modarchitect_business_ui" else owner.subject)
        result = []
        for row in rows[:200]:
            origin = row["context_json"].get("application_origin") or {
                "source_design_id": row["design_id"],
                "source_name": row["version_contract"]["research_plan"]["name"],
                "source_version_name": row["source_version_name"],
                "evidence_kind": row["context_json"].get("evidence_kind", "unknown"),
            }
            result.append({"study_id": row["study_id"], "source_design_id": origin["source_design_id"], "name": row["context_json"].get("business_context", {}).get("name", origin["source_name"]),
                           "business_context": row["context_json"].get("business_context"),
                           "version_name": origin["source_version_name"], "created_at": row["created_at"],
                           "observation_start": row["observation_start"], "observation_end": row["observation_end"],
                           "objects": [item["object"] for item in row["context_json"]["objects"]],
                           "sampling_points": row["context_json"].get("sampling_points", []), "application_status": row["application_status"],
                           "training": row["training_json"], "model_id": row["model_id"], "evidence_kind": origin["evidence_kind"]})
        return {"items": result, "has_more": len(rows) > 200}

    def viewer(self, owner, business, study_id: UUID, view: str) -> dict:
        """只打开当前工作区自己采用的实例，不能借企业会话横向读取其他研究。"""
        study, _ = self.studies.applied(business, study_id)
        if owner.audience == "modarchitect_business_ui":
            return {**issue_ticket(business, study_id, "manage"), "viewer_path": "/designer/" + view + ".html"}
        origin = study["context_json"].get("application_origin")
        if origin is None or origin["workspace"] != owner.subject:
            raise LookupError("Applied research was not found in this workspace")
        self.source(owner, UUID(origin["source_design_id"]), UUID(origin["source_version_id"]))
        return {**issue_ticket(business, study_id, "manage"), "viewer_path": "/designer/" + view + ".html"}

    def details(self, owner, design_id: UUID) -> dict:
        """源版本摘要让界面沿实际计划显示阻塞原因，不构造执行资格。"""
        source = self.source(owner, design_id)
        plan = source["definition"]["research_plan"]
        selection = plan_selection(plan)
        if selection is None:
            raise ValueError("The published research has no supported collection indicators")
        collection = resolve_collection_items(self.loop.manual.catalog.read([row.key for row in selection.indicators]), selection)
        return {"design_id": design_id, "design_version_id": source["design_version_id"], "version_name": source["version_name"],
                "definition": plan, "inspection": source["inspection"], "collection": collection.model_dump(mode="json"), "requires_sampling_points": any(sampling_points_required(row["unit_kind"], row.get("requires_sampling_points"))
                                                                    for row in plan["collection_requirements"])}
