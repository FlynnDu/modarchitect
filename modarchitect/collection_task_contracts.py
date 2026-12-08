# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:37
# @Author  : Codex
# @File    : collection_task_contracts.py
"""人工任务的纯绑定与科学录入合同，所有入口及事务内采用共用同一验证器。"""

from datetime import date, datetime, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator
from pydantic import (
    AwareDatetime,
    Field,
    field_validator,
    model_serializer,
    model_validator,
)

from .collection_quality import validate_record_fields
from .collection_forms import (
    EntryFormat,
    LEGACY_ENTRY,
    RESULT_ENTRY,
    entry_form,
    validate_form_record,
)
from .collection_schedule import (
    date_allowed,
    planned_growth_stage,
    manual_collection_window,
    observation_business_date,
)
from .contracts.model_center.components import Code, Contract, Text
from .contracts.research.variables import Finite, Variable
from .runtime.contracts import ObjectReference
from .contracts.research.business_context import (
    BusinessName,
    collection_collector,
    collection_points,
)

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
    measurements: Annotated[
        dict[Code, Measurement], Field(min_length=1, max_length=100)
    ]
    context: Annotated[dict[Code, Text], Field(max_length=100)] = Field(
        default_factory=dict
    )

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
    measurements: Annotated[
        dict[Code, Measurement], Field(min_length=1, max_length=100)
    ]
    context: Annotated[dict[Code, Text], Field(max_length=100)] = Field(
        default_factory=dict
    )

    @field_validator("observed_on", mode="before")
    @classmethod
    def exact_date(cls, value):
        """日期协议不接受时间戳、数字纪元或隐式截掉时分秒。"""
        if type(value) is date:
            return value
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError(
                "Actual collection date must use YYYY-MM-DD without a timestamp"
            )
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
    observations: Annotated[
        tuple[Observation, ...], Field(min_length=1, max_length=200)
    ]
    entry_format: EntryFormat = LEGACY_ENTRY

    @model_validator(mode="after")
    def date_entry_format(self):
        """日期录入只用于最终值协议，旧原始测量仍保留原时刻和证据合同。"""
        if self.entry_format != RESULT_ENTRY and any(
            isinstance(row, DateTaskObservation) for row in self.observations
        ):
            raise ValueError("Date-only observations require indicator_results_v1")
        return self


def _scope(
    study: dict, rule: dict, body: CollectionTaskRequest, *, require_stage=True
) -> dict:
    """按规则核验日历和当前实例的地块及点位归属。"""
    if not date_allowed(rule, body.business_date):
        raise ValueError(
            "Collection task date does not match the frozen sampling schedule"
        )
    context = study["context_json"]
    obj = next(
        (
            item["object"]
            for item in context["objects"]
            if item["object"]["field_ref"] == body.field_ref
        ),
        None,
    )
    if obj is None:
        raise ValueError("Collection task field is outside the applied study")
    if (context.get("application_origin") or {}).get("field_assignments"):
        from .contracts.research.application_access import require_assigned_collection

        require_assigned_collection(
            context["application_origin"]["field_assignments"],
            body.field_ref,
            body.variety_no,
            season_ref=obj["season_ref"],
            collector_ref=body.collector_ref,
        )
    if (
        context.get("business_binding")
        and body.variety_no != context["business_binding"]["crop_variety_no"]
    ):
        raise ValueError("Collection variety differs from the frozen business binding")
    if context.get("crop_variety_no") and body.variety_no != context["crop_variety_no"]:
        raise ValueError("Collection variety differs from the published research plan")
    collector = collection_collector(context, rule, body.point_ref)
    if collector is not None and body.collector_ref != collector:
        raise ValueError(
            "Collection personnel differ from the frozen location assignment"
        )
    if rule["unit_kind"] in {"point", "plant", "quadrat"}:
        if not any(
            point["point_ref"] == body.point_ref
            for point in collection_points(context, rule, obj)
        ):
            raise ValueError(
                "Collection task requires an authorized sampling point for this field"
            )
    elif body.point_ref is not None:
        raise ValueError("Field-season collection does not accept a sampling point")
    if rule["unit_kind"] in {"plant", "quadrat"}:
        if body.sample_ref is None:
            raise ValueError(
                "Plant and quadrat collection require the actual sample reference"
            )
    elif body.sample_ref is not None:
        raise ValueError(
            "This collection scale does not accept an additional sample reference"
        )
    stage = body.growth_stage
    stages = rule.get("growth_stages")
    planned = planned_growth_stage(context, rule, body.business_date)
    if (
        require_stage
        and stages
        and (
            (stage is None and planned is None)
            or (stage is not None and stage.code not in stages["stage_codes"])
        )
    ):
        raise ValueError(
            "Collection task requires evidence of a permitted growth stage for this date"
        )
    scope = {"object": obj, "point_ref": body.point_ref, "variety_no": body.variety_no}
    if body.collector_ref is not None:
        scope["collector_ref"] = body.collector_ref
    from .contracts.research.business_context import collection_repeat

    repeat = collection_repeat(context, rule, body.point_ref)
    if repeat is not None:
        scope["repeat_ref"] = repeat
    if context.get("business_binding"):
        scope.update(
            business_context=context["business_context"], geometry=context["geometry"]
        )
        if body.point_ref is not None:
            scope["sampling_geometry"] = next(
                point["geometry"]
                for point in context["sampling_points"]
                if point["point_ref"] == body.point_ref
            )
    if body.sample_ref is not None:
        scope["sample_ref"] = body.sample_ref
    if stage is not None:
        scope["growth_stage"] = stage.model_dump(mode="json")
    elif planned is not None:
        scope["planned_growth_stage"] = planned
    return scope


def _validate_records(
    rule: dict, business_date: date, body: CollectionSubmission
) -> list[dict]:
    """在写入前校验全批记录、量纲、有效范围和实际测量证据。"""
    if rule.get("entry_protocol") == "date_results_v1" and (
        body.entry_format != RESULT_ENTRY
        or any(not isinstance(row, DateTaskObservation) for row in body.observations)
    ):
        raise ValueError(
            "This collection task requires date_results_v1: indicator_results_v1 with observed_on only"
        )
    indicators = {item["field_code"]: item for item in rule["indicators"]}
    variables = {
        field: Variable.model_validate(item["variable"])
        for field, item in indicators.items()
    }
    validators = {
        field: Draft202012Validator(item["validation_schema"])
        for field, item in indicators.items()
    }
    record_refs = set()
    now = datetime.now(timezone.utc)
    window = manual_collection_window(rule, business_date)
    first = date.fromisoformat(window["start_date"]) if window else business_date
    last = date.fromisoformat(window["end_date"]) if window else business_date
    observed_days = {
        observation_business_date(row.model_dump(mode="json"))
        for row in body.observations
    }
    if window and len(observed_days) != 1:
        raise ValueError(
            "One collection occurrence must contain observations from one actual sampling date"
        )
    records = []
    for row in body.observations:
        if row.record_ref in record_refs:
            raise ValueError(
                "Collection submission contains a repeated business record"
            )
        record_refs.add(row.record_ref)
        record = row.model_dump(mode="json")
        actual_day = observation_business_date(record)
        future = (
            row.observed_at > now
            if isinstance(row, TaskObservation)
            else actual_day > now.astimezone(BUSINESS_ZONE).date()
        )
        if future or not first <= actual_day <= last:
            raise ValueError(
                "Collection observation is outside its assigned business date or completion window"
            )
        if rule.get("form_contract") or body.entry_format == RESULT_ENTRY:
            form = entry_form(rule, body.entry_format)
            values, raw = validate_form_record(
                form, record["measurements"], row.context
            )
            record["measurements"] = {
                field: {"value": values[field], "unit": variables[field].unit}
                for field in indicators
            }
            support = {
                field: value for field, value in raw.items() if field not in indicators
            }
            if support:
                record["support_measurements"] = support
            if body.entry_format == RESULT_ENTRY:
                record.update(
                    entry_format=RESULT_ENTRY, entry_contract_sha256=form["sha256"]
                )
        else:
            if row.context:
                raise ValueError(
                    "This historical collection rule does not accept form context"
                )
            validate_record_fields(indicators, row.record_ref, row.measurements)
        for field, measurement in record["measurements"].items():
            if measurement["unit"] != variables[field].unit:
                raise ValueError("Incorrect unit for collection field %s" % field)
            variables[field].validate_value(measurement["value"])
            if not validators[field].is_valid(measurement["value"]):
                raise ValueError(
                    "Collection field %s violates its frozen form validation" % field
                )
            if (
                body.entry_format == LEGACY_ENTRY
                and indicators[field]["requirement"]["method"]["evidence_required"]
                and not row.evidence_refs
            ):
                raise ValueError(
                    "Collection field %s requires measurement evidence" % field
                )
        if (
            rule.get("archive") is not None
            and rule.get("entry_protocol") == "date_results_v1"
        ):
            # PostgreSQL JSONB与NUMERIC均不保留负零；仅新实体协议在封存前规范化，旧回执不重算。
            for measurement in record["measurements"].values():
                if (
                    isinstance(measurement["value"], float)
                    and measurement["value"] == 0
                ):
                    measurement["value"] = 0.0
        records.append(record)
    return records
