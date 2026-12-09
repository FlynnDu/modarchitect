# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:21
# @Author  : Codex
# @File    : test_relationship_graph_fixes.py
"""验证关系网复审 #1–#6 修复：聚合键、全周期滞后配对、T3显式跨尺度聚合与旁路门禁。"""

from copy import deepcopy
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from modarchitect.collection_coverage import planned_model_coverage
from modarchitect.collection_tasks import CollectionTaskRequest, ResearchCollectionTasks
from modarchitect.contracts.enterprise.identity import (
    CompanyIdentity,
    VerifiedPrincipal,
)
from modarchitect.contracts.research.business_context import (
    DirectStudyStart,
    validate_non_overlapping_geometries,
)
from modarchitect.contracts.research.field_selection import SelectedResearchFields
from modarchitect.contracts.research.plans import ResearchPlan
from modarchitect.observation_products import collection_products
from modarchitect.sample_datasets import sample_model_table, validate_sampling_pairing
from modarchitect.studies import ResearchStudies
from modarchitect.study_templates import template, templates


OBJ = {"field_ref": "field_1", "crop_code": "tomato", "season_ref": "season_1"}


def _poly(x0: float, y0: float, x1: float, y1: float) -> dict:
    """构造闭合正方形样方多边形。"""
    return {
        "type": "Polygon",
        "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
    }


# ---------------------------------------------------------------------------
# #1: collection_products() 周报汇总与跨采集人日聚合
# ---------------------------------------------------------------------------
def test_weekly_report_merges_days_despite_daily_planned_growth_stage():
    """同周不同日期带每日 planned_growth_stage 时，周报应合并为 1 条汇总而非按天碎裂。"""
    defn = {
        "variables": [
            {"code": "canopy_cover", "name": "冠层覆盖度", "unit": "fraction"}
        ],
        "collection_requirements": [],
        "report": {
            "summaries": [
                {"variable_code": "canopy_cover", "period": "week", "operation": "mean"}
            ]
        },
    }
    plan = {
        "rules": [
            {
                "rule_code": "r1",
                "unit_kind": "point",
                "completion_window": {"duration_days": 1},
                "indicators": [
                    {
                        "field_code": "canopy_cover",
                        "code": "canopy_cover",
                        "unit": "fraction",
                        "requirement": {},
                    }
                ],
            }
        ]
    }
    accepted = [
        {
            "rule_code": "r1",
            "submission_id": "sub-1",
            "business_date": date(2026, 6, 1),
            "scope": {
                "object": OBJ,
                "point_ref": "P01",
                "variety_no": "V1",
                "collector_ref": "428",
                "planned_growth_stage": {
                    "basis": "variety_reference_days",
                    "business_date": "2026-06-01",
                    "stages": [{"code": "veg"}],
                },
            },
            "records": [
                {
                    "record_ref": "rec-1",
                    "observed_on": "2026-06-01",
                    "measurements": {
                        "canopy_cover": {"value": 0.4, "unit": "fraction"}
                    },
                }
            ],
        },
        {
            "rule_code": "r1",
            "submission_id": "sub-2",
            "business_date": date(2026, 6, 3),
            "scope": {
                "object": OBJ,
                "point_ref": "P01",
                "variety_no": "V1",
                "collector_ref": "429",
                "planned_growth_stage": {
                    "basis": "variety_reference_days",
                    "business_date": "2026-06-03",
                    "stages": [{"code": "veg"}],
                },
            },
            "records": [
                {
                    "record_ref": "rec-2",
                    "observed_on": "2026-06-03",
                    "measurements": {
                        "canopy_cover": {"value": 0.6, "unit": "fraction"}
                    },
                }
            ],
        },
    ]
    prod = collection_products(defn, plan, accepted)
    assert len(prod["report_summaries"]) == 1
    summary = prod["report_summaries"][0]
    assert summary["period_start"] == "2026-06-01"
    assert summary["observed_days"] == 2
    assert summary["value"] == pytest.approx(0.5)
    assert summary["submission_ids"] == ["sub-1", "sub-2"]


def test_same_day_different_collectors_aggregate_or_flag_issue():
    """同日同样本由不同采集员提交：配置日聚合时合并为 1 条均值，未配置时触发日聚合缺失告警。"""
    defn = {
        "variables": [
            {"code": "canopy_cover", "name": "冠层覆盖度", "unit": "fraction"}
        ],
        "collection_requirements": [],
    }
    accepted = [
        {
            "rule_code": "r1",
            "submission_id": "sub-1",
            "business_date": date(2026, 6, 1),
            "scope": {
                "object": OBJ,
                "point_ref": "P01",
                "variety_no": "V1",
                "collector_ref": "428",
            },
            "records": [
                {
                    "record_ref": "rec-1",
                    "observed_on": "2026-06-01",
                    "measurements": {
                        "canopy_cover": {"value": 0.4, "unit": "fraction"}
                    },
                }
            ],
        },
        {
            "rule_code": "r1",
            "submission_id": "sub-2",
            "business_date": date(2026, 6, 1),
            "scope": {
                "object": OBJ,
                "point_ref": "P01",
                "variety_no": "V1",
                "collector_ref": "429",
            },
            "records": [
                {
                    "record_ref": "rec-2",
                    "observed_on": "2026-06-01",
                    "measurements": {
                        "canopy_cover": {"value": 0.6, "unit": "fraction"}
                    },
                }
            ],
        },
    ]
    plan_mean = {
        "rules": [
            {
                "rule_code": "r1",
                "unit_kind": "point",
                "completion_window": {"duration_days": 1},
                "indicators": [
                    {
                        "field_code": "canopy_cover",
                        "code": "canopy_cover",
                        "unit": "fraction",
                        "requirement": {"daily_aggregation": "mean"},
                    }
                ],
            }
        ]
    }
    prod = collection_products(defn, plan_mean, accepted)
    assert not prod["issues"]
    assert len(prod["daily"]) == 1
    assert prod["daily"][0]["value"] == pytest.approx(0.5)
    assert prod["daily"][0]["submission_ids"] == ["sub-1", "sub-2"]

    plan_none = {
        "rules": [
            {
                "rule_code": "r1",
                "unit_kind": "point",
                "completion_window": {"duration_days": 1},
                "indicators": [
                    {
                        "field_code": "canopy_cover",
                        "code": "canopy_cover",
                        "unit": "fraction",
                        "requirement": {},
                    }
                ],
            }
        ]
    }
    prod_none = collection_products(defn, plan_none, accepted)
    assert not prod_none["daily"]
    assert len(prod_none["issues"]) == 1
    assert prod_none["issues"][0]["reason"] == "daily_aggregation_required"


# ---------------------------------------------------------------------------
# #2: 全周期 (growth_stages.mode="all") + observation_alignment.past_inputs 封存阶段表
# ---------------------------------------------------------------------------
def test_direct_study_with_full_cycle_past_inputs_seals_variety_stage_schedule(
    monkeypatch,
):
    """即使 collection_plan 全为全周期，只要声明了 past_inputs，直接实施也自动封存品种阶段表。"""
    now = datetime.now(timezone.utc)
    owner = VerifiedPrincipal(
        subject="business:2003",
        audience="modarchitect_api",
        company=CompanyIdentity(source="test_provider", company_id=2003),
        policy_revision="1",
        verified_at=now,
        expires_at=now,
    )
    definition = {
        "crop_code": "potato",
        "purpose": "train",
        "collection_requirements": [
            {
                "code": "canopy_cover",
                "variable_code": "canopy_cover",
                "source": "manual",
                "unit_kind": "point",
                "requires_sampling_points": True,
            },
        ],
        "collection_plan": [
            {
                "item_code": "manual_potato_canopy_survey",
                "item_version": "2026-12-02.2",
                "enabled": True,
                "growth_stages": {"mode": "all"},
            },
        ],
        "observation_windows": [{"start_month_day": "04-01", "end_month_day": "09-30"}],
        "observation_alignment": {
            "version": "1.0",
            "purpose": "retrospective",
            "incomplete_rows": "reject",
            "past_inputs": [
                {
                    "variable_code": "canopy_cover",
                    "max_age_days": 3,
                    "rationale": "验证全周期封存阶段表",
                }
            ],
        },
    }
    body = DirectStudyStart(
        name="全周期滞后配对测试",
        provider_name="test_provider",
        company_id=2003,
        site_id=1,
        entity_id=2,
        entity_info_id=3,
        design_id=uuid4(),
        crop_variety_no="V-POTATO-1",
        sowing_date=date(2026, 4, 1),
        harvest_date=date(2026, 8, 1),
        geometry=_poly(116.0, 39.0, 116.1, 39.1),
        sampling_points=(
            {
                "point_ref": "P01",
                "name": "点1",
                "geometry": {"type": "Point", "coordinates": [116.05, 39.05]},
            },
        ),
        collection_locations=(
            {
                "item_code": "manual_potato_canopy_survey",
                "item_version": "2026-12-02.2",
                "point_refs": ("P01",),
                "collectors": ({"point_ref": "P01", "collector_ref": "428"},),
            },
        ),
    )
    fake_schedule = {
        "basis": "variety_reference_days",
        "variety_no": "V-POTATO-1",
        "sowing_date": "2026-04-01",
        "template_sha256": "a" * 64,
        "durations_sha256": "b" * 64,
        "stages": [
            {
                "code": "vegetative",
                "name": "营养生长期",
                "duration_days": 120,
                "start_date": "2026-04-01",
                "end_date": "2026-07-29",
            }
        ],
        "stage_catalog": {
            "status": "approved",
            "template_sha256": "a" * 64,
            "items": [{"code": "vegetative", "name": "营养生长期"}],
        },
    }
    monkeypatch.setattr(
        "modarchitect.studies.validate_collection_locations",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "modarchitect.crop_varieties.read_variety_registration",
        lambda crop, var: {"variety_no": var, "crop_code": crop},
    )
    monkeypatch.setattr(
        "modarchitect.crop_varieties.variety_identity",
        lambda reg: {"variety_no": reg["variety_no"]},
    )
    monkeypatch.setattr(
        "modarchitect.crop_growth_stages.read_crop_growth_stages",
        lambda crop: SimpleNamespace(status="approved", template_sha256="a" * 64),
    )
    monkeypatch.setattr(
        "modarchitect.crop_varieties.read_variety_stage_schedule",
        lambda crop, var, sowing, sha, registration=None: fake_schedule,
    )

    runtime = SimpleNamespace(
        designs=SimpleNamespace(store=SimpleNamespace(engine=None))
    )
    studies = ResearchStudies(runtime)
    ctx = studies.prepare_context(owner, body, definition)
    assert ctx["variety_stage_schedule"] == fake_schedule


# ---------------------------------------------------------------------------
# #3: 显式同位置 plant -> quadrat 聚合与 T3 模板闭合 + 旧 T3 历史可读
# ---------------------------------------------------------------------------
def test_t3_template_has_explicit_scale_aggregation_and_archives_old_sha():
    """新版 T3 声明了显式 plant->quadrat 聚合且通过配对校验，旧版 T3 按原 sha256 仍可读。"""
    active = {row["id"]: row for row in templates()}
    assert "tomato-truss-morph-fruit-harvest" in active
    t3 = active["tomato-truss-morph-fruit-harvest"]
    defn = t3["definition"]
    ResearchPlan.model_validate(defn)
    assert validate_sampling_pairing(defn) == "quadrat"
    aggs = defn["observation_alignment"]["scale_aggregations"]
    assert {row["variable_code"] for row in aggs} == {
        "stem_diameter",
        "fruit_truss_count",
        "fruit_set_count",
    }

    # 去掉显式 scale_aggregations 后仍严格拒绝隐式 plant->quadrat 配对
    without_agg = deepcopy(defn)
    without_agg.pop("observation_alignment")
    with pytest.raises(
        ValueError, match="without an explicit sampling-scale transformation"
    ):
        validate_sampling_pairing(without_agg)

    # 旧版 T3（v0.5.27/v0.5.28 sha256）通过归档 v8 仍可精确回读
    archived = template(
        "tomato-truss-morph-fruit-harvest",
        "cf57eaf1cf10a3068fac3bc59597c273a2f43bb7e78cf5ef07722c2186f37554",
    )
    assert archived["id"] == "tomato-truss-morph-fruit-harvest"
    assert "observation_alignment" not in archived["definition"]


def test_scale_aggregation_pairs_same_location_plants_and_rejects_cross_location_or_under_min():
    """同位置多株准确按算子聚合并保留全部回执溯源；跨位置或株数不足严格阻断，预览与构表一致。"""
    t3 = template("tomato-truss-morph-fruit-harvest")["definition"]
    defn = deepcopy(t3)
    for rule in defn["observation_alignment"]["scale_aggregations"]:
        rule["min_samples"] = 2

    def _daily(code, unit_kind, point_ref, sample_ref, value, sub_id):
        return {
            "object": OBJ,
            "business_date": "2026-06-15",
            "variety_no": "V1",
            "point_ref": point_ref,
            "sample_ref": sample_ref,
            "unit_kind": unit_kind,
            "variable_code": code,
            "value": value,
            "submission_ids": [sub_id],
        }

    # 正例：P01 内 2 株 (S1, S2) 与 P01 样方采收配对，算术均值精确计算且合并全部 submission_ids
    products_ok = {
        "issues": [],
        "daily": [
            _daily("stem_diameter", "plant", "P01", "P01-S1", 10.0, "sub-p1"),
            _daily("stem_diameter", "plant", "P01", "P01-S2", 14.0, "sub-p2"),
            _daily("fruit_truss_count", "plant", "P01", "P01-S1", 4.0, "sub-p1"),
            _daily("fruit_truss_count", "plant", "P01", "P01-S2", 6.0, "sub-p2"),
            _daily("fruit_set_count", "plant", "P01", "P01-S1", 18.0, "sub-p1"),
            _daily("fruit_set_count", "plant", "P01", "P01-S2", 22.0, "sub-p2"),
            _daily("marketable_fruit_count", "quadrat", "P01", "P01", 45.0, "sub-q1"),
            _daily(
                "marketable_fruit_fresh_mass_kg", "quadrat", "P01", "P01", 8.5, "sub-q1"
            ),
        ],
    }
    table, refs = sample_model_table(defn, products_ok)
    assert len(table.rows) == 1
    row = table.rows[0]
    assert row.values["stem_diameter"] == pytest.approx(12.0)
    assert row.values["fruit_truss_count"] == pytest.approx(5.0)
    assert row.values["fruit_set_count"] == pytest.approx(20.0)
    assert row.values["marketable_fruit_count"] == pytest.approx(45.0)
    assert set(refs) == {"sub-p1", "sub-p2", "sub-q1"}
    agg_ev = [
        e
        for e in products_ok["alignment_evidence"]["values"]
        if e["variable_code"] == "stem_diameter"
    ][0]
    assert agg_ev["aggregation"] == "mean"
    assert agg_ev["source_sample_refs"] == ["P01-S1", "P01-S2"]
    assert agg_ev["sample_count"] == 2

    # 反例 1：P01 只有 1 株 (< min_samples=2) 时严格模式报错
    products_few = {
        "issues": [],
        "daily": [r for r in products_ok["daily"] if r["sample_ref"] != "P01-S2"],
    }
    with pytest.raises(ValueError, match="insufficient plant samples"):
        sample_model_table(defn, products_few)

    # 反例 2：2 株在 P01，样方在 P02（跨位置不得混聚）
    products_cross = {
        "issues": [],
        "daily": [
            {**r, "point_ref": "P02", "sample_ref": "P02"}
            if r["unit_kind"] == "quadrat"
            else r
            for r in products_ok["daily"]
        ],
    }
    with pytest.raises(ValueError, match="insufficient plant samples"):
        sample_model_table(defn, products_cross)

    # 预览覆盖与构表一致：2 株 -> covered + can_activate=True；1 株 -> gaps + can_activate=False
    ctx = {
        "objects": [{"object": OBJ}],
        "sampling_points": [{"point_ref": "P01", "object": OBJ}],
    }

    def _ev(day, unit_kind, point_ref, sample_ref, codes):
        return {
            "kind": "manual",
            "business_date": day,
            "spec": {
                "request": {
                    "field_ref": "field_1",
                    "point_ref": point_ref,
                    "sample_ref": sample_ref,
                    "variety_no": "V1",
                },
                "rule": {
                    "unit_kind": unit_kind,
                    "indicators": [{"variable": {"code": c}} for c in codes],
                },
            },
        }

    plant_codes = ["stem_diameter", "fruit_truss_count", "fruit_set_count"]
    quad_codes = ["marketable_fruit_count", "marketable_fruit_fresh_mass_kg"]
    ev_ok = [
        _ev(date(2026, 6, 15), "plant", "P01", "P01-S1", plant_codes),
        _ev(date(2026, 6, 15), "plant", "P01", "P01-S2", plant_codes),
        _ev(date(2026, 6, 15), "quadrat", "P01", "P01", quad_codes),
    ]
    cov_ok = planned_model_coverage(defn, ctx, ev_ok)
    assert (
        cov_ok["status"] == "covered"
        and cov_ok["complete_rows"] == 1
        and cov_ok["can_activate"] is True
    )
    cov_few = planned_model_coverage(defn, ctx, [ev_ok[0], ev_ok[2]])
    assert cov_few["complete_rows"] == 0 and cov_few["can_activate"] is False


# ---------------------------------------------------------------------------
# #4: ResearchCollectionTasks.issue() 补齐破坏性跨日唯一与 point<->quadrat 强对齐
# ---------------------------------------------------------------------------
def test_direct_task_issue_enforces_location_matched_quadrat_and_passes_destructive_flag():
    """直接人工下单接口同样拦截 point<->quadrat 样本号错配并透传破坏性跨日唯一标志。"""
    definition = {
        "purpose": "train",
        "input_recipes": {
            "observations": {
                "kind": "observations",
                "variable_codes": ["canopy_cover", "tuber_dm_kg_ha"],
            }
        },
        "evaluation": {"target_codes": ["canopy_cover"]},
        "collection_requirements": [
            {"variable_code": "canopy_cover", "source": "manual", "unit_kind": "point"},
            {
                "variable_code": "tuber_dm_kg_ha",
                "source": "manual",
                "unit_kind": "quadrat",
            },
        ],
    }
    study_id = uuid4()
    study = {
        "study_id": study_id,
        "design_id": uuid4(),
        "design_version_id": uuid4(),
        "context_json": {
            "objects": [{"object": OBJ}],
            "sampling_points": [{"point_ref": "P01", "object": OBJ}],
        },
    }
    rule = {
        "rule_code": "r_tuber",
        "item_code": "manual_potato_tuber_harvest",
        "item_version": "2026-12-02.2",
        "unit_kind": "quadrat",
        "window_start": "2026-07-01",
        "window_end": "2026-07-30",
        "interval_days": 14,
        "archive": {"profile_code": "tuber_harvest"},
        "indicators": [],
    }
    studies = MagicMock()
    studies.applied.return_value = (
        study,
        {"definition": {"research_plan": definition}},
    )
    studies.runtime.designs.store = MagicMock(engine=None)
    tasks = ResearchCollectionTasks(studies)
    tasks.store = MagicMock()
    tasks.store.plan.return_value = {
        "study_id": study_id,
        "design_id": study["design_id"],
        "rules": [rule],
    }
    tasks.store.create_task.return_value = {"task_id": uuid4()}
    tasks.detail = MagicMock(return_value={"task_id": uuid4()})

    # 反例：point 目标 + quadrat 输入，sample_ref != point_ref 直接拒绝
    bad_req = CollectionTaskRequest(
        rule_code="r_tuber",
        field_ref="field_1",
        point_ref="P01",
        sample_ref="SUB-1",
        variety_no="V1",
        business_date=date(2026, 7, 1),
    )
    with pytest.raises(
        ValueError, match="quadrat sample_ref to match its assigned point_ref"
    ):
        tasks.issue(MagicMock(), study_id, bad_req)

    # 正例：sample_ref == point_ref 放行并把 unique_sample_per_date=True 传给持久化锁内校验
    ok_req = CollectionTaskRequest(
        rule_code="r_tuber",
        field_ref="field_1",
        point_ref="P01",
        sample_ref="P01",
        variety_no="V1",
        business_date=date(2026, 7, 1),
    )
    tasks.issue(MagicMock(), study_id, ok_req)
    assert tasks.store.create_task.call_args.kwargs["unique_sample_per_date"] is True


# ---------------------------------------------------------------------------
# #5: BusinessStudyStart 共享几何防重叠检查
# ---------------------------------------------------------------------------
def test_business_study_scope_rejects_overlapping_polygons_and_allows_touching(
    monkeypatch,
):
    """历史在线业务入口 _business_scope 复用同一几何防重叠校验。"""
    field_geom = _poly(116.0, 39.0, 116.1, 39.1)
    overlap_a = _poly(116.01, 39.01, 116.05, 39.05)
    overlap_b = _poly(116.03, 39.03, 116.07, 39.07)
    touch_b = _poly(116.05, 39.01, 116.08, 39.05)

    def _make_field(second_geom):
        unit0 = SimpleNamespace(
            kind="field",
            unit_ref="field_1",
            field_ref="field_1",
            crop_code="potato",
            season_ref="season_1",
        )
        unit1 = SimpleNamespace(kind="point", unit_ref="P01")
        unit2 = SimpleNamespace(kind="point", unit_ref="P02")
        ctx = SimpleNamespace(
            season_start=date(2026, 4, 1),
            season_end=date(2026, 10, 1),
            units=[unit0, unit1, unit2],
        )
        return SimpleNamespace(
            context=ctx,
            geometry=field_geom,
            sampling_geometries={"P01": overlap_a, "P02": second_geom},
            model_dump=lambda mode="json": {"field_ref": "field_1"},
        )

    runtime = SimpleNamespace(
        designs=SimpleNamespace(store=MagicMock(), gateway=MagicMock())
    )
    studies = ResearchStudies(runtime)
    monkeypatch.setattr(
        "modarchitect.studies.authorized_fields", lambda *args: [_make_field(overlap_b)]
    )
    with pytest.raises(ValueError, match="overlap in area"):
        studies._business_scope(
            MagicMock(),
            MagicMock(spec=SelectedResearchFields),
            ("P01", "P02"),
            date(2026, 5, 1),
            date(2026, 8, 1),
        )

    monkeypatch.setattr(
        "modarchitect.studies.authorized_fields", lambda *args: [_make_field(touch_b)]
    )
    _, bound, _ = studies._business_scope(
        MagicMock(),
        MagicMock(spec=SelectedResearchFields),
        ("P01", "P02"),
        date(2026, 5, 1),
        date(2026, 8, 1),
    )
    assert len(bound) == 2

    # 共享工具直接拒绝相同几何
    with pytest.raises(ValueError, match="identical geometry"):
        validate_non_overlapping_geometries([overlap_a, overlap_a])


# ---------------------------------------------------------------------------
# #6: 双目标 (point + quadrat) 预览锚点与 sample_model_table 对齐
# ---------------------------------------------------------------------------
def test_dual_target_point_and_quadrat_preview_matches_sample_model_table():
    """双目标(point+quadrat)某日缺 quadrat 目标时：exclude 模式行数一致，reject 模式均拦截。"""
    base_defn = {
        "purpose": "train",
        "variables": [
            {"code": "canopy_cover", "name": "冠层覆盖度", "unit": "fraction"},
            {"code": "tuber_dm_kg_ha", "name": "块茎干物质", "unit": "kg/ha"},
        ],
        "input_recipes": {
            "observations": {
                "kind": "observations",
                "variable_codes": ["canopy_cover", "tuber_dm_kg_ha"],
            }
        },
        "evaluation": {"target_codes": ["canopy_cover", "tuber_dm_kg_ha"]},
        "collection_requirements": [
            {
                "code": "canopy_cover",
                "variable_code": "canopy_cover",
                "source": "manual",
                "unit_kind": "point",
            },
            {
                "code": "tuber_dm_kg_ha",
                "variable_code": "tuber_dm_kg_ha",
                "source": "manual",
                "unit_kind": "quadrat",
            },
        ],
    }
    ctx = {
        "objects": [{"object": OBJ}],
        "sampling_points": [{"point_ref": "P01", "object": OBJ}],
    }
    events = [
        # 6月1日：双目标齐全
        {
            "kind": "manual",
            "business_date": date(2026, 6, 1),
            "spec": {
                "request": {
                    "field_ref": "field_1",
                    "point_ref": "P01",
                    "variety_no": "V1",
                },
                "rule": {
                    "unit_kind": "point",
                    "indicators": [{"variable": {"code": "canopy_cover"}}],
                },
            },
        },
        {
            "kind": "manual",
            "business_date": date(2026, 6, 1),
            "spec": {
                "request": {
                    "field_ref": "field_1",
                    "point_ref": "P01",
                    "sample_ref": "P01",
                    "variety_no": "V1",
                },
                "rule": {
                    "unit_kind": "quadrat",
                    "indicators": [{"variable": {"code": "tuber_dm_kg_ha"}}],
                },
            },
        },
        # 6月8日：只有孤立 point 目标，无 quadrat 目标
        {
            "kind": "manual",
            "business_date": date(2026, 6, 8),
            "spec": {
                "request": {
                    "field_ref": "field_1",
                    "point_ref": "P01",
                    "variety_no": "V1",
                },
                "rule": {
                    "unit_kind": "point",
                    "indicators": [{"variable": {"code": "canopy_cover"}}],
                },
            },
        },
    ]
    products = {
        "issues": [],
        "daily": [
            {
                "object": OBJ,
                "business_date": "2026-06-01",
                "variety_no": "V1",
                "point_ref": "P01",
                "unit_kind": "point",
                "variable_code": "canopy_cover",
                "value": 0.5,
                "submission_ids": ["s1"],
            },
            {
                "object": OBJ,
                "business_date": "2026-06-01",
                "variety_no": "V1",
                "point_ref": "P01",
                "sample_ref": "P01",
                "unit_kind": "quadrat",
                "variable_code": "tuber_dm_kg_ha",
                "value": 3000.0,
                "submission_ids": ["s2"],
            },
            {
                "object": OBJ,
                "business_date": "2026-06-08",
                "variety_no": "V1",
                "point_ref": "P01",
                "unit_kind": "point",
                "variable_code": "canopy_cover",
                "value": 0.7,
                "submission_ids": ["s3"],
            },
        ],
    }

    # exclude 模式：预览与真实构表均为 1 条完整行、0 缺口行、允许下达
    defn_excl = {
        **base_defn,
        "observation_alignment": {
            "version": "1.0",
            "purpose": "retrospective",
            "incomplete_rows": "exclude",
            "past_inputs": [],
        },
    }
    cov_excl = planned_model_coverage(defn_excl, ctx, events)
    tbl_excl, _ = sample_model_table(defn_excl, deepcopy(products))
    assert (
        cov_excl["planned_rows"] == cov_excl["complete_rows"] == len(tbl_excl.rows) == 1
    )
    assert cov_excl["can_activate"] is True

    # 缺省模式允许排除只有一个目标的日期，但保留原计划缺口。
    cov_default = planned_model_coverage(base_defn, ctx, events)
    assert cov_default["can_activate"] is True
    assert cov_default["incomplete_policy_source"] == "default_same_day"
    assert cov_default["incomplete_rows"] == 1

    # 显式 reject 原样维持双目标必须一一配对的预览和构表门禁。
    defn_rej = deepcopy(defn_excl)
    defn_rej["observation_alignment"]["incomplete_rows"] = "reject"
    cov_rej = planned_model_coverage(defn_rej, ctx, events)
    assert (
        cov_rej["status"] == "gaps"
        and cov_rej["incomplete_rows"] == 1
        and cov_rej["can_activate"] is False
    )
    with pytest.raises(ValueError, match="do not pair one-to-one"):
        sample_model_table(defn_rej, deepcopy(products))


def test_real_pg_0037_t3_scopes_and_create_task_cross_date_destructive_block():
    """真实 PG 核验 0037 保留旧 T3 摘要并登记新 T3 摘要，以及 create_task 锁内拦截破坏性跨日复用。"""
    import os
    from sqlalchemy import create_engine
    from modarchitect.persistence.collection_task_store import CollectionTaskStore
    from modarchitect.persistence.design_store import DesignStore
    from modarchitect.persistence.study_template_crop_store import (
        study_template_crop_scopes,
    )
    from modarchitect.persistence.study_template_method_store import (
        study_template_method_scope,
    )

    url = os.environ.get("MODARCHITECT_TEST_V3_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_V3_DATABASE_URL")

    engine = create_engine(url, hide_parameters=True)
    try:
        t3_new = template("tomato-truss-morph-fruit-harvest")
        t3_old_sha = "cf57eaf1cf10a3068fac3bc59597c273a2f43bb7e78cf5ef07722c2186f37554"
        db_crops = study_template_crop_scopes(engine)
        assert db_crops[("tomato-truss-morph-fruit-harvest", t3_new["sha256"])] == (
            "tomato",
        )
        assert db_crops[("tomato-truss-morph-fruit-harvest", t3_old_sha)] == ("tomato",)
        new_methods = study_template_method_scope(
            ("tomato-truss-morph-fruit-harvest", t3_new["sha256"]), engine
        )
        old_methods = study_template_method_scope(
            ("tomato-truss-morph-fruit-harvest", t3_old_sha), engine
        )
        assert len(new_methods) == 20
        assert new_methods == old_methods

        # 验证 create_task 在锁内允许同日幂等重放，拒绝跨日复用同一破坏性 sample_ref
        from sqlalchemy import insert
        from modarchitect.persistence.collection_task_store import plans
        from modarchitect.persistence.schema import studies, versions

        from datetime import timedelta

        now = datetime.now(timezone.utc)
        owner = VerifiedPrincipal(
            CompanyIdentity("pg_relfix_test", 9901),
            "pg-relfix-" + uuid4().hex[:10],
            "modarchitect_api",
            "1",
            now,
            now + timedelta(hours=1),
        )
        dstore = DesignStore(engine)
        tstore = CollectionTaskStore(dstore)
        rule = {
            "rule_code": "r_tuber",
            "item_code": "manual_potato_tuber_harvest",
            "item_version": "2026-12-02.2",
            "form_code": "f",
            "form_version": "1",
            "display_name": "块茎采收",
            "unit_kind": "quadrat",
            "window_start": "2026-06-01",
            "window_end": "2026-07-31",
            "interval_days": 14,
            "archive": {"profile_code": "tuber_harvest"},
            "indicators": [],
        }
        with dstore.transaction(owner) as tx:
            design_id, _ = tx.create_design(str(uuid4()))
            version_id, study_id = uuid4(), uuid4()
            tx.connection.execute(
                insert(versions).values(
                    design_id=design_id,
                    design_version_id=version_id,
                    revision=1,
                    contract_json={"test": "relfix_0037"},
                    contract_sha256="d" * 64,
                    version_name="v1",
                )
            )
            tx.connection.execute(
                insert(studies).values(
                    study_id=study_id,
                    design_id=design_id,
                    design_version_id=version_id,
                    request_key=str(uuid4()),
                    context_json={"objects": [{"object": OBJ}]},
                    observation_start=date(2026, 6, 1),
                    observation_end=date(2026, 7, 31),
                )
            )
            plan_row = dict(
                tx.connection.execute(
                    insert(plans)
                    .values(
                        study_id=study_id,
                        design_id=design_id,
                        design_version_id=version_id,
                        rules=[rule],
                    )
                    .returning(plans)
                )
                .mappings()
                .one()
            )
        scope = {
            "object": OBJ,
            "point_ref": "P01",
            "sample_ref": "Q01",
            "variety_no": "V1",
        }
        first = tstore.create_task(
            owner,
            plan_row,
            "r_tuber",
            date(2026, 6, 1),
            scope,
            unique_sample_per_date=True,
        )
        # 同日同样本重放：幂等返回原 task_id
        replay = tstore.create_task(
            owner,
            plan_row,
            "r_tuber",
            date(2026, 6, 1),
            scope,
            unique_sample_per_date=True,
        )
        assert replay["task_id"] == first["task_id"]
        # 跨日复用同 sample_ref：拒绝
        with pytest.raises(
            ValueError,
            match="cannot reuse the same sample_ref across different collection dates",
        ):
            tstore.create_task(
                owner,
                plan_row,
                "r_tuber",
                date(2026, 6, 15),
                scope,
                unique_sample_per_date=True,
            )
        # 跨日换新 sample_ref：放行
        second = tstore.create_task(
            owner,
            plan_row,
            "r_tuber",
            date(2026, 6, 15),
            {**scope, "sample_ref": "Q02"},
            unique_sample_per_date=True,
        )
        assert second["task_id"] != first["task_id"]
    finally:
        engine.dispose()
