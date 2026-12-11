# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 19:44
# @Author  : Codex
# @File    : test_training_submission_feedback.py
"""通过真实HTTP/低权PG验收变化检查、重复训练错误和新增有效输入。"""

from sqlalchemy import event

from batch_shared_fixtures import research_client as research_client, post, plan_case
from test_dataset_snapshot_prebuild import ready_client as ready_client, single, stored_counts, collect_days
from test_independent_test_pipeline import get
from test_research_runtime import ScientificRunner, calculate_next
from test_shared_collection_jobs import jobs

UNCHANGED = "当前数据集较上轮训练的数据集快照未发生变化，发起训练失败"


def adopt_single(client, anchor):
    """显式采用当前实施，使用支持多轮训练的原范围合同。"""
    post(client, anchor + "/training-scope", {"study_ids": [anchor.rsplit("/", 1)[-1]]}).raise_for_status()


def test_duplicate_training_returns_exact_error_and_readiness_disables_submission(ready_client):
    """同输入返回409和原身份，不新建任务；readiness只补轻量运行定位。"""
    client = ready_client
    anchor, _ = single(client)
    adopt_single(client, anchor)
    first = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    try:
        duplicate = post(client, anchor + "/scope-training", {})
        assert duplicate.status_code == 409, duplicate.text
        error = duplicate.json()
        assert error["detail"] == UNCHANGED and error["code"] == "training_input_unchanged"
        assert error["created"] is False
        state = error["training_submission"]
        assert state["existing_run_id"] == first["run_id"]
        assert state["existing_dataset_snapshot_id"] == first["dataset_snapshot_id"]
        assert state["existing_run_status"] == "queued"
        assert state["can_submit_training"] is False and state["has_new_training_input"] is False
        assert stored_counts(client, anchor) == (1, 1, 1)
        statements = []

        def record(_connection, _cursor, statement, _parameters, _context, _many):
            """避免变化检测为了比较去读取原始大JSON。"""
            statements.append(statement)

        engine = client.app.state.research_runtime.designs.store.engine
        event.listen(engine, "before_cursor_execute", record)
        try:
            checked = get(client, anchor + "/training-readiness").raise_for_status().json()
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert checked["status"] == "ready" and checked["training_submission"] == state
        assert not any("research_runs.input_json" in sql or "research_runs.result_json" in sql
                       or "research_dataset_snapshots.content_json" in sql for sql in statements)
        scope_reads = [sql for sql in statements if "FROM research_training_scopes" in sql]
        # 最新采用只读一次；来源解析仍单独核验准确scope_id合同。
        assert len(scope_reads) == 2 and sum("ORDER BY" in sql for sql in scope_reads) == 1
    finally:
        done, _ = calculate_next(client, ScientificRunner())
        assert done["run_id"] == first["run_id"]
    completed_duplicate = post(client, anchor + "/scope-training", {})
    assert completed_duplicate.status_code == 409
    assert completed_duplicate.json()["detail"] == UNCHANGED
    assert completed_duplicate.json()["training_submission"]["existing_run_status"] == "succeeded"
    assert post(client, anchor + "/initial-training", {}).status_code == 409
    assert get(client, anchor + "/training-readiness", company_id=2).status_code == 404
    earlier_cutoff = get(client, anchor + "/training-readiness", through_date="2025-04-12").raise_for_status().json()
    assert earlier_cutoff["training_submission"] == completed_duplicate.json()["training_submission"]
    single(client)  # 新建并采集另一实施，但未明确采用到当前训练范围。
    unchanged = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert unchanged["training_submission"] == completed_duplicate.json()["training_submission"]


def test_new_accepted_training_data_enables_new_run_and_preserves_d01(ready_client):
    """合法补齐缺失训练日后8/3变9/3，创建D02和新run，原D01不改。"""
    client = ready_client
    definition = plan_case()
    definition["observation_alignment"] = {"incomplete_rows": "exclude"}
    anchor, site = single(client, collect=False, definition=definition)
    collect_days(client, site, [*range(1, 9), 10, 11, 12])
    adopt_single(client, anchor)
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert checked["training_rows"] == 8 and checked["dev_validation_rows"] == 3
    assert checked["training_submission"]["can_submit_training"] is True
    first = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    done, _ = calculate_next(client, ScientificRunner())
    assert done["run_id"] == first["run_id"]
    old_path = anchor + "/datasets/" + first["dataset_snapshot_id"]
    frozen = get(client, old_path).raise_for_status().json()
    collect_days(client, site, [9])
    current = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert current["training_rows"] == 9 and current["dev_validation_rows"] == 3
    assert current["training_submission"]["has_new_training_input"] is True
    assert current["training_submission"]["can_submit_training"] is True
    second = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    assert second["snapshot_code"] == "D02" and second["run_id"] != first["run_id"]
    assert second["dataset_snapshot_id"] != first["dataset_snapshot_id"]
    assert get(client, old_path).raise_for_status().json() == frozen
    assert stored_counts(client, anchor) == (2, 2, 2)
    done, _ = calculate_next(client, ScientificRunner())
    assert done["run_id"] == second["run_id"]


def test_overwriting_accepted_observations_is_rejected_and_d01_remains_frozen(ready_client):
    """旧回执不能通过改值覆盖；业务库改值不等于平台接受了新训练资料。"""
    client = ready_client
    anchor, site = single(client)
    adopt_single(client, anchor)
    first = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    done, _ = calculate_next(client, ScientificRunner())
    assert done["run_id"] == first["run_id"]
    frozen_path = anchor + "/datasets/" + first["dataset_snapshot_id"]
    frozen = get(client, frozen_path).raise_for_status().json()
    job = jobs(client, site=site)[0]
    day = int(job["window"]["start_date"][-2:])
    changed = post(client, "/collection-jobs/" + job["job_id"] + "/submission", {
        "revision_sha256": job["revision_sha256"], "observations": [{
            "record_ref": "SIMULATED-CORRECTION-REJECTED", "observed_on": job["window"]["start_date"],
            "measurements": {code: {"value": 10 + day + 0.01 if code == "soil_nitrate_n_0_20cm" else 0.5 + 0.1 * day + 0.01,
                                     "unit": field["unit"]} for code, field in job["form"]["fields"].items()}}]},
        query={"collector_ref": "C1"})
    assert changed.status_code == 409, changed.text
    assert get(client, frozen_path).raise_for_status().json() == frozen
    checked = get(client, anchor + "/training-readiness").raise_for_status().json()
    assert checked["training_submission"]["can_submit_training"] is False
