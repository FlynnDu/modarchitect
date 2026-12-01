# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 19:55
# @Author  : Codex
# @File    : test_four_crop_acceptance.py
"""逐重点作物验收实际目录关系、采集回执、冻结资料与真实算法完整执行。"""

from copy import deepcopy
from datetime import date, timedelta
import json
import math
import os
from pathlib import Path
import subprocess
from uuid import uuid4

import pytest
import httpx

import test_design_api
from modarchitect.collection_forms import RESULT_ENTRY, LEGACY_ENTRY, entry_form, validate_form_record
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.study_templates import template, template_view
from modarchitect.system_inputs import configure_input
from test_collection_form_matrix import _value
from test_design_api import AUTH, ROOT, SELECTION
from test_design_api import live_design_api  # noqa: F401
from test_growth_research_catalog import confirm_template_collection
from test_milestone_acceptance import _profiles, _train_and_predict
from test_research_methods import DIRECTORY
from test_research_runtime import BASE, WORKER, ScientificRunner, calculate_next, profiles_file
from test_research_runtime import runtime_clients  # noqa: F401
from test_sigmoid_curves import observations as curve_observations
from test_tomato_paper_templates import observations as tomato_observations, variant
from qualified_collection_fixtures import published_automatic

PROJECT = Path(__file__).parents[1]
CROPS = ("potato", "sugarbeet", "maize", "tomato")
TABULAR = ("multivariate_linear", "random_forest", "xgboost", "gaussian_process")


def report(name: str, value: dict) -> None:
    """显式要求时保存非敏感工程证据，不写业务凭据或用户资料。"""
    if folder := os.getenv("MODARCHITECT_ACCEPTANCE_REPORT_DIR"):
        Path(folder, "four-crops-%s.json" % name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def crop_gateway(monkeypatch, state: dict, crop: str) -> None:
    """只模拟可信业务授权端的作物上下文，服务端对象校验继续真实执行。"""
    original = test_design_api._candidate

    def candidate(ref, *, point):
        """两个地块各含一个真实声明的采集点，不接受客户端伪造归属。"""
        row = original(ref, point=point)
        for unit in row["context"]["units"]:
            unit["crop_code"] = crop
        return row

    monkeypatch.setattr(test_design_api, "_candidate", candidate)
    state["second_point"] = True


def adopt_methods(client, definitions: list[dict], methods: list[dict]) -> list[dict]:
    """复用实际页面方法替换器，以同一合同处理输入、默认参数和成果。"""
    records = client.get("/api/v1/model-center/components", params={"page_size": 100}).raise_for_status().json()["items"]
    result = subprocess.run(["node", str(PROJECT / "tests/milestone_methods.mjs")],
                            input=json.dumps({"templates": definitions, "methods": methods, "records": records}),
                            text=True, encoding="utf-8", capture_output=True, check=True, cwd=PROJECT)
    return json.loads(result.stdout)


def organ_case(crop: str) -> tuple[dict, dict]:
    """复用已有指标建立测试组合，收获器官与单位按作物分别选择。"""
    if crop == "tomato":
        plan = variant(water=True)
        return plan, tomato_observations(plan)
    selected = {
        "potato": (["agb_kg_ha@1.1.0"], ["tuber_dm_kg_ha@1.1.0"]),
        "sugarbeet": (["storage_root_fresh_mass_kg@1.0.0"], ["storage_root_dry_mass_kg@1.0.0"]),
        "maize": (["height_cm@1.0.0", "canopy_cover@1.1.0"], ["agb_kg_ha@1.1.0"]),
    }
    features, targets = selected[crop]
    plan = json.loads((PROJECT / "modarchitect/web/designer/system-study.json").read_bytes())["definition"]
    inputs = [configure_input("sampling_indicator:" + key, {}, "target" if key in targets else "covariate")
              for key in (*features, *targets)]
    feature_codes, target_codes = [[key.split("@")[0] for key in group] for group in (features, targets)]
    plan.update(schema_version="1.5", crop_code=crop, name="四作物采集链模拟验收：" + crop,
                question="检验原始采集证据能否按准确作物和样本尺度进入模型，不作为田间精度结论。",
                variables=[item["variable"] for item in inputs], collection_requirements=[item["requirement"] for item in inputs])
    plan["input_recipes"]["observations"]["variable_codes"] = feature_codes + target_codes
    plan["input_recipes"]["regression_config"] = {"kind": "configuration", "value": {"features": feature_codes, "targets": target_codes},
                                                 "runtime_fields": {"training_end": "training_holdout_cutoff_date"}}
    plan["evaluation"]["target_codes"] = target_codes
    rows = []
    for day in range(8):
        for field_index, field in enumerate(("field-a", "field-b")):
            for sample_index in range(2):
                biomass = 500 + 30 * day + 13 * field_index + 7 * sample_index
                fresh = 5 + day + 0.5 * field_index + 0.2 * sample_index
                height, cover = 20 + day * 2 + 3 * field_index, 0.1 + 0.02 * ((day + field_index) % 3)
                values = {"potato": {"agb_kg_ha": biomass, "tuber_dm_kg_ha": biomass * 0.5 + 5},
                          "sugarbeet": {"storage_root_fresh_mass_kg": fresh, "storage_root_dry_mass_kg": fresh * 0.2},
                          "maize": {"height_cm": height, "canopy_cover": cover, "agb_kg_ha": height * 10 + cover * 100 + sample_index * 5}}[crop]
                rows.append({"object": {"field_ref": field, "crop_code": crop, "season_ref": "season"},
                             "business_date": (date(2025, 4, 1) + timedelta(days=day)).isoformat(), "values": values,
                             "sample": {"kind": "quadrat", "point_ref": field + "-point", "variety_no": "simulated-" + crop,
                                        "sample_ref": "harvest-%s-%s-%s" % (field_index, day, sample_index)}})
    return plan, {"columns": [{**{key: v[key] for key in ("code", "name", "unit")}, "value_kind": "observed"}
                              for v in plan["variables"]], "rows": rows}


def approved_fixture(monkeypatch, crop: str, plan: dict) -> None:
    """只模拟本例所选准确字段的审核，不提升其它作物或来源的执行资格。"""
    keys = {"%s:%s@%s" % (b["kind"], b["code"], b["definition_version"])
            for rule in plan["collection_requirements"] if (b := rule.get("catalog_binding"))}
    original = CollectionCatalogStore.read

    def read(store, selected=None):
        """保留实际库查询、字段和映射，只替换尚未提供的业务发布审核状态。"""
        return [{**row, "state": "published", "eligible_for_new_plan": True}
                if row["crop_code"] == crop and row["catalog_key"] in keys and row["field_code"] else published_automatic(row)
                for row in original(store, selected)]

    monkeypatch.setattr(CollectionCatalogStore, "read", read)


def potato_stage_fixture(monkeypatch) -> None:
    """用明确模拟的 MLGrowth HTTP 响应补齐块茎形成期前置条件，领域校验不替换。"""
    original = httpx.get

    def get(url, *arguments, **keywords):
        """按准确作物路径供给阶段，播种与块茎形成保持不同语义。"""
        if str(url).endswith("/api/crops/potato/variety-template"):
            return httpx.Response(200, request=httpx.Request("GET", url), json={
                "crop_code": "potato", "template_version": "simulated-stages.1", "template_sha256": "a" * 64,
                "stages": {"crop_observation_stages_status": "approved", "crop_observation_stages": [
                    {"code": "sowing", "name": "播种期", "kind": "management_event"},
                    {"code": "tuber_formation", "name": "块茎形成期", "bbch_code": "40"}]}})
        return original(url, *arguments, **keywords)

    monkeypatch.setattr(httpx, "get", get)


def apply_study(client, plan: dict, end: str) -> str:
    """为逐日采集验收显式配置每个人工项，再正式保存发布并核对必填点位。"""
    confirm_template_collection(client, plan)
    for item in plan["collection_plan"]:
        if item.get("interval_days") is not None:
            item["interval_days"] = 1
    if any(r["variable_code"] == "tuber_dm_kg_ha" and r["unit_kind"] == "quadrat" for r in plan["collection_requirements"]):
        for item in plan["collection_plan"]:
            item["growth_stages"] = {"mode": "selected", "template_sha256": "a" * 64, "stage_codes": ["tuber_formation"]}
        wrong = deepcopy(plan)
        wrong["collection_plan"][0]["growth_stages"]["stage_codes"] = ["sowing"]
        invalid_file = client.post(ROOT + "/configurations/draft", headers=AUTH, json=wrong).raise_for_status().json()
        rejected = client.post(ROOT + "/design-saves", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                               json={"configuration": invalid_file})
        assert rejected.status_code == 422 and "growth stages" in rejected.json()["detail"], rejected.text
    configuration = client.post(ROOT + "/configurations/draft", headers=AUTH, json=plan).raise_for_status().json()
    saved = client.post(ROOT + "/design-saves", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                        json={"configuration": configuration}).raise_for_status().json()
    published = client.post(ROOT + "/design-drafts/" + saved["design_id"] + "/publish", headers=AUTH,
                            json={"expected_revision": saved["revision"]}).raise_for_status().json()
    body = {"design_version_id": published["design_version_id"], "observation_start": "2025-04-01", "observation_end": end,
            "fields": {"selection": {**SELECTION, "crop_code": plan["crop_code"]}, "field_refs": ["field-a", "field-b"]}}
    assert client.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body).status_code == 422
    body["point_refs"] = ["field-a-point", "field-b-point"]
    response = client.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body)
    assert response.status_code == 201, response.text
    return ROOT + "/studies/" + response.json()["study_id"]


def submission(row: dict, rule: dict, entry_format: str = LEGACY_ENTRY) -> dict:
    """从明确模拟真值准备真实表单要求的原始测量，派生干物质不直接上传。"""
    if entry_format == RESULT_ENTRY:
        return {"entry_format": RESULT_ENTRY, "object": row["object"], "point_ref": row["sample"]["point_ref"],
                "sample_ref": row["sample"]["sample_ref"] if rule["unit_kind"] != "point" else None,
                "variety_no": row["sample"]["variety_no"], "observations": [{"record_ref": "simulated-result",
                    "observed_at": row["business_date"] + "T09:30:00+08:00", "evidence_refs": [], "context": {},
                    "measurements": {item["field_code"]: {"value": row["values"][item["code"]], "unit": item["unit"]}
                                     for item in rule["indicators"]}}]}
    raw, context = {}, {}
    fields = {item["field_code"]: row["values"][item["code"]] for item in rule["indicators"]}
    for code, field in rule["form_contract"]["fields"].items():
        if code in rule["form_contract"]["calculations"]:
            continue
        if field["unit"] is None:
            context[code] = row["sample"]["sample_ref"]
        else:
            raw[code] = {"value": fields.get(code, _value(field["schema"])), "unit": field["unit"]}
    if "sampled_area_m2" in raw:
        raw["sampled_area_m2"]["value"] = 1.0
    if "tuber_dm_kg_ha_quadrat" in fields:
        for code, value in {"tuber_fresh_mass_kg": fields["tuber_dm_kg_ha_quadrat"] / 2000,
                            "tuber_sample_fresh_mass_g": 50.0, "tuber_sample_dry_mass_g": 10.0}.items():
            raw[code]["value"] = value
    actual, _ = validate_form_record(rule["form_contract"], raw, context)
    assert all(math.isclose(actual[code], value, rel_tol=1e-12) for code, value in fields.items())
    body = {"object": row["object"], "point_ref": row["sample"]["point_ref"], "variety_no": row["sample"]["variety_no"],
            "observations": [{"record_ref": "simulated-%s-%s" % (row["business_date"], row["sample"]["sample_ref"]),
                              "observed_at": row["business_date"] + "T09:30:00+08:00", "measurements": raw,
                              "context": context, "evidence_refs": ["simulated-original-measurement"]}]}
    if rule["unit_kind"] != "point":
        body["sample_ref"] = row["sample"]["sample_ref"]
    return body


def reject_bad_entries(client, study: str, task: dict, body: dict, rule: dict) -> int:
    """每种错误均保持待办状态和空日值；失败后原幂等键可用于合法补正。"""
    path = study + "/collection-tasks/" + task["task_id"]
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    fields = list(body["observations"][0]["measurements"])
    invalid = []
    for code in fields:
        missing = deepcopy(body)
        del missing["observations"][0]["measurements"][code]
        invalid.append(missing)
    for code in body["observations"][0]["context"]:
        missing = deepcopy(body)
        del missing["observations"][0]["context"][code]
        invalid.append(missing)
    for constraint in rule["form_contract"]["validation_rules"]:
        if constraint.get("rule") == "lte":
            changed = deepcopy(body)
            values = changed["observations"][0]["measurements"]
            values[constraint["left"]]["value"] = values[constraint["right"]]["value"] + 1
            invalid.append(changed)
    unknown = deepcopy(body)
    unknown["observations"][0]["measurements"]["undeclared_field"] = {"value": 1.0, "unit": "mm"}
    invalid.append(unknown)
    for code in rule["form_contract"]["calculations"]:
        direct = deepcopy(body)
        direct["observations"][0]["measurements"][code] = {"value": 1.0, "unit": rule["form_contract"]["fields"][code]["unit"]}
        invalid.append(direct)
    for value in (-1e30, True, "NaN", None):
        changed = deepcopy(body)
        changed["observations"][0]["measurements"][fields[0]]["value"] = value
        invalid.append(changed)
    wrong = deepcopy(body)
    wrong["observations"][0]["measurements"][fields[0]]["unit"] = "wrong_unit"
    invalid.append(wrong)
    if len(fields) > 1:
        split = deepcopy(body)
        split["observations"].append(deepcopy(split["observations"][0]))
        for index, row in enumerate(split["observations"]):
            row["record_ref"] += str(index)
            del row["measurements"][fields[index]]
        invalid.append(split)
    invalid.extend([{**body, "point_ref": "field-b-point"}, {**body, "variety_no": "wrong-variety"},
                    {**body, "object": {**body["object"], "crop_code": "unrelated-crop"}},
                    {**body, "object": {**body["object"], "season_ref": "unrelated-season"}},
                    {**body, "object": {**body["object"], "field_ref": "field-b"}}])
    if "sample_ref" in body:
        invalid.append({**body, "sample_ref": "another-sample"})
    for changed in invalid:
        response = client.post(path + "/submission", headers=headers, json=changed)
        assert response.status_code == 422, response.text
        current = client.get(path, headers=AUTH).raise_for_status().json()
        assert current["status"] == "pending" and current["submission"] is None
        assert client.get(study + "/collection-data", headers=AUTH).json()["daily"] == []
    assert client.get(path, headers={**AUTH, "X-Enterprise-Delegation": "other-company"}).status_code == 404
    accepted = client.post(path + "/submission", headers=headers, json=body).raise_for_status().json()
    assert client.post(path + "/submission", headers=headers, json=body).json() == accepted
    return len(invalid)


def collection_cycle(client, monkeypatch, tmp_path, crop: str, definition: dict, table: dict, method: str, entry_format: str = LEGACY_ENTRY) -> dict:
    """把真实任务回执逐行追到冻结数据、算法训练、保存状态及无标签独立预测。"""
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    methods = _profiles(client)
    [selected] = [item for item in methods if item["component"]["code"] == method]
    [configured] = adopt_methods(client, [{"id": "focused-" + crop, "definition": definition}], [selected])
    assert "configuration_error" not in configured, configured
    definition = configured["definition"]
    for rule in definition["collection_requirements"]:
        rule["interval_days"] = 1
    if any(r["variable_code"] == "tuber_dm_kg_ha" for r in definition["collection_requirements"]):
        potato_stage_fixture(monkeypatch)
    study = apply_study(client, definition, max(row["business_date"] for row in table["rows"]))
    unreviewed = client.post(study + "/collection-plan", headers=AUTH)
    assert unreviewed.status_code == 422 and "not approved" in unreviewed.json()["detail"], unreviewed.text
    approved_fixture(monkeypatch, crop, definition)
    plan = client.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    assert {rule["interval_days"] for rule in plan["rules"]} == {1}, plan
    seen, delayed, task_ids, rejected = set(), None, [], 0
    for row in table["rows"]:
        for rule in plan["rules"]:
            sample = row["sample"]
            identity = rule["rule_code"], row["business_date"], sample["point_ref"], None if rule["unit_kind"] == "point" else sample["sample_ref"]
            if identity in seen:
                continue
            seen.add(identity)
            order = {"rule_code": rule["rule_code"], "field_ref": row["object"]["field_ref"], "point_ref": sample["point_ref"],
                     "variety_no": sample["variety_no"], "business_date": row["business_date"]}
            if rule["unit_kind"] != "point":
                order["sample_ref"] = sample["sample_ref"]
            if rule.get("growth_stages"):
                order["growth_stage"] = {"code": "tuber_formation", "evidence_ref": "simulated-stage-observation"}
            if not task_ids:
                for change in ({"point_ref": None}, {"point_ref": "field-b-point"}, {"business_date": "2025-03-31"}):
                    assert client.post(study + "/collection-tasks", headers=AUTH, json={**order, **change}).status_code == 422
                if rule.get("growth_stages"):
                    for stage in (None, {"code": "sowing", "evidence_ref": "simulated-sowing"}):
                        assert client.post(study + "/collection-tasks", headers=AUTH, json={**order, "growth_stage": stage}).status_code == 422
            response = client.post(study + "/collection-tasks", headers=AUTH, json=order)
            assert response.status_code == 201, response.text
            task = response.json()
            task_ids.append(task["task_id"])
            body = submission(row, rule, entry_format)
            path = study + "/collection-tasks/" + task["task_id"] + "/submission"
            if len(task_ids) == 1:
                rejected += reject_bad_entries(client, study, task, body, {**rule, "form_contract": entry_form(rule, entry_format)})
            elif delayed is None:
                delayed = path, body
            else:
                client.post(path, headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body).raise_for_status()
    incomplete = client.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
    assert incomplete.status_code == 422, incomplete.text
    path, body = delayed
    client.post(path, headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body).raise_for_status()
    frozen = client.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()
    snapshot_path = study + "/datasets/" + frozen["dataset_snapshot_id"]
    dataset = client.get(snapshot_path, headers=AUTH).raise_for_status().json()
    observations = dataset["observations"]
    def identity(row: dict) -> tuple:
        """比较完整对象日样本，避免同日不同样方被合并。"""
        return row["object"]["field_ref"], row["business_date"], row["sample"]["sample_ref"]
    expected = {identity(row): row["values"] for row in table["rows"]}
    assert len(observations["rows"]) == len(expected)
    for row in observations["rows"]:
        assert row["values"].keys() == expected[identity(row)].keys()
        assert all(math.isclose(v, expected[identity(row)][k], rel_tol=1e-12) for k, v in row["values"].items())
    assert client.post(study + "/datasets", headers=AUTH, json={"observations": observations}).status_code == 422
    started = client.post(study + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                          json={"dataset_snapshot_id": frozen["dataset_snapshot_id"], "operation": "train"})
    assert started.status_code == 202, started.text
    runner = ScientificRunner()
    completed, _ = calculate_next(client, runner)
    assert completed["status"] == "succeeded", completed
    assert all(m["status"] == "evaluated" and m["rows"] > 0 for m in completed["result_json"]["metrics"])
    model = client.post(study + "/models", headers=AUTH, json={"run_id": completed["run_id"], "name": "重点作物模拟验收"}).raise_for_status().json()
    features = set(next(r["value"]["features"] for r in definition["input_recipes"].values() if r["kind"] == "configuration"))
    query = {"columns": [c for c in observations["columns"] if c["code"] in features],
             "rows": [{**r, "values": {k: v for k, v in r["values"].items() if k in features}} for r in observations["rows"][-4:]]}
    bad = deepcopy(query)
    bad["rows"][0]["sample"]["point_ref"] = "unselected-point"
    assert client.post(study + "/predictions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                       json={"model_id": model["model_id"], "observations": bad}).status_code == 422
    response = client.post(study + "/predictions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                           json={"model_id": model["model_id"], "observations": query})
    assert response.status_code == 202, response.text
    runner.calls.clear()
    predicted, _ = calculate_next(client, runner)
    assert predicted["status"] == "succeeded", predicted
    assert runner.calls == [method.removesuffix("_training") + "_predict"]
    assert client.get(snapshot_path, headers=AUTH).json() == dataset
    return {"crop": crop, "method": method, "status": "passed_simulated_collection_chain", "tasks": len(task_ids),
            "dataset_rows": len(expected), "invalid_entries_rejected": rejected, "pending_task_blocks_dataset": True,
            "frozen_dataset_unchanged": True, "prediction_components": runner.calls,
            "form_fields": [{"unit_kind": r["unit_kind"], "fields": list(r["form_contract"]["fields"])} for r in plan["rules"]]}


@pytest.mark.parametrize("crop", CROPS)
@pytest.mark.parametrize("algorithm", TABULAR)
def test_each_crop_raw_collection_freezes_trains_and_predicts(live_design_api, monkeypatch, tmp_path, crop, algorithm):  # noqa: F811
    """每种作物的器官和采样关系逐算法走完整任务链，原始依赖不能漏填。"""
    client, state = live_design_api
    crop_gateway(monkeypatch, state, crop)
    definition, table = organ_case(crop)
    proof = collection_cycle(client, monkeypatch, tmp_path, crop, definition, table, algorithm + "_training")
    report("collection-%s-%s" % (crop, algorithm), proof)


@pytest.mark.parametrize("crop", CROPS[:3])
@pytest.mark.parametrize("algorithm", ("gompertz", "richards"))
def test_new_curves_train_from_actual_point_task_receipts(live_design_api, monkeypatch, tmp_path, crop, algorithm):  # noqa: F811
    """新增曲线不能只验上传表格，三种获准作物均从点位任务回执形成模型。"""
    client, state = live_design_api
    crop_gateway(monkeypatch, state, crop)
    definition = template_view(template("canopy-lai-proxy"), include_definition=True, for_adoption=True)["definition"]
    definition["crop_code"] = crop
    table = curve_observations(algorithm)
    for row in table["rows"]:
        field = "field-a" if row["sample"]["point_ref"] == "p1" else "field-b"
        row["object"] = {"field_ref": field, "crop_code": crop, "season_ref": "season"}
        row["sample"] = {"kind": "point", "point_ref": field + "-point", "sample_ref": field + "-point", "variety_no": "simulated-" + crop}
        row["business_date"] = row["business_date"].replace("2026-05", "2025-04")
    proof = collection_cycle(client, monkeypatch, tmp_path, crop, definition, table, algorithm + "_curve_training")
    report("collection-%s-%s" % (crop, algorithm), proof)


@pytest.mark.parametrize("crop", CROPS)
def test_every_supported_template_and_method_executes_for_each_focus_crop(runtime_clients, crop):  # noqa: F811
    """逐作物实际执行所有获准模板/方法组合，不以另一种作物运行替代。"""
    client, _ = runtime_clients
    methods = _profiles(client)
    listing = client.get(BASE + "/study-templates").raise_for_status().json()["items"]
    results = []
    for item in listing:
        if crop not in {c["crop_code"] for c in item["crop_policy"]["crops"]}:
            continue
        detail = client.get(BASE + "/study-templates/" + item["id"], params={"sha256": item["sha256"]}).raise_for_status().json()
        scoped = client.get(DIRECTORY, params={"template_id": item["id"], "template_sha256": item["sha256"]}).raise_for_status().json()
        allowed = [m for m in methods if m["component"] in scoped["allowed_methods"]]
        detail["definition"]["crop_code"] = crop
        for candidate in adopt_methods(client, [detail], allowed):
            assert "configuration_error" not in candidate, candidate
            definition = candidate["definition"]
            confirm_template_collection(client, definition)
            proof = _train_and_predict(client, definition)
            results.append({"template": item["id"], "sha256": item["sha256"], "method": candidate["method"], **proof})
    assert results
    report("templates-" + crop, {"crop": crop, "evidence_kind": "synthetic_engineering_acceptance", "results": results})


@pytest.mark.parametrize(("crop", "unrelated"), [
    ("potato", "storage_root_dry_mass_kg@1.0.0"), ("sugarbeet", "tuber_dm_kg_ha@1.1.0"),
    ("maize", "storage_root_dry_mass_kg@1.0.0"), ("tomato", "tuber_dm_kg_ha@1.1.0"),
])
def test_crop_organ_identity_cannot_be_replaced_by_numeric_compatibility(runtime_clients, crop, unrelated):  # noqa: F811
    """数值算法可以共用，块茎与储藏根等表单字段不能跨作物借用。"""
    client, _ = runtime_clients
    key = "sampling_indicator:" + unrelated
    offered = client.get("/api/v1/model-center/crop-types/" + crop + "/collection-indicators").raise_for_status().json()
    assert key not in offered["selectable_keys"]
    resolved = client.post("/api/v1/model-center/collection-items/resolve", json={
        "crop_code": crop, "indicators": [{"key": key}],
    }).raise_for_status().json()
    assert [entry["key"] for entry in resolved["unresolved"]] == [key]
    assert not [item for category in resolved["categories"] for item in category["items"]]


@pytest.mark.parametrize("crop", CROPS)
def test_final_results_freeze_train_and_predict_for_four_crops(live_design_api, monkeypatch, tmp_path, crop):  # noqa: F811
    """最终指标无原始依赖或证据引用即可归档构表，任务身份及训练复用保持完整。"""
    client, state = live_design_api
    crop_gateway(monkeypatch, state, crop)
    definition, table = organ_case(crop)
    proof = collection_cycle(client, monkeypatch, tmp_path, crop, definition, table, "multivariate_linear_training", RESULT_ENTRY)
    assert proof["pending_task_blocks_dataset"] and proof["frozen_dataset_unchanged"]
    report("direct-result-" + crop, proof)
