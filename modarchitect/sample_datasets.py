# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 23:54
# @Author  : Codex
# @File    : sample_datasets.py
"""按实际目标样本配对已验收日值，不跨样本补目标或隐式聚合。"""

from datetime import date

from .contracts.identifiers import identity_sha256
from .runtime.contracts import ObservationTable
from .observation_alignment import paired_key, excludes_incomplete, stage_identity, build_pairing_index


def validate_sample_scope(study: dict, table: dict) -> None:
    """采样对象只能属于当前实例获授权的地块、点位和业务日期。"""
    context = study["context_json"]
    points = {(identity_sha256(point["object"]), point["point_ref"])
              for point in context.get("sampling_points", ())}
    objects = {identity_sha256(entry["object"]) for entry in context["objects"]}
    for row in table["rows"]:
        if identity_sha256(row["object"]) not in objects or not (
                study["observation_start"] <= date.fromisoformat(row["business_date"]) <= study["observation_end"]):
            raise ValueError("Dataset observations are outside the applied study scope")
        sample = row.get("sample")
        if sample is not None:
            if (identity_sha256(row["object"]), sample["point_ref"]) not in points:
                raise ValueError("Sample is outside the study's authorized field and sampling points")


def target_sampling_kind(definition: dict) -> str:
    """同一采样区域可同时测点位指标和样方指标，实际身份在构表时核验。"""
    targets = set(definition["evaluation"]["target_codes"])
    kinds = {row["unit_kind"] for row in definition["collection_requirements"] if row["variable_code"] in targets}
    if kinds == {"point", "quadrat"}:
        return "quadrat"
    if len(kinds) > 1:
        raise ValueError("Targets use different sampling scales; configure separate model datasets")
    return next(iter(kinds), "field_season")


def validate_sampling_pairing(definition: dict) -> str:
    """较细观测不能伪装成目标尺度，只有明确父级背景可以向下配对。"""
    kind = target_sampling_kind(definition)
    allowed = {"field_season", kind}
    if kind in {"plant", "quadrat"}:
        allowed.add("point")
    if kind == "point":
        allowed.add("quadrat")
    needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
              for code in recipe.get("variable_codes", ())}
    for requirement in definition["collection_requirements"]:
        if requirement["variable_code"] in needed and requirement["unit_kind"] not in allowed:
            raise ValueError("Input %s cannot be paired to %s without an explicit sampling-scale transformation" % (
                requirement["variable_code"], kind,
            ))
    return kind


def sample_identity(row: dict, scale: str) -> tuple:
    """计划覆盖与已验收资料共用完整对象、业务日、品种及实际样本身份。"""
    sample_ref = row.get("sample_ref") if scale in {"plant", "quadrat"} else row["point_ref"] if scale == "point" else None
    return (identity_sha256(row["object"]), row["business_date"], row["variety_no"], row["point_ref"], sample_ref)


def sample_input_identity(identity: tuple, scale: str, kind: str, *, target: bool) -> tuple:
    """准确样本或明确父级背景配对；禁止子样间广播目标和隐式尺度转换。"""
    if scale == kind:
        return identity
    if target and not (scale == "point" and kind == "quadrat" and identity[4] == identity[3]):
        raise ValueError("A target cannot be broadcast from another sampling scale or subsample")
    if (scale == "point" and kind in {"plant", "quadrat"}) or (scale == "quadrat" and kind == "point"):
        return (*identity[:4], identity[3])
    if scale == "field_season":
        return (*identity[:3], None, None)
    raise ValueError("Manual predictor has no supported parent-to-sample pairing")


def sample_model_table(definition: dict, products: dict) -> tuple[ObservationTable, list[str]]:
    """目标锚定采样对象，只允许同对象日值或明确父点、地块背景进入因素。"""
    kind = validate_sampling_pairing(definition)
    needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
              for code in recipe.get("variable_codes", ())}
    requirements = {row["variable_code"]: row for row in definition["collection_requirements"]}
    manual = {code for code in needed if requirements[code]["source"] == "manual"}
    targets = set(definition["evaluation"]["target_codes"])
    if kind not in {"field_season", "point", "plant", "quadrat"}:
        raise ValueError("The sampling dataset requires a point, plant or quadrat target")
    if any(row["variable_code"] in manual for row in products["issues"]):
        raise ValueError("Set a daily aggregation for repeated observations of each actual sample")
    indexed, anchors, target_keys, varieties = {}, {}, set(), {}
    for row in products["daily"]:
        code = row["variable_code"]
        if code not in manual:
            continue
        scale = requirements[code]["unit_kind"]
        if row.get("unit_kind", scale) != scale:
            raise ValueError("Accepted observation differs from its fixed measurement contract")
        identity = sample_identity(row, scale)
        if kind == "field_season" and (row.get("point_ref") is not None or varieties.setdefault(identity[0], identity[2]) != identity[2]):
            raise ValueError("Field-season observations must use one variety and no sampling point")
        key = (*identity, code)
        if key in indexed:
            raise ValueError("More than one accepted value exists for the same sample, date and indicator")
        indexed[key] = row
        if code in targets:
            target_keys.add(key)
            if kind != "field_season" and (identity[4] is None or row["point_ref"] is None):
                raise ValueError("Accepted target is missing its exact sampling identity")
            if scale == kind:
                anchors[identity] = row
    records, refs, used_targets = [], set(), set()
    provenance, excluded = [], []
    past_index = build_pairing_index(indexed, {key: stage_identity(row) for key, row in indexed.items()})
    for identity, anchor in sorted(anchors.items()):
        values, selected = {}, []
        for code in sorted(manual):
            scale = requirements[code]["unit_kind"]
            lookup = sample_input_identity(identity, scale, kind, target=code in targets)
            resolved = paired_key(indexed, lookup, code, definition, target=code in targets, past_index=past_index, anchor_stage=stage_identity(anchor))
            source = indexed.get(resolved)
            if source is None:
                if excludes_incomplete(definition):
                    excluded.append({"identity": list(identity), "missing_indicator": code})
                    break
                raise ValueError("Accepted collection data does not cover sample %s indicator %s" % (identity[4], code))
            values[code] = source["value"]
            selected.append((code, resolved, source))
        if len(values) != len(manual):
            continue
        for code, resolved, source in selected:
            refs.update(source["submission_ids"])
            if code in targets:
                used_targets.add(resolved)
            provenance.append({"target_identity": list(identity), "variable_code": code,
                               "source_date": source["business_date"], "submission_ids": source["submission_ids"],
                               "age_days": (date.fromisoformat(identity[1]) - date.fromisoformat(source["business_date"])).days})
        record = {"object": anchor["object"], "business_date": anchor["business_date"], "values": values}
        if kind != "field_season":
            record["sample"] = {"kind": kind, "point_ref": anchor["point_ref"], "sample_ref": identity[4], "variety_no": anchor["variety_no"]}
        records.append(record)
    if target_keys != used_targets and not excludes_incomplete(definition):
        raise ValueError("Accepted targets do not pair one-to-one at the same sampling unit and date")
    if not records:
        raise ValueError("Accepted collection data has no complete target sampling records")
    if definition.get("observation_alignment"):
        products["alignment_evidence"] = {"policy": definition["observation_alignment"], "values": provenance, "excluded_rows": excluded,
            "unused_targets": [{"identity": list(key[:-1]), "variable_code": key[-1], "submission_ids": indexed[key]["submission_ids"]}
                               for key in sorted(target_keys - used_targets, key=str)]}
    columns = [{key: variable[key] for key in ("code", "name", "unit")}
               for variable in definition["variables"] if variable["code"] in manual]
    return ObservationTable.model_validate({"columns": columns, "rows": records}), sorted(refs)
