# -*- coding: utf-8 -*-
# @Time    : 2026/12/12 14:47
# @Author  : Codex
# @File    : test_potato_historical_entry.py
"""真实 HTTP 与隔离 PG 验收马铃薯历史补录，不用重复安排虚增原观测。"""

from copy import deepcopy
from uuid import uuid4

import pytest

from batch_shared_fixtures import (
    application_payload, binding, plan_case, post, publish, research_client as research_client,
)
from manual_dispatch_fixtures import materialize_study
from modarchitect.collection_archives import archive_manifest
from modarchitect.crop_growth_stages import CropGrowthStages, CropObservationStage
from modarchitect.system_inputs import configure_input
from test_shared_collection_concurrency import concurrent
from test_shared_collection_jobs import jobs, submit_job


@pytest.fixture
def site(monkeypatch):
    """模拟品种阶段上游，保留实际块茎形成期门槛。"""
    catalog = CropGrowthStages(crop_code="potato", status="approved", template_sha256="a" * 64,
        items=(CropObservationStage(code="early", name="模拟前期", bbch_code="10"),
               CropObservationStage(code="tuber_formation", name="模拟块茎形成", bbch_code="40")))
    for module in ("collection_catalog", "crop_growth_stages"):
        monkeypatch.setattr("modarchitect.%s.read_crop_growth_stages" % module, lambda crop: catalog)
    schedule = dict(template_sha256="a" * 64, variety_no="sim-potato", sowing_date="2025-02-01",
        durations_sha256="b" * 64, stage_catalog=catalog.model_dump(mode="json"),
        stages=[dict(code="early", name="模拟前期", start_date="2025-02-01", end_date="2025-03-31", duration_days=59),
                dict(code="tuber_formation", name="模拟块茎形成", start_date="2025-04-01",
                     end_date="2025-04-30", duration_days=30)])
    monkeypatch.setattr("modarchitect.crop_varieties.read_variety_stage_schedule",
                        lambda *args, **kwargs: deepcopy(schedule))
    return 10000000 + uuid4().int % 100000000


def request_for(client, site, person, interval):
    """按冻结规则生成逐日模拟样方，两个方案只在首日共用同一实体。"""
    plan = plan_case()
    target = configure_input("sampling_indicator:tuber_dm_kg_ha@1.1.0", {}, "target")
    plan.update(name="模拟马铃薯土壤和块茎", crop_code="potato")
    plan["variables"][-1] = target["variable"]
    plan["collection_requirements"][-1] = target["requirement"]
    plan["input_recipes"]["observations"]["variable_codes"][-1] = "tuber_dm_kg_ha"
    plan["input_recipes"]["regression_config"]["value"]["targets"] = ["tuber_dm_kg_ha"]
    plan["evaluation"]["target_codes"] = ["tuber_dm_kg_ha"]
    plan["collection_plan"] = [
        {"item_code": item["item_code"], "item_version": item["item_version"], "enabled": True,
         "interval_days": interval, "completion_window": {"duration_days": 1 if interval == 7 else 2},
         "growth_stages": {"mode": "selected", "stage_codes": ["tuber_formation"], "template_sha256": "a" * 64}}
        for item in archive_manifest()["items"]
        if item["item_code"] in {"manual_potato_soil_testing", "manual_potato_tuber_harvest"}]
    study = binding(*publish(client, plan), site=site, collector=person)
    study.update(crop_variety_no="sim-potato", sowing_date="2025-02-01")
    body = application_payload(client, study)
    rules = post(client, "/studies/collection-requirements", study).raise_for_status().json()["manual_rules"]
    for item in body["collection"]["bindings"]:
        item["variety_no"] = "sim-potato"
        rule = next(r for r in rules if r["rule_code"] == item["rule_code"])
        if rule["unit_kind"] == "quadrat":
            item["samples_by_date"] = {day: ["SIM-" + day] for day in rule["planned_dates"]}
    return body


def apply_plan(client, site, person, interval):
    """真实实施并推进一次后台物化，取第一天样方作业。"""
    result = post(client, "/studies/implement", request_for(client, site, person, interval))
    assert result.status_code == 201, result.text
    materialize_study(client, result.json()["study"]["study_id"])
    return next(row for row in jobs(client, person, site=site) if row["scope"]["sample_ref"] == "SIM-2025-04-01")


def test_two_collectors_record_one_historical_harvest(research_client, site):
    """旧新两人不同作业，同时提交仅一人成功，另一人不能重复登记，成功请求可重放。"""
    client = research_client
    old = apply_plan(client, site, "C1", 7)
    new = apply_plan(client, site, "C2", 4)
    assert old["job_id"] != new["job_id"]
    # 已有 C2 作业后相同人员的新研究还需经过逐项登记路径。
    assert apply_plan(client, site, "C2", 4)["job_id"] == new["job_id"]
    assert len(jobs(client, "C1", site=site)) == 4
    assert len(jobs(client, "C2", site=site)) == 6
    results = concurrent([lambda row=row: submit_job(client, row, collector=row["collector_ref"],
                          key="repeatable-harvest") for row in (old, new)])
    assert sorted(r.status_code for r, _ in results) == [200, 409]
    for row, (response, payload) in zip((old, new), results, strict=True):
        person = row["collector_ref"]
        current = next(j for j in jobs(client, person, site=site) if j["job_id"] == row["job_id"])
        if response.status_code == 409:
            assert response.json()["code"] == "physical_sample_already_recorded"
            assert "已录入" in response.json()["message"] == response.json()["detail"]
            assert current["observations"] == []
        else:
            assert len(current["observations"]) == 1
            assert len(response.json()["adoptions"]) == (1 if person == "C1" else 2)
            replay = post(client, "/collection-jobs/" + row["job_id"] + "/submission", payload,
                query={"collector_ref": person}, key="repeatable-harvest")
            assert replay.status_code == 200 and replay.json() == response.json()


def test_existing_harvest_and_unexpired_plans_remain_protected(research_client, site, monkeypatch):
    """当天仍可执行的安排不能跨人重复采收。已录入后不再新增跨人补录。"""
    from datetime import datetime, timezone

    client = research_client
    first = apply_plan(client, site, "C1", 7)
    payload = request_for(client, site, "C2", 4)
    with monkeypatch.context() as clock:
        clock.setattr("modarchitect.persistence.shared_collection_registration.now",
                      lambda: datetime(2025, 4, 2, 8, tzinfo=timezone.utc))
        refused = post(client, "/studies/implement", payload)
        assert refused.status_code == 409
        assert refused.json()["code"] == "physical_sample_assignment_conflict"
    assert submit_job(client, first)[0].status_code == 200
    recorded = post(client, "/studies/implement", payload)
    assert recorded.status_code == 409
    assert recorded.json()["code"] == "physical_sample_already_recorded"
    assert not jobs(client, "C2", site=site)
    shared = apply_plan(client, site, "C1", 7)
    assert shared["job_id"] == first["job_id"] and len(shared["observations"]) == 1


@pytest.mark.parametrize("collector_first", [False, True])
def test_collector_cannot_duplicate_other_persons_harvest(research_client, site, monkeypatch, collector_first):
    """两人都已有补录安排时，人员入口也必须阻止重复原值，不能泄漏另一人的作业信息。"""
    client = research_client
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", uuid4().hex + uuid4().hex)
    first = apply_plan(client, site, "C1", 7)
    other = apply_plan(client, site, "C2", 4)
    if not collector_first:
        assert submit_job(client, other, collector="C2")[0].status_code == 200
    ticket = post(client, "/collector-access", {"collector_ref": "C1", "access": "manage"}).raise_for_status().json()["ticket"]
    headers = {"X-Collection-Request": "1"}
    root = "/api/v1/collector-workspace"
    client.post(root + "/sessions", json={"ticket": ticket}, headers=headers).raise_for_status()
    assert client.get(root + "/jobs/" + other["job_id"]).status_code == 404
    body = {"revision_sha256": first["revision_sha256"], "observations": [{
        "record_ref": "SIM-OTHER", "observed_on": "2025-04-01", "measurements": {
            code: {"value": 2.0, "unit": field["unit"]} for code, field in first["form"]["fields"].items()}}]}
    result = client.post(root + "/jobs/" + first["job_id"] + "/submission", json=body,
                         headers={**headers, "Idempotency-Key": str(uuid4())})
    if collector_first:
        assert result.status_code == 200, result.text
        assert len(result.json()["observation_ids"]) == 1
        refused, _ = submit_job(client, other, collector="C2")
        assert refused.status_code == 409
        assert refused.json()["code"] == "physical_sample_already_recorded"
        return
    assert result.status_code == 409, result.text
    assert result.json()["code"] == "physical_sample_already_recorded"
    assert other["job_id"] not in result.text and result.json()["conflict"]["existing_collector_ref"] is None


def test_different_day_keeps_original_constraint(research_client, site):
    """旧方案与新方案把同个编号安排在不同计划日时禁止复用。"""
    apply_plan(research_client, site, "C1", 7)
    body = request_for(research_client, site, "C2", 4)
    dates = next(item["samples_by_date"] for item in body["collection"]["bindings"] if item.get("samples_by_date"))
    dates["2025-04-05"] = ["SIM-2025-04-08"]
    response = post(research_client, "/studies/implement", body)
    assert response.status_code == 409
    assert response.json()["conflict"]["sample_ref"] == "SIM-2025-04-08"
    assert not jobs(research_client, "C2", site=site)
