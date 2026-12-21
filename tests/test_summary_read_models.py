# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 18:27
# @Author  : Codex
# @File    : test_summary_read_models.py
"""真实HTTP及低权PG验收统计投影、原子性和历史科学口径。"""

from copy import deepcopy
import json
import os
from uuid import UUID

import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from batch_shared_fixtures import research_client as research_client, post, SCOPE, BASE, HEADERS
from test_dataset_snapshot_prebuild import ready_client as ready_client, single, stored_counts
from test_independent_test_pipeline import get, implement_fields
from test_research_runtime import ScientificRunner, calculate_next, INTERNAL, WORKER
from test_shared_collection_datasets import collect_model_inputs


@pytest.fixture
def scored_case(ready_client):
    """三块独立模拟地块真实采集、训练和评分，原始算法及科学校验不替换。"""
    client = ready_client
    _, ids, site = implement_fields(client)
    for offset in range(3):
        collect_model_inputs(client, site + offset)
    anchor = "/studies/" + ids[0]
    post(client, anchor + "/training-scope", {"study_ids": ids[:2], "independent_test_study_ids": ids[2:]}).raise_for_status()
    started = post(client, anchor + "/scope-training", {}).raise_for_status().json()
    finished, _ = calculate_next(client, ScientificRunner())
    assert finished["run_id"] == started["run_id"]
    validation = post(client, anchor + "/scope-training/" + started["run_id"] + "/independent-validation", {}).raise_for_status().json()
    scored, _ = calculate_next(client, ScientificRunner())
    assert scored["run_id"] == validation["run_id"]
    return client, anchor, started, validation


def owner():
    """只构造既有测试企业主体，数据库仍使用真实低权限连接。"""
    from modarchitect.persistence.base import internal_principal

    return internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})


def test_growth_checks_match_authorized_frozen_versions(scored_case, monkeypatch):
    """只通过授权投影核对冻结版本，旧客户端和跨企业请求没有摘要。"""
    from modarchitect.studies import ResearchStudies

    client, anchor, started, _ = scored_case
    path = "/designs/" + started["design_id"] + "/growth-pipeline"
    original = get(client, path, view="summary").raise_for_status()
    header = "X-Growth-Checks"
    assert header not in original.headers

    def read(company=1):
        """通过实际业务路由发起带协商头的查询。"""
        return client.get(BASE + path, params={**SCOPE, "company_id": company, "view": "summary"},
                          headers={**HEADERS, header: "frozen-v1"})

    dataset = anchor + "/datasets/" + started["dataset_snapshot_id"]
    run = anchor + "/runs/" + started["run_id"]
    expected = {"research" + dataset: get(client, dataset).raise_for_status().json()["sha256"],
                "research" + run: get(client, run).raise_for_status().json()["result_sha256"]}

    def unexpected(*args, **kwargs):
        """已有投影时不再从详情接口重读原文。"""
        pytest.fail("应复用已核验的冻结投影")

    monkeypatch.setattr(ResearchStudies, "read_run", unexpected)
    monkeypatch.setattr(ResearchStudies, "read_dataset", unexpected)
    checked = read().raise_for_status()
    assert checked.content == original.content
    assert json.loads(checked.headers[header]) == expected
    other = read(2)
    assert other.status_code == 404 and header not in other.headers


def test_summary_view_preserves_frozen_statistics_and_metric_basis(scored_case):
    """轻量视图不传逐行预测；统计、编号、指标、当前资格及原件逐项相同。"""
    client, anchor, started, validation = scored_case
    path = "/designs/" + started["design_id"] + "/growth-pipeline"
    dataset_path = anchor + "/datasets/" + started["dataset_snapshot_id"]
    original = get(client, dataset_path).raise_for_status().json()
    full = get(client, path).raise_for_status().json()
    light = get(client, path, view="summary").raise_for_status().json()
    assert light.pop("view") == "summary"
    expected = deepcopy(full)
    for key in ("predictions", "residuals"):
        expected["independent_validation_card"].pop(key)
    assert light == expected
    assert full["independent_validation_card"]["run_id"] == validation["run_id"]
    assert (light["dataset_card"]["total_rows"], light["dataset_card"]["training_rows"],
            light["dataset_card"]["dev_validation_rows"], light["dataset_card"]["independent_test_rows"]) == (36, 18, 6, 12)
    history = get(client, anchor + "/dataset-snapshots").raise_for_status().json()
    summary_history = get(client, anchor + "/dataset-snapshots", view="summary").raise_for_status().json()
    assert summary_history.pop("view") == "summary" and summary_history == history
    assert history["items"][0]["snapshot_code"] == "D01"
    assert get(client, dataset_path).raise_for_status().json() == original
    assert get(client, path, view="summary", company_id=2).status_code == 404
    assert get(client, anchor + "/dataset-snapshots", view="summary", company_id=2).status_code == 404
    assert get(client, path, view="invalid").status_code == 422
    engine = client.app.state.research_runtime.designs.store.engine
    queries = []

    def record(_connection, _cursor, statement, _parameters, _context, _many):
        """确保历史摘要读取不携带完整观测或运行输入/成果大列。"""
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        get(client, anchor + "/dataset-snapshots", view="summary").raise_for_status()
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert not any("dataset.research_dataset_snapshots.content_json" in query or "research_runs.input_json" in query
                   or "research_runs.result_json" in query for query in queries)
    queries.clear()
    event.listen(engine, "before_cursor_execute", record)
    try:
        get(client, path).raise_for_status()
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert sum("dataset.research_dataset_snapshots.content_json" in query for query in queries) == 1


def test_growth_reads_only_new_member_sources(scored_case, monkeypatch):
    """在三地块样例的读取副本上加入重叠气象引用，验证实际 GET、授权查询及正文。"""
    from modarchitect.contracts.identifiers import identity_sha256
    from modarchitect.persistence.growth_pipeline_store import GrowthPipelineStore
    from modarchitect.study_loop import StudyCollectionLoop
    from test_collection_archive_storage import _source_case

    client, anchor, train, _ = scored_case
    study = UUID(anchor.split("/")[-1])
    store = client.app.state.research_runtime.designs.store
    case = {"owner": owner(), "design_store": store, "plan": {"study_id": study, "design_id": UUID(train["design_id"])}}
    refs = []
    for value in (17, 18):
        source, identity, attempt, result, _, _ = _source_case(case, "weather", source_value=value)
        refs.extend(source.complete(identity, attempt, result, None)["snapshot_ids"])
    records = GrowthPipelineStore.records
    progress = StudyCollectionLoop.collection_progress

    def history(*args, **kwargs):
        """历史只有第一项，保持数据库原件不变。"""
        snapshots, runs = records(*args, **kwargs)
        content = snapshots[0]["content_json"]
        member = next(row for row in content["training_scope"]["members"] if row["study_id"] == str(study))
        member["source_snapshot_ids"] = content["source_snapshot_ids"] = refs[:1]
        if not kwargs["summary"]:
            snapshots[0] = {**snapshots[0], "content_sha256": identity_sha256(content)}
        return snapshots, runs

    def current(loop, principal, member, start, end):
        """两项工程来源均在目标日期之外，不改变训练行。"""
        rows, blocked, sources = progress(loop, principal, member, start, end)
        return rows, blocked, refs if member == study else sources

    monkeypatch.setattr(GrowthPipelineStore, "records", history)
    monkeypatch.setattr(StudyCollectionLoop, "collection_progress", current)
    monkeypatch.setattr("modarchitect.dataset_snapshots.unchanged_snapshot_readiness", lambda *a, **kw: None)
    batches = []
    old, new = map(UUID, refs)

    def count(_conn, _cursor, sql, params, _ctx, _many):
        """只统计实际取回的引用，不记录查询参数。"""
        if "FROM input_source_snapshots JOIN" in sql:
            batches.append({old, new}.intersection(params.values()))

    event.listen(store.engine, "before_cursor_execute", count)
    try:
        for view in ("summary", "full"):
            expected = None
            for disabled in ("1", "0", "0"):
                batches.clear()
                monkeypatch.setenv("MODARCHITECT_DISABLE_SOURCE_READ_REUSE", disabled)
                result = get(client, "/designs/" + train["design_id"] + "/growth-pipeline", view=view).raise_for_status()
                expected = expected or result.content
                assert result.content == expected
                assert batches == [{old}, {old, new} if disabled == "1" else {new}]
    finally:
        event.remove(store.engine, "before_cursor_execute", count)


def test_runtime_details_read_a_snapshot_once_and_do_not_cache_next_request(scored_case, monkeypatch):
    """一次请求不重复取原件，另一次请求和其他企业仍重新进行授权读取。"""
    client, anchor, started, _ = scored_case
    engine = client.app.state.research_runtime.designs.store.engine
    statements = []
    member_queries = []

    def record(_connection, _cursor, statement, _parameters, _context, _many):
        """仅计数准确快照详情SQL，不读取参数。"""
        if "FROM dataset.research_dataset_snapshots" in statement and "WHERE dataset.research_dataset_snapshots.dataset_id =" in statement:
            statements.append(statement)
        if "FROM research_studies" in statement:
            member_queries.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        path = anchor + "/runs/" + started["run_id"]
        with monkeypatch.context() as disabled:
            disabled.setenv("MODARCHITECT_DISABLE_SOURCE_READ_REUSE", "1")
            expected = get(client, path).raise_for_status().content
            assert len(member_queries) == 3
        for _ in range(2):
            member_queries.clear()
            count = len(statements)
            assert get(client, path).raise_for_status().content == expected
            assert len(statements) - count == 1
            assert len(member_queries) == 1
        assert get(client, anchor + "/runs/" + started["run_id"], company_id=2).status_code == 404
    finally:
        event.remove(engine, "before_cursor_execute", record)


@pytest.fixture
def admin_engine():
    """故障注入只允许显式本地测试库，绝不采用应用生产连接。"""
    url = os.getenv("MODARCHITECT_TEST_MIGRATION_DATABASE_URL")
    if not url:
        pytest.skip("Requires the isolated migration database")
    parsed = make_url(url)
    if parsed.host not in {"127.0.0.1", "localhost"} or "test" not in parsed.database:
        raise RuntimeError("Summary fault injection requires a local test database")
    engine = create_engine(url, hide_parameters=True)
    try:
        yield engine
    finally:
        engine.dispose()


def test_snapshot_summary_failure_rolls_back_freeze_run_and_queue(ready_client, admin_engine):
    """数据库拒绝该实施摘要时整笔冻结训练回滚，恢复后依然从D01开始。"""
    client = ready_client
    anchor, _ = single(client)
    identity = UUID(anchor.rsplit("/", 1)[-1])
    with admin_engine.begin() as connection:
        connection.execute(text("""CREATE FUNCTION fail_summary_acceptance() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
          IF EXISTS(SELECT 1 FROM dataset.research_dataset_snapshots WHERE dataset_id=NEW.dataset_id AND study_id='%s'::uuid)
          THEN RAISE EXCEPTION 'Simulated summary failure'; END IF; RETURN NEW; END $$""" % identity))
        connection.execute(text("CREATE TRIGGER summary_acceptance_fault BEFORE INSERT ON dataset.research_dataset_summaries FOR EACH ROW EXECUTE FUNCTION fail_summary_acceptance()"))
    try:
        with pytest.raises(DBAPIError):
            post(client, anchor + "/initial-training", {})
        assert stored_counts(client, anchor) == (0, 0, 0)
    finally:
        with admin_engine.begin() as connection:
            connection.execute(text("DROP TRIGGER summary_acceptance_fault ON dataset.research_dataset_summaries"))
            connection.execute(text("DROP FUNCTION fail_summary_acceptance()"))
    started = post(client, anchor + "/initial-training", {}).raise_for_status().json()
    assert started["snapshot_code"] == "D01"
    finished, _ = calculate_next(client, ScientificRunner())
    assert finished["run_id"] == started["run_id"]


def test_accepted_run_summary_is_atomic_and_late_attempt_cannot_replace_it(ready_client, admin_engine):
    """完成回传的摘要失败一起回滚；重试同次回传成功，迟到attempt拒绝。"""
    from uuid import uuid4
    from modarchitect.runtime.executor import execute
    from modarchitect.persistence.summary_store import run_summaries

    client = ready_client
    anchor, _ = single(client)
    started = post(client, anchor + "/initial-training", {}).raise_for_status().json()
    job = client.post(INTERNAL + "/dispatch/next", headers=WORKER).raise_for_status().json()["job"]
    assert job["run_id"] == started["run_id"]
    claim = client.post(INTERNAL + "/claim", headers=WORKER, json={"run_id": job["run_id"], "dispatch_token": job["dispatch_token"]}).raise_for_status().json()
    body = {"attempt_id": claim["attempt_id"], "result": execute(claim["input"], ScientificRunner())}
    with admin_engine.begin() as connection:
        connection.execute(text("""CREATE FUNCTION fail_run_summary_acceptance() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
          IF NEW.run_id='%s'::uuid THEN RAISE EXCEPTION 'Simulated result summary failure'; END IF; RETURN NEW; END $$""" % UUID(job["run_id"])))
        connection.execute(text("CREATE TRIGGER summary_acceptance_fault BEFORE INSERT ON research_run_summaries FOR EACH ROW EXECUTE FUNCTION fail_run_summary_acceptance()"))
    path = INTERNAL + "/runs/" + job["run_id"] + "/complete"
    try:
        with pytest.raises(DBAPIError):
            client.post(path, headers=WORKER, json=body)
        assert get(client, anchor + "/runs/" + job["run_id"]).json()["status"] == "running"
    finally:
        with admin_engine.begin() as connection:
            connection.execute(text("DROP TRIGGER summary_acceptance_fault ON research_run_summaries"))
            connection.execute(text("DROP FUNCTION fail_run_summary_acceptance()"))
    finished = client.post(path, headers=WORKER, json=body).raise_for_status().json()
    assert client.post(path, headers=WORKER, json=body).raise_for_status().json() == finished
    assert client.post(path, headers=WORKER, json={**body, "attempt_id": str(uuid4())}).status_code == 409
    store = client.app.state.research_runtime.designs.store
    with store.transaction(owner()) as tx:
        row = tx.connection.execute(select(run_summaries).where(run_summaries.c.run_id == UUID(job["run_id"]))).mappings().one()
        assert row["source_sha256"] == finished["result_sha256"] and str(row["attempt_id"]) == claim["attempt_id"]
        with pytest.raises(DBAPIError), tx.connection.begin_nested():
            tx.connection.execute(run_summaries.update().where(run_summaries.c.run_id == UUID(job["run_id"])).values(summary_sha256="0" * 64))


def test_missing_historical_summary_is_readonly_and_corruption_is_rejected(scored_case, admin_engine):
    """旧缺投影只读推导不改原件；投影损坏拒绝，完整路径仍核验原内容。"""
    from modarchitect.persistence.summary_store import dataset_summaries, run_summaries

    client, anchor, started, _ = scored_case
    identity = UUID(started["dataset_snapshot_id"])
    path = anchor + "/dataset-snapshots"
    original = get(client, path).raise_for_status().json()
    run_ids = [UUID(started["run_id"])]
    with admin_engine.begin() as connection:
        row = dict(connection.execute(select(dataset_summaries).where(dataset_summaries.c.dataset_id == identity)).mappings().one())
        run_rows = [dict(value) for value in connection.execute(select(run_summaries).where(run_summaries.c.run_id.in_(run_ids))).mappings()]
        connection.execute(text("ALTER TABLE research_run_summaries DISABLE TRIGGER immutable_research_summary"))
        connection.execute(run_summaries.delete().where(run_summaries.c.run_id.in_(run_ids)))
        connection.execute(text("ALTER TABLE research_run_summaries ENABLE TRIGGER immutable_research_summary"))
        connection.execute(text("ALTER TABLE dataset.research_dataset_summaries DISABLE TRIGGER immutable_research_summary"))
        connection.execute(dataset_summaries.delete().where(dataset_summaries.c.dataset_id == identity))
        connection.execute(text("ALTER TABLE dataset.research_dataset_summaries ENABLE TRIGGER immutable_research_summary"))
    try:
        queries = []

        def record(_connection, _cursor, statement, _parameters, _context, _many):
            """缺运行投影的历史列表也不得逐条补查大成果。"""
            queries.append(statement)

        engine = client.app.state.research_runtime.designs.store.engine
        event.listen(engine, "before_cursor_execute", record)
        try:
            fallback = get(client, path, view="summary").raise_for_status().json()
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert fallback.pop("view") == "summary" and fallback == original
        assert not any("research_runs.result_json" in query for query in queries)
        with admin_engine.connect() as connection:
            assert connection.execute(select(dataset_summaries.c.dataset_id).where(dataset_summaries.c.dataset_id == identity)).first() is None
    finally:
        with admin_engine.begin() as connection:
            connection.execute(dataset_summaries.insert().values(**row))
            connection.execute(run_summaries.insert(), run_rows)
    with admin_engine.begin() as connection:
        connection.execute(text("ALTER TABLE dataset.research_dataset_summaries DISABLE TRIGGER immutable_research_summary"))
        connection.execute(dataset_summaries.update().where(dataset_summaries.c.dataset_id == identity).values(summary_sha256="0" * 64))
        connection.execute(text("ALTER TABLE dataset.research_dataset_summaries ENABLE TRIGGER immutable_research_summary"))
    try:
        assert get(client, path, view="summary").status_code == 409
        assert get(client, path).raise_for_status().json() == original
    finally:
        with admin_engine.begin() as connection:
            connection.execute(text("ALTER TABLE dataset.research_dataset_summaries DISABLE TRIGGER immutable_research_summary"))
            connection.execute(dataset_summaries.update().where(dataset_summaries.c.dataset_id == identity).values(summary_sha256=row["summary_sha256"]))
            connection.execute(text("ALTER TABLE dataset.research_dataset_summaries ENABLE TRIGGER immutable_research_summary"))
