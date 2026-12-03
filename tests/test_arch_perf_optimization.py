# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:15
# @Author  : Codex
# @File    : test_arch_perf_optimization.py
"""架构解耦与性能并发底层优化的多场景验收测试（AC-1 至 AC-6）。"""

import ast
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event, insert, update

from modarchitect.api import create_app
from modarchitect.contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from modarchitect.contracts.identifiers import identity_sha256, new_uuid7
from modarchitect.persistence.collection_tables import events as calendar_events_table
from modarchitect.persistence.design_store import DesignStore
from modarchitect.persistence.dispatch_capacity import worker_capacity
from modarchitect.persistence.source_store import SourceStore
from modarchitect.runtime.store import RuntimeStore
from modarchitect.studies import ResearchStudies
from modarchitect.study_loop import StudyCollectionLoop
from test_collection_groups import grouped as grouped
from test_collection_tasks_api import _approved_for_test, _study, maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_direct_business_application import direct as direct
from test_dispatch_capacity import finish as finish_run, sources as enqueue_sources
from test_input_acquisition import SOURCE_INTERNAL
from test_research_application_portal import portal as portal
from test_research_runtime import BASE, WORKER, WRITE, runtime_clients as runtime_clients
from test_study_collection_loop import _application, _submit_model

REPO_ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def count_sql(engine):
    """统计指定 SQLAlchemy Engine 在上下文内执行的实际 SQL 语句。"""
    statements: list[str] = []

    def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.strip())

    event.listen(engine, "before_cursor_execute", before_cursor_execute)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", before_cursor_execute)


def _test_principal(source="test_provider", company_id=101, subject="researcher-1") -> VerifiedPrincipal:
    """构造测试环境内的可信主体，与 AUTH 委派身份保持一致。"""
    now = datetime.now(timezone.utc)
    return VerifiedPrincipal(
        CompanyIdentity(source, company_id),
        subject,
        "modarchitect",
        "test_delegation_v1",
        now,
        now + timedelta(minutes=10),
    )


def _owner_from_client(client) -> VerifiedPrincipal:
    """通过与 test_design_api 相同测试身份解析当前真实企业主体。"""
    return client.app.state.gateway.identify(AUTH["X-Enterprise-Delegation"])


def _study_loop_for(client) -> StudyCollectionLoop:
    """复用应用同一受权数据库和目录构建闭环服务。"""
    studies = ResearchStudies(client.app.state.research_runtime)
    return StudyCollectionLoop(studies)


# ---------------------------------------------------------------------------
# AC-1: OpenAPI 零变更与向后兼容符号导出守卫
# ---------------------------------------------------------------------------

def test_openapi_and_reexports_are_strictly_preserved():
    """验证 OpenAPI 规模与重构拆出模块的全部向后兼容重导出保持完整。"""
    app = create_app(database_url=None, api_key="baseline-key")
    schema = app.openapi()
    assert len(schema["paths"]) == 201
    assert len(schema["components"]["schemas"]) == 171

    # 校验全部原导入路径向后兼容，不破坏调用方或外部测试
    from modarchitect.api_auth import api_key_header, local_simulation, require_key
    from modarchitect.collection_schedule import annual_windows, merge_windows
    from modarchitect.collection_workspace import _key, sign_ui_claims, verify_ui_claims
    from modarchitect.contracts.model_center.components import Code, ComponentDefinition, Composition, Contract, DesignPublication
    from modarchitect.input_sources.service import validate_acquisition_result
    from modarchitect.observation_alignment import validate_alignment
    from modarchitect.persistence.collection_task_store import plans, submissions, tasks
    from modarchitect.persistence.design_store import DesignConflict, StudyVersionConflict
    from modarchitect.persistence.study_loop_store import applications, events, execution_index, source_retries, training_cycles
    from modarchitect.routes import api_key_header as routes_header, require_key as routes_require_key
    from modarchitect.runtime.dispatch_capacity import WORKER_CAPACITY, worker_capacity as rt_cap, worker_slot_available
    from modarchitect.runtime.executor import configuration, evaluate, observation_input, table_key
    from modarchitect.runtime.service import profile_key, profiles
    from modarchitect.runtime.store import internal_principal, now
    from modarchitect.runtime.workspace import COOKIE, MAX_AGE, local_simulation as ws_local_sim, principal, signing_key
    from modarchitect.studies import StudyExecution

    assert routes_header is api_key_header
    assert routes_require_key is require_key
    assert ws_local_sim is local_simulation
    assert rt_cap is worker_capacity
    assert WORKER_CAPACITY == 2
    for symbol in (
        annual_windows, merge_windows, _key, sign_ui_claims, verify_ui_claims,
        Code, ComponentDefinition, Composition, Contract, DesignPublication,
        validate_acquisition_result, validate_alignment, plans, submissions, tasks,
        DesignConflict, StudyVersionConflict, applications, events, execution_index,
        source_retries, training_cycles, worker_slot_available, configuration,
        evaluate, observation_input, table_key, profile_key, profiles,
        internal_principal, now, COOKIE, MAX_AGE, principal, signing_key, StudyExecution,
    ):
        assert symbol is not None


# ---------------------------------------------------------------------------
# AC-2: 日历与多点表单 N+1 消除 + 逐字段等价性验证（真实 WSL PostgreSQL）
# ---------------------------------------------------------------------------

def test_calendar_batch_hydration_is_o1_and_matches_single_event_view(maize, monkeypatch):
    """30+ 混合状态事件下 calendar() SQL 为 O(1)，且输出与逐条 event_view() 100% 等价。"""
    _approved_for_test(monkeypatch)
    study_path = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    study_id = UUID(study_path.rsplit("/", 1)[-1])
    body = _application(maize, study_path)
    applied = maize.post(study_path + "/collection-application", headers=AUTH, json=body).raise_for_status().json()
    assert applied["settings_json"]["occurrence_count"] >= 20

    # 先提交前 3 条人工任务，制造“已提交 + 未提交 + 自动事件”的真实混合状态
    initial_page = maize.get(
        study_path + "/collection-calendar",
        headers=AUTH,
        params={"start_date": "2025-04-01", "end_date": "2025-05-01", "offset": 0, "limit": 100},
    ).raise_for_status().json()["items"]
    manual_with_task = [
        row for row in initial_page
        if row["kind"] == "manual" and row.get("task_id") and row["rule"]["use"] == "model"
    ]
    assert len(manual_with_task) >= 3
    for row in manual_with_task[:3]:
        _submit_model(maize, study_path, row).raise_for_status()

    loop = _study_loop_for(maize)
    engine = maize.app.state.design_service.store.engine
    owner = _owner_from_client(maize)

    with count_sql(engine) as batch_sql:
        batch_result = loop.calendar(owner, study_id, date(2025, 4, 1), date(2025, 5, 1), offset=0, limit=100)

    items = batch_result["items"]
    assert len(items) >= 20
    # 验证至少包含 completed 与 pending 混合状态
    statuses = {item["status"] for item in items}
    assert "completed" in statuses and "pending" in statuses

    # 核心 O(1) SQL 门禁：整页 20-100 条事件不含 set_config 的实际查询数必须 <= 8（优化前为 3*N ≈ 90+）
    data_queries = [sql for sql in batch_sql if "set_config" not in sql]
    assert len(data_queries) <= 8, f"Expected O(1) SQL <= 8, got {len(data_queries)}: {data_queries}"

    # 逐字段等价性验证：批量装配结果必须与单条 event_view() 100% 一致
    raw_rows = loop.store.calendar_events(owner, study_id, date(2025, 4, 1), date(2025, 5, 1), offset=0, limit=100)
    expected_items = [loop.event_view(owner, row) for row in raw_rows]
    assert items == expected_items


def test_collection_groups_form_detail_is_o1_sql_on_real_pg(grouped):
    """真实多成员表单详情单次扫描 + 批量水合，SQL 次数与同日成员数无关。"""
    client, prefix, cal_events = grouped
    assert len(cal_events) >= 2
    engine = client.app.state.design_service.store.engine

    with count_sql(engine) as form_sql:
        detail = client.get(prefix + "/collection-calendar/" + cal_events[0]["event_id"] + "/form").raise_for_status().json()

    assert len(detail["event_ids"]) == 2
    assert detail["collection_group_id"]
    data_queries = [sql for sql in form_sql if "set_config" not in sql]
    # 含会话/study/calendar/plan/tasks 批量水合，总计应严格控制在 O(1) 常量范围内
    assert len(data_queries) <= 10, f"Expected O(1) form_detail SQL <= 10, got {len(data_queries)}: {data_queries}"


# ---------------------------------------------------------------------------
# AC-3: 极端单连接池（pool_size=1, max_overflow=0）与动态容量并发派发
# ---------------------------------------------------------------------------

@pytest.mark.usefixtures("legacy_field_directory")
def test_next_dispatch_single_connection_pool_no_deadlock(runtime_clients):
    """pool_size=1, max_overflow=0 时 SourceStore 与 RuntimeStore 的 next_dispatch() 均零死锁。"""
    client, _ = runtime_clients
    db_url = os.environ["MODARCHITECT_TEST_DATABASE_URL"]
    acq_ids = enqueue_sources(client, 1)
    example = client.get(BASE + "/examples/multivariable").json()
    saved = client.post(
        BASE + "/plans",
        headers={**WRITE, "Idempotency-Key": str(uuid4())},
        json={"definition": example["definition"], "observations": example["observations"], "data_kind": "synthetic"},
    ).raise_for_status().json()
    run_resp = client.post(
        BASE + "/runs",
        headers={**WRITE, "Idempotency-Key": str(uuid4())},
        json={"design_id": saved["design_id"], "expected_revision": saved["revision"],
              "observations": example["observations"], "data_kind": "synthetic"},
    ).raise_for_status().json()
    run_id = run_resp["run_id"]

    tight_engine = create_engine(db_url, pool_size=1, max_overflow=0, pool_timeout=5)
    run_job = None
    try:
        tight_design_store = DesignStore(tight_engine)
        tight_source_store = SourceStore(tight_design_store)
        tight_runtime_store = RuntimeStore(tight_design_store)

        source_job = tight_source_store.next_dispatch()
        assert source_job is not None
        assert source_job["acquisition_id"] == acq_ids[0]

        run_job = tight_runtime_store.next_dispatch()
        assert run_job is not None
        assert run_job["run_id"] == run_id
    finally:
        tight_engine.dispose()
        for identity in acq_ids:
            client.post(BASE + "/input-acquisitions/" + identity + "/cancel", headers=WRITE)
        if run_job is not None:
            finish_run(client, run_job)


@pytest.mark.parametrize("raw,expected", [(None, 2), ("", 2), ("1", 1), ("3", 3), ("64", 64)])
def test_worker_capacity_env_valid_values(monkeypatch, raw, expected):
    """MODARCHITECT_WORKER_CAPACITY 缺省回退 2，合法正整数按配置生效。"""
    if raw is None:
        monkeypatch.delenv("MODARCHITECT_WORKER_CAPACITY", raising=False)
    else:
        monkeypatch.setenv("MODARCHITECT_WORKER_CAPACITY", raw)
    assert worker_capacity() == expected


@pytest.mark.parametrize("bad", ["0", "-1", "65", "abc", "1.5", "2e1"])
def test_worker_capacity_env_rejects_invalid_values(monkeypatch, bad):
    """MODARCHITECT_WORKER_CAPACITY 非法值显式拒绝，不静默越权扩容。"""
    monkeypatch.setenv("MODARCHITECT_WORKER_CAPACITY", bad)
    with pytest.raises(ValueError, match="MODARCHITECT_WORKER_CAPACITY"):
        worker_capacity()


@pytest.mark.usefixtures("legacy_field_directory")
def test_worker_capacity_env_enforced_under_concurrent_dispatch(runtime_clients, monkeypatch):
    """将 MODARCHITECT_WORKER_CAPACITY 设为 3 时，并发领取严格认领 3 条且无重复。"""
    client, _ = runtime_clients
    monkeypatch.setenv("MODARCHITECT_WORKER_CAPACITY", "3")
    acq_ids = enqueue_sources(client, 4)
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            jobs = list(pool.map(
                lambda _: client.post(SOURCE_INTERNAL + "/dispatch/next", headers=WORKER).json()["job"],
                range(6),
            ))
        claimed = [job["acquisition_id"] for job in jobs if job]
        assert len(claimed) == len(set(claimed)) == 3
        [remaining] = set(acq_ids) - set(claimed)
        assert client.get(BASE + "/input-acquisitions/" + remaining).json()["status"] == "queued"
    finally:
        for identity in acq_ids:
            client.post(BASE + "/input-acquisitions/" + identity + "/cancel", headers=WRITE)


# ---------------------------------------------------------------------------
# AC-4: SQL 下推过滤、游标分页与跨年/闰日窗口边界（真实 WSL PostgreSQL）
# ---------------------------------------------------------------------------

def test_sql_pushdown_due_automatic_and_pending_manual_events(maize, monkeypatch):
    """due_automatic_events 与 pending_manual_events 在 SQL 层精准下推并支持分批游标。"""
    _approved_for_test(monkeypatch)
    study_path = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    study_id = UUID(study_path.rsplit("/", 1)[-1])
    body = _application(maize, study_path)
    maize.post(study_path + "/collection-application", headers=AUTH, json=body).raise_for_status()

    loop = _study_loop_for(maize)
    owner = _owner_from_client(maize)
    cutoff = datetime(2025, 6, 1, 12, 0, tzinfo=timezone.utc)

    # 造入 60 条到期未投递自动事件 + 5 条未来自动事件 + 2 条 superseded 自动事件
    auto_spec = {"rule": {"rule_code": "auto_weather_test", "use": "model"}, "request": {"field_ref": "F1"}}
    due_ids = []
    future_ids = []
    superseded_ids = []
    with maize.app.state.design_service.store.transaction(owner) as tx:
        rows_to_insert = []
        for idx in range(60):
            eid = new_uuid7()
            due_ids.append(eid)
            day = date(2025, 4, 1) + timedelta(days=idx % 28)
            rows_to_insert.append({
                "event_id": eid,
                "study_id": study_id,
                "identity_sha256": identity_sha256(["auto-due", str(study_id), idx]),
                "kind": "automatic",
                "business_date": day,
                "scheduled_at": datetime(2025, 5, 1, 8, 0, tzinfo=timezone.utc) + timedelta(minutes=idx),
                "spec": auto_spec,
                "status": "planned",
            })
        for idx in range(5):
            eid = new_uuid7()
            future_ids.append(eid)
            rows_to_insert.append({
                "event_id": eid,
                "study_id": study_id,
                "identity_sha256": identity_sha256(["auto-future", str(study_id), idx]),
                "kind": "automatic",
                "business_date": date(2025, 7, 1),
                "scheduled_at": datetime(2025, 7, 1, 8, 0, tzinfo=timezone.utc) + timedelta(minutes=idx),
                "spec": auto_spec,
                "status": "planned",
            })
        tx.connection.execute(insert(calendar_events_table), rows_to_insert)
        superseded_rows = []
        for idx in range(2):
            eid = new_uuid7()
            superseded_ids.append(eid)
            superseded_rows.append({
                "event_id": eid,
                "study_id": study_id,
                "identity_sha256": identity_sha256(["auto-superseded", str(study_id), idx]),
                "kind": "automatic",
                "business_date": date(2025, 4, 2),
                "scheduled_at": datetime(2025, 4, 2, 8, 0, tzinfo=timezone.utc) + timedelta(minutes=idx),
                "spec": auto_spec,
                "status": "superseded",
                "superseded_by": due_ids[0],
            })
        tx.connection.execute(insert(calendar_events_table), superseded_rows)

    # 第一批 limit=51 严格命中前 51 条到期未投递自动事件，绝不混入 future 或 superseded
    batch1 = loop.store.due_automatic_events(owner, study_id, date(2025, 4, 1), date(2025, 7, 31), cutoff, limit=51)
    assert len(batch1) == 51
    batch1_ids = {row["event_id"] for row in batch1}
    assert batch1_ids.isdisjoint(set(future_ids))
    assert batch1_ids.isdisjoint(set(superseded_ids))
    assert batch1_ids <= set(due_ids)

    # 标记前 50 条为 superseded（指向剩余未消费事件）后，第二批精确返回剩余 10 条
    with maize.app.state.design_service.store.transaction(owner) as tx:
        tx.connection.execute(
            update(calendar_events_table)
            .where(calendar_events_table.c.event_id.in_(due_ids[:50]))
            .values(status="superseded", superseded_by=due_ids[50])
        )
    batch2 = loop.store.due_automatic_events(owner, study_id, date(2025, 4, 1), date(2025, 7, 31), cutoff, limit=51)
    assert len(batch2) == 10
    assert {row["event_id"] for row in batch2} == set(due_ids[50:])

    # 验证 pending_manual_events SQL 跳过已下达 task_id IS NOT NULL 与 not_applicable，且游标分页不重不漏
    manual_pending_ids = []
    manual_na_id = new_uuid7()
    manual_spec = {"rule": {"rule_code": "manual_test", "use": "model"}, "request": {"field_ref": "F1"}}
    with maize.app.state.design_service.store.transaction(owner) as tx:
        extra_manual = []
        for idx in range(7):
            eid = new_uuid7()
            manual_pending_ids.append(eid)
            extra_manual.append({
                "event_id": eid,
                "study_id": study_id,
                "identity_sha256": identity_sha256(["manual-pending", str(study_id), idx]),
                "kind": "manual",
                "business_date": date(2025, 5, 2) + timedelta(days=idx // 2),
                "scheduled_at": datetime(2025, 5, 2, 9, 0, tzinfo=timezone.utc) + timedelta(days=idx // 2),
                "spec": manual_spec,
                "status": "planned",
            })
        tx.connection.execute(insert(calendar_events_table), extra_manual)
        tx.connection.execute(insert(calendar_events_table), [{
            "event_id": manual_na_id,
            "study_id": study_id,
            "identity_sha256": identity_sha256(["manual-na", str(study_id)]),
            "kind": "manual",
            "business_date": date(2025, 5, 2),
            "scheduled_at": datetime(2025, 5, 2, 9, 0, tzinfo=timezone.utc),
            "spec": manual_spec,
            "stage_json": {"code": "excluded_stage"},
            "status": "not_applicable",
        }])

    collected = []
    after = None
    while True:
        page = loop.store.pending_manual_events(owner, study_id, date(2025, 4, 1), date(2025, 7, 31), after=after, limit=3)
        if not page:
            break
        collected.extend(page)
        after = (page[-1]["business_date"], page[-1]["event_id"])
    collected_ids = [row["event_id"] for row in collected]
    assert len(collected_ids) == len(set(collected_ids))
    assert manual_na_id not in collected_ids
    assert set(manual_pending_ids) <= set(collected_ids)
    assert all(row["task_id"] is None and row["status"] != "not_applicable" for row in collected)


def test_calendar_cross_year_and_leap_day_windows(maize, monkeypatch):
    """跨年（12-31 -> 01-02）与闰日（02-28 -> 03-01）完成窗口查询精准命中重叠事件。"""
    _approved_for_test(monkeypatch)
    study_path = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    study_id = UUID(study_path.rsplit("/", 1)[-1])
    body = _application(maize, study_path)
    maize.post(study_path + "/collection-application", headers=AUTH, json=body).raise_for_status()

    loop = _study_loop_for(maize)
    owner = _owner_from_client(maize)
    cross_year_id = new_uuid7()
    leap_day_id = new_uuid7()
    with maize.app.state.design_service.store.transaction(owner) as tx:
        tx.connection.execute(insert(calendar_events_table), [
            {
                "event_id": cross_year_id,
                "study_id": study_id,
                "identity_sha256": identity_sha256(["cross-year", str(study_id)]),
                "kind": "manual",
                "business_date": date(2025, 12, 31),
                "scheduled_at": datetime(2025, 12, 31, 1, 0, tzinfo=timezone.utc),
                "spec": {"rule": {"rule_code": "r_cy"}, "request": {},
                         "collection_window": {"start_date": "2025-12-31", "end_date": "2026-01-02"}},
                "status": "planned",
            },
            {
                "event_id": leap_day_id,
                "study_id": study_id,
                "identity_sha256": identity_sha256(["leap-day", str(study_id)]),
                "kind": "manual",
                "business_date": date(2024, 2, 28),
                "scheduled_at": datetime(2024, 2, 28, 1, 0, tzinfo=timezone.utc),
                "spec": {"rule": {"rule_code": "r_leap"}, "request": {},
                         "collection_window": {"start_date": "2024-02-28", "end_date": "2024-03-01"}},
                "status": "planned",
            },
        ])

    jan_events = loop.store.calendar_events(owner, study_id, date(2026, 1, 1), date(2026, 1, 5))
    assert cross_year_id in {row["event_id"] for row in jan_events}

    leap_events = loop.store.calendar_events(owner, study_id, date(2024, 2, 29), date(2024, 3, 2))
    assert leap_day_id in {row["event_id"] for row in leap_events}


# ---------------------------------------------------------------------------
# AC-5: start_training() 终态短路验证
# ---------------------------------------------------------------------------

def test_start_training_short_circuits_when_model_already_saved():
    """已有 model_id 且终态为 succeeded 时短路返回，零重复 save_model；缺 model_id 时补救保存。"""
    study_id, run_id, model_id = new_uuid7(), new_uuid7(), new_uuid7()
    owner = _test_principal()
    calls = {"read_run": 0, "save_model": 0, "training_write": 0}

    def make_loop(existing_model_id):
        row = {
            "study_id": study_id,
            "status": "active",
            "settings_json": {"auto_train": True},
            "dataset_id": new_uuid7(),
            "run_id": run_id,
            "model_id": existing_model_id,
            "training_json": {"status": "succeeded"},
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        def read_run(_owner, _sid, _rid):
            calls["read_run"] += 1
            return {"run_id": _rid, "status": "succeeded", "error": None}

        def save_model(_owner, _sid, _rid, _name):
            calls["save_model"] += 1
            return {"model_id": model_id}

        def update_training(_owner, _sid, evidence, run_id=None, model_id=None, dataset_id=None):
            calls["training_write"] += 1
            row["training_json"] = evidence
            if model_id is not None:
                row["model_id"] = model_id
            return row

        fake_store = SimpleNamespace(read=lambda _o, _s: dict(row), training=update_training)
        fake_scopes = SimpleNamespace(read=lambda _o, _s: None)
        fake_studies = SimpleNamespace(read_run=read_run, save_model=save_model)
        loop_obj = StudyCollectionLoop.__new__(StudyCollectionLoop)
        loop_obj.store = fake_store
        loop_obj.studies = fake_studies
        loop_obj.manual = None
        loop_obj.scopes = fake_scopes
        return loop_obj

    # 场景 1：已有 model_id 且 status == succeeded -> 完全短路
    loop_done = make_loop(model_id)
    view1 = loop_done.start_training(owner, study_id)
    assert view1["model_id"] == model_id
    assert calls == {"read_run": 0, "save_model": 0, "training_write": 0}

    # 场景 2：run 已 succeeded 但 model_id 为 None -> 补救调用 save_model 并落库
    loop_recover = make_loop(None)
    view2 = loop_recover.start_training(owner, study_id)
    assert view2["model_id"] == model_id
    assert calls == {"read_run": 1, "save_model": 1, "training_write": 1}


# ---------------------------------------------------------------------------
# AC-6: 架构静态门禁（0 循环依赖 SCC + 契约层/持久化层依赖边界）
# ---------------------------------------------------------------------------

def test_architecture_has_zero_circular_dependencies_and_clean_layers():
    """AST 静态扫描全部 modarchitect 模块，强制 0 循环依赖且契约层纯净。"""
    pkg_root = REPO_ROOT / "modarchitect"

    def module_name(path: Path) -> str:
        rel = path.relative_to(REPO_ROOT).with_suffix("")
        parts = list(rel.parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(parts)

    modules = {module_name(p): p for p in sorted(pkg_root.rglob("*.py"))}
    graph: dict[str, set[str]] = {m: set() for m in modules}
    contracts_violations: list[tuple[str, str]] = []
    persistence_forbidden_targets = {
        "modarchitect.input_sources.service",
        "modarchitect.runtime.dispatch_capacity",
        "modarchitect.runtime.service",
        "modarchitect.runtime.executor",
    }
    persistence_violations: list[tuple[str, str]] = []

    for mod, path in modules.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        pkg = mod.rsplit(".", 1)[0] if path.name != "__init__.py" else mod
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in modules and alias.name != mod:
                        graph[mod].add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    parts = pkg.split(".")
                    base = parts[:len(parts) - (node.level - 1)]
                    if node.module:
                        base.extend(node.module.split("."))
                    target = ".".join(base)
                else:
                    target = node.module or ""
                if target in modules and target != mod:
                    graph[mod].add(target)
                for alias in node.names:
                    sub = f"{target}.{alias.name}" if target else alias.name
                    if sub in modules and sub != mod:
                        graph[mod].add(sub)
        if mod.startswith("modarchitect.contracts."):
            for dep in graph[mod]:
                if not dep.startswith("modarchitect.contracts"):
                    contracts_violations.append((mod, dep))
        if mod.startswith("modarchitect.persistence.") and ".migrations." not in mod:
            for dep in graph[mod]:
                if dep in persistence_forbidden_targets:
                    persistence_violations.append((mod, dep))

    # Tarjan SCC 检测
    index = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    def strongconnect(v: str) -> None:
        nonlocal index
        indices[v] = lowlink[v] = index
        index += 1
        stack.append(v)
        on_stack.add(v)
        for w in graph[v]:
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                sccs.append(sorted(comp))

    for mod in sorted(modules):
        if mod not in indices:
            strongconnect(mod)

    assert sccs == [], f"Circular dependency SCCs detected: {sccs}"
    assert contracts_violations == [], f"Contracts reverse imports detected: {contracts_violations}"
    assert persistence_violations == [], f"Forbidden persistence reverse imports detected: {persistence_violations}"
