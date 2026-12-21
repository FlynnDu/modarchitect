# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 17:45
# @Author  : Codex
# @File    : test_shared_readiness_performance.py
"""真PG回归共享采用批量读取、字节级血缘兼容及成长路线只读性能边界。"""

from contextlib import contextmanager
from datetime import date, datetime, timezone
import json
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event

from batch_shared_fixtures import research_client as research_client, BASE, HEADERS, SCOPE, post
from test_dataset_snapshot_prebuild import ready_client as ready_client, single, collect_days
from test_independent_test_pipeline import get, implement_fields
from test_shared_collection_datasets import collect_model_inputs
from test_cross_frequency_alignment import tomato_client as tomato_client, mlgrowth_stub_url as mlgrowth_stub_url
from test_research_runtime import ScientificRunner, calculate_next


def serialized(value):
    """保持键与列表顺序序列化，不排序来掩盖字节兼容性差异。"""
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":")).encode()


@contextmanager
def sql_statements(engine):
    """在已授权的实际连接上计数全部SQL，监听器随用例释放，不以耗时作断言。"""
    statements = []

    def count(connection, cursor, statement, parameters, context, executemany):
        """仅记录语句，禁止收集含业务值或凭据的绑定参数。"""
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", count)


def test_accepted_shared_receipts_have_constant_sql_and_identical_original_records(ready_client, monkeypatch):
    """22/24条真实共享采用读回同一原值/顺序/血缘，全部SQL数与N无关。"""
    from modarchitect.persistence.base import internal_principal
    from modarchitect.persistence.collection_task_store import CollectionTaskStore
    from modarchitect.persistence.shared_observation_reader import adopted_task

    client = ready_client
    anchor, _ = single(client)
    storage = client.app.state.research_runtime.designs.store
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    reader = CollectionTaskStore(storage)
    totals, sizes = [], []
    for end in (date(2025, 4, 11), date(2025, 4, 12)):
        with sql_statements(storage.engine) as statements:
            rows = reader.accepted(owner, UUID(anchor.rsplit("/", 1)[-1]), date(2025, 4, 1), end)
        totals.append(len(statements))
        sizes.append(len(rows))
        assert sum("research_collection_adoptions" in sql for sql in statements) == 1
        assert all("manifest_json" not in row for row in rows)
        assert [(row["business_date"], row["task_id"]) for row in rows] == sorted(
            (row["business_date"], row["task_id"]) for row in rows)
        with storage.transaction(owner) as tx:
            for row in rows:
                original = adopted_task(tx, row["task_id"])
                assert original["submission_id"] == row["submission_id"]
                assert original["request_sha256"] == row["request_sha256"]
                assert serialized(row["records"]) == serialized(original["records"])
    assert sizes == [22, 24]
    print("ACCEPTED_SQL", dict(zip(sizes, totals)))
    assert totals[0] == totals[1] and max(totals) <= 20, totals

    # 刻意从同日任务中间切批，构表按原顺序合并，明细接口仍拒绝过大窗口。
    monkeypatch.setattr("modarchitect.persistence.collection_task_store.ACCEPTED_BATCH", 7)
    window = (owner, UUID(anchor.rsplit("/", 1)[-1]), date(2025, 4, 1), date(2025, 4, 12))
    with pytest.raises(ValueError, match="smaller collection data window"):
        reader.accepted(*window)
    assert serialized(reader.accepted(*window, for_dataset=True)) == serialized(rows)


def test_training_readiness_has_constant_sql_for_completed_shared_tasks(ready_client):
    """HTTP完整就绪链路22/24任务使用相同常数SQL，三组/观察数仍准确。"""
    client = ready_client
    anchor, _ = single(client)
    totals, sizes = [], []
    for day in ("2025-04-11", "2025-04-12"):
        with sql_statements(client.app.state.research_runtime.designs.store.engine) as statements:
            response = client.get(BASE + anchor + "/training-readiness", headers=HEADERS,
                params={**SCOPE, "through_date": day}).raise_for_status().json()
        assert response["status"] == "ready", response
        assert response["rows"] == response["total_rows"] == int(day[-2:])
        assert response["training_rows"] == 9 and response["independent_test_rows"] == 0
        totals.append(len(statements))
        sizes.append(2 * response["rows"])
    print("READINESS_SQL", dict(zip(sizes, totals)))
    assert totals[0] == totals[1] and max(totals) <= 150, totals


@pytest.mark.parametrize("state", ["current", "pending_refresh", "disabled", "changed", "unadopted"])
def test_asset_growth_only_reads_matching_published_readiness(monkeypatch, state):
    """清洗方案不在查询时构表，只有准确范围的有效发布能提供就绪证据。"""
    from unittest.mock import Mock

    from modarchitect.growth_pipeline import growth_pipeline
    from modarchitect.persistence.growth_pipeline_store import GrowthPipelineStore

    design, version, study, scope_id = (uuid4() for _ in range(4))
    plan = {"design_mode": "observations"}
    loop, owner = Mock(), Mock()
    runtime = loop.studies.runtime
    runtime.overview_studies = frozenset()
    loop.studies.applied.return_value = ({"design_id": design, "design_version_id": version},
                                         {"definition": {"research_plan": plan}})
    loop.scopes.read.return_value = None if state == "unadopted" else {
        "scope_id": scope_id, "scope_json": {"definition": plan, "design_version_id": str(version)}}
    monkeypatch.setattr(GrowthPipelineStore, "records", lambda *args, **kwargs: ([], []))
    loop.readiness.side_effect = AssertionError("Growth GET must not build datasets")
    if state == "disabled":
        runtime.overviews = None
    else:
        runtime.overviews.read.return_value = {"status": "pending_refresh"} if state == "pending_refresh" else {
            "status": "current", "scope_id": uuid4() if state == "changed" else scope_id,
            "design_version_id": str(version), "study_id": study,
            "data": {"status": "ready", "dataset_summary": {"training_rows": 21, "dev_validation_rows": 5,
                      "independent_test_rows": 0, "total_rows": 26}}}
    result = growth_pipeline(loop, owner, design, study_id=study, summary_view=True)
    assert result["training_card"]["can_start_training"] is (state == "current")
    assert result["dataset_card"]["training_rows"] == (21 if state == "current" else 0)
    assert result["dataset_snapshots"] == []
    if state not in {"disabled", "unadopted"}:
        runtime.overviews.read.assert_called_once_with(owner, study, "readiness")


@pytest.mark.parametrize("scoped", [False, True])
def test_unchanged_growth_pipeline_does_not_rebuild_readiness_and_preserves_response(ready_client, monkeypatch, scoped):
    """已封存且无新资料时不重构实时表；对照强制实时结果逐字段相同。"""
    from modarchitect.study_loop import StudyCollectionLoop

    client = ready_client
    anchor, _ = single(client)
    if scoped:
        post(client, anchor + "/training-scope", {"study_ids": [anchor.rsplit("/", 1)[-1]]}).raise_for_status()
    started = post(client, anchor + "/initial-training", {}).raise_for_status().json()
    done, _ = calculate_next(client, ScientificRunner())
    assert done["run_id"] == started["run_id"] and done["status"] == "succeeded"
    path = "/designs/" + started["design_id"] + "/growth-pipeline"
    baseline = forced_live_growth(client, path, monkeypatch)
    assert baseline["dataset_card"]["has_newer_observations"] is False
    assert baseline["training_card"]["can_start_training"] is True
    calls = []
    original = StudyCollectionLoop.readiness

    def counted(*args, **kwargs):
        """只观测真实入口调用，不替换其资格校验或计算。"""
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(StudyCollectionLoop, "readiness", counted)
    with sql_statements(client.app.state.research_runtime.designs.store.engine) as statements:
        optimized = get(client, path).raise_for_status().json()
    assert optimized == baseline
    print("UNCHANGED_GROWTH_SQL", len(statements))
    assert not calls, len(calls)


def forced_live_growth(client, path, monkeypatch):
    """只禁用轻量优化取得原实时对照，所有授权、构表和返回处理仍走正式入口。"""
    with monkeypatch.context() as context:
        context.setattr("modarchitect.dataset_snapshots.unchanged_snapshot_readiness", lambda *args, **kwargs: None)
        return get(client, path).raise_for_status().json()


def test_growth_rechecks_new_closed_day_and_late_collection(ready_client, monkeypatch):
    """无新回执也须在业务日推进后发现缺采；补录后回到ready，始终与原实时结果一致。"""
    from modarchitect.study_loop import StudyCollectionLoop

    client = ready_client
    instant = datetime(2025, 4, 12, 4, tzinfo=timezone.utc)
    monkeypatch.setattr("modarchitect.study_loop.now", lambda: instant)
    anchor, site = single(client, collect=False)
    collect_days(client, site, range(1, 12))
    started = post(client, anchor + "/initial-training", {}).raise_for_status().json()
    done, _ = calculate_next(client, ScientificRunner())
    assert done["run_id"] == started["run_id"] and done["status"] == "succeeded"
    path = "/designs/" + started["design_id"] + "/growth-pipeline"
    instant = datetime(2025, 4, 13, 4, tzinfo=timezone.utc)
    original, calls = StudyCollectionLoop.readiness, []

    def counted(*args, **kwargs):
        """记录业务日变化后的真正实时检查。"""
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(StudyCollectionLoop, "readiness", counted)
    missing = get(client, path).raise_for_status().json()
    assert calls and not missing["training_card"]["can_start_training"]
    assert missing["dataset_card"]["has_newer_observations"] is False
    assert missing == forced_live_growth(client, path, monkeypatch)
    calls.clear()
    collect_days(client, site, [12])
    later = get(client, path).raise_for_status().json()
    assert calls and later["training_card"]["can_start_training"]
    assert later["dataset_card"]["has_newer_observations"] is True
    assert later == forced_live_growth(client, path, monkeypatch)
    assert later["dataset_card"]["total_rows"] == missing["dataset_card"]["total_rows"] == 11


def test_growth_joint_scope_reuses_only_current_unchanged_members(ready_client, monkeypatch):
    """联合训练和独立测试不变时跳过实时构表，范围改变后重新检查且保持旧快照统计。"""
    from modarchitect.study_loop import StudyCollectionLoop

    client = ready_client
    _, ids, site = implement_fields(client)
    for offset in range(3):
        collect_model_inputs(client, site + offset)
    anchor = "/studies/" + ids[0]
    scope = post(client, anchor + "/training-scope", {
        "study_ids": ids[:2], "independent_test_study_ids": ids[2:]}).raise_for_status().json()
    started = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    done, _ = calculate_next(client, ScientificRunner())
    assert done["run_id"] == started["run_id"] and done["status"] == "succeeded"
    path = "/designs/" + started["design_id"] + "/growth-pipeline"
    original, calls = StudyCollectionLoop.readiness, []

    def counted(*args, **kwargs):
        """完整执行原检查，只观察是否需要重构表。"""
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(StudyCollectionLoop, "readiness", counted)
    before = get(client, path).raise_for_status().json()
    assert not calls and before["training_card"]["can_start_training"]
    assert before == forced_live_growth(client, path, monkeypatch)
    post(client, anchor + "/training-scope", {"study_ids": ids[:1], "independent_test_study_ids": ids[2:],
        "expected_scope_id": scope["scope_id"]}).raise_for_status()
    calls.clear()
    changed = get(client, path).raise_for_status().json()
    assert calls and changed["training_card"]["can_start_training"]
    assert changed == forced_live_growth(client, path, monkeypatch)
    assert changed["dataset_card"]["total_rows"] == before["dataset_card"]["total_rows"] == 36


def test_tomato_three_profiles_are_read_once_each_and_match_all_legacy_receipts(tomato_client):
    """27条番茄生长/总叶面积/鲜重任务仅6次共享SQL，保留破坏性/非破坏性实际样株。"""
    from test_collection_decoupling import _publish, _request, _implement, _jobs, FRESH_PLAN, POINT
    from modarchitect.persistence.base import internal_principal
    from modarchitect.persistence.shared_observation_reader import adopted_task, adopted_tasks
    from modarchitect.persistence.shared_collection_tables import RESULT_TABLES

    client = tomato_client
    company = 1000 + uuid4().int % 1000000000
    version, items = _publish(client, FRESH_PLAN, company)
    body = _request(client, version, items, company)
    for binding in body["collection"]["bindings"]:
        binding["sample_refs"] = [POINT + "-PERF-" + str(i) for i in range(9)]
    _implement(client, body, company)
    calendar = _jobs(client, company, collector_ref="12590", site_id=418)["items"]
    assert len(calendar) == 27
    task_ids = []
    for job in calendar:
        response = post(client, "/collection-jobs/" + job["job_id"] + "/submission", {
            "revision_sha256": job["revision_sha256"], "observations": [{"record_ref": "SIM-PERF-TOMATO",
                "observed_on": job["window"]["start_date"], "measurements": {
                    code: {"value": 10.0, "unit": field["unit"]} for code, field in job["form"]["fields"].items()
                    if not field.get("read_only")}}]}, company=company, query={"collector_ref": "12590"})
        assert response.status_code == 200, response.text
        task_ids.extend(UUID(row["task_id"]) for row in response.json()["adoptions"])
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": company, "subject": "business_api"})
    storage = client.app.state.research_runtime.designs.store
    with storage.transaction(owner) as tx:
        with sql_statements(storage.engine) as statements:
            batch = adopted_tasks(tx, task_ids + task_ids[:2])
        assert len(batch) == 27 and len(statements) == 6
        profiles = {source["profile_code"] for row in batch.values() for record in row["records"]
                    for source in record["source_fields"].values()}
        assert len(profiles) == 3
        for profile in profiles:
            table = RESULT_TABLES[profile].name
            query, = (sql for sql in statements if "FROM " + table in sql)
            assert table + ".result_id" in query.partition("WHERE")[2]
        for identity in task_ids:
            assert serialized(batch[identity]) == serialized(adopted_task(tx, identity))
        with sql_statements(storage.engine) as empty_queries:
            assert adopted_tasks(tx, []) == {}
        assert not empty_queries
    other = internal_principal({"source": SCOPE["provider_name"], "company_id": company + 1, "subject": "business_api"})
    with storage.transaction(other) as tx:
        assert adopted_tasks(tx, task_ids) == {}
    print("TOMATO_THREE_PROFILE_SQL", len(statements), "tasks", len(batch))


@pytest.mark.parametrize("damage", ["field_checksum", "adoption_checksum"])
def test_batch_reader_preserves_checksum_rejection_in_real_rls_transaction(ready_client, damage):
    """可回滚真库损坏检测：字段和采用摘要漂移时，新旧读取都拒绝，不回退JSON值。"""
    import os
    import re
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from modarchitect.persistence.base import DesignConflict, internal_principal
    from modarchitect.persistence.design_store import DesignTransaction
    from modarchitect.persistence.collection_task_store import CollectionTaskStore
    from modarchitect.persistence.shared_collection_tables import adoptions, field_refs
    from modarchitect.persistence.shared_observation_reader import adopted_task, adopted_tasks

    client = ready_client
    anchor, _ = single(client)
    storage = client.app.state.research_runtime.designs.store
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    reader = CollectionTaskStore(storage)
    before = reader.accepted(owner, UUID(anchor.rsplit("/", 1)[-1]), date(2025, 4, 1), date(2025, 4, 12))
    task_id = before[0]["task_id"]
    observation_id = UUID(before[0]["records"][0]["source_observation_id"])
    address = make_url(os.environ["MODARCHITECT_TEST_MIGRATION_DATABASE_URL"])
    application = make_url(os.environ["MODARCHITECT_TEST_DATABASE_URL"])
    assert address.host == application.host == "127.0.0.1"
    assert address.port == application.port and address.database == application.database
    assert re.fullmatch(r"modarchitect_[a-z0-9_]*test[a-z0-9_]*", address.database)
    assert re.fullmatch(r"[a-z][a-z0-9_]+", application.username)
    engine = create_engine(address, hide_parameters=True)
    table = field_refs if damage == "field_checksum" else adoptions
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(text("ALTER TABLE public.%s DISABLE TRIGGER preserve_shared_evidence" % table.name))
                if damage == "field_checksum":
                    connection.execute(field_refs.update().where(field_refs.c.observation_id == observation_id).values(value_sha256="0" * 64))
                else:
                    connection.execute(adoptions.update().where(adoptions.c.task_id == task_id).values(request_sha256="0" * 64))
                connection.execute(text('SET LOCAL ROLE "' + application.username + '"'))
                connection.execute(text("SELECT set_config('modarchitect.company_source',:source,true),"
                    "set_config('modarchitect.company_id','1',true),set_config('modarchitect.subject','business_api',true),"
                    "set_config('modarchitect.collector_ref','',true)"), {"source": SCOPE["provider_name"]})
                tx = DesignTransaction(connection, owner)
                reason = "numeric checksum" if damage == "field_checksum" else "Adoption checksum"
                with pytest.raises(DesignConflict, match=reason):
                    adopted_tasks(tx, [task_id])
                with pytest.raises(DesignConflict, match=reason):
                    adopted_task(tx, task_id)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
    assert reader.accepted(owner, UUID(anchor.rsplit("/", 1)[-1]), date(2025, 4, 1), date(2025, 4, 12)) == before
