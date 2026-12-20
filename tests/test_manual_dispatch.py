# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 22:40
# @Author  : Codex
# @File    : test_manual_dispatch.py
"""真PG验收快速实施回执、手工派发恢复及批量物化的性能和隔离。"""

from copy import deepcopy
from datetime import date
import json
import os
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event

from batch_shared_fixtures import BASE, HEADERS, SCOPE, binding, post, publish
from test_cross_frequency_alignment import (
    tomato_client as tomato_client, mlgrowth_stub_url as mlgrowth_stub_url, _tomato_plan,
)

from test_research_runtime import WORKER
from batch_shared_fixtures import research_client as research_client
from manual_dispatch_fixtures import service_owner


@pytest.fixture(autouse=True)
def worker_environment(monkeypatch):
    """显式配置本地执行凭据，测试不依赖线上环境变量。"""
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])


@pytest.fixture(autouse=True)
def isolate_previous_manual_signals():
    """暂缓其他用例遗留信号并原值恢复，防退避到期干扰本例并发领取次序。"""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import create_engine, select, update
    from sqlalchemy.engine import make_url
    from modarchitect.persistence.collection_tables import execution_index

    address = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not address:
        yield
        return
    url = make_url(address)
    assert url.host == "127.0.0.1" and url.port in (15457, 15482) and url.database.startswith("modarchitect_batch_shared_test_dispatch_")
    engine = create_engine(address, hide_parameters=True)
    barrier = datetime.now(timezone.utc) + timedelta(days=1)
    with engine.begin() as connection:
        saved = connection.execute(select(execution_index.c.study_id, execution_index.c.manual_dispatch_after)
            .where(execution_index.c.manual_dispatch_after.is_not(None))).all()
        if saved:
            connection.execute(update(execution_index).where(execution_index.c.study_id.in_([row[0] for row in saved]))
                .values(manual_dispatch_after=barrier))
    engine.dispose()
    try:
        yield
    finally:
        with engine.begin() as connection:
            for study_id, due in saved:
                connection.execute(update(execution_index).where(execution_index.c.study_id == study_id,
                    execution_index.c.manual_dispatch_after == barrier).values(manual_dispatch_after=due))
        engine.dispose()


def drain_manual(client):
    """显式模拟独立dispatcher完成持久队列；GET本身始终不驱动物化。"""
    for _ in range(2000):
        response = client.post("/internal/v1/collection-calendar/manual-dispatch", headers=WORKER).raise_for_status().json()
        if not response.get("study_id"):
            return
        assert response.get("status") != "failed", response
    raise AssertionError("Manual dispatcher did not reach idle")


def batch_415(client):
    """模拟同一番茄方案两地块3/2点，7/3天频率共249/166项，不代替农业效果验证。"""
    plan = _tomato_plan(client)
    plan["observation_windows"][0]["end_month_day"] = "10-20"
    saved, version = publish(client, plan)
    entries = []
    for number, size in enumerate((3, 2)):
        study = binding(saved, version, site=1000000 + uuid4().int % 1000000)
        study.update(crop_variety_no="sim-tomato", harvest_date="2025-10-20")
        original = study["sampling_points"][0]
        study["sampling_points"] = []
        for index in range(size):
            point = deepcopy(original)
            point["point_ref"] = "P0" + str(index + 1)
            point["geometry"]["coordinates"][0] += index * 0.0005
            study["sampling_points"].append(point)
        points = [point["point_ref"] for point in study["sampling_points"]]
        for location in study["collection_locations"]:
            location.update(point_refs=points, collectors=[{"point_ref": point, "collector_ref": "C1"} for point in points])
        required = post(client, "/studies/collection-requirements", study).raise_for_status().json()
        rows = [{"rule_code": rule["rule_code"], "field_ref": required["objects"][0]["object"]["field_ref"],
                 "variety_no": "sim-tomato", "point_ref": point, "collector_ref": "C1",
                 **({"sample_refs": [point + "-PLANT01"]} if rule["unit_kind"] == "plant" else {})}
                for rule in required["manual_rules"] for point in points]
        study.pop("design_id")
        study.pop("design_version_id")
        entries.append({"client_item_id": str(number), "study": study,
                        "dataset_role": "train" if number == 0 else "independent_test",
                        "collection": {"bindings": rows, "auto_train": False}})
    return {"design_id": saved["design_id"], "design_version_id": version["design_version_id"], "entries": entries}


@pytest.mark.parametrize("iteration", range(5))
def test_profile_415_batch(tomato_client, monkeypatch, iteration):
    """记录真实415项全链各阶段SQL/耗时，供优化前后复跑对比。"""
    from modarchitect.batch_implementation import BatchImplementations
    from modarchitect.persistence.study_loop_store import StudyLoopStore
    from modarchitect.study_loop import StudyCollectionLoop

    client = tomato_client
    drain_manual(client)
    payload = batch_415(client)
    preview = post(client, "/study-batches/collection-preview", payload).raise_for_status().json()
    assert preview["total"] == 415, preview["total"]
    statements, timings = [], []

    def count(connection, cursor, statement, parameters, context, executemany):
        """只计SQL，不保存绑定业务值或凭据。"""
        statements.append(statement.split()[0])

    def instrument(cls, name):
        """同一真实路径分段计时；不替换业务校验和数据库。"""
        original = getattr(cls, name)

        def measured(self, *args, **kwargs):
            """测量原函数完整调用。"""
            start, sql = perf_counter(), len(statements)
            try:
                return original(self, *args, **kwargs)
            finally:
                timings.append({"phase": name, "seconds": round(perf_counter() - start, 4), "sql": len(statements) - sql})

        monkeypatch.setattr(cls, name, measured)

    for cls, name in ((BatchImplementations, "_prepare"), (StudyLoopStore, "activate"), (StudyCollectionLoop, "materialize")):
        instrument(cls, name)
    engine = client.app.state.research_runtime.designs.store.engine
    event.listen(engine, "before_cursor_execute", count)
    start = perf_counter()
    try:
        receipt = post(client, "/study-batches", {**payload, "preview_sha256": preview["preview_sha256"]}).raise_for_status().json()
    finally:
        event.remove(engine, "before_cursor_execute", count)
    result = {"iteration": iteration, "confirm_seconds": round(perf_counter() - start, 4), "confirm_sql": len(statements), "phases": timings}
    print("MANUAL_DISPATCH_PROFILE", json.dumps(result))
    assert len(receipt["entries"]) == 2
    statements.clear()
    event.listen(engine, "before_cursor_execute", count)
    start = perf_counter()
    try:
        from modarchitect.study_loop_routes import collection_loop
        from modarchitect.studies import ResearchStudies
        from modarchitect.persistence.base import internal_principal

        service = collection_loop(ResearchStudies(client.app.state.research_runtime))
        owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
        assert service.materialize(owner, UUID(receipt["entries"][0]["study_id"]), limit=20) == 20
        drain_manual(client)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    print("MANUAL_BACKGROUND_PROFILE", json.dumps({"seconds": round(perf_counter() - start, 4), "sql": len(statements)}))
    result = client.get(BASE + "/study-batches/" + receipt["batch_id"], headers=HEADERS, params=SCOPE).raise_for_status().json()
    assert [row["dispatch"]["issued_count"] for row in result["entries"]] == [249, 166]
    assert all(row["dispatch"]["status"] == "completed" for row in result["entries"])


def test_confirm_returns_before_materialization_and_get_is_readonly(tomato_client):
    """POST仅保存计划，GET返回准确待下发数且不隐式物化。"""
    client = tomato_client
    payload = batch_415(client)
    preview = post(client, "/study-batches/collection-preview", payload).raise_for_status().json()
    receipt = post(client, "/study-batches", {**payload, "preview_sha256": preview["preview_sha256"]}).raise_for_status().json()
    for _ in range(2):
        data = client.get(BASE + "/study-batches/" + receipt["batch_id"], headers=HEADERS, params=SCOPE).raise_for_status().json()
        assert data["receipt"] == receipt
        for entry, total in zip(data["entries"], (249, 166)):
            expected = {"status": "pending", "total_manual_events": total, "issued_count": 0,
                        "pending_executable_count": total, "awaiting_stage_count": 0,
                        "terminal_excluded_count": 0, "last_error": None}
            assert entry["dispatch"] == expected
            single = client.get(BASE + "/studies/" + entry["study_id"] + "/collection-application", headers=HEADERS, params=SCOPE).raise_for_status().json()
            assert single["dispatch"] == expected
            assert client.get(BASE + "/studies/" + entry["study_id"] + "/collection-application", headers=HEADERS,
                params={**SCOPE, "company_id": 2}).status_code == 404


def small_batch(client, *, count=2):
    """建立48项的两地块真库批次，不等待任务生成。"""
    from batch_shared_fixtures import application_payload

    saved, version = publish(client)
    entries = []
    site = 1000 + uuid4().int % 1000000
    for number in range(count):
        item = application_payload(client, binding(saved, version, site=site + number))
        item["study"].pop("design_id")
        item["study"].pop("design_version_id")
        entries.append({"client_item_id": str(number), **item})
    payload = {"design_id": saved["design_id"], "design_version_id": version["design_version_id"], "entries": entries}
    preview = post(client, "/study-batches/collection-preview", payload).raise_for_status().json()
    body = {**payload, "preview_sha256": preview["preview_sha256"]}
    key = str(uuid4())
    receipt = post(client, "/study-batches", body, key=key).raise_for_status().json()
    return receipt, body, key


def test_restart_replay_and_interrupted_task_link_reuses_original(research_client):
    """提交后重建服务、旧task已创建而未link均可恢复，且原键回执不变。"""
    from modarchitect.collection_task_contracts import CollectionTaskRequest
    from modarchitect.persistence.collection_tables import tasks
    from sqlalchemy import func, select

    client = research_client
    receipt, body, key = small_batch(client)
    service, owner, study_id = service_owner(client, receipt["entries"][0]["study_id"])
    rows = service.store.pending_manual_events(owner, study_id, date(2025, 4, 1), date(2025, 4, 12))
    task = service.manual.issue(owner, study_id, CollectionTaskRequest.model_validate(rows[0]["spec"]["request"]))
    assert service.store.event(owner, study_id, rows[0]["event_id"])["task_id"] is None
    assert post(client, "/study-batches", body, key=key).json() == receipt
    restarted, owner, study_id = service_owner(client, study_id)
    assert restarted.materialize(owner, study_id, limit=20) == 20
    assert restarted.store.event(owner, study_id, rows[0]["event_id"])["task_id"] == task["task_id"]
    assert restarted.materialize(owner, study_id) == 4
    with restarted.store.store.transaction(owner) as tx:
        assert tx.connection.scalar(select(func.count()).select_from(tasks).where(tasks.c.study_id == study_id)) == 24


def test_concurrent_claims_and_late_ack_do_not_clear_new_lease(research_client):
    """真库两个领取者互不重复，过期租期恢复后拒绝旧ACK清理。"""
    from concurrent.futures import ThreadPoolExecutor
    from modarchitect.persistence.collection_tables import execution_index
    from sqlalchemy import select

    client = research_client
    drain_manual(client)
    receipt, _, _ = small_batch(client)
    service, _, _ = service_owner(client, receipt["entries"][0]["study_id"])
    queue = service.store.manual_dispatch
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda _: queue.claim(), range(2)))
    assert len({row[1] for row in claims}) == 2
    owner, study_id, lease = claims[0]
    queue.finish(owner, study_id, lease, more=True)
    renewed = queue.claim()
    assert renewed[1] == study_id and renewed[2] != lease
    queue.finish(owner, study_id, lease)
    with queue.store.engine.connect() as connection:
        assert connection.execute(select(execution_index.c.manual_dispatch_after).where(
            execution_index.c.study_id == study_id)).scalar_one() == renewed[2]
    for entry in (renewed, claims[1]):
        queue.finish(*entry, more=True)


def test_batch_materialization_sql_is_constant_and_progress_is_one_aggregate(research_client):
    """10/14项物化SQL不随N线性增加，批次进度不触发写入。"""
    from test_shared_readiness_performance import sql_statements

    client = research_client
    receipt, _, _ = small_batch(client)
    service, owner, study_id = service_owner(client, receipt["entries"][0]["study_id"])
    engine = service.store.store.engine
    totals = []
    for size in (10, 14):
        with sql_statements(engine) as statements:
            assert service.materialize(owner, study_id, limit=size) == size
        totals.append(len(statements))
    assert totals[0] == totals[1] and max(totals) <= 30, totals
    with sql_statements(engine) as statements:
        progress = service.store.manual_dispatch.progress(owner, [UUID(row["study_id"]) for row in receipt["entries"]])
    assert len(statements) == 2 and all(sql.lstrip().startswith("SELECT") for sql in statements)
    assert progress[study_id]["issued_count"] == 24
    print("MANUAL_BATCH_SQL", totals, "PROGRESS_SQL", len(statements))


def test_permission_failure_is_sanitized_backoff_and_other_study_advances(research_client, monkeypatch):
    """外部授权失效不下单，错误不回传敏感原文，其他研究仍能领取。"""
    client = research_client
    drain_manual(client)
    receipt, _, _ = small_batch(client)
    service, owner, study_id = service_owner(client, receipt["entries"][0]["study_id"])
    with monkeypatch.context() as scoped:
        scoped.setattr(service.studies, "applied", lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("private upstream credential")))
        failed = service.dispatch_manual()
    assert failed["status"] == "failed"
    rejected = UUID(failed["study_id"])
    state = service.store.manual_dispatch.progress(owner, [rejected])[rejected]
    assert state["status"] == "failed" and "credential" not in json.dumps(state)
    assert state["last_error"]["code"] == "manual_dispatch_unavailable"
    assert service.dispatch_manual()["advanced"] is True


def test_stage_wakeup_during_a_lease_survives_late_completion(research_client):
    """模拟阶段确认在旧扫描结束前唤醒，旧完成回执不能丢弃新工作。"""
    from modarchitect.persistence.collection_tables import execution_index
    from sqlalchemy import select

    client = research_client
    drain_manual(client)
    receipt, _, _ = small_batch(client)
    service, _, _ = service_owner(client, receipt["entries"][0]["study_id"])
    queue = service.store.manual_dispatch
    owner, study_id, lease = queue.claim()
    with queue.store.transaction(owner) as tx:
        tx.lock_design(service.store.read(owner, study_id)["design_id"])
        queue.request_in(tx, study_id, wake=True)
    queue.finish(owner, study_id, lease)
    with queue.store.engine.connect() as connection:
        assert connection.execute(select(execution_index.c.manual_dispatch_after).where(
            execution_index.c.study_id == study_id)).scalar_one() is not None


@pytest.mark.parametrize("source", ["", "unavailable-source-workflow"])
@pytest.mark.parametrize("refresh", [False, True])
def test_dispatcher_runs_manual_without_source_workflow_or_environment(monkeypatch, source, refresh):
    """来源缺失或故障时仍派发人工任务，开启摘要也不能绕过海豚另启构表轮询。"""
    from types import SimpleNamespace
    from unittest.mock import Mock
    from contextlib import contextmanager
    import httpx
    from modarchitect.runtime import scheduler as module

    scheduler = SimpleNamespace(source_workflow=source, prepare_source_environment=Mock(side_effect=ValueError("Unavailable")),
                                submit=Mock(), close=Mock())
    monkeypatch.setattr(module, "DolphinScheduler", lambda: scheduler)
    monkeypatch.setenv("MODARCHITECT_INTERNAL_API", "https://internal.invalid")
    monkeypatch.delenv("MODARCHITECT_DS_DAILY_WORKFLOW", raising=False)
    monkeypatch.setenv("MODARCHITECT_READINESS_REFRESH", "1" if refresh else "0")
    calls = []

    @contextmanager
    def independent(base_url, headers, *, queue="manual", timeout=5):
        """检查主循环在来源分支外启动独立轮询，实际轮询另有真实线程用例。"""
        calls.append(queue)
        yield

    monkeypatch.setattr(module, "manual_dispatcher", independent)

    def response(request):
        """只替换内部HTTP边界，检查真实循环分支及次序。"""
        calls.append(request.url.path)
        raise KeyboardInterrupt

    client = httpx.Client(base_url="https://internal.invalid", transport=httpx.MockTransport(response))
    monkeypatch.setattr(module.httpx, "Client", lambda **kwargs: client)
    with pytest.raises(KeyboardInterrupt):
        module.main()
    assert calls[:-1] == ["manual"]
    assert calls[-1].startswith("/internal/v1/research")
    assert scheduler.prepare_source_environment.call_count == bool(source)
    scheduler.close.assert_called_once()


@pytest.mark.parametrize("queue", ["manual", "overview"])
def test_manual_poller_advances_while_main_thread_is_waiting(monkeypatch, queue):
    """主线程等待期间真实轮询线程仍连续完成三轮，连接和线程随上下文释放。"""
    from threading import Event, enumerate as threads
    import httpx
    from modarchitect.runtime import manual_dispatch as module

    ready = Event()
    calls = []
    original = httpx.Client

    def response(request):
        """只替换HTTP传输，真实线程/独立客户端/循环及停止机制不替换。"""
        calls.append(request.url.path)
        if len(calls) >= 3:
            ready.set()
        return httpx.Response(200, json={"advanced": len(calls) < 3})

    monkeypatch.setattr(module.httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(response), **kwargs))
    with module.manual_dispatcher("https://internal.invalid", WORKER, queue=queue):
        assert ready.wait(2), "Manual polling was blocked by the waiting main thread"
    assert calls == ["/internal/v1/collection-calendar/%s-dispatch" % queue] * 3
    assert not any(thread.name == "%s-collection-dispatch" % queue for thread in threads())


@pytest.mark.parametrize("count", [1, 100])
def test_single_and_maximum_batch_eventual_delivery(research_client, count):
    """单条及合同上限100地块均可恢复下发；每地块独立且总量准确。"""
    client = research_client
    drain_manual(client)
    start = perf_counter()
    receipt, _, _ = small_batch(client, count=count)
    confirm = perf_counter() - start
    start = perf_counter()
    drain_manual(client)
    elapsed = perf_counter() - start
    response = client.get(BASE + "/study-batches/" + receipt["batch_id"], headers=HEADERS, params=SCOPE).raise_for_status().json()
    assert len(response["entries"]) == count
    assert all(row["dispatch"]["issued_count"] == 24 and row["dispatch"]["status"] == "completed" for row in response["entries"])
    print("MANUAL_BATCH_BOUND", {"fields": count, "tasks": count * 24, "setup_preview_confirm_seconds": round(confirm, 4), "background_seconds": round(elapsed, 4)})


def test_inactive_study_is_not_executed(research_client):
    """实施停用后不派发任务，其信号被消费而不反复占队。"""
    from modarchitect.persistence.collection_tables import applications
    from sqlalchemy import update

    client = research_client
    drain_manual(client)
    receipt, _, _ = small_batch(client)
    service, owner, study_id = service_owner(client, receipt["entries"][0]["study_id"])
    with service.store.store.transaction(owner) as tx:
        tx.connection.execute(update(applications).where(applications.c.study_id == study_id).values(status="paused"))
    response = service.dispatch_manual()
    assert response["study_id"] == str(study_id) and response["status"] == "inactive"
    progress = service.store.manual_dispatch.progress(owner, [study_id])[study_id]
    assert progress["status"] == "failed" and progress["issued_count"] == 0


def test_expired_lease_recovers_after_process_disappears(research_client, monkeypatch):
    """领取后未回执模拟进程退出，推进时钟后新服务可重领且旧ACK失效。"""
    from datetime import timedelta
    from modarchitect.persistence import manual_dispatch_store as module
    from modarchitect.persistence.collection_tables import execution_index
    from sqlalchemy import select

    client = research_client
    drain_manual(client)
    receipt, _, _ = small_batch(client, count=1)
    service, _, _ = service_owner(client, receipt["entries"][0]["study_id"])
    queue = service.store.manual_dispatch
    owner, study_id, lease = queue.claim()
    with monkeypatch.context() as clock:
        clock.setattr(module, "now", lambda: lease + timedelta(seconds=1))
        recovered = queue.claim()
    assert recovered[1] == study_id and recovered[2] > lease
    queue.finish(owner, study_id, lease)
    with queue.store.engine.connect() as connection:
        assert connection.execute(select(execution_index.c.manual_dispatch_after).where(
            execution_index.c.study_id == study_id)).scalar_one() == recovered[2]
    queue.finish(*recovered, more=True)


def test_pending_stage_page_does_not_hide_later_executable_events():
    """前20项等阶段时仍用游标继续扫描，不能提前结束并丢弃后续可执行项。"""
    from types import SimpleNamespace
    from unittest.mock import Mock
    from modarchitect.persistence.study_loop_store import StudyLoopStore
    from modarchitect.study_loop import StudyCollectionLoop

    service = object.__new__(StudyCollectionLoop)
    service.store = object.__new__(StudyLoopStore)
    stage = {"template_sha256": "a" * 64, "stage_codes": ["leaf_development"]}
    waiting = [{"event_id": uuid4(), "business_date": date(2025, 4, 1), "stage_json": None,
                "status": "awaiting_stage", "spec": {"rule": {"growth_stages": stage}}} for _ in range(20)]
    ready = [{"event_id": uuid4(), "business_date": date(2025, 4, 2), "stage_json": None,
              "status": "planned", "spec": {"rule": {}}}]
    service.store.pending_manual_events = Mock(side_effect=[waiting, ready])
    service.studies = SimpleNamespace(applied=Mock(return_value=({"context_json": {},
        "observation_start": date(2025, 4, 1), "observation_end": date(2025, 4, 12)}, {})))
    service.manual = SimpleNamespace(issue_events=Mock())
    assert service.materialize(object(), uuid4(), limit=20) == 1
    assert service.store.pending_manual_events.call_count == 2
    assert all(call.kwargs["limit"] == 20 for call in service.store.pending_manual_events.call_args_list)
    assert service.manual.issue_events.call_args.args[2] == ready


def test_lost_response_after_commit_recovers_original_receipt(research_client, monkeypatch):
    """真实提交后在返回HTTP前注入中断，原请求键恢复回执与完整持久下发信号。"""
    from modarchitect.batch_implementation import BatchImplementations

    client = research_client
    original = BatchImplementations.confirm
    captured = {}

    def lose_response(self, owner, body, key):
        """事务已经提交后模拟请求进程失去响应，绝不把它伪装成数据库回滚。"""
        receipt = original(self, owner, body, key)
        captured.update(receipt=receipt, body=body.model_dump(mode="json"), key=key)
        raise RuntimeError("Simulated response loss after committed implementation")

    with monkeypatch.context() as scoped:
        scoped.setattr(BatchImplementations, "confirm", lose_response)
        with pytest.raises(RuntimeError, match="Simulated response loss"):
            small_batch(client)
    replay = post(client, "/study-batches", captured["body"], key=captured["key"])
    assert replay.status_code == 201 and replay.json() == captured["receipt"]
    read = client.get(BASE + "/study-batches/" + replay.json()["batch_id"], headers=HEADERS, params=SCOPE).raise_for_status().json()
    assert len(read["entries"]) == 2
    assert all(row["dispatch"]["pending_executable_count"] == 24 and row["dispatch"]["issued_count"] == 0 for row in read["entries"])


def test_failed_claim_does_not_delay_other_manual_work():
    """失败研究已退避后立即查下一研究，只有真正空队列才执行空载等待。"""
    from unittest.mock import Mock
    import httpx
    from modarchitect.runtime.manual_dispatch import poll_manual

    stop = Mock()
    stop.is_set.side_effect = [False, False, False, True]
    request = httpx.Request("POST", "https://internal.invalid/manual-dispatch")
    client = Mock()
    client.post.side_effect = [httpx.Response(200, request=request, json=body) for body in (
        {"advanced": False, "study_id": str(uuid4()), "status": "failed"},
        {"advanced": True, "study_id": str(uuid4())}, {"advanced": False})]
    poll_manual(client, stop)
    assert client.post.call_count == 3
    stop.wait.assert_called_once_with(1)
