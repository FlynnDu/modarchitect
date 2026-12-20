# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 18:52
# @Author  : Codex
# @File    : test_curated_templates_and_collection_v3.py
"""马铃薯5套+番茄5套精选模板（0035）与微环境合项v3/工种索引（0036）全链路真库验收。"""

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, insert, select, text

from modarchitect.api import create_app
from modarchitect.collection_archives import ARCHIVE_VERSIONS, archive_manifest, archive_profile
from modarchitect.collection_tasks import CollectionSubmission, _validate_records
from modarchitect.collection_work_domains import (
    indicator_disambiguation,
    profile_guidance,
    work_domain_for_profile,
    work_domains,
)
from modarchitect.contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.plans import ResearchPlan
from modarchitect.contracts.violations import ContractViolation
from modarchitect.persistence.collection_archive_store import archive_tables
from modarchitect.persistence.collection_task_store import CollectionTaskStore, plans, tasks
from modarchitect.persistence.design_store import DesignConflict, DesignStore
from modarchitect.persistence.schema import studies, versions
from modarchitect.persistence.study_template_crop_store import study_template_crop_scopes
from modarchitect.persistence.study_template_method_store import (
    bundled_template_methods,
    study_template_method_scope,
)
from modarchitect.study_templates import (
    check_study_crop,
    check_template_adoption,
    template,
    templates,
    training_template_issues,
)
from modarchitect.system_inputs import configure_input
from modarchitect.validation import compile_plan

EXPECTED_POTATO_TEMPLATES = {
    "potato-satellite-weather-tuber-yield",
    "potato-soil-npk-tuber-yield",
    "potato-irrigation-rootzone-tuber-bulking",
    "potato-canopy-tuber-bulking-curve",
    "sentinel-red-edge-lai",
}

EXPECTED_TOMATO_TEMPLATES = {
    "tomato-rootzone-irrigation-stem-growth",
    "tomato-microclimate-fruit-set",
    "tomato-truss-morph-fruit-harvest",
    "tomato-soil-fertility-fruit-yield",
    "tomato-morphology-fresh-mass",
}

WITHDRAWN_TEMPLATES = {
    "crop-growth-prediction",
    "canopy-weather-tuber-dry-matter",
    "shoot-to-tuber-dry-matter",
    "rainfall-soil-retention-biomass",
    "wind-vapour-pressure-cover",
    "soil-chemistry-tuber",
    "atmospheric-dryness-canopy",
    "photoperiod-et0-biomass",
    "irrigation-vpd-canopy",
}

MICRO_KEYS = [
    "sampling_indicator:canopy_ppfd_observed@1.0.0",
    "sampling_indicator:canopy_air_co2_ppm@1.0.0",
    "sampling_indicator:root_zone_temperature_10cm@1.0.0",
    "sampling_indicator:substrate_water_content_observed@1.0.0",
]


# ---------------------------------------------------------------------------
# Phase A: 马铃薯 5 套 + 番茄 5 套精选模板与专业纠错验收
# ---------------------------------------------------------------------------

def test_curated_potato_and_tomato_templates_matrix_and_quality_fixes():
    """验证现行 24 套模板中马铃薯=5套、番茄=5套、引用纠错、@3 升级及 100% 关系闭合。"""
    active = templates()
    assert len(active) == 24
    crops = study_template_crop_scopes()
    methods = bundled_template_methods()
    v3 = archive_manifest("2026-12-03.1")
    v3_pairs = {(it["crop_code"], m["catalog_key"]) for it in v3["items"] for m in it["mappings"]}

    potato_ids = {t["id"] for t in active if "potato" in crops[(t["id"], t["sha256"])]}
    tomato_ids = {t["id"] for t in active if "tomato" in crops[(t["id"], t["sha256"])]}
    assert potato_ids == EXPECTED_POTATO_TEMPLATES
    assert tomato_ids == EXPECTED_TOMATO_TEMPLATES

    for row in active:
        assert training_template_issues(row) == (), row["id"]
        plan = ResearchPlan.model_validate(row["definition"])
        compile_plan(plan, adopted=True, for_execution=False)
        key = (row["id"], row["sha256"])
        assert len(methods[key]) >= 20
        for req in row["definition"]["collection_requirements"]:
            if req["source"] == "manual":
                binding = req["catalog_binding"]
                cat_key = f"{binding['kind']}:{binding['code']}@{binding['definition_version']}"
                for crop_code in crops[key]:
                    assert (crop_code, cat_key) in v3_pairs, (row["id"], crop_code, cat_key)

    # 全部 24 套现行模板的静态 SVG 图标在 study-icons/ 中真实存在（防止前端 404）
    icons_dir = Path(__file__).resolve().parent.parent / "modarchitect" / "web" / "designer" / "study-icons"
    svg_stems = {p.stem for p in icons_dir.glob("*.svg")}
    for row in active:
        icon_name = row.get("icon_name") or row["id"]
        assert icon_name in svg_stems, (row["id"], icon_name)

    # P4 开放全部 22 种方法（含 Gompertz & Richards 生长曲线）
    p4 = template("potato-canopy-tuber-bulking-curve")
    p4_methods = set(methods[(p4["id"], p4["sha256"])])
    assert len(p4_methods) == 22
    assert ("gompertz_curve_training", 1) in p4_methods
    assert ("richards_curve_training", 1) in p4_methods
    assert p4["definition"]["composition"]["nodes"][0]["component"] == {"code": "gompertz_curve_training", "revision": 1}

    # [07] 错挂温室番茄论文已彻底修复，并升级默认线性组件至 @3
    sbp = template("satellite-biomass-prediction")
    assert "卢沐鑫" not in json.dumps(sbp["sources"], ensure_ascii=False)
    assert sbp["definition"]["composition"]["nodes"][0]["component"] == {"code": "multivariate_linear_training", "revision": 3}

    # 静态 SoilGrids 模板默认组件均升级至 @3（支持单地块自动常量列处理）
    for tid in ("soil-weather-lai", "soil-weather-biomass", "soil-weather-canopy",
                "soil-weather-satellite-lai", "satellite-biomass-prediction", "soil-texture-canopy"):
        row = template(tid)
        assert row["definition"]["composition"]["nodes"][0]["component"] == {"code": "multivariate_linear_training", "revision": 3}


def test_withdrawn_templates_rejected_for_new_plans_but_readable_historically():
    """9 个退场模板禁止新采用，但按准确 (id, sha256) 永久可读且保留原范围。"""
    active_ids = {row["id"] for row in templates()}
    for tid in WITHDRAWN_TEMPLATES:
        assert tid not in active_ids
        historical = template(tid)
        assert historical["id"] == tid
        adopted_def = {
            **deepcopy(historical["definition"]),
            "layout": {"study_template": {"id": historical["id"], "sha256": historical["sha256"]}},
        }
        with pytest.raises(ContractViolation) as exc_info:
            check_template_adoption(adopted_def)
        assert exc_info.value.rule == "study_template_withdrawn"
        # 已有保存方案保留原引用时继续允许回读/保存
        check_template_adoption(adopted_def, retained=adopted_def)


@pytest.mark.parametrize("tid,bad_crop", [
    ("potato-satellite-weather-tuber-yield", "tomato"),
    ("potato-soil-npk-tuber-yield", "maize"),
    ("potato-irrigation-rootzone-tuber-bulking", "wheat"),
    ("potato-canopy-tuber-bulking-curve", "sugarbeet"),
    ("tomato-rootzone-irrigation-stem-growth", "potato"),
    ("tomato-microclimate-fruit-set", "maize"),
    ("tomato-truss-morph-fruit-harvest", "potato"),
    ("tomato-soil-fertility-fruit-yield", "wheat"),
    ("soil-weather-lai", "potato"),
])
def test_curated_templates_reject_wrong_crop(tid, bad_crop):
    """专属模板与收拢后的通用模板严格拒绝不匹配的作物。"""
    row = template(tid)
    definition = {
        **deepcopy(row["definition"]),
        "crop_code": bad_crop,
        "layout": {"study_template": {"id": row["id"], "sha256": row["sha256"]}},
    }
    with pytest.raises(ValueError, match="not supported by this study template"):
        check_study_crop(definition)


def test_db_template_scopes_match_bundled_after_0035():
    """真实 WSL PG 迁移 0035 后，数据库模板作物与方法范围与随包精选目录完全一致。"""
    url = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_DATABASE_URL")
    engine = create_engine(url, hide_parameters=True)
    try:
        db_crops = study_template_crop_scopes(engine)
        bundled_crops = study_template_crop_scopes(None)
        bundled_methods = bundled_template_methods()
        for row in templates():
            key = (row["id"], row["sha256"])
            assert db_crops.get(key) == bundled_crops[key], row["id"]
            assert set(study_template_method_scope(key, engine)) == set(bundled_methods[key]), row["id"]
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# Phase B: 微环境原位观测 v3（0036）+ 只读生产工种 work_domain + 真库归档写入
# ---------------------------------------------------------------------------

def test_v3_archive_manifest_and_work_domains_complete_coverage():
    """v3 收敛为 27 类 / 190 项并保持 349 对 100% 闭合；work_domain 覆盖全版本 67 类。"""
    assert ARCHIVE_VERSIONS == ("2026-12-02.1", "2026-12-02.2", "2026-12-03.1")
    v2 = archive_manifest("2026-12-02.2")
    v3 = archive_manifest("2026-12-03.1")
    assert len(v3["profiles"]) == 27
    assert len(v3["items"]) == 190
    v2_pairs = {(it["crop_code"], m["catalog_key"]) for it in v2["items"] for m in it["mappings"]}
    v3_pairs = {(it["crop_code"], m["catalog_key"]) for it in v3["items"] for m in it["mappings"]}
    assert v3_pairs == v2_pairs and len(v3_pairs) == 349

    # 校验只读工种索引覆盖全部 67 个 v1/v2/v3 profile 及农学规程提示
    doc = work_domains()
    assert len(doc["domains"]) == 8
    assert work_domain_for_profile("micro_environment")["code"] == "micro_environment"
    assert work_domain_for_profile("soil_testing")["code"] == "soil_sampling"
    assert work_domain_for_profile("canopy_survey")["code"] == "field_agronomy_survey"
    assert work_domain_for_profile("plant_growth_survey")["code"] == "field_agronomy_survey"

    soil_guide = profile_guidance("soil_testing")
    assert soil_guide is not None
    assert "NY/T 1121.1-2006" in soil_guide["standard_refs"]
    assert "鲜土" in soil_guide["sampling_instructions"] and "风干" in soil_guide["sampling_instructions"]

    micro_guide = profile_guidance("micro_environment")
    assert micro_guide is not None and "GB/T 38757-2020" in micro_guide["standard_refs"]

    assert indicator_disambiguation("sampling_indicator:height_cm@1.0.0")["unit_kind"] == "point"
    assert indicator_disambiguation("research_variable:plant_height@1.0.0")["unit_kind"] == "plant"


def test_real_pg_v3_resolve_and_regroup_merge_tomato_micro_environment():
    """真实 WSL PG 上番茄 4 项微环境指标默认合并为 1 项，旧 v2 引用仍准确回读并支持归组/拆分。"""
    url = os.getenv("MODARCHITECT_TEST_V3_DATABASE_URL") or os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_V3_DATABASE_URL or MODARCHITECT_TEST_DATABASE_URL")
    path = "/api/v1/model-center/collection-items"
    with TestClient(create_app(database_url=url)) as client:
        # 1. 新建默认解析：4 项微环境指标收敛为 1 项 manual_tomato_micro_environment@2026-12-03.1
        resolved = client.post(
            path + "/resolve",
            json={"crop_code": "tomato", "indicators": [{"key": k} for k in MICRO_KEYS]},
        ).raise_for_status().json()
        assert resolved["unresolved"] == []
        items = [it for cat in resolved["categories"] for it in cat["items"]]
        assert len(items) == 1
        item = items[0]
        assert item["item_code"] == "manual_tomato_micro_environment"
        assert item["item_version"] == "2026-12-03.1"
        assert item["display_name"] == "番茄 · 微环境原位观测"
        assert item["archive"]["storage_table"] == "research_shared_micro_environment"
        assert {ind["key"] for ind in item["indicators"]} == set(MICRO_KEYS)
        assert len(item["independent_item_refs"]) == 3

        # 2. 显式携带历史 v2 item_refs：仍精确返回 3 个原 v2 项
        v2_refs = [
            {"item_code": "manual_tomato_canopy_environment", "item_version": "2026-12-02.2"},
            {"item_code": "manual_tomato_root_zone_temperature", "item_version": "2026-12-02.1"},
            {"item_code": "manual_tomato_substrate_water", "item_version": "2026-12-02.1"},
        ]
        legacy = client.post(
            path + "/resolve",
            json={"crop_code": "tomato", "item_refs": v2_refs, "indicators": [{"key": k} for k in MICRO_KEYS]},
        ).raise_for_status().json()
        assert legacy["unresolved"] == []
        legacy_items = [it for cat in legacy["categories"] for it in cat["items"]]
        assert len(legacy_items) == 3

        # 3. regroup：原 3 项规则一致自动合并为 1 项 v3；规则冲突则暴露差异不静默覆盖
        same_rules = [
            {**ref, "interval_days": 5, "assignment": "specified_collector", "collector_ref": "env-worker-1",
             "completion_window": {"duration_days": 2}}
            for ref in v2_refs
        ]
        merged = client.post(
            path + "/regroup",
            json={"crop_code": "tomato", "indicators": [{"key": k} for k in MICRO_KEYS], "previous_rules": same_rules},
        ).raise_for_status().json()
        assert merged["conflicts"] == []
        assert len(merged["collection_plan"]) == 1
        assert merged["collection_plan"][0]["item_code"] == "manual_tomato_micro_environment"
        assert merged["collection_plan"][0]["interval_days"] == 5

        diff_rules = deepcopy(same_rules)
        diff_rules[1]["interval_days"] = 7
        conflicted = client.post(
            path + "/regroup",
            json={"crop_code": "tomato", "indicators": [{"key": k} for k in MICRO_KEYS], "previous_rules": diff_rules},
        ).raise_for_status().json()
        assert conflicted["collection_plan"] is None
        assert len(conflicted["conflicts"]) == 1
        assert "interval_days" in conflicted["conflicts"][0]["fields"]

        # 4. keep_separate：允许用户显式保持拆分为 3 项独立安排
        split = client.post(
            path + "/regroup",
            json={
                "crop_code": "tomato",
                "indicators": [{"key": k} for k in MICRO_KEYS],
                "previous_rules": [{"item_code": "manual_tomato_micro_environment", "item_version": "2026-12-03.1",
                                    "assignment": "specified_collector", "collector_ref": None, "interval_days": None}],
                "keep_separate": [{"item_code": "manual_tomato_micro_environment", "item_version": "2026-12-03.1"}],
            },
        ).raise_for_status().json()
        assert split["conflicts"] == []
        assert len(split["collection_plan"]) == 3


def test_real_pg_micro_environment_archive_table_security_and_columns():
    """验证 0036 物理表 research_obs_micro_environment 在 WSL PG 具备强制 RLS 与 4 个强类型列。"""
    url = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_DATABASE_URL")
    table = archive_tables("2026-12-03.1")["micro_environment"]
    assert table.name == "research_obs_micro_environment"
    for col in ("canopy_air_co2_ppm", "canopy_ppfd_observed", "root_zone_temperature_10cm", "substrate_water_content_observed"):
        assert col in table.c

    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT c.relrowsecurity, c.relforcerowsecurity,
                       has_table_privilege(current_user, c.oid, 'SELECT') AS can_select,
                       has_table_privilege(current_user, c.oid, 'INSERT') AS can_insert,
                       has_table_privilege(current_user, c.oid, 'UPDATE') AS can_update,
                       has_table_privilege(current_user, c.oid, 'DELETE') AS can_delete
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relname = 'research_obs_micro_environment'
            """)).mappings().one()
            assert row["relrowsecurity"] is True
            assert row["relforcerowsecurity"] is True
            assert row["can_select"] is True and row["can_insert"] is True
            assert row["can_update"] is False and row["can_delete"] is False
    finally:
        engine.dispose()


def test_real_pg_tomato_micro_environment_end_to_end_typed_archive_write():
    """在真实低权限 WSL PG 上将 4 项微环境指标一次提交入 research_obs_micro_environment 并核验类型列、幂等与隔离。"""
    url = os.getenv("MODARCHITECT_TEST_V3_DATABASE_URL") or os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_V3_DATABASE_URL or MODARCHITECT_TEST_DATABASE_URL")
    engine = create_engine(url, hide_parameters=True)
    try:
        design_store = DesignStore(engine)
        design_store.verify_runtime_role()
        task_store = CollectionTaskStore(design_store)
        stamp = datetime.now(timezone.utc)
        owner = VerifiedPrincipal(
            CompanyIdentity("micro-env-test", 9007199254740993),
            "micro-env:" + str(uuid4()),
            "modarchitect_business_ui",
            "engineering_test",
            stamp,
            stamp + timedelta(hours=1),
        )
        v3 = archive_manifest("2026-12-03.1")
        item = next(
            it for it in v3["items"]
            if it["item_code"] == "manual_tomato_micro_environment" and it["item_version"] == "2026-12-03.1"
        )
        profile = archive_profile("micro_environment")
        cols_by_code = {col["code"]: col for col in profile["columns"]}
        indicators = []
        for mapping in item["mappings"]:
            col = cols_by_code[mapping["field_code"]]
            configured = configure_input(mapping["catalog_key"], {})
            indicators.append({
                "field_code": col["code"],
                "unit": col["unit"],
                "name": col["name"],
                "validation_schema": col["schema"],
                "variable": configured["variable"],
                "requirement": configured["requirement"],
            })
        business = {
            "name": "明确合成番茄微环境验收",
            "provider_name": owner.company.source,
            "company_id": owner.company.company_id,
            "entity_id": 9223372036854775806,
            "entity_info_id": 9007199254740996,
            "site_id": 12,
        }
        context = {
            "business_context": business,
            "crop_variety_no": "TM-2026-A",
            "evidence_kind": "engineering_simulation",
        }
        rule = {
            **{k: item[k] for k in ("item_code", "item_version", "form_code", "form_version")},
            "rule_code": "manual_tomato_micro_env_v3",
            "unit_kind": "point",
            "entry_protocol": "date_results_v1",
            "window_start": "2026-11-10",
            "window_end": "2026-11-15",
            "interval_days": 3,
            "completion_window": {"duration_days": 3},
            "archive": {"contract_sha256": identity_sha256({"item": item, "profile": profile})},
            "indicators": indicators,
        }
        with design_store.transaction(owner) as tx:
            design_id, _ = tx.create_design(str(uuid4()))
            version_id, study_id = uuid4(), uuid4()
            tx.connection.execute(insert(versions).values(
                design_id=design_id, design_version_id=version_id, revision=1,
                contract_json={"test": "micro_env_v3"}, contract_sha256="c" * 64, version_name="v3-micro",
            ))
            tx.connection.execute(insert(studies).values(
                study_id=study_id, design_id=design_id, design_version_id=version_id,
                request_key=str(uuid4()), context_json=context,
                observation_start=date(2026, 11, 10), observation_end=date(2026, 11, 15),
            ))
            plan = dict(tx.connection.execute(insert(plans).values(
                study_id=study_id, design_id=design_id, design_version_id=version_id, rules=[rule],
            ).returning(plans)).mappings().one())
            scope = {
                "business_context": business,
                "object": {"field_ref": "gh-01", "season_ref": "2026-spring", "crop_code": "tomato"},
                "point_ref": "P1",
                "variety_no": "TM-2026-A",
                "collector_ref": "env-worker-1",
            }
            window_sha = identity_sha256([rule["rule_code"], scope["object"], scope["point_ref"], "2026-11-10"])
            task_row = dict(tx.connection.execute(insert(tasks).values(
                task_id=uuid4(), study_id=study_id, rule_code=rule["rule_code"],
                window_sha256=window_sha, business_date=date(2026, 11, 10), scope=scope,
            ).returning(tasks)).mappings().one())

        measurements = {
            "canopy_ppfd_observed": {"value": 680.5, "unit": cols_by_code["canopy_ppfd_observed"]["unit"]},
            "canopy_air_co2_ppm": {"value": 820.0, "unit": cols_by_code["canopy_air_co2_ppm"]["unit"]},
            "root_zone_temperature_10cm": {"value": 21.5, "unit": cols_by_code["root_zone_temperature_10cm"]["unit"]},
            "substrate_water_content_observed": {"value": 0.38, "unit": cols_by_code["substrate_water_content_observed"]["unit"]},
        }
        body = CollectionSubmission.model_validate({
            "object": scope["object"],
            "point_ref": scope["point_ref"],
            "variety_no": scope["variety_no"],
            "entry_format": "indicator_results_v1",
            "observations": [{"record_ref": "micro-rec-1", "observed_on": "2026-11-11", "measurements": measurements}],
        })
        validated = _validate_records(rule, task_row["business_date"], body)
        receipt = task_store.submit(owner, plan, task_row, "micro-idem-1", validated)

        table = archive_tables("2026-12-03.1")["micro_environment"]
        with design_store.transaction(owner) as tx:
            row = tx.connection.execute(
                select(table).where(table.c.submission_id == receipt["submission_id"])
            ).mappings().one()
            assert float(row["canopy_ppfd_observed"]) == pytest.approx(680.5)
            assert float(row["canopy_air_co2_ppm"]) == pytest.approx(820.0)
            assert float(row["root_zone_temperature_10cm"]) == pytest.approx(21.5)
            assert float(row["substrate_water_content_observed"]) == pytest.approx(0.38)
            assert row["company_id"] == owner.company.company_id
            assert row["entity_id"] == 9223372036854775806
            assert row["crop_variety_no"] == "TM-2026-A"

        # 幂等重放与改值冲突检查
        assert task_store.submit(owner, plan, task_row, "micro-idem-1", validated) == receipt
        changed = deepcopy(validated)
        changed[0]["measurements"]["canopy_air_co2_ppm"]["value"] = 950.0
        with pytest.raises(DesignConflict):
            task_store.submit(owner, plan, task_row, "micro-idem-1", changed)

        # 另一租户不可见（RLS 隔离）
        other = deepcopy(owner)
        object.__setattr__(other, "subject", "other-micro-owner")
        with design_store.transaction(other) as tx:
            assert tx.connection.execute(select(table).where(table.c.study_id == study_id)).all() == []
    finally:
        engine.dispose()
