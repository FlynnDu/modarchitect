# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 16:30
# @Author  : Codex
# @File    : test_tomato_paper_templates.py
"""验证论文启发模板的准确作物、指标、方法与可复跑研究链路。"""

from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

import test_design_api
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.persistence.study_template_crop_store import study_template_crop_scopes
from modarchitect.persistence.study_template_method_store import bundled_template_methods
from modarchitect.sample_datasets import sample_model_table
from modarchitect.study_templates import check_study_crop, check_study_methods, template, templates, template_view
from modarchitect.system_inputs import configure_input
from test_growth_research_catalog import confirm_template_collection
from test_design_api import AUTH, ROOT, SELECTION
from test_design_api import live_design_api  # noqa: F401
from test_research_runtime import BASE, WRITE, WORKER, ScientificRunner, calculate_next, profiles_file
from test_research_runtime import runtime_clients  # noqa: F401


TOMATO_TEMPLATES = {"tomato-morphology-fresh-mass"}


def test_tomato_paper_templates_are_available_without_replacing_existing_studies():
    """原有二十四套保留，新增一套番茄单株研究，环境因素复用同一配置。"""
    rows = {row["id"]: row for row in templates()}
    assert TOMATO_TEMPLATES <= rows.keys()
    assert len(rows) == 24


def variant(*, water=False):
    """水分是同一研究的合法配置变体，复用模板身份及全部通用规则。"""
    row = template("tomato-morphology-fresh-mass")
    definition = template_view(row, include_definition=True, for_adoption=True)["definition"]
    if water:
        extra = configure_input("sampling_indicator:substrate_water_content_observed@1.0.0", {}, "covariate")
        extra["requirement"]["interval_days"] = 1
        definition["variables"].append(extra["variable"])
        definition["collection_requirements"].append(extra["requirement"])
        definition["input_recipes"]["observations"]["variable_codes"].append(extra["variable"]["code"])
        definition["input_recipes"]["regression_config"]["value"]["features"].append(extra["variable"]["code"])
    return definition


def observations(definition):
    """每次采收用新样株号，固定同一模拟参考集合，不把采后测量称为无损。"""
    rows = []
    for day_index in range(6):
        day = (date(2025, 4, 1) + timedelta(days=day_index)).isoformat()
        for field_index, field in enumerate(("field-a", "field-b")):
            water = 0.2 + 0.01 * ((day_index + field_index) % 5)
            for plant in range(2):
                diameter = 4 + 0.15 * day_index + 0.2 * field_index + 0.05 * plant
                area = 1200 + 50 * (day_index % 3) + 30 * field_index + 60 * plant + 10 * day_index
                values = {"stem_diameter": diameter, "plant_leaf_area": float(area),
                          "substrate_water_content_observed": water,
                          "stem_leaf_fresh_mass": 2 * diameter + 0.04 * area + 100 * water}
                rows.append({"object": {"field_ref": field, "crop_code": "tomato", "season_ref": "season"},
                             "business_date": day,
                             "sample": {"kind": "plant", "point_ref": field + "-point",
                                        "sample_ref": "harvest-%s-%s-%s" % (day_index, field_index, plant),
                                        "variety_no": "simulated-tomato-variety"},
                             "values": {v["code"]: values[v["code"]] for v in definition["variables"]}})
    return {"columns": [{key: v[key] for key in ("code", "name", "unit")} for v in definition["variables"]], "rows": rows}


def test_exact_scope_reuses_sampling_components_and_rejects_wrong_crop_or_old_method():
    """番茄模板复用准确采样及扩展方法，单株目标不能变成面积干物质。"""
    row = template("tomato-morphology-fresh-mass")
    key = row["id"], row["sha256"]
    assert study_template_crop_scopes()[key] == ("tomato",)
    from components.extended_tabular.specs import SPECS

    assert set(bundled_template_methods()[key]) == ({(name + "_training", 2)
        for name in ("multivariate_linear", "random_forest", "xgboost", "gaussian_process")}
        | {(name + "_training", 1) for name in SPECS} | {("multivariate_linear_training", 3)})
    definition = variant(water=True)
    assert {r["unit_kind"] for r in definition["collection_requirements"]} == {"plant", "point"}
    target, = [v for v in definition["variables"] if v["role"] == "target"]
    assert target["code"] == "stem_leaf_fresh_mass" and target["unit"] == "g_plant"
    check_study_methods(definition, None)
    check_study_crop(definition)
    wrong = deepcopy(definition)
    wrong["crop_code"] = "potato"
    with pytest.raises(ValueError, match="not supported"):
        check_study_crop(wrong)
    wrong = deepcopy(definition)
    wrong["composition"]["nodes"][0]["component"]["revision"] = 1
    with pytest.raises(ValueError, match="does not allow"):
        check_study_methods(wrong, None)


@pytest.mark.parametrize("algorithm", ["multivariate_linear", "random_forest", "xgboost", "gaussian_process"])
def test_one_template_and_water_variant_train_save_predict_with_identical_reference_members(runtime_clients, algorithm):  # noqa: F811
    """两种配置均走正式接口与真实算法；相同参考摘要验证比较没有偷偷换样本。"""
    client, _ = runtime_clients
    metrics = []
    for water in (False, True):
        definition = variant(water=water)
        definition["composition"]["nodes"][0]["component"]["code"] = algorithm + "_training"
        confirm_template_collection(client, definition)
        table = observations(definition)
        saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                            json={"definition": definition, "data_kind": "synthetic"})
        assert saved.status_code == 200, saved.text
        saved = saved.json()
        body = {"design_id": saved["design_id"], "expected_revision": saved["revision"], "observations": table}
        preview = {"definition": definition, "operation": "train", "observations": table}
        denied_preview = client.post(BASE + "/check-execution", headers=WRITE, json=preview)
        assert denied_preview.status_code == 422 and "applied study" in denied_preview.json()["detail"]
        checked = client.post(BASE + "/check-execution", headers=WRITE, json={**preview, "data_kind": "synthetic"})
        assert checked.status_code == 200, checked.text
        assert checked.json()["can_execute"], checked.json()
        denied = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=body)
        assert denied.status_code == 422 and "applied study" in denied.json()["detail"]
        started = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                              json={**body, "data_kind": "synthetic"})
        assert started.status_code == 200, started.text
        completed, _ = calculate_next(client, ScientificRunner())
        assert completed["status"] == "succeeded", completed
        metric, = completed["result_json"]["metrics"]
        assert metric["status"] == "evaluated" and metric["rows"] == 8 and metric["coverage"] == 1
        metrics.append(metric)
        model = client.post(BASE + "/models", headers=WRITE,
                            json={"run_id": completed["run_id"], "name": "论文参考模拟模型"}).raise_for_status().json()
        features = set(definition["input_recipes"]["regression_config"]["value"]["features"])
        query = {"columns": [c for c in table["columns"] if c["code"] in features],
                 "rows": [{**r, "values": {c: r["values"][c] for c in features}} for r in table["rows"][-4:]]}
        client.post(BASE + "/predictions", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                    json={"model_id": model["model_id"], "observations": query, "data_kind": "synthetic"}).raise_for_status()
        runner = ScientificRunner()
        predicted, _ = calculate_next(client, runner)
        assert predicted["status"] == "succeeded" and runner.calls == [algorithm + "_predict"]
    assert metrics[0]["reference_sha256"] == metrics[1]["reference_sha256"]
    assert metrics[0]["paired_reference_sha256"] == metrics[1]["paired_reference_sha256"]


@pytest.fixture
def tomato(live_design_api, monkeypatch):  # noqa: F811
    """只模拟可信业务端的番茄对象授权，目录、事务和组件使用本项目真实实现。"""
    client, state = live_design_api
    original = test_design_api._candidate

    def candidate(ref, *, point):
        """沿用真实网关协议的对象结构，替换本例作物。"""
        row = original(ref, point=point)
        for unit in row["context"]["units"]:
            unit["crop_code"] = "tomato"
        return row

    monkeypatch.setattr(test_design_api, "_candidate", candidate)
    state["second_point"] = True
    return client


def applied_tomato(client, definition):
    """逐项声明本例每日采收，经保存、发布和实施绑定两块模拟授权地及采集点。"""
    confirm_template_collection(client, definition)
    for item in definition["collection_plan"]:
        if item.get("interval_days") is not None:
            item["interval_days"] = 1
    configuration = client.post(ROOT + "/configurations/draft", headers=AUTH, json=definition).raise_for_status().json()
    saved = client.post(ROOT + "/design-saves", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                        json={"configuration": configuration}).raise_for_status().json()
    published = client.post(ROOT + "/design-drafts/" + saved["design_id"] + "/publish", headers=AUTH,
                            json={"expected_revision": saved["revision"]}).raise_for_status().json()
    applied = client.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
        "design_version_id": published["design_version_id"], "observation_start": "2025-04-01", "observation_end": "2025-04-06",
        "fields": {"selection": {**SELECTION, "crop_code": "tomato"}, "field_refs": ["field-a", "field-b"]},
        "point_refs": ["field-a-point", "field-b-point"],
    })
    assert applied.status_code == 201, applied.text
    return ROOT + "/studies/" + applied.json()["study_id"]


def approved_tomato_fixture(monkeypatch):
    """仅当前测试模拟四条番茄关系完成规程审核，不升级真实目录的资格。"""
    original = CollectionCatalogStore.read
    keys = {"research_variable:%s@1.0.0" % code for code in ("stem_diameter", "plant_leaf_area", "stem_leaf_fresh_mass")}
    keys.add("sampling_indicator:substrate_water_content_observed@1.0.0")

    def read(store, selected=None):
        """仍读取实际数据库结果，只将本例选中的字段关系替换为模拟已审核。"""
        return [{**row, "state": "published", "eligible_for_new_plan": True}
                if row["crop_code"] == "tomato" and row["catalog_key"] in keys else row
                for row in original(store, selected)]

    monkeypatch.setattr(CollectionCatalogStore, "read", read)


def tomato_submission(row, rule):
    """把明确模拟的原始测量映射到任务约定字段，保留对象、时间及样本身份。"""
    sample = row["sample"]
    body = {"object": row["object"], "point_ref": sample["point_ref"], "variety_no": sample["variety_no"],
            "observations": [{"record_ref": "simulated-%s-%s" % (row["business_date"], sample["sample_ref"]),
                              "observed_at": row["business_date"] + "T09:30:00+08:00",
                              "evidence_refs": ["simulated-measurement-evidence"], "measurements": {
                                  item["field_code"]: {"value": row["values"][item["code"]], "unit": item["unit"]}
                                  for item in rule["indicators"]}}]}
    if rule["unit_kind"] == "plant":
        body["sample_ref"] = sample["sample_ref"]
    return body


def assert_bad_tomato_entry_is_atomic(client, study, task, body):
    """缺项、错量纲、错样本及越权均不能留下验收回执或日值，可用原幂等键补正。"""
    path = study + "/collection-tasks/" + task["task_id"]
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    invalid = []
    missing = deepcopy(body)
    del missing["observations"][0]["measurements"]["stem_leaf_fresh_mass"]
    invalid.append(missing)
    wrong_unit = deepcopy(body)
    wrong_unit["observations"][0]["measurements"]["plant_leaf_area"]["unit"] = "m2_m2"
    invalid.append(wrong_unit)
    negative = deepcopy(body)
    negative["observations"][0]["measurements"]["stem_leaf_fresh_mass"]["value"] = -1
    invalid.append(negative)
    invalid.extend([{**body, "point_ref": "field-b-point"}, {**body, "sample_ref": "another-plant"},
                    {**body, "variety_no": "another-variety"},
                    {**body, "object": {**body["object"], "crop_code": "potato"}}])
    for changed in invalid:
        response = client.post(path + "/submission", headers=headers, json=changed)
        assert response.status_code == 422, response.text
        current = client.get(path, headers=AUTH).raise_for_status().json()
        assert current["status"] == "pending" and current.get("submission") is None
        assert client.get(study + "/collection-data", headers=AUTH).json()["daily"] == []
    assert client.get(path, headers={**AUTH, "X-Enterprise-Delegation": "other-company"}).status_code == 404
    accepted = client.post(path + "/submission", headers=headers, json=body)
    assert accepted.status_code == 200, accepted.text
    assert client.post(path + "/submission", headers=headers, json=body).json() == accepted.json()


@pytest.mark.parametrize("water", [False, True])
def test_tomato_tasks_reject_unreviewed_or_incomplete_entries_then_freeze_train_and_predict(tomato, monkeypatch, tmp_path, water):
    """模拟资料经实际计划、任务、录入、封存、训练和预测，不用上传数值替代采集。"""
    client = tomato
    definition = variant(water=water)
    study = applied_tomato(client, definition)
    denied = client.post(study + "/collection-plan", headers=AUTH)
    assert denied.status_code == 422 and "not approved" in denied.json()["detail"], denied.text
    assert client.get(study + "/collection-plan", headers=AUTH).status_code == 404
    approved_tomato_fixture(monkeypatch)
    plan = client.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    assert client.get(study + "/collection-plan", headers=AUTH).raise_for_status().json() == plan
    assert {rule["interval_days"] for rule in plan["rules"]} == {1}, plan
    rules = {r["unit_kind"]: r for r in plan["rules"]}
    assert set(rules) == ({"plant", "point"} if water else {"plant"})
    assert set(rules["plant"]["form_contract"]["fields"]) == {"stem_diameter", "plant_leaf_area", "stem_leaf_fresh_mass"}
    table = observations(definition)
    delayed = None
    seen_points = set()
    for index, row in enumerate(table["rows"]):
        for kind, rule in rules.items():
            sample = row["sample"]
            identity = row["business_date"], sample["point_ref"]
            if kind == "point":
                if identity in seen_points:
                    continue
                seen_points.add(identity)
            order = {"rule_code": rule["rule_code"], "field_ref": row["object"]["field_ref"],
                     "point_ref": sample["point_ref"], "variety_no": sample["variety_no"],
                     "business_date": row["business_date"]}
            if kind == "plant":
                order["sample_ref"] = sample["sample_ref"]
            if index == 0 and kind == "plant":
                for changes in ({"point_ref": None}, {"point_ref": "field-b-point"}, {"sample_ref": None}):
                    assert client.post(study + "/collection-tasks", headers=AUTH, json={**order, **changes}).status_code == 422
            response = client.post(study + "/collection-tasks", headers=AUTH, json=order)
            assert response.status_code == 201, response.text
            task = response.json()
            path = study + "/collection-tasks/" + task["task_id"] + "/submission"
            body = tomato_submission(row, rule)
            if index == 0 and kind == "plant":
                assert_bad_tomato_entry_is_atomic(client, study, task, body)
            elif kind == "point" and delayed is None:
                delayed = path, body
            else:
                accepted = client.post(path, headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body)
                assert accepted.status_code == 200, accepted.text
    if water:
        incomplete = client.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
        assert incomplete.status_code == 422, incomplete.text
        path, body = delayed
        client.post(path, headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body).raise_for_status()
    frozen = client.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()
    content = client.get(study + "/datasets/" + frozen["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    assert len(content["observations"]["rows"]) == 24
    expected = {(r["business_date"], r["sample"]["sample_ref"]): r["values"] for r in table["rows"]}
    for row in content["observations"]["rows"]:
        assert row["values"] == expected[row["business_date"], row["sample"]["sample_ref"]]
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(Path(tmp_path) / "profiles.json")))
    started = client.post(study + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                          json={"dataset_snapshot_id": frozen["dataset_snapshot_id"], "operation": "train"})
    assert started.status_code == 202, started.text
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["status"] == "succeeded", completed
    assert completed["result_json"]["metrics"][0]["rows"] == 8
    model = client.post(study + "/models", headers=AUTH,
                        json={"run_id": completed["run_id"], "name": "模拟番茄模型"}).raise_for_status().json()
    features = set(definition["input_recipes"]["regression_config"]["value"]["features"])
    query = {"columns": [c for c in content["observations"]["columns"] if c["code"] in features],
             "rows": [{**r, "values": {c: r["values"][c] for c in features}} for r in content["observations"]["rows"][-4:]]}
    prediction = client.post(study + "/predictions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                             json={"model_id": model["model_id"], "observations": query})
    assert prediction.status_code == 202, prediction.text
    runner = ScientificRunner()
    predicted, _ = calculate_next(client, runner)
    assert predicted["status"] == "succeeded" and runner.calls == ["multivariate_linear_predict"]


@pytest.mark.parametrize("defect", ["field", "crop", "season", "point", "variety", "date", "missing", "duplicate"])
def test_tomato_point_water_pairs_only_to_the_exact_parent_context(defect):
    """父点背景不改变单株目标；任一身份、日期或覆盖不一致均禁止混配。"""
    definition = variant(water=True)
    row = observations(definition)["rows"][0]
    daily = [{"object": deepcopy(row["object"]), "business_date": row["business_date"],
              "variety_no": row["sample"]["variety_no"], "point_ref": row["sample"]["point_ref"],
              "sample_ref": row["sample"]["sample_ref"] if code != "substrate_water_content_observed" else None,
              "variable_code": code, "value": value, "submission_ids": ["simulated-accepted-receipt"]}
             for code, value in row["values"].items()]
    products = {"daily": daily, "issues": []}
    paired, _ = sample_model_table(definition, products)
    assert paired.model_dump(mode="json")["rows"][0]["values"] == row["values"]
    parent = next(item for item in daily if item["variable_code"] == "substrate_water_content_observed")
    if defect in {"field", "crop", "season"}:
        parent["object"][{"field": "field_ref", "crop": "crop_code", "season": "season_ref"}[defect]] = "another"
    elif defect in {"point", "variety", "date"}:
        parent[{"point": "point_ref", "variety": "variety_no", "date": "business_date"}[defect]] = (
            "2025-04-02" if defect == "date" else "another")
    elif defect == "missing":
        daily.remove(parent)
    else:
        daily.append(deepcopy(parent))
    with pytest.raises(ValueError, match="does not cover|More than one accepted"):
        sample_model_table(definition, products)
