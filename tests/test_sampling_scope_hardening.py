# -*- coding: utf-8 -*-
# @Time    : 2026/12/04 15:50
# @Author  : Codex
# @File    : test_sampling_scope_hardening.py
"""验证采集对象空间范围、破坏性样本唯一性、跨尺度配对与覆盖阻断正反例。"""

from copy import deepcopy
from datetime import date
import os
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from modarchitect.api import create_app
from modarchitect.collection_archives import SINGLE_HARVEST_SAMPLE_PROFILES, requires_unique_sample_per_date
from modarchitect.collection_coverage import (
    planned_model_coverage,
    require_activatable_coverage,
    requires_location_matched_quadrat,
)
from modarchitect.contracts.research.business_context import DirectStudyStart
from modarchitect.study_calendar import ActivateCollection, expand_calendar
from modarchitect.study_loop import _present_manual_rules

FIELD_POLYGON = {
    "type": "Polygon",
    "coordinates": [[[116.0, 39.0], [116.02, 39.0], [116.02, 39.02], [116.0, 39.02], [116.0, 39.0]]],
}


def _direct_payload(sampling_points, point_refs):
    """构造最小合法业务直连实施载荷，用于几何与拓扑正反例检验。"""
    return {
        "design_id": str(uuid4()),
        "name": "几何校验测试地块",
        "provider_name": "local_simulation",
        "company_id": 1,
        "site_id": 101,
        "entity_id": 201,
        "entity_info_id": 301,
        "crop_variety_no": "V1",
        "sowing_date": "2026-04-01",
        "harvest_date": "2026-09-01",
        "geometry": FIELD_POLYGON,
        "sampling_points": sampling_points,
        "collection_locations": [
            {
                "item_code": "manual_potato_tuber_harvest",
                "item_version": "2026-12-02.2",
                "point_refs": point_refs,
                "collectors": [{"point_ref": ref, "collector_ref": "c1"} for ref in point_refs],
            }
        ],
    }


def _study_context(point_refs=("P01",)):
    """构造最小冻结实例上下文供日历展开与覆盖率计算复用。"""
    obj = {"field_ref": "field_1", "season_ref": "season_1", "crop_code": "potato"}
    return {
        "study_id": uuid4(),
        "observation_start": date(2026, 7, 1),
        "observation_end": date(2026, 7, 31),
        "context_json": {
            "objects": [{"object": obj}],
            "sampling_points": [
                {
                    "object": obj,
                    "point_ref": ref,
                    "name": "区域" + ref,
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[116.001 + i * 0.004, 39.001], [116.003 + i * 0.004, 39.001],
                                         [116.003 + i * 0.004, 39.003], [116.001 + i * 0.004, 39.003],
                                         [116.001 + i * 0.004, 39.001]]],
                    },
                }
                for i, ref in enumerate(point_refs)
            ],
            "business_binding": {"crop_variety_no": "V1"},
            "business_context": {
                "name": "测试地块", "provider_name": "local_simulation",
                "company_id": 1, "site_id": 101, "entity_id": 201, "entity_info_id": 301,
            },
            "geometry": FIELD_POLYGON,
        },
    }


def _manual_rule(rule_code, *, item_code, unit_kind, profile_code=None, window_start="2026-07-01",
                 window_end="2026-07-15", interval_days=14, variable_code="y"):
    """构造最小人工规则字典，支持覆盖破坏性、豁免与无归档历史规则。"""
    rule = {
        "rule_code": rule_code,
        "item_code": item_code,
        "item_version": "2026-12-02.2",
        "form_code": "form_" + item_code,
        "form_version": "1",
        "display_name": item_code,
        "unit_kind": unit_kind,
        "window_start": window_start,
        "window_end": window_end,
        "interval_days": interval_days,
        "local_time": "09:00",
        "indicators": [{"key": "k_" + variable_code, "variable": {"code": variable_code}}],
    }
    if profile_code is not None:
        rule["archive"] = {
            "profile_code": profile_code,
            "profile_name": profile_code,
            "process": "harvest",
            "sampling_impact": "destructive",
            "storage_table": "research_obs_" + profile_code,
            "contract_sha256": "a" * 64,
        }
    return rule


def _plan_definition(*, purpose="train", x_kind="point", y_kind="quadrat", target_codes=("y",),
                     incomplete_rows=None, min_units=5, min_obs=3):
    """构造最小研究方案定义用于配对与覆盖率验证。"""
    definition = {
        "purpose": purpose,
        "variables": [
            {"code": "x", "name": "冠层覆盖度", "unit": "1"},
            {"code": "y", "name": "块茎干物质", "unit": "kg/ha"},
        ],
        "collection_requirements": [
            {
                "code": "req_x", "variable_code": "x", "source": "manual", "unit_kind": x_kind,
                "minimum_independent_units": min_units, "minimum_observations_per_unit": min_obs,
            },
            {
                "code": "req_y", "variable_code": "y", "source": "manual", "unit_kind": y_kind,
                "minimum_independent_units": min_units, "minimum_observations_per_unit": min_obs,
            },
        ],
        "input_recipes": {"obs": {"kind": "observations", "variable_codes": ["x", "y"]}},
        "evaluation": {"target_codes": list(target_codes)},
    }
    if incomplete_rows is not None:
        definition["observation_alignment"] = {
            "version": "1.0", "purpose": "retrospective", "incomplete_rows": incomplete_rows, "past_inputs": [],
        }
    return definition


# --- 改造项 1：单次破坏性采样跨日复用阻断（含豁免与历史兼容） ---


@pytest.mark.parametrize("profile_code", sorted(SINGLE_HARVEST_SAMPLE_PROFILES))
def test_destructive_profile_multi_date_rejects_reused_sample_refs(profile_code):
    """T1-N1：8 类单次破坏性采收在多日计划中拒绝复用固定 sample_refs。"""
    unit_kind = "plant" if profile_code == "plant_fresh_biomass" else "quadrat"
    study = _study_context(("P01",))
    rule = _manual_rule("manual_dest", item_code="item_" + profile_code, unit_kind=unit_kind,
                        profile_code=profile_code, window_start="2026-07-01", window_end="2026-07-15", interval_days=14)
    assert requires_unique_sample_per_date(rule) is True
    presented = _present_manual_rules([rule])
    assert presented[0]["requires_unique_sample_per_date"] is True
    assert presented[0]["planned_dates"] == ["2026-07-01", "2026-07-15"]

    reused = ActivateCollection.model_validate({
        "bindings": [{
            "rule_code": "manual_dest", "field_ref": "field_1", "point_ref": "P01",
            "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P01"],
        }],
        "auto_train": False,
    })
    with pytest.raises(ValueError, match="samples_by_date"):
        expand_calendar(study, presented, [], reused)


def test_destructive_profile_multi_date_rejects_duplicate_sample_across_dates():
    """T1-N2：破坏性多日使用 samples_by_date 时，跨不同日期重名样方编号同样拒绝。"""
    study = _study_context(("P01",))
    rule = _manual_rule("manual_tuber", item_code="manual_potato_tuber_harvest", unit_kind="quadrat",
                        profile_code="tuber_harvest", window_start="2026-07-01", window_end="2026-07-29", interval_days=14)
    duplicate = ActivateCollection.model_validate({
        "bindings": [{
            "rule_code": "manual_tuber", "field_ref": "field_1", "point_ref": "P01",
            "variety_no": "V1", "collector_ref": "c1",
            "samples_by_date": {
                "2026-07-01": ["P01-Q1"],
                "2026-07-15": ["P01-Q2"],
                "2026-07-29": ["P01-Q1"],
            },
        }],
        "auto_train": False,
    })
    with pytest.raises(ValueError, match="cannot reuse the same sample_ref"):
        expand_calendar(study, [rule], [], duplicate)


def test_destructive_single_date_and_unique_per_date_samples_pass():
    """T1-P1 & T1-P2：单日破坏性采收可沿用点位编号；多日破坏性采收逐日不重名通过。"""
    study = _study_context(("P01",))
    single_day_rule = _manual_rule("manual_single", item_code="manual_potato_tuber_harvest", unit_kind="quadrat",
                                   profile_code="tuber_harvest", window_start="2026-07-15", window_end="2026-07-15", interval_days=14)
    single_body = ActivateCollection.model_validate({
        "bindings": [{
            "rule_code": "manual_single", "field_ref": "field_1", "point_ref": "P01",
            "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P01"],
        }],
        "auto_train": False,
    })
    rows_single = expand_calendar(study, _present_manual_rules([single_day_rule]), [], single_body)
    assert len(rows_single) == 1
    assert "requires_unique_sample_per_date" not in rows_single[0]["spec"]["rule"]
    assert "planned_dates" not in rows_single[0]["spec"]["rule"]

    multi_day_rule = _manual_rule("manual_multi", item_code="manual_potato_tuber_harvest", unit_kind="quadrat",
                                  profile_code="tuber_harvest", window_start="2026-07-01", window_end="2026-07-29", interval_days=14)
    multi_body = ActivateCollection.model_validate({
        "bindings": [{
            "rule_code": "manual_multi", "field_ref": "field_1", "point_ref": "P01",
            "variety_no": "V1", "collector_ref": "c1",
            "samples_by_date": {
                "2026-07-01": ["P01-D1"],
                "2026-07-15": ["P01-D2"],
                "2026-07-29": ["P01-D3"],
            },
        }],
        "auto_train": False,
    })
    rows_multi = expand_calendar(study, [multi_day_rule], [], multi_body)
    assert [row["spec"]["request"]["sample_ref"] for row in rows_multi] == ["P01-D1", "P01-D2", "P01-D3"]


@pytest.mark.parametrize("profile_code", ["forage_sample_chain", "fruit_harvest", "fruit_period_yield", None])
def test_non_single_harvest_and_legacy_rules_allow_repeated_sample_refs(profile_code):
    """T1-P3 & T6-H1：苜蓿多茬刈割、番茄分批采果及无归档历史旧规则允许跨日复用 sample_ref。"""
    study = _study_context(("P01",))
    rule = _manual_rule("manual_exempt", item_code="item_exempt", unit_kind="quadrat",
                        profile_code=profile_code, window_start="2026-07-01", window_end="2026-07-15", interval_days=14)
    assert requires_unique_sample_per_date(rule) is False
    body = ActivateCollection.model_validate({
        "bindings": [{
            "rule_code": "manual_exempt", "field_ref": "field_1", "point_ref": "P01",
            "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["Q01"],
        }],
        "auto_train": False,
    })
    rows = expand_calendar(study, [rule], [], body)
    assert len(rows) == 2


# --- 改造项 2 & 项 5：跨项点位错配覆盖阻断与门槛对照 ---


def test_disjoint_and_partial_gap_coverage_blocking_rules():
    """T2-P1/P2/N1/N2 & T5-P1：零覆盖及跨项点位错配阻断，训练门槛继续报告真实单元下界。"""
    study = _study_context(("P01", "P02"))
    ctx = study["context_json"]
    rule_x = _manual_rule("r_x", item_code="item_x", unit_kind="point", variable_code="x", window_start="2026-07-01", window_end="2026-07-01")
    rule_y = _manual_rule("r_y", item_code="item_y", unit_kind="quadrat", variable_code="y", window_start="2026-07-01", window_end="2026-07-01")

    # T2-N1: x 仅绑 P01，y 仅绑 P02 → complete_rows == 0，必须阻断
    study_disjoint = deepcopy(study)
    study_disjoint["context_json"]["collection_locations"] = [
        {"item_code": "item_x", "item_version": "2026-12-02.2", "point_refs": ["P01"]},
        {"item_code": "item_y", "item_version": "2026-12-02.2", "point_refs": ["P02"]},
    ]
    body_disjoint = ActivateCollection.model_validate({
        "bindings": [
            {"rule_code": "r_x", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1"},
            {"rule_code": "r_y", "field_ref": "field_1", "point_ref": "P02", "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P02"]},
        ],
        "auto_train": False,
    })
    events_disjoint = expand_calendar(study_disjoint, [rule_x, rule_y], [], body_disjoint)
    definition_strict = _plan_definition(purpose="train", min_units=5, min_obs=3)
    cov_disjoint = planned_model_coverage(definition_strict, study_disjoint["context_json"], events_disjoint)
    assert cov_disjoint["complete_rows"] == 0
    assert cov_disjoint["can_activate"] is False
    assert cov_disjoint["unpaired_locations"] == [{"variable_code": "x", "point_refs": ["P02"]}]
    with pytest.raises(ValueError, match="没有可完整配对"):
        require_activatable_coverage(definition_strict, cov_disjoint)

    # T2-N2 & T2-P2: x 仅绑 P01，y 绑 P01 和 P02 → 1 完整 1 缺口
    study_partial = deepcopy(study)
    study_partial["context_json"]["collection_locations"] = [
        {"item_code": "item_x", "item_version": "2026-12-02.2", "point_refs": ["P01"]},
        {"item_code": "item_y", "item_version": "2026-12-02.2", "point_refs": ["P01", "P02"]},
    ]
    body_partial = ActivateCollection.model_validate({
        "bindings": [
            {"rule_code": "r_x", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1"},
            {"rule_code": "r_y", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P01"]},
            {"rule_code": "r_y", "field_ref": "field_1", "point_ref": "P02", "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P02"]},
        ],
        "auto_train": False,
    })
    events_partial = expand_calendar(study_partial, [rule_x, rule_y], [], body_partial)
    cov_strict = planned_model_coverage(definition_strict, study_partial["context_json"], events_partial)
    assert cov_strict["complete_rows"] == 1 and cov_strict["incomplete_rows"] == 1
    assert cov_strict["can_activate"] is False
    assert cov_strict["unpaired_locations"] == [{"variable_code": "x", "point_refs": ["P02"]}]
    with pytest.raises(ValueError, match="缺少采样位置"):
        require_activatable_coverage(definition_strict, cov_strict)

    definition_exclude = _plan_definition(purpose="train", incomplete_rows="exclude", min_units=5, min_obs=3)
    cov_exclude = planned_model_coverage(definition_exclude, study_partial["context_json"], events_partial)
    assert cov_exclude["can_activate"] is False
    with pytest.raises(ValueError, match="缺少采样位置"):
        require_activatable_coverage(definition_exclude, cov_exclude)

    # T5-P1：即使阻断，threshold_summary 仍准确提示单地块的原规格差距
    by_var = {row["variable_code"]: row for row in cov_exclude["threshold_summary"]}
    assert by_var["x"]["planned_independent_units"] == 1
    assert by_var["x"]["required_independent_units"] == 5
    assert by_var["x"]["met_by_this_study"] is False

    # 非训练/拟合/评价（explore）即使缺口也放行
    definition_explore = _plan_definition(purpose="explore")
    cov_explore = planned_model_coverage(definition_explore, study_disjoint["context_json"], events_disjoint)
    assert cov_explore["can_activate"] is True
    require_activatable_coverage(definition_explore, cov_explore)

    # T2-P1: 全部对齐 → 正常通过
    body_aligned = ActivateCollection.model_validate({
        "bindings": [
            {"rule_code": "r_x", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1"},
            {"rule_code": "r_x", "field_ref": "field_1", "point_ref": "P02", "variety_no": "V1", "collector_ref": "c1"},
            {"rule_code": "r_y", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P01"]},
            {"rule_code": "r_y", "field_ref": "field_1", "point_ref": "P02", "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P02"]},
        ],
        "auto_train": False,
    })
    events_aligned = expand_calendar(study, [rule_x, rule_y], [], body_aligned)
    cov_aligned = planned_model_coverage(definition_strict, ctx, events_aligned)
    assert cov_aligned["status"] == "covered" and cov_aligned["can_activate"] is True
    require_activatable_coverage(definition_strict, cov_aligned)


# --- 改造项 3A：几何重合与多边形面积重叠校验 ---


def test_adjacent_touching_polygons_are_allowed():
    """T3-P1：相邻共享边界的两个样方多边形（交集面积为 0）允许通过。"""
    p1 = {"point_ref": "Q01", "name": "样方一", "geometry": {
        "type": "Polygon", "coordinates": [[[116.002, 39.002], [116.006, 39.002], [116.006, 39.006], [116.002, 39.006], [116.002, 39.002]]]}}
    p2 = {"point_ref": "Q02", "name": "样方二", "geometry": {
        "type": "Polygon", "coordinates": [[[116.006, 39.002], [116.010, 39.002], [116.010, 39.006], [116.006, 39.006], [116.006, 39.002]]]}}
    parsed = DirectStudyStart.model_validate(_direct_payload([p1, p2], ["Q01", "Q02"]))
    assert len(parsed.sampling_points) == 2


def test_identical_points_and_overlapping_polygons_are_rejected():
    """T3-N1 & T3-N2：相同坐标点与面积重叠多边形直接拒绝。"""
    dup_pts = [
        {"point_ref": "P01", "name": "点一", "geometry": {"type": "Point", "coordinates": [116.005, 39.005]}},
        {"point_ref": "P02", "name": "点二", "geometry": {"type": "Point", "coordinates": [116.005, 39.005]}},
    ]
    with pytest.raises(ValueError, match="identical geometry"):
        DirectStudyStart.model_validate(_direct_payload(dup_pts, ["P01", "P02"]))

    overlap_polys = [
        {"point_ref": "Q01", "name": "样方一", "geometry": {
            "type": "Polygon", "coordinates": [[[116.002, 39.002], [116.008, 39.002], [116.008, 39.008], [116.002, 39.008], [116.002, 39.002]]]}},
        {"point_ref": "Q02", "name": "样方二", "geometry": {
            "type": "Polygon", "coordinates": [[[116.006, 39.004], [116.012, 39.004], [116.012, 39.010], [116.006, 39.010], [116.006, 39.004]]]}},
    ]
    with pytest.raises(ValueError, match="overlap in area"):
        DirectStudyStart.model_validate(_direct_payload(overlap_polys, ["Q01", "Q02"]))


# --- 改造项 4：point ↔ quadrat 配对前置校验 ---


def test_point_target_with_quadrat_input_enforces_location_matched_sample_ref():
    """T4-P1 & T4-N1：目标含 point 且含 quadrat 时，前置校验 sample_ref 必须等于 point_ref。"""
    study = _study_context(("P01",))
    rule_point = _manual_rule("r_p", item_code="item_p", unit_kind="point", variable_code="y", window_start="2026-07-01", window_end="2026-07-01")
    rule_quadrat = _manual_rule("r_q", item_code="item_q", unit_kind="quadrat", variable_code="x", window_start="2026-07-01", window_end="2026-07-01")
    definition = _plan_definition(purpose="train", x_kind="quadrat", y_kind="point", target_codes=("y",))
    assert requires_location_matched_quadrat(definition) is True

    mismatched = ActivateCollection.model_validate({
        "bindings": [
            {"rule_code": "r_p", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1"},
            {"rule_code": "r_q", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["SUB-1"]},
        ],
        "auto_train": False,
    })
    with pytest.raises(ValueError, match="quadrat sample_ref to match its assigned point_ref"):
        expand_calendar(study, [rule_point, rule_quadrat], [], mismatched, definition=definition)

    matched = ActivateCollection.model_validate({
        "bindings": [
            {"rule_code": "r_p", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1"},
            {"rule_code": "r_q", "field_ref": "field_1", "point_ref": "P01", "variety_no": "V1", "collector_ref": "c1", "sample_refs": ["P01"]},
        ],
        "auto_train": False,
    })
    rows = expand_calendar(study, [rule_point, rule_quadrat], [], matched, definition=definition)
    assert len(rows) == 2


# --- 真实 PostgreSQL + HTTP API（31A / 31B / 31C）端到端闭环正反例 ---


def test_http_31a_31b_31c_enforce_geometry_and_coverage_blocking(monkeypatch):
    """通过真实 API + v3 马铃薯多采集项模板验证 31A 重叠 422、31B 破坏性复用 422、31C 错配阻断 422 与正例 201。"""
    from modarchitect.collection_catalog import plan_selection
    from modarchitect.contracts.research.drafts import draft_file

    url = os.getenv("MODARCHITECT_TEST_V3_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_V3_DATABASE_URL (v3 registered PostgreSQL)")

    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "hardening-e2e-ws-" * 3)
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "hardening-e2e-coll-" * 3)
    original_get = httpx.get

    def variety_stub(target_url, **kwargs):
        if str(target_url).endswith("/api/crops/varieties"):
            crop = kwargs["params"]["crop_code"]
            return httpx.Response(200, json=[{"variety_no": "sim-" + crop, "crop_code": crop, "variety_name": "测试品种"}], request=httpx.Request("GET", target_url))
        if "/api/crops/varieties/sim-" in str(target_url):
            number = str(target_url).rsplit("/", 1)[1]
            return httpx.Response(200, json={"variety_no": number, "crop_code": number.removeprefix("sim-")}, request=httpx.Request("GET", target_url))
        return original_get(target_url, **kwargs)

    monkeypatch.setattr(httpx, "get", variety_stub)
    headers = {"X-Modarchitect-Api-Key": "hardening-test-api-key"}
    with TestClient(create_app(database_url=url, api_key=headers["X-Modarchitect-Api-Key"], authentication_mode="api_key")) as client:
        tpl = client.get("/api/v1/research/study-templates/tomato-morphology-fresh-mass", headers=headers).raise_for_status().json()
        definition = deepcopy(tpl["definition"])
        definition["crop_code"] = "tomato"
        definition["business_context"] = {
            "name": "番茄实测硬化验证地块", "provider_name": "engineering",
            "company_id": 1, "site_id": 101, "entity_id": 201, "entity_info_id": 301,
        }
        selection = plan_selection(definition)
        resolved = client.post("/api/v1/model-center/collection-items/resolve", headers=headers,
                               json=selection.model_dump(mode="json")).raise_for_status().json()
        resolved_items = [item for category in resolved["categories"] for item in category["items"]]
        manual_items = [item for item in resolved_items if not item["is_automatic"]]
        assert len(manual_items) >= 2
        definition["observation_windows"] = [{"start_month_day": "05-01", "end_month_day": "05-29"}]
        definition["collection_plan"] = [
            (
                {
                    "item_code": item["item_code"], "item_version": item["item_version"], "enabled": True,
                    "frequency_mode": "interval", "interval_days": 1, "local_time": "02:00",
                }
                if item["is_automatic"]
                else {
                    "item_code": item["item_code"], "item_version": item["item_version"], "enabled": True,
                    "frequency_mode": "interval", "interval_days": 14,
                    "completion_window": {"duration_days": 1},
                    "assignment": "specified_collector", "collector_ref": "c1",
                }
            )
            for item in resolved_items
        ]
        save_resp = client.post(
            "/api/v1/research/design-saves",
            headers={**headers, "Idempotency-Key": str(uuid4())},
            json={"configuration": draft_file(definition), "provider_name": "engineering", "company_id": 1},
        )
        assert save_resp.status_code == 200, save_resp.text
        source = save_resp.json()
        published = client.post(
            "/api/v1/research/design-drafts/" + source["design_id"] + "/publish",
            headers=headers,
            params={"provider_name": "engineering", "company_id": 1},
            json={"expected_revision": source["revision"]},
        ).raise_for_status().json()

        base_study = {
            "design_id": source["design_id"],
            "design_version_id": published["design_version_id"],
            "name": "马铃薯实测硬化验证地块",
            "provider_name": "engineering",
            "company_id": 1,
            "site_id": 101,
            "entity_id": 201,
            "entity_info_id": 301,
            "crop_variety_no": "sim-tomato",
            "sowing_date": "2025-05-01",
            "harvest_date": "2025-05-29",
            "geometry": FIELD_POLYGON,
        }

        def _loc_list(assign_fn):
            rows = []
            manual_idx = 0
            for item in resolved_items:
                if item["is_automatic"]:
                    rows.append({"item_code": item["item_code"], "item_version": item["item_version"], "point_refs": []})
                else:
                    refs = assign_fn(manual_idx) if item.get("requires_sampling_points") else []
                    manual_idx += 1
                    rows.append({
                        "item_code": item["item_code"], "item_version": item["item_version"],
                        "point_refs": refs,
                        "collectors": [{"point_ref": ref, "collector_ref": "c1"} for ref in (refs or [None])],
                    })
            return rows

        # 31A 反例：面积重叠的两个样方多边形直接 422
        overlapping = deepcopy(base_study)
        overlapping["sampling_points"] = [
            {"point_ref": "Q01", "name": "样方一", "geometry": {
                "type": "Polygon", "coordinates": [[[116.001, 39.001], [116.006, 39.001], [116.006, 39.006], [116.001, 39.006], [116.001, 39.001]]]}},
            {"point_ref": "Q02", "name": "样方二", "geometry": {
                "type": "Polygon", "coordinates": [[[116.004, 39.003], [116.009, 39.003], [116.009, 39.008], [116.004, 39.008], [116.004, 39.003]]]}},
        ]
        overlapping["collection_locations"] = _loc_list(lambda _: ["Q01", "Q02"])
        assert client.post("/api/v1/research/studies/collection-requirements", headers=headers, json=overlapping).status_code == 422

        # 31A 正例（相邻但不重叠多边形）+ 31B 破坏性多日复用反例 + 31C 错配阻断反例
        adjacent_points = [
            {"point_ref": "Q01", "name": "样方一", "geometry": {
                "type": "Polygon", "coordinates": [[[116.001, 39.001], [116.005, 39.001], [116.005, 39.005], [116.001, 39.005], [116.001, 39.001]]]}},
            {"point_ref": "Q02", "name": "样方二", "geometry": {
                "type": "Polygon", "coordinates": [[[116.005, 39.001], [116.009, 39.001], [116.009, 39.005], [116.005, 39.005], [116.005, 39.001]]]}},
        ]
        disjoint = deepcopy(base_study)
        disjoint["sampling_points"] = adjacent_points
        disjoint["collection_locations"] = _loc_list(lambda idx: ["Q01" if idx == 0 else "Q02"])
        req_resp = client.post("/api/v1/research/studies/collection-requirements", headers=headers, json=disjoint)
        assert req_resp.status_code == 200, req_resp.text
        required = req_resp.json()
        destructive_rules = [r for r in required["manual_rules"] if r["requires_unique_sample_per_date"]]
        assert destructive_rules and len(destructive_rules[0]["planned_dates"]) == 3

        def _build_bindings(req_data, *, reuse_destructive: bool, align_plant_samples: bool = False):
            rows = []
            for rule in req_data["manual_rules"]:
                loc = next(row for row in req_data["collection_locations"] if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"]))
                for entry in req_data["objects"]:
                    for pref in ([None] if rule["unit_kind"] == "field_season" else loc["point_refs"]):
                        b = {
                            "rule_code": rule["rule_code"],
                            "field_ref": entry["object"]["field_ref"],
                            "point_ref": pref,
                            "variety_no": req_data["business_binding"]["crop_variety_no"],
                            "collector_ref": "c1",
                        }
                        if rule["unit_kind"] in {"plant", "quadrat"}:
                            if (rule["requires_unique_sample_per_date"] or (align_plant_samples and rule["unit_kind"] == "plant")) and not reuse_destructive:
                                b["samples_by_date"] = {day: [f"{pref}-D{i + 1}"] for i, day in enumerate(rule["planned_dates"])}
                            else:
                                b["sample_refs"] = [pref]
                        rows.append(b)
            return rows

        # 31B 反例：多日破坏性采收复用 sample_refs → 422
        reused_payload = {"study": disjoint, "collection": {"bindings": _build_bindings(required, reuse_destructive=True), "auto_train": False}}
        assert client.post("/api/v1/research/studies/collection-preview", headers=headers, json=reused_payload).status_code == 422

        # 31B 覆盖诊断 + 31C 跨项点位错配 422 阻断
        disjoint_payload = {"study": disjoint, "collection": {"bindings": _build_bindings(required, reuse_destructive=False), "auto_train": False}}
        prev_resp = client.post("/api/v1/research/studies/collection-preview", headers=headers, json=disjoint_payload)
        assert prev_resp.status_code == 200, prev_resp.text
        cov = prev_resp.json()["model_data_coverage"]
        assert cov["complete_rows"] == 0 and cov["can_activate"] is False
        assert cov["activation_block_reason"] and cov["unpaired_locations"] and cov["threshold_summary"]

        disjoint_payload["preview_sha256"] = prev_resp.json()["preview_sha256"]
        impl_blocked = client.post("/api/v1/research/studies/implement", headers={**headers, "Idempotency-Key": str(uuid4())}, json=disjoint_payload)
        assert impl_blocked.status_code == 422, impl_blocked.text

        # 正例：跨项点位对齐到 Q01 且破坏性采收逐日不重名 → 31B 200 (can_activate=True) + 31C 201
        aligned = deepcopy(base_study)
        aligned["sampling_points"] = [adjacent_points[0]]
        aligned["collection_locations"] = _loc_list(lambda _: ["Q01"])
        req_aligned = client.post("/api/v1/research/studies/collection-requirements", headers=headers, json=aligned).raise_for_status().json()
        aligned_payload = {"study": aligned, "collection": {"bindings": _build_bindings(req_aligned, reuse_destructive=False, align_plant_samples=True), "auto_train": False}}
        prev_ok = client.post("/api/v1/research/studies/collection-preview", headers=headers, json=aligned_payload).raise_for_status().json()
        assert prev_ok["model_data_coverage"]["can_activate"] is True, prev_ok["model_data_coverage"]
        assert prev_ok["model_data_coverage"]["complete_rows"] == 3
        aligned_payload["preview_sha256"] = prev_ok["preview_sha256"]
        impl_ok = client.post("/api/v1/research/studies/implement", headers={**headers, "Idempotency-Key": str(uuid4())}, json=aligned_payload)
        assert impl_ok.status_code == 201, impl_ok.text
