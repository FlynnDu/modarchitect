# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:23
# @Author  : Codex
# @File    : shared_collection_rules.py
"""农业观测相容规则：真实位置/样本、准确规程与全体可行时间共同决定作业。"""

from .collection_archives import archive_item, requires_unique_sample_per_date
from .collection_schedule import manual_collection_window
from .contracts.identifiers import identity_sha256


def _geometry_positions(value, precision):
    """经纬度末位舍入，消除 JSON 数值的符号零。"""
    return tuple(
        tuple(round(axis, precision) or 0 for axis in position) for position in value
    )


def _ring_identity(ring, precision):
    """闭合环按顶点旋转及反向取同一表示。"""
    positions = _geometry_positions(ring[:-1], precision)
    minimum = min(positions)
    return min(
        order[index:] + order[:index]
        for order in (positions, positions[::-1])
        for index, point in enumerate(order)
        if point == minimum
    )


def geometry_identity(geometry):
    """只消除坐标尾差和无意义的 GeoJSON 表达差异，保留空间支撑。"""
    if geometry is None:
        return None
    kind, coordinates = geometry["type"], geometry["coordinates"]
    precision = 9
    if kind == "Point":
        canonical = _geometry_positions([coordinates], precision)[0]
    elif kind in {"Polygon", "MultiPolygon"}:
        polygons = coordinates if kind == "MultiPolygon" else [coordinates]
        if any(
            len(set(_geometry_positions(ring[:-1], precision)))
            != len(set(map(tuple, ring[:-1])))
            for polygon in polygons
            for ring in polygon
        ):
            precision = 17
        normalized = []
        for polygon in polygons:
            outer, *holes = [_ring_identity(ring, precision) for ring in polygon]
            normalized.append(
                tuple(ring + (ring[0],) for ring in (outer, *sorted(holes)))
            )
        canonical = (
            tuple(sorted(normalized)) if kind == "MultiPolygon" else normalized[0]
        )
    else:
        # 线要素保留方向；当前共享归档只接受点和地块多边形。
        canonical = _geometry_positions(coordinates, precision)
    return {"type": kind, "coordinates": canonical}


def physical_bucket(signature):
    """持久化相容键 v2 按物理身份分桶，规程的细粒度相容由冻结成员另行审查。"""
    required = (
        "business_context",
        "object",
        "crop_variety_no",
        "point_ref",
        "sample_ref",
        "repeat_ref",
        "profile_code",
        "unit_kind",
    )
    if any(key not in signature for key in required):
        return identity_sha256(["unverified_shared_observation", signature])
    identity = {key: signature[key] for key in required}
    return identity_sha256(
        [
            "shared_observation_v2",
            identity,
            geometry_identity(signature.get("geometry")),
        ]
    )


def physical_signature(context, rule, scope):
    """人员和研究身份不冒充生物学样本；位置相同也保留真实子样、周期和方法边界。"""
    item = archive_item(rule["item_code"], rule["item_version"])
    if (
        item is None
        or rule.get("entry_protocol") != "date_results_v1"
        or not scope.get("collector_ref")
    ):
        return None
    return {
        "format": "shared_observation_v1",
        "business_context": {
            key: context["business_context"][key]
            for key in (
                "provider_name",
                "company_id",
                "entity_id",
                "entity_info_id",
                "site_id",
            )
        },
        "object": scope["object"],
        "crop_variety_no": scope["variety_no"],
        "point_ref": scope.get("point_ref"),
        "sample_ref": scope.get("sample_ref"),
        "repeat_ref": scope.get("repeat_ref"),
        "geometry": scope.get(
            "sampling_geometry", scope.get("geometry", context.get("geometry"))
        ),
        "profile_code": item["profile_code"],
        "unit_kind": rule["unit_kind"],
        "item_code": rule["item_code"],
        "item_version": rule["item_version"],
        "form_code": rule["form_code"],
        "form_version": rule["form_version"],
    }


def field_contracts(rule):
    """准确来源、方法、科学单位及质量规则必须一致，研究自己的统计门槛分别验收。"""
    return {
        item["field_code"]: identity_sha256(
            {
                **{
                    key: item[key]
                    for key in ("key", "source_binding", "unit", "validation_schema")
                    if key in item
                },
                "method": item["requirement"]["method"],
                "variable": {
                    key: item["variable"][key]
                    for key in (
                        "code",
                        "definition_version",
                        "unit",
                        "value_type",
                        "minimum",
                        "maximum",
                        "allowed_values",
                    )
                    if key in item["variable"]
                },
            }
        )
        for item in rule["indicators"]
    }


def common_window(members):
    """取所有成员的交集，禁止A/B、B/C相容就把不相容的A/C传递合并。"""
    return {
        "start_date": max(row["start_date"] for row in members),
        "end_date": min(row["end_date"] for row in members),
    }


def member_window(rule, day):
    """与实际录入共用完成窗口，旧无完成窗口只能在当日执行。"""
    from datetime import date

    window = manual_collection_window(rule, day)
    return {
        "start_date": date.fromisoformat(window["start_date"]) if window else day,
        "end_date": date.fromisoformat(window["end_date"]) if window else day,
    }


def compatible(existing, incoming):
    """同研究同规则的多次计划保留独立作业；同名字段不跨准确来源或方法拼接。"""
    rows = [*existing, incoming]
    if len({requires_unique_sample_per_date(row["rule_json"]) for row in rows}) != 1:
        return False
    window = common_window(rows)
    if window["start_date"] > window["end_date"]:
        return False
    if any(
        row["study_id"] == incoming["study_id"]
        and row["rule_code"] == incoming["rule_code"]
        for row in existing
    ):
        return False
    fields = {}
    for row in rows:
        for code, digest in field_contracts(row["rule_json"]).items():
            if fields.setdefault(code, digest) != digest:
                return False
    return True


def specimen_identity(signature, rule):
    """破坏性真实样本不可因换研究、换日期或换人而重新挖取；未知流程不自动合并。"""
    if not requires_unique_sample_per_date(rule):
        return None
    if not signature.get("sample_ref"):
        raise ValueError(
            "Destructive collection requires a stable physical specimen reference"
        )
    return identity_sha256(
        {
            key: signature[key]
            for key in (
                "business_context",
                "object",
                "point_ref",
                "sample_ref",
                "crop_variety_no",
            )
        }
    )


def specimen_key(signature, rule, owner):
    """真实企业共享物理样本约束；私有工作区的自行声明不能占用另一工作区的模拟样本。"""
    key = specimen_identity(signature, rule)
    if key and owner.company.source == "modarchitect_workspace":
        return identity_sha256([owner.subject, key])
    return key
