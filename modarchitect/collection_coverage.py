# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 23:58
# @Author  : Codex
# @File    : collection_coverage.py
"""只按冻结任务身份预估日尺度数据覆盖，不生成观测值或授予数据合格资格。"""

from collections import Counter

from .contracts.identifiers import identity_sha256
from .sample_datasets import sample_identity, sample_input_identity, validate_sampling_pairing
from .observation_alignment import paired_key, stage_identity, build_pairing_index
from .collection_schedule import planned_growth_stage
from .input_sources.contracts import reference_days


def planned_model_coverage(definition: dict, context: dict, occurrences: list[dict]) -> dict:
    """全量事件按模型端口、对象、日期和样本配对，返回逐日缺项及预计上限。"""
    try:
        kind = validate_sampling_pairing(definition)
    except ValueError:
        return {"status": "unsupported", "basis": "planned_daily_pairing",
                "reason": "当前观测尺度不能沿已有构表合同配对，无法估计完整数据。", "days": []}
    needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
              for code in recipe.get("variable_codes", ())}
    requirements = {row["variable_code"]: row for row in definition["collection_requirements"] if row["variable_code"] in needed}
    by_requirement = {row["code"]: row["variable_code"] for row in requirements.values()}
    manual = {code for code, row in requirements.items() if row["source"] == "manual"}
    targets = set(definition["evaluation"]["target_codes"])
    objects = {row["object"]["field_ref"]: row["object"] for row in context["objects"]}
    indexed, automatic, anchors, field_rows, present = set(), set(), {}, {}, set()
    stages, anchor_stages = {}, {}
    for event in occurrences:
        spec, day = event["spec"], event["business_date"].isoformat()
        if event["kind"] == "automatic":
            obj = spec["object"]
            codes = {by_requirement[code] for code in spec["rule"]["requirements"] if code in by_requirement}
            rule = spec["rule"]
            dates = reference_days(rule.get("execution_windows") or [{"start_date": rule["window_start"], "end_date": rule["window_end"]}]) if rule.get("acquisition_mode") == "static_reference_v2" else [day]
            automatic.update((identity_sha256(obj), adopted_day, code) for code in codes for adopted_day in dates)
            if codes:
                field_rows[(identity_sha256(obj), day, None, None, None)] = obj
            present.update(codes)
            continue
        request = spec["request"]
        obj = objects[request["field_ref"]]
        row = {**request, "object": obj, "business_date": day}
        codes = {item["variable"]["code"] for item in spec["rule"]["indicators"]} & manual
        for code in codes:
            identity = sample_identity(row, requirements[code]["unit_kind"])
            indexed.add((*identity, code))
            phase = stage_identity({"planned_growth_stage": planned_growth_stage(context, {}, event["business_date"])})
            stages[(*identity, code)] = phase
            # 样本行由目标锚定；整地块构表沿既有人工日值并集，不隐式丢行。
            if (kind == "field_season" and not definition.get("observation_alignment")) or code in targets:
                anchors[identity] = obj
                anchor_stages[identity] = phase
        present.update(codes)
    if kind == "field_season" and not manual:
        anchors = field_rows
    daily = {}
    past_index = build_pairing_index(indexed, stages)
    for identity in sorted(anchors, key=str):
        missing, lagged = [], False
        for code, requirement in requirements.items():
            if code not in manual:
                covered = (*identity[:2], code) in automatic
            else:
                try:
                    lookup = sample_input_identity(identity, requirement["unit_kind"], kind, target=code in targets)
                    selected = paired_key(indexed, lookup, code, definition, target=code in targets,
                                          past_index=past_index, anchor_stage=anchor_stages.get(identity, ()))
                    covered = selected is not None
                    lagged |= covered and selected[1] != identity[1]
                except ValueError:
                    covered = False
            if not covered:
                missing.append(code)
        day = daily.setdefault(identity[1], {"business_date": identity[1], "planned_rows": 0,
                                             "complete_rows": 0, "same_day_rows": 0, "past_input_rows": 0, "missing": Counter()})
        day["planned_rows"] += 1
        day["complete_rows"] += not missing
        day["same_day_rows"] += not missing and not lagged
        day["past_input_rows"] += not missing and lagged
        day["missing"].update(missing)
    days = [{**row, "incomplete_rows": row["planned_rows"] - row["complete_rows"],
             "missing": [{"variable_code": code, "rows": count} for code, count in sorted(row["missing"].items())]}
            for _, row in sorted(daily.items())]
    planned = sum(row["planned_rows"] for row in days)
    complete = sum(row["complete_rows"] for row in days)
    flexible = any(event["kind"] == "manual" and event["spec"].get("collection_window", {}).get("end_date", event["business_date"].isoformat()) != event["business_date"].isoformat() for event in occurrences)
    return {"status": "no_samples" if not planned else "gaps" if complete < planned else "covered",
            **({"sampling_dates_flexible": True, "date_note": "人工采集可在完成窗口内择日进行；本预览按计划开始日估计，实际配对及训练划分以真实采样日期为准。"} if flexible else {}),
            "basis": "planned_daily_pairing", "planned_rows": planned, "complete_rows": complete,
            "incomplete_rows": planned - complete, "complete_dates": sum(row["complete_rows"] > 0 for row in days),
            "same_day_rows": sum(row["same_day_rows"] for row in days),
            "past_input_rows": sum(row["past_input_rows"] for row in days),
            "object_count": len({identity[0] for identity in anchors}),
            "incomplete_policy": (definition.get("observation_alignment") or {}).get("incomplete_rows", "reject"),
            "unscheduled_indicators": sorted(needed - present),
            "indicators": [{key: row[key] for key in ("code", "name", "unit")} for row in definition["variables"] if row["code"] in needed],
            "days": days}
