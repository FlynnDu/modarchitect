# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 23:58
# @Author  : Codex
# @File    : collection_coverage.py
"""只按冻结任务身份预估日尺度数据覆盖，不生成观测值或授予数据合格资格。"""

from collections import Counter, defaultdict

from .contracts.identifiers import identity_sha256
from .sample_datasets import sample_identity, sample_input_identity, scale_aggregation_rules, validate_sampling_pairing
from .observation_alignment import paired_key, stage_identity, build_pairing_index, excludes_incomplete
from .collection_schedule import planned_growth_stage
from .input_sources.contracts import reference_days


def requires_location_matched_quadrat(definition: dict) -> bool:
    """目标含点位且存在样方观测时，构表要求样方样本编号与采样区域编号一致。"""
    needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
              for code in recipe.get("variable_codes", ())}
    targets = set(definition["evaluation"]["target_codes"])
    target_kinds = {row["unit_kind"] for row in definition["collection_requirements"] if row["variable_code"] in targets}
    needed_kinds = {row["unit_kind"] for row in definition["collection_requirements"] if row["variable_code"] in needed}
    return "point" in target_kinds and "quadrat" in needed_kinds


def activation_block_reason(definition: dict, coverage: dict) -> str | None:
    """训练/拟合/评价类研究在零覆盖或严格模式缺口时返回明确阻断原因。"""
    if definition.get("purpose") not in {"train", "fit", "evaluate"}:
        return None
    if not any(recipe.get("kind") == "observations" for recipe in (definition.get("input_recipes") or {}).values()):
        return None
    status = coverage.get("status")
    if status == "unsupported":
        return None
    missing = coverage.get("unpaired_locations") or []
    summary = "；".join("%s 缺少采样位置 %s" % (row["variable_code"], "、".join(row["point_refs"])) for row in missing[:5])
    if status == "no_samples" or coverage.get("complete_rows", 0) == 0:
        detail = ("（%s）" % summary) if summary else "（采样位置已覆盖，但各采集项的计划采集日期、生育期窗口或样本编号未对齐）"
        return "当前采集安排没有可完整配对的模型观测行，不能下达任务%s。请核对各采集项绑定的采样位置、采集窗口与样本编号。" % detail
    if status == "gaps" and coverage.get("incomplete_policy", "reject") == "reject":
        detail = ("（%s）" % summary) if summary else "（部分计划日期缺少对齐输入）"
        return "当前方案采用严格完整行策略，仍有 %s 条计划观测行缺少配对输入，后期构表将失败%s。请对齐采样位置与采集窗口，或调整方案缺行策略。" % (
            coverage.get("incomplete_rows", 0), detail,
        )
    return None


def require_activatable_coverage(definition: dict, coverage: dict) -> None:
    """正式下达前按同一覆盖预估阻断注定无法构表的采集安排。"""
    reason = activation_block_reason(definition, coverage)
    if reason is not None:
        raise ValueError(reason)


def _threshold_summary(requirements: dict, indexed: set, automatic: set, context: dict) -> list[dict]:
    """对照单地块计划单元数与方案总门槛，仅作预检提示不硬性阻断跨地块汇总。"""
    manual_days = defaultdict(lambda: defaultdict(set))
    for obj_sha, day, variety, point_ref, sample_ref, code in indexed:
        manual_days[code][(obj_sha, variety, point_ref, sample_ref)].add(day)
    auto_days = defaultdict(lambda: defaultdict(set))
    for obj_sha, day, code in automatic:
        auto_days[code][(obj_sha,)].add(day)
    rows = []
    for code, requirement in sorted(requirements.items()):
        unit_days = manual_days[code] if requirement["source"] == "manual" else auto_days[code]
        planned_units = len(unit_days)
        # 位置和子样数量不能代替独立试验单元，仅采用真实层级或有边界的地块下界。
        objects = {identity_sha256(row["object"]): row["object"] for row in context["objects"]}
        actual_keys = {(objects[key[0]]["field_ref"], objects[key[0]]["season_ref"], objects[key[0]]["crop_code"],
            key[2] if len(key)>2 else None, key[3] if len(key)>3 else None) for key in unit_days}
        from .sampling_requirements import distinct_field_lower_bound

        independent = distinct_field_lower_bound(actual_keys, context.get("field_units", ()))
        basis = "distinct_fields_lower_bound" if independent>1 else "single_observed_unit_lower_bound"
        if context.get("scientific_contexts"):
            roots = {(unit["field_ref"], unit["season_ref"], unit["experimental_unit_ref"])
                for scientific in context["scientific_contexts"] for unit in scientific["units"]
                if unit["kind"] == requirement["unit_kind"] and any(
                    (unit["field_ref"],unit["season_ref"],unit["crop_code"]) == key[:3]
                    and (unit["kind"] == "field_season" or unit["unit_ref"] == (key[4] or key[3])) for key in actual_keys)}
            independent, basis = len(roots), "scientific_unit_roots"
        min_obs = min((len(days) for days in unit_days.values()), default=0)
        req_units = requirement.get("minimum_independent_units")
        req_obs = requirement.get("minimum_observations_per_unit")
        if req_units is None or req_obs is None:
            continue
        rows.append({
            "variable_code": code,
            "unit_kind": requirement["unit_kind"],
            "planned_sampling_units": planned_units,
            "planned_independent_units": independent, "independence_basis": basis,
            "required_independent_units": req_units,
            "min_planned_observations_per_unit": min_obs,
            "required_observations_per_unit": req_obs,
            "met_by_this_study": independent >= req_units and min_obs >= req_obs,
            "independent_unit_gap": max(0, req_units-independent),
            "observations_per_unit_gap": max(0, req_obs-min_obs),
            "guidance": ("当前单地块仅有1个独立地块单元；需通过多地块批量实施并明确加入联合训练范围补足，不能以多点、多日或多研究代替独立重复。"
                if independent < req_units else "计划次数仅为预估，训练仍核验真实原观测。"),
        })
    return rows


def planned_model_coverage(definition: dict, context: dict, occurrences: list[dict], *, _fixed_dates=False) -> dict:
    """全量事件按模型端口、对象、日期和样本配对，返回逐日缺项及预计上限。"""
    try:
        kind = validate_sampling_pairing(definition)
    except ValueError:
        result = {"status": "unsupported", "basis": "planned_daily_pairing",
                  "reason": "当前观测尺度不能沿已有构表合同配对，无法估计完整数据。", "days": [],
                  "unpaired_locations": [], "threshold_summary": []}
        reason = activation_block_reason(definition, result)
        return {**result, "can_activate": reason is None, **({"activation_block_reason": reason} if reason else {})}
    needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
              for code in recipe.get("variable_codes", ())}
    requirements = {row["variable_code"]: row for row in definition["collection_requirements"] if row["variable_code"] in needed}
    by_requirement = {row["code"]: row["variable_code"] for row in requirements.values()}
    manual = {code for code, row in requirements.items() if row["source"] == "manual"}
    targets = set(definition["evaluation"]["target_codes"])
    objects = {row["object"]["field_ref"]: row["object"] for row in context["objects"]}
    indexed, automatic, anchors, field_rows, present = set(), set(), {}, {}, set()
    target_keys, used_targets = set(), set()
    stages, anchor_stages = {}, {}
    aggregations = scale_aggregation_rules(definition)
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
            scale = requirements[code]["unit_kind"]
            identity = sample_identity(row, scale)
            indexed.add((*identity, code))
            phase = stage_identity({"planned_growth_stage": planned_growth_stage(context, {}, event["business_date"])})
            stages[(*identity, code)] = phase
            if code in targets:
                target_keys.add((*identity, code))
            # 样本行由目标主尺度锚定；整地块构表沿既有人工日值并集，不隐式丢行。
            if (kind == "field_season" and not definition.get("observation_alignment")) or (code in targets and scale == kind):
                anchors[identity] = obj
                anchor_stages[identity] = phase
        present.update(codes)
    if kind == "field_season" and not manual:
        anchors = field_rows
    daily = {}
    present_points = defaultdict(set)
    samples_by_location = defaultdict(set)
    for obj_sha, day_str, variety, point_ref, sample_ref, code in indexed:
        present_points[code].add(point_ref or "field_season")
        samples_by_location[(obj_sha, day_str, variety, point_ref, code)].add(sample_ref)
    for _, _, code in automatic:
        present_points[code].add("field_season")
    missing_points = defaultdict(set)
    past_index = build_pairing_index(indexed, stages)
    for identity in sorted(anchors, key=str):
        missing, lagged = [], False
        matched_targets = []
        for code, requirement in requirements.items():
            if code not in manual:
                covered = (*identity[:2], code) in automatic
            else:
                scale = requirement["unit_kind"]
                agg_rule = aggregations.get(code)
                if agg_rule and code not in targets and scale == agg_rule["source_scale"] and kind == agg_rule["target_scale"]:
                    covered = len(samples_by_location.get((*identity[:4], code), ())) >= agg_rule["min_samples"]
                else:
                    try:
                        lookup = sample_input_identity(identity, scale, kind, target=code in targets)
                        selected = paired_key(indexed, lookup, code, definition, target=code in targets,
                                              past_index=past_index, anchor_stage=anchor_stages.get(identity, ()))
                        covered = selected is not None
                        lagged |= covered and selected[1] != identity[1]
                        if covered and code in targets:
                            matched_targets.append(selected)
                    except ValueError:
                        covered = False
            if not covered:
                missing.append(code)
                loc = identity[3] or "field_season"
                if code in manual and loc not in present_points[code]:
                    missing_points[code].add(loc)
        if not missing:
            used_targets.update(matched_targets)
        day = daily.setdefault(identity[1], {"business_date": identity[1], "planned_rows": 0,
                                             "complete_rows": 0, "same_day_rows": 0, "past_input_rows": 0, "missing": Counter()})
        day["planned_rows"] += 1
        day["complete_rows"] += not missing
        day["same_day_rows"] += not missing and not lagged
        day["past_input_rows"] += not missing and lagged
        day["missing"].update(missing)
    if not excludes_incomplete(definition):
        for orphan in sorted(target_keys - used_targets, key=str):
            if any(orphan[:5] == identity for identity in anchors):
                continue
            orphan_day = daily.setdefault(orphan[1], {"business_date": orphan[1], "planned_rows": 0,
                                                      "complete_rows": 0, "same_day_rows": 0, "past_input_rows": 0, "missing": Counter()})
            orphan_day["planned_rows"] += 1
            missing_targets = [code for code in sorted(targets) if requirements[code]["unit_kind"] == kind]
            orphan_day["missing"].update(missing_targets or [orphan[5]])
            loc = orphan[3] or "field_season"
            for code in missing_targets:
                if loc not in present_points[code]:
                    missing_points[code].add(loc)
    days = [{**row, "incomplete_rows": row["planned_rows"] - row["complete_rows"],
             "missing": [{"variable_code": code, "rows": count} for code, count in sorted(row["missing"].items())]}
            for _, row in sorted(daily.items())]
    planned = sum(row["planned_rows"] for row in days)
    complete = sum(row["complete_rows"] for row in days)
    flexible = any(event["kind"] == "manual" and event["spec"].get("collection_window", {}).get("end_date", event["business_date"].isoformat()) != event["business_date"].isoformat() for event in occurrences)
    result = {"status": "no_samples" if not planned else "gaps" if complete < planned else "covered",
              **({"sampling_dates_flexible": True, "date_note": "人工采集可在完成窗口内择日进行；本预览按计划开始日估计，实际配对及训练划分以真实采样日期为准。"} if flexible else {}),
              "basis": "planned_daily_pairing", "planned_rows": planned, "complete_rows": complete,
              "incomplete_rows": planned - complete, "complete_dates": sum(row["complete_rows"] > 0 for row in days),
              "same_day_rows": sum(row["same_day_rows"] for row in days),
              "past_input_rows": sum(row["past_input_rows"] for row in days),
              "object_count": len({identity[0] for identity in anchors}),
              "incomplete_policy": (definition.get("observation_alignment") or {}).get("incomplete_rows", "reject"),
              "unscheduled_indicators": sorted(needed - present),
              "unpaired_locations": [{"variable_code": code, "point_refs": sorted(points)} for code, points in sorted(missing_points.items())],
              "threshold_summary": _threshold_summary(requirements, indexed, automatic, context),
              "indicators": [{key: row[key] for key in ("code", "name", "unit")} for row in definition["variables"] if row["code"] in needed],
              "days": days}
    reason = activation_block_reason(definition, result)
    if flexible and complete < planned and not _fixed_dates:
        from .completion_window_coverage import WindowSearchLimit, feasible_projection

        try:
            projected = feasible_projection(definition, context, occurrences, requirements, kind, automatic)
        except WindowSearchLimit as exc:
            return {**result, "can_activate": False, "activation_block_reason": str(exc), "feasibility": "unresolved"}
        if projected is not None:
            projected_events, suggested = projected
            feasible = planned_model_coverage(definition, context, projected_events, _fixed_dates=True)
            return {**feasible, "basis": "completion_window_feasibility", "sampling_dates_flexible": True,
                "suggested_dates": suggested,
                "date_note": "窗口内存在可配对的采集日期，所列日期仅为可行安排示例；实际构表和训练必须采用真实采集日期。"}
    return {**result, "can_activate": reason is None, **({"activation_block_reason": reason} if reason else {})}
