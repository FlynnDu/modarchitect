# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 23:45
# @Author  : Codex
# @File    : test_collection_sample_contracts.py
"""用明确的模拟资料验收样方派生、样本身份及表单质量闭环。"""

from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
from uuid import uuid4

import pytest

from components.chain_tables import read_table
from modarchitect.collection_forms import freeze_form, validate_form_record
from modarchitect.datasets import assemble_tables, SourceCoverageMissing
from modarchitect.system_inputs import configure_input
from modarchitect.sample_datasets import target_sampling_kind, validate_sampling_pairing
from test_collection_tasks_api import _actual_values, _approved_for_test, _order, _study
from test_collection_tasks_api import maize  # noqa: F401
from test_design_api import AUTH, live_design_api  # noqa: F401
from test_research_runtime import BASE, WRITE, WORKER, ScientificRunner, calculate_next, profiles_file
from test_research_runtime import runtime_clients  # noqa: F401
from test_growth_research_catalog import confirm_template_collection


def test_field_source_pairs_to_each_actual_sample_without_cross_date_filling():
    """真实来源保持地块尺度，仅配到同地块同日期的采样对象，拒绝混尺度缺列。"""
    obj = {"field_ref": "simulated-field", "crop_code": "maize", "season_ref": "simulated-season"}
    source = {"columns": [{"code": "rain", "name": "rain", "unit": "mm", "value_kind": "estimated"}],
              "rows": [{"object": obj, "business_date": "2025-04-01", "values": {"rain": 3}}]}
    sampled = {"columns": [{"code": "biomass", "name": "biomass", "unit": "kg_ha", "value_kind": "observed"}],
               "rows": [{"object": obj, "business_date": "2025-04-01", "values": {"biomass": value},
                         "sample": {"kind": "quadrat", "point_ref": "point", "sample_ref": name, "variety_no": "variety"}}
                        for name, value in (("a", 100), ("b", 200))]}
    paired = assemble_tables([source], base=sampled)
    assert [row["values"] for row in paired["rows"]] == [{"rain": 3, "biomass": 100}, {"rain": 3, "biomass": 200}]
    wrong = deepcopy(source)
    wrong["rows"][0]["business_date"] = "2025-04-02"
    with pytest.raises(SourceCoverageMissing):
        assemble_tables([wrong], base=sampled)
    with pytest.raises(SourceCoverageMissing):
        assemble_tables([source, sampled])
    with pytest.raises(ValueError, match="sampling identity"):
        read_table({**sampled, "source_sha256": ["a" * 64]})
    with pytest.raises(ValueError, match="different sampling scales"):
        target_sampling_kind({"evaluation": {"target_codes": ["lai", "biomass"]}, "collection_requirements": [
            {"variable_code": "lai", "unit_kind": "field_season"}, {"variable_code": "biomass", "unit_kind": "quadrat"},
        ]})
    with pytest.raises(ValueError, match="sampling-scale transformation"):
        validate_sampling_pairing({"evaluation": {"target_codes": ["biomass"]}, "input_recipes": {
            "observations": {"kind": "observations", "variable_codes": ["biomass", "height"]}}, "collection_requirements": [
            {"variable_code": "biomass", "unit_kind": "field_season"}, {"variable_code": "height", "unit_kind": "plant"},
        ]})


def test_workspace_cannot_replace_applied_sampling_scope_with_uploaded_values(runtime_clients):  # noqa: F811
    """私人入口仅允许显式模拟的采样算法验收，实测必须经实际研究实例。"""
    client, _ = runtime_clients
    path = Path(__file__).resolve().parents[1] / "modarchitect/web/designer/system-study.json"
    plan = json.loads(path.read_bytes())["definition"]
    configured = [configure_input("sampling_indicator:height_cm@1.0.0", {}, "covariate"),
                  configure_input("sampling_indicator:canopy_cover@1.1.0", {}, "target")]
    plan.update(schema_version="1.5", crop_code="maize", variables=[item["variable"] for item in configured],
                collection_requirements=[item["requirement"] for item in configured])
    plan["composition"]["nodes"][-1]["component"]["revision"] = 2
    plan["input_recipes"]["observations"]["variable_codes"] = ["height_cm", "canopy_cover"]
    plan["input_recipes"]["regression_config"] = {"kind": "configuration", "value": {
        "features": ["height_cm"], "targets": ["canopy_cover"]},
        "runtime_fields": {"training_end": "training_holdout_cutoff_date"}}
    plan["evaluation"]["target_codes"] = ["canopy_cover"]
    confirm_template_collection(client, plan)
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": plan}).raise_for_status().json()
    table = {"columns": [{**{key: item["variable"][key] for key in ("code", "name", "unit")}, "value_kind": "observed"}
                          for item in configured],
             "rows": [{"object": {"field_ref": "simulated-field", "crop_code": "maize", "season_ref": "simulated-season"},
                       "business_date": (date(2025, 4, 1) + timedelta(days=index)).isoformat(),
                       "sample": {"kind": "point", "point_ref": point, "sample_ref": point, "variety_no": "simulated-variety"},
                       "values": {"height_cm": 10 + index, "canopy_cover": 0.5}}
                      for index in range(8) for point in ("simulated-a", "simulated-b")]}
    body = {"design_id": saved["design_id"], "expected_revision": saved["revision"], "observations": table}
    denied = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=body)
    assert denied.status_code == 422 and "applied study" in denied.json()["detail"]
    allowed = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                          json={**body, "data_kind": "synthetic"})
    assert allowed.status_code == 200, allowed.text
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["status"] == "succeeded"


def _tuber_form():
    """采用实际表单和计算式，模拟同一编号样方的鲜干重证据。"""
    return freeze_form("manual_obs_potato", "2026-11-25.draft.6", "quadrat",
                       [{"field_code": "tuber_dm_kg_ha_quadrat"}], [
                           {"when": {"any_present": ["tuber_sample_dry_mass_g"]},
                            "require": ["tuber_sample_ref", "tuber_sample_fresh_mass_g"]},
                           {"rule": "lte", "left": "tuber_sample_dry_mass_g",
                            "right": "tuber_sample_fresh_mass_g", "when_present": True},
                       ])


def test_quadrat_dry_matter_is_computed_from_same_sample_weights_and_area():
    """独立已知质量关系得到 12500 kg/ha，不能直接提交派生结果替代原始称重。"""
    form = _tuber_form()
    weights = {"tuber_fresh_mass_kg": {"value": 10.0, "unit": "kg"},
               "tuber_sample_fresh_mass_g": {"value": 400.0, "unit": "g"},
               "tuber_sample_dry_mass_g": {"value": 100.0, "unit": "g"},
               "sampled_area_m2": {"value": 2.0, "unit": "m2"}}
    context = {"tuber_sample_ref": "simulated-paired-sample-a"}
    values, raw = validate_form_record(form, weights, context)
    assert values["tuber_dm_kg_ha_quadrat"] == 12500.0 and raw == weights
    invalid = []
    for field, value in (("sampled_area_m2", 0), ("tuber_sample_dry_mass_g", 500)):
        changed = deepcopy(weights)
        changed[field]["value"] = value
        invalid.append((changed, context))
    invalid.extend([(weights, {}), ({"tuber_dm_kg_ha_quadrat": {"value": 12500, "unit": "kg_ha"}}, context)])
    for measurement, evidence in invalid:
        with pytest.raises(ValueError):
            validate_form_record(form, measurement, evidence)


def test_distinct_quadrats_at_one_point_have_separate_tasks_and_receipts(maize, monkeypatch):  # noqa: F811
    """模拟审核后同一点两个样方独立下单，不能互换样本、漏面积或覆盖验收资料。"""
    study = _study(maize, ["height_cm"], ["agb_kg_ha"], points=["field-a-point", "field-b-point"],
                   indicator_versions={"agb_kg_ha": "1.1.0"})
    _approved_for_test(monkeypatch)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    rule = next(row for row in plan["rules"] if row["unit_kind"] == "quadrat")
    assert "sampled_area_m2" in rule["form_contract"]["fields"]
    path = study + "/collection-tasks"
    base = _order(rule, point_ref="field-a-point")
    assert maize.post(path, headers=AUTH, json=base).status_code == 422
    first, second = [maize.post(path, headers=AUTH, json={**base, "sample_ref": sample}).raise_for_status().json()
                     for sample in ("simulated-quadrat-a", "simulated-quadrat-b")]
    assert first["task_id"] != second["task_id"]
    assert maize.post(path, headers=AUTH, json={**base, "sample_ref": "simulated-quadrat-a"}).json() == first
    body = {**_actual_values(agb_kg_ha_quadrat=(840, "kg_ha")),
            "point_ref": "field-a-point", "sample_ref": "simulated-quadrat-a"}
    submit = path + "/" + first["task_id"] + "/submission"
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    assert maize.post(submit, headers=headers, json=body).status_code == 422
    body["observations"][0]["measurements"]["sampled_area_m2"] = {"value": 1.0, "unit": "m2"}
    assert maize.post(submit, headers=headers, json={**body, "sample_ref": "simulated-quadrat-b"}).status_code == 422
    response = maize.post(submit, headers=headers, json=body)
    assert response.status_code == 200, response.text
    accepted = response.json()
    assert accepted["status"] == "completed"
    assert maize.get(path + "/" + second["task_id"], headers=AUTH).json()["status"] == "pending"
    [daily] = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()["daily"]
    assert daily["sample_ref"] == "simulated-quadrat-a" and daily["unit_kind"] == "quadrat"


@pytest.mark.parametrize(("kind", "target", "version"), [
    ("point", "canopy_cover", "1.1.0"), ("plant", "ear_height_cm", "1.0.0"),
    ("quadrat", "agb_kg_ha", "1.1.0"),
])
@pytest.mark.parametrize("algorithm", ["multivariate_linear", "random_forest", "xgboost", "gaussian_process"])
def test_sample_tasks_form_dataset_train_and_predict_without_collapsing_samples(
        maize, monkeypatch, tmp_path, kind, target, version, algorithm):  # noqa: F811
    """模拟业务数据经全部正式入口形成真实算法模型，保持点、单株及样方身份。"""
    sample_cycle(maize, monkeypatch, tmp_path, kind, target, version, algorithm)


def sample_cycle(maize, monkeypatch, tmp_path, kind, target, version, algorithm,  # noqa: F811
                 *, calculate=None, profile_path=None, paired_targets=()):
    """共用正式入口用例，真实镜像和调度验收仅替换外部执行传输。"""
    _approved_for_test(monkeypatch)
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profile_path or profiles_file(Path(tmp_path) / "profiles.json")))
    study = _study(maize, ["height_cm"], [target, *paired_targets], points=["field-a-point", "field-b-point"],
                   indicator_versions={target: version, **{code: "1.1.0" for code in paired_targets}},
                   component_revision=2, component_code=algorithm + "_training")
    if calculate is None:
        def calculate(client, runner, study_path):
            """默认只替换容器传输，正式接口和算法保持相同。"""
            return calculate_next(client, runner)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    for day_index in range(5):
        day = (date(2025, 4, 1) + timedelta(days=2 * day_index)).isoformat()
        for field_index, field in enumerate(("field-a", "field-b")):
            point = field + "-point"
            height = 100 + day_index * 10 + field_index * 3
            for rule in plan["rules"]:
                samples = [None] if rule["unit_kind"] == "point" else [point] if paired_targets else ["sample-a", "sample-b"]
                for sample_index, sample in enumerate(samples):
                    order = _order(rule, field_ref=field, point_ref=point, business_date=day)
                    if sample is not None:
                        order["sample_ref"] = sample
                    task = maize.post(study + "/collection-tasks", headers=AUTH, json=order).raise_for_status().json()
                    measurements = {}
                    for indicator in rule["indicators"]:
                        code = indicator["code"]
                        value = height if code == "height_cm" else height / 100 if code == "lai" else height / 200 if kind == "point" else (
                            height * 0.5 + sample_index if kind == "plant" else height * 10 + sample_index * 100)
                        measurements[indicator["field_code"]] = (value, indicator["unit"])
                    if rule["unit_kind"] == "quadrat":
                        measurements["sampled_area_m2"] = (1.0, "m2")
                    body = {**_actual_values(**measurements), "point_ref": point}
                    body["object"]["field_ref"] = field
                    if sample is not None:
                        body["sample_ref"] = sample
                    body["observations"][0].update(record_ref="simulated-%s-%s-%s" % (field, day, sample or "point"),
                                                   observed_at=day + "T09:30:00+08:00")
                    if paired_targets and day_index == field_index == 0 and rule["unit_kind"] == "point":
                        incomplete = deepcopy(body)
                        incomplete["observations"][0]["measurements"].pop("lai_point")
                        refused = maize.post(study + "/collection-tasks/" + task["task_id"] + "/submission",
                                             headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=incomplete)
                        assert refused.status_code == 422
                        assert maize.get(study + "/collection-tasks/" + task["task_id"], headers=AUTH).json()["status"] == "pending"
                        assert maize.get(study + "/collection-data", headers=AUTH).json()["daily"] == []
                    response = maize.post(study + "/collection-tasks/" + task["task_id"] + "/submission",
                                          headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body)
                    assert response.status_code == 200, response.text
                    if paired_targets and day_index == field_index == 0 and rule["unit_kind"] == "point":
                        partial = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
                        assert partial.status_code == 422, partial.text
    response = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
    assert response.status_code == 200, response.text
    frozen = response.json()
    content = maize.get(study + "/datasets/" + frozen["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    rows = content["observations"]["rows"]
    disguised = {**content["observations"], "rows": [{key: value for key, value in row.items() if key != "sample"}
                                                     for row in rows[:1]]}
    denied = maize.post(study + "/datasets", headers=AUTH, json={"observations": disguised})
    assert denied.status_code == 422 and "accepted collection tasks" in denied.json()["detail"]
    expected_rows = 10 if kind == "point" or paired_targets else 20
    assert len(rows) == expected_rows and all(row["sample"]["kind"] == kind for row in rows)
    assert len({(row["object"]["field_ref"], row["business_date"], row["sample"]["sample_ref"]) for row in rows}) == expected_rows
    response = maize.post(study + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                          json={"dataset_snapshot_id": frozen["dataset_snapshot_id"], "operation": "train"})
    assert response.status_code == 202, response.text
    runner = ScientificRunner()
    completed, _ = calculate(maize, runner, study)
    assert completed["status"] == "succeeded"
    assert completed["result_json"]["metrics"][0]["rows"] == expected_rows // 5
    saved = maize.post(study + "/models", headers=AUTH,
                       json={"run_id": completed["run_id"], "name": "模拟采样对象模型"}).raise_for_status().json()
    prediction = {"columns": [column for column in content["observations"]["columns"] if column["code"] == "height_cm"],
                  "rows": [{**row, "values": {"height_cm": row["values"]["height_cm"]}} for row in rows[-2:]]}
    runner.calls.clear()
    invalid = deepcopy(prediction)
    invalid["rows"][0]["sample"]["point_ref"] = "unselected-point"
    assert maize.post(study + "/predictions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                      json={"model_id": saved["model_id"], "observations": invalid}).status_code == 422
    invalid = deepcopy(prediction)
    invalid["columns"][0]["unit"] = "m"
    assert maize.post(study + "/predictions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                      json={"model_id": saved["model_id"], "observations": invalid}).status_code == 422
    request = {"model_id": saved["model_id"], "observations": prediction}
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    response = maize.post(study + "/predictions", headers=headers, json=request)
    assert response.status_code == 202, response.text
    assert maize.post(study + "/predictions", headers=headers, json=request).json() == response.json()
    frozen_prediction = maize.get(study + "/datasets/" + response.json()["dataset_snapshot_id"], headers=AUTH).json()
    assert {column["code"] for column in frozen_prediction["observations"]["columns"]} == {"height_cm"}
    predicted, _ = calculate(maize, runner, study)
    assert predicted["status"] == "succeeded" and runner.calls == [algorithm + "_predict"]
    assert maize.get(study + "/runs/" + predicted["run_id"], headers=AUTH).status_code == 200
    return {"study_path": study, "training_run_id": completed["run_id"], "prediction_run_id": predicted["run_id"]}
