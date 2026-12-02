# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:09
# @Author  : Codex
# @File    : collection_tasks.py
"""按实施实例冻结人工采样规则并验收观测任务。"""

from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator
from pydantic import AwareDatetime, Field, field_validator, model_serializer, model_validator

from .collection_catalog import CollectionIndicator, CollectionResolutionRequest, IndicatorSelection, plan_item_refs, resolve_collection_items
from .collection_archives import archive_item, require_archive_context
from .collection_quality import validate_record_fields
from .collection_forms import EntryFormat, LEGACY_ENTRY, RESULT_ENTRY, entry_form, freeze_form, validate_form_record
from .collection_execution import execution_rows
from .collection_schedule import date_allowed, schedule_windows, planned_growth_stage, manual_interval, collection_dates, manual_collection_window, observation_business_date
from .contracts.enterprise.identity import VerifiedPrincipal
from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Code, Contract, Text
from .contracts.research.collection_settings import PlannedCollectionItem, StageSubset, ManualCompletionWindow
from .contracts.research.plans import CollectionRequirement
from .contracts.research.variables import Finite, Variable
from .persistence.collection_catalog_store import CollectionCatalogStore
from .persistence.collection_task_store import CollectionTaskStore
from .persistence.design_store import DesignConflict
from .runtime.contracts import ObjectReference
from .studies import ResearchStudies
from .system_inputs import resolve_input
from .contracts.research.business_context import BusinessContext, BusinessName, aligned_collection_start, collection_collector, collection_points, collection_season, has_collection_scope


BUSINESS_ZONE = ZoneInfo("Asia/Shanghai")


class ObservedGrowthStage(Contract):
    """受信业务端为该地块和任务日期确认的物候及观测证据引用。"""

    code: Code
    evidence_ref: Text


class CollectionTaskRequest(Contract):
    """由业务端以已冻结的规则和授权对象发起一天的采集。"""

    rule_code: Code
    field_ref: Text
    point_ref: Text | None = None
    sample_ref: Text | None = None
    variety_no: Text
    business_date: date
    growth_stage: ObservedGrowthStage | None = None
    collector_ref: BusinessName | None = None

    @model_serializer(mode="wrap")
    def original_fields(self, handler) -> dict:
        """历史未指定人员的请求保留原幂等摘要。"""
        result = handler(self)
        if self.collector_ref is None:
            result.pop("collector_ref", None)
        return result


class Measurement(Contract):
    """提交实际数值及明确单位，不在验收时隐式换算。"""

    value: Finite
    unit: Text


class TaskObservation(Contract):
    """一次真实观测保留业务记录引用和采集证据。"""

    record_ref: Text
    observed_at: AwareDatetime
    evidence_refs: Annotated[tuple[Text, ...], Field(max_length=20)] = ()
    measurements: Annotated[dict[Code, Measurement], Field(min_length=1, max_length=100)]
    context: Annotated[dict[Code, Text], Field(max_length=100)] = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def serialize_observation(self, handler) -> dict:
        """未使用附加表单证据的旧记录保持原摘要。"""
        result = handler(self)
        if not self.context:
            result.pop("context", None)
        return result


class DateTaskObservation(Contract):
    """最终指标仅记录真实采集日期，不伪造时刻或可选补充证据。"""

    record_ref: Text
    observed_on: date
    measurements: Annotated[dict[Code, Measurement], Field(min_length=1, max_length=100)]
    context: Annotated[dict[Code, Text], Field(max_length=100)] = Field(default_factory=dict)

    @field_validator("observed_on", mode="before")
    @classmethod
    def exact_date(cls, value):
        """日期协议不接受时间戳、数字纪元或隐式截掉时分秒。"""
        if type(value) is date:
            return value
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Actual collection date must use YYYY-MM-DD without a timestamp")
        return value

    @model_serializer(mode="wrap")
    def serialize_observation(self, handler) -> dict:
        """空附加字段不进入新日期回执，保留真实记录身份和测量值。"""
        result = handler(self)
        if not self.context:
            result.pop("context", None)
        return result


Observation = TaskObservation | DateTaskObservation


class CollectionSubmission(Contract):
    """一次完整验收可包含多条独立来源记录。"""

    object: ObjectReference
    point_ref: Text | None = None
    sample_ref: Text | None = None
    variety_no: Text
    observations: Annotated[tuple[Observation, ...], Field(min_length=1, max_length=200)]
    entry_format: EntryFormat = LEGACY_ENTRY

    @model_validator(mode="after")
    def date_entry_format(self):
        """日期录入只用于最终值协议，旧原始测量仍保留原时刻和证据合同。"""
        if self.entry_format != RESULT_ENTRY and any(isinstance(row, DateTaskObservation) for row in self.observations):
            raise ValueError("Date-only observations require indicator_results_v1")
        return self


class TaskIndicator(CollectionIndicator):
    """任务下达时使用的准确量纲、测量规程和表单验收规则。"""

    requirement: CollectionRequirement
    variable: Variable
    validation_schema: dict[str, object]


class CollectionPlanRule(Contract):
    """一个表单和观测尺度下可共同执行的采样日历。"""

    rule_code: Code
    item_code: str
    item_version: str
    form_code: str
    form_version: str
    display_name: str
    unit_kind: Literal["point", "plant", "quadrat", "field_season"]
    window_start: date
    window_end: date
    interval_days: int | None
    local_time: str | None = None
    completion_window: ManualCompletionWindow | None = None
    entry_protocol: Literal["date_results_v1"] | None = None
    assignment: str | None = None
    collector_ref: str | None = None
    use: Literal["model", "report"] | None = None
    indicators: tuple[TaskIndicator, ...]
    growth_stages: StageSubset | None = None
    form_contract: dict | None = None
    execution_evidence: dict | None = None
    execution_windows: tuple[dict, ...] | None = None

    @model_serializer(mode="wrap")
    def serialize_rule(self, handler) -> dict:
        """无阶段约束的历史冻结规则保持原格式。"""
        result = handler(self)
        if self.growth_stages is None:
            result.pop("growth_stages", None)
        if self.form_contract is None:
            result.pop("form_contract", None)
        if self.execution_evidence is None:
            result.pop("execution_evidence", None)
        if self.execution_windows is None:
            result.pop("execution_windows", None)
        if self.completion_window is None:
            result.pop("completion_window", None)
        if self.entry_protocol is None:
            result.pop("entry_protocol", None)
        return result


class CollectionPlanView(Contract):
    """已确认并冻结的人工采样安排。"""

    study_id: UUID
    design_id: UUID
    design_version_id: UUID
    rules: tuple[CollectionPlanRule, ...]
    created_at: datetime


class SubmissionReference(Contract):
    """可回查本次完成状态的验收回执标识。"""

    submission_id: UUID
    submitted_at: datetime


class CollectionTaskView(Contract):
    """冻结规则、对象和当天任务状态。"""

    task_id: UUID
    study_id: UUID
    business_date: date
    object: ObjectReference
    point_ref: str | None
    sample_ref: str | None = None
    variety_no: str
    rule: CollectionPlanRule
    entry_form: dict
    status: Literal["pending", "completed"]
    submission: SubmissionReference | None
    growth_stage: ObservedGrowthStage | None = None
    business_context: BusinessContext | None = None
    planned_growth_stage: dict | None = None
    geometry: dict | None = None
    sampling_geometry: dict | None = None
    collector_ref: str | None = None
    collection_window: dict | None = None

    @model_serializer(mode="wrap")
    def serialize_task(self, handler) -> dict:
        """无阶段实测引用的历史任务保持原格式。"""
        result = handler(self)
        if self.growth_stage is None:
            result.pop("growth_stage", None)
        if self.sample_ref is None:
            result.pop("sample_ref", None)
        for key in ("business_context", "geometry", "sampling_geometry", "collector_ref", "planned_growth_stage", "collection_window"):
            if getattr(self, key) is None:
                result.pop(key, None)
        return result


class CollectionSubmissionView(Contract):
    """通过验收的实际记录数及回执身份。"""

    submission_id: UUID
    task_id: UUID
    accepted_records: int
    status: Literal["completed"]
    business_context: BusinessContext | None = None

    @model_serializer(mode="wrap")
    def serialize_reference(self, handler) -> dict:
        """新回执携带冻结业务关联，旧回执保持原格式。"""
        result = handler(self)
        if self.business_context is None:
            result.pop("business_context", None)
        return result


def _required_measurements(definition: dict) -> dict:
    """以方案中冻结的手工来源身份查找目录键和科学变量。"""
    variables = {row["code"]: Variable.model_validate(row) for row in definition["variables"]}
    result = {}
    for raw in definition["collection_requirements"]:
        if raw["source"] != "manual":
            continue
        requirement = CollectionRequirement.model_validate(raw)
        binding = requirement.catalog_binding
        if binding is None:
            raise ValueError("Manual requirement %s has no supported collection contract" % requirement.code)
        entry = resolve_input(binding.model_dump(mode="json"), requirement.method.model_dump(mode="json"))
        if entry["category"] != "manual" or entry["unit_kind"] != requirement.unit_kind or entry["key"] in result:
            raise ValueError("Manual requirement %s does not identify a unique observation" % requirement.code)
        variable = variables[requirement.variable_code]
        if variable.code != entry["variable"]["code"] or variable.unit != entry["variable"]["unit"] or variable.value_type != "number":
            raise ValueError("Manual requirement %s differs from the numeric catalog definition" % requirement.code)
        result[entry["key"]] = (requirement, variable)
    if not result:
        raise ValueError("This study has no manual collection requirements")
    return result


def _freeze_rules(catalog: CollectionCatalogStore, study: dict, definition: dict) -> list[dict]:
    """用同一目录归组，以表单和实际观测尺度及采样日历形成执行规则。"""
    requirements = _required_measurements(definition)
    if len(requirements) > 100:
        raise ValueError("Study has too many manual collection requirements")
    crop_code = study["context_json"]["objects"][0]["object"]["crop_code"]
    rows = execution_rows(catalog.read(requirements), study["context_json"])
    configured = definition.get("collection_plan")
    settings_by_item = {item["item_code"]: item for item in configured or ()}
    if configured is not None:
        rows = [row for row in rows if row["item_code"] in settings_by_item
                and row["item_version"] == settings_by_item[row["item_code"]]["item_version"]]
    request = CollectionResolutionRequest(crop_code=crop_code, indicators=tuple(
        IndicatorSelection(key=key, source_binding=requirement.catalog_binding)
        for key, (requirement, _) in requirements.items()
    ), item_refs=plan_item_refs(definition))
    resolution = resolve_collection_items(rows, request)
    if resolution.unresolved:
        raise ValueError("Manual collection mapping is unavailable for %s" % resolution.unresolved[0].key)

    form_fields = {
        (row["item_code"], row["item_version"], row["catalog_key"], row["field_code"], row["source_sha256"], row["unit_kind"]): row
        for row in rows if row["eligible_for_new_plan"]
    }
    season_start, season_end = collection_season(study["context_json"])
    report_codes = {item["variable_code"] for item in (definition.get("report") or {}).get("summaries") or ()}
    grouped = {}
    for category in resolution.categories:
        for item in category.items:
            settings = settings_by_item.get(item.item_code, {})
            if settings.get("enabled") is False:
                continue
            if archive_item(item.item_code, item.item_version) is not None:
                require_archive_context(study["context_json"])
            if item.legacy_field_scope:
                raise ValueError("Potato field sampling requires the supported point and quadrat observation versions")
            configured_rule = PlannedCollectionItem.model_validate({
                "item_code": item.item_code, "item_version": item.item_version, **settings,
            })
            if item.archive is not None and configured_rule.completion_window is None:
                raise ValueError("Structured manual collection requires an all-day completion window")
            window = configured_rule.execution_window
            stages = configured_rule.growth_stages
            selected_stages = stages if isinstance(stages, StageSubset) else None
            if item.requires_tuber_formation and selected_stages is None:
                raise ValueError("Potato tuber dry matter needs approved tuber formation stages before task execution")
            for indicator in item.indicators:
                requirement, variable = requirements[indicator.key]
                form = form_fields.get((item.item_code, item.item_version, indicator.key, indicator.field_code,
                                        indicator.source_binding.contract_sha256, indicator.unit_kind))
                if (item.is_automatic or indicator.planning_status != "selectable"
                        or form is None or form["unit_code"] != variable.unit
                        or indicator.mapping_kind != ("derived" if form["read_only"] else "direct")):
                    raise ValueError("Collection mapping is not approved for execution for %s" % indicator.key)
                anchor = season_start + timedelta(days=requirement.start_offset_days)
                end = season_end if requirement.end_offset_days is None else (
                    season_start + timedelta(days=requirement.end_offset_days)
                )
                if not season_start <= anchor <= end <= season_end:
                    raise ValueError("Collection rule %s is outside the authorized season" % requirement.code)
                start = max(anchor, study["observation_start"])
                end = min(end, study["observation_end"])
                if window:
                    start, end = max(start, window.start_date), min(end, window.end_date)
                interval = manual_interval(definition, settings, requirement.interval_days)
                if interval is not None and definition.get("observation_windows") is None:
                    start = aligned_collection_start(study["context_json"], anchor, start, interval, window.start_date if window else None)
                if start > end:
                    raise ValueError("指标“%s”的采集计划与实际种植周期（%s 至 %s）没有可执行日期，请核对该项计划和真实的播种、收获日期。" % (variable.name, season_start, season_end))
                windows = schedule_windows(definition, study["context_json"], settings, start, end, align_manual=True)
                if windows:
                    start = date.fromisoformat(windows["execution_windows"][0]["start_date"])
                    end = date.fromisoformat(windows["execution_windows"][-1]["end_date"])
                schedule = {
                    "item_code": item.item_code, "item_version": item.item_version,
                    "form_code": item.form_code, "form_version": item.form_version,
                    "display_name": item.display_name, "unit_kind": indicator.unit_kind,
                    "window_start": start.isoformat(), "window_end": end.isoformat(),
                    "interval_days": interval,
                    **windows,
                    **{key: settings[key] for key in ("local_time", "assignment", "collector_ref", "completion_window") if key in settings},
                    **({"entry_protocol": "date_results_v1"} if settings.get("completion_window") is not None else {}),
                }
                if item.archive is not None:
                    schedule["archive"] = item.archive.model_dump(mode="json")
                if form.get("execution_evidence"):
                    schedule["execution_evidence"] = form["execution_evidence"]
                if interval is not None:
                    collection_dates(schedule)
                if report_codes:
                    schedule["use"] = "report" if requirement.variable_code in report_codes else "model"
                if selected_stages is not None:
                    schedule["growth_stages"] = selected_stages.model_dump(mode="json")
                code = "manual_" + identity_sha256(schedule)
                grouped.setdefault(code, {"rule_code": code, **schedule, "indicators": []})["indicators"].append({
                    **indicator.model_dump(mode="json"),
                    "requirement": requirement.model_dump(mode="json"), "variable": variable.model_dump(mode="json"),
                    "validation_schema": form["validation_schema"],
                })
    for rule in grouped.values():
        fields = [item["field_code"] for item in rule["indicators"]]
        if len(fields) != len(set(fields)):
            raise ValueError("Manual indicators share an ambiguous form field")
        grouped_forms = [row["validation_rules"] for row in rows
                         if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"])]
        if len({identity_sha256(value) for value in grouped_forms}) != 1:
            raise ValueError("Collection item form quality rules differ across its indicator mappings")
        form_rules = grouped_forms[0]
        rule["form_contract"] = freeze_form(rule["form_code"], rule["form_version"], rule["unit_kind"],
                                            rule["indicators"], form_rules)
    return list(grouped.values())


def _rule(plan: dict, rule_code: str) -> dict:
    """仅采用该实例自身已冻结的采样规则。"""
    rule = next((item for item in plan["rules"] if item["rule_code"] == rule_code), None)
    if rule is None:
        raise LookupError("Collection rule was not found")
    return rule


def _scope(study: dict, rule: dict, body: CollectionTaskRequest) -> dict:
    """按规则核验日历和当前实例的地块及点位归属。"""
    if not date_allowed(rule, body.business_date):
        raise ValueError("Collection task date does not match the frozen sampling schedule")
    context = study["context_json"]
    obj = next((item["object"] for item in context["objects"] if item["object"]["field_ref"] == body.field_ref), None)
    if obj is None:
        raise ValueError("Collection task field is outside the applied study")
    if (context.get("application_origin") or {}).get("field_assignments"):
        from .contracts.research.application_access import require_assigned_collection

        require_assigned_collection(context["application_origin"]["field_assignments"], body.field_ref, body.variety_no,
                                    season_ref=obj["season_ref"], collector_ref=body.collector_ref)
    if context.get("business_binding") and body.variety_no != context["business_binding"]["crop_variety_no"]:
        raise ValueError("Collection variety differs from the frozen business binding")
    if context.get("crop_variety_no") and body.variety_no != context["crop_variety_no"]:
        raise ValueError("Collection variety differs from the published research plan")
    collector = collection_collector(context, rule, body.point_ref)
    if collector is not None and body.collector_ref != collector:
        raise ValueError("Collection personnel differ from the frozen location assignment")
    if rule["unit_kind"] in {"point", "plant", "quadrat"}:
        if not any(point["point_ref"] == body.point_ref for point in collection_points(context, rule, obj)):
            raise ValueError("Collection task requires an authorized sampling point for this field")
    elif body.point_ref is not None:
        raise ValueError("Field-season collection does not accept a sampling point")
    if rule["unit_kind"] in {"plant", "quadrat"}:
        if body.sample_ref is None:
            raise ValueError("Plant and quadrat collection require the actual sample reference")
    elif body.sample_ref is not None:
        raise ValueError("This collection scale does not accept an additional sample reference")
    stage = body.growth_stage
    stages = rule.get("growth_stages")
    planned = planned_growth_stage(context, rule, body.business_date)
    if stages and ((stage is None and planned is None) or (stage is not None and stage.code not in stages["stage_codes"])):
        raise ValueError("Collection task requires evidence of a permitted growth stage for this date")
    scope = {"object": obj, "point_ref": body.point_ref, "variety_no": body.variety_no}
    if body.collector_ref is not None:
        scope["collector_ref"] = body.collector_ref
    if context.get("business_binding"):
        scope.update(business_context=context["business_context"], geometry=context["geometry"])
        if body.point_ref is not None:
            scope["sampling_geometry"] = next(point["geometry"] for point in context["sampling_points"] if point["point_ref"] == body.point_ref)
    if body.sample_ref is not None:
        scope["sample_ref"] = body.sample_ref
    if stage is not None:
        scope["growth_stage"] = stage.model_dump(mode="json")
    elif planned is not None:
        scope["planned_growth_stage"] = planned
    return scope


def _validate_records(rule: dict, business_date: date, body: CollectionSubmission) -> list[dict]:
    """在写入前校验全批记录、量纲、有效范围和实际测量证据。"""
    if rule.get("entry_protocol") == "date_results_v1" and (
            body.entry_format != RESULT_ENTRY or any(not isinstance(row, DateTaskObservation) for row in body.observations)):
        raise ValueError("This collection task requires date_results_v1: indicator_results_v1 with observed_on only")
    indicators = {item["field_code"]: item for item in rule["indicators"]}
    variables = {field: Variable.model_validate(item["variable"]) for field, item in indicators.items()}
    validators = {field: Draft202012Validator(item["validation_schema"]) for field, item in indicators.items()}
    record_refs = set()
    now = datetime.now(timezone.utc)
    window = manual_collection_window(rule, business_date)
    first = date.fromisoformat(window["start_date"]) if window else business_date
    last = date.fromisoformat(window["end_date"]) if window else business_date
    observed_days = {observation_business_date(row.model_dump(mode="json")) for row in body.observations}
    if window and len(observed_days) != 1:
        raise ValueError("One collection occurrence must contain observations from one actual sampling date")
    records = []
    for row in body.observations:
        if row.record_ref in record_refs:
            raise ValueError("Collection submission contains a repeated business record")
        record_refs.add(row.record_ref)
        record = row.model_dump(mode="json")
        actual_day = observation_business_date(record)
        future = row.observed_at > now if isinstance(row, TaskObservation) else actual_day > now.astimezone(BUSINESS_ZONE).date()
        if future or not first <= actual_day <= last:
            raise ValueError("Collection observation is outside its assigned business date or completion window")
        if rule.get("form_contract") or body.entry_format == RESULT_ENTRY:
            form = entry_form(rule, body.entry_format)
            values, raw = validate_form_record(form, record["measurements"], row.context)
            record["measurements"] = {field: {"value": values[field], "unit": variables[field].unit} for field in indicators}
            support = {field: value for field, value in raw.items() if field not in indicators}
            if support:
                record["support_measurements"] = support
            if body.entry_format == RESULT_ENTRY:
                record.update(entry_format=RESULT_ENTRY, entry_contract_sha256=form["sha256"])
        else:
            if row.context:
                raise ValueError("This historical collection rule does not accept form context")
            validate_record_fields(indicators, row.record_ref, row.measurements)
        for field, measurement in record["measurements"].items():
            if measurement["unit"] != variables[field].unit:
                raise ValueError("Incorrect unit for collection field %s" % field)
            variables[field].validate_value(measurement["value"])
            if not validators[field].is_valid(measurement["value"]):
                raise ValueError("Collection field %s violates its frozen form validation" % field)
            if body.entry_format == LEGACY_ENTRY and indicators[field]["requirement"]["method"]["evidence_required"] and not row.evidence_refs:
                raise ValueError("Collection field %s requires measurement evidence" % field)
        if rule.get("archive") is not None and rule.get("entry_protocol") == "date_results_v1":
            # PostgreSQL JSONB与NUMERIC均不保留负零；仅新实体协议在封存前规范化，旧回执不重算。
            for measurement in record["measurements"].values():
                if isinstance(measurement["value"], float) and measurement["value"] == 0:
                    measurement["value"] = 0.0
        records.append(record)
    return records


def _task_view(task: dict, rule: dict, receipt: dict | None) -> dict:
    """用是否有不可变回执表达任务完成状态。"""
    window = manual_collection_window(rule, task["business_date"])
    return {"task_id": task["task_id"], "study_id": task["study_id"], "business_date": task["business_date"],
            **({"collection_window": window} if window else {}),
            **task["scope"], "rule": rule, "entry_form": entry_form(rule), "status": "completed" if receipt is not None else "pending",
            "submission": receipt}


class ResearchCollectionTasks:
    """复用研究实例授权和目录，为企业业务端提供人工任务入口。"""

    def __init__(self, studies: ResearchStudies):
        """连接同一研究库的目录和采集事务。"""
        self.studies = studies
        store = studies.runtime.designs.store
        self.store = CollectionTaskStore(store)
        self.catalog = CollectionCatalogStore(store.engine)

    def confirm(self, owner: VerifiedPrincipal, study_id: UUID) -> dict:
        """只以已发布方案和确权业务实例生成采样计划。"""
        study, version = self.studies.applied(owner, study_id, for_execution=True)
        if not has_collection_scope(study["context_json"]):
            raise ValueError("Manual collection requires an applied business scope")
        found = self.store.plan(owner, study_id)
        if found is not None:
            return found
        rules = _freeze_rules(self.catalog, study, version["definition"]["research_plan"])
        return self.store.save_plan(owner, study, rules)

    def plan(self, owner: VerifiedPrincipal, study_id: UUID) -> dict:
        """查询已经确认的计划，保留历史任务采用的原始版本。"""
        found = self.store.plan(owner, study_id)
        if found is None:
            raise LookupError("Collection plan was not found")
        return found

    def issue(self, owner: VerifiedPrincipal, study_id: UUID, body: CollectionTaskRequest) -> dict:
        """确认计划存在且授权未变化后下单，重复下单回读同一个任务。"""
        study, _ = self.studies.applied(owner, study_id, for_execution=True)
        plan = self.plan(owner, study_id)
        rule = _rule(plan, body.rule_code)
        task = self.store.create_task(owner, plan, body.rule_code, body.business_date, _scope(study, rule, body))
        return self.detail(owner, study_id, task["task_id"])

    def detail(self, owner: VerifiedPrincipal, study_id: UUID, task_id: UUID) -> dict:
        """读取授权范围内某一次任务和其实际状态。"""
        plan = self.plan(owner, study_id)
        task, receipt = self.store.task(owner, study_id, task_id)
        return _task_view(task, _rule(plan, task["rule_code"]), receipt)

    def submit(self, owner: VerifiedPrincipal, study_id: UUID, task_id: UUID, key: str, body: CollectionSubmission) -> dict:
        """重新核验授权，通过冻结规则后一次性登记验收回执。"""
        self.studies.applied(owner, study_id, for_execution=True)
        plan = self.plan(owner, study_id)
        task, records = self.validate_submission(owner, study_id, task_id, body, plan)
        result = self.store.submit(owner, plan, task, key, records)
        return self.submission_view(task, result)

    def validate_submission(self, owner: VerifiedPrincipal, study_id: UUID, task_id: UUID,
                            body: CollectionSubmission, plan: dict) -> tuple[dict, list[dict]]:
        """JSON和Excel共用任务范围及完整字段校验，校验阶段不写回执。"""
        task, receipt = self.store.task(owner, study_id, task_id)
        rule = _rule(plan, task["rule_code"])
        try:
            submitted_scope = body.model_dump(mode="json", include={"object", "point_ref", "variety_no"})
            if "sample_ref" in task["scope"] or body.sample_ref is not None:
                submitted_scope["sample_ref"] = body.sample_ref
            if submitted_scope != {key: task["scope"].get(key) for key in submitted_scope}:
                raise ValueError("Submission field, season, crop, sampling point or variety differs from the task")
            records = _validate_records(rule, task["business_date"], body)
            if rule.get("completion_window") is not None:
                study, _ = self.studies.applied(owner, study_id, for_execution=True)
                actual = observation_business_date(records[0])
                planned = planned_growth_stage(study["context_json"], rule, actual)
                if rule.get("growth_stages") and actual != task["business_date"] and planned is None:
                    raise ValueError("Actual sampling date requires permitted frozen growth-stage evidence")
                if planned:
                    for record in records:
                        record["planned_growth_stage"] = planned
        except ValueError as exc:
            if receipt is not None:
                raise DesignConflict("Collection task already has an accepted submission") from exc
            raise
        return task, records

    @staticmethod
    def submission_view(task: dict, result: dict) -> dict:
        """单条和批量入口返回同一成功回执。"""
        return {"submission_id": result["submission_id"], "task_id": task["task_id"],
                "accepted_records": len(result["records"]), "status": "completed",
                **({"business_context": task["scope"]["business_context"]} if task["scope"].get("business_context") else {})}
