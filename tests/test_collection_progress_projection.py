# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 16:55
# @Author  : Codex
# @File    : test_collection_progress_projection.py
"""验证采集进度落库投影合约、O(1)直读与回退口径、迁移RLS声明及共享观测批量读取。"""

from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest

from batch_shared_fixtures import research_client as research_client
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence import collection_tables as ct
from modarchitect.persistence import manual_dispatch_store as mds
from modarchitect.persistence import shared_observation_reader as sor


def _load_migration_0068():
    path = (
        Path(__file__).resolve().parents[1]
        / "modarchitect"
        / "persistence"
        / "migrations"
        / "versions"
        / "0068_collection_progress_summaries.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0068", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return path, module


def test_migration_0068_contract_and_rls_guards():
    """迁移链衔接 0067，且明确开启强制 RLS 与低权只读写/禁删权限。"""
    path, mod = _load_migration_0068()
    source = path.read_text(encoding="utf-8")
    assert mod.revision == "0068_collection_progress"
    assert mod.down_revision == "0067_wide_missing"
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "CREATE POLICY ownership ON public.research_collection_progress_summaries" in source
    assert "GRANT SELECT, INSERT, UPDATE ON public.research_collection_progress_summaries" in source
    assert "DELETE" not in source
    assert ct.progress_summaries.name == "research_collection_progress_summaries"
    for col in (
        "study_id",
        "total_manual_events",
        "issued_count",
        "completed_count",
        "pending_executable_count",
        "awaiting_stage_count",
        "terminal_excluded_count",
        "updated_at",
    ):
        assert col in ct.progress_summaries.c


def test_progress_uses_persisted_summary_without_live_fallback(monkeypatch):
    """命中落库进度投影行时，progress() 与 collection_summary() 直接返回且零调用实时聚合。"""
    s1, s2 = uuid4(), uuid4()
    now_dt = datetime.now(timezone.utc)

    class FakeResult:
        def __init__(self, rows):
            self._rows = rows

        def mappings(self):
            return self

        def all(self):
            return self._rows

    class FakeConn:
        def __init__(self, rows):
            self._rows = rows
            self.calls = 0

        def execute(self, _stmt):
            self.calls += 1
            return FakeResult(self._rows)

    class FakeStore:
        def __init__(self, rows):
            self.conn = FakeConn(rows)

        @contextmanager
        def transaction(self, _owner):
            yield type("Tx", (), {"connection": self.conn})()

    rows = [
        {
            "study_id": s1,
            "status": "active",
            "manual_dispatch_after": None,
            "manual_dispatch_attempts": 0,
            "summary_study_id": s1,
            "total_manual_events": 12,
            "issued_count": 12,
            "completed_count": 5,
            "pending_executable_count": 0,
            "awaiting_stage_count": 0,
            "terminal_excluded_count": 0,
            "updated_at": now_dt,
        },
        {
            "study_id": s2,
            "status": "active",
            "manual_dispatch_after": None,
            "manual_dispatch_attempts": 0,
            "summary_study_id": s2,
            "total_manual_events": 10,
            "issued_count": 4,
            "completed_count": 2,
            "pending_executable_count": 3,
            "awaiting_stage_count": 2,
            "terminal_excluded_count": 1,
            "updated_at": now_dt,
        },
    ]

    def fail_live(*_args, **_kwargs):
        raise AssertionError("Persisted summary should not invoke live calendar scan")

    monkeypatch.setattr(mds, "_compute_live_study_counts", fail_live)

    store = FakeStore(rows)
    dispatch_store = mds.ManualDispatchStore(store)
    progress = dispatch_store.progress(object(), [s1, s2])
    assert store.conn.calls == 1
    assert progress[s1] == {
        "status": "completed",
        "total_manual_events": 12,
        "issued_count": 12,
        "pending_executable_count": 0,
        "awaiting_stage_count": 0,
        "terminal_excluded_count": 0,
        "last_error": None,
    }
    assert progress[s2] == {
        "status": "pending",
        "total_manual_events": 10,
        "issued_count": 4,
        "pending_executable_count": 3,
        "awaiting_stage_count": 2,
        "terminal_excluded_count": 1,
        "last_error": None,
    }

    summary = dispatch_store.collection_summary(object(), [s1, s2])
    assert summary[s1]["completed_count"] == 5
    assert summary[s2]["completed_count"] == 2
    assert summary[s1]["updated_at"] == now_dt.isoformat()


def test_progress_falls_back_only_for_unmigrated_missing_rows(monkeypatch):
    """未回填的历史研究行优雅回退到实时聚合，不影响已落库行。"""
    s_cached, s_missing = uuid4(), uuid4()

    class FakeResult:
        def __init__(self, rows):
            self._rows = rows

        def mappings(self):
            return self

        def all(self):
            return self._rows

    class FakeStore:
        @contextmanager
        def transaction(self, _owner):
            conn = type(
                "Conn",
                (),
                {
                    "execute": lambda _self, _stmt: FakeResult(
                        [
                            {
                                "study_id": s_cached,
                                "status": "active",
                                "manual_dispatch_after": None,
                                "manual_dispatch_attempts": 0,
                                "summary_study_id": s_cached,
                                "total_manual_events": 6,
                                "issued_count": 6,
                                "pending_executable_count": 0,
                                "awaiting_stage_count": 0,
                                "terminal_excluded_count": 0,
                            },
                            {
                                "study_id": s_missing,
                                "status": "paused",
                                "manual_dispatch_after": None,
                                "manual_dispatch_attempts": 0,
                                "summary_study_id": None,
                                "total_manual_events": None,
                                "issued_count": None,
                                "pending_executable_count": None,
                                "awaiting_stage_count": None,
                                "terminal_excluded_count": None,
                            },
                        ]
                    )
                },
            )()
            yield type("Tx", (), {"connection": conn})()

    seen_missing = []

    def fake_live(_tx, ids):
        seen_missing.extend(ids)
        return {
            s_missing: {
                "study_id": s_missing,
                "total_manual_events": 8,
                "issued_count": 3,
                "completed_count": 1,
                "pending_executable_count": 5,
                "awaiting_stage_count": 0,
                "terminal_excluded_count": 0,
            }
        }

    monkeypatch.setattr(mds, "_compute_live_study_counts", fake_live)
    result = mds.ManualDispatchStore(FakeStore()).progress(object(), [s_cached, s_missing])
    assert seen_missing == [s_missing]
    assert result[s_cached]["status"] == "completed"
    assert result[s_missing]["status"] == "failed"
    assert result[s_missing]["last_error"]["code"] == "application_inactive"


def test_job_observations_batch_batches_direct_and_reused_jobs(monkeypatch):
    """job_observations_batch 一次读取多条作业的原观测与复用授权，保持精确字段过滤。"""
    job_direct, job_reused, job_empty = uuid4(), uuid4(), uuid4()
    obs1, obs2, grant_id = uuid4(), uuid4(), uuid4()
    source_job = uuid4()

    class FakeResult:
        def __init__(self, rows):
            self._rows = rows

        def mappings(self):
            return self

        def all(self):
            return self._rows

    responses = [
        # 1. direct observations for [job_direct, job_reused, job_empty]
        [{"job_id": job_direct, "observation_id": obs1, "header_json": {"observed_on": "2026-05-01"}}],
        # 2. reuse grants for [job_reused, job_empty]
        [
            {
                "grant_id": grant_id,
                "target_job_id": job_reused,
                "source_job_id": source_job,
                "manifest_json": {"observation_ids": [str(obs2)], "fields": ["f_a"]},
            }
        ],
        # 3. source observations for reuse grants
        [{"job_id": source_job, "observation_id": obs2, "header_json": {"observed_on": "2026-05-02"}}],
    ]
    calls = []

    class FakeConn:
        def execute(self, _stmt):
            calls.append(1)
            return FakeResult(responses.pop(0))

    val_calls = []

    def fake_values_batch(_tx, obs_ids):
        val_calls.append(list(obs_ids))
        return {
            obs1: ({"f_a": {"value": 1.5, "unit": "cm"}}, {"f_a": {"value_sha256": identity_sha256({"value": 1.5, "unit": "cm"})}}),
            obs2: (
                {"f_a": {"value": 2.0, "unit": "cm"}, "f_b": {"value": 9.0, "unit": "cm"}},
                {"f_a": {"field_code": "f_a"}, "f_b": {"field_code": "f_b"}},
            ),
        }

    monkeypatch.setattr(sor, "observation_values_batch", fake_values_batch)
    tx = type("Tx", (), {"connection": FakeConn()})()
    grouped = sor.job_observations_batch(tx, [job_direct, job_reused, job_empty])

    assert len(calls) == 3
    assert val_calls == [[obs1, obs2]]
    assert len(grouped[job_direct]) == 1
    assert grouped[job_direct][0]["measurements"] == {"f_a": {"value": 1.5, "unit": "cm"}}
    assert len(grouped[job_reused]) == 1
    assert grouped[job_reused][0]["reused"] is True
    assert grouped[job_reused][0]["reuse_grant_id"] == grant_id
    assert grouped[job_reused][0]["measurements"] == {"f_a": {"value": 2.0, "unit": "cm"}}
    assert grouped[job_empty] == []

    # 缺失授权原字段必须拒绝，不允许静默降级
    def broken_values_batch(_tx, _obs_ids):
        return {obs2: ({"f_b": {"value": 9.0, "unit": "cm"}}, {"f_b": {"field_code": "f_b"}})}

    responses.extend([
        [],
        [
            {
                "grant_id": grant_id,
                "target_job_id": job_reused,
                "source_job_id": source_job,
                "manifest_json": {"observation_ids": [str(obs2)], "fields": ["f_a"]},
            }
        ],
        [{"job_id": source_job, "observation_id": obs2, "header_json": {"observed_on": "2026-05-02"}}],
    ])
    monkeypatch.setattr(sor, "observation_values_batch", broken_values_batch)
    with pytest.raises(sor.DesignConflict):
        sor.job_observations_batch(tx, [job_reused])


def test_progress_summary_live_pg_o1_plan_sync_and_rls(research_client):
    """真库低权PG验收：0068投影同事务更新、O(1)不扫描日历表、低权角色校验及跨企业RLS隔离。"""
    import json
    from uuid import UUID
    from sqlalchemy import select, text
    from manual_dispatch_fixtures import service_owner
    from test_manual_dispatch import small_batch
    from test_manual_dispatch_rls_performance import relation_nodes
    from modarchitect.contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
    from modarchitect.persistence.base import now

    receipt, _, _ = small_batch(research_client, count=2)
    study_ids = [UUID(row["study_id"]) for row in receipt["entries"]]
    service, owner, study_id = service_owner(research_client, receipt["entries"][0]["study_id"])
    engine = service.store.store.engine

    # 1. 低权限角色与强制 RLS 校验通过
    mds.verify_progress_summary_runtime_role(engine)

    # 2. 激活后落库投影行已写入，且 progress() 执行计划不扫描 research_collection_calendar
    with service.store.store.transaction(owner) as tx:
        stored = tx.connection.execute(
            select(ct.progress_summaries).where(ct.progress_summaries.c.study_id == study_id)
        ).mappings().one()
        assert stored["total_manual_events"] == 24
        assert stored["issued_count"] == 0
        assert stored["pending_executable_count"] == 24

        plan = tx.connection.execute(
            text("""EXPLAIN (ANALYZE, FORMAT JSON)
                SELECT a.study_id, a.status, x.manual_dispatch_after, x.manual_dispatch_attempts,
                       p.study_id, p.total_manual_events, p.issued_count, p.pending_executable_count,
                       p.awaiting_stage_count, p.terminal_excluded_count
                FROM research_collection_applications a
                JOIN research_collection_execution_index x ON x.study_id = a.study_id
                LEFT JOIN research_collection_progress_summaries p ON p.study_id = a.study_id
                WHERE a.study_id = ANY(:ids)"""),
            {"ids": study_ids},
        ).scalar_one()[0]
    relations = {node.get("Relation Name") for node in relation_nodes(plan["Plan"])}
    assert "research_collection_progress_summaries" in relations
    assert "research_collection_calendar" not in relations

    # 3. 物化 10 项后同事务推进落库计数，collection_summary() O(1) 读出一致计数
    assert service.materialize(owner, study_id, limit=10) == 10
    progress = service.store.manual_dispatch.progress(owner, study_ids)
    assert progress[study_id]["issued_count"] == 10
    assert progress[study_id]["pending_executable_count"] == 14
    summary = service.store.manual_dispatch.collection_summary(owner, study_ids)
    assert summary[study_id]["issued_count"] == 10
    assert summary[study_id]["completed_count"] == 0
    assert summary[study_id]["updated_at"] is not None

    # 4. 跨企业 RLS 隔离：其他企业不可读取该进度投影行
    instant = now()
    other_owner = VerifiedPrincipal(
        CompanyIdentity(owner.company.source, owner.company.company_id + 999),
        owner.subject,
        owner.audience,
        owner.policy_revision,
        instant,
        owner.expires_at,
    )
    with service.store.store.transaction(other_owner) as tx:
        leaked = tx.connection.execute(
            select(ct.progress_summaries.c.study_id).where(ct.progress_summaries.c.study_id == study_id)
        ).all()
    assert leaked == [], json.dumps(leaked, default=str)

