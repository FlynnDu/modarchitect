# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:38
# @Author  : Codex
# @File    : sampling_requirements.py
"""实际采样规格门禁，区分可用观测、真实采样单元及有依据的独立试验单元。"""

from collections import defaultdict

from .contracts.identifiers import identity_sha256
from .contracts.research.variables import StudyContext


def _unit_key(row, kind):
    """父地块/采样点共享给子样不增加父来源的单元或观测次数。"""
    obj = row["object"]
    sample = row.get("sample") or {}
    base = (obj["field_ref"], obj["season_ref"], obj["crop_code"])
    if kind == "field_season":
        return (*base, None, None)
    if not sample.get("point_ref"):
        raise ValueError("Sampling requirement lacks its actual authorized location")
    if kind == "point":
        return (*base, sample["point_ref"], None)
    if kind == "quadrat" and sample.get("kind") == "point":
        # 现行点位目标配样方只支持区域本身就是样方，非区域子样在入口另行拒绝。
        return (*base, sample["point_ref"], sample["point_ref"])
    if sample.get("kind") != kind or not sample.get("sample_ref"):
        raise ValueError(
            "Sampling requirement lacks its exact plant or quadrat identity"
        )
    return (*base, sample["point_ref"], sample["sample_ref"])


def distinct_field_lower_bound(keys, field_units):
    """只认可已封存且边界不重叠的真实地块，同地块跨季不增加独立重复。"""
    from shapely.geometry import shape

    observed = {key[:3] for key in keys}
    fields = {}
    for entry in field_units:
        obj = entry["object"]
        if (obj["field_ref"], obj["season_ref"], obj["crop_code"]) not in observed:
            continue
        geometry = shape(entry["geometry"])
        if (
            geometry.geom_type not in {"Polygon", "MultiPolygon"}
            or not geometry.is_valid
            or geometry.area <= 0
        ):
            return min(1, len(observed))
        identity = tuple(entry["physical_field_identity"])
        if identity in fields and not fields[identity].equals(geometry):
            return min(1, len(observed))
        fields[identity] = geometry
    if len(
        {
            tuple(
                entry["object"][key] for key in ("field_ref", "season_ref", "crop_code")
            )
            for entry in field_units
        }
        & observed
    ) != len(observed):
        return min(1, len(observed))
    values = list(fields.values())
    if any(
        left.intersection(right).area > 0
        for i, left in enumerate(values)
        for right in values[i + 1 :]
    ):
        return min(1, len(observed))
    return len(fields)


def sampling_readiness(
    definition,
    table,
    *,
    scientific_contexts=(),
    alignment_evidence=None,
    source_snapshots=(),
    field_units=(),
    sampling_observations=(),
):
    """完整日期行数不代替每指标原始来源计次；缺独立性证据时只给保守下界。"""
    if "collection_requirements" not in definition:
        return {"ready": True, "requirements": [], "issues": []}
    contexts = [StudyContext.model_validate(value) for value in scientific_contexts]
    static_codes = {
        snapshot["static_record"]["column"]["code"]
        for evidence in source_snapshots
        for snapshot in [evidence.get("snapshot", evidence)]
        if snapshot.get("format") == "static_source_snapshot_v2"
        and snapshot.get("static_record")
    }
    aligned = {}
    for value in (alignment_evidence or {}).get("values", []):
        identity = value.get("target_identity")
        if identity:
            aligned[(tuple(identity), value["variable_code"])] = value["source_date"]
    columns = {column["code"] for column in table["columns"]}
    cleaning_grain = (definition.get("cleaning_spec") or {}).get("row_grain")
    evidence, issues = [], []
    for requirement in definition["collection_requirements"]:
        code, kind = requirement["variable_code"], requirement["unit_kind"]
        if code not in columns:
            continue
        units = defaultdict(set)
        source_rows = [
            {
                "object": row["object"],
                "business_date": row["business_date"],
                "sample": {
                    "kind": row["unit_kind"],
                    "point_ref": row.get("point_ref"),
                    "sample_ref": row.get("sample_ref"),
                    "variety_no": row.get("variety_no"),
                },
                "values": {code: row["value"]},
            }
            for row in sampling_observations
            if row["variable_code"] == code
        ]
        effective_kind = "field_season" if (not source_rows and cleaning_grain in {"plot_day", "field_season"}) else kind
        for row in source_rows or table["rows"]:
            if code not in row["values"] or row["values"][code] is None:
                continue
            key = _unit_key(row, effective_kind)
            sample = row.get("sample") or {}
            target = (
                identity_sha256(row["object"]),
                row["business_date"],
                sample.get("variety_no"),
                sample.get("point_ref"),
                sample.get("sample_ref"),
            )
            actual = aligned.get((target, code), row["business_date"])
            units[key].add("static_reference" if code in static_codes else actual)
        roots, unresolved = set(), []
        for key in units:
            field, season, crop, point, sample = key
            matches = [
                unit
                for context in contexts
                for unit in context.units
                if unit.kind == effective_kind
                and (unit.field_ref, unit.season_ref, unit.crop_code)
                == (field, season, crop)
                and (effective_kind == "field_season" or unit.unit_ref == (sample or point))
            ]
            identities = {
                (unit.field_ref, unit.season_ref, unit.experimental_unit_ref)
                for unit in matches
            }
            if len(identities) == 1:
                roots.update(identities)
            else:
                unresolved.append(key)
        minimum = 1 if (not source_rows and cleaning_grain == "field_season") else requirement["minimum_observations_per_unit"]
        underfilled = [
            {"unit": list(key), "observations": len(days), "required": minimum}
            for key, days in sorted(units.items(), key=str)
            if len(days) < minimum
        ]
        independent = (
            len(roots) if not unresolved else max(1 if units else 0, len(roots))
        )
        basis = (
            "scientific_unit_roots"
            if not unresolved
            else "single_observed_unit_lower_bound"
        )
        if unresolved and not contexts:
            independent = distinct_field_lower_bound(units, field_units)
            if independent > 1:
                basis = "distinct_fields_lower_bound"
        if not units or underfilled:
            issues.append(
                {
                    "variable_code": code,
                    "reason": "insufficient_observations_per_unit",
                    "underfilled": underfilled,
                }
            )
        if independent < requirement["minimum_independent_units"]:
            issues.append(
                {
                    "variable_code": code,
                    "reason": "independent_unit_evidence_required"
                    if unresolved
                    else "insufficient_independent_units",
                    "required": requirement["minimum_independent_units"],
                    "verified_roots": len(roots),
                }
            )
        evidence.append(
            {
                "variable_code": code,
                "unit_kind": kind,
                "observed_units": len(units),
                "minimum_actual_observations": min(
                    (len(days) for days in units.values()), default=0
                ),
                "minimum_required_observations": minimum,
                "independent_units_lower_bound": independent,
                "independence_basis": basis,
                "required_independent_units": requirement["minimum_independent_units"],
            }
        )
    return {"ready": not issues, "requirements": evidence, "issues": issues}


def require_sampling_readiness(definition, table, **kwargs):
    """实际训练与就绪预检共用门禁，不以算法能拟合绕过研究采样规格。"""
    result = sampling_readiness(definition, table, **kwargs)
    if not result["ready"]:
        issue = result["issues"][0]
        raise ValueError(
            "Sampling requirement %s is not met: %s"
            % (issue["variable_code"], issue["reason"])
        )
    return result
