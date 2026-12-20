# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:35
# @Author  : Antigravity
# @File    : test_asset_sync_outbox.py
"""验证多源观测资产幂等入湖与独立 Outbox Relay 回推逻辑。"""

from __future__ import annotations

from datetime import date

import httpx
import pytest
from sqlalchemy import create_engine, text

from modarchitect.asset_observations import AssetObservationItem, _record_digest
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.asset_sync_store import (
    AssetSyncConflict,
    asset_observations,
    claim_deliveries,
    delivery_outbox,
    enqueue_delivery,
    query_asset_observations,
    upsert_asset_observation,
)
from modarchitect.runtime.outbox_relay import ResearchOutboxRelay


def test_asset_observation_digest_stability() -> None:
    """相同观测字段生成稳定摘要，变更测量值则摘要变化。"""
    base = AssetObservationItem(
        company_source="tgzn",
        company_id=302,
        entity_info_id=10,
        site_id=101,
        crop_code="tomato",
        unit_kind="plot",
        item_code="tomato_plot_daily_irrigation",
        observed_on=date(2026, 5, 1),
        source_record_id="biz_collection_tomato_irrigation:1",
        measurements={"irrigation_mm": 12.5},
    )
    same = base.model_copy(deep=True)
    changed = base.model_copy(update={"measurements": {"irrigation_mm": 13.0}})
    assert _record_digest(base) == _record_digest(same)
    assert _record_digest(base) != _record_digest(changed)


def test_outbox_relay_delivery_and_dead_letter(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 ResearchOutboxRelay 200 送达、500 退避重试与 400 死信分流。"""
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(
            text("""
            CREATE TABLE research_delivery_outbox (
                delivery_id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_source TEXT NOT NULL,
                company_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                idempotency_key TEXT NOT NULL UNIQUE,
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempt_count INTEGER NOT NULL DEFAULT 0,
                next_attempt_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                lease_owner TEXT,
                lease_until DATETIME,
                last_http_status INTEGER,
                last_error TEXT,
                delivered_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
            )
            """)
        )

    # SQLite 不支持 PG 的 set_config，仅单测桩跳过该语句
    orig_begin = engine.begin

    class _CompatConn:
        def __init__(self, inner):
            self._inner = inner

        def execute(self, stmt, *args, **kwargs):
            if "set_config" in str(stmt):
                return None
            return self._inner.execute(stmt, *args, **kwargs)

        def scalar(self, stmt, *args, **kwargs):
            return self._inner.scalar(stmt, *args, **kwargs)

        def __getattr__(self, item):
            return getattr(self._inner, item)

    from contextlib import contextmanager

    @contextmanager
    def _compat_begin():
        with orig_begin() as conn:
            yield _CompatConn(conn)

    monkeypatch.setattr(engine, "begin", _compat_begin)

    with orig_begin() as conn:
        for idx, topic in enumerate(["dataset.overview", "external.observation", "dataset.overview"], start=1):
            conn.execute(
                delivery_outbox.insert().values(
                    company_source="tgzn",
                    company_id=302,
                    topic=topic,
                    idempotency_key=f"k-{idx}",
                    payload_json={"seq": idx},
                    payload_sha256=identity_sha256({"seq": idx}),
                    status="pending",
                    attempt_count=0,
                )
            )

    sent_headers: list[dict[str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        sent_headers.append(dict(request.headers))
        key = request.headers.get("idempotency-key")
        if key == "k-1":
            return httpx.Response(200, json={"code": 1, "msg": "操作成功"})
        if key == "k-2":
            return httpx.Response(503, text="upstream busy")
        return httpx.Response(400, json={"code": 0, "msg": "bad payload"})

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    relay = ResearchOutboxRelay(
        engine,
        push_url="https://api.example.com/internal/sync/research/push",
        sync_key="sync-secret-test",
        relay_id="relay-unit-1",
        batch_size=10,
        http_client=client,
    )
    processed = relay.process_once()
    assert processed == 3
    assert all(h.get("x-modarchitect-sync-key") == "sync-secret-test" for h in sent_headers)

    with orig_begin() as conn:
        rows = {
            row["idempotency_key"]: row
            for row in conn.execute(delivery_outbox.select()).mappings().all()
        }
    assert rows["k-1"]["status"] == "delivered"
    assert rows["k-1"]["last_http_status"] == 200
    assert rows["k-2"]["status"] == "pending"
    assert rows["k-2"]["attempt_count"] == 1
    assert rows["k-2"]["last_http_status"] == 503
    assert rows["k-3"]["status"] == "dead"
    assert rows["k-3"]["last_http_status"] == 400
