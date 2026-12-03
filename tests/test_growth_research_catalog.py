# -*- coding: utf-8 -*-
# @Time    : 2026/11/20 14:49
# @Author  : Codex
# @File    : test_growth_research_catalog.py
"""研究目录只采用自有数据可训练并保存预测模型的方案，历史准确版本仍可读。"""

from fastapi.testclient import TestClient
from copy import deepcopy
from datetime import date, timedelta
import json
import math
import os
from pathlib import Path
from random import Random
from uuid import uuid4
from xml.etree import ElementTree

import pytest

import modarchitect.study_templates as study_template_rules
from components.extended_tabular.specs import SPECS as EXTENDED_METHODS
from modarchitect.api import create_app
from modarchitect.collection_catalog import plan_selection
from modarchitect.execution_contracts import execution_capability, reference_key
from modarchitect.persistence.study_template_crop_store import study_template_crop_scopes
from modarchitect.persistence.study_template_method_store import study_template_method_scope
from modarchitect.sample_datasets import target_sampling_kind
from modarchitect.study_templates import _current_template_rows, _template_rows, check_study_crop, template, template_view, templates, training_template_issues
from test_research_methods import ReviewedMethodRunner
from test_research_runtime import BASE, WRITE, ScientificRunner, calculate_next
from test_research_runtime import runtime_clients as runtime_clients


RETAINED = {"soil-weather-lai", "soil-weather-biomass",
            "soil-weather-canopy", "soil-weather-satellite-lai"}
ADDED = {"biomass-growth-curve", "satellite-biomass-prediction"}
PREVIOUS = RETAINED | ADDED
ENVIRONMENT = {"shallow-soil-hydrothermal-lai",
               "sentinel-red-edge-lai", "sentinel-moisture-biomass", "sentinel-savi-canopy"}
EXTENSION = ENVIRONMENT | {
    "canopy-expansion-curve", "tuber-bulking-curve", "canopy-lai-proxy",
    "phenotype-biomass-prediction",
    "temperature-extremes-canopy", "radiation-temperature-lai",
    "soil-texture-canopy", "satellite-canopy-cover",
}
DATE_ONLY = {"biomass-growth-curve", "canopy-expansion-curve", "tuber-bulking-curve"}
CURATED_POTATO = {
    "potato-satellite-weather-tuber-yield",
    "potato-soil-npk-tuber-yield",
    "potato-irrigation-rootzone-tuber-bulking",
    "potato-canopy-tuber-bulking-curve",
}
CURATED_TOMATO = {
    "tomato-rootzone-irrigation-stem-growth",
    "tomato-microclimate-fruit-set",
    "tomato-truss-morph-fruit-harvest",
    "tomato-soil-fertility-fruit-yield",
}
TOMATO = {"tomato-morphology-fresh-mass"} | CURATED_TOMATO
PUBLIC = ((PREVIOUS | EXTENSION) - DATE_ONLY) | TOMATO | CURATED_POTATO


def test_new_research_catalog_requires_the_complete_training_prediction_loop():
    """只采用能学习生长关系、存模型并接收自有数据的方案。"""
    rows = templates()
    assert len(rows) == 24
    assert {row["id"] for row in _template_rows("study-templates-growth-v1.json")} == EXTENSION
    assert {row["id"] for row in rows} == PUBLIC
    for row in rows:
        detail = template_view(row, include_definition=True)
        assert detail["operation"] == "train"
        assert detail["definition"]["evaluation"]["target_codes"]
        assert detail["input_policy"]["mode"] == "user_observations"


@pytest.mark.parametrize("template_id", ["satellite-biomass-prediction", "soil-weather-satellite-lai", "satellite-canopy-cover"])
def test_current_satellite_templates_adopt_the_existing_ndvi_source_and_keep_history(template_id):
    """当前方案按 NDVI 指标取数，旧模板按准确摘要保持原波段和计算节点。"""
    current = template(template_id)
    plan = current["definition"]
    assert current["revision"] >= 3
    assert len(plan["composition"]["nodes"]) == 1
    assert {row["code"] for row in plan["variables"]}.isdisjoint({"sentinel2_red_reflectance", "sentinel2_nir_reflectance", "sentinel_ndvi"})
    ndvi = next(row for row in plan["collection_requirements"] if row["variable_code"] == "sentinel2_ndvi_neighborhood")
    assert ndvi["source"] == "third_party" and ndvi["catalog_binding"]["selectors"] == {"spatial_aggregation": "median"}
    assert "sentinel2_ndvi_neighborhood" in plan["input_recipes"]["regression_config"]["value"]["features"]
    historical = next(row for row in _template_rows("study-templates-archive-v4.json") if row["id"] == template_id)
    assert template(template_id, historical["sha256"]) == historical
    assert historical["sha256"] != current["sha256"]
    current_key = template_id, current["sha256"]
    historical_key = template_id, historical["sha256"]
    scopes = study_template_crop_scopes()
    assert set(scopes[current_key]) == set(scopes[historical_key]) - {"potato"}
    assert set(study_template_method_scope(current_key, None)) == (
        set(study_template_method_scope(historical_key, None)) - {("historical_logistic_training", 1)}
        | {(code, 2) for code in ("multivariate_linear_training", "random_forest_training", "xgboost_training", "gaussian_process_training")}
        | {(code + "_training", 1) for code in EXTENDED_METHODS}
        | {("multivariate_linear_training", 3)}
    )
    assert not {(code + "_training", 1) for code in EXTENDED_METHODS}.intersection(study_template_method_scope(historical_key, None))
    assert any(node["component"]["code"] == "sentinel_ndvi_features" for node in historical["definition"]["composition"]["nodes"])


def test_eligibility_uses_the_contract_instead_of_the_template_name():
    """改名称不能令分析伪装训练；缺模型导出或真实来源合同不能入新目录。"""
    statistics = deepcopy(template("field-indicator-summary"))
    statistics["title"] = "作物生长智能训练预测"
    assert "not_training" in training_template_issues(statistics)
    prediction = deepcopy(template("crop-growth-prediction"))
    prediction["definition"]["composition"]["outputs"] = [output for output in prediction["definition"]["composition"]["outputs"] if output["code"] != "trained_model"]
    assert "no_reusable_prediction_outputs" in training_template_issues(prediction)
    prediction = deepcopy(template("crop-growth-prediction"))
    prediction["definition"]["collection_requirements"][0].pop("catalog_binding")
    assert "non_catalog_inputs" in training_template_issues(prediction)


def test_environment_method_withdrawal_preserves_previously_saved_adoption():
    """撤回日期拟合的新采用资格，既有准确方案仍按保留方法核验。"""
    definition = template_view(template("soil-weather-lai"), include_definition=True, for_adoption=True)["definition"]
    definition["composition"]["nodes"][-1]["component"] = {"code": "historical_logistic_training", "revision": 1}
    with pytest.raises(ValueError, match="does not allow method historical_logistic_training@1"):
        study_template_rules.check_study_methods(definition, None)
    study_template_rules.check_study_methods(definition, None, deepcopy(definition))


def test_template_directory_explains_modeled_relationships(monkeypatch):
    """用相同投影列出可预测的因素和目标，日期驱动不进入采集项。"""
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "template-pair-test-" * 4)
    with TestClient(create_app()) as client:
        client.get("/api/v1/workspace/session").raise_for_status()
        base = "/api/v1/workspace/study-templates"
        items = {item["id"]: item for item in client.get(base).raise_for_status().json()["items"]}
        assert set(items) == PUBLIC
        trend_targets = {"biomass-growth-curve": "agb_kg_ha", "canopy-expansion-curve": "canopy_cover", "tuber-bulking-curve": "tuber_dm_kg_ha"}
        for name in sorted(PUBLIC | DATE_ONLY):
            item = items[name] if name in items else template(name)
            exact = client.get(base + "/" + name, params={"sha256": item["sha256"]}).raise_for_status().json()
            definition = exact["definition"]
            inspection = exact["inspection"]
            assert inspection["checks"]["configuration"]["status"] == "passed"
            models = {entry["source"]["node"] for entry in inspection["outputs"] if entry["reusable_model"]}
            [uses] = [node["input_usages"] for node in inspection["nodes"] if node["code"] in models]
            predictors = {entry["variable_code"] for entry in uses if entry["role"] in {"driver", "feature"}}
            targets = {entry["variable_code"] for entry in uses if entry["role"] == "label"}
            assert predictors and targets == set(definition["evaluation"]["target_codes"])
            if name in trend_targets:
                assert predictors == {"platform_calendar_day"} and targets == {trend_targets[name]}
                assert [rule["variable_code"] for rule in definition["collection_requirements"]] == [trend_targets[name]]
            if name == "soil-weather-satellite-lai":
                assert "sentinel2_ndvi_neighborhood" in predictors and "sentinel2_red_reflectance" not in predictors


def test_withdrawn_defaults_are_closed_but_exact_history_is_preserved(monkeypatch):
    """业务和工作区新入口一致下架，按旧摘要回读仍保留完整科学定义。"""
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "catalog-only-test-" * 4)
    rows = _current_template_rows()
    with TestClient(create_app(api_key="catalog-only-test", authentication_mode="api_key")) as client:
        client.headers["X-Modarchitect-Api-Key"] = "catalog-only-test"
        client.get("/api/v1/workspace/session").raise_for_status()
        for prefix in ("/api/v1/research", "/api/v1/workspace"):
            listing = client.get(prefix + "/study-templates").raise_for_status().json()
            assert {row["id"] for row in listing["items"]} == PUBLIC
            assert all(row["icon_name"] == row["id"] for row in listing["items"] if row["id"] not in ENVIRONMENT | TOMATO | CURATED_POTATO)
            assert len(listing["items"]) == 24
            assert sum(item["crop_policy"]["locked"] for item in listing["items"]) == 9
            assert sum(any(crop["crop_code"] == "potato" for crop in item["crop_policy"]["crops"]) for item in listing["items"]) == 5
            assert sum(any(crop["crop_code"] == "tomato" for crop in item["crop_policy"]["crops"]) for item in listing["items"]) == 5
            for row in rows:
                path = prefix + "/study-templates/" + row["id"]
                response = client.get(path)
                assert response.status_code == (200 if row["id"] in PUBLIC else 404)
                if row["id"] in PUBLIC:
                    assert response.json()["icon_name"] == row.get("icon_name", row["id"])
                    detail = response.json()
                    if detail["crop_policy"]["locked"]:
                        expected_crop = "tomato" if row["id"] in TOMATO else "potato"
                        assert detail["definition"]["crop_code"] == expected_crop == detail["crop_policy"]["default_crop_code"]
                    else:
                        assert "crop_code" not in detail["definition"]
                        assert "default_crop_code" not in detail["crop_policy"]
                history = client.get(path, params={"sha256": row["sha256"]}).raise_for_status().json()
                assert history["sha256"] == row["sha256"]
                if row["id"] in PUBLIC:
                    assert history["icon_name"] == row.get("icon_name", row["id"])
                expected = template_view(template(row["id"], row["sha256"]), include_definition=True)
                assert history["definition"] == expected["definition"]
        for template_id in PUBLIC:
            row = template(template_id)
            icon = client.get("/designer/study-icons/" + row.get("icon_name", template_id) + ".svg").raise_for_status()
            assert icon.headers["content-type"].startswith("image/svg+xml")
            svg = ElementTree.fromstring(icon.content)
            assert svg.attrib["viewBox"] == "0 0 1024 1024"
            path, = svg
            assert path.tag.endswith("}path") and path.attrib["fill"].startswith("#")
            assert path.attrib["fill-rule"] == "nonzero" and "stroke" not in path.attrib
            contours = path.attrib["d"]
            assert contours.startswith("M") and contours.endswith("Z")
            assert contours.count("M") == contours.count("Z")


def observed_relationship(row: dict) -> dict:
    """用独立已知关系构造多地块验收观测，合成数据不宣称农业精度。"""
    plan = row["definition"]
    parameters = plan["input_recipes"]["regression_config"]["value"]
    raw = {code for recipe in plan["input_recipes"].values() if recipe["kind"] == "observations"
           for code in recipe["variable_codes"]}
    requirements = {item["variable_code"]: item for item in plan["collection_requirements"]}
    columns = [{"code": variable["code"], "name": variable["name"], "unit": variable["unit"],
                "value_kind": requirements[variable["code"]]["catalog_binding"]["value_nature"]}
               for variable in plan["variables"] if variable["code"] in raw]
    cutoff = date.fromisoformat(parameters.get("training_end", "2026-06-20"))
    rows = []
    for field in range(4):
        for step in range(1, 13):
            values = {"temperature_mean_daily": 12 + step * 0.5, "solar_radiation_daily": 12 + step**2 * 0.2,
                      "precipitation_daily": step**3 * 0.03, "soil_clay": 10 + field * 3,
                      "soil_soc": 10 + field**2, "soil_phh2o": 5.5 + field * 0.2,
                      "soil_bdod": 1.05 + field**2 * 0.03, "canopy_cover": 0.1 + step * 0.015 + field * 0.02,
                      "tuber_dm_kg_ha": step**2 * 3 + field * 5,
                      "sentinel2_red_reflectance": 0.1 + step * 0.002 + field * 0.001,
                      "sentinel2_nir_reflectance": 0.3 + step**2 * 0.001 + field**2 * 0.003}
            values["sentinel_ndvi"] = (values["sentinel2_nir_reflectance"] - values["sentinel2_red_reflectance"]) / (values["sentinel2_nir_reflectance"] + values["sentinel2_red_reflectance"])
            values["sentinel2_ndvi_neighborhood"] = values["sentinel_ndvi"]
            for target in parameters["targets"]:
                scale = {"lai": 0.01, "agb_kg_ha": 5, "canopy_cover": 0.001, "tuber_dm_kg_ha": 2}[target]
                values[target] = (100 if target == "agb_kg_ha" else 0.1) + sum(
                    (index + 1) * scale * values[feature] for index, feature in enumerate(parameters["features"]))
            rows.append({"object": {"field_ref": "field-%s" % field, "crop_code": plan["crop_code"], "season_ref": "season-1"},
                         "business_date": (cutoff + timedelta(days=step - 8)).isoformat(),
                         "values": {code: values[code] for code in raw}})
    kind = target_sampling_kind(plan)
    if kind != "field_season":
        for observation in rows:
            unit = observation["object"]["field_ref"] + "-sampling-unit"
            observation["sample"] = {"kind": kind, "point_ref": unit, "sample_ref": unit, "variety_no": "synthetic-variety"}
    return {"columns": columns, "rows": rows}


def test_featured_templates_require_a_crop_from_their_own_scope():
    """可选的任一作物均能采用，缺省和超出模板适用范围时拒绝。"""
    for row in templates():
        detail = template_view(row, include_definition=True, for_adoption=True)
        plan = detail["definition"]
        choices = {item["crop_code"] for item in detail["crop_policy"]["crops"]}
        for crop in choices:
            plan["crop_code"] = crop
            check_study_crop(plan)
        plan.pop("crop_code")
        with pytest.raises(ValueError, match="Select a crop before saving"):
            check_study_crop(plan)
        plan["crop_code"] = next(code for code in ("rapeseed", "barley", "cassava") if code not in choices)
        with pytest.raises(ValueError, match="not supported by this study template"):
            check_study_crop(plan)


def confirm_template_collection(client, plan):
    """显式重新确认当前作物与指标，不携带上一次配置的准确引用白名单。"""
    selection = plan_selection({key: value for key, value in plan.items() if key != "collection_plan"})
    preview = client.post("/api/v1/model-center/collection-items/resolve", json=selection.model_dump(mode="json")).raise_for_status().json()
    assert preview["unresolved"] == []
    plan["collection_plan"] = [{"item_code": item["item_code"], "item_version": item["item_version"],
                                **({"interval_days": 3} if not item["is_automatic"] else {})}
                               for category in preview["categories"] for item in category["items"]]


def test_every_featured_crop_resolves_the_full_collection_plan(runtime_clients):
    """逐套核验实际适用作物，防止开放了表单缺字段或观测尺度冲突的组合。"""
    client, _ = runtime_clients
    listing = client.get(BASE + "/study-templates").raise_for_status().json()["items"]
    for summary in listing:
        path = BASE + "/study-templates/" + summary["id"]
        detail = client.get(path, params={"sha256": summary["sha256"]}).raise_for_status().json()
        plan = detail["definition"]
        for crop in detail["crop_policy"]["crops"]:
            plan["crop_code"] = crop["crop_code"]
            payload = plan_selection(plan).model_dump(mode="json")
            result = client.post("/api/v1/model-center/collection-items/resolve", json=payload).raise_for_status().json()
            assert not result["unresolved"], (summary["id"], crop["crop_code"], result["unresolved"])


@pytest.mark.parametrize("crop", ["sugarbeet", "rapeseed"])
def test_biomass_template_accepts_beet_and_rapeseed_in_real_draft_api(runtime_clients, crop):
    """以数据库中的适用关系采用模板，检查实际保存和最终归组。"""
    client, _ = runtime_clients
    detail = client.get(BASE + "/study-templates/soil-weather-biomass").raise_for_status().json()
    plan = detail["definition"]
    plan["crop_code"] = crop
    confirm_template_collection(client, plan)
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": plan}).raise_for_status().json()
    reopened = client.get(BASE + "/plans/" + saved["design_id"]).raise_for_status().json()
    assert reopened["configuration"]["definition"]["crop_code"] == crop
    assert any(item["item_code"] == "manual_obs_" + crop for item in plan["collection_plan"])
    published = client.post(BASE + "/plans/" + saved["design_id"] + "/publish", headers=WRITE,
                            json={"expected_revision": saved["revision"]}).raise_for_status().json()
    assert published["definition"]["research_plan"]["crop_code"] == crop


def test_lai_template_rejects_rapeseed_in_real_draft_api(runtime_clients):
    """同一作物在其他模板缺少指标关系时，直接提交仍被拒绝。"""
    client, _ = runtime_clients
    plan = client.get(BASE + "/study-templates/soil-weather-lai").raise_for_status().json()["definition"]
    plan["crop_code"] = "rapeseed"
    response = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan})
    assert response.status_code == 422
    assert response.json()["detail"] == "The selected crop is not supported by this study template"


def test_template_method_scope_is_enforced_in_picker_projection_save_and_publish(runtime_clients, monkeypatch):
    """关系撤回后阻止新采用、发布和移除模板引用，原正式版仍可回读。"""
    client, _ = runtime_clients
    monkeypatch.setattr(client.app.state, "api_key", "template-method-test")
    business_headers = {"X-Modarchitect-Api-Key": "template-method-test"}
    template_id = "soil-weather-biomass"
    template_detail = client.get(BASE + "/study-templates/" + template_id).raise_for_status().json()
    plan = template_detail["definition"]
    plan["crop_code"] = "sugarbeet"
    confirm_template_collection(client, plan)
    scope = {"template_id": template_id, "template_sha256": template_detail["sha256"]}
    method_url = "/api/v1/model-center/research-methods"
    allowed = client.get(method_url, params=scope).raise_for_status().json()["allowed_methods"]
    component = plan["composition"]["nodes"][-1]["component"]
    assert component in allowed

    def save_new():
        """独立请求走正常的个人方案创建入口。"""
        return client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan})

    first, pending = (save_new().raise_for_status().json() for _ in range(2))

    def publish(saved):
        """从当前确切草稿修订发起发布。"""
        return client.post(BASE + "/plans/" + saved["design_id"] + "/publish", headers=WRITE,
                           json={"expected_revision": saved["revision"]})

    published = publish(first).raise_for_status().json()
    real_scope = study_template_rules.study_template_method_scope

    def restricted(key, engine):
        """只对当前测试模拟已撤回一个准确关系。"""
        return tuple(method for method in real_scope(key, engine) if method != (component["code"], component["revision"]))

    monkeypatch.setattr(study_template_rules, "study_template_method_scope", restricted)
    assert component not in client.get(method_url, params=scope).raise_for_status().json()["allowed_methods"]
    rejected = save_new()
    assert rejected.status_code == 422 and rejected.json()["issues"][0]["type"] == "study_template_method_not_allowed"
    designer = client.post("/designer/validate", json=plan).raise_for_status().json()
    check = designer["check"]
    assert not check["valid"] and check["issues"][0]["type"] == "study_template_method_not_allowed"
    check = client.post("/api/v1/research/configurations/check", headers=business_headers,
                        json=designer["configuration"]).raise_for_status().json()
    assert not check["valid"] and check["issues"][0]["type"] == "study_template_method_not_allowed"
    rejected = client.post("/api/v1/research/plans/validate", headers=business_headers, json=plan)
    assert rejected.status_code == 422 and rejected.json()["issues"][0]["type"] == "study_template_method_not_allowed"
    rejected = publish(pending)
    assert rejected.status_code == 422 and rejected.json()["issues"][0]["type"] == "study_template_method_not_allowed"
    assert publish(first).raise_for_status().json()["design_version_id"] == published["design_version_id"]
    stripped = deepcopy(plan)
    stripped["layout"].pop("study_template")
    response = client.put(BASE + "/plans/" + pending["design_id"], headers=WRITE,
                          json={"expected_revision": pending["revision"], "definition": stripped})
    assert response.status_code == 422 and response.json()["issues"][0]["type"] == "study_template_identity_changed"
    saved = client.get(BASE + "/plans/" + pending["design_id"]).raise_for_status().json()
    assert saved["configuration"]["definition"]["layout"]["study_template"] == plan["layout"]["study_template"]


@pytest.mark.parametrize("template_id", sorted(PREVIOUS - {"biomass-growth-curve"}))
def test_every_retained_research_learns_validates_and_reuses_its_relationship(runtime_clients, template_id):
    """多因素方案逐一经 HTTP 训练、留出验证、保存模型和改因素预测，预测不重训。"""
    client, _ = runtime_clients
    detail = client.get(BASE + "/study-templates/" + template_id).raise_for_status().json()
    detail["definition"].setdefault("crop_code", "maize")
    confirm_template_collection(client, detail["definition"])
    table = observed_relationship(detail)
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": detail["definition"], "observations": table, "data_kind": "synthetic"}).raise_for_status().json()
    submitted = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                json={"design_id": saved["design_id"], "expected_revision": saved["revision"],
                      "operation": "train", "observations": table, "data_kind": "synthetic"})
    assert submitted.status_code == 200, submitted.text
    runner = ScientificRunner()
    completed, _ = calculate_next(client, runner)
    assert completed["status"] == "succeeded"
    metrics = completed["result_json"]["metrics"]
    holdout_rows = 12 if template_id in ADDED else 16
    assert metrics and all(metric["status"] == "evaluated" and metric["rows"] == holdout_rows and metric["rmse"] < 1e-6 for metric in metrics)
    model = client.post(BASE + "/models", headers=WRITE, json={"run_id": completed["run_id"], "name": detail["title"]}).raise_for_status().json()
    model = client.get(BASE + "/models/" + model["model_id"]).raise_for_status().json()
    frozen = deepcopy(model["model_json"]["states"])
    assert any(state.get("format") in {"sampling_regression_state_v1", "adaptive_linear_state_v1"} for state in frozen.values())
    targets = set(detail["definition"]["evaluation"]["target_codes"])
    prediction = {"columns": [column for column in table["columns"] if column["code"] not in targets],
                  "rows": [{**deepcopy(table["rows"][-1]), "values": {code: value for code, value in table["rows"][-1]["values"].items() if code not in targets}}]}
    results = []
    for altered in (False, True):
        if altered:
            feature = "canopy_cover" if template_id == "crop-growth-prediction" else "temperature_mean_daily"
            prediction["rows"][0]["values"][feature] += 0.01 if feature == "canopy_cover" else 1
        runner.calls.clear()
        client.post(BASE + "/predictions", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                    json={"model_id": model["model_id"], "observations": prediction, "data_kind": "synthetic"}).raise_for_status()
        result, _ = calculate_next(client, runner)
        assert "multivariate_linear_training" not in runner.calls and "multivariate_linear_predict" in runner.calls
        assert result["result_json"]["pipeline"]["states"] == frozen
        assert result["design_version_id"] == model["design_version_id"]
        results.append(result["result_json"]["outputs"]["predictions"]["rows"][0]["values"])
    assert any(results[0][code] != results[1][code] for code in targets)


def synthetic_growth_data(definition: dict) -> dict:
    """地块间土壤特征固定，业务日期和因素独立变化，生成留出验收资料。"""
    limits = {
        "temperature_minimum_daily": (7, 17), "temperature_maximum_daily": (22, 33),
        "temperature_mean_daily": (14, 24), "solar_radiation_daily": (7500, 21000),
        "precipitation_daily": (0, 36), "wind_speed_2m_daily": (0.5, 5),
        "vapour_pressure_daily": (0.7, 2.3), "soil_wv0033": (0.16, 0.34),
        "soil_phh2o": (5.5, 7.3), "soil_cec": (7, 24), "soil_cfvo": (3, 22),
        "soil_bdod": (1.1, 1.6), "soil_clay": (10, 38), "soil_soc": (12, 38),
        "sentinel2_red_reflectance": (0.08, 0.19), "sentinel2_nir_reflectance": (0.27, 0.48),
        "sentinel2_ndvi_neighborhood": (0.18, 0.72),
        "lai": (0.8, 4.6), "agb_kg_ha": (250, 4300), "tuber_dm_kg_ha": (100, 3200),
        "canopy_cover": (0.14, 0.85),
        "relative_humidity_mean_daily": (45, 95), "vpd_maximum_daily": (0.4, 4.1),
        "daylight_duration_daily": (11, 15), "reference_et0_daily": (1, 5),
        "soil_temperature_0_7cm_daily": (12, 25), "soil_moisture_7_28cm_daily": (0.1, 0.42),
        "sentinel2_ndre_neighborhood": (0.12, 0.4), "sentinel2_ndmi_neighborhood": (-0.2, 0.4),
        "sentinel2_savi_neighborhood": (0.1, 0.7), "irrigation_depth_daily": (0, 15),
    }
    requirements = {item["variable_code"]: item for item in definition["collection_requirements"]}
    columns = [{
        "code": item["code"], "name": item["name"], "unit": item["unit"],
        "value_kind": requirements[item["code"]]["catalog_binding"]["value_nature"],
    } for item in definition["variables"] if item["code"] in requirements]
    target, = definition["evaluation"]["target_codes"]
    features = sorted(set(requirements) - {target})
    rng = Random(20261120)
    rows = []
    for field in range(6 if features else 1):
        soil = {code: rng.uniform(*limits[code]) for code in features if code.startswith("soil_") and not code.endswith("_daily")}
        for day in range(30):
            values = {code: rng.uniform(*limits[code]) for code in features if code not in soil}
            values.update(soil)
            low, high = limits[target]
            if features:
                scaled = [(values[code] - limits[code][0]) / (limits[code][1] - limits[code][0]) for code in features]
                share = sum((i + 1) * value for i, value in enumerate(scaled)) / (len(features) * (len(features) + 1) / 2)
                values[target] = low + (high - low) * share
            else:
                values[target] = high / (1 + math.exp(-0.38 * (day - 10)))
            rows.append({
                "object": {"field_ref": "field-%s" % field, "crop_code": definition["crop_code"], "season_ref": "season-1"},
                "business_date": (date(2026, 4, 1) + timedelta(days=day)).isoformat(),
                "values": values,
            })
    kind = target_sampling_kind(definition)
    if kind != "field_season":
        for row in rows:
            point = row["object"]["field_ref"] + "-point"
            row["sample"] = {"kind": kind, "point_ref": point, "variety_no": "synthetic-variety",
                             "sample_ref": point if kind == "point" else point + "-" + row["business_date"]}
    return {"columns": columns, "rows": rows}


@pytest.mark.parametrize("template_id", sorted(EXTENSION | {"biomass-growth-curve"}))
def test_extended_template_can_publish_train_and_predict(runtime_clients, monkeypatch, template_id):
    """逐套走正常入口验证封存、留出及原模型复用。"""
    client, _ = runtime_clients
    row = template(template_id)
    template_path = BASE + "/study-templates/" + template_id
    detail = client.get(template_path, params={"sha256": row["sha256"]}).raise_for_status().json()
    plan = detail["definition"]
    plan["crop_code"] = detail["crop_policy"].get("default_crop_code", "maize")
    confirm_template_collection(client, plan)
    node = plan["composition"]["nodes"][-1]
    capability = execution_capability(node["component"])
    inference = capability.inference.model_dump(mode="json")
    profile_path = Path(os.environ["MODARCHITECT_RUNTIME_PROFILES"])
    profiles = json.loads(profile_path.read_text(encoding="utf-8"))
    profiles[reference_key(node["component"])].update(
        state_output=capability.state_output, inference=reference_key(inference),
    )
    profile_path.write_text(json.dumps(profiles), encoding="utf-8")
    with monkeypatch.context() as before_withdrawal:
        if template_id in DATE_ONLY:
            before_withdrawal.setattr(study_template_rules, "_adoptable_template_keys", study_template_rules._featured_template_keys)
            from historical_input_fixtures import historical_input_adoption

            with historical_input_adoption():
                saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                                    json={"definition": plan, "data_kind": "synthetic"}).raise_for_status().json()
        else:
            saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                                json={"definition": plan, "data_kind": "synthetic"}).raise_for_status().json()
    if template_id in DATE_ONLY:
        rejected = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                               json={"definition": plan, "data_kind": "synthetic"})
        assert rejected.status_code == 422 and rejected.json()["issues"][0]["type"] == "study_template_withdrawn"
    path = BASE + "/plans/" + saved["design_id"]
    published = client.post(path + "/publish", headers=WRITE,
                            json={"expected_revision": saved["revision"]}).raise_for_status().json()
    reopened = client.get(path).raise_for_status().json()
    assert reopened["draft_state"] == "published"
    assert reopened["inspection"]["evaluation"]["strategy"] == "automatic_dates"
    target, = plan["evaluation"]["target_codes"]
    assert reopened["inspection"]["prediction"]["target_codes"] == [target]
    table = synthetic_growth_data(plan)
    response = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                           json={"design_id": saved["design_id"], "expected_revision": saved["revision"],
                                 "operation": "train", "observations": table, "data_kind": "synthetic"})
    assert response.status_code == 200, response.text
    runner = ReviewedMethodRunner()
    completed, _ = calculate_next(client, runner)
    assert completed["status"] == "succeeded"
    assert completed["design_version_id"] == published["design_version_id"]
    results = completed["result_json"]
    cutoff = results["pipeline"]["cutoffs"][node["code"]]
    assert cutoff == "2026-04-24"
    metric, = results["metrics"]
    assert metric["target"] == target and metric["status"] == "evaluated"
    assert metric["rows"] == sum(row["business_date"] > cutoff for row in table["rows"])
    assert metric["coverage"] == 1 and math.isfinite(metric["mae"])
    model = client.post(BASE + "/models", headers=WRITE, json={"run_id": completed["run_id"],
                        "name": detail["title"]}).raise_for_status().json()
    record = deepcopy(table["rows"][-1])
    record["values"].pop(target)
    prediction = {"columns": [col for col in table["columns"] if col["code"] != target], "rows": [record]}
    runner.calls.clear()
    client.post(BASE + "/predictions", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                json={"model_id": model["model_id"], "observations": prediction, "data_kind": "synthetic"}).raise_for_status()
    result, _ = calculate_next(client, runner)
    assert result["status"] == "succeeded" and runner.calls[-1] == inference["code"]
    assert node["component"]["code"] not in runner.calls
    assert result["result_json"]["pipeline"]["states"] == results["pipeline"]["states"]
    output = next(value for value in result["result_json"]["outputs"].values() if value.get("rows"))
    assert math.isfinite(output["rows"][0]["values"][target])
