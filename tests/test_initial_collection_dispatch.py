# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 17:49
# @Author  : Codex
# @File    : test_initial_collection_dispatch.py
"""首次实施补投的批次、截止、租期恢复及真实来源队列幂等验收。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
import httpx
from sqlalchemy import select, update

from modarchitect.persistence.study_loop_store import execution_index
from modarchitect.study_loop import StudyCollectionLoop
from test_collection_tasks_api import _approved_for_test, _study, maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_research_runtime import WORKER
from test_study_collection_loop import _application


def test_initial_dispatch_cutoff_and_batched_recovery(monkeypatch):
    """52个到期任务分两批，跨过截止后的事件和已有任意状态来源均不重投。"""
    instant = datetime(2026, 11, 29, 2, tzinfo=timezone.utc)
    monkeypatch.setattr("modarchitect.study_loop.now", lambda: instant + timedelta(days=2))
    owner, study_id = object(), uuid4()
    study = {"study_id": study_id, "observation_start": date(2026, 8, 1), "observation_end": date(2026, 12, 31)}
    rows = [{"event_id": uuid4(), "scheduled_at": instant, "acquisition_id": None, "status": "planned"} for _ in range(52)]
    excluded = [{"event_id": uuid4(), "scheduled_at": instant, "acquisition_id": uuid4()} for _ in range(4)]
    excluded.append({"event_id": uuid4(), "scheduled_at": instant + timedelta(hours=1), "acquisition_id": None})
    excluded.insert(0, {"event_id": uuid4(), "scheduled_at": instant, "acquisition_id": None, "status": "superseded"})
    service = object.__new__(StudyCollectionLoop)
    service.store = Mock()
    service.store.list_events.return_value = rows + excluded
    service.acquire_event = Mock(side_effect=lambda *args: {"acquisition_id": str(uuid4())})

    def link(_owner, _study, event_id, **values):
        """模拟持久关联；业务日期和既有来源身份保持原样。"""
        next(row for row in rows if row["event_id"] == event_id).update(values)

    service.store.link.side_effect = link
    assert service.enqueue_due(owner, study, instant)
    assert not service.enqueue_due(owner, study, instant)
    assert not service.enqueue_due(owner, study, instant)
    assert service.acquire_event.call_count == 52
    assert all(call.args[-1] == "calendar:" + str(call.args[-2]["event_id"]) for call in service.acquire_event.call_args_list)
    assert excluded[-1]["acquisition_id"] is None


@pytest.mark.parametrize("failure", [ValueError("Source unavailable"), LookupError("Study unavailable")])
def test_initial_failure_stays_recoverable_without_training(failure):
    """一个研究阻塞后释放有界重试，不训练、不把来源失败标为完成。"""
    service = object.__new__(StudyCollectionLoop)
    service.store = Mock()
    entry = (object(), uuid4(), datetime.now(timezone.utc), datetime.now(timezone.utc))
    service.store.claim_initial_dispatch.return_value = entry
    service.store.read.return_value = {"status": "active"}
    service.studies = SimpleNamespace(applied=Mock(side_effect=failure))
    service.start_training = Mock()
    assert service.dispatch_initial()["status"] == "blocked"
    service.store.finish_initial_dispatch.assert_called_once_with(entry[0], entry[1], entry[3], done=False, blocked=True)
    service.start_training.assert_not_called()


def test_dispatcher_initial_dependency_failure_does_not_block_source_queue(monkeypatch):
    """初始请求服务短暂失败时，已有来源作业仍提交海豚并记录真实回执。"""
    from modarchitect.runtime import scheduler as module
    from contextlib import nullcontext

    monkeypatch.setattr(module, "manual_dispatcher", lambda *args: nullcontext())

    submitted = Mock(return_value="123")
    scheduler = SimpleNamespace(source_workflow="10", prepare_source_environment=Mock(),
        submit_acquisition=submitted, submit=Mock(), close=Mock())
    monkeypatch.setattr(module, "DolphinScheduler", lambda: scheduler)
    monkeypatch.setenv("MODARCHITECT_INTERNAL_API", "https://internal.invalid")
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", "isolated-key")
    monkeypatch.delenv("MODARCHITECT_DS_DAILY_WORKFLOW", raising=False)
    calls = []

    def response(request):
        """只替换API传输，不替换dispatcher的循环和投递判断。"""
        calls.append(request.url.path)
        if request.url.path.endswith("manual-dispatch"):
            return httpx.Response(200, json={"advanced": False})
        if request.url.path.endswith("initial-dispatch"):
            return httpx.Response(503)
        if request.url.path.endswith("/dispatch/next"):
            return httpx.Response(200, json={"job": {"acquisition_id": "a", "dispatch_token": "t"}
                if request.url.path.startswith("/internal/v1/input") else None})
        assert request.url.path.endswith("/a/dispatch")
        assert b'"scheduler_id":"123"' in request.content
        raise KeyboardInterrupt

    client = httpx.Client(base_url="https://internal.invalid", transport=httpx.MockTransport(response))
    monkeypatch.setattr(module.httpx, "Client", lambda **kwargs: client)
    with pytest.raises(KeyboardInterrupt):
        module.main()
    assert calls[0].endswith("initial-dispatch")
    submitted.assert_called_once()
    scheduler.close.assert_called_once()


def test_implementation_persists_and_recovers_initial_dispatch(maize, monkeypatch):
    """通过正式实施/API/低权限数据库验证租期、半途崩溃、重复和批量补投。"""
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")
    _approved_for_test(monkeypatch)
    study_path = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, weather_report=True,
                        end="2025-06-01", collection_timing={"version": "1.0", "manual_interval_days": 3})
    body = {**_application(maize, study_path), "auto_train": False}
    assert maize.post("/internal/v1/collection-calendar/initial-dispatch").status_code in {401, 403}
    response = maize.post(study_path + "/collection-application", headers=AUTH, json=body).raise_for_status().json()
    study_id = UUID(response["study_id"])
    from modarchitect.study_loop_routes import collection_loop
    from modarchitect.studies import ResearchStudies

    # 使用应用已装配服务；保留真实存储、授权、合同和来源队列。
    service = collection_loop(ResearchStudies(maize.app.state.research_runtime))
    store = service.store
    with store.store.engine.begin() as connection:
        # 本测试库的旧夹具请求暂不领取，隔离本例的全局队列次序。
        connection.execute(update(execution_index).where(execution_index.c.study_id != study_id,
            execution_index.c.initial_collection_until.is_not(None)).values(initial_dispatch_after=datetime.now(timezone.utc) + timedelta(days=1)))
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda _: store.claim_initial_dispatch(), range(2)))
    entry = next(item for item in claims if item is not None)
    assert len([item for item in claims if item]) == 1
    owner, claimed_id, cutoff, lease = entry
    assert claimed_id == study_id and cutoff == datetime.fromisoformat(response["created_at"].replace("Z", "+00:00"))
    store.finish_initial_dispatch(owner, study_id, lease - timedelta(seconds=1), done=True)
    assert store.claim_initial_dispatch() is None  # 迟到旧租期不能清理当前领取。
    store.finish_initial_dispatch(owner, study_id, lease, done=False)
    original_link = type(store).link
    interrupted = False

    def interrupt_after_enqueue(self, *args, **kwargs):
        """来源已持久化但日历未关联时模拟进程中断。"""
        nonlocal interrupted
        if kwargs.get("acquisition_id") and not interrupted:
            interrupted = True
            raise RuntimeError("Simulated interruption after enqueue")
        return original_link(self, *args, **kwargs)

    monkeypatch.setattr(type(store), "link", interrupt_after_enqueue)
    with pytest.raises(RuntimeError, match="Simulated interruption"):
        maize.post("/internal/v1/collection-calendar/initial-dispatch", headers=WORKER)
    monkeypatch.setattr(type(store), "link", original_link)
    with store.store.engine.begin() as connection:
        connection.execute(update(execution_index).where(execution_index.c.study_id == study_id)
            .values(initial_dispatch_after=datetime.now(timezone.utc) - timedelta(seconds=1)))
    results = []
    for _ in range(5):
        result = maize.post("/internal/v1/collection-calendar/initial-dispatch", headers=WORKER).raise_for_status().json()
        results.append(result)
        if not result.get("has_pending_work"):
            break
    assert len(results) == 3 and results[0]["has_pending_work"]
    rows = store.list_events(owner, study_id, date(2025, 4, 1), date(2025, 6, 1), limit=200, kind="automatic")
    assert len(rows) == 124 and all(row["acquisition_id"] for row in rows)  # 两块授权地各62日。
    ids = {row["event_id"]: row["acquisition_id"] for row in rows}
    assert len(set(ids.values())) == 124
    from modarchitect.persistence.source_store import acquisitions
    with store.store.transaction(owner) as tx:
        assert len(tx.connection.execute(select(acquisitions.c.acquisition_id).where(acquisitions.c.study_id == study_id)).all()) == 124
    # 模拟维护与重复实施：共用同一身份，不会因队列已完成而新增来源。
    service.advance(owner, study_id, scheduled=True, train=False, collect=False, recover=True)
    maize.post(study_path + "/collection-application", headers=AUTH, json=body).raise_for_status()
    assert maize.post("/internal/v1/collection-calendar/initial-dispatch", headers=WORKER).json() == {"advanced": False}
    assert store.read(owner, study_id)["run_id"] is None
    assert {row["event_id"]: row["acquisition_id"] for row in store.list_events(owner, study_id, date(2025, 4, 1), date(2025, 6, 1), limit=200, kind="automatic")} == ids
