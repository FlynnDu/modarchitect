# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:12
# @Author  : Codex
# @File    : test_collection_tasks_api.py
"""用 PostgreSQL 验证玉米采样计划、人工任务、业务观测和隔离。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select

import test_design_api
from modarchitect.input_sources.service import execute_acquisition
from modarchitect.crop_growth_stages import CropGrowthStages, CropObservationStage
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.persistence.source_store import dispatch
from modarchitect.observation_products import collection_products, source_report_bindings, source_report_rows
from modarchitect.system_inputs import configure_input
from test_design_api import AUTH, ROOT, SELECTION, live_design_api as live_design_api
from test_input_acquisition import weather_response
from qualified_collection_fixtures import published_automatic
from test_research_runtime import WORKER, ScientificRunner, calculate_next, profiles_file


@pytest.fixture
def maize(live_design_api, monkeypatch):
    """使用真实采集目录及研究事务，业务系统按既有授权协议返回玉米地块。"""
    if not os.getenv("MODARCHITECT_TEST_COLLECTION_DATABASE_URL"):
        pytest.skip("Requires the dedicated collection catalog PostgreSQL database")
    client, state = live_design_api
    original = test_design_api._candidate

    def crop_candidate(ref, *, point):
        """替换授权网关夹具的作物类型，其他契约和验证路径沿用。"""
        candidate = original(ref, point=point)
        for unit in candidate["context"]["units"]:
            unit["crop_code"] = "maize"
        return candidate

    monkeypatch.setattr(test_design_api, "_candidate", crop_candidate)
    state["second_point"] = True
    return client


def _study(client, features, targets, **options):
    """按历史采用策略重建旧方案夹具，任务执行时恢复当前规则；新来源不受此替身影响。"""
    from historical_input_fixtures import historical_input_adoption

    with historical_input_adoption():
        return _create_study(client, features, targets, **options)


def _create_study(client, features, targets, *, points=(), start="2025-04-01", revised=False, weather_report=False,
           separate_target_schedule=False, end="2025-04-09", daily_aggregation="mean", indicator_versions=None,
           collection_overrides=None, component_revision=1, component_code="multivariate_linear_training", collection_timing=None, observation_alignment=None):
    """通过正式配置、保存和实例接口固定标准指标与授权范围。"""
    template = Path(__file__).resolve().parents[1] / "modarchitect/web/designer/system-study.json"
    plan = json.loads(template.read_bytes())["definition"]
    plan["composition"]["nodes"][-1]["component"]["revision"] = component_revision
    plan["composition"]["nodes"][-1]["component"]["code"] = component_code
    if component_revision == 2:
        recipe = plan["input_recipes"]["regression_config"]
        recipe["runtime_fields"] = {"training_end": "training_holdout_cutoff_date"}
        recipe["value"].pop("training_end", None)
    plan["schema_version"] = "1.5"
    plan["variables"] = []
    plan["collection_requirements"] = []
    for code in (*features, *targets):
        version = (indicator_versions or {}).get(code, "1.0.0")
        configured = configure_input("sampling_indicator:%s@%s" % (code, version), {}, "target" if code in targets else "covariate")
        plan["variables"].append(configured["variable"])
        interval = 3 if separate_target_schedule and code in targets else 2
        plan["collection_requirements"].append({**configured["requirement"], "interval_days": interval})
    plan["input_recipes"]["observations"]["variable_codes"] = [*features, *targets]
    plan["input_recipes"]["regression_config"]["value"].update(features=features, targets=targets)
    plan["evaluation"]["target_codes"] = targets
    if revised:
        report = configure_input("sampling_indicator:canopy_cover@1.0.0", {}, "covariate")
        plan["variables"].append(report["variable"])
        plan["collection_requirements"].append(report["requirement"])
        plan["collection_requirements"][0]["daily_aggregation"] = daily_aggregation
        for requirement in plan["collection_requirements"]:
            if requirement["variable_code"] in targets:
                requirement["daily_aggregation"] = "mean"
        plan["crop_code"] = "maize"
        plan["report"] = {"summaries": [{"variable_code": "canopy_cover", "operation": "mean", "period": "week"}]}
        if weather_report:
            weather = configure_input("variable_source:precipitation_daily@1.0.0", {})
            plan["variables"].append(weather["variable"])
            plan["collection_requirements"].append(weather["requirement"])
            plan["report"]["summaries"].append({"variable_code": "precipitation_daily", "operation": "mean", "period": "week"})
        # 此夹具复建旧版玉米整地块方案。按原表单的准确版本解析，避免新目录改用点位或样方合同。
        historical_items = ["manual_obs_maize"] + (["third_party_weather"] if weather_report else [])
        preview = client.post("/api/v1/model-center/collection-items/resolve", json={
            "item_refs": [{"item_code": code, "item_version": "2026-11-24.draft.1"} for code in historical_items],
            "crop_code": "maize", "indicators": [
                {"key": "%s:%s@%s" % (req["catalog_binding"]["kind"], req["variable_code"],
                                    req["catalog_binding"]["definition_version"]),
                 "source_binding": req["catalog_binding"]}
                for req in plan["collection_requirements"]
            ],
        }).raise_for_status().json()
        items = [item for category in preview["categories"] for item in category["items"]]
        assert not preview["unresolved"] and {item["item_code"] for item in items} == set(historical_items), preview["unresolved"]
        assert sum(item["is_automatic"] for item in items) == int(weather_report)
        plan["collection_plan"] = [{"item_code": item["item_code"], "item_version": item["item_version"],
                                     "interval_days": 3, "local_time": "09:00", "assignment": "field_manager",
                                     **(collection_overrides or {}).get(item["collection_kind"], {})}
                                    for item in items]
    if collection_timing:
        plan["collection_timing"] = collection_timing
        plan["observation_windows"] = [{"start_month_day": start[5:], "end_month_day": end[5:]}]
    if observation_alignment:
        plan["observation_alignment"] = observation_alignment
    configuration = client.post(ROOT + "/configurations/draft", headers=AUTH, json=plan).raise_for_status().json()
    if revised:
        invalid = deepcopy(plan)
        invalid["collection_plan"][0]["item_version"] = "obsolete"
        invalid_file = client.post(ROOT + "/configurations/draft", headers=AUTH, json=invalid).raise_for_status().json()
        denied = client.post(ROOT + "/design-saves", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                             json={"configuration": invalid_file})
        assert denied.status_code == 422 and "confirm it again" in denied.json()["detail"]
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    saved = client.post(ROOT + "/design-saves", headers=headers,
                        json={"configuration": configuration}).raise_for_status().json()
    published = client.post(ROOT + "/design-drafts/" + saved["design_id"] + "/publish", headers=AUTH,
                            json={"expected_revision": saved["revision"]}).raise_for_status().json()
    if revised:
        assert published["definition"]["research_plan"]["crop_code"] == "maize"
        assert published["definition"]["research_plan"]["collection_plan"][0]["local_time"] == "09:00"
    applied = client.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
        "design_version_id": published["design_version_id"], "observation_start": start, "observation_end": end,
        "fields": {"selection": {**SELECTION, "crop_code": "maize"}, "field_refs": ["field-a", "field-b"]}, "point_refs": points,
    })
    assert applied.status_code == 201, applied.text
    return ROOT + "/studies/" + applied.json()["study_id"]


def _approved_for_test(monkeypatch):
    """仅当前测试模拟四条玉米关系完成审核，原始草案和线上目录保持原状。"""
    original = CollectionCatalogStore.read

    def read(store, keys=None):
        """采用数据库的标准查询结果，模拟玉米关系已通过人工审核。"""
        return [{**row, "state": "published", "eligible_for_new_plan": True}
                if row["crop_code"] == "maize" and row["catalog_key"] and row["field_code"] else published_automatic(row)
                for row in original(store, keys)]

    monkeypatch.setattr(CollectionCatalogStore, "read", read)


def _order(rule, **changes):
    """固定本例对象和采集日期，便于变更单条约束。"""
    return {"rule_code": rule["rule_code"], "field_ref": "field-a", "variety_no": "maize-demo-variety",
            "business_date": "2025-04-01", **changes}


def _actual_values(**measurements):
    """构造带业务审计引用的观察记录。"""
    return {"object": {"field_ref": "field-a", "crop_code": "maize", "season_ref": "season"},
            "variety_no": "maize-demo-variety",
            "observations": [{"record_ref": "business-maize-record-01", "observed_at": "2025-04-01T09:30:00+08:00",
                              "evidence_refs": ["business-maize-evidence-01"], "measurements": {
                                  key: {"value": value, "unit": unit} for key, (value, unit) in measurements.items()
                              }}]}


def test_collection_execution_dates_and_observed_stage_are_enforced(maize, monkeypatch):
    """已发布的范围拦截越界人工和自动采集，批准阶段需由受信业务端提供证据。"""
    stages = CropGrowthStages(crop_code="maize", status="approved", template_version="test.1",
                              template_sha256="a" * 64,
                              items=(CropObservationStage(code="leaf_development", name="展叶期", bbch_code="13"),))
    monkeypatch.setattr("modarchitect.collection_catalog.read_crop_growth_stages", lambda _: stages)
    bounds = {"start_date": "2025-04-03", "end_date": "2025-04-07"}
    subset = {"mode": "selected", "template_sha256": "a" * 64, "stage_codes": ["leaf_development"]}
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, weather_report=True,
                   points=["field-a-point", "field-b-point"], indicator_versions={"lai": "1.1.0"},
                   collection_overrides={"manual": {"execution_window": bounds, "growth_stages": subset},
                                         "weather": {"execution_window": bounds}})
    _approved_for_test(monkeypatch)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    rule = next(item for item in plan["rules"] if item["unit_kind"] == "point")
    assert rule["growth_stages"] == subset
    assert (rule["window_start"], rule["window_end"]) == ("2025-04-04", "2025-04-07")
    observed = {"code": "leaf_development", "evidence_ref": "field-a-observed-stage-apr-04"}
    path = study + "/collection-tasks"
    order = _order(rule, business_date="2025-04-04", point_ref="field-a-point", growth_stage=observed)
    for changes in ({"business_date": "2025-04-01"}, {"business_date": "2025-04-08"},
                    {"point_ref": None}, {"point_ref": "field-b-point"}, {"growth_stage": None},
                    {"growth_stage": {**observed, "code": "sowing"}}):
        assert maize.post(path, json={**order, **changes}, headers=AUTH).status_code == 422
    task = maize.post(path, json=order, headers=AUTH).raise_for_status().json()
    assert task["growth_stage"] == observed and task["point_ref"] == "field-a-point"
    submission = _actual_values(lai_point=(2.1, "m2_m2"))
    submission["point_ref"] = "field-a-point"
    submission["observations"][0]["observed_at"] = "2025-04-04T09:30:00+08:00"
    receipt = maize.post(path + "/" + task["task_id"] + "/submission", json=submission,
                         headers={**AUTH, "Idempotency-Key": str(uuid4())}).raise_for_status().json()
    assert receipt["status"] == "completed"
    acquisition = {"object": {"field_ref": "field-a", "crop_code": "maize", "season_ref": "season"},
                   "requirements": ["precipitation_daily"], "start_date": "2025-04-02", "end_date": "2025-04-04"}
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    denied = maize.post(study + "/input-acquisitions", headers=headers, json=acquisition)
    assert denied.status_code == 422 and "collection plan window" in denied.json()["detail"]
    accepted = maize.post(study + "/input-acquisitions", headers=headers, json={**acquisition, "start_date": "2025-04-03"})
    assert accepted.status_code == 202, accepted.text
    identity = UUID(accepted.json()["acquisition_id"])
    sources = maize.app.state.research_runtime.sources
    with sources.store.engine.connect() as conn:
        token = conn.execute(select(dispatch.c.dispatch_token).where(dispatch.c.acquisition_id == identity)).scalar_one()
    claim = sources.claim(identity, token)
    sources.complete(identity, UUID(claim["attempt_id"]), None, "Window validation test did not request provider data")


def test_maize_task_validation_and_concurrent_receipt(maize, monkeypatch):
    """LAI 和生物量任务只验收自己的指标，拒绝漏项以及并发覆盖。"""
    study = _study(maize, ["lai"], ["agb_kg_ha"])
    endpoint = study + "/collection-plan"
    assert maize.get(endpoint, headers=AUTH).status_code == 404
    draft = maize.post(endpoint, headers=AUTH)
    assert draft.status_code == 422 and "not approved" in draft.json()["detail"]
    _approved_for_test(monkeypatch)

    plan = maize.post(endpoint, headers=AUTH).raise_for_status().json()
    assert maize.get(endpoint, headers=AUTH).json() == plan
    assert maize.post(endpoint, headers=AUTH).json() == plan
    [rule] = plan["rules"]
    assert rule["unit_kind"] == "field_season" and rule["interval_days"] == 2
    assert {row["field_code"] for row in rule["indicators"]} == {"lai", "agb_kg_ha"}
    tasks = study + "/collection-tasks"
    assert maize.post(tasks, headers=AUTH, json=_order(rule, business_date="2025-04-02")).status_code == 422
    assert maize.post(tasks, headers=AUTH, json=_order(rule, point_ref="field-a-point")).status_code == 422
    assert maize.post(tasks, headers=AUTH, json=_order(rule, field_ref="unauthorized")).status_code == 422
    task = maize.post(tasks, headers=AUTH, json=_order(rule)).raise_for_status().json()
    assert task["point_ref"] is None and task["status"] == "pending"
    assert maize.post(tasks, headers=AUTH, json=_order(rule)).json() == task
    assert maize.post(tasks, headers=AUTH, json=_order(rule, variety_no="different")).status_code == 409
    path = tasks + "/" + task["task_id"]
    submit = path + "/submission"
    assert maize.get(path, headers={**AUTH, "X-Enterprise-Delegation": "other-company"}).status_code == 404

    def send(values, key):
        """通过统一业务认证入口提交本轮观测。"""
        return maize.post(submit, json=values, headers={**AUTH, "Idempotency-Key": key})

    missing = send(_actual_values(lai=(2.1, "m2_m2")), "partial")
    assert missing.status_code == 422 and "agb_kg_ha" in missing.json()["detail"]
    complete = _actual_values(lai=(2.1, "m2_m2"), agb_kg_ha=(840, "kg_ha"))
    split_samples = deepcopy(complete)
    split_samples["observations"][0]["measurements"].pop("agb_kg_ha")
    second = deepcopy(complete["observations"][0])
    second["record_ref"] = "business-maize-record-02"
    second["measurements"].pop("lai")
    split_samples["observations"].append(second)
    rejected = send(split_samples, "split-incomplete-samples")
    assert rejected.status_code == 422 and "agb_kg_ha" in rejected.json()["detail"]
    invalid_second_sample = deepcopy(complete)
    second = deepcopy(complete["observations"][0])
    second["record_ref"] = "business-maize-record-02"
    second["measurements"]["lai"]["value"] = -1
    invalid_second_sample["observations"].append(second)
    assert send(invalid_second_sample, "second-sample-invalid").status_code == 422
    assert maize.get(path, headers=AUTH).json()["submission"] is None
    products = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    assert products["daily"] == [] and products["report_summaries"] == []
    wrong_day = deepcopy(complete)
    wrong_day["observations"][0]["observed_at"] = "2025-03-31T12:00:00Z"
    invalid = [wrong_day, {**complete, "variety_no": "other"}, {**complete, "point_ref": "field-a-point"},
               _actual_values(lai=(2.1, "cm"), agb_kg_ha=(840, "kg_ha")),
               _actual_values(lai=(-1, "m2_m2"), agb_kg_ha=(840, "kg_ha")),
               _actual_values(lai=(2.1, "m2_m2"), agb_kg_ha=(840, "kg_ha"), height_cm=(100, "cm"))]
    for values in invalid:
        assert send(values, "bad-data").status_code == 422
    assert maize.get(path, headers=AUTH).json()["status"] == "pending"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, retry = pool.map(lambda _: send(complete, "same-request"), range(2))
    assert first.status_code == retry.status_code == 200
    assert first.json() == retry.json()
    assert send(complete, "new-request").status_code == 409
    assert maize.get(path, headers=AUTH).json()["submission"]["submission_id"] == first.json()["submission_id"]


def test_maize_mixed_scales_split_into_separate_tasks(maize, monkeypatch):
    """株高和覆盖度共用表单版本，按本次授权对象分开下单。"""
    study = _study(maize, ["canopy_cover"], ["height_cm"], points=["field-a-point", "field-b-point"], start="2025-04-02")
    _approved_for_test(monkeypatch)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    rules = {row["unit_kind"]: row for row in plan["rules"]}
    assert set(rules) == {"point", "field_season"}
    assert rules["point"]["item_code"] == rules["field_season"]["item_code"] == "manual_obs_maize"
    assert rules["point"]["window_start"] == "2025-04-03"
    path = study + "/collection-tasks"
    day = {"business_date": "2025-04-03"}
    assert maize.post(path, headers=AUTH, json=_order(rules["point"], **day)).status_code == 422
    assert maize.post(path, headers=AUTH, json=_order(rules["point"], point_ref="field-b-point", **day)).status_code == 422
    point = maize.post(path, headers=AUTH, json=_order(rules["point"], point_ref="field-a-point", **day)).raise_for_status().json()
    field = maize.post(path, headers=AUTH, json=_order(rules["field_season"], **day)).raise_for_status().json()
    assert point["point_ref"] == "field-a-point" and field["point_ref"] is None
    assert point["task_id"] != field["task_id"]
    submission = _actual_values(height_cm=(108, "cm"))
    submission["observations"][0]["observed_at"] = "2025-04-03T00:30:00Z"
    headers = {**AUTH, "Idempotency-Key": "point-record-01"}
    url = path + "/" + point["task_id"] + "/submission"
    assert maize.post(url, headers=headers, json={**submission, "point_ref": "field-b-point"}).status_code == 422
    assert maize.post(url, headers=headers, json={**submission, "point_ref": "field-a-point"}).json()["status"] == "completed"


@pytest.mark.parametrize("defect", ["wrong_unit", "read_only", "derived", "cross_field_rule"])
def test_collection_plan_refuses_incomplete_execution_contract(maize, monkeypatch, defect):
    """映射虽可用于设计，量纲、只读结果和未接通的交叉证据仍不能生成执行任务。"""
    study = _study(maize, ["lai"], ["agb_kg_ha"])
    _approved_for_test(monkeypatch)
    original = CollectionCatalogStore.read

    def incompatible(store, keys=None):
        """保留实际目录和授权，仅制造一条跨层合同冲突。"""
        rows = original(store, keys)
        for row in rows:
            if row["crop_code"] != "maize" or row["catalog_key"] != "sampling_indicator:lai@1.0.0":
                continue
            if defect == "wrong_unit":
                row["unit_code"] = "cm"
            elif defect == "read_only":
                row["read_only"] = True
            elif defect == "derived":
                row["mapping_kind"] = "derived"
            else:
                row["validation_rules"] = [{"rule": "lte", "left": "lai", "right": "another_sample_field"}]
        return rows

    monkeypatch.setattr(CollectionCatalogStore, "read", incompatible)
    endpoint = study + "/collection-plan"
    denied = maize.post(endpoint, headers=AUTH)
    assert denied.status_code == 422, denied.text
    assert maize.get(endpoint, headers=AUTH).status_code == 404


def test_biomass_and_cover_task_requires_both_indicators_before_acceptance(maize, monkeypatch):
    """用户指定生物量和覆盖度时，单填生物量或非法覆盖度均不得完成任务。"""
    study = _study(maize, ["canopy_cover"], ["agb_kg_ha"])
    _approved_for_test(monkeypatch)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    [rule] = plan["rules"]
    task = maize.post(study + "/collection-tasks", headers=AUTH, json=_order(rule)).raise_for_status().json()
    path = study + "/collection-tasks/" + task["task_id"]
    headers = {**AUTH, "Idempotency-Key": "biomass-and-cover"}
    for values in (_actual_values(agb_kg_ha=(840, "kg_ha")),
                   _actual_values(agb_kg_ha=(840, "kg_ha"), canopy_cover=(1.5, "fraction"))):
        denied = maize.post(path + "/submission", headers=headers, json=values)
        assert denied.status_code == 422 and "canopy_cover" in denied.json()["detail"]
        assert maize.get(path, headers=AUTH).json()["submission"] is None
        products = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
        assert products["daily"] == [] and products["report_summaries"] == []
        rejected_dataset = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
        assert rejected_dataset.status_code == 422
    values = _actual_values(agb_kg_ha=(840, "kg_ha"), canopy_cover=(0.4, "fraction"))
    accepted = maize.post(path + "/submission", headers=headers, json=values).raise_for_status().json()
    assert accepted["accepted_records"] == 1 and accepted["status"] == "completed"


def test_new_lai_scope_freezes_point_field_and_rejects_field_dataset(maize, monkeypatch):
    """采集点 LAI 可按审核后字段验收，点位数据不能伪装成地块输入。"""
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], points=["field-a-point", "field-b-point"],
                   indicator_versions={"lai": "1.1.0"})
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    point_rule = next(rule for rule in plan["rules"] if rule["unit_kind"] == "point")
    [indicator] = point_rule["indicators"]
    assert indicator["field_code"] == "lai_point"
    assert indicator["key"] == "sampling_indicator:lai@1.1.0"
    path = study + "/collection-tasks"
    assert maize.post(path, headers=AUTH, json=_order(point_rule)).status_code == 422
    task = maize.post(path, headers=AUTH, json=_order(point_rule, point_ref="field-a-point")).raise_for_status().json()
    endpoint = path + "/" + task["task_id"] + "/submission"
    headers = {**AUTH, "Idempotency-Key": "scope-point-lai"}
    payload = {**_actual_values(lai_point=(2.3, "m2_m2")), "point_ref": "field-a-point"}
    maize.post(endpoint, headers=headers, json=payload).raise_for_status()
    products = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    [row] = products["daily"]
    assert (row["variable_code"], row["point_ref"], row["value"]) == ("lai", "field-a-point", 2.3)
    dataset = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
    assert dataset.status_code == 422 and "field-season dataset" in dataset.json()["detail"]


@pytest.mark.parametrize(("operation", "expected_daily_value"), [("mean", 3.0), ("std", 1.0)])
def test_revised_plan_saves_aggregates_and_keeps_optional_report_out_of_model(
        maize, monkeypatch, tmp_path, operation, expected_daily_value):
    """新版玉米方案应用后，日聚合值可进模型，报告资料独立验收并随快照回读。"""
    _approved_for_test(monkeypatch)
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-04-16", daily_aggregation=operation)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    by_use = {item["use"]: item for item in plan["rules"]}
    assert set(by_use) == {"model", "report"}
    assert {rule["interval_days"] for rule in by_use.values()} == {3}
    assert {item["field_code"] for item in by_use["model"]["indicators"]} == {"lai", "agb_kg_ha"}
    tasks_path = study + "/collection-tasks"
    model_task = maize.post(tasks_path, headers=AUTH, json=_order(by_use["model"])).raise_for_status().json()
    model_payload = _actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840, "kg_ha"))
    second = _actual_values(lai=(4.0, "m2_m2"), agb_kg_ha=(840, "kg_ha"))["observations"][0]
    model_payload["observations"].append({**second, "record_ref": "second-record"})
    headers = {**AUTH, "Idempotency-Key": "v4-model-measurements"}
    maize.post(tasks_path + "/" + model_task["task_id"] + "/submission", headers=headers, json=model_payload).raise_for_status()
    for day, value in [(4, 4), (7, 5), (10, 6), (13, 7), (16, 8)]:
        business_date = "2025-04-%02d" % day
        task = maize.post(tasks_path, headers=AUTH,
                          json=_order(by_use["model"], business_date=business_date)).raise_for_status().json()
        payload = _actual_values(lai=(value, "m2_m2"), agb_kg_ha=(value * 280, "kg_ha"))
        payload["observations"][0].update(record_ref="model-%d" % day, observed_at=business_date + "T09:30:00+08:00")
        maize.post(tasks_path + "/" + task["task_id"] + "/submission", json=payload,
                   headers={**AUTH, "Idempotency-Key": str(uuid4())}).raise_for_status()
    products = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    lai = next(row for row in products["daily"] if row["variable_code"] == "lai")
    assert lai["value"] == expected_daily_value and len(lai["record_refs"]) == 2
    assert products["missing_report_indicators"] == ["canopy_cover"]

    datasets = study + "/datasets"
    frozen = maize.post(datasets, headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()
    previous = maize.get(datasets + "/" + frozen["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    assert previous["observations"]["rows"][0]["values"] == {"lai": expected_daily_value, "agb_kg_ha": 840.0}
    assert previous["collection_report"]["missing_report_indicators"] == ["canopy_cover"]

    report_task = maize.post(tasks_path, headers=AUTH, json=_order(by_use["report"])).raise_for_status().json()
    headers = {**AUTH, "Idempotency-Key": "v4-report-measurements"}
    maize.post(tasks_path + "/" + report_task["task_id"] + "/submission", headers=headers,
               json=_actual_values(canopy_cover=(0.6, "fraction"))).raise_for_status()
    frozen_with_report = maize.post(datasets, headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()
    current = maize.get(datasets + "/" + frozen_with_report["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    assert current["observations"] == previous["observations"]
    assert current["collection_report"]["report_summaries"][0]["value"] == 0.6
    assert maize.get(datasets + "/" + frozen["dataset_snapshot_id"], headers=AUTH).json() == previous
    for snapshot, expected in [(frozen, previous), (frozen_with_report, current)]:
        started = maize.post(study + "/runs", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                             json={"dataset_snapshot_id": snapshot["dataset_snapshot_id"], "operation": "train"}).raise_for_status().json()
        completed, _ = calculate_next(maize, ScientificRunner())
        assert completed["status"] == "succeeded" and completed["run_id"] == started["run_id"]
        path = study + "/runs/" + completed["run_id"]
        reopened = maize.get(path, headers=AUTH).raise_for_status().json()
        assert reopened["result_sha256"] == completed["result_sha256"]
        assert reopened["collection_report"] == expected["collection_report"]
        [trained] = reopened["result_json"]["pipeline"]["states"].values()
        assert [column["code"] for column in trained["target_columns"]] == ["agb_kg_ha"]
        assert [column["code"] for column in trained["feature_columns"]] == ["lai"]
        assert maize.get(path, headers={**AUTH, "X-Enterprise-Delegation": "other-company"}).status_code == 404


@pytest.mark.parametrize("same_day", [True, False])
def test_model_dataset_rejects_mixing_varieties_in_one_field_season(maize, monkeypatch, same_day):
    """不同品种的分项指标或跨日全量观测都不能合成同一个模型对象。"""
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], separate_target_schedule=same_day)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    if same_day:
        rules = sorted(plan["rules"], key=lambda row: row["interval_days"])
        observations = [
            (rules[0], "2025-04-01", {"lai": (2.1, "m2_m2")}),
            (rules[1], "2025-04-01", {"agb_kg_ha": (840, "kg_ha")}),
        ]
    else:
        [rule] = plan["rules"]
        values = {"lai": (2.1, "m2_m2"), "agb_kg_ha": (840, "kg_ha")}
        observations = [(rule, "2025-04-01", values), (rule, "2025-04-03", values)]
    tasks = study + "/collection-tasks"
    for index, (rule, day, values) in enumerate(observations):
        variety = "maize-variety-%d" % index
        task = maize.post(tasks, headers=AUTH, json=_order(rule, business_date=day, variety_no=variety)).raise_for_status().json()
        payload = _actual_values(**values)
        payload["variety_no"] = variety
        payload["observations"][0].update(record_ref="variety-observation-%d" % index, observed_at=day + "T09:30:00+08:00")
        maize.post(tasks + "/" + task["task_id"] + "/submission", json=payload,
                   headers={**AUTH, "Idempotency-Key": str(uuid4())}).raise_for_status()
    products = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    assert {row["variety_no"] for row in products["daily"]} == {"maize-variety-0", "maize-variety-1"}
    result = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
    assert result.status_code == 422 and "variet" in result.json()["detail"].lower()


def test_report_weather_uses_applied_source_snapshots_without_entering_model(maize, monkeypatch):
    """气象汇总可以保存和自动归组，可信快照参与报告，模型日表保留实测列。"""
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, weather_report=True)
    obj = maize.get(study, headers=AUTH).raise_for_status().json()["objects"][0]
    missing = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    assert missing["missing_report_indicators"] == ["canopy_cover", "precipitation_daily"]
    window = {"object": obj, "start_date": "2025-04-01", "end_date": "2025-04-03"}
    result = maize.post(study + "/input-acquisitions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                        json=window).raise_for_status().json()
    identity = UUID(result["acquisition_id"])
    sources = maize.app.state.research_runtime.sources
    with sources.store.engine.connect() as conn:
        token = conn.execute(select(dispatch.c.dispatch_token).where(dispatch.c.acquisition_id == identity)).scalar_one()
    claim = sources.claim(identity, token)
    monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")

    def provider(request):
        """走生产适配器，返回可核对平均值的测试天气。"""
        assert request.url.host == "archive-api.open-meteo.com"
        weather = weather_response(date(2025, 4, 1), date(2025, 4, 3))
        weather["daily"]["precipitation_sum"] = [1.0, 2.0, 9.0]
        return httpx.Response(200, json=weather)

    snapshots = execute_acquisition(claim["input"], lambda: None, transport=httpx.MockTransport(provider))
    [snapshot_id] = sources.complete(identity, UUID(claim["attempt_id"]), {"snapshots": snapshots}, None)["snapshot_ids"]
    products = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    [report] = products["report_summaries"]
    assert report["variable_code"] == "precipitation_daily" and report["value"] == 4.0
    assert report["source_snapshot_ids"] == [snapshot_id] and report["observed_days"] == 3
    assert products["missing_report_indicators"] == ["canopy_cover"] and products["daily"] == []
    interval = maize.get(study + "/collection-data", headers=AUTH, params={"start_date": "2025-04-02", "end_date": "2025-04-03"})
    assert interval.raise_for_status().json()["report_summaries"][0]["value"] == 5.5

    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    rule = next(item for item in plan["rules"] if item["use"] == "model")
    tasks = study + "/collection-tasks"
    task = maize.post(tasks, headers=AUTH, json=_order(rule)).raise_for_status().json()
    maize.post(tasks + "/" + task["task_id"] + "/submission", headers={**AUTH, "Idempotency-Key": str(uuid4())},
               json=_actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840, "kg_ha"))).raise_for_status()
    datasets = study + "/datasets"
    dataset = maize.post(datasets, headers=AUTH, json={"use_collection_tasks": True, "source_snapshot_ids": [snapshot_id]}).raise_for_status().json()
    saved = maize.get(datasets + "/" + dataset["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    assert saved["observations"]["rows"][0]["values"] == {"lai": 2.0, "agb_kg_ha": 840.0}
    assert saved["source_snapshot_ids"] == [] and saved["collection_report"]["report_summaries"] == [report]


def test_static_soil_report_keeps_one_reference_per_week():
    """土壤网格值展开到多日后仍只有一份参考证据，更新采用最新快照。"""
    code = "soil_phh2o"
    binding = {"code": "soilgrids_reference_soil_phh2o"}
    definition = {"collection_requirements": [{"source": "third_party", "variable_code": code, "catalog_binding": binding}],
                  "report": {"summaries": [{"variable_code": code, "operation": "mean", "period": "week"}]}}
    obj = {"field_ref": "field-a", "crop_code": "maize", "season_ref": "season"}
    snapshots = [
        {"snapshot_id": ident, "snapshot": {
            "binding": binding, "acquired_at": acquired_at, "support": {"temporal_support": "static"},
            "adapter": {"code": "simulated-only"}, "quality": {}, "evidence": [{"kind": "synthetic-test-fixture"}],
            "request": {"object": obj, "expected_revision": 1, "start_date": min(days), "end_date": max(days),
                        "reference_point": {"latitude": 39, "longitude": 116}},
            "observations": {"columns": [{"code": code, "name": "土壤pH", "unit": "dimensionless", "value_kind": "estimated"}],
                             "rows": [{"object": obj, "business_date": day, "values": {code: value}} for day in days]},
        }} for ident, acquired_at, days, value in (
            ("older", "2025-04-08T13:00:00Z", ["2025-04-01", "2025-04-02"], 6.7),
            ("newer", "2025-04-08T21:05:00+08:00", ["2025-04-02", "2025-04-03"], 6.8),
        )
    ]
    rows = source_report_rows(source_report_bindings(definition), snapshots, date(2025, 4, 1), date(2025, 4, 3))
    [report] = collection_products(definition, {"rules": []}, [], source_rows=rows)["report_summaries"]
    assert report["temporal_support"] == "static" and report["observed_days"] == 0
    assert report["value"] == 6.8 and report["source_snapshot_ids"] == ["newer"]


@pytest.mark.parametrize(("operation", "first", "second"), [
    ("mean", 110, 80), ("max", 120, 80), ("min", 100, 80), ("median", 110, 80), ("std", 10, 0),
])
def test_point_daily_aggregation_preserves_sample_identity(operation, first, second):
    """同地块两个采样点分别聚合，避免把点位株高写成地块均值。"""
    fields = [{"field_code": "height_cm", "code": "height_cm", "unit": "cm", "requirement": {"daily_aggregation": operation}}]
    plan = {"rules": [{"rule_code": "height_rule", "indicators": fields}]}
    date_reading = date(2025, 4, 1)
    field = {"field_ref": "one-field", "crop_code": "maize", "season_ref": "season"}
    accepted = [
        {"rule_code": "height_rule", "business_date": date_reading, "submission_id": point,
         "scope": {"object": field, "point_ref": point, "variety_no": "maize-variety"}, "records": [
             {"record_ref": str(value), "measurements": {"height_cm": {"value": value}}} for value in values
         ]}
        for point, values in (("point-a", [100, 120]), ("point-b", [80]))
    ]
    data = collection_products({}, plan, accepted)
    assert {row["point_ref"]: row["value"] for row in data["daily"]} == {"point-a": first, "point-b": second}


def test_incomplete_historical_receipt_cannot_be_merged_into_model_data():
    """历史回执也不能把不同样本的残缺字段拼成完整的日观测。"""
    fields = [{"field_code": code, "code": code, "unit": unit, "requirement": {"daily_aggregation": "mean"}}
              for code, unit in (("lai", "m2_m2"), ("agb_kg_ha", "kg_ha"))]
    plan = {"rules": [{"rule_code": "two_indicators", "indicators": fields}]}
    accepted = [{"rule_code": "two_indicators", "business_date": date(2025, 4, 1), "submission_id": "old-receipt",
                 "scope": {"object": {"field_ref": "field-a", "crop_code": "maize", "season_ref": "season"},
                           "point_ref": None, "variety_no": "maize-variety"}, "records": [
                     {"record_ref": "sample-a", "measurements": {"lai": {"value": 2.1}}},
                     {"record_ref": "sample-b", "measurements": {"agb_kg_ha": {"value": 840}}},
                 ]}]
    with pytest.raises(ValueError, match="sample-a.*agb_kg_ha"):
        collection_products({}, plan, accepted)
