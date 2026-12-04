# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:14
# @Author  : Codex
# @File    : study_calendar.py
"""将冻结计划展开为真实对象的日历安排，保留样本与物候等待条件。"""

from datetime import date, datetime, time, timedelta
from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator

from .contracts.research.business_context import BusinessName, aligned_collection_start, collection_points, collection_season
from .collection_archives import requires_unique_sample_per_date
from .collection_coverage import requires_location_matched_quadrat
from .collection_tasks import BUSINESS_ZONE, CollectionTaskRequest, _scope
from .collection_catalog import CollectionResolutionRequest, IndicatorSelection, plan_item_refs, resolve_collection_items
from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Code, Contract, Text
from .persistence.design_store import DesignConflict
from .collection_schedule import collection_dates, schedule_windows, manual_collection_window

RULE_VIEW_ONLY_KEYS = frozenset({"requires_unique_sample_per_date", "planned_dates"})


class CalendarBinding(Contract):
    """实际执行单元的品种、人员和独立样本，不从几何位置猜测样本。"""

    rule_code: Code
    field_ref: Text
    point_ref: Text | None = None
    variety_no: Text
    collector_ref: BusinessName
    sample_refs: Annotated[tuple[Text, ...], Field(max_length=100)] = ()
    samples_by_date: Annotated[dict[date, Annotated[tuple[Text, ...], Field(min_length=1, max_length=100)]], Field(max_length=731)] = Field(default_factory=dict)
    local_time: Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")] | None = None
    event_dates: Annotated[tuple[date, ...], Field(max_length=731)] = ()

    @model_validator(mode="after")
    def unique_members(self):
        """同一真实样本和事件日期不得重复安排。"""
        if len(set(self.sample_refs)) != len(self.sample_refs) or len(set(self.event_dates)) != len(self.event_dates):
            raise ValueError("Calendar samples and event dates must be unique")
        if self.sample_refs and self.samples_by_date or any(len(set(refs)) != len(refs) for refs in self.samples_by_date.values()):
            raise ValueError("Choose repeated samples or unique per-date sample assignments")
        return self


class ActivateCollection(Contract):
    """固定所有人工执行绑定；自动项沿准确来源和地块规则展开。"""

    bindings: Annotated[tuple[CalendarBinding, ...], Field(max_length=5000)] = ()
    auto_train: bool = True
    daily_training_time: Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")] | None = None

    @model_validator(mode="after")
    def training_schedule(self):
        """每日时刻只在开启自动训练时有效，历史缺省仍为首轮训练。"""
        if self.daily_training_time is not None and not self.auto_train:
            raise ValueError("Daily training requires automatic training")
        return self


class StageConfirmation(Contract):
    """可信业务按实际地块日提供阶段证据；阶段名称不能替代准确代码。"""

    code: Code
    evidence_ref: Text


class SourceRetry(Contract):
    """明确上次失败身份，避免未知结果的重复采集和过期请求覆盖。"""

    previous_acquisition_id: UUID


class CalendarTick(Contract):
    """只接收真实海豚实例和其逻辑调度时刻。"""

    scheduler_instance_id: Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]
    scheduled_at: datetime

    @model_validator(mode="after")
    def aware(self):
        """禁止用本机默认时区解释调度日界。"""
        if self.scheduled_at.utcoffset() is None:
            raise ValueError("Collection tick requires a timezone")
        return self


def rule_dates(rule: dict, events: tuple[date, ...] = ()) -> list[date]:
    """固定间隔沿冻结起点排列；事件型安排必须明确日期。"""
    if rule.get("acquisition_mode") == "static_reference_v2":
        return [date.fromisoformat(rule["window_start"])]
    return collection_dates(rule, events)


def automatic_rules(catalog, study: dict, definition: dict) -> list[dict]:
    """沿同一目录映射归组自动项，保留每个准确需求的执行日历。"""
    from .system_inputs import resolve_input

    requirements = [row for row in definition["collection_requirements"] if row["source"] == "third_party"]
    if not requirements:
        return []
    entries = {resolve_input(row["catalog_binding"], row["method"])["key"]: row for row in requirements}
    if len(entries) != len(requirements):
        raise ValueError("Automatic collection inputs must identify unique sources")
    request = CollectionResolutionRequest(crop_code=definition["crop_code"], indicators=tuple(
        IndicatorSelection(key=key, source_binding=row["catalog_binding"]) for key, row in entries.items()
    ), item_refs=plan_item_refs(definition))
    resolved = resolve_collection_items(catalog.read(entries), request)
    if resolved.unresolved:
        raise ValueError("Automatic collection mapping is unavailable")
    settings = {row["item_code"]: row for row in definition.get("collection_plan") or ()}
    season_start, season_end = collection_season(study["context_json"])
    anchor = season_start
    grouped = {}
    report_codes = {row["variable_code"] for row in (definition.get("report") or {}).get("summaries") or ()}
    for category in resolved.categories:
        for item in category.items:
            setting = settings.get(item.item_code, {})
            if setting.get("completion_window") is not None:
                raise ValueError("Automatic collection does not accept a manual completion window")
            if setting.get("enabled") is False:
                continue
            if not item.is_automatic or ((setting.get("growth_stages") or {}).get("mode") == "selected" and definition.get("observation_windows") is None):
                raise ValueError("Automatic source scheduling does not support observed-stage triggers")
            for indicator in item.indicators:
                if indicator.planning_status != "selectable" or not indicator.source_channel_available:
                    raise ValueError("Automatic collection mapping is not approved for execution for %s" % indicator.key)
                raw = entries[indicator.key]
                first = anchor + timedelta(days=raw["start_offset_days"])
                last = (season_end if raw["end_offset_days"] is None
                        else anchor + timedelta(days=raw["end_offset_days"]))
                window = setting.get("execution_window") or {}
                start = max(first, study["observation_start"], date.fromisoformat(window.get("start_date", "0001-01-01")))
                end = min(last, study["observation_end"], date.fromisoformat(window.get("end_date", "9999-12-31")))
                source = resolve_input(raw["catalog_binding"], raw["method"])
                temporal = source["source"]["definition"]["support"]["temporal_support"]
                interval = setting.get("interval_days") or raw["interval_days"] or (1 if temporal == "daily" else None)
                platform_daily = definition.get("collection_timing") is not None
                if platform_daily:
                    interval = 1
                if interval is None:
                    raise ValueError("Automatic collection requires a fixed interval")
                if definition.get("observation_windows") is None:
                    start = aligned_collection_start(study["context_json"], first, start, interval,
                                                     date.fromisoformat(window["start_date"]) if window else None)
                if start > end:
                    raise ValueError("Automatic collection has no date in the study window")
                windows = schedule_windows(definition, study["context_json"], setting, start, end)
                if windows:
                    start = date.fromisoformat(windows["execution_windows"][0]["start_date"])
                    end = date.fromisoformat(windows["execution_windows"][-1]["end_date"])
                rule = {"item_code": item.item_code, "item_version": item.item_version,
                        "form_code": item.form_code, "form_version": item.form_version,
                        "display_name": item.display_name, "unit_kind": "field_season",
                        "window_start": start.isoformat(), "window_end": end.isoformat(),
                        "interval_days": interval, "local_time": "02:00" if platform_daily else setting.get("local_time"),
                        **windows,
                        "use": "report" if raw["variable_code"] in report_codes else "model"}
                if temporal == "static":
                    rule.update(acquisition_mode="static_reference_v2", interval_days=None, local_time="02:00")
                key = "automatic_" + identity_sha256(rule)
                grouped.setdefault(key, {"rule_code": key, **rule, "requirements": []})["requirements"].append(raw["code"])
    return list(grouped.values())


def expand_calendar(study: dict, rules: list[dict], automatic: list[dict], body: ActivateCollection, *,
                    definition: dict | None = None) -> list[dict]:
    """完整检查绑定和预算后生成全部安排，不遗漏所选采集项或采样单元。"""
    context = study["context_json"]
    objects = {row["object"]["field_ref"]: row["object"] for row in context["objects"]}
    location_matched_quadrat = requires_location_matched_quadrat(definition) if definition is not None else False
    expected = {(rule["rule_code"], field, point["point_ref"] if point else None)
                for rule in rules for field in objects
                for point in ([None] if rule["unit_kind"] == "field_season" else
                              collection_points(context, rule, objects[field]))}
    bindings = {(row.rule_code, row.field_ref, row.point_ref): row for row in body.bindings}
    if len(bindings) != len(body.bindings) or bindings.keys() != expected:
        raise ValueError("Bind every collection rule to every required field and selected sampling unit exactly once")
    varieties, collectors = {}, {}
    by_rule = {rule["rule_code"]: rule for rule in rules}
    for binding in body.bindings:
        if varieties.setdefault(binding.field_ref, binding.variety_no) != binding.variety_no:
            raise ValueError("One field-season must use the same variety across collection rules")
        if context.get("business_binding"):
            rule = by_rule[binding.rule_code]
            assignment = (rule["item_code"], rule["item_version"], binding.field_ref, binding.point_ref)
            if collectors.setdefault(assignment, binding.collector_ref) != binding.collector_ref:
                raise ValueError("One collection item and location must have one collector across its methods")
    result = []
    for rule in rules:
        stored_rule = {key: value for key, value in rule.items() if key not in RULE_VIEW_ONLY_KEYS}
        for key in sorted(expected, key=str):
            if key[0] != rule["rule_code"]:
                continue
            binding = bindings[key]
            all_day = rule.get("completion_window") is not None
            if all_day and binding.local_time is not None:
                raise ValueError("All-day manual collection does not accept an execution time")
            clock = "00:00" if all_day else rule.get("local_time") or binding.local_time
            if clock is None or (rule.get("local_time") and binding.local_time and binding.local_time != clock):
                raise ValueError("Collection requires a time consistent with the frozen plan")
            if not context.get("business_binding") and rule.get("collector_ref") and binding.collector_ref != rule["collector_ref"]:
                raise ValueError("Collection assignment differs from the frozen collector")
            samples = binding.sample_refs
            if (rule["unit_kind"] in {"plant", "quadrat"}) != bool(samples or binding.samples_by_date):
                raise ValueError("Plant and quadrat rules require their actual sample references")
            days = rule_dates(stored_rule, binding.event_dates)
            if binding.samples_by_date and set(binding.samples_by_date) != set(days):
                raise ValueError("Per-date samples must cover every planned collection date exactly")
            if requires_unique_sample_per_date(stored_rule) and len(days) > 1:
                if samples:
                    raise ValueError("Destructive harvest rules across multiple dates require unique per-date samples via samples_by_date")
                all_samples = [sample for day in days for sample in binding.samples_by_date[day]]
                if len(set(all_samples)) != len(all_samples):
                    raise ValueError("Destructive harvest rules cannot reuse the same sample_ref across different collection dates")
            if location_matched_quadrat and stored_rule["unit_kind"] == "quadrat":
                assigned_samples = {sample for day in days for sample in (binding.samples_by_date.get(day, samples) or ())}
                if assigned_samples != {binding.point_ref}:
                    raise ValueError("Point-and-quadrat paired studies require quadrat sample_ref to match its assigned point_ref")
            for day in days:
                for sample in binding.samples_by_date.get(day, samples) or (None,):
                    request = CollectionTaskRequest(rule_code=rule["rule_code"], field_ref=binding.field_ref,
                                                    point_ref=binding.point_ref, sample_ref=sample,
                                                    variety_no=binding.variety_no, business_date=day,
                                                    collector_ref=binding.collector_ref)
                    # 只暂缓实际物候证据，其他全部范围校验仍执行原权威规则。
                    _scope(study, {**stored_rule, "growth_stages": None}, request)
                    result.append({"kind": "manual", "business_date": day,
                                   "scheduled_at": datetime.combine(day, time.fromisoformat(clock), BUSINESS_ZONE),
                                   "spec": {"rule": stored_rule, "request": request.model_dump(mode="json"),
                                            **({"collection_window": manual_collection_window(stored_rule, day)} if all_day else {}),
                                            "collector_ref": binding.collector_ref}})
                    if len(result) > 20000:
                        raise ValueError("Collection application exceeds 20000 occurrences; reduce the applied period or objects")
    for rule in automatic:
        if not rule.get("local_time"):
            raise ValueError("Automatic collection requires an explicit execution time in the collection plan")
        for obj in objects.values():
            static = rule.get("acquisition_mode") == "static_reference_v2"
            for day in ([date.fromisoformat(rule["window_start"])] if static else rule_dates(rule)):
                # 现有适配器是历史日值/静态/实际卫星场景，不能在当日结束前假称取得全天实况。
                result.append({"kind": "automatic", "business_date": day,
                               "scheduled_at": (datetime.combine(day, time.min, BUSINESS_ZONE) if static else
                                                datetime.combine(day + timedelta(days=1), time.fromisoformat(rule["local_time"]), BUSINESS_ZONE)),
                               "spec": {"rule": rule, "object": obj}})
                if len(result) > 20000:
                    raise ValueError("Collection application exceeds 20000 occurrences; reduce the applied period or objects")
    if not result:
        raise ValueError("This study has no enabled collection occurrences")
    if len(result) > 20000:
        raise ValueError("Collection application exceeds 20000 occurrences; reduce the applied period or objects")
    for row in result:
        if study["context_json"].get("business_binding"):
            row["spec"].update(business_context=study["context_json"]["business_context"], geometry=study["context_json"]["geometry"])
        row["identity_sha256"] = identity_sha256({"study_id": str(study.get("study_id")), **row["spec"],
                                                 "business_date": row["business_date"].isoformat()})
    if len({row["identity_sha256"] for row in result}) != len(result):
        raise DesignConflict("Collection occurrences overlap")
    return result
