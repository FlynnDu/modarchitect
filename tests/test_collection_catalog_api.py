# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 14:57
# @Author  : Codex
# @File    : test_collection_catalog_api.py
"""通过公开 API 验证采集项目录、指标归组和待接入状态。"""

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest

from modarchitect.api import create_app
from modarchitect.collection_catalog import CollectionResolutionRequest, check_plan_items
from modarchitect.collection_catalog import crop_types
from modarchitect.contracts.identifiers import identity_sha256


CATALOG = "/api/v1/model-center/collection-items"
INPUTS = "/api/v1/model-center/research-inputs"
HEIGHT = "sampling_indicator:height_cm@1.0.0"
COVER = "sampling_indicator:canopy_cover@1.0.0"
LAI = "sampling_indicator:lai@1.0.0"
BIOMASS = "sampling_indicator:agb_kg_ha@1.0.0"
TEMPERATURE = "variable_source:temperature_mean_daily@1.0.0"
RAIN = "variable_source:precipitation_daily@1.0.0"
SOIL = "variable_source:soil_phh2o@1.0.0"
POTATO = "sampling_indicator:tuber_dm_kg_ha@1.0.0"


def test_all_crops_use_their_exact_mocked_stage_template_and_reject_stale_or_wrong_crop(collection_api, monkeypatch):
    """未提供的田间阶段只用协议模拟，覆盖29种作物及准确摘要、阶段与作物边界。"""
    current = {}

    def upstream(url, **kwargs):
        """明确标注模拟资料，不修改 MLGrowth 的真实待补状态。"""
        return httpx.Response(200, request=httpx.Request("GET", url), json=current)

    monkeypatch.setattr("modarchitect.crop_growth_stages.httpx.get", upstream)
    rows = collection_api.app.state.collection_catalog.read()
    verified = []
    for crop in crop_types()["items"]:
        code = crop["crop_code"]
        current.clear()
        current.update(crop_code=code, template_version="simulated.acceptance.1", template_sha256=identity_sha256(code),
                       stages={"crop_observation_stages_status": "approved", "crop_observation_stages": [
                           {"code": "simulated_stage_a", "name": "模拟阶段甲"},
                           {"code": "simulated_stage_b", "name": "模拟阶段乙"},
                       ]})
        projected = collection_api.get("/api/v1/model-center/crop-types/" + code + "/growth-stages").json()
        assert projected["crop_code"] == code and projected["status"] == "approved"
        candidates = collection_api.get("/api/v1/model-center/crop-types/" + code + "/collection-indicators").json()["selectable_keys"]
        key = next(row["catalog_key"] for row in rows if row["crop_code"] == code and row["collection_kind"] == "manual"
                   and row["catalog_key"] in candidates and "tuber_dm" not in row["catalog_key"])
        selection = CollectionResolutionRequest(crop_code=code, indicators=[{"key": key}])
        grouped = collection_api.post(CATALOG + "/resolve", json=selection.model_dump(mode="json")).json()
        [item] = [item for category in grouped["categories"] for item in category["items"]]
        rule = {key: item[key] for key in ("item_code", "item_version")}
        rule["interval_days"] = 3
        check_plan_items(rows, selection, [{**rule, "growth_stages": {"mode": "all"}}])
        selected = {"mode": "selected", "template_sha256": current["template_sha256"],
                    "stage_codes": ["simulated_stage_a", "simulated_stage_b"]}
        check_plan_items(rows, selection, [{**rule, "growth_stages": selected}])
        for changed in ({**selected, "template_sha256": "0" * 64}, {**selected, "stage_codes": ["unknown_stage"]}):
            with pytest.raises(ValueError):
                check_plan_items(rows, selection, [{**rule, "growth_stages": changed}])
        current["crop_code"] = "wrong_crop"
        with pytest.raises(ValueError, match="unavailable"):
            check_plan_items(rows, selection, [{**rule, "growth_stages": selected}])
        verified.append(code)
    assert len(verified) == 29


def test_stage_projection_distinguishes_dvs_and_applies_tuber_stage_policy(monkeypatch, collection_api):
    """真实目录归组要求父点，只有马铃薯已审核的块茎阶段允许选入。"""
    approved = False

    def template(url, **kwargs):
        """模拟 MLGrowth 已部署的空田间目录和审核后的同名合同。"""
        assert url.endswith("/potato/variety-template")
        return httpx.Response(200, request=httpx.Request("GET", url), json={
            "crop_code": "potato", "template_version": "2026-11-24.1", "template_sha256": "a" * 64,
            "stages": {"model_reference_points": [{"code": "emergence", "value": 0}],
                       "crop_observation_stages_status": "approved" if approved else "pending_evidence",
                       "crop_observation_stages": [
                           {"code": "sowing", "name": "播种期", "bbch_code": "00"},
                           {"code": "tuber_formation", "name": "块茎形成", "bbch_code": "40"},
                       ] if approved else []},
        })

    monkeypatch.setattr("modarchitect.crop_growth_stages.httpx.get", template)
    endpoint = "/api/v1/model-center/crop-types/potato"
    stages = collection_api.get(endpoint + "/growth-stages").raise_for_status().json()
    assert stages["status"] == "pending_evidence" and stages["items"] == []
    options = collection_api.get(endpoint + "/collection-indicators").raise_for_status().json()
    assert {COVER, POTATO} <= set(options["keys"])
    assert not {COVER, POTATO} & set(options["selectable_keys"])
    keys = ("sampling_indicator:canopy_cover@1.1.0", "sampling_indicator:tuber_dm_kg_ha@1.1.0")
    assert set(keys) <= set(options["selectable_keys"])
    body = {"crop_code": "potato", "indicators": [{"key": key} for key in keys]}
    preview = collection_api.post(CATALOG + "/resolve", json=body).raise_for_status().json()
    [item] = preview["categories"][0]["items"]
    assert item["requires_sampling_points"] and item["requires_tuber_formation"] and not item["legacy_field_scope"]
    assert {indicator["unit_kind"] for indicator in item["indicators"]} == {"point", "quadrat"}
    selection = CollectionResolutionRequest.model_validate(body)
    rows = collection_api.app.state.collection_catalog.read(keys)
    rule = {key: item[key] for key in ("item_code", "item_version")}
    rule["interval_days"] = 3
    selected = {"mode": "selected", "template_sha256": "a" * 64, "stage_codes": ["tuber_formation"]}
    with pytest.raises(ValueError, match="unavailable"):
        check_plan_items(rows, selection, [{**rule, "growth_stages": selected}])
    approved = True
    assert collection_api.get(endpoint + "/growth-stages").json()["potato_tuber_formation_codes"] == ["tuber_formation"]
    with pytest.raises(ValueError, match="not applicable"):
        check_plan_items(rows, selection, [{**rule, "growth_stages": {**selected, "stage_codes": ["sowing"]}}])
    with pytest.raises(ValueError, match="requires an approved"):
        check_plan_items(rows, selection, [{**rule, "growth_stages": {"mode": "all"}}])
    check_plan_items(rows, selection, [{**rule, "growth_stages": selected}])


@pytest.fixture
def collection_api():
    """以低权限角色读隔离库中建表并植入的实际目录。"""
    url = os.getenv("MODARCHITECT_TEST_COLLECTION_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated collection catalog PostgreSQL database")
    with TestClient(create_app(database_url=url)) as client:
        yield client


def test_collection_routes_preserve_legacy_catalog_when_disabled(monkeypatch):
    """缺少目录数据库时仅影响新端点，OpenAPI 和原指标库继续可读。"""
    monkeypatch.delenv("MODARCHITECT_DATABASE_URL", raising=False)
    with TestClient(create_app()) as client:
        assert client.get(CATALOG).status_code == 503
        assert client.post(CATALOG + "/resolve", json={
            "crop_code": "maize", "indicators": [{"key": HEIGHT}],
        }).status_code == 503
        assert client.get(INPUTS).status_code == 200
        openapi = client.get("/openapi.json").json()
        paths = openapi["paths"]
        assert CATALOG in paths and CATALOG + "/resolve" in paths
        for schema in ("ListedCollectionItem", "ResolvedCollectionItem", "CollectionCategory", "CollectionSourceCategory"):
            fields = openapi["components"]["schemas"][schema]["properties"]
            assert fields["is_automatic"]["type"] == "boolean"
            assert "collection_mode" not in fields
        resolved_fields = openapi["components"]["schemas"]["ResolvedCollectionItem"]["properties"]
        assert resolved_fields["requires_sampling_points"]["type"] == "boolean"


def test_collection_directory_lists_all_items_and_filters_by_crop(collection_api):
    """首层是采集项，32 项均可查看指标数量并支持作物过滤。"""
    response = collection_api.get(CATALOG)
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 32 and sum(item["collection_kind"] == "manual" for item in items) == 29
    assert all(item["indicator_count"] == len(item["indicators"]) for item in items)
    maize = collection_api.get(CATALOG, params={"crop_code": "maize"}).json()["items"]
    assert {item["item_code"] for item in maize} == {
        "manual_obs_maize", "third_party_weather", "third_party_soil", "third_party_satellite",
    }
    assert all(item["state"] == "draft" for item in items)
    assert collection_api.get(CATALOG, params={"crop_code": "unknown_crop"}).status_code == 422


def test_catalog_lists_cangshu_units_ranges_and_standards(collection_api):
    """苍术仅列观测指标，候选录入约束与已登记科学范围分别返回。"""
    result = collection_api.get(CATALOG, params={"crop_code": "atractylodes"}).json()
    item = next(row for row in result["items"] if row.get("crop_code") == "atractylodes")
    assert item["display_name"] == "苍术植株与根茎" and item["indicator_count"] == 10
    metrics = {metric["field_code"]: metric for metric in item["indicators"]}
    assert {"rhizome_fresh_mass_kg", "rhizome_dry_mass_kg", "canopy_cover", "canopy_cover_point"} <= set(metrics)
    dry = metrics["rhizome_dry_mass_kg"]
    assert dry["unit_code"] == dry["unit_label"] == "kg"
    assert dry["validation_schema"] == {"type": "number", "minimum": 0}
    assert dry["observation_scales"] == ["quadrat"]
    assert dry["standard_status"] == "registered" and dry["standards"][0]["key"] == "sampling_indicator:rhizome_dry_mass_kg@1.0.0"
    cover = metrics["canopy_cover"]
    assert cover["standard_status"] == "registered"
    assert cover["validation_schema"] == {"type": "number", "minimum": 0, "maximum": 1}
    assert cover["standards"][0]["method"]["protocol_code"] == "system_manual_record"
    assert cover["standards"][0]["valid_range"] == {"minimum": 0, "maximum": 1}
    assert cover["standards"][0]["applicable_for_new_plan"] is False
    point = metrics["canopy_cover_point"]
    assert point["observation_scales"] == ["point"] and point["standards"][0]["requires_sampling_points"] is True
    weather = next(row for row in result["items"] if row["collection_kind"] == "weather")
    temperature = next(f for f in weather["indicators"] if f["field_code"] == "temperature_mean_daily")
    assert temperature["validation_schema"] == {"type": "number"}
    assert temperature["read_only"] is True


def test_harvest_catalog_covers_every_crop_and_observation_field(collection_api):
    """逐一对齐作物、数值表单字段、准确绑定及当前可选择的指标。"""
    root = Path(__file__).parents[1]
    forms = json.loads((root / "coding/crop-collection-business-forms-20261124.json").read_bytes())["manual_forms"]
    crops = collection_api.get("/api/v1/model-center/crop-types").raise_for_status().json()
    profiles = {row["code"]: row["position"] for row in crops["harvest_profile"]["types"]}
    assert profiles["storage_root"] == profiles["stem_tuber"] == profiles["underground_pod"] == "underground"
    assert profiles["medicinal"] == "organ_dependent"
    by_type = {row["crop_code"]: row["harvest_type_codes"] for row in crops["items"]}
    directory = collection_api.get(CATALOG).raise_for_status().json()["items"]
    by_crop = {row["crop_code"]: row for row in directory if row["collection_kind"] == "manual"}
    assert len(by_crop) == len(forms) == len(by_type) == 29
    for form in forms:
        crop = form["crop_code"]
        form_scales = {option["value"] for option in form["observation_scales"]}
        assert all(set(entry.get("scales", ())) <= form_scales for entry in form["fields"]), crop
        item = by_crop[crop]
        assert form["harvest_type_codes"] == by_type[crop] and item["form_code"] == form["form_code"]
        fields = {row["field_code"]: row for row in item["indicators"]}
        options = set(collection_api.get("/api/v1/model-center/crop-types/%s/collection-indicators" % crop).raise_for_status().json()["keys"])
        numeric_fields = {entry["code"] for entry in form["fields"]
                          if entry["control"] in {"decimal", "integer"} and entry["code"] != "sampled_area_m2"}
        selectable_fields = {code for code, row in fields.items() if any(standard["key"] in options for standard in row["standards"])}
        assert numeric_fields <= selectable_fields, (crop, numeric_fields - selectable_fields)
        for entry in form["fields"]:
            if entry["code"] in numeric_fields:
                assert fields[entry["code"]]["name"] == entry["label"], (crop, entry["code"])
            if key := entry.get("catalog_key"):
                indicator = fields[entry["code"]]
                assert key in options and indicator["unit_code"] == entry["unit_code"]
                assert indicator["observation_scales"] == entry["scales"]
                assert any(standard["key"] == key for standard in indicator["standards"])


def test_storage_roots_and_stem_tubers_resolve_only_for_their_crops(collection_api):
    """甜菜样方储藏根与马铃薯茎块茎不串表，甜菜比例以只读派生项回传。"""
    root = "sampling_indicator:storage_root_fresh_mass_kg@1.0.0"
    tuber = "sampling_indicator:tuber_fresh_mass_kg@1.0.0"
    dry = "sampling_indicator:storage_root_dry_mass_kg@1.0.0"
    fraction = "sampling_indicator:root_sample_dry_matter_fraction@1.0.0"
    result = collection_api.post(CATALOG + "/resolve", json={
        "crop_code": "sugarbeet", "indicators": [{"key": key} for key in (root, dry, fraction, tuber)],
    }).raise_for_status().json()
    [item] = result["categories"][0]["items"]
    assert item["item_code"] == "manual_obs_sugarbeet" and item["requires_sampling_points"]
    assert {row["key"]: row["mapping_kind"] for row in item["indicators"]} == {root: "direct", dry: "direct", fraction: "derived"}
    assert [(row["key"], row["reason"]) for row in result["unresolved"]] == [(tuber, "no_mapping_for_crop")]
    for crop, allowed in [("potato", {tuber}), ("maize", set())]:
        options = collection_api.get("/api/v1/model-center/crop-types/%s/collection-indicators" % crop).raise_for_status().json()["keys"]
        assert set(options).intersection({root, tuber, dry, fraction}) == allowed


def test_environment_grouping_preserves_crop_scale_and_spatial_statistic(collection_api):
    """混合请求归组，棚内 CO₂ 不进入大田玉米表单，指数必须携带准确空间聚合。"""
    co2 = {"key":"sampling_indicator:canopy_air_co2_ppm@1.0.0"}
    humidity = {"key":"variable_source:relative_humidity_mean_daily@1.0.0"}
    ndre = {"key":"variable_source:sentinel2_ndre_neighborhood@1.0.0"}
    picked = {**ndre, "selectors":{"spatial_aggregation":"median"}}
    endpoint = CATALOG + "/resolve"
    tomato = collection_api.post(endpoint, json={"crop_code":"tomato", "indicators":[co2, humidity, picked]}).raise_for_status().json()
    assert not tomato["unresolved"]
    groups = {item["collection_kind"]:item for category in tomato["categories"] for item in category["items"]}
    assert groups["manual"]["item_code"] == "manual_obs_tomato" and groups["manual"]["requires_sampling_points"]
    assert groups["weather"]["is_automatic"] and groups["satellite"]["is_automatic"]
    [record] = groups["satellite"]["indicators"]
    assert record["source_binding"]["selectors"] == picked["selectors"] and record["mapping_kind"] == "derived"
    maize = collection_api.post(endpoint, json={"crop_code":"maize", "indicators":[co2, ndre]}).raise_for_status().json()
    assert {item["reason"] for item in maize["unresolved"]} == {"no_mapping_for_crop", "missing_source_selectors"}


def test_catalog_lists_sugarbeet_cross_field_rules(collection_api):
    """代表样鲜干重进入采集项，并保留同样本配对校验。"""
    result = collection_api.get(CATALOG, params={"crop_code": "sugarbeet"}).json()
    item = next(row for row in result["items"] if row.get("crop_code") == "sugarbeet")
    indicators = {metric["field_code"] for metric in item["indicators"]}
    assert {"root_sample_ref", "sampled_area_m2"}.isdisjoint(indicators)
    assert {"root_sample_fresh_mass_g", "root_sample_dry_mass_g"} <= indicators
    assert {
        "rule": "lte", "left": "root_sample_dry_mass_g", "right": "root_sample_fresh_mass_g",
        "when_present": True,
    } in item["form_validation_rules"]


def test_maize_indicators_are_paired_with_items_and_keep_scales(collection_api):
    """四个准确指标归成两个采集项，两个观测尺度及当前审核状态均保留。"""
    response = collection_api.post(CATALOG + "/resolve", json={
        "crop_code": "maize", "indicators": [{"key": key} for key in (HEIGHT, COVER, TEMPERATURE, RAIN)],
    })
    assert response.status_code == 200
    result = response.json()
    assert result["unresolved"] == []
    resolved = {item["item_code"]: item for category in result["categories"] for item in category["items"]}
    assert set(resolved) == {"manual_obs_maize", "third_party_weather"}
    assert resolved["manual_obs_maize"]["requires_sampling_points"] is True
    assert resolved["third_party_weather"]["requires_sampling_points"] is False
    indicators = {code: item["indicators"] for code, item in resolved.items()}
    assert {row["key"]: row["unit_kind"] for row in indicators["manual_obs_maize"]} == {
        HEIGHT: "point", COVER: "field_season",
    }
    assert {row["key"] for row in indicators["third_party_weather"]} == {TEMPERATURE, RAIN}
    assert all(row["planning_status"] == "pending_review" for group in indicators.values() for row in group)
    assert indicators["manual_obs_maize"][0]["source_channel_available"] is True


def test_maize_field_measurements_do_not_require_sampling_points(collection_api):
    """同一玉米表单只选地块观测时，未选择的点位株高不触发点位要求。"""
    response = collection_api.post(CATALOG + "/resolve", json={
        "crop_code": "maize", "indicators": [{"key": key} for key in (LAI, BIOMASS)],
    })
    assert response.status_code == 200
    result = response.json()
    assert result["unresolved"] == []
    [category] = result["categories"]
    [item] = category["items"]
    assert item["item_code"] == "manual_obs_maize"
    assert item["requires_sampling_points"] is False
    assert {row["key"]: row["unit_kind"] for row in item["indicators"]} == {
        LAI: "field_season", BIOMASS: "field_season",
    }


@pytest.mark.parametrize(("crop", "key", "scale", "field"), [
    ("maize", "sampling_indicator:canopy_cover@1.1.0", "point", "canopy_cover_point"),
    ("potato", "sampling_indicator:lai@1.1.0", "point", "lai_point"),
    ("maize", "sampling_indicator:agb_kg_ha@1.1.0", "quadrat", "agb_kg_ha_quadrat"),
    ("potato", "sampling_indicator:tuber_dm_kg_ha@1.1.0", "quadrat", "tuber_dm_kg_ha_quadrat"),
    ("cotton", "research_variable:plant_height@1.0.0", "plant", "plant_height"),
    ("tomato", "research_variable:marketable_fruit_yield@1.0.0", "quadrat", "marketable_fruit_yield"),
])
def test_local_observations_keep_their_scale_and_require_a_sampling_point(collection_api, crop, key, scale, field):
    """单株和样方保留自己的测量对象，采样计划同时要求地块内采集点。"""
    response = collection_api.post(CATALOG + "/resolve", json={"crop_code": crop, "indicators": [{"key": key}]})
    result = response.raise_for_status().json()
    assert result["unresolved"] == []
    [category] = result["categories"]
    [item] = category["items"]
    [indicator] = item["indicators"]
    assert item["requires_sampling_points"] is True
    assert (indicator["unit_kind"], indicator["field_code"]) == (scale, field)


def test_is_automatic_marks_only_third_party_as_automatic(collection_api):
    """目录和归组返回同一套显示标识，平台和物联网待映射指标仍标为人工。"""
    listing = collection_api.get(CATALOG).json()
    assert {entry["code"]: entry["is_automatic"] for entry in listing["source_categories"]} == {
        "manual": False, "third_party": True, "platform_analysis": False, "iot_platform": False,
    }
    assert {(item["collection_kind"], item["is_automatic"]) for item in listing["items"]} == {
        ("manual", False), ("weather", True), ("soil", True), ("satellite", True),
    }

    inputs = collection_api.get(INPUTS).json()["items"]
    pending_keys = [
        next(row["key"] for row in inputs if row["category"] == code and row["status"] == "disabled")
        for code in ("platform_analysis", "iot_platform")
    ]
    response = collection_api.post(CATALOG + "/resolve", json={
        "crop_code": "maize", "indicators": [{"key": key} for key in (HEIGHT, TEMPERATURE, *pending_keys)],
    })
    assert response.status_code == 200
    resolved = response.json()
    assert resolved["source_categories"] == listing["source_categories"]
    assert {category["code"]: category["is_automatic"] for category in resolved["categories"]} == {
        "manual": False, "third_party": True,
    }
    for category in resolved["categories"]:
        assert all(item["is_automatic"] is category["is_automatic"] for item in category["items"])
    assert [(row["key"], row["reason"], row["is_automatic"]) for row in resolved["unresolved"]] == [
        (key, "unsupported_category", False) for key in pending_keys
    ]


def test_collection_resolver_keeps_review_state_and_distinct_soil_selectors(collection_api):
    """显示苜蓿补齐字段的待审状态，过滤错作物关系并保留独立土层。"""
    response = collection_api.post(CATALOG + "/resolve", json={
        "crop_code": "alfalfa",
        "indicators": [
            {"key": HEIGHT}, {"key": POTATO}, {"key": SOIL},
            {"key": SOIL, "selectors": {"depth": "0-5cm", "statistic": "mean"}},
            {"key": SOIL, "selectors": {"depth": "30-60cm", "statistic": "mean"}},
            {"key": SOIL, "selectors": {"statistic": "mean", "depth": "0-5cm"}},
        ],
    })
    assert response.status_code == 200
    result = response.json()
    manual_item = result["categories"][0]["items"][0]
    assert manual_item["requires_sampling_points"] is True
    height = manual_item["indicators"][0]
    assert height["planning_status"] == "pending_review" and height["field_code"] == "height_cm"
    soil = result["categories"][1]["items"][0]["indicators"]
    assert [row["source_binding"]["selectors"]["depth"] for row in soil] == ["0-5cm", "30-60cm"]
    assert {x["reason"] for x in result["unresolved"]} == {
        "no_mapping_for_crop", "missing_source_selectors",
    }
    assert {row["key"]: row["is_automatic"] for row in result["unresolved"]} == {
        POTATO: False, SOIL: True,
    }


def test_reported_source_cannot_be_silently_changed(collection_api):
    """客户传入的既有来源发生变更时明确标出，无效属性和未知目录键保留原因。"""
    entry = next(row for row in collection_api.get(INPUTS).json()["items"] if row["key"] == TEMPERATURE)
    incorrect_binding = {**entry["source"]["binding"], "contract_sha256": "0" * 64}
    response = collection_api.post(CATALOG + "/resolve", json={
        "crop_code": "maize", "indicators": [
            {"key": TEMPERATURE, "source_binding": incorrect_binding},
            {"key": SOIL, "selectors": {"depth": "0-5cm", "statistic": "median"}},
            {"key": "research_variable:does_not_exist@1.0.0"},
        ],
    })
    assert response.status_code == 200 and response.json()["categories"] == []
    assert [row["reason"] for row in response.json()["unresolved"]] == [
        "source_binding_changed", "invalid_source_selectors", "unknown_indicator",
    ]
    assert "is_automatic" not in response.json()["unresolved"][-1]


def test_duplicate_approved_versions_are_not_chosen_by_order(collection_api, monkeypatch):
    """同一准确关系的两个发布版本同时生效时，API 返回待解决冲突。"""
    store = collection_api.app.state.collection_catalog
    original = store.read

    def overlapping_versions(keys):
        """仅改变返回给业务层的两条版本记录，避免变更共享试点目录。"""
        rows = original(keys)
        existing = next(row for row in rows if row["crop_code"] == "maize" and row["catalog_key"] == HEIGHT)
        published = {**existing, "state": "published", "eligible_for_new_plan": True}
        return [
            *(row for row in rows if row is not existing),
            published, {**published, "item_version": "overlapping-published-version"},
        ]

    monkeypatch.setattr(store, "read", overlapping_versions)
    result = collection_api.post(CATALOG + "/resolve", json={
        "crop_code": "maize", "indicators": [{"key": HEIGHT}],
    }).json()
    assert result["categories"] == []
    assert result["unresolved"][0]["reason"] == "ambiguous_mapping"
