# -*- coding: utf-8 -*-
# @Time    : 2026/12/09 18:08
# @Author  : Codex
# @File    : test_cross_frequency_alignment.py
"""使用发布版番茄目录验证多频预检、实施、原实测与构表之间的配对和溯源。"""

from copy import deepcopy
from datetime import date, timedelta
import os
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from modarchitect.api import create_app
from modarchitect.collection_catalog import plan_selection
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.drafts import draft_file
from modarchitect.collection_coverage import planned_model_coverage
from modarchitect.collection_schedule import planned_growth_stage
from modarchitect.sample_datasets import sample_model_table
from modarchitect.collection_frequency_diagnostics import frequency_alignment
from modarchitect.study_templates import template
from batch_shared_fixtures import BASE, HEADERS, SCOPE, binding, post, publish
from test_batch_implementation import assert_no_studies
from test_curated_10_templates_production_e2e import (
    _mock_variety_records,
    mlgrowth_stub_url as mlgrowth_stub_url,
)
from test_shared_collection_datasets import dataset
from test_research_runtime import ScientificRunner, WORKER, calculate_next, profiles_file


TEMPLATE = "tomato-microclimate-fruit-set"
MICRO = {
    "canopy_ppfd_observed": 560.0,
    "canopy_air_co2_ppm": 480.0,
    "root_zone_temperature_10cm": 22.5,
    "substrate_water_content_observed": 0.34,
}
TARGET = "fruit_set_count"


@pytest.fixture
def tomato_client(mlgrowth_stub_url, monkeypatch):
    """使用低权限 v3 真库和实际采集目录，仅替换上游品种登记 HTTP。"""
    address = os.getenv("MODARCHITECT_TEST_V3_DATABASE_URL")
    if not address:
        pytest.skip("Requires the isolated PostgreSQL v3 acceptance database")
    monkeypatch.setenv("MODARCHITECT_MLGROWTH_URL", mlgrowth_stub_url)
    with TestClient(create_app(database_url=address, api_key=HEADERS["X-Modarchitect-Api-Key"],
                               authentication_mode="api_key")) as client:
        yield client


def _tomato_plan(client, *, policy=None, month="05", target_window=1, micro_window=1):
    """从真实 v3 解析结果取准确表单版本，按初始间隔冻结计划。"""
    record = template(TEMPLATE)
    plan = deepcopy(record["definition"])
    plan["layout"]["study_template"] = {"id": TEMPLATE, "sha256": record["sha256"]}
    plan["observation_windows"] = [{"start_month_day": month + "-01", "end_month_day": month + "-29"}]
    plan["collection_timing"] = {"version": "2.0"}
    plan.pop("collection_plan", None)
    selection = plan_selection(plan)
    resolved = client.post("/api/v1/model-center/collection-items/resolve",
                           json=selection.model_dump(mode="json")).raise_for_status().json()
    assert resolved["unresolved"] == []
    plan["collection_plan"] = []
    for category in resolved["categories"]:
        for item in category["items"]:
            micro = item["item_code"] == "manual_tomato_micro_environment"
            plan["collection_plan"].append({
                "item_code": item["item_code"], "item_version": item["item_version"],
                "interval_days": 7 if micro else 3, "completion_window": {"duration_days": micro_window if micro else target_window},
                "assignment": "specified_collector", "collector_ref": "C1",
            })
    assert len(plan["collection_plan"]) == 2
    if policy is not None:
        plan["observation_alignment"] = {
            "version": "1.0", "purpose": "retrospective", "incomplete_rows": "exclude",
            "past_inputs": [{"variable_code": code, "max_age_days": 3,
                             "rationale": "合成验收验证同物候日龄约束，实际应用需独立检验代表性。"}
                            for code in policy],
        }
    return plan


def _tomato_application(client, saved, version, *, site, harvest="2025-06-22", plants=("TOMATO-P01-PLANT01",), extra_target_point=False):
    """根据各地块需求真实回执分别绑定点位输入和固定样株目标。"""
    study = binding(saved, version, site=site)
    study["crop_variety_no"] = "sim-tomato"
    study["harvest_date"] = harvest
    if extra_target_point:
        point = deepcopy(study["sampling_points"][0])
        point.update(point_ref="P02", name="额外样株点")
        point["geometry"]["coordinates"][0] += 0.001
        study["sampling_points"].append(point)
        for item in study["collection_locations"]:
            if item["item_code"] != "manual_tomato_micro_environment":
                item["point_refs"].append("P02")
                item["collectors"].append({"point_ref": "P02", "collector_ref": "C1"})
    required = post(client, "/studies/collection-requirements", study).raise_for_status().json()
    field = required["objects"][0]["object"]["field_ref"]
    rows = [{
        "rule_code": row["rule_code"], "field_ref": field, "point_ref": point,
        "collector_ref": "C1", "variety_no": "sim-tomato",
        **({"sample_refs": list(plants) if point == "P01" else ["TOMATO-P02-PLANT01"]} if row["unit_kind"] == "plant" else {}),
    } for row in required["manual_rules"]
      for point in (("P01", "P02") if extra_target_point and row["unit_kind"] == "plant" else ("P01",))]
    return {"study": study, "collection": {"bindings": rows, "auto_train": False}}


def _preview(client, payload, **query):
    """读取经过校验的 31B 完整覆盖，分页只约束任务列表。"""
    return post(client, "/studies/collection-preview", payload, query=query).raise_for_status().json()


def _submit_all(client, site, month="05"):
    """按冻结单位提交模拟时序值，真实记录日沿采集合同进入观测。"""
    response = client.get(BASE + "/collection-jobs", headers=HEADERS, params={
        **SCOPE, "collector_ref": "C1", "site_id": site, "limit": 50,
        "start_date": "2025-%s-01" % month, "end_date": "2025-%s-29" % month,
    })
    jobs = response.raise_for_status().json()["items"]
    assert len(jobs) == 15
    for job in jobs:
        day = job["window"]["start_date"]
        measurements = {
            code: {"value": MICRO[code] if code in MICRO else 2 + date.fromisoformat(day).day // 3,
                   "unit": spec["unit"]}
            for code, spec in job["form"]["fields"].items() if not spec.get("read_only")
        }
        sub = post(client, "/collection-jobs/" + job["job_id"] + "/submission", {
            "revision_sha256": job["revision_sha256"], "observations": [{
                "record_ref": "SIM-TOMATO-" + day, "observed_on": day, "measurements": measurements,
            }],
        }, query={"collector_ref": "C1"})
        assert sub.status_code == 200, sub.text
        assert sub.json()["adoptions"], sub.json()


def test_explicit_reject_retains_diagnostics_for_each_blocked_batch_field(tomato_client):
    """同一物理点 7/3 日历实际只遇两次；批量受阻仍可逐条看到差异，且零写入。"""
    client = tomato_client
    plan = _tomato_plan(client, policy=())
    plan["observation_alignment"]["incomplete_rows"] = "reject"
    draft = client.post("/designer/validate?include_frequency_alignment=true", json=plan).raise_for_status().json()
    assert draft["frequency_alignment"]["basis"] == "draft_intervals"
    assert draft["frequency_alignment"]["estimated_overlap_days"] is None
    invalid = deepcopy(plan)
    invalid["collection_plan"][0]["interval_days"] = "七天"
    normal = client.post("/designer/validate", json=invalid).raise_for_status().json()
    with_diagnosis = client.post("/designer/validate?include_frequency_alignment=true", json=invalid).raise_for_status().json()
    assert not normal["check"]["valid"] and with_diagnosis["check"] == normal["check"]
    saved, version = publish(client, plan)
    entries = []
    for label in ("plot-a", "plot-b"):
        payload = _tomato_application(client, saved, version, site=1000 + uuid4().int % 1000000)
        preview = _preview(client, payload, limit=1)
        assert _preview(client, payload, limit=5, offset=4)["preview_sha256"] == preview["preview_sha256"]
        coverage, alignment = preview["model_data_coverage"], preview["frequency_alignment"]
        assert coverage["can_activate"] is False and coverage["incomplete_policy"] == "reject"
        assert (coverage["planned_rows"], coverage["complete_rows"], coverage["incomplete_rows"]) == (10, 2, 8)
        assert alignment["status"] == "mismatched"
        assert (alignment["target_interval_days"], alignment["estimated_overlap_days"]) == (3, 2)
        assert {row["variable_code"] for row in alignment["mismatched_inputs"]} == MICRO.keys()
        for row in alignment["mismatched_inputs"]:
            assert (row["input_interval_days"], row["overlap_cycle_days"], row["estimated_overlap_days"]) == (7, 21, 2)
            assert row["overlap_rate"] == 0.2
            assert row["temporal_volatility"] == "fast_microclimate"
        assert [row["action"] for row in alignment["suggestions"]] == [
            "sync_intervals", "exclude_incomplete", "configure_past_inputs",
        ]
        assert all(row["caution"] and row["suggested_max_age_days"] is None for row in alignment["suggestions"][2]["inputs"])
        blocked = post(client, "/studies/implement", {**payload, "preview_sha256": preview["preview_sha256"]})
        assert blocked.status_code == 422, blocked.text
        del payload["study"]["design_id"], payload["study"]["design_version_id"]
        entries.append({"client_item_id": label, **payload})
    batch = {"design_id": saved["design_id"], "design_version_id": version["design_version_id"], "entries": entries}
    result = post(client, "/study-batches/collection-preview", batch).raise_for_status().json()
    assert result["can_confirm"] is False and "preview_sha256" not in result and result["total"] == 0
    assert all(not row["valid"] and row["message"] and row["frequency_alignment"] == alignment
               and row["model_data_coverage"] == coverage for row in result["entries"])
    assert post(client, "/study-batches", {**batch, "preview_sha256": "a" * 64}).status_code == 422
    assert_no_studies(client, saved)


@pytest.mark.parametrize("past,accepted", [
    ((), {1, 22}),
    (tuple(MICRO), {1, 4, 10, 16, 22, 25}),
])
def test_replay_real_template_from_preview_to_dataset(tomato_client, past, accepted):
    """显式排除仍收集所有原始任务；只有合法同日或历史输入进入准确样株观测行。"""
    client = tomato_client
    plan = _tomato_plan(client, policy=past)
    site = 1000 + uuid4().int % 1000000
    saved, version = publish(client, plan)
    payload = _tomato_application(client, saved, version, site=site)
    preview = _preview(client, payload)
    coverage = preview["model_data_coverage"]
    assert coverage["can_activate"] is True and coverage["incomplete_policy"] == "exclude"
    assert coverage["same_day_rows"] == 2
    assert coverage["complete_rows"] == len(accepted)
    assert coverage["past_input_rows"] == len(accepted) - 2
    assert coverage["incomplete_rows"] == 10 - len(accepted)
    assert coverage["threshold_summary"] and coverage["paired_threshold_summary"]
    assert preview["frequency_alignment"]["estimated_overlap_days"] == 2
    response = post(client, "/studies/implement", {**payload, "preview_sha256": preview["preview_sha256"]})
    assert response.status_code == 201, response.text
    study = response.json()["study"]["study_id"]
    from manual_dispatch_fixtures import materialize_study

    materialize_study(client, study)
    _submit_all(client, site)
    snapshot = dataset(client, study)["dataset_snapshot_id"]
    result = client.get(BASE + "/studies/" + study + "/datasets/" + snapshot, params=SCOPE, headers=HEADERS).raise_for_status().json()
    rows = result["observations"]["rows"]
    assert {date.fromisoformat(row["business_date"]).day for row in rows} == accepted
    assert all(row["sample"]["sample_ref"] == "TOMATO-P01-PLANT01" for row in rows)
    evidence = result["observation_alignment"]
    assert len(evidence["excluded_rows"]) == 10 - len(accepted)
    actual = {(entry["target_identity"][1], entry["variable_code"], entry["source_date"], entry["age_days"])
              for entry in evidence["values"] if entry["age_days"] > 0}
    expected = {(day["business_date"], entry["variable_code"], entry["source_date"], entry["age_days"])
                for day in coverage["days"] for entry in day.get("past_input_sources", [])}
    assert actual == expected
    assert all(entry["age_days"] == 0 for entry in evidence["values"] if entry["variable_code"] == TARGET)
    if past:
        assert ("2025-05-10", "canopy_ppfd_observed", "2025-05-08", 2) in actual
        assert len(actual) == 4 * (len(accepted) - 2)
    else:
        assert actual == set()


def test_daily_tomato_candidate_uses_the_same_point_and_plant_alignment(tomato_client, monkeypatch, tmp_path):
    """两个训练地块按原模板形成各六组，查摘要不能再次准备材料。"""
    from manual_dispatch_fixtures import materialize_study
    from modarchitect.studies import ResearchStudies
    from modarchitect.study_overviews import install_study_inputs

    client = tomato_client
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    saved, version = publish(client, _tomato_plan(client, policy=tuple(MICRO)))
    first = 1000 + uuid4().int % 1000000
    studies = []
    for site in (first, first + 1):
        payload = _tomato_application(client, saved, version, site=site)
        review = _preview(client, payload)
        assert review["model_data_coverage"]["complete_rows"] == 6
        result = post(client, "/studies/implement", {**payload, "preview_sha256": review["preview_sha256"]})
        study = result.raise_for_status().json()["study"]["study_id"]
        materialize_study(client, study)
        _submit_all(client, site)
        studies.append(study)

    runtime = client.app.state.research_runtime
    install_study_inputs(runtime, studies[:1], refresh=True, views={"readiness", "growth"})
    anchor = "/studies/" + studies[0]
    post(client, anchor + "/training-scope", {"study_ids": studies}).raise_for_status()
    assert runtime.overviews.dispatch()["status"] == "published"
    monkeypatch.setattr(ResearchStudies, "dataset_content", lambda *_a, **_kw: pytest.fail("摘要读取触发构表"))
    response = client.get(BASE + anchor + "/published-overview", params={**SCOPE, "view": "overview"}, headers=HEADERS)
    result = response.raise_for_status().json()
    assert result["status"] == "current"
    readiness = result["data"]["readiness"]
    summary = readiness["dataset_summary"]
    assert summary["total_rows"] == summary["training_rows"] + summary["dev_validation_rows"] == 12
    assert runtime.overviews.dispatch()["status"] == "idle"


def test_completion_windows_and_past_only_within_the_same_stage(tomato_client):
    """有效窗口可增加同日行，跨物候的较早原位值和未来观测仍不可替代。"""
    client = tomato_client
    plan = _tomato_plan(client, month="04", policy=tuple(MICRO), micro_window=2)
    saved, version = publish(client, plan)
    payload = _tomato_application(client, saved, version, site=1000 + uuid4().int % 1000000)
    coverage = _preview(client, payload)["model_data_coverage"]
    assert coverage["can_activate"] is True
    days = {row["business_date"]: row for row in coverage["days"]}
    assert days["2025-04-10"]["complete_rows"] == 1
    # 04-08 属出苗期，窗口后的 04-09 属营养生长；只有后者可供 04-10 配对。
    assert set((row["source_date"], row["age_days"]) for row in days["2025-04-10"]["past_input_sources"]) == {("2025-04-09", 1)}
    assert days["2025-04-07"]["complete_rows"] == 0
    assert days["2025-04-25"]["complete_rows"] == 0


def test_strict_preview_reports_same_day_partial_arrangement_inside_windows(tomato_client):
    """严格确认仍被拒绝，排除建议展示完成窗口内可证实的纯同日配对。"""
    client = tomato_client
    plan = _tomato_plan(client, micro_window=2, policy=())
    plan["observation_alignment"]["incomplete_rows"] = "reject"
    saved, version = publish(client, plan)
    payload = _tomato_application(client, saved, version, site=1000 + uuid4().int % 1000000)
    preview = _preview(client, payload)
    assert preview["model_data_coverage"]["can_activate"] is False
    diagnosis = preview["frequency_alignment"]
    assert diagnosis["estimated_overlap_days"] == 2
    window = diagnosis["completion_window"]
    assert window["same_day_dates"] == window["same_day_rows"] == 3
    assert window["threshold_summary"]
    assert all(row["window_overlap_days"] == 3 for row in diagnosis["mismatched_inputs"])


@pytest.mark.parametrize("policy", [None, tuple(MICRO)])
def test_zero_overlap_blocks_default_and_explicit_exclude(tomato_client, policy):
    """统一间隔也不能弥补互斥生育阶段，缺行排除不授予零观测实施资格。"""
    client = tomato_client
    plan = _tomato_plan(client, month="04", policy=policy, micro_window=2)
    phase = _mock_variety_records()["tomato"][1]["template_sha256"]
    for item in plan["collection_plan"]:
        micro = item["item_code"] == "manual_tomato_micro_environment"
        item.update(interval_days=3, growth_stages={"mode": "selected", "template_sha256": phase,
                                                    "stage_codes": ["sowing" if micro else "vegetative"]})
    saved, version = publish(client, plan)
    payload = _tomato_application(client, saved, version, site=1000 + uuid4().int % 1000000)
    preview = _preview(client, payload)
    assert preview["frequency_alignment"]["status"] == "mismatched"
    assert preview["frequency_alignment"]["estimated_overlap_days"] == 0
    coverage = preview["model_data_coverage"]
    assert coverage["complete_rows"] == coverage["past_input_rows"] == 0
    assert coverage["can_activate"] is False and coverage["incomplete_rows"] > 0
    result = post(client, "/studies/implement", {**payload, "preview_sha256": preview["preview_sha256"]})
    assert result.status_code == 422, result.text
    assert_no_studies(client, saved)


def test_diagnostics_prioritize_sync_and_finite_window_for_slow_catalog_observation():
    """缓变诊断只提出候选日龄，处理效应、等频齐全不会生成不相容建议。"""
    plan = deepcopy(template(TEMPLATE)["definition"])
    plan["collection_requirements"][0]["catalog_binding"]["code"] = "soil_nitrate_n_0_20cm"
    schedules = [
        {"interval_days": 3, "variable_codes": [TARGET], "item_code": "target", "item_version": "1"},
        {"interval_days": 7, "variable_codes": ["canopy_ppfd_observed"], "item_code": "soil", "item_version": "1"},
    ]
    diagnostic = frequency_alignment(plan, schedules)
    assert diagnostic["mismatched_inputs"][0]["temporal_volatility"] == "slow"
    assert diagnostic["suggestions"][-1]["inputs"] == [{"variable_code": "canopy_ppfd_observed", "suggested_max_age_days": 1}]
    plan["objective"] = "treatment_effect"
    assert [row["action"] for row in frequency_alignment(plan, schedules)["suggestions"]] == ["sync_intervals", "exclude_incomplete"]
    schedules[1]["interval_days"] = 3
    assert frequency_alignment(plan, schedules)["status"] == "aligned"



def _occurrence(day, end, codes, sample, stage=None):
    """构造已授权的冻结事件，用于精确验证窗口和物候投影。"""
    rules = {"indicators": [{"variable": {"code": code}} for code in codes]}
    if stage:
        rules["growth_stages"] = stage
    return {"kind": "manual", "business_date": date.fromisoformat(day), "identity_sha256": day + str(sample),
            "spec": {"request": {"field_ref": "F1", "variety_no": "V1", "point_ref": "P01", "sample_ref": sample},
                     "collection_window": {"start_date": day, "end_date": end}, "rule": rules}}


def test_zero_day_onset_uses_each_rules_stage_in_projection_and_final_table():
    """同日的零天播种标记并不使两项选中同一持续阶段的观测无法配对。"""
    plan = deepcopy(template(TEMPLATE)["definition"])
    plan["observation_alignment"] = {
        "incomplete_rows": "exclude",
        "past_inputs": [{"variable_code": code, "max_age_days": 3, "rationale": "工程复现场景"} for code in MICRO],
    }
    obj = {"field_ref": "F1", "season_ref": "V1-2026", "crop_code": "tomato"}
    snapshot = {"template_sha256": "a" * 64, "durations_sha256": "b" * 64,
                "variety_no": "V1", "sowing_date": "2026-04-01",
                "stages": [
                    {"code": "sowing", "duration_days": 0, "same_day_onset": True, "start_date": "2026-04-01", "end_date": "2026-04-01"},
                    {"code": "vegetative", "duration_days": 12, "start_date": "2026-04-01", "end_date": "2026-04-12"},
                ]}
    context = {"objects": [{"object": obj}], "variety_stage_schedule": snapshot}
    stage = {"template_sha256": snapshot["template_sha256"], "stage_codes": ["vegetative"]}
    events = [
        _occurrence("2026-04-01", "2026-04-01", MICRO, None, stage),
        _occurrence("2026-04-02", "2026-04-02", [TARGET], "PLANT1", stage),
        _occurrence("2026-04-11", "2026-04-12", [TARGET], "PLANT1", stage),
    ]
    coverage = planned_model_coverage(plan, context, events)
    assert coverage["complete_rows"] == coverage["past_input_rows"] == 1
    daily = []
    for event in events:
        rule = event["spec"]["rule"]
        request = event["spec"]["request"]
        for item in rule["indicators"]:
            code = item["variable"]["code"]
            daily.append({**request, "object": obj, "business_date": event["business_date"].isoformat(),
                          "planned_growth_stage": planned_growth_stage(context, rule, event["business_date"]),
                          "variable_code": code, "value": MICRO.get(code, 0), "submission_ids": [code],
                          "unit_kind": "point" if code in MICRO else "plant"})
    products = {"issues": [], "daily": daily}
    table, _ = sample_model_table(plan, products)
    assert [row.business_date.isoformat() for row in table.rows] == ["2026-04-02"]
    assert {row["age_days"] for row in products["alignment_evidence"]["values"] if row["variable_code"] in MICRO} == {1}


def test_window_projection_respects_distinct_plants_and_excludes_unmatched_quadrats():
    """显式跨尺度聚合需要两个实际样株，同日窗口允许第二个样方完成。"""
    plan = deepcopy(template("tomato-truss-morph-fruit-harvest")["definition"])
    plan["observation_alignment"]["incomplete_rows"] = "exclude"
    for row in plan["observation_alignment"]["scale_aggregations"]:
        row["min_samples"] = 2
    features = [row["variable_code"] for row in plan["observation_alignment"]["scale_aggregations"]]
    targets = plan["evaluation"]["target_codes"]
    obj = {"field_ref": "F1", "season_ref": "V1-2026", "crop_code": "tomato"}
    context = {"objects": [{"object": obj}]}
    events = [
        _occurrence("2026-05-01", "2026-05-01", features, "PLANT1"),
        _occurrence("2026-05-01", "2026-05-01", features, "PLANT2"),
        _occurrence("2026-05-01", "2026-05-01", targets, "Q1"),
        _occurrence("2026-05-07", "2026-05-08", features, "PLANT1"),
        _occurrence("2026-05-08", "2026-05-08", features, "PLANT2"),
        _occurrence("2026-05-08", "2026-05-08", targets, "Q1"),
    ]
    predicted = planned_model_coverage(plan, context, events)
    assert predicted["can_activate"] is True
    assert predicted["basis"] == "completion_window_feasibility"
    assert predicted["complete_rows"] == 2
    missing_plant = planned_model_coverage(plan, context, [event for position, event in enumerate(events) if position != 4])
    assert missing_plant["can_activate"] is True and missing_plant["complete_rows"] == 1



def _submit_scheduled_tomato(client, jobs, dates, start):
    """在指定业务日录入模拟田间原值，确保同日三株共享点位背景并保留各自目标。"""
    for job in jobs:
        observed_on = job["window"]["start_date"]
        if observed_on not in dates:
            continue
        day = (date.fromisoformat(observed_on) - start).days
        sample = job["scope"]["sample_ref"]
        values = {"canopy_ppfd_observed": 480.0 + 2 * day, "canopy_air_co2_ppm": 425.0 + day,
                  "root_zone_temperature_10cm": 21.0 + day / 50, "substrate_water_content_observed": 0.29 + day / 1000,
                  TARGET: 3 + day // 7 + (int(sample[-1]) if sample else 0)}
        measurements = {code: {"value": values[code], "unit": spec["unit"]}
                        for code, spec in job["form"]["fields"].items() if not spec.get("read_only")}
        response = post(client, "/collection-jobs/" + job["job_id"] + "/submission", {
            "revision_sha256": job["revision_sha256"], "observations": [{
                "record_ref": "D1-SIM-" + observed_on, "observed_on": observed_on, "measurements": measurements,
            }],
        }, query={"collector_ref": "C1"})
        assert response.status_code == 200 and response.json()["adoptions"], response.text


def test_default_tolerance_freezes_only_complete_same_day_rows_and_trains(tomato_client, monkeypatch, tmp_path):
    """D1：零新增请求字段，单地块和批量采用同一预检，真库封存快照并执行真实随机森林。"""
    client = tomato_client
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    plan = _tomato_plan(client)
    assert plan.get("observation_alignment") is None
    plan["observation_windows"] = [{"start_month_day": "05-01", "end_month_day": "07-31"}]
    for requirement in plan["collection_requirements"]:
        requirement["minimum_observations_per_unit"] = 3
    saved, version = publish(client, plan)
    site = 1000 + uuid4().int % 1000000
    plants = ("TOMATO-P01-PLANT01", "TOMATO-P01-PLANT02", "TOMATO-P01-PLANT03")
    payload = _tomato_application(client, saved, version, site=site, harvest="2025-07-31", plants=plants)
    checked = _preview(client, payload)
    coverage = checked["model_data_coverage"]
    assert coverage["can_activate"] is True
    assert (coverage["planned_rows"], coverage["complete_rows"], coverage["incomplete_rows"]) == (93, 15, 78)
    assert coverage["incomplete_policy"] == "exclude" and coverage["incomplete_policy_source"] == "default_same_day"
    assert checked["frequency_alignment"]["status"] == "mismatched"
    assert checked["frequency_alignment"]["estimated_overlap_days"] == 5
    assert checked["frequency_alignment"]["incomplete_rows_policy"] == "exclude"
    assert coverage["paired_threshold_summary"]
    batch_entry = deepcopy(payload)
    del batch_entry["study"]["design_id"], batch_entry["study"]["design_version_id"]
    batch = {"design_id": saved["design_id"], "design_version_id": version["design_version_id"],
             "entries": [{"client_item_id": "plot-a", **batch_entry}]}
    batch_preview = post(client, "/study-batches/collection-preview", batch).raise_for_status().json()
    assert batch_preview["can_confirm"] is True
    assert batch_preview["entries"][0]["model_data_coverage"] == coverage
    result = post(client, "/studies/implement", {**payload, "preview_sha256": checked["preview_sha256"]})
    assert result.status_code == 201, result.text
    study = result.json()["study"]["study_id"]
    from manual_dispatch_fixtures import materialize_study

    materialize_study(client, study)
    assert result.json()["application"]["settings_json"]["default_same_day_alignment"] is True
    path = BASE + "/studies/" + study
    frozen = client.get(path + "/plan", params=SCOPE, headers=HEADERS).raise_for_status().json()
    assert frozen["version"]["definition"]["research_plan"].get("observation_alignment") is None
    assert frozen["version"]["contract_sha256"] == version["contract_sha256"]
    jobs = client.get(BASE + "/collection-jobs", params={**SCOPE, "collector_ref": "C1", "site_id": site,
                      "start_date": "2025-05-01", "end_date": "2025-07-31", "limit": 200}, headers=HEADERS).raise_for_status().json()["items"]
    assert len(jobs) == 107
    empty = post(client, "/studies/" + study + "/datasets", {"use_collection_tasks": True})
    assert empty.status_code == 422 and "no complete target sampling records" in empty.text
    start = date(2025, 5, 1)
    days = [(start + timedelta(days=offset)).isoformat() for offset in range(0, 92, 21)]
    extras = {"2025-05-04", "2025-05-08"}
    _submit_scheduled_tomato(client, jobs, set(days[:2]) | extras, start)
    waiting = post(client, "/studies/" + study + "/initial-training", {}).raise_for_status().json()
    assert waiting["dataset_id"] is None and waiting["run_id"] is None
    assert any(issue["rule"] == "sampling_requirements" for issue in waiting["training_json"]["issues"])
    _submit_scheduled_tomato(client, jobs, set(days[2:]), start)
    queued = post(client, "/studies/" + study + "/initial-training", {}).raise_for_status().json()
    assert queued["dataset_id"] and queued["run_id"], queued
    dataset_path = path + "/datasets/" + queued["dataset_id"]
    content = client.get(dataset_path, params=SCOPE, headers=HEADERS).raise_for_status().json()
    rows = content["observations"]["rows"]
    assert len(rows) == 15 and {row["business_date"] for row in rows} == set(days)
    assert {column["code"] for column in content["observations"]["columns"]} == {*MICRO, TARGET}
    assert len(content["sampling_observations"]) == 35
    evidence = content["observation_alignment"]
    assert evidence["policy_source"] == "default_same_day" and evidence["policy"]["past_inputs"] == []
    assert len(evidence["values"]) == 75
    assert all(value["age_days"] == 0 and value["source_date"] == value["target_identity"][1] for value in evidence["values"])
    assert len(evidence["excluded_rows"]) == 3
    assert {row["missing_indicator"] for row in evidence["excluded_rows"]} <= set(MICRO)
    assert {row["identity"][1] for row in evidence["excluded_rows"]} == {"2025-05-04"}
    raw = client.get(path + "/collection-data", params=SCOPE, headers=HEADERS).raise_for_status().json()
    assert {row["business_date"] for row in raw["daily"]} == set(days) | extras
    strict = deepcopy(plan)
    strict["observation_alignment"] = {"incomplete_rows": "reject", "past_inputs": []}
    with pytest.raises(ValueError, match="does not cover sample"):
        sample_model_table(strict, raw)
    runner = ScientificRunner()
    executed, _ = calculate_next(client, runner)
    assert executed["run_id"] == queued["run_id"] and executed["status"] == "succeeded"
    assert "random_forest_training" in runner.calls
    duplicate = post(client, "/studies/" + study + "/initial-training", {})
    assert duplicate.status_code == 409
    assert duplicate.json()["training_submission"]["existing_run_id"] == queued["run_id"]
    finished = post(client, "/studies/" + study + "/scope-training/" + queued["run_id"] + "/model", {}).raise_for_status().json()
    assert finished["model_id"] and finished["dataset_snapshot_id"] == queued["dataset_id"]
    growth_path = BASE + "/designs/" + saved["design_id"] + "/growth-pipeline"
    growth = client.get(growth_path, params={**SCOPE, "study_id": study}, headers=HEADERS).raise_for_status().json()
    assert growth["dataset_card"]["snapshot_code"] == growth["training_card"]["dataset_snapshot_code"] == "D01"
    assert growth["dataset_card"]["total_rows"] == 15
    assert client.get(dataset_path, params=SCOPE, headers=HEADERS).raise_for_status().json() == content


def test_default_tolerance_uses_completion_window_and_still_blocks_unpaired_locations(tomato_client):
    """合法窗口内的额外同日可采用，已有完整 P01 行也不能抵消 P02 的位置错配。"""
    client = tomato_client
    saved, version = publish(client, _tomato_plan(client, micro_window=2))
    good = _tomato_application(client, saved, version, site=1000 + uuid4().int % 1000000)
    checked = _preview(client, good)
    assert checked["model_data_coverage"]["can_activate"] is True
    assert checked["model_data_coverage"]["basis"] == "completion_window_feasibility"
    assert checked["model_data_coverage"]["same_day_rows"] == 3
    bad = _tomato_application(client, saved, version, site=1000 + uuid4().int % 1000000, extra_target_point=True)
    checked = _preview(client, bad)
    coverage = checked["model_data_coverage"]
    assert coverage["complete_rows"] > 0 and coverage["can_activate"] is False
    assert set(row["variable_code"] for row in coverage["unpaired_locations"]) == set(MICRO)
    assert all(row["point_refs"] == ["P02"] for row in coverage["unpaired_locations"])
    assert post(client, "/studies/implement", {**bad, "preview_sha256": checked["preview_sha256"]}).status_code == 422
    assert_no_studies(client, saved)


def test_default_tolerance_never_ignores_an_unscheduled_required_indicator():
    """未排程的模型变量仍缺资格，不能把错误配置当成普通时间缺口。"""
    plan = template(TEMPLATE)["definition"]
    obj = {"field_ref": "F1", "season_ref": "S2026", "crop_code": "tomato"}
    features = list(MICRO)[1:]
    coverage = planned_model_coverage(plan, {"objects": [{"object": obj}]}, [
        _occurrence("2026-05-01", "2026-05-01", features, None),
        _occurrence("2026-05-01", "2026-05-01", [TARGET], "PLANT1"),
    ])
    assert coverage["unscheduled_indicators"] == ["canopy_ppfd_observed"]
    assert coverage["can_activate"] is False and coverage["complete_rows"] == 0
    assert "incomplete_policy_source" not in coverage



def test_t1_preview_is_present_before_saving_or_implementing_tomato(tomato_client, monkeypatch):
    """同一预警从无状态校验、方案创建和旧草稿回读取得，摘要与授权沿原合同。"""
    client = tomato_client
    plan = _tomato_plan(client)
    proposal = draft_file(plan)
    draft = client.post("/designer/validate", json=plan).raise_for_status().json()
    alignment = draft["frequency_alignment"]
    assert alignment["status"] == "mismatched"
    assert alignment["basis"] == "draft_intervals" and alignment["estimated_overlap_days"] is None
    estimated = alignment["cadence_estimate"]
    assert estimated == {
        "basis": "common_start_periodic",
        "reference_target_interval_days": 3,
        "overlap_cycle_days": 21,
        "expected_overlaps_per_30_days": pytest.approx(30 / 21),
        "aligned_first_30_days_count": 2,
        "estimated_target_overlap_rate": pytest.approx(3 / 21),
    }
    assert all(row["overlap_cycle_days"] == 21 and row["cadence_estimate"] == estimated
               for row in alignment["mismatched_inputs"])
    for phrase in ("同日起采", "每 21 天", "每 30 天约 1.43 次", "14.29%", "统一频率", "3 天与 6 天", "地块训练"):
        assert phrase in alignment["warning"]
    assert alignment["warning"] == alignment["suggestions"][0]["message"]
    for route, body in (("/plans/validate", plan), ("/configurations/check", proposal)):
        assert post(client, route, body).raise_for_status().json()["frequency_alignment"] == alignment

    key = str(uuid4())
    created = post(client, "/design-drafts", proposal, key=key).raise_for_status().json()
    assert created["frequency_alignment"] == alignment
    assert created["configuration_sha256"] == identity_sha256(created["configuration"])
    assert "frequency_alignment" not in created["configuration"]["definition"]
    assert post(client, "/design-drafts", proposal, key=key).raise_for_status().json() == created
    saved_path = "/design-drafts/" + created["design_id"]
    assert post(client, saved_path + "/check", {}).raise_for_status().json()["frequency_alignment"] == alignment
    assert client.get(BASE + saved_path, params=SCOPE, headers=HEADERS).raise_for_status().json()["frequency_alignment"] == alignment

    receipt = post(client, "/design-saves", {"configuration": proposal, **SCOPE}).raise_for_status().json()
    assert set(receipt) == {"design_id", "configuration_sha256", "revision"}
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "time-alignment-default-warning-" * 2)
    client.get("/api/v1/workspace/session").raise_for_status()
    headers = {"X-Workspace-Request": "1", "Idempotency-Key": str(uuid4())}
    workspace = client.post("/api/v1/workspace/plans", headers=headers, json={"definition": plan}).raise_for_status().json()
    assert workspace["frequency_alignment"] == alignment
    assert workspace["configuration_sha256"] == identity_sha256(workspace["configuration"])


@pytest.mark.parametrize("input_interval,cycle,first_30,rate,status", [
    (7, 21, 2, 1 / 7, "mismatched"),
    (6, 6, 5, 1 / 2, "mismatched"),
    (3, 3, 10, 1, "aligned"),
])
def test_t1_periodic_estimates_use_an_explicit_reference_window(input_interval, cycle, first_30, rate, status):
    """倍数调度与同频的理论采集次数保持不同，实际日历统计仍留空。"""
    plan = template(TEMPLATE)["definition"]
    schedules = [
        {"item_code": "target", "item_version": "1", "interval_days": 3, "variable_codes": [TARGET]},
        {"item_code": "micro", "item_version": "1", "interval_days": input_interval, "variable_codes": list(MICRO)},
    ]
    result = frequency_alignment(plan, schedules)
    estimate = result["cadence_estimate"]
    assert result["status"] == status and result["estimated_overlap_days"] is None
    assert estimate["overlap_cycle_days"] == cycle
    assert estimate["expected_overlaps_per_30_days"] == pytest.approx(30 / cycle)
    assert estimate["aligned_first_30_days_count"] == first_30
    assert estimate["estimated_target_overlap_rate"] == pytest.approx(rate)
    assert ("warning" in result) is (status == "mismatched")


def test_t1_combines_all_fixed_periods_and_marks_incomplete_schedule_estimates():
    """多个固定输入的共同周期不能取单项最好覆盖；无周期输入出现时只提示可计算的配对。"""
    plan = template(TEMPLATE)["definition"]
    names = list(MICRO)
    schedules = [
        {"item_code": "target", "item_version": "1", "interval_days": 3, "variable_codes": [TARGET]},
        {"item_code": "micro", "item_version": "1", "interval_days": 7, "variable_codes": names[:2]},
        {"item_code": "root", "item_version": "1", "interval_days": 6, "variable_codes": names[2:]},
    ]
    result = frequency_alignment(plan, schedules)
    assert result["cadence_estimate"]["overlap_cycle_days"] == 42
    assert result["cadence_estimate"]["aligned_first_30_days_count"] == 1
    assert {row["overlap_cycle_days"] for row in result["mismatched_inputs"]} == {6, 21}
    schedules[2]["interval_days"] = None
    partial = frequency_alignment(plan, schedules)
    assert partial["status"] == "mismatched" and "cadence_estimate" not in partial
    assert "仅估算" in partial["warning"] and "约 1.43 次" in partial["warning"]
