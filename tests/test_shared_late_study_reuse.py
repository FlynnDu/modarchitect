# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 22:16
# @Author  : Codex
# @File    : test_shared_late_study_reuse.py
"""新研究按同人同次采集采用已有作业，不重复人员待办或原观测。"""

from uuid import uuid4

from batch_shared_fixtures import (
    research_client as research_client, BASE, HEADERS, SCOPE,
    plan_case, publish, binding, application_payload, post,
)
from modarchitect.collection_archives import archive_manifest
from modarchitect.system_inputs import configure_input
from test_shared_collection_jobs import implement, jobs, submit_job


def test_new_study_joins_collected_same_person_job_without_another_todo(research_client):
    """先采集再实施新方案，仍只有原作业，两个研究采用同一观测及字段来源。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first = implement(client, site=site)
    before = jobs(client, site=site)
    source = before[0]
    accepted, _ = submit_job(client, source)
    assert accepted.status_code == 200, accepted.text
    observation_ids = accepted.json()["observation_ids"]
    original = client.get(BASE + "/collection-jobs/" + source["job_id"],
        params={**SCOPE, "collector_ref": "C1"}, headers=HEADERS).raise_for_status().json()
    second = implement(client, site=site)
    current = jobs(client, site=site)
    assert len(current) == len(before), "A new research subscription must not create another collector todo"
    shared = next(row for row in current if row["job_id"] == source["job_id"])
    assert {row["study_id"] for row in shared["members"]} == {first, second}
    assert shared["status"] == "completed"
    assert [row["observation_id"] for row in shared["observations"]] == observation_ids
    assert shared["observations"] == original["observations"]
    for study_id in (first, second):
        data = client.get(BASE + "/studies/" + study_id + "/collection-data", params=SCOPE, headers=HEADERS).raise_for_status().json()
        assert len(data["daily"]) == 1


def destructive_definition():
    """采用正式玉米样方干物质指标，仅用工程模拟资料验收破坏性任务身份。"""
    definition = plan_case()
    target = configure_input("sampling_indicator:agb_kg_ha@1.1.0", {}, "target")
    definition["variables"][-1] = target["variable"]
    definition["collection_requirements"][-1] = target["requirement"]
    definition["input_recipes"]["observations"]["variable_codes"][-1] = "agb_kg_ha"
    definition["input_recipes"]["regression_config"]["value"]["targets"] = ["agb_kg_ha"]
    definition["evaluation"]["target_codes"] = ["agb_kg_ha"]
    chosen = {"sampling_indicator:soil_nitrate_n_0_20cm@1.0.0", "sampling_indicator:agb_kg_ha@1.1.0"}
    definition["collection_plan"] = [{"item_code": item["item_code"], "item_version": item["item_version"],
        "enabled": True, "interval_days": 1, "completion_window": {"duration_days": 1}, "growth_stages": {"mode": "all"}}
        for item in archive_manifest()["items"] if item["crop_code"] == "maize"
        and any(row["catalog_key"] in chosen for row in item["mappings"])]
    return definition


def destructive_application(client, site, collector="C1"):
    """实际日期从正式需求读取，每个采收日绑定真实独立的模拟子样引用。"""
    saved, version = publish(client, destructive_definition())
    request = binding(saved, version, site=site, collector=collector)
    payload = application_payload(client, request)
    requirements = post(client, "/studies/collection-requirements", request).raise_for_status().json()
    for rule in requirements["manual_rules"]:
        if rule["unit_kind"] == "quadrat":
            selected = next(row for row in payload["collection"]["bindings"] if row["rule_code"] == rule["rule_code"])
            selected["samples_by_date"] = {day: ["SIMULATED-SPECIMEN-" + day] for day in rule["planned_dates"]}
    return payload


def implement_destructive(client, site, collector="C1"):
    """通过正式实施及既有异步物化边界下达任务，不替换内部登记器。"""
    from manual_dispatch_fixtures import materialize_study

    response = post(client, "/studies/implement", destructive_application(client, site, collector))
    assert response.status_code == 201, response.text
    study_id = response.json()["study"]["study_id"]
    materialize_study(client, study_id)
    return study_id


def test_collected_destructive_sample_allows_same_person_new_research(research_client):
    """同次破坏性采收已有原值后，新研究仍共享原作业，不再次挖取或生成待办。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first = implement_destructive(client, site)
    before = jobs(client, site=site)
    source = next(row for row in before if row["scope"]["profile_code"] == "aboveground_dry_biomass")
    accepted, _ = submit_job(client, source)
    assert accepted.status_code == 200, accepted.text
    second = implement_destructive(client, site)
    current = jobs(client, site=site)
    assert len(current) == len(before)
    shared = next(row for row in current if row["job_id"] == source["job_id"])
    assert {row["study_id"] for row in shared["members"]} == {first, second}
    assert shared["status"] == "completed"
    assert [row["observation_id"] for row in shared["observations"]] == accepted.json()["observation_ids"]


def test_other_person_destructive_conflict_has_chinese_message_and_detail(research_client):
    """真实跨人重复分配仍拒绝，但旧前端detail与新前端message均读到中文。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement_destructive(client, site)
    before = jobs(client, site=site)
    rejected = post(client, "/studies/implement", destructive_application(client, site, "C2"))
    assert rejected.status_code == 409, rejected.text
    error = rejected.json()
    assert error.get("code") == "physical_sample_assignment_conflict"
    assert error["message"] == error["detail"]
    assert "采集人员" in error["message"] and "C1" in error["message"] and "C2" in error["message"]
    assert error["conflict"]["existing_collector_ref"] == "C1"
    assert error["conflict"]["requested_collector_ref"] == "C2"
    assert {row["job_id"] for row in jobs(client, site=site)} == {row["job_id"] for row in before}


def test_same_person_wrong_destructive_occurrence_has_chinese_reason(research_client):
    """同一真实样本被调到另一采收日时不伪装共享，中文说明日期或测量要求冲突。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement_destructive(client, site)
    payload = destructive_application(client, site)
    selected = next(row for row in payload["collection"]["bindings"] if row.get("samples_by_date"))
    first, second = sorted(selected["samples_by_date"])[:2]
    selected["samples_by_date"][first], selected["samples_by_date"][second] = (
        selected["samples_by_date"][second], selected["samples_by_date"][first])
    rejected = post(client, "/studies/implement", payload)
    assert rejected.status_code == 409, rejected.text
    error = rejected.json()
    assert error["code"] == "physical_sample_occurrence_conflict"
    assert error["message"] == error["detail"] and "采集日期或测量要求" in error["message"]


def test_partial_job_accepts_new_study_without_copying_measured_fields(research_client):
    """同一次作业部分指标已填后仍可关联新研究，补齐沿用原观测和原字段。"""
    from test_shared_collection_jobs import height_definition

    client = research_client
    site = 1000 + uuid4().int % 1000000
    definition = height_definition(include_lai=True)
    first = implement(client, site=site, definition=definition)
    source = next(row for row in jobs(client, site=site) if set(row["form"]["fields"]) == {"height_cm", "lai_point"})
    accepted, _ = submit_job(client, source, fields=["height_cm"])
    assert accepted.status_code == 200 and accepted.json()["status"] == "partial"
    second = implement(client, site=site, definition=definition)
    current = next(row for row in jobs(client, site=site) if row["job_id"] == source["job_id"])
    assert {row["study_id"] for row in current["members"]} == {first, second}
    assert current["status"] == "partial" and all(row["status"] == "pending" for row in current["members"])
    height_source = current["observations"][0]["source_fields"]["height_cm"]
    finished, _ = submit_job(client, current, fields=["lai_point"])
    assert finished.status_code == 200 and finished.json()["status"] == "completed"
    assert finished.json()["observation_ids"] == accepted.json()["observation_ids"]
    refreshed = next(row for row in jobs(client, site=site) if row["job_id"] == source["job_id"])
    assert refreshed["observations"][0]["source_fields"]["height_cm"] == height_source


def test_finished_old_dates_do_not_slow_disjoint_new_calendar(research_client, record_property):
    """已完成旧日历不影响后续不相交日期的批量登记，查询数与空地块基本相同。"""
    from sqlalchemy import event

    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    for job in jobs(client, site=site):
        accepted, _ = submit_job(client, job)
        assert accepted.status_code == 200, accepted.text
    definition = plan_case()
    definition["observation_windows"] = [{"start_month_day": "04-13", "end_month_day": "04-24"}]
    definition["input_recipes"]["regression_config"]["value"]["training_end"] = "2025-04-21"
    saved, version = publish(client, definition)
    reused = application_payload(client, binding(saved, version, site=site))
    empty = application_payload(client, binding(saved, version, site=site + 1000000))
    statements = []

    def count(connection, cursor, statement, parameters, context, executemany):
        """只记录语句数，不记录参数、凭据或实现调用顺序。"""
        statements.append(statement)

    engine = client.app.state.research_runtime.designs.store.engine
    event.listen(engine, "before_cursor_execute", count)
    try:
        baseline = post(client, "/studies/implement", empty)
        assert baseline.status_code == 201, baseline.text
        baseline_count = len(statements)
        statements.clear()
        followup = post(client, "/studies/implement", reused)
        assert followup.status_code == 201, followup.text
        followup_count = len(statements)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    record_property("empty_calendar_queries", baseline_count)
    record_property("after_finished_disjoint_queries", followup_count)
    assert followup_count <= baseline_count + 4, (baseline_count, followup_count)


def test_concurrent_new_batches_share_collected_jobs_for_both_fields(research_client):
    """两个新方案并发实施到两地，均共享原job及观测，不重复待办或采用。"""
    from manual_dispatch_fixtures import materialize_study
    from test_shared_collection_concurrency import concurrent

    client = research_client
    base = 1000 + uuid4().int % 1000000
    sites = (base, base + 1)
    originals = {}
    for site in sites:
        implement(client, site=site)
        before = jobs(client, site=site)
        source = before[0]
        accepted, _ = submit_job(client, source)
        assert accepted.status_code == 200, accepted.text
        originals[site] = (source["job_id"], accepted.json()["observation_ids"], len(before))
    requests = []
    for _ in range(2):
        saved, version = publish(client)
        entries = []
        for site in sites:
            item = application_payload(client, binding(saved, version, site=site))
            item["study"].pop("design_id")
            item["study"].pop("design_version_id")
            entries.append({"client_item_id": str(site), **item})
        request = {"design_id": saved["design_id"], "design_version_id": version["design_version_id"], "entries": entries}
        preview = post(client, "/study-batches/collection-preview", request).raise_for_status().json()
        assert preview["can_confirm"]
        requests.append({**request, "preview_sha256": preview["preview_sha256"]})
    results = concurrent([lambda body=body: post(client, "/study-batches", body) for body in requests])
    assert all(row.status_code == 201 for row in results), [row.text for row in results]
    expected = {site: set() for site in sites}
    for response in results:
        for item in response.json()["entries"]:
            materialize_study(client, item["study_id"])
            expected[int(item["client_item_id"])].add(item["study_id"])
    for site in sites:
        job_id, observations, total = originals[site]
        current = jobs(client, site=site)
        assert len(current) == total
        shared = next(row for row in current if row["job_id"] == job_id)
        assert shared["status"] == "completed" and len(shared["members"]) == 3
        assert expected[site] <= {row["study_id"] for row in shared["members"]}
        assert [row["observation_id"] for row in shared["observations"]] == observations
