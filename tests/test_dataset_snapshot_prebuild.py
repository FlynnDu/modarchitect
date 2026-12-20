# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 15:00
# @Author  : Codex
# @File    : test_dataset_snapshot_prebuild.py
"""真PG验收只读检查、同事务冻结训练、历史用途隔离及兼容。"""

from uuid import uuid4

import pytest

from batch_shared_fixtures import (
    research_client as research_client, BASE, HEADERS, SCOPE, post, plan_case,
    publish, binding, application_payload,
)
from test_cross_frequency_alignment import (
    tomato_client as tomato_client, mlgrowth_stub_url as mlgrowth_stub_url,
    _tomato_plan, _tomato_application, _submit_scheduled_tomato,
)
from test_independent_test_pipeline import get, implement_fields
from test_research_runtime import ScientificRunner, WORKER, calculate_next, profiles_file
from test_shared_collection_datasets import collect_model_inputs
from test_shared_collection_jobs import implement, jobs


@pytest.fixture
def ready_client(research_client, monkeypatch, tmp_path):
    """外部登记保持隔离，HTTP、低权PG、采集和计算采用真实实现。"""
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    return research_client


def single(client, *, collect=True, definition=None):
    """创建单实施，工程模拟观测明确通过原作业表单验收。"""
    site = 10000 + uuid4().int % 1000000
    anchor = "/studies/" + implement(client, site=site, definition=definition)
    if collect:
        collect_model_inputs(client, site)
    return anchor, site


def history(client, anchor):
    """从只读公开协议核对训练历史，不从运行外补号。"""
    return get(client, anchor + "/dataset-snapshots").raise_for_status().json()["items"]


def stored_counts(client, anchor):
    """核对真PG持久化边界，避免只读列表过滤掩盖孤立快照。"""
    from uuid import UUID
    from sqlalchemy import select, func
    from modarchitect.persistence.base import internal_principal
    from modarchitect.persistence.dataset_store import datasets
    from modarchitect.runtime.store import runs, queue

    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    with client.app.state.research_runtime.designs.store.transaction(owner) as tx:
        identity = UUID(anchor.rsplit("/", 1)[-1])
        return (tx.connection.scalar(select(func.count()).select_from(datasets).where(datasets.c.study_id == identity)),
            tx.connection.scalar(select(func.count()).select_from(runs).where(runs.c.study_id == identity)),
            tx.connection.scalar(select(func.count()).select_from(queue.join(runs)).where(runs.c.study_id == identity)))


def detail_histories(client, started):
    """四个详情入口必须使用同一设计内编号与封存统计。"""
    paths = [BASE + "/design-versions/" + started["design_version_id"],
        "/api/v1/model-center/designs/" + started["design_id"],
        "/api/v1/model-center/designs/" + started["design_id"] + "/versions/1",
        BASE + "/designs/" + started["design_id"] + "/growth-pipeline"]
    values = [client.get(path, headers=HEADERS, params=SCOPE).raise_for_status().json()["dataset_snapshots"] for path in paths]
    assert all(value == values[0] for value in values)
    return values[0]


def collect_days(client, site, days):
    """仅验收所选日期，值为明示工程模拟，不能当真实田间效果证据。"""
    for job in jobs(client, site=site):
        day = int(job["window"]["start_date"][-2:])
        if day not in days:
            continue
        response = post(client, "/collection-jobs/" + job["job_id"] + "/submission", {
            "revision_sha256": job["revision_sha256"], "observations": [{
                "record_ref": "SIMULATED-INTEGRATED-" + str(day), "observed_on": job["window"]["start_date"],
                "measurements": {code: {"value": 10 + day if code == "soil_nitrate_n_0_20cm" else 0.5 + 0.1 * day,
                    "unit": field["unit"]} for code, field in job["form"]["fields"].items()}}]},
            query={"collector_ref": "C1"})
        assert response.status_code == 200, response.text


def test_removed_write_entry_and_external_snapshot_are_rejected(ready_client):
    """只读历史保留，独立写快照405；外部快照字段不能被忽略并误启动训练。"""
    client = ready_client
    anchor, _ = single(client, collect=False)
    assert post(client, anchor + "/dataset-snapshots", {}).status_code == 405
    for endpoint in ("/scope-training", "/initial-training"):
        rejected = post(client, anchor + endpoint, {"dataset_snapshot_id": str(uuid4())})
        assert rejected.status_code == 422, rejected.text
    spec = client.get("/openapi.json").raise_for_status().json()
    assert "post" not in spec["paths"][BASE + "/studies/{study_id}/dataset-snapshots"]
    assert "DatasetSnapshotBuild" not in spec["components"]["schemas"]
    assert history(client, anchor) == []


def test_single_readiness_is_readonly_and_initial_training_returns_actual_snapshot(ready_client):
    """检查给出9/3/0且不落库；训练一次冻结D01，重放保持真实快照与旧view字段。"""
    client = ready_client
    anchor, _ = single(client)
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert checked["status"] == "ready"
    assert (checked["total_rows"], checked["training_rows"], checked["dev_validation_rows"], checked["independent_test_rows"]) == (12, 9, 3, 0)
    assert (checked["minimum_required_training_rows"], checked["minimum_required_dev_validation_rows"]) == (8, 2)
    assert checked["dataset_summary"]["training_rows"] == checked["training_rows"]
    assert history(client, anchor) == []
    assert get(client, anchor + "/dataset-snapshots", company_id=2).status_code == 404
    started = post(client, anchor + "/initial-training", {}).raise_for_status().json()
    assert started["snapshot_code"] == "D01" and started["dataset_id"] == started["dataset_snapshot_id"]
    assert started["training_json"]["status"] == "queued"
    assert (started["training_rows"], started["dev_validation_rows"], started["independent_test_rows"]) == (9, 3, 0)
    replay = client.post(BASE + anchor + "/initial-training", headers=HEADERS, params=SCOPE)
    assert replay.status_code == 409
    state = replay.json()["training_submission"]
    assert state["code"] == "initial_training_already_started"
    assert state["existing_run_id"] == started["run_id"] and state["existing_dataset_snapshot_id"] == started["dataset_snapshot_id"]
    assert len(history(client, anchor)) == 1 and history(client, anchor)[0]["run_count"] == 1
    finished, _ = calculate_next(client, ScientificRunner())
    assert finished["run_id"] == started["run_id"] and finished["status"] == "succeeded"


def test_joint_check_freeze_train_and_independent_score_are_one_pipeline(ready_client):
    """训练18/开发6/独立12检查只读；一次请求D01并在四个入口回显，真实Worker评分。"""
    client = ready_client
    _, ids, site = implement_fields(client)
    for offset in range(3):
        collect_model_inputs(client, site + offset)
    anchor = "/studies/" + ids[0]
    post(client, anchor + "/training-scope", {"study_ids": ids[:2], "independent_test_study_ids": ids[2:]}).raise_for_status()
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert checked["status"] == "ready"
    assert (checked["rows"], checked["total_rows"], checked["training_rows"], checked["dev_validation_rows"], checked["independent_test_rows"]) == (24, 36, 18, 6, 12)
    assert (checked["minimum_required_training_rows"], checked["minimum_required_dev_validation_rows"]) == (8, 2)
    assert stored_counts(client, anchor) == (0, 0, 0)
    started = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    assert started["status"] == "queued" and started["snapshot_code"] == "D01"
    assert (started["total_rows"], started["training_rows"], started["dev_validation_rows"], started["independent_test_rows"]) == (36, 18, 6, 12)
    assert stored_counts(client, anchor) == (1, 1, 1)
    assert detail_histories(client, started)[0]["latest_run_id"] == started["run_id"]
    replay = post(client, anchor + "/scope-training", {})
    assert replay.status_code == 409
    state = replay.json()["training_submission"]
    assert state["existing_run_id"] == started["run_id"] and state["existing_dataset_snapshot_id"] == started["dataset_snapshot_id"]
    assert stored_counts(client, anchor) == (1, 1, 1)
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["run_id"] == started["run_id"] and completed["status"] == "succeeded"
    path = anchor + "/scope-training/" + started["run_id"] + "/independent-validation"
    validation = post(client, path, {}).raise_for_status().json()
    assert validation["independent_test_rows"] == 12
    scored, _ = calculate_next(client, ScientificRunner())
    assert scored["run_id"] == validation["run_id"] and scored["status"] == "succeeded"
    assert post(client, path, {}).raise_for_status().json()["status"] == "completed"
    assert len(detail_histories(client, started)) == 1
    independent = get(client, "/studies/" + ids[2] + "/training-readiness").raise_for_status().json()
    assert independent["status"] == "independent_test_only"
    assert (independent["training_rows"], independent["dev_validation_rows"], independent["independent_test_rows"]) == (0, 0, 12)
    assert post(client, "/studies/" + ids[2] + "/initial-training", {}).status_code == 422


@pytest.mark.parametrize("days,policy,status,blocked", [
    (0, "reject", "waiting_collection", 24), (5, "reject", "waiting_collection", 14),
    (5, "exclude", "insufficient_data", 0),
])
def test_failed_check_and_initial_training_do_not_persist(ready_client, days, policy, status, blocked):
    """失败诊断分区数/门槛准确，GET与训练返回一致且不写等待状态、快照或运行。"""
    client = ready_client
    definition = plan_case()
    definition["observation_alignment"] = {"incomplete_rows": policy}
    anchor, site = single(client, collect=False, definition=definition)
    collect_days(client, site, range(1, days + 1))
    before = get(client, anchor + "/collection-application").raise_for_status().json()
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert checked["status"] == status and checked["valid_rows"] == days
    assert (checked["training_rows"], checked["dev_validation_rows"], checked["independent_test_rows"]) == (days, 0, 0)
    assert checked["available_training_rows"] == days and checked["blocked_count"] == blocked
    assert (checked["minimum_required_training_rows"], checked["minimum_required_dev_validation_rows"]) == (8, 2)
    assert "发起训练" in checked["message"]
    failed = post(client, anchor + "/initial-training", {}).raise_for_status().json()
    assert checked["training_submission"]["can_submit_training"] is False
    assert checked["training_submission"]["has_new_training_input"] is None
    assert checked["training_submission"]["code"] == status
    assert failed["training_json"]["status"] == status and failed["readiness"] == {
        key: value for key, value in checked.items() if key != "training_submission"}
    assert get(client, anchor + "/collection-application").json() == before
    assert stored_counts(client, anchor) == (0, 0, 0)


def test_single_date_predictions_new_legacy_and_training_reuse_do_not_change_history(ready_client):
    """复现线上链路：训练/评分后单日预测，新旧预测输入均不进入D号，复用训练快照不误排。"""
    from copy import deepcopy
    from uuid import UUID
    from modarchitect.contracts.research.plans import TRAINING_CUTOFF
    from modarchitect.persistence.base import internal_principal

    client = ready_client
    definition = plan_case()
    configuration = definition["input_recipes"]["regression_config"]
    configuration["value"].pop("training_end")
    configuration["runtime_fields"]["training_end"] = TRAINING_CUTOFF
    _, ids, site = implement_fields(client, definition=definition)
    for offset in range(3):
        collect_model_inputs(client, site + offset)
    anchor = "/studies/" + ids[0]
    post(client, anchor + "/training-scope", {"study_ids": ids[:1], "independent_test_study_ids": ids[2:]}).raise_for_status()
    started = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["run_id"] == started["run_id"] and completed["status"] == "succeeded"
    validation_path = anchor + "/scope-training/" + started["run_id"] + "/independent-validation"
    validation = post(client, validation_path, {}).raise_for_status().json()
    scored, _ = calculate_next(client, ScientificRunner())
    assert scored["run_id"] == validation["run_id"] and scored["status"] == "succeeded"
    model = post(client, anchor + "/scope-training/" + started["run_id"] + "/model", {}).raise_for_status().json()
    frozen = get(client, anchor + "/datasets/" + started["dataset_snapshot_id"]).raise_for_status().json()
    columns = [column for column in frozen["observations"]["columns"] if column["code"] == "soil_nitrate_n_0_20cm"]
    row = deepcopy(frozen["observations"]["rows"][0])
    row["values"] = {"soil_nitrate_n_0_20cm": row["values"]["soil_nitrate_n_0_20cm"]}
    prediction = post(client, anchor + "/predictions", {"model_id": model["model_id"],
        "observations": {"columns": columns, "rows": [row]}, "data_kind": "user_supplied"}).raise_for_status().json()
    finished, _ = calculate_next(client, ScientificRunner())
    assert finished["run_id"] == prediction["run_id"] and finished["status"] == "succeeded"
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    runtime = client.app.state.research_runtime
    predicted = runtime.datasets.store.read(owner, UUID(prediction["dataset_snapshot_id"]))
    assert predicted["content_json"].get("prediction_input") is True
    assert len(predicted["content_json"]["observations"]["rows"]) == 1
    from modarchitect.dataset_partitions import dataset_summary

    summary = dataset_summary(predicted["content_json"], definition)
    assert summary["training_cutoff"] is None and summary["training_rows"] is None
    assert summary["dev_validation_rows"] is None
    from modarchitect.persistence.summary_store import dataset_summaries
    from sqlalchemy import select

    with runtime.designs.store.transaction(owner) as tx:
        persisted = tx.connection.execute(select(dataset_summaries).where(
            dataset_summaries.c.dataset_id == predicted["dataset_id"])).mappings().one()
        assert persisted["training_rows"] is None and persisted["dev_validation_rows"] is None
        assert persisted["summary_json"]["dataset_summary"] == summary
    # 从合法预测事实恢复无标记历史格式，再经正式预测入口登记关联，模拟线上存量。
    legacy_content = {key: value for key, value in predicted["content_json"].items() if key != "prediction_input"}
    legacy = runtime.datasets.store.save(owner, UUID(started["design_id"]), legacy_content, study_id=UUID(ids[0]))
    for dataset_id in (str(legacy["dataset_id"]), started["dataset_snapshot_id"]):
        response = post(client, anchor + "/predictions", {"model_id": model["model_id"],
            "dataset_snapshot_id": dataset_id})
        assert response.status_code == 202, response.text
        invoked = response.json()
        done, _ = calculate_next(client, ScientificRunner())
        assert done["run_id"] == invoked["run_id"] and done["status"] == "succeeded"
        assert invoked["dataset_snapshot_id"] == dataset_id
    values = detail_histories(client, started)
    assert len(values) == 1 and values[0]["snapshot_code"] == "D01"
    assert (values[0]["total_rows"], values[0]["training_rows"], values[0]["dev_validation_rows"], values[0]["independent_test_rows"]) == (24, 9, 3, 12)
    assert history(client, anchor) == values
    pipeline = get(client, "/designs/" + started["design_id"] + "/growth-pipeline").raise_for_status().json()
    assert pipeline["dataset_card"]["dataset_id"] == started["dataset_snapshot_id"]
    assert pipeline["dataset_card"]["snapshot_code"] == "D01"
    assert pipeline["dataset_card"]["total_rows"] == 24
    original = runtime.datasets.store.read(owner, UUID(started["dataset_snapshot_id"]))
    assert original["content_sha256"] == frozen["sha256"] and not original["content_json"].get("prediction_input")
    assert runtime.datasets.store.read(owner, legacy["dataset_id"])["content_json"].get("prediction_input") is None


def test_failed_scope_counts_adopted_independent_member_in_its_actual_partition(ready_client):
    """实施角色train不覆盖采用范围：训练仅5行，另12行只计独立测试，不能补足训练。"""
    client = ready_client
    definition = plan_case()
    definition["observation_alignment"] = {"incomplete_rows": "exclude"}
    saved, version = publish(client, definition)
    site = 10000 + uuid4().int % 1000000
    ids = []
    for offset in range(2):
        response = post(client, "/studies/implement", application_payload(client,
            {**binding(saved, version, site=site + offset), "dataset_role": "train"})).raise_for_status().json()
        ids.append(response["study"]["study_id"])
        from manual_dispatch_fixtures import materialize_study

        materialize_study(client, response["study"]["study_id"])
    collect_days(client, site, range(1, 6))
    collect_model_inputs(client, site + 1)
    anchor = "/studies/" + ids[0]
    post(client, anchor + "/training-scope", {"study_ids": ids[:1], "independent_test_study_ids": ids[1:]}).raise_for_status()
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert checked["status"] == "insufficient_data", checked
    assert (checked["valid_rows"], checked["available_training_rows"], checked["available_dev_validation_rows"],
        checked["available_independent_test_rows"]) == (17, 5, 0, 12)
    assert (checked["total_rows"], checked["training_rows"], checked["dev_validation_rows"], checked["independent_test_rows"]) == (17, 5, 0, 12)
    assert "不够支持发起训练" in checked["message"]
    assert checked["training_submission"]["can_submit_training"] is False
    assert post(client, anchor + "/scope-training", {}).raise_for_status().json() == {
        key: value for key, value in checked.items() if key != "training_submission"}
    assert stored_counts(client, anchor) == (0, 0, 0)


def test_default_same_day_tolerance_ready_with_pending_jobs_checks_and_trains(tomato_client, monkeypatch, tmp_path):
    """番茄7/3天只录5个重合日，未完成任务不推翻ready；检查只读，训练15行且不借值。"""
    from datetime import date, timedelta

    client = tomato_client
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    definition = _tomato_plan(client)
    definition["observation_windows"] = [{"start_month_day": "05-01", "end_month_day": "07-31"}]
    for rule in definition["collection_requirements"]:
        rule["minimum_observations_per_unit"] = 3
    saved, version = publish(client, definition)
    site = 10000 + uuid4().int % 1000000
    payload = _tomato_application(client, saved, version, site=site, harvest="2025-07-31",
        plants=("TOMATO-P01-PLANT01", "TOMATO-P01-PLANT02", "TOMATO-P01-PLANT03"))
    implemented = post(client, "/studies/implement", payload).raise_for_status().json()
    from manual_dispatch_fixtures import materialize_study

    materialize_study(client, implemented["study"]["study_id"])
    study = implemented["study"]["study_id"]
    anchor = "/studies/" + study
    calendar = get(client, "/collection-jobs", collector_ref="C1", site_id=site,
        start_date="2025-05-01", end_date="2025-07-31", limit=200).raise_for_status().json()["items"]
    start = date(2025, 5, 1)
    dates = {(start + timedelta(days=offset)).isoformat() for offset in range(0, 92, 21)}
    _submit_scheduled_tomato(client, calendar, dates, start)
    single_check = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert single_check["status"] == "ready" and single_check["pending_collection_count"] > 0
    post(client, anchor + "/training-scope", {"study_ids": [study]}).raise_for_status()
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert checked["status"] == "ready", checked
    assert (checked["total_rows"], checked["training_rows"], checked["dev_validation_rows"], checked["independent_test_rows"]) == (15, 12, 3, 0)
    assert stored_counts(client, anchor) == (0, 0, 0)
    started = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    assert started["status"] == "queued" and started["snapshot_code"] == "D01"
    assert started["dataset_summary"] == checked["dataset_summary"]
    frozen = get(client, anchor + "/datasets/" + started["dataset_snapshot_id"]).raise_for_status().json()
    assert all(value["age_days"] == 0 for value in frozen["observation_alignment"]["values"])
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["run_id"] == started["run_id"] and completed["status"] == "succeeded"


@pytest.mark.parametrize("scoped", [False, True])
def test_concurrent_training_is_idempotent_without_orphan_snapshots(ready_client, scoped):
    """并发首轮/范围入口各自复用一个事务产物；无孤立快照和重复投递。"""
    from concurrent.futures import ThreadPoolExecutor

    client = ready_client
    anchor, _ = single(client)
    if scoped:
        post(client, anchor + "/training-scope", {"study_ids": [anchor.rsplit("/", 1)[-1]]}).raise_for_status()
    path = anchor + ("/scope-training" if scoped else "/initial-training")
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: post(client, path, {}), range(2)))
    assert sorted(response.status_code for response in responses) == [202, 409]
    created = next(response.json() for response in responses if response.status_code == 202)
    conflict = next(response.json() for response in responses if response.status_code == 409)["training_submission"]
    assert conflict["existing_run_id"] == created["run_id"]
    assert conflict["existing_dataset_snapshot_id"] == created["dataset_snapshot_id"] and created["snapshot_code"] == "D01"
    assert stored_counts(client, anchor) == (1, 1, 1)
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["run_id"] == created["run_id"] and completed["status"] == "succeeded"


@pytest.mark.parametrize("scoped", [False, True])
def test_real_queue_failure_rolls_back_snapshot_run_queue_and_initial_binding(ready_client, scoped):
    """真PG触发器仅拒绝本研究入队，验证外部失败时四种写入原子回滚，恢复后仍D01。"""
    import os
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import DBAPIError
    from modarchitect.runtime.store import queue, runs

    client = ready_client
    anchor, _ = single(client)
    study_id = anchor.rsplit("/", 1)[-1]
    if scoped:
        post(client, anchor + "/training-scope", {"study_ids": [study_id]}).raise_for_status()
    path = anchor + ("/scope-training" if scoped else "/initial-training")
    before = get(client, anchor + "/collection-application").raise_for_status().json()
    address = make_url(os.environ["MODARCHITECT_TEST_MIGRATION_DATABASE_URL"])
    assert address.host == "127.0.0.1"
    assert ((address.port == 15457 and address.database.startswith("modarchitect_batch_shared_test_"))
        or (address.port == 15482 and address.database in ("modarchitect_test_suite18", "modarchitect_test_cycleqa"))
        or (address.port == 15458 and address.database.startswith("modarchitect_summary_test_")))
    engine = create_engine(address)
    name = "test_atomic_queue_" + uuid4().hex
    try:
        with engine.begin() as connection:
            connection.execute(text(f"""CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN IF EXISTS (SELECT 1 FROM {runs.name} WHERE run_id = NEW.run_id
                    AND study_id = '{study_id}'::uuid) THEN
                    RAISE EXCEPTION 'SIMULATED_QUEUE_INSERT_FAILURE'; END IF; RETURN NEW; END $$"""))
            connection.execute(text(f"CREATE TRIGGER {name} BEFORE INSERT ON {queue.name} FOR EACH ROW EXECUTE FUNCTION {name}()"))
        with pytest.raises(DBAPIError, match="SIMULATED_QUEUE_INSERT_FAILURE"):
            post(client, path, {})
    finally:
        with engine.begin() as connection:
            connection.execute(text(f"DROP TRIGGER IF EXISTS {name} ON {queue.name}"))
            connection.execute(text(f"DROP FUNCTION IF EXISTS {name}()"))
        engine.dispose()
    assert stored_counts(client, anchor) == (0, 0, 0)
    assert get(client, anchor + "/collection-application").raise_for_status().json() == before
    started = post(client, path, {}).raise_for_status().json()
    assert started["snapshot_code"] == "D01" and stored_counts(client, anchor) == (1, 1, 1)
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["run_id"] == started["run_id"] and completed["status"] == "succeeded"


def test_scope_change_trains_current_data_and_keeps_d01_immutable(ready_client):
    """训练后修改范围：只读检查重算当前三组，训练新增D02，四个详情不改D01。"""
    client = ready_client
    _, ids, site = implement_fields(client)
    for offset in range(3):
        collect_model_inputs(client, site + offset)
    anchor = "/studies/" + ids[0]
    scope = post(client, anchor + "/training-scope", {
        "study_ids": ids[:2], "independent_test_study_ids": ids[2:]}).raise_for_status().json()
    first = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["status"] == "succeeded" and completed["run_id"] == first["run_id"]
    previous = history(client, anchor)[0]
    post(client, anchor + "/training-scope", {"study_ids": ids[:1], "independent_test_study_ids": ids[2:],
        "expected_scope_id": scope["scope_id"]}).raise_for_status()
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert (checked["total_rows"], checked["training_rows"], checked["dev_validation_rows"], checked["independent_test_rows"]) == (24, 9, 3, 12)
    assert stored_counts(client, anchor) == (1, 1, 1)
    assert post(client, anchor + "/scope-training", {"dataset_snapshot_id": first["dataset_snapshot_id"]}).status_code == 422
    second = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    assert second["snapshot_code"] == "D02" and second["run_id"] != first["run_id"]
    snapshots = detail_histories(client, second)
    assert snapshots[0] == previous and snapshots[1]["total_rows"] == 24
    assert [row["snapshot_code"] for row in snapshots] == ["D01", "D02"]
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["status"] == "succeeded" and completed["run_id"] == second["run_id"]
