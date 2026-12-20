# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 23:12
# @Author  : Antigravity
# @File    : dataset_builder.py
"""将统一资产池与第三方观测经 CleaningEngine 转为标准 ObservationTable 与冻结快照内容。"""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any

from sqlalchemy.engine import Connection

from ..contracts.identifiers import identity_sha256
from ..persistence.asset_sync_store import query_asset_observations
from ..runtime.contracts import ObservationTable
from .pipeline import CleaningEngine, CleaningResult
from .spec import CleaningPipelineSpec

_INT_RE = re.compile(r"\d+")


def _extract_site_id(field_ref: str) -> int | None:
    """从地块业务引用（如 '101'、'site:101'、'land_101'）解析整型 site_id。"""
    text = str(field_ref or "").strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    match = _INT_RE.search(text)
    return int(match.group(0)) if match else None


def _study_site_context(study: dict[str, Any]) -> tuple[list[int], dict[int, dict[str, str]], list[str], int | None, str]:
    """从研究实施 context_json 提取地块映射、点位范围、团队 ID 与默认品种。"""
    context = study.get("context_json") or {}
    biz_ctx = context.get("business_context") or {}
    binding = context.get("business_binding") or {}
    explicit_site = biz_ctx.get("site_id") or binding.get("site_id")
    site_map: dict[int, dict[str, str]] = {}
    objects = list(context.get("objects") or ())
    for entry in objects:
        obj = entry.get("object") or {}
        field_ref = str(obj.get("field_ref") or "").strip()
        raw_site_id = (
            entry.get("site_id")
            or obj.get("site_id")
            or (explicit_site if len(objects) == 1 else None)
            or _extract_site_id(field_ref)
        )
        if raw_site_id is None:
            continue
        sid = int(raw_site_id)
        site_map[sid] = {
            "field_ref": field_ref or str(sid),
            "crop_code": str(obj.get("crop_code") or "").strip(),
            "season_ref": str(obj.get("season_ref") or "").strip(),
        }
    if not site_map and explicit_site:
        sid = int(explicit_site)
        site_map[sid] = {
            "field_ref": str(binding.get("field_ref") or sid),
            "crop_code": str(binding.get("crop_code") or "").strip(),
            "season_ref": str(binding.get("season_ref") or "").strip(),
        }
    point_refs = [
        str(point.get("point_ref") or "").strip()
        for point in (context.get("sampling_points") or ())
        if str(point.get("point_ref") or "").strip()
    ]
    raw_entity = biz_ctx.get("entity_info_id") or binding.get("entity_info_id")
    entity_info_id = int(raw_entity) if raw_entity and int(raw_entity) > 0 else None
    default_variety = str(context.get("crop_variety_no") or binding.get("crop_variety_no") or "default").strip() or "default"
    return sorted(site_map.keys()), site_map, point_refs, entity_info_id, default_variety


def _cleaning_variables(definition: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """提取清洗引擎变量元数据与 ObservationTable 标准列定义（仅含观测配方引用的指标）。"""
    needed_codes: list[str] = []
    seen: set[str] = set()
    for recipe in (definition.get("input_recipes") or {}).values():
        if recipe.get("kind") != "observations":
            continue
        for code in recipe.get("variable_codes") or ():
            if code not in seen:
                seen.add(code)
                needed_codes.append(code)
    req_by_code = {
        row["variable_code"]: row for row in (definition.get("collection_requirements") or ())
    }
    var_by_code = {
        row["code"]: row for row in (definition.get("variables") or ())
    }
    if not needed_codes:
        needed_codes = list(var_by_code.keys())

    variables: list[dict[str, Any]] = []
    columns: list[dict[str, str]] = []
    for code in needed_codes:
        var = var_by_code.get(code)
        if var is None:
            continue
        req = req_by_code.get(code) or {}
        source_channel = str(req.get("source") or "manual")
        variables.append(
            {
                "code": code,
                "role": str(var.get("role") or "driver"),
                "source_channel": source_channel,
            }
        )
        binding = req.get("catalog_binding") or {}
        value_kind = str(binding.get("value_nature") or "observed")
        columns.append(
            {
                "code": code,
                "name": str(var.get("name") or code),
                "unit": str(var.get("unit") or "1"),
                "value_kind": value_kind,
            }
        )
    return variables, columns


def build_observation_table(
    result: CleaningResult,
    definition: dict[str, Any],
    *,
    spec: CleaningPipelineSpec,
    site_map: dict[int, dict[str, str]],
    default_variety: str = "default",
    extra_source_sha256: list[str] | None = None,
) -> dict[str, Any]:
    """将 CleaningResult 映射为通过契约校验并封存摘要的 ObservationTable 字典。"""
    if result.blocked_reason:
        raise ValueError(result.blocked_reason)
    if not result.rows:
        raise ValueError("清洗后没有满足条件的有效观测行")

    _, columns = _cleaning_variables(definition)
    col_codes = [c["code"] for c in columns]
    plot_level = spec.row_grain in {"plot_day", "field_season"} or result.report.fallback_to_plot_grain
    default_crop = str(definition.get("crop_code") or "").strip()
    target_codes = {
        str(v.get("code") or "")
        for v in (definition.get("variables") or ())
        if str(v.get("role") or "").lower() in {"target", "validation"}
    }
    declared_target_kind = next(
        (
            str(r.get("unit_kind") or "")
            for r in (definition.get("collection_requirements") or ())
            if str(r.get("variable_code") or "") in target_codes
            and str(r.get("unit_kind") or "") in {"point", "plant", "quadrat"}
        ),
        "",
    )

    rows: list[dict[str, Any]] = []
    for raw in result.rows:
        site_id = int(raw.get("site_id") or 0)
        mapped = site_map.get(site_id) or {}
        field_ref = mapped.get("field_ref") or str(raw.get("field_ref") or "").strip() or str(site_id)
        crop_code = mapped.get("crop_code") or str(raw.get("crop_code") or "").strip() or default_crop
        season_ref = mapped.get("season_ref") or str(raw.get("season_ref") or "").strip() or "default"
        day = str(raw.get("observed_on") or raw.get("period_end") or "").strip()
        if not day:
            raise ValueError("Cleaned observation row lacks a valid business_date or period_end")
        item: dict[str, Any] = {
            "object": {
                "field_ref": field_ref,
                "crop_code": crop_code,
                "season_ref": season_ref,
            },
            "business_date": day,
            "values": {code: raw.get(code) for code in col_codes},
        }
        if not plot_level:
            point_ref = str(raw.get("point_ref") or "").strip()
            if point_ref:
                kind = declared_target_kind or str(raw.get("unit_kind") or ("quadrat" if spec.row_grain == "quadrat_day" else "point"))
                if kind not in {"point", "plant", "quadrat"}:
                    kind = "quadrat" if spec.row_grain == "quadrat_day" else "point"
                sample_ref = point_ref if kind == "point" else (str(raw.get("sample_ref") or "").strip() or point_ref)
                variety_no = str(raw.get("crop_variety_no") or "").strip() or default_variety
                item["sample"] = {
                    "kind": kind,
                    "point_ref": point_ref,
                    "sample_ref": sample_ref,
                    "variety_no": variety_no,
                }
        rows.append(item)

    sealed = ObservationTable.model_validate({"columns": columns, "rows": rows}).sealed()
    if extra_source_sha256:
        sealed["source_sha256"] = list(dict.fromkeys([*sealed["source_sha256"], *extra_source_sha256]))
    return sealed


def source_snapshots_to_observations(
    snapshots: list[dict[str, Any]],
    *,
    site_map_by_field: dict[str, int],
    crop_code: str,
) -> list[dict[str, Any]]:
    """将已获取的第三方来源快照归一化为 CleaningEngine 可消费的标准观测记录。"""
    records: list[dict[str, Any]] = []
    for entry in snapshots:
        snap = entry.get("snapshot", entry)
        snap_id = str(entry.get("snapshot_id") or snap.get("snapshot_id") or "")
        acquired_at = snap.get("acquired_at")
        avail_dt = datetime.fromisoformat(acquired_at) if isinstance(acquired_at, str) and acquired_at else None
        obs = snap.get("observations") or {}
        for row in obs.get("rows") or ():
            obj = row.get("object") or {}
            field_ref = str(obj.get("field_ref") or "")
            site_id = site_map_by_field.get(field_ref) or _extract_site_id(field_ref) or 0
            if site_id <= 0:
                continue
            sample = row.get("sample") or {}
            records.append(
                {
                    "site_id": site_id,
                    "field_ref": field_ref,
                    "season_ref": str(obj.get("season_ref") or ""),
                    "crop_code": str(obj.get("crop_code") or crop_code),
                    "crop_variety_no": str(sample.get("variety_no") or ""),
                    "unit_kind": str(sample.get("kind") or "field_season"),
                    "point_ref": str(sample.get("point_ref") or ""),
                    "sample_ref": str(sample.get("sample_ref") or ""),
                    "item_code": f"third_party:{snap_id or 'snapshot'}",
                    "observed_on": row["business_date"],
                    "available_at": avail_dt,
                    "source_channel": "third_party",
                    "revision": 1,
                    "void_reason": "",
                    "measurements_json": dict(row.get("values") or {}),
                }
            )
    return records


def _field_code_aliases(connection: Connection) -> dict[tuple[str, str], str]:
    """从 collection_catalog 单一真源读取 (item_code, field_code) -> 规范变量编码映射。"""
    try:
        from ..persistence.collection_catalog_store import CollectionCatalogStore, CollectionCatalogUnavailable

        rows = CollectionCatalogStore(connection.engine).read()
    except Exception:
        return {}
    aliases: dict[tuple[str, str], str] = {}
    for row in rows:
        item_code = str(row.get("item_code") or "").strip()
        field_code = str(row.get("field_code") or "").strip()
        source_code = str(row.get("source_code") or "").strip()
        if item_code and field_code and source_code and field_code != source_code:
            aliases[(item_code, field_code)] = source_code
    return aliases


def _normalize_asset_rows(connection: Connection, asset_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把平台表单字段编码（如 *_quadrat/*_point）映射为研究模型规范变量编码。"""
    if not asset_rows:
        return asset_rows
    aliases = _field_code_aliases(connection)
    if not aliases:
        return asset_rows
    normalized: list[dict[str, Any]] = []
    for row in asset_rows:
        item_code = str(row.get("item_code") or "").strip()
        measurements = row.get("measurements_json") or {}
        if not item_code or not isinstance(measurements, dict):
            normalized.append(row)
            continue
        merged = dict(measurements)
        changed = False
        for field_code, value in measurements.items():
            canonical = aliases.get((item_code, str(field_code)))
            if canonical and canonical not in merged:
                merged[canonical] = value
                changed = True
        if changed:
            cloned = dict(row)
            cloned["measurements_json"] = merged
            normalized.append(cloned)
        else:
            normalized.append(row)
    return normalized


def build_cleaned_study_dataset(
    connection: Connection,
    *,
    company_id: int,
    study: dict[str, Any],
    definition: dict[str, Any],
    through_date: date | None = None,
    source_snapshots: list[dict[str, Any]] = (),
    extra_observations: list[dict[str, Any]] = (),
    enforce_min_rows: bool = True,
) -> dict[str, Any]:
    """从 research_asset_observations 资产池（及第三方快照）按 cleaning_spec 构表并返回冻结就绪内容。"""
    raw_spec = definition.get("cleaning_spec")
    if raw_spec is not None:
        spec = CleaningPipelineSpec.model_validate(raw_spec)
    else:
        from .registry import default_cleaning_spec

        spec = default_cleaning_spec("strict_research")
    site_ids, site_map, point_refs, entity_info_id, default_variety = _study_site_context(study)
    if not site_ids:
        raise ValueError("Applied study lacks authorized site_id mapping for asset observation query")

    crop_code = str(definition.get("crop_code") or next(iter(site_map.values())).get("crop_code") or "").strip()
    start_date = study.get("observation_start")
    end_date = through_date or study.get("observation_end")

    asset_rows = _normalize_asset_rows(
        connection,
        query_asset_observations(
            connection,
            company_id=company_id,
            crop_code=crop_code,
            site_ids=site_ids,
            entity_info_id=entity_info_id,
            point_refs=point_refs or None,
            start_date=start_date,
            end_date=end_date,
        ),
    )
    site_map_by_field = {meta["field_ref"]: sid for sid, meta in site_map.items()}
    third_party_rows = source_snapshots_to_observations(
        list(source_snapshots),
        site_map_by_field=site_map_by_field,
        crop_code=crop_code,
    )
    all_observations = [*asset_rows, *third_party_rows, *extra_observations]
    if not all_observations:
        raise ValueError("资产池及第三方来源在当前研究范围内暂无可用观测记录")

    variables, _ = _cleaning_variables(definition)
    cleaning_result = CleaningEngine().run(all_observations, spec, variables)
    if cleaning_result.blocked_reason:
        raise ValueError(cleaning_result.blocked_reason)
    if enforce_min_rows and cleaning_result.report.retained_rows < spec.min_required_rows:
        raise ValueError(
            f"清洗后有效样本行仅 {cleaning_result.report.retained_rows} 条，低于最低门槛 {spec.min_required_rows} 条"
        )

    source_sha256 = [
        str(row["source_record_sha256"])
        for row in asset_rows
        if row.get("source_record_sha256")
    ]
    observation_table = build_observation_table(
        cleaning_result,
        definition,
        spec=spec,
        site_map=site_map,
        default_variety=default_variety,
        extra_source_sha256=source_sha256[:1] if source_sha256 else None,
    )

    context = study.get("context_json") or {}
    content: dict[str, Any] = {
        "format": "research_dataset_v2",
        "data_kind": "user_supplied",
        "observations": observation_table,
        "source_snapshot_ids": [
            str(entry["snapshot_id"]) for entry in source_snapshots if entry.get("snapshot_id")
        ],
        "cleaning_report": {
            **cleaning_result.report.to_dict(),
            "time_axis": cleaning_result.time_axis,
            "spec_sha256": identity_sha256(spec.model_dump(mode="json")),
            "asset_observation_count": len(asset_rows),
        },
        "cell_lineage": cleaning_result.cell_lineage,
    }
    if end_date is not None:
        content["collection_through_date"] = end_date.isoformat() if isinstance(end_date, date) else str(end_date)
    if context.get("business_binding"):
        for key in ("business_context", "geometry", "sampling_points"):
            if key in context:
                content[key] = context[key]
    for key in ("scientific_contexts", "field_units"):
        if context.get(key):
            content[key] = context[key]
    return content
