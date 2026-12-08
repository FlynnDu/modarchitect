# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 19:50
# @Author  : Codex
# @File    : collection_task_preview.py
"""沿实际日历展开器生成无写入的分页任务预览及确认摘要。"""

from .contracts.identifiers import identity_sha256
from .study_calendar import expand_calendar
from .collection_coverage import planned_model_coverage
from .collection_schedule import planned_growth_stage
from .collection_groups import collection_group_id, sampling_occurrence


def preview_collection(source: dict, context: dict, required: dict, collection, *, offset: int = 0, limit: int = 200) -> dict:
    """全量校验后分页展示，分页参数不改变确认摘要或真实下达成员。"""
    from .contracts.research.collection_application import validate_dataset_role_training

    validate_dataset_role_training(context, collection)
    definition = source["definition"]["research_plan"]
    occurrences = expand_calendar({"study_id": None, "context_json": context}, required["manual_rules"], required["automatic_rules"], collection, definition=definition)
    rows = []
    points = {row["point_ref"]: row for row in context.get("sampling_points", ())}
    variables = {row["code"]: row for row in definition["variables"]}
    requirements = {row["code"]: row["variable_code"] for row in definition["collection_requirements"]}
    for event in occurrences:
        spec, rule = event["spec"], event["spec"]["rule"]
        request = spec.get("request", {})
        point = request.get("point_ref")
        codes = ([row["variable"]["code"] for row in rule["indicators"]] if event["kind"] == "manual"
                 else [requirements[code] for code in rule["requirements"]])
        rows.append({"kind": event["kind"], "business_date": event["business_date"].isoformat(),
                     "acquisition_mode": rule.get("acquisition_mode", "dated"),
                     "reference_windows": (rule.get("execution_windows") or [{"start_date": rule["window_start"], "end_date": rule["window_end"]}]) if rule.get("acquisition_mode") == "static_reference_v2" else [],
                     "scheduled_at": event["scheduled_at"].isoformat(), "item_code": rule["item_code"],
                     **({"collection_window": spec["collection_window"]} if spec.get("collection_window") else {}),
                     "item_version": rule["item_version"], "display_name": rule["display_name"],
                     "rule_code": rule["rule_code"], "point_ref": point, "point_name": (points[point].get("name") or point) if point else None,
                     **({"collection_group_id": collection_group_id(event), "calendar_group_id": sampling_occurrence(event)} if event["kind"] == "manual" else {}),
                     "field_ref": request.get("field_ref") or spec.get("object", {}).get("field_ref"),
                     "indicators": [{key: variables[code][key] for key in ("code", "name", "unit")} for code in codes],
                     "form_code": rule["form_code"], "form_version": rule["form_version"],
                     "collector_ref": spec.get("collector_ref"), "sample_ref": request.get("sample_ref"),
                     "requires_stage_confirmation": bool(rule.get("growth_stages")) and planned_growth_stage(context, rule, event["business_date"]) is None,
                     "planned_growth_stage": planned_growth_stage(context, rule, event["business_date"]),
                     "spec_sha256": identity_sha256(spec),
                     **({"expected_stages": [{"code": row["code"], "name": row["name"]} for row in context["variety_stage_schedule"]["stages"]
                                             if (row["duration_days"] or row.get("same_day_onset")) and row["start_date"] <= event["business_date"].isoformat() <= row["end_date"]]}
                        if context.get("variety_stage_schedule") else {})})
    rows.sort(key=lambda row: (row["scheduled_at"], row["item_code"], row["point_ref"] or "", row["sample_ref"] or "", row["rule_code"]))
    checksum = identity_sha256({"version": str(source["design_version_id"]), "contract": source["contract_sha256"],
                                "context": context, "collection": collection.model_dump(mode="json"),
                                "tasks": [{key: value for key, value in row.items() if key not in {"calendar_group_id", "field_ref"}} for row in rows]})
    return {"design_id": source["design_id"], "design_version_id": source["design_version_id"], "preview_sha256": checksum,
            "total": len(rows), "manual_count": sum(row["kind"] == "manual" for row in rows),
            "automatic_count": sum(row["kind"] == "automatic" for row in rows), "offset": offset, "limit": limit,
            "has_more": offset + limit < len(rows), "items": rows[offset:offset + limit],
            "evidence_kind": context.get("evidence_kind", "business"), "creates_records": False,
            "model_data_coverage": planned_model_coverage(definition, context, occurrences)}
