# -*- coding: utf-8 -*-
# @Time    : 2026/11/12 01:10
# @Author  : Codex
# @File    : test_system_inputs.py
"""通过公开输入合同验证固定来源、科学支撑和不可冒用的观测。"""

from copy import deepcopy
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from modarchitect.api import create_app
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.system_inputs import (
    configure_input, input_catalog, resolve_input, seal_input_sources, validate_input_adoption, validate_input_bindings,
)

ROOT = Path(__file__).parents[1]


def standard_study() -> dict:
    """读取具有准确系统绑定、单独标注合成数据的双目标样例。"""
    return json.loads((ROOT / "modarchitect/web/designer/system-study.json").read_bytes())


def test_public_catalog_has_four_truthful_categories_and_exact_policies():
    """目录按来源如实说明人工录入、现场尺度和准确快照通道。"""
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/model-center/research-inputs")
        assert response.status_code == 200
        catalog = response.json()
        assert {c["code"]: c["count"] for c in catalog["categories"]} == {
            "manual": 111, "third_party": 32, "platform_analysis": 21, "iot_platform": 9,
        }
        assert catalog["total"] == 173
        available = [e for e in catalog["items"] if e["execution"]["available"]]
        assert len(available) == 143
        assert all(e["execution"]["channel"] == "workspace_manual_entry" for e in available if e["category"] == "manual")
        assert len([e for e in available if e["execution"]["channel"] == "source_snapshot"]) == 32
        assert all(e["data_available"] is None for e in catalog["items"])
        third_party = [e for e in catalog["items"] if e["category"] == "third_party"]
        assert {e["source"]["binding"]["source_system"] for e in third_party} == {"openmeteo_weather", "soilgrids_reference_normalization", "sentinelhub_s2_l2a_reference", "sentinelhub_s2_l2a_neighborhood"}
        assert all(row.get("status") != "disabled" for row in catalog["categories"])
        disabled = [e for e in catalog["items"] if e["category"] in {"iot_platform", "platform_analysis"}]
        assert len(disabled) == 30 and all(e["status"] == "disabled" and not e["selectable"] for e in disabled)
        assert all(e["source"]["binding"]["kind"] == "planned_source" and e["source"]["method"] for e in catalog["items"] if e["category"] in {"iot_platform", "platform_analysis"})
        for entry in catalog["items"]:
            supported = entry["category"] == "manual" and entry["unit_kind"] in {"field_season", "point", "plant", "quadrat"} and entry["variable"]["code"] != "irrigation_depth_daily"
            assert entry["daily_aggregation_options"] == (["mean", "max", "min", "median", "std"] if supported else [])
            assert entry["requires_sampling_points"] == (entry["unit_kind"] in {"point", "plant", "quadrat"})


def test_every_selectable_definition_roundtrips_its_exact_binding():
    """当前开放的定义均可按准确来源往返。"""
    items = [e for e in input_catalog()["items"] if e["selectable"]]
    assert len(items) == 137
    for entry in items:
        selectors = {name: schema["enum"][0] for name, schema in entry["source"]["selection_schema"]["properties"].items()}
        configured = configure_input(entry["key"], selectors)
        validate_input_bindings({"variables": [configured["variable"]], "collection_requirements": [configured["requirement"]]}, require_catalog=True)


def test_sentinel_reference_bands_are_adopted_through_the_ndvi_component():
    """两个波段通过 NDVI 的卫星输入采用，通用选择不可直接使用。"""
    prefix = "/api/v1/model-center/research-inputs"
    key = "variable_source:sentinel2_red_reflectance@1.0.0"
    with TestClient(create_app()) as client:
        catalog = client.get(prefix).raise_for_status().json()
        entry = next(item for item in catalog["items"] if item["key"] == key)
        assert entry["status"] == "component_input" and not entry["selectable"]
        assert entry["execution"]["available"]
        assert client.post(prefix + "/configure", json={"key": key}).status_code == 422
        client.post(prefix + "/configure", json={"key": "variable_source:sentinel2_ndvi_neighborhood@1.0.0",
            "selectors": {"spatial_aggregation": "median"}}).raise_for_status()

    rows = json.loads((ROOT / "modarchitect/contracts/study-templates-archive-v4.json").read_bytes())
    plan = next(row["definition"] for row in rows if row["id"] == "satellite-biomass-prediction")
    retained_manual = {"collection_requirements": [row for row in plan["collection_requirements"]
                                                   if row["catalog_binding"]["kind"] == "sampling_indicator"]}
    validate_input_adoption(plan, retained_definition=retained_manual)
    detached = deepcopy(plan)
    detached["input_recipes"]["ndvi_config"]["value"]["red_code"] = "sentinel2_nir_reflectance"
    with pytest.raises(ValueError, match="not new adoption"):
        validate_input_adoption(detached, retained_definition=retained_manual)
    validate_input_adoption(detached, retained_definition=plan)


def test_official_indicator_name_preserves_saved_names_and_observation_scales():
    """名称采用专业术语，已保存原名、来源摘要和采样尺度仍可回读。"""
    key = "sampling_indicator:storage_root_fresh_mass_kg@1.0.0"
    with TestClient(create_app()) as client:
        catalog = client.get("/api/v1/model-center/research-inputs").raise_for_status().json()
        configured = client.post("/api/v1/model-center/research-inputs/configure", json={"key": key}).raise_for_status().json()
    items = {entry["key"]: entry for entry in catalog["items"]}
    assert not any(any(word in entry["variable"]["name"] for word in ("样方", "地块", "作物", "甜菜", "马铃薯", "采集点", "单株")) for entry in items.values())
    current = configured["variable"]
    requirement = configured["requirement"]
    historical = resolve_input(requirement["catalog_binding"], requirement["method"])
    assert current["name"] == items[key]["variable"]["name"] == "块根鲜重"
    assert historical["variable"]["name"] == "样方储藏根鲜重"
    assert requirement["unit_kind"] == items[key]["unit_kind"] == "quadrat"
    assert items["sampling_indicator:lai@1.0.0"]["variable"]["name"] == items["sampling_indicator:lai@1.1.0"]["variable"]["name"] == "叶面积指数"
    for variable in (current, historical["variable"]):
        validate_input_bindings({"schema_version": "1.5", "variables": [variable], "collection_requirements": [requirement]})
    with pytest.raises(ValueError, match="definition, name or unit differs"):
        validate_input_bindings({"variables": [{**current, "name": "自定义名称"}], "collection_requirements": [requirement]})


@pytest.mark.parametrize(("code", "scope"), [
    ("canopy_cover", "point"), ("lai", "point"), ("agb_kg_ha", "quadrat"), ("tuber_dm_kg_ha", "quadrat"),
])
def test_new_field_measurement_scale_keeps_the_old_exact_binding(code, scope):
    """现场观测有独立版本，已有地块来源和科学量纲能够准确回读。"""
    key = "sampling_indicator:" + code
    entry = next(item for item in input_catalog()["items"] if item["key"] == key + "@1.0.0")
    old = {"unit_kind": entry["unit_kind"], "requires_sampling_points": entry["requires_sampling_points"],
           "catalog_binding": entry["source"]["binding"], "method": entry["source"]["method"]}
    current = configure_input(key + "@1.1.0", {})["requirement"]
    assert old["unit_kind"] == "field_season" and old["requires_sampling_points"] is False
    assert current["unit_kind"] == scope and current["requires_sampling_points"] is True
    assert old["catalog_binding"]["contract_sha256"] != current["catalog_binding"]["contract_sha256"]
    assert resolve_input(old["catalog_binding"], old["method"])["key"] == key + "@1.0.0"


def test_daily_aggregation_is_limited_to_supported_manual_sources():
    """保存时允许人工日值的五种方法，拒绝未知方法及第三方资料的日值改造。"""
    manual = configure_input("sampling_indicator:lai@1.1.0", {})
    weather = configure_input("variable_source:temperature_mean_daily@1.0.0", {})
    for operation in ["mean", "max", "min", "median", "std"]:
        validate_input_bindings({"variables": [manual["variable"]], "collection_requirements": [
            {**manual["requirement"], "daily_aggregation": operation},
        ]}, require_catalog=True)
        with pytest.raises(ValueError, match="Daily aggregation requires supported manual observations"):
            validate_input_bindings({"variables": [weather["variable"]], "collection_requirements": [
                {**weather["requirement"], "daily_aggregation": operation},
            ]}, require_catalog=True)
    with pytest.raises(ValueError, match="daily_aggregation"):
        validate_input_bindings({"variables": [manual["variable"]], "collection_requirements": [
            {**manual["requirement"], "daily_aggregation": "sum"},
        ]}, require_catalog=True)


def test_disabled_categories_keep_historical_bindings_without_new_adoption():
    """禁用按需阻断新采用，仍可解析原有科学来源。"""
    for entry in input_catalog()["items"]:
        if entry["status"] != "disabled":
            continue
        with pytest.raises(ValueError, match="not available for selection"):
            configure_input(entry["key"], {})
        historical = resolve_input(entry["source"]["binding"], entry["source"]["method"])
        assert historical["key"] == entry["key"]
        definition = {"collection_requirements": [{"variable_code": entry["variable"]["code"],
                       "catalog_binding": historical["source"]["binding"], "method": historical["source"]["method"]}]}
        with pytest.raises(ValueError, match="not new adoption"):
            validate_input_adoption(definition)
        validate_input_adoption(definition, retained_definition=definition)


def test_two_level_categories_cover_every_input_without_changing_scientific_identity(monkeypatch):
    """所有指标都有明确细分，分类变化不改变已保存合同。"""
    from modarchitect import input_taxonomy

    catalog = input_catalog()
    expected = {
        "manual": {"manual_morphology": 8, "manual_leaf_cover": 6, "manual_biomass_yield": 8, "manual_environment": 8,
                   "manual_storage_root": 14, "manual_stem_tuber": 5, "manual_rhizome": 2, "manual_bulb": 2,
                   "manual_underground_pod": 5, "manual_grain": 11, "manual_seed": 20, "manual_fruit": 7,
                   "manual_leaf_harvest": 3, "manual_forage": 5, "manual_cotton": 5, "manual_medicinal_organ": 2},
        "third_party": {"third_party_weather": 13, "third_party_soil": 11, "third_party_satellite": 8},
        "platform_analysis": {"analysis_growth": 21, "analysis_3d_phenotype": 0},
        "iot_platform": {"iot_greenhouse": 5, "iot_root_water": 1, "iot_water_weighing": 3},
    }
    for parent in catalog["categories"]:
        assert {child["code"]: child["count"] for child in parent["children"]} == expected[parent["code"]]
        assert sum(child["count"] for child in parent["children"]) == parent["count"]
        assert all(row["subcategory"] in expected[parent["code"]] for row in catalog["items"] if row["category"] == parent["code"])
    configured = configure_input("variable_source:temperature_mean_daily@1.0.0", {})
    requirement = configured["requirement"]
    original = resolve_input(requirement["catalog_binding"], requirement["method"])
    taxonomy = deepcopy(input_taxonomy.taxonomy())
    for group in taxonomy["groups"]:
        group["name"] = "调整后的展示名称"
    monkeypatch.setattr(input_taxonomy, "taxonomy", lambda: taxonomy)
    changed = input_catalog()
    assert changed["sha256"] == catalog["sha256"]
    assert configure_input("variable_source:temperature_mean_daily@1.0.0", {}) == configured
    assert resolve_input(requirement["catalog_binding"], requirement["method"]) == original
    assert "subcategory" not in original
    missing = deepcopy(catalog)
    missing["items"].pop()
    with pytest.raises(ValueError, match="cover"):
        input_taxonomy.classified_catalog(missing)
    taxonomy["assignments"][catalog["items"][0]["key"]] = "third_party_weather"
    with pytest.raises(ValueError, match="category differs"):
        input_catalog()


@pytest.mark.parametrize("selectors", [{}, {"depth": "0-5cm"}, {"depth": "0-5cm", "statistic": "median"}, {"depth": "0-5cm", "statistic": "mean", "url": "https://invalid.example"}])
def test_soil_attributes_cannot_be_missing_or_overridden(selectors):
    """固定来源只接受登记深度和均值，不接受自定义取数地址。"""
    with pytest.raises(ValueError, match="selectors"):
        configure_input("variable_source:soil_phh2o@1.0.0", selectors)


@pytest.mark.parametrize("mutation", ["unit", "name", "minimum", "hash", "source", "support", "method", "unbound"])
def test_fixed_input_contract_cannot_be_impersonated(mutation):
    """后端拒绝改名、改单位、放松边界、伪造来源和删绑定。"""
    plan = standard_study()["definition"]
    variable, requirement = plan["variables"][0], plan["collection_requirements"][0]
    if mutation in {"unit", "name"}:
        variable[mutation] = "forged"
    elif mutation == "minimum":
        variable["minimum"] = None
    elif mutation == "hash":
        requirement["catalog_binding"]["contract_sha256"] = "0" * 64
    elif mutation == "source":
        requirement["source"] = "third_party"
    elif mutation == "support":
        requirement["unit_kind"] = "plant"
    elif mutation == "method":
        requirement["method"]["method_code"] = "forged"
    else:
        requirement.pop("catalog_binding")
    with pytest.raises(ValueError):
        validate_input_bindings(plan, require_catalog=True)


def test_estimated_source_cannot_be_target_or_replaced_with_uploaded_numbers():
    """取数通道不存在时明确拒绝；上传天气数值不能冒充已接通来源。"""
    with pytest.raises(ValueError, match="observed"):
        configure_input("variable_source:temperature_mean_daily@1.0.0", {}, "target")
    study = standard_study()
    configured = configure_input("variable_source:temperature_mean_daily@1.0.0", {})
    plan = study["definition"]
    plan["variables"].append(configured["variable"])
    plan["collection_requirements"].append(configured["requirement"])
    table = deepcopy(study["prediction_observations"])
    table["columns"].append({"code": "temperature_mean_daily", "name": configured["variable"]["name"], "unit": "celsius", "value_kind": "estimated"})
    for row in table["rows"]:
        row["values"]["temperature_mean_daily"] = 20
    with pytest.raises(ValueError, match="channel"):
        seal_input_sources(plan, table, "user_supplied", "owner")


def test_sealed_sources_distinguish_data_content_and_owner_without_reclassifying_demo():
    """来源清单保留标准身份、通道及准确内容；演示明确标注合成。"""
    study = standard_study()
    table = study["observations"]
    first = seal_input_sources(study["definition"], table, "user_supplied", "owner")
    assert {r["channel"] for r in first["inputs"]} == {"workspace_manual_entry"}
    assert first["table_sha256"] == identity_sha256(table)
    assert identity_sha256({k: v for k, v in first.items() if k != "sha256"}) == first["sha256"]
    table["rows"][0]["values"]["lai"] += 0.1
    second = seal_input_sources(study["definition"], table, "user_supplied", "owner")
    assert second["sha256"] != first["sha256"]
    demo = seal_input_sources(study["definition"], table, "synthetic", "owner")
    assert {r["channel"] for r in demo["inputs"]} == {"synthetic_demo"}


def test_bound_column_name_cannot_replace_the_system_metric_in_model_outputs():
    """列名称进入算法和模型，因此必须在运行边界与准确标准一致。"""
    study = standard_study()
    study["observations"]["columns"][0]["name"] = "Another metric"
    with pytest.raises(ValueError, match="name differs"):
        seal_input_sources(study["definition"], study["observations"], "user_supplied", "owner")
