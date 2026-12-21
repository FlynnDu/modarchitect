# -*- coding: utf-8 -*-
# @Time    : 2026/12/20 15:23
# @Author  : Codex
# @File    : test_model_application_v2.py
"""双模式预测、事后实测评分及原训练证据隔离验收。"""

from copy import deepcopy
from datetime import date, timedelta
from random import Random
from uuid import UUID, uuid4

import pytest

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.runtime.contracts import ObservationTable
from modarchitect.runtime.executor import execute
from modarchitect.runtime.preparation import prepare_observations, prepare_prediction
from modarchitect.runtime.profiles import profiles
from modarchitect.runtime.result_lineage import validate_result_lineage
from modarchitect.runtime.service import execution_profiles
from modarchitect.study_templates import template
from batch_shared_fixtures import (
    BASE, HEADERS, SCOPE, binding, plan_case, post, publish, research_client as research_client,
)
from modarchitect.persistence.base import internal_principal
from modarchitect.studies import ResearchStudies
from test_independent_test_pipeline import get
from test_research_runtime import WORKER, ScientificRunner, calculate_next, profiles_file

NDVI = "sentinel2_ndvi_neighborhood"
SOIL = "soil_nitrate_n_0_20cm"


@pytest.fixture
def potato(tmp_path, monkeypatch):
    """使用真实马铃薯双目标方案及可复算的合成线性关系，保留准确卫星与气象定义。"""
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    plan = deepcopy(template("potato-satellite-weather-tuber-yield")["definition"])
    plan["composition"]["nodes"][0]["component"] = {"code": "multivariate_linear_training", "revision": 2}
    plan.update(design_mode="observations", cleaning_spec={"row_grain": "plot_day",
                "time_alignment": {"anchor_mode": "target_driven", "default_lookback_days": 2}})
    columns = [{k: var[k] for k in ("code", "name", "unit")} for var in plan["variables"]]
    rng, rows = Random(42), []
    for i in range(24):
        values = {col["code"]: rng.random() for col in columns}
        values.update(temperature_mean_daily=10 + rng.random(), solar_radiation_daily=9000 + rng.random())
        values.update(tuber_dm_kg_ha=100 + 10 * values[NDVI], tuber_fresh_mass_kg=2 + values[NDVI])
        rows.append({"object": {"field_ref": "A", "crop_code": "potato", "season_ref": "s1"},
                     "business_date": (date(2025, 6, 1) + timedelta(days=i)).isoformat(), "values": values})
    table = ObservationTable.model_validate({"columns": columns, "rows": rows})
    prepared = prepare_observations(plan, "train", table, "synthetic", "test", execution_profiles)
    pipeline = execute(prepared.payload, ScientificRunner())["pipeline"]
    model = {"model_id": uuid4(), "model_json": pipeline, "model_sha256": identity_sha256(pipeline)}
    for i, row in enumerate(rows[:3]):
        row["object"]["field_ref"] = "试算-%s" % i
        row["business_date"] = "2035-06-01"
        row["values"][NDVI] = i * 0.25
    return model, {"columns": columns, "rows": rows[:3]}


def features(table):
    """仅投影模型的五项输入，去掉实测标签。"""
    table = deepcopy(table)
    table["columns"] = table["columns"][:-2]
    for row in table["rows"]:
        del row["values"]["tuber_dm_kg_ha"], row["values"]["tuber_fresh_mass_kg"]
    return table


def test_manual_scenario_predicts_two_future_samples_without_satellite_evidence(potato):
    """同日两组假设值仅供只读推理，不能当作已接通的第三方资料。"""
    model, table = potato
    table = features(table)
    table["rows"].pop()
    observations = ObservationTable.model_validate(table)
    payload = prepare_prediction(model, observations, "scenario", "test", profiles(), []).payload
    assert payload["prediction_mode"] == "manual_scenario"
    assert payload["input_sources"]["source_kind"] == "user_scenario"
    runner = ScientificRunner()
    result = execute(payload, runner)
    validate_result_lineage(payload, result)
    assert runner.calls == ["multivariate_linear_predict"]
    assert result["data_kind"] == "scenario" and result["prediction_mode"] == "manual_scenario"
    assert result["source_label"] == "情景推演（用户输入）"
    predictions = next(t["rows"] for t in result["outputs"].values() if "rows" in t)
    assert [r["values"]["tuber_dm_kg_ha"] for r in predictions] == pytest.approx([100, 102.5])
    assert [r["values"]["tuber_fresh_mass_kg"] for r in predictions] == pytest.approx([2, 2.25])
    assert identity_sha256(result["pipeline"]) == model["model_sha256"]
    with pytest.raises(ValueError):
        prepare_observations(model["model_json"]["plan"], "train", observations, "scenario", "test", execution_profiles)


def test_past_input_evidence_is_waived_only_for_explicit_manual_scenario(trained):
    """跨日模型的情景值由用户声明，旧观测预测仍要求原配对证据。"""
    client, _, _, model_id, _, table = trained
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    model = client.app.state.research_runtime.store.model(owner, UUID(model_id))
    model["model_json"]["plan"]["observation_alignment"] = {
        "past_inputs": [{"variable_code": SOIL, "max_age_days": 3, "rationale": "工程复现场景"}]}
    model["model_sha256"] = identity_sha256(model["model_json"])
    table["columns"] = [c for c in table["columns"] if c["code"] == SOIL]
    for row in table["rows"]:
        del row["values"]["lai"]
    observations = ObservationTable.model_validate(table)
    with pytest.raises(ValueError, match="跨日输入"):
        prepare_prediction(model, observations, "user_supplied", "test", profiles(), [])
    payload = prepare_prediction(model, observations, "scenario", "test", profiles(), []).payload
    assert payload["input_sources"]["source_kind"] == "user_scenario"


def test_external_targets_never_reach_inference_or_share_units(potato):
    """多目标逐项评分，常量实测的 R² 为空，拒绝改写回执中的分数。"""
    model, table = potato
    targets = model["model_json"]["plan"]["evaluation"]["target_codes"]
    for row in table["rows"]:
        row["values"].update(tuber_dm_kg_ha=100, tuber_fresh_mass_kg=2)
    payload = prepare_prediction(model, ObservationTable.model_validate(table), "external_observed",
                                 "test", profiles(), [], external_validation=True).payload
    payload["external_validation"] = {"validation_mode": "manual_external_table", "target_codes": targets}
    assert payload["observations"] == ObservationTable.model_validate(features(table)).sealed()
    result = execute(payload, ScientificRunner())
    validate_result_lineage(payload, result)
    report = result["external_validation"]
    assert report["status"] == "completed" and report["metrics"] is None
    assert {m["unit"] for m in report["metric_details"]} == {"kg", "kg_ha"}
    assert all(m["rows"] == 3 and m["r2"] is None for m in report["metric_details"])
    report["metric_details"][0]["bias"] = -1000
    with pytest.raises(ValueError, match="external_validation"):
        validate_result_lineage(payload, result)


def ingest(client, site, day, values, **extra):
    """以业务导入协议写入隔离库，资产身份与本次工程用例唯一绑定。"""
    record = {"company_source": SCOPE["provider_name"], "company_id": 1, "entity_info_id": 301,
              "site_id": site, "crop_code": "maize", "season_ref": "s1", "crop_variety_no": "sim-maize",
              "unit_kind": "point", "point_ref": "P01", "sample_ref": "P01", "item_code": "measurement",
              "observed_on": "2025-04-%02d" % day, "measurements": values, "source_record_id": str(uuid4()), **extra}
    response = client.post(BASE + "/asset-observations", json={"records": [record]}, headers=HEADERS)
    assert response.is_success, response.text


@pytest.fixture
def trained(research_client, tmp_path, monkeypatch):
    """真实 2.0 无日历实施，通过低权 PG 的资产宽表训练并保存准确模型。"""
    client = research_client
    monkeypatch.setenv("MODARCHITECT_OBSERVATION_DESIGNS", "1")
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    old = plan_case()
    plan = {k: v for k, v in old.items() if k not in {"collection_plan", "observation_windows", "collection_timing"}}
    refs = [{k: row[k] for k in ("item_code", "item_version")} for row in old["collection_plan"]]
    plan.update(design_mode="observations", dataset_policy={
                "version": "1.0", "dictionary_version": "2.0.0-draft.3", "row_unit": "point_day",
                "time_basis": "same_day", "invalid_rows": "reject", "item_refs": refs},
                cleaning_spec={"row_grain": "point_day",
                "time_alignment": {"anchor_mode": "target_driven", "default_lookback_days": 3}})
    saved, version = publish(client, plan)
    site = 1000000 + uuid4().int % 10000000
    study = binding({**saved, "configuration": {"definition": old}}, version, site=site)
    for entry in study["collection_locations"]:
        entry.pop("collectors")
    study["dataset_role"] = "train"
    response = post(client, "/studies/bind", {"study": study, "workspace_id": "31", "mode": "observations"})
    assert response.status_code == 201, response.text
    study_id = response.json()["study"]["study_id"]
    anchor = "/studies/" + study_id
    for i in range(1, 13):
        ingest(client, site, i, {SOIL: i, "lai": 1 + i / 10})
    service = ResearchStudies(client.app.state.research_runtime)
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    applied, content = service.asset_dataset_content(owner, UUID(study_id))
    dataset = service.runtime.datasets.store.save(owner, applied["design_id"], content, study_id=UUID(study_id))
    start = post(client, anchor + "/runs", {"operation": "train", "dataset_snapshot_id": str(dataset["dataset_id"])})
    assert start.status_code == 202, start.text
    run, _ = calculate_next(client, ScientificRunner())
    assert run["status"] == "succeeded" and run["run_id"] == start.json()["run_id"]
    path = anchor + "/scope-training/" + run["run_id"]
    model = post(client, path + "/model", {}).raise_for_status().json()
    table = deepcopy(content["observations"])
    table["rows"] = table["rows"][:3]
    for i, row in enumerate(table["rows"]):
        row["object"]["field_ref"] = "external"
        row["sample"].update(sample_ref="new-%s" % i, point_ref="new-%s" % i)
        row["business_date"] = "2035-06-01"
    return client, anchor, path + "/independent-validation", model["model_id"], site, table


def test_scenario_http_seals_only_prediction_and_rejects_refitting(trained):
    """真实路由受理新地块、同日多样本，幂等重试沿原快照，拒绝重新拟合。"""
    from sqlalchemy import func, select

    from modarchitect.dataset_partitions import dataset_summary
    from modarchitect.persistence.asset_sync_store import asset_observations

    client, anchor, _, model_id, _, table = trained
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    store = client.app.state.research_runtime.designs.store
    asset_count = select(func.count()).select_from(asset_observations)
    with store.transaction(owner) as tx:
        before = tx.connection.scalar(asset_count)
    table["columns"] = [c for c in table["columns"] if c["code"] == SOIL]
    for row in table["rows"]:
        del row["values"]["lai"]
    body = {"model_id": model_id, "observations": table, "data_kind": "scenario", "prediction_mode": "manual_scenario"}
    key = str(uuid4())
    response = post(client, anchor + "/predictions", body, key=key)
    assert response.status_code == 202, response.text
    run = response.json()
    assert post(client, anchor + "/predictions", body, key=key).json()["run_id"] == run["run_id"]
    snapshot = get(client, anchor + "/datasets/" + run["dataset_snapshot_id"]).raise_for_status().json()
    assert snapshot["prediction_input"] and snapshot["prediction_mode"] == "manual_scenario"
    assert snapshot["data_kind"] == "scenario" and not snapshot["source_snapshot_ids"]
    counts = dataset_summary(snapshot, plan_case())
    assert counts["total_rows"] == 3 and counts["training_rows"] == counts["independent_test_rows"] == 0
    result, _ = calculate_next(client, ScientificRunner())
    assert result["result_json"]["source_label"] == "情景推演（用户输入）"
    read = get(client, anchor + "/runs/" + run["run_id"]).raise_for_status().json()
    assert read["result_json"]["prediction_mode"] == "manual_scenario"
    replay = post(client, anchor + "/predictions", {"model_id": model_id, "dataset_snapshot_id": run["dataset_snapshot_id"]})
    assert replay.status_code == 422
    refused = post(client, anchor + "/runs", {"operation": "train", "dataset_snapshot_id": run["dataset_snapshot_id"]})
    assert refused.status_code == 422 and "Prediction input" in refused.text
    with store.transaction(owner) as tx:
        assert tx.connection.scalar(asset_count) == before


@pytest.mark.parametrize("bad", [5, -1.01, None, True, "0.5", float("nan"), float("inf")])
def test_scenario_never_accepts_nonphysical_or_missing_inputs(potato, bad):
    """假设值豁免官方来源，仍须通过严格数字和变量登记范围。"""
    model, table = potato
    table = features(table)
    table["rows"][0]["values"][NDVI] = bad
    with pytest.raises(ValueError, match=NDVI):
        prepare_prediction(model, ObservationTable.model_validate(table), "scenario", "test", profiles(), [])


def test_external_table_scores_without_frozen_partition_or_refit(trained):
    """已知误差为 +0.1、0、-0.3，独立核对单位、方向、配对和留档。"""
    client, anchor, path, _, _, table = trained
    before = client.post(BASE + path, params=SCOPE, headers=HEADERS).raise_for_status().json()
    assert before["status"] == "not_configured"
    for row, value in zip(table["rows"], [1, 1.2, 1.6]):
        row["values"]["lai"] = value
    body = {"mode": "manual_external_table", "observations": table}
    key = str(uuid4())
    pending = post(client, path, body, key=key).raise_for_status().json()
    assert pending["status"] == "pending" and pending["validation_mode"] == body["mode"]
    runner = ScientificRunner()
    run, _ = calculate_next(client, runner)
    assert runner.calls == ["multivariate_linear_predict"] and run["run_id"] == pending["run_id"]
    result = run["result_json"]
    assert "independent_validation" not in result
    report = result["external_validation"]
    assert report["source_label"] == "外部手填实测验证（不覆盖原训练与冻结对照证据）"
    assert report["status"] == "completed" and len(report["residuals"]) == 3
    metric, = report["metric_details"]
    assert metric["rows"] == 3 and metric["unit"] == "m2_m2"
    assert metric["rmse"] == pytest.approx((0.1 / 3) ** .5)
    assert metric["mae"] == pytest.approx(0.4 / 3)
    assert metric["r2"] == pytest.approx(13 / 28)
    assert metric["bias"] == pytest.approx(-0.2 / 3)
    assert post(client, path, body, key=key).json()["metrics"] == report["metrics"]
    assert post(client, path, {}).json() == before
    assert post(client, path, {"mode": "frozen"}).json() == before
    assert post(client, anchor + "/runs", {"operation": "train", "dataset_snapshot_id": run["dataset_snapshot_id"]}).status_code == 422
    for invalid in (None, -1):
        table["rows"][0]["values"]["lai"] = invalid
        assert post(client, path, body).status_code == 422
    table["rows"][0]["values"]["lai"] = 1
    next(c for c in table["columns"] if c["code"] == "lai")["value_kind"] = "estimated"
    assert post(client, path, body).status_code == 422


def test_auto_prediction_reads_only_same_crop_and_company_without_target(trained):
    """训练地块可复用。新地块无目标或目标日无实测时按固化回溯规则追溯特征。"""
    client, anchor, _, model_id, site, _ = trained
    body = {"prediction_mode": "asset_pool_auto", "target_site_ids": [site + 1],
            "model_id": model_id, "start_date": "2025-04-12", "end_date": "2025-04-12"}
    path = anchor + "/predictions"
    premature = post(client, path, {**body, "start_date": "2025-04-09", "end_date": "2025-04-09"})
    assert premature.status_code == 422 and "训练截断日" in premature.text
    for other in ({"company_id": 2}, {"company_source": "foreign"}, {"crop_code": "potato"},
                  {"available_at": "2099-04-05T01:00:00Z"}):
        ingest(client, site + 1, 11, {SOIL: 55}, **other)
    ingest(client, site + 1, 7, {SOIL: 99}, season_ref="previous")
    assert post(client, path, body).status_code == 422
    ingest(client, site + 1, 11, {SOIL: 8})
    rejected = post(client, path, {**body, "observations": trained[-1]})
    assert rejected.status_code == 422
    response = post(client, path, body)
    assert response.status_code == 202, response.text
    run, _ = calculate_next(client, ScientificRunner())
    result = run["result_json"]
    assert result["data_kind"] == "asset_pool_observed" and result["prediction_mode"] == "asset_pool_auto"
    assert result["source_label"] == "资产池实证"
    assert result["asset_lineage"]["rows"][0]["cells"][SOIL]["observed_on"] == ["2025-04-11"]
    assert len(result["asset_lineage"]["records"]) == 1
    prediction, = next(t["rows"] for t in result["outputs"].values() if "rows" in t)
    assert prediction["business_date"] == "2025-04-12"
    assert prediction["values"]["lai"] == pytest.approx(1.8)
    snapshot = get(client, anchor + "/datasets/" + run["dataset_snapshot_id"]).json()
    assert snapshot["asset_lineage"] == result["asset_lineage"]
    assert set(snapshot["observations"]["rows"][0]["values"]) == {SOIL}
    ingest(client, site, 11, {SOIL: 8})
    assert post(client, path, {**body, "target_site_ids": [site]}).status_code == 202
    calculate_next(client, ScientificRunner())


def test_asset_validation_rejects_any_training_site_before_query_and_scores_new_plot(trained):
    """训练地块与新地块混选拒绝整批。仅新地块可用真实目标完成评分。"""
    client, _, path, _, site, _ = trained
    body = {"mode": "asset_pool_plot", "site_ids": [site + 1]}
    for sites in ([site], [site + 1, site]):
        response = post(client, path, {**body, "site_ids": sites})
        assert response.status_code == 409 and "训练地块" in response.text
    ingest(client, site + 1, 10, {SOIL: 10})
    assert post(client, path, body).status_code == 422
    ingest(client, site + 1, 12, {"lai": 1.5})
    response = post(client, path, body)
    assert response.status_code == 202, response.text
    run, _ = calculate_next(client, ScientificRunner())
    report = run["result_json"]["external_validation"]
    assert report["validation_mode"] == body["mode"] and report["site_ids"] == body["site_ids"]
    assert report["metrics"]["bias"] == pytest.approx(0.5)
    assert report["metrics"]["r2"] is None and report["metric_details"][0]["rows"] == 1
    assert report["residuals"][0]["observed"] == 1.5


def test_staggered_asset_days_preserve_real_satellite_and_weather_dates(research_client, potato):
    """无标签的非重叠窗口不能被残缺行截断，也不采信错误通道的同名指标。"""
    from modarchitect.cleaning.application import asset_application_data

    client = research_client
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    plan = potato[0]["model_json"]["plan"]
    site = 20000000 + uuid4().int % 10000000
    attrs = {"crop_code": "potato", "unit_kind": "field_season", "crop_variety_no": "sim-potato",
             "point_ref": "", "sample_ref": ""}
    satellite = {NDVI: .5, "sentinel2_ndre_neighborhood": .4, "sentinel2_ndmi_neighborhood": .2}
    ingest(client, site, 1, satellite, source_channel="satellite", **attrs)
    ingest(client, site, 2, {"temperature_mean_daily": 16, "solar_radiation_daily": 9000, NDVI: .99},
           source_channel="weather", **attrs)
    data = asset_application_data(client.app.state.research_runtime, owner, plan, (site,),
                                  date(2025, 4, 1), date(2025, 4, 2), validation=False)
    row, = data["observations"]["rows"]
    assert row["business_date"] == "2025-04-02" and row["values"][NDVI] == .5
    cells = data["asset_lineage"]["rows"][0]["cells"]
    assert cells[NDVI]["observed_on"] == ["2025-04-01"]
    assert cells["temperature_mean_daily"]["observed_on"] == ["2025-04-02"]
    payload = prepare_prediction(potato[0], ObservationTable.model_validate(data["observations"]),
                                 "asset_pool_observed", "test", profiles(), []).payload
    result = execute(payload, ScientificRunner())
    assert next(t["rows"] for t in result["outputs"].values() if "rows" in t)[0]["values"]["tuber_dm_kg_ha"] == pytest.approx(105)


def test_external_validation_checks_all_frozen_members_and_fails_closed():
    """冻结范围以外的独立分区不算训练成员，未知成员不能静默放行。"""
    from modarchitect.independent_validation import require_untrained_sites
    from modarchitect.persistence.design_store import DesignConflict

    members = [{"business_context": {"site_id": site}} for site in (11, 22)]
    content = {"training_scope": {"members": members}, "independent_test": {"members": [{"site_id": 33}]}}
    require_untrained_sites(content, (33,))
    with pytest.raises(DesignConflict):
        require_untrained_sites(content, (33, 22))
    members.append({"study_id": str(uuid4())})
    with pytest.raises(DesignConflict):
        require_untrained_sites(content, (33,))


def test_manual_input_roles_units_and_legacy_contract(potato):
    """新请求拒绝混用、错单位、错作物、缺列和重复。旧请求序列化保持不变。"""
    from modarchitect.runtime.contracts import IndependentValidationRequest, PredictionRequest, StudyPredictionRequest

    model, table = potato
    legacy = PredictionRequest(model_id=model["model_id"], dataset_snapshot_id=uuid4())
    assert StudyPredictionRequest.model_validate(legacy.model_dump(exclude_unset=True)).model_dump() == legacy.model_dump()
    body = {"model_id": model["model_id"], "observations": features(table)}
    assert StudyPredictionRequest(**body, data_kind="scenario").prediction_mode == "manual_scenario"
    assert StudyPredictionRequest(**body, prediction_mode="manual_scenario").data_kind == "scenario"
    for extra in ({"source_snapshot_ids": [uuid4()]}, {"data_kind": "user_supplied"}, {"target_site_ids": [9]}):
        with pytest.raises(ValueError):
            StudyPredictionRequest(**body, prediction_mode="manual_scenario", **extra)
    with pytest.raises(ValueError):
        IndependentValidationRequest(mode="asset_pool_plot", site_ids=[1, 1])
    with pytest.raises(ValueError):
        IndependentValidationRequest(mode="frozen", observations=table)
    for bad in ("unit", "crop", "duplicate", "missing"):
        invalid = deepcopy(table)
        if bad == "unit":
            invalid["columns"][-1]["unit"] = "kg_ha"
        elif bad == "crop":
            invalid["rows"][1]["object"]["crop_code"] = "maize"
        elif bad == "duplicate":
            invalid["rows"].append(invalid["rows"][0])
        else:
            invalid = features(table)
        with pytest.raises(ValueError):
            prepare_prediction(model, ObservationTable.model_validate(invalid), "external_observed",
                               "test", profiles(), [], external_validation=True)
