# -*- coding: utf-8 -*-
# @Time    : 2026/12/20 15:31
# @Author  : Codex
# @File    : application.py
"""从受权资产池为已保存模型装配推理和外部评价资料，保留逐格原件身份。"""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from ..contracts.identifiers import identity_sha256
from ..contracts.research.plans import ResearchPlan
from ..execution_contracts import external_input_codes
from ..input_sources.contracts import source_registration
from ..persistence.asset_sync_store import query_asset_observations
from ..runtime.contracts import ObservationTable
from .dataset_builder import _cleaning_variables, _normalize_asset_rows, build_observation_table
from .pipeline import CleaningEngine, CleaningResult, _is_slow_background_feature
from .spec import CleaningPipelineSpec


def _window_start(spec: CleaningPipelineSpec, codes: set[str], start: date | None) -> date | None:
    """目标日回溯须在输出区间前取足特征窗口和滞后。"""
    align = spec.time_alignment
    if not start or align.anchor_mode != "target_driven" or spec.row_grain == "field_season":
        return start
    days = max([align.default_lookback_days] + [
        (rule.lookback_days if rule.lookback_days is not None else align.default_lookback_days) + rule.lag_days
        for code, rule in spec.feature_rules.items() if code in codes])
    return start - timedelta(days=min(days, (start - date.min).days))


def _asset_channels(requirement: dict) -> set[str]:
    """按已登记的来源适配器核对资产通道，不能用其他渠道的同名值替代。"""
    if requirement["source"] == "manual":
        return {"manual"}
    adapter = source_registration(requirement["catalog_binding"])
    channel = {"sentinelhub_s2_l2a": "satellite", "openmeteo_archive": "weather", "soilgrids_wcs": "soil"}.get(adapter)
    if not channel:
        raise ValueError("模型输入尚未登记资产取数通道。")
    return {channel, "third_party"}


def _check_contributor(row: dict, record: dict) -> None:
    """核对回溯和插值实际使用的原件，拒绝晚于目标日或来自另一子样的值。"""
    if record["observed_on"].isoformat() > row["business_date"]:
        raise ValueError("预测和外部验证不能采用目标日之后的实况。")
    sample = row.get("sample")
    if not sample or not record["point_ref"]:
        return
    if record["crop_variety_no"] and record["crop_variety_no"] != sample["variety_no"]:
        raise ValueError("资产来源与预测样本的品种不一致。")
    if record["unit_kind"] in {"plant", "quadrat"} and (record["sample_ref"] or record["point_ref"]) != sample["sample_ref"]:
        raise ValueError("同一位置的不同子样不能跨日配对。")


def _trace_rows(result: CleaningResult, table: dict, spec: CleaningPipelineSpec, lineage: dict) -> None:
    """只引用实际通过修订、窗口选择和聚合的来源，同一原件在台账中保存一次。"""
    slots = defaultdict(list)
    for record in result.source_records:
        point = (
            record["point_ref"]
            if (spec.row_grain in {"point_day", "quadrat_day"} and not result.report.fallback_to_plot_grain)
            else ""
        )
        for code in record["measurements_json"]:
            for member in record.get("_members", [record]):
                if member["measurements_json"].get(code) is not None:
                    slots[point, record["observed_on"], code].append(member)
    for row, raw, methods in zip(table["rows"], result.rows, result.cell_lineage, strict=True):
        cells = {}
        for code, sources in raw.get("_sources", {}).items():
            ids = []
            for point, day in sources:
                for record in slots[point, day, code]:
                    _check_contributor(row, record)
                    ref = str(record["observation_id"])
                    ids.append(ref)
                    lineage["records"][ref] = {
                        k: v.isoformat() if isinstance(v, date) else v for k, v in record.items()
                        if k in {"site_id", "season_ref", "crop_code", "crop_variety_no", "unit_kind", "point_ref",
                                 "sample_ref", "item_code", "item_version", "source_channel", "source_system",
                                 "source_record_id", "revision", "source_record_sha256", "observed_on",
                                 "observed_at", "available_at"}}
            if not ids:
                raise ValueError("无法核对清洗后指标的资产来源。")
            cells[code] = {"method": methods[code], "observed_on": sorted({d.isoformat() for _, d in sources}),
                           "observation_ids": ids}
        lineage["rows"].append({**{k: v for k, v in row.items() if k != "values"}, "cells": cells})


def model_prediction_cutoff(model_json: dict | None) -> date | None:
    """提取模型各已训练节点的时间截断日（仅对按时间切分的非 field_season 模型生效）。"""
    if not isinstance(model_json, dict):
        return None
    cutoffs: list[date] = []
    has_field_season_only = False
    for state in (model_json.get("states") or {}).values():
        if not isinstance(state, dict):
            continue
        if state.get("split_unit") == "field_season":
            has_field_season_only = True
            continue
        if state.get("training_end"):
            cutoffs.append(date.fromisoformat(str(state["training_end"])))
    if not cutoffs and not has_field_season_only:
        for val in (model_json.get("cutoffs") or {}).values():
            if val:
                cutoffs.append(date.fromisoformat(str(val)))
    return max(cutoffs) if cutoffs else None


def require_dates_after_cutoff(observations: dict, model_json: dict | None) -> None:
    """在入队前拦截早于或等于模型训练截断日的业务日期，返回明确中文提示。"""
    cutoff = model_prediction_cutoff(model_json)
    if cutoff is None:
        return
    cutoff_str = cutoff.isoformat()
    for row in observations.get("rows") or ():
        day = str(row.get("business_date") or "").strip()
        if day and day <= cutoff_str:
            raise ValueError(f"该模型按时间切分训练（训练截断日 {cutoff_str}），业务日期须晚于 {cutoff_str}。")


def asset_application_data(runtime, owner, definition: dict, sites: tuple[int, ...],
                           start: date | None, end: date | None, *, validation: bool,
                           model_json: dict | None = None) -> dict:
    """使用模型固化清洗规则和当前企业 RLS。验证保留实测目标，预测不依赖标签。"""
    plan = ResearchPlan.model_validate(definition)
    spec = plan.cleaning_spec
    if not spec or not plan.crop_code:
        raise ValueError("自动取数需要模型固化的作物和 cleaning_spec。")
    cutoff = model_prediction_cutoff(model_json)
    if cutoff is not None:
        if end is not None and end <= cutoff:
            raise ValueError(f"该模型按时间切分训练（训练截断日 {cutoff.isoformat()}），所选日期须晚于 {cutoff.isoformat()}。")
        min_output_date = cutoff + timedelta(days=1)
        start = max(start, min_output_date) if start is not None else min_output_date
    codes = external_input_codes(plan, "predict")
    if validation:
        codes.update(plan.evaluation.target_codes)
    variables, _ = _cleaning_variables(definition)
    variables = [v for v in variables if v["code"] in codes]
    requirements = {r["variable_code"]: r for r in definition["collection_requirements"] if r["variable_code"] in codes}
    channels = {code: _asset_channels(rule) for code, rule in requirements.items()}
    if not codes or set(channels) != codes:
        raise ValueError("模型缺少可用于资产取数的准确输入合同。")
    as_of = datetime.now(timezone.utc)
    window_start = _window_start(spec, codes, start)
    carry = (spec.time_alignment.anchor_mode == "target_driven" and spec.row_grain != "field_season"
             and spec.time_alignment.season_carry_slow_features and any(_is_slow_background_feature(c) for c in codes))
    with runtime.designs.store.transaction(owner) as tx:
        rows = query_asset_observations(tx.connection, company_id=owner.company.company_id,
                                        crop_code=plan.crop_code, site_ids=list(sites),
                                        start_date=None if carry else window_start, end_date=end)
        rows = _normalize_asset_rows(tx.connection, rows)
    groups = defaultdict(list)
    samples = {}
    for row in rows:
        if row["available_at"] > as_of:
            continue
        # 同名人工值不能代替气象或卫星。不同季次不能共享去重、回溯和插值窗口。
        scale = "field_season" if row["unit_kind"] == "plot" else row["unit_kind"]
        values = {k: v for k, v in row["measurements_json"].items() if k in codes
                  and row["source_channel"] in channels[k] and requirements[k]["unit_kind"] == scale}
        if not values:
            continue
        group = row["site_id"], row["season_ref"]
        if spec.row_grain in {"point_day", "quadrat_day"} and row["point_ref"]:
            slot = group, row["point_ref"], row["observed_on"]
            sample = row["sample_ref"] or row["point_ref"], row["crop_variety_no"]
            if samples.setdefault(slot, sample) != sample:
                raise ValueError("同一采样单元存在不能合并的子样或品种。")
        groups[group].append({**row, "measurements_json": values})

    # 只投影数据端口，不改变模型的目标尺度、清洗策略或制品。
    projection = {**definition, "input_recipes": {"observations": {
        "kind": "observations", "variable_codes": [v["code"] for v in variables]}}}
    lineage = {"spec_sha256": identity_sha256(spec.model_dump(mode="json")), "site_ids": list(sites),
               "start_date": start.isoformat() if start else None, "end_date": end.isoformat() if end else None,
               "as_of": as_of.isoformat(), "records": {}, "rows": []}
    input_requires_inplot = any(
        req.unit_kind != "field_season"
        for req in plan.collection_requirements
        if req.variable_code in codes
    )
    target_codes = set(plan.evaluation.target_codes) if plan.evaluation else {
        v.code for v in plan.variables if v.role in {"target", "validation"}
    }
    declared_target_kind = next(
        (
            req.unit_kind
            for req in plan.collection_requirements
            if req.variable_code in target_codes and req.unit_kind in {"point", "plant", "quadrat"}
        ),
        "",
    )
    effective_end = end
    if not validation and effective_end is None:
        latest_obs = max((r["observed_on"] for r in rows if r["available_at"] <= as_of), default=None)
        if latest_obs is None:
            raise ValueError("所选地块缺少同企业、同作物且满足模型清洗规则的有效数据。")
        effective_end = latest_obs
    effective_start = start
    if not validation and effective_start is None:
        earliest_obs = min((r["observed_on"] for r in rows if r["available_at"] <= as_of), default=effective_end)
        effective_start = earliest_obs
    if not validation and effective_start is not None and effective_end is not None and effective_start > effective_end:
        raise ValueError(
            f"所选地块在模型训练截断日（{cutoff.isoformat()}）之后暂无可用资产观测数据。"
            if cutoff is not None
            else "所选地块暂无满足模型清洗规则的可用资产观测数据。"
        )
    engine = CleaningEngine(
        trace_sources=True,
        prediction_window=None if validation else (effective_start, effective_end),
    )
    combined, covered = [], set()
    columns = []
    for (site, _), records in groups.items():
        if window_start and not any(r["observed_on"] >= window_start for r in records):
            continue
        if start and start == end and site in covered:
            raise ValueError("目标日对应多个种植季，无法确定唯一的预测对象。")
        result = engine.run(records, spec, variables, as_of=as_of)
        if result.blocked_reason:
            raise ValueError(result.blocked_reason)
        if result.report.fallback_to_plot_grain and (validation or input_requires_inplot):
            raise ValueError("资产缺少模型要求的地块内采样单元。")
        selected = [
            (r, lin)
            for r, lin in zip(result.rows, result.cell_lineage, strict=True)
            if (not start or date.fromisoformat(r["observed_on"] or r["period_end"]) >= start)
            and (not end or date.fromisoformat(r["observed_on"] or r["period_end"]) <= end)
            and all(r.get(c) is not None for c in codes)
        ]
        if not selected:
            continue
        result.rows, result.cell_lineage = map(list, zip(*selected))
        table = build_observation_table(result, projection, spec=spec, site_map={})
        if result.report.fallback_to_plot_grain and declared_target_kind:
            default_variety = next(
                (str(r.get("crop_variety_no") or "").strip() for r in records if str(r.get("crop_variety_no") or "").strip()),
                "default",
            )
            for row in table["rows"]:
                if not row.get("sample"):
                    ref = f"plot-{site}"
                    row["sample"] = {
                        "kind": declared_target_kind,
                        "point_ref": ref,
                        "sample_ref": ref,
                        "variety_no": default_variety,
                    }
        columns = table["columns"]
        _trace_rows(result, table, spec, lineage)
        combined.extend(table["rows"])
        covered.add(site)
    if covered != set(sites):
        raise ValueError("所选地块缺少同企业、同作物且满足模型清洗规则的有效数据。")
    observations = ObservationTable.model_validate({"columns": columns, "rows": combined})
    return {"format": "research_dataset_v2", "data_kind": "asset_pool_observed", "asset_lineage": lineage,
            "observations": observations.sealed(), "source_snapshot_ids": []}
