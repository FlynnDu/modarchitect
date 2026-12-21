# -*- coding: utf-8 -*-
# @Time    : 2026/11/18 22:25
# @Author  : Codex
# @File    : studies.py
"""每次实施、取数、封存和训练沿同一研究实例执行。"""

from collections import Counter
from datetime import date
from typing import Annotated
from uuid import UUID

from .read_context import request_read

from pydantic import Field, model_validator
from shapely.geometry import shape

from .business import authorized_fields
from .cleaning.application import asset_application_data, require_dates_after_cutoff
from .contracts.enterprise.identity import VerifiedPrincipal
from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Text
from .contracts.research.field_selection import SelectedResearchFields
from .contracts.research.plans import sampling_points_required
from .contracts.research.collection_settings import require_crop_match
from .contracts.research.study_execution import StudyExecution as StudyExecution
from .input_sources.contracts import AcquisitionRequest, AcquisitionWindow
from .input_sources.service import prepare_acquisition
from .persistence.design_store import DesignConflict, DesignTransaction
from .persistence.study_store import StudyStore
from .persistence.collection_task_store import CollectionTaskStore
from .observation_products import collection_products, daily_model_table, source_report_bindings, source_report_rows
from .observation_alignment import applied_collection_alignment, excludes_incomplete
from .report_tasks.contracts import ReportObject, StudyPeriod
from .runtime.contracts import ObservationTable, StudyPredictionRequest
from .runtime.preparation import prepare_observations, prepare_prediction
from .runtime.service import ResearchRuntime, execution_profiles, profiles
from .sample_datasets import validate_sample_scope
from .collection_catalog import validate_collection_locations
from .persistence.collection_catalog_store import CollectionCatalogStore
from .contracts.research.business_context import (
    DirectStudyStart, ObservationBinding, collection_season, direct_study_context, has_collection_scope, plan_execution_period,
)


class WorkspaceStudyStart(StudyPeriod):
    """个人工作区只能声明自有地块和参考位置。"""

    objects: Annotated[tuple[ReportObject, ...], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def unique_objects(self):
        """同一地块、作物和种植季只接受一个参考点。"""
        if len({identity_sha256(item.object.model_dump(mode="json")) for item in self.objects}) != len(self.objects):
            raise ValueError("Study objects must be unique")
        return self


def scope_training_identity(study_id: UUID, content: dict, include_diagnostics: bool) -> tuple[str, str]:
    """联合训练沿真实训练输入幂等；封存前查询和实际运行使用同一身份。"""
    from .datasets import training_input_digest
    from .training_submission import scope_request_identity

    return scope_request_identity(study_id, training_input_digest(content), include_diagnostics)


class BusinessStudyStart(StudyPeriod):
    """业务对象和采集点由可信业务服务核验。"""

    fields: SelectedResearchFields
    point_refs: Annotated[tuple[Text, ...], Field(max_length=1000)] = ()


def study_view(row: dict) -> dict:
    """返回衔接采集和运行所需身份、范围与授权点位编号。"""
    context = row["context_json"]
    return {
        **{key: row[key] for key in ("study_id", "design_id", "design_version_id", "observation_start", "observation_end")},
        "objects": [entry["object"] for entry in context["objects"]],
        "sampling_points": context.get("sampling_points", []),
        **({"business_context": context["business_context"], "geometry": context["geometry"], "evidence_kind": context["evidence_kind"],
            "crop_variety_no": context.get("crop_variety_no", context["business_binding"]["crop_variety_no"]),
            **({"collection_locations": context["collection_locations"]} if "collection_locations" in context else {})}
           if context.get("business_binding") else {}),
    }


class ResearchStudies:
    """统一加载固定版本、锁定对象范围并复用取数与运行准备规则。"""

    def __init__(self, runtime: ResearchRuntime):
        """复用研究环境中的授权、执行和数据服务。"""
        self.runtime = runtime
        self.store = StudyStore(runtime.designs.store)

    def _business_scope(self, owner: VerifiedPrincipal, selection: SelectedResearchFields,
                        points: tuple[str, ...], start: date, end: date, *, evidence_details=None) -> tuple[list[dict], list[dict], str]:
        """校验种植季和点位归属，并从受权地块计算唯一参考点。"""
        fields = authorized_fields(self.runtime.designs.gateway, owner, selection)
        if evidence_details is not None:
            evidence_details["scientific_contexts"] = [field.context.model_dump(mode="json") for field in fields]
            evidence_details["field_units"] = [{"object": {key: getattr(field.context.units[0], key)
                for key in ("field_ref", "season_ref", "crop_code")}, "geometry": field.geometry,
                "physical_field_identity": [field.context.units[0].field_ref]} for field in fields]
        if any(start < field.context.season_start or end > field.context.season_end for field in fields):
            raise ValueError("Study observation period is outside the authorized season")
        allowed = Counter(unit.unit_ref for field in fields for unit in field.context.units if unit.kind == "point")
        selected = set(points)
        if len(selected) != len(points) or any(allowed[point] != 1 for point in points):
            raise ValueError("Study includes an unauthorized, ambiguous or repeated sampling point")
        objects = []
        bound_points = {}
        from .contracts.research.business_context import validate_non_overlapping_geometries

        for field in fields:
            unit = field.context.units[0]
            object_ref = {"field_ref": unit.field_ref, "crop_code": unit.crop_code, "season_ref": unit.season_ref}
            point = shape(field.geometry).representative_point()
            objects.append({
                "object": object_ref,
                "reference_point": {"latitude": point.y, "longitude": point.x},
            })
            field_geometries = []
            for unit in field.context.units[1:]:
                if unit.unit_ref in selected:
                    bound_points[unit.unit_ref] = {"point_ref": unit.unit_ref, "object": object_ref}
                    if unit.unit_ref in field.sampling_geometries:
                        bound_points[unit.unit_ref]["geometry"] = field.sampling_geometries[unit.unit_ref]
                        field_geometries.append(field.sampling_geometries[unit.unit_ref])
            validate_non_overlapping_geometries(field_geometries)
        return objects, [bound_points[point] for point in points], identity_sha256([field.model_dump(mode="json") for field in fields])

    def prepare_context(self, owner: VerifiedPrincipal, body: WorkspaceStudyStart | BusinessStudyStart | DirectStudyStart,
                        definition: dict, *, binding_workspace=None) -> dict:
        """预检和实际创建共用在线对象核权，不写入占位研究。"""
        if definition.get("design_mode") == "observations" and binding_workspace is None:
            raise DesignConflict("Observation designs require binding without a collection application")
        needs_points = any(sampling_points_required(item["unit_kind"], item.get("requires_sampling_points"))
                           for item in definition["collection_requirements"])
        if isinstance(body, DirectStudyStart):
            if needs_points and not body.sampling_points:
                raise ValueError("Select at least one sampling location required by this plan")
            validate_collection_locations(CollectionCatalogStore(self.runtime.designs.store.engine), definition, body.collection_locations)
            from .crop_varieties import derive_harvest_date, read_variety_registration, variety_identity

            registration = read_variety_registration(definition["crop_code"], body.crop_variety_no)
            effective_body = body
            harvest_derivation = None
            if body.harvest_date is None:
                derived_harvest, harvest_derivation = derive_harvest_date(
                    definition["crop_code"], body.crop_variety_no, body.sowing_date, registration
                )
                effective_body = body.model_copy(update={"harvest_date": derived_harvest})
            context = direct_study_context(owner, effective_body, definition)
            context["field_units"] = [{"object": row["object"], "geometry": context["geometry"],
                "physical_field_identity": [context["business_context"][key] for key in (
                    "provider_name", "company_id", "entity_id", "entity_info_id", "site_id")]} for row in context["objects"]]
            context["submitted_binding_sha256"] = identity_sha256(body.model_dump(mode="json"))
            context["variety_identity"] = variety_identity(registration)
            if harvest_derivation is not None:
                context["harvest_date_derivation"] = harvest_derivation
            selected = [row["growth_stages"] for row in definition.get("collection_plan") or ()
                        if row.get("enabled", True) and (row.get("growth_stages") or {}).get("mode") == "selected"]
            if definition.get("observation_windows") is not None and selected:
                from .crop_varieties import read_variety_stage_schedule

                if len({row["template_sha256"] for row in selected}) != 1:
                    raise ValueError("所选采集阶段必须来自同一准确作物模板版本。")
                context["variety_stage_schedule"] = read_variety_stage_schedule(
                    definition["crop_code"], body.crop_variety_no, body.sowing_date, selected[0]["template_sha256"], registration=registration)
            elif (definition.get("observation_alignment") or {}).get("past_inputs"):
                from .crop_growth_stages import read_crop_growth_stages
                from .crop_varieties import read_variety_stage_schedule

                stages = read_crop_growth_stages(definition["crop_code"])
                if stages.status != "approved":
                    raise ValueError("跨日滞后配对需要已批准的作物生育阶段目录。")
                context["variety_stage_schedule"] = read_variety_stage_schedule(
                    definition["crop_code"], body.crop_variety_no, body.sowing_date, stages.template_sha256, registration=registration)
            return context
        if needs_points and (
            not isinstance(body, BusinessStudyStart) or not body.point_refs
        ):
            raise ValueError("This plan requires an applied business scope with authorized sampling points")
        context = {"request_sha256": identity_sha256(body.model_dump(mode="json"))}
        if isinstance(body, BusinessStudyStart):
            details = {}
            objects, sampling_points, evidence = self._business_scope(owner, body.fields, body.point_refs,
                body.observation_start, body.observation_end, evidence_details=details)
            context.update(details)
            if needs_points and any(
                not any(point["object"] == item["object"] for point in sampling_points)
                for item in objects
            ):
                raise ValueError("Select at least one authorized sampling point for each selected business field")
            context.update(objects=objects, field_evidence=evidence,
                           business_selection=body.fields.model_dump(mode="json"), sampling_points=sampling_points)
        else:
            context["objects"] = [item.model_dump(mode="json") for item in body.objects]
        require_crop_match(definition.get("crop_code"), (entry["object"]["crop_code"] for entry in context["objects"]))
        if definition.get("crop_variety_no"):
            context["crop_variety_no"] = definition["crop_variety_no"]
        return context

    def create(self, owner: VerifiedPrincipal, body: WorkspaceStudyStart | BusinessStudyStart | DirectStudyStart, key: str, *,
               origin: dict | None = None, prepared_context: dict | None = None, transaction=None, binding_workspace=None) -> dict:
        """将受权业务对象与指定方案版本一次固定。"""
        if isinstance(body, DirectStudyStart):
            previous = self.store.find_request(owner, body.design_id, key) if body.design_version_id is None else None
            version = self.runtime.designs.implementation_version(owner, body.design_id,
                previous["design_version_id"] if previous else body.design_version_id)
            body = body.model_copy(update={"design_version_id": version["design_version_id"]})
        else:
            version = self.runtime.designs.version(owner, version_id=body.design_version_id)
        definition = version["definition"].get("research_plan")
        if definition is None:
            raise ValueError("Study requires a frozen research plan")
        context = prepared_context if prepared_context is not None else self.prepare_context(
            owner, body, definition, binding_workspace=binding_workspace)
        if binding_workspace is not None:
            context["observation_binding"] = {"workspace_id": binding_workspace, "revision": 1}
            context["request_sha256"] = identity_sha256([context["request_sha256"], context["observation_binding"]])
            start, end = collection_season(context)
        elif isinstance(body, DirectStudyStart):
            start, end = plan_execution_period(definition, context)
        else:
            start, end = body.observation_start, body.observation_end
        if origin is not None:
            context["application_origin"] = origin
            context["request_sha256"] = identity_sha256({"request": body.model_dump(mode="json"), "origin": {
                key: origin[key] for key in ("workspace", "source_design_id", "source_version_id", "source_sha256")}})
        return study_view(self.store.create(owner, version["design_id"], body.design_version_id, key,
                                            context, start, end, transaction=transaction))

    def binding_receipt(self, owner: VerifiedPrincipal, body: ObservationBinding, key: str) -> dict:
        """只在原主体和设计内核对提交时的输入，不用今天的品种登记重新推算收获日。"""
        row = self.store.find_request(owner, body.study.design_id, key)
        if row is None:
            raise LookupError("Observation binding receipt was not found")
        context = row["context_json"]
        if (context.get("observation_binding") != {"workspace_id": body.workspace_id, "revision": 1}
                or row["design_version_id"] != body.study.design_version_id
                or context.get("submitted_binding_sha256") != identity_sha256(body.study.model_dump(mode="json"))
                or context.get("business_binding_sha256") != identity_sha256(context.get("business_binding"))):
            raise DesignConflict("Observation binding differs from the original request")
        return study_view(row)

    @request_read
    def applied(self, owner: VerifiedPrincipal, study_id: UUID, *, for_execution: bool = False) -> tuple[dict, dict]:
        """执行前复查选地授权，并从准确版本装配本次方案。"""
        study = self.store.read(owner, study_id)
        return study, self._applied_version(owner, study, for_execution)

    @request_read
    def applied_members(self, owner: VerifiedPrincipal, study_ids: tuple[UUID, ...]) -> tuple[dict[UUID, dict], dict]:
        """按训练锚点的准确版本逐个核验成员，每组只装配一次完整方案。"""
        rows = self.store.read_many(owner, study_ids)
        version = self._applied_version(owner, rows[study_ids[0]], True)
        for identity in study_ids[1:]:
            self._applied_version(owner, rows[identity], True, version)
        return rows, version

    def _applied_version(self, owner: VerifiedPrincipal, study: dict, for_execution: bool, version: dict | None = None) -> dict:
        """单实施与同版本批读共用绑定、选地、观测合同和品种校验。"""
        if study["request_key"] is None:
            raise ValueError("Daily studies use their report batch operations")
        context = study["context_json"]
        if context.get("business_binding") and identity_sha256(context["business_binding"]) != context["business_binding_sha256"]:
            raise DesignConflict("Study business binding checksum differs")
        if context.get("business_selection"):
            _, _, evidence = self._business_scope(
                owner, SelectedResearchFields.model_validate(context["business_selection"]),
                tuple(point["point_ref"] for point in context["sampling_points"]),
                study["observation_start"], study["observation_end"],
            )
            if evidence != context["field_evidence"]:
                raise DesignConflict("Study business scope evidence has changed")
        if version is None:
            version = self.runtime.designs.version(owner, version_id=study["design_version_id"])
        elif version["design_version_id"] != study["design_version_id"]:
            raise ValueError("Training members require the same authorized workspace and exact study version")
        plan = version["definition"]["research_plan"]
        if for_execution and context.get("observation_binding") and plan.get("design_mode") != "observations" and plan.get("cleaning_spec") is None:
            raise DesignConflict("Observation bindings require authorized data before execution")
        if for_execution:
            from .crop_varieties import require_study_variety

            require_study_variety(context, plan.get("crop_code"))
        return version

    def frozen_plan(self, owner: VerifiedPrincipal, study_id: UUID) -> dict:
        """按实例准确版本回读历史方案，只公开来源身份而不授予原工作区访问权。"""
        study = self.store.read(owner, study_id)
        version = self.runtime.designs.version(owner, version_id=study["design_version_id"])
        origin = study["context_json"].get("application_origin") or {}
        return {
            "study": {**study_view(study), "created_at": study["created_at"]},
            "version": {key: version[key] for key in ("design_id", "design_version_id", "version_name", "revision",
                                                       "contract_sha256", "published_at", "definition")},
            "source_origin": {key: origin[key] for key in ("source_design_id", "source_version_id", "source_sha256",
                                                            "source_name", "source_version_name", "evidence_kind") if key in origin},
        }

    def run_plan(self, owner: VerifiedPrincipal, study_id: UUID, run_id: UUID) -> dict:
        """先验证本实例和训练范围成员，再返回本次实际运行的冻结合同。"""
        run = self.read_run(owner, study_id, run_id)
        plan = self.runtime.store.run_plan(owner, run_id)
        return {**{key: run[key] for key in ("run_id", "study_id", "design_id", "design_version_id", "dataset_snapshot_id",
                                            "kind", "status", "input_sha256", "created_at")},
                "plan": plan, "plan_sha256": identity_sha256(plan)}

    def collection_submission(self, owner: VerifiedPrincipal, study_id: UUID, submission_id: UUID) -> dict:
        """回读本研究原始采集证据，保持实际采样日和原任务位置。"""
        self.store.read(owner, study_id)
        return CollectionTaskStore(self.runtime.designs.store).submission(owner, study_id, submission_id)

    def input_evidence(self, owner: VerifiedPrincipal, study_id: UUID, snapshot_id: UUID) -> dict:
        """准确实例及原快照双重限定，不借同企业权限读取另一研究的证据。"""
        self.store.read(owner, study_id)
        return self.runtime.sources.read_snapshot(owner, snapshot_id, study_ids=(study_id,))

    def acquire(self, owner: VerifiedPrincipal, study_id: UUID, body: AcquisitionWindow, key: str) -> dict:
        """采集使用实例固定的参考点、日期边界和来源合同。"""
        study, version = self.applied(owner, study_id, for_execution=True)
        selected = next((entry for entry in study["context_json"]["objects"]
                         if entry["object"] == body.object.model_dump(mode="json")), None)
        if selected is None or body.start_date < study["observation_start"] or body.end_date > study["observation_end"]:
            raise ValueError("Acquisition is outside the applied study scope")
        definition = version["definition"]["research_plan"]
        self.runtime.designs.check_source_collection_window(definition, body.requirements, body.start_date, body.end_date, context=study["context_json"])
        for window in body.reference_windows:
            if window.start_date < study["observation_start"] or window.end_date > study["observation_end"]:
                raise ValueError("Static reference is outside the applied study scope")
            self.runtime.designs.check_source_collection_window(definition, body.requirements, window.start_date, window.end_date, context=study["context_json"])
        request = AcquisitionRequest(**body.model_dump(), reference_point=selected["reference_point"],
                                     expected_revision=version["revision"])
        payload = prepare_acquisition(definition, request, retained_definition=definition)
        payload["definition_sha256"] = identity_sha256(definition)
        digest = identity_sha256({"study_id": str(study_id), "request": body.model_dump(mode="json")})
        request_key = "study:" + identity_sha256([str(study_id), key])
        return self.runtime.sources.enqueue(owner, study["design_id"], request_key, digest, payload,
                                            frozen_version_id=study["design_version_id"], study_id=study_id)

    def collection_data(self, owner: VerifiedPrincipal, study_id: UUID, start: date | None = None, end: date | None = None) -> dict:
        """按准确实施范围返回每日聚合和独立报告汇总。"""
        study, version = self.applied(owner, study_id)
        return self._collection_data(owner, study, version["definition"]["research_plan"], start, end)

    def _collection_data(self, owner: VerifiedPrincipal, study: dict, definition: dict,
                         start: date | None = None, end: date | None = None,
                         *, for_dataset: bool = False) -> dict:
        """读取已确认计划及范围内不可变验收记录。"""
        start, end = start or study["observation_start"], end or study["observation_end"]
        if not study["observation_start"] <= start <= end <= study["observation_end"]:
            raise ValueError("Collection data window is outside the applied study")
        storage = CollectionTaskStore(self.runtime.designs.store)
        plan = storage.plan(owner, study["study_id"])
        bindings = source_report_bindings(definition)
        if plan is None and not bindings:
            raise LookupError("Collection plan was not found")
        model_codes = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
                       for code in recipe.get("variable_codes", ())}
        required = tuple(rule["rule_code"] for rule in plan["rules"]
                         if any(indicator["code"] in model_codes for indicator in rule["indicators"])) if plan and for_dataset and not excludes_incomplete(definition) else ()
        accepted = storage.accepted(owner, study["study_id"], start, end, require_complete_rules=required,
                                    for_dataset=for_dataset) if plan is not None else []
        sources = self.runtime.sources.study_report_snapshots(owner, study["study_id"], set(bindings), start, end) if bindings else []
        rows = source_report_rows(bindings, sources, start, end)
        return collection_products(definition, plan or {"rules": []}, accepted, source_rows=rows)

    def dataset(self, owner: VerifiedPrincipal, study_id: UUID, source_ids: tuple[UUID, ...],
                observations: ObservationTable | None, data_kind: str, *, use_collection_tasks: bool = False,
                through_date: date | None = None) -> dict:
        """准备通过后封存；只读就绪检查复用准备过程而不产生数据库写入。"""
        if study_id in self.runtime.overview_studies:
            self.applied(owner, study_id, for_execution=True)
            raise DesignConflict("Scheduled datasets can only be frozen from a published generation")
        study, content = self.dataset_content(owner, study_id, source_ids, observations, data_kind,
                                             use_collection_tasks=use_collection_tasks, through_date=through_date)
        if study["context_json"].get("dataset_role") == "independent_test":
            raise ValueError("Independent test datasets must be sealed through their adopted training scope")
        result = self.runtime.datasets.store.save(owner, study["design_id"], content, study_id=study_id)
        return {"dataset_snapshot_id": result["dataset_id"]}

    def collection_dataset_definition(self, owner: VerifiedPrincipal, study: dict, definition: dict) -> dict:
        """构表和训练就绪读取同一份冻结实施资格，旧实施及手工任务沿原策略。"""
        if definition.get("observation_alignment") is not None:
            return definition
        from .persistence.study_loop_store import StudyLoopStore

        try:
            application = StudyLoopStore(self.runtime.designs.store).read(owner, study["study_id"])
        except LookupError:
            return definition
        return applied_collection_alignment(definition, application["settings_json"])

    def asset_dataset_content(
        self,
        owner: VerifiedPrincipal,
        study_id: UUID,
        source_ids: tuple[UUID, ...] = (),
        *,
        through_date: date | None = None,
        enforce_min_rows: bool = True,
    ) -> tuple[dict, dict]:
        """按 2.0 cleaning_spec 从统一观测资产池与第三方来源快照构表，不依赖旧手工任务。"""
        from .cleaning.dataset_builder import build_cleaned_study_dataset

        study, version = self.applied(owner, study_id, for_execution=True)
        definition = version["definition"]["research_plan"]
        snapshots = (
            self.runtime.sources.resolve(owner, source_ids, study_id=study_id)
            if source_ids
            else []
        )
        with self.runtime.designs.store.transaction(owner) as tx:
            content = build_cleaned_study_dataset(
                tx.connection,
                company_id=owner.company.company_id,
                study=study,
                definition=definition,
                through_date=through_date,
                source_snapshots=snapshots,
                enforce_min_rows=enforce_min_rows,
            )
        return study, content

    def dataset_content(self, owner: VerifiedPrincipal, study_id: UUID, source_ids: tuple[UUID, ...],
                        observations: ObservationTable | None, data_kind: str, *, use_collection_tasks: bool = False,
                        through_date: date | None = None, diagnostic_complete_rows: bool = False,
                        growth_sources: list[dict] | None = None) -> tuple[dict, dict]:
        """只封存本实例来源以及属于已确权对象和日期的观测。"""
        study, version = self.applied(owner, study_id, for_execution=True)
        if has_collection_scope(study["context_json"]) and data_kind != "user_supplied":
            raise ValueError("Business studies require observed or authorized source data")
        definition = version["definition"]["research_plan"]
        if growth_sources is not None:
            from .potato_growth import growth_definition

            if not use_collection_tasks or growth_sources:
                raise ValueError("探索性训练仅允许从已验收的本次采集任务构表。")
            definition = growth_definition(definition)
        if through_date is not None and (not use_collection_tasks or not
                study["observation_start"] <= through_date <= study["observation_end"]):
            raise ValueError("Dataset cutoff requires task-based data inside the study period")
        summary_codes = {row["variable_code"] for row in (definition.get("report") or {}).get("summaries") or ()}
        if has_collection_scope(study["context_json"]) and not use_collection_tasks and observations is not None:
            supplied = {column.code for column in observations.columns}
            sampling = any(requirement["variable_code"] in supplied and requirement["unit_kind"] != "field_season"
                           for requirement in definition["collection_requirements"])
            if sampling or any(row.sample is not None for row in observations.rows):
                raise ValueError("Sample-based business datasets require accepted collection tasks")
        refs = []
        report = {}
        default_same_day = False
        if use_collection_tasks:
            if observations is not None or data_kind != "user_supplied":
                raise ValueError("Task-based datasets cannot substitute uploaded or synthetic observations")
            effective = self.collection_dataset_definition(owner, study, definition)
            default_same_day = effective is not definition
            if diagnostic_complete_rows:
                # 只读失败诊断提取完整行，不改变实际构建/执行所用的冻结策略。
                effective = {**effective, "observation_alignment": {
                    **(effective.get("observation_alignment") or {}), "incomplete_rows": "exclude"}}
            definition = effective
            products = self._collection_data(owner, study, definition, end=through_date, for_dataset=True)
            observations, refs = daily_model_table(definition, products)
            if summary_codes:
                report = {key: products[key] for key in ("report_summaries", "missing_report_indicators")}
        datasets = self.runtime.datasets
        content = datasets.prepare(owner, definition, source_ids, observations, data_kind, study_id=study_id,
                                   **({"window_sources": growth_sources} if growth_sources is not None else {}),
                                   select_observation_sources=use_collection_tasks and observations is not None)
        if study["context_json"].get("business_binding"):
            content["business_context"] = study["context_json"]["business_context"]
            content["geometry"] = study["context_json"]["geometry"]
            content["sampling_points"] = study["context_json"]["sampling_points"]
        if through_date is not None:
            content["collection_through_date"] = through_date.isoformat()
        if use_collection_tasks:
            content["sampling_observations"] = products["daily"]
        if use_collection_tasks and products.get("alignment_evidence"):
            from .observation_alignment import finalize_evidence

            evidence, refs = finalize_evidence(products["alignment_evidence"], content["observations"])
            if default_same_day:
                evidence["policy_source"] = "default_same_day"
                used_sources = {(entry["variable_code"], entry["source_date"], submission_id)
                                for entry in evidence["values"] for submission_id in entry["submission_ids"]}
                content["sampling_observations"] = [
                    row for row in products["daily"]
                    if any((row["variable_code"], row["business_date"], ref) in used_sources
                           for ref in row["submission_ids"])
                ]
            content["observation_alignment"] = evidence
        if use_collection_tasks and products.get("collection_lineage"):
            from .datasets import record_key

            included = {record_key(row) for row in content["observations"]["rows"]}
            content["collection_lineage"] = {**products["collection_lineage"], "values": [
                {**value, "adoption_paths": [{**path, "study_id": str(study_id)} for path in value["adoption_paths"]]}
                for value in products["collection_lineage"]["values"] if record_key(value["target"]) in included]}
        if refs:
            content["collection_submission_ids"] = refs
        if report:
            content["collection_report"] = report
        allowed = {identity_sha256(entry["object"]) for entry in study["context_json"]["objects"]}
        if any(identity_sha256(row["object"]) not in allowed or not
               study["observation_start"] <= date.fromisoformat(row["business_date"]) <= study["observation_end"]
               for row in content["observations"]["rows"]):
            raise ValueError("Dataset observations are outside the applied study scope")
        validate_sample_scope(study, content["observations"])
        from .contracts.research.variables import StudyContext

        context = study["context_json"]
        for key in ("scientific_contexts", "field_units"):
            if context.get(key):
                content[key] = context[key]
        if set(StudyContext.model_fields) <= context.keys():
            content["scientific_contexts"] = [StudyContext.model_validate(
                {key: context[key] for key in StudyContext.model_fields}).model_dump(mode="json")]
        if growth_sources is not None:
            from .potato_growth import build_growth

            content["exploration"] = build_growth(definition, study, content, growth_sources)
        return study, content

    def read_dataset(self, owner: VerifiedPrincipal, study_id: UUID, dataset_id: UUID) -> dict:
        """通过本实例查证样本和来源，不公开内部采集凭据。"""
        row = self.runtime.datasets.store.read(owner, dataset_id)
        if row["study_id"] != study_id:
            raise LookupError("Research study dataset was not found")
        content = row["content_json"]
        if content.get("training_scope"):
            from .training_scope import resolve_dataset_sources

            resolve_dataset_sources(self, owner, study_id, content)
        return {"dataset_snapshot_id": dataset_id, "sha256": row["content_sha256"],
                **{key: content[key] for key in ("prediction_input", "prediction_mode", "source_label",
                   "external_validation", "asset_lineage") if key in content},
                **{key: content[key] for key in ("overview", "dataset_summary", "independent_test", "training_scope", "exploration", "source_snapshot_ids", "data_kind", "observations", "collection_submission_ids", "collection_report", "business_context", "geometry", "sampling_points", "observation_alignment", "excluded_source_rows", "collection_through_date", "scientific_contexts", "collection_lineage", "field_units", "sampling_observations")
                   if key in content}}

    def run(self, owner: VerifiedPrincipal, study_id: UUID, body: StudyExecution, key: str,
            *, transaction: DesignTransaction | None = None) -> dict:
        """读取冻结版本和本实例数据集，并登记可回查的运行。"""
        study, version = self.applied(owner, study_id, for_execution=True)
        digest = identity_sha256({"study_id": str(study_id), **body.model_dump(mode="json")})
        request_key = "study:" + identity_sha256([str(study_id), key])
        dataset = self.runtime.datasets.store.read(owner, body.dataset_snapshot_id, transaction=transaction)
        if dataset["study_id"] != study_id:
            raise DesignConflict("Dataset belongs to a different research study")
        content = dataset["content_json"]
        if body.operation in {"train", "calibrate"} and (study["context_json"].get("dataset_role") == "independent_test" or content.get("independent_validation")):
            raise ValueError("Independent test data cannot enter model fitting")
        if body.operation in {"train", "calibrate"} and content.get("prediction_input"):
            raise ValueError("Prediction input snapshots cannot enter model fitting")
        from .training_scope import resolve_dataset_sources

        sources = resolve_dataset_sources(self, owner, study_id, content)
        if content.get("training_scope") and body.operation == "train":
            request_key, digest = scope_training_identity(study_id, content, body.include_training_diagnostics)
        prior = self.runtime.store.replay(owner, study["design_id"], request_key, digest, transaction=transaction)
        if prior is not None:
            return prior
        definition = content["training_scope"]["definition"] if content.get("training_scope") else version["definition"]["research_plan"]
        prepared = prepare_observations(
            definition, body.operation, ObservationTable.model_validate(content["observations"]), content["data_kind"],
            owner.subject, execution_profiles, source_snapshots=sources,
            exploration=content.get("exploration"),
            alignment_evidence=content.get("observation_alignment"),
            scientific_contexts=content.get("scientific_contexts", ()),
            field_units=content.get("field_units", ()), sampling_observations=content.get("sampling_observations", ()),
        )
        payload = {**prepared.payload, "version_id": str(study["design_version_id"]),
                   "dataset_snapshot_id": str(body.dataset_snapshot_id), "request_sha256": digest}
        if body.include_training_diagnostics:
            from .runtime.training_diagnostics import enable_training_diagnostics

            enable_training_diagnostics(payload)
        result = self.runtime.store.enqueue(owner, study["design_id"], study["design_version_id"],
                                          body.operation, request_key, payload, study_id=study_id,
                                          dataset_snapshot_id=body.dataset_snapshot_id, transaction=transaction,
                                          frozen_observations=content["observations"])
        return result

    def read_run(self, owner: VerifiedPrincipal, study_id: UUID, run_id: UUID) -> dict:
        """读取本实例的运行，拒绝把同企业其他实例的运行当成本实例证据。"""
        run = self.runtime.read_run(owner, run_id, study_id=study_id)
        if run.get("dataset_snapshot_id"):
            content = self.runtime.datasets.resolve(owner, run["dataset_snapshot_id"])
            if content.get("training_scope"):
                from .training_scope import resolve_dataset_sources

                resolve_dataset_sources(self, owner, study_id, content)
        return run

    def predict(self, owner: VerifiedPrincipal, study_id: UUID, body: StudyPredictionRequest, key: str) -> dict:
        """在当前授权实例封存独立预测因素，模型与样本范围分别核对。"""
        study, version = self.applied(owner, study_id, for_execution=True)
        model = self.runtime.store.model(owner, body.model_id)
        training = self.runtime.store.read(owner, model["run_id"])
        if training["design_version_id"] != study["design_version_id"]:
            raise ValueError("Prediction model belongs to a different study design version")
        digest = identity_sha256({"study_id": str(study_id), **body.model_dump(mode="json")})
        request_key = "study:" + identity_sha256([str(study_id), key])
        previous = self.runtime.store.replay(owner, study["design_id"], request_key, digest)
        if previous is not None:
            return previous
        if body.prediction_mode == "manual_scenario":
            content = {"format": "research_dataset_v2", "data_kind": "scenario",
                       "observations": body.observations.sealed(), "source_snapshot_ids": []}
            require_dates_after_cutoff(content["observations"], model["model_json"])
        elif body.prediction_mode == "asset_pool_auto":
            content = asset_application_data(self.runtime, owner, model["model_json"]["plan"], body.target_site_ids,
                                             body.start_date, body.end_date, validation=False,
                                             model_json=model["model_json"])
        elif body.dataset_snapshot_id is not None:
            row = self.runtime.datasets.store.read(owner, body.dataset_snapshot_id)
            if row["study_id"] != study_id:
                raise ValueError("Prediction dataset belongs to a different study")
            content = row["content_json"]
            if content.get("prediction_mode") or content.get("external_validation"):
                raise ValueError("Model application inputs cannot be reused as observed datasets")
        else:
            content = self.runtime.datasets.prepare(
                owner, version["definition"]["research_plan"], body.source_snapshot_ids,
                body.observations, body.data_kind, study_id=study_id,
            )
        if not body.prediction_mode:
            if has_collection_scope(study["context_json"]) and content["data_kind"] != "user_supplied":
                raise ValueError("Business prediction requires observed or authorized source data")
            validate_sample_scope(study, content["observations"])
        source_ids = tuple(UUID(value) for value in content["source_snapshot_ids"])
        prepared = prepare_prediction(
            model, ObservationTable.model_validate(content["observations"]), content["data_kind"], owner.subject,
            profiles(), self.runtime.sources.resolve(owner, source_ids, study_id=study_id),
        )
        if body.dataset_snapshot_id is None:
            content = {**content, "prediction_input": True}
        return self.enqueue_prediction(owner, study, content, prepared.payload, request_key, digest)

    def enqueue_prediction(self, owner: VerifiedPrincipal, study: dict, content: dict, inputs: dict,
                           request_key: str, digest: str) -> dict:
        """在同一授权事务中封存本次推理输入及队列任务，不改动原模型与训练资料。"""
        study_id = study["study_id"]
        content = {**content, **{k: inputs[k] for k in ("prediction_mode", "source_label") if k in inputs}}
        if "asset_lineage" in content:
            inputs = {**inputs, "asset_lineage": content["asset_lineage"]}
        with self.runtime.designs.store.transaction(owner) as tx:
            dataset = self.runtime.datasets.store.save(owner, study["design_id"], content,
                                                       transaction=tx, study_id=study_id)
            payload = {**inputs, "dataset_snapshot_id": str(dataset["dataset_id"]), "request_sha256": digest}
            return self.runtime.store.enqueue(owner, study["design_id"], study["design_version_id"], "predict",
                                              request_key, payload, transaction=tx, study_id=study_id,
                                              dataset_snapshot_id=dataset["dataset_id"])

    def save_model(self, owner: VerifiedPrincipal, study_id: UUID, run_id: UUID, name: str) -> dict:
        """登记本实例训练的模型并回读原始运行。"""
        self.read_run(owner, study_id, run_id)
        row = self.runtime.store.save_model(owner, run_id, name)
        return self.runtime.store.model(owner, row["model_id"])
