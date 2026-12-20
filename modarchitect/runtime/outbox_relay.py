# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:25
# @Author  : Antigravity
# @File    : outbox_relay.py
"""独立进程运行的内网研究侧 Outbox 回推中继（PG -> 线上 service-agentp HTTPS API）。"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import time
from typing import Any

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ..persistence.asset_sync_store import claim_deliveries, mark_delivered, mark_retry_or_dead

logger = logging.getLogger("modarchitect.outbox_relay")


def _is_dead_letter_status(status_code: int) -> bool:
    """除 408/429 外的 4xx 视为不可自动恢复的契约/鉴权错误。"""
    return 400 <= status_code < 500 and status_code not in {408, 429}


class ResearchOutboxRelay:
    """按 SKIP LOCKED 租约领取研究侧待回推事件并推送至线上业务端。"""

    def __init__(
        self,
        engine: Engine,
        *,
        push_url: str,
        sync_key: str,
        relay_id: str | None = None,
        batch_size: int = 20,
        lease_seconds: int = 60,
        timeout_seconds: float = 15.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.engine = engine
        self.push_url = push_url.rstrip("/")
        self.sync_key = sync_key
        self.relay_id = relay_id or f"{socket.gethostname()}-{os.getpid()}"
        self.batch_size = max(1, min(batch_size, 100))
        self.lease_seconds = max(15, lease_seconds)
        self.timeout_seconds = timeout_seconds
        self._client = http_client

    def process_once(self) -> int:
        """领取并处理一批待回推事件，返回本轮处理的条数。"""
        with self.engine.begin() as conn:
            conn.execute(text("SELECT set_config('modarchitect.relay_role', 'outbox_relay', true)"))
            batch = claim_deliveries(
                conn,
                lease_owner=self.relay_id,
                lease_seconds=self.lease_seconds,
                limit=self.batch_size,
            )
        if not batch:
            return 0

        client = self._client or httpx.Client(timeout=self.timeout_seconds, follow_redirects=False)
        close_client = self._client is None
        try:
            for item in batch:
                self._deliver_one(client, item)
        finally:
            if close_client:
                client.close()
        return len(batch)

    def _deliver_one(self, client: httpx.Client, item: dict[str, Any]) -> None:
        delivery_id = int(item["delivery_id"])
        attempt_count = int(item["attempt_count"])
        envelope = {
            "topic": item["topic"],
            "company_source": item["company_source"],
            "company_id": int(item["company_id"]),
            "idempotency_key": item["idempotency_key"],
            "payload_sha256": item["payload_sha256"],
            "payload": item["payload_json"],
        }
        headers = {
            "Content-Type": "application/json",
            "Idempotency-Key": str(item["idempotency_key"]),
        }
        if self.sync_key:
            headers["X-Modarchitect-Sync-Key"] = self.sync_key
        try:
            resp = client.post(self.push_url, json=envelope, headers=headers)
            status = resp.status_code
            accepted = 200 <= status < 300
            if accepted:
                try:
                    parsed = resp.json()
                    if isinstance(parsed, dict) and parsed.get("code") == 0:
                        accepted = False
                        err_msg = str(parsed.get("msg") or "Business push rejected")
                    else:
                        err_msg = ""
                except ValueError:
                    err_msg = ""
            else:
                err_msg = f"HTTP {status}: {resp.text[:500]}"
            with self.engine.begin() as conn:
                conn.execute(text("SELECT set_config('modarchitect.relay_role', 'outbox_relay', true)"))
                if accepted:
                    mark_delivered(conn, delivery_id, status)
                else:
                    dead = _is_dead_letter_status(status) or attempt_count >= 12
                    mark_retry_or_dead(
                        conn,
                        delivery_id,
                        attempt_count=attempt_count,
                        http_status=status,
                        error_message=err_msg,
                        dead=dead,
                    )
        except Exception as exc:  # noqa: BLE001
            logger.warning("outbox delivery %s failed: %s", delivery_id, exc)
            with self.engine.begin() as conn:
                conn.execute(text("SELECT set_config('modarchitect.relay_role', 'outbox_relay', true)"))
                mark_retry_or_dead(
                    conn,
                    delivery_id,
                    attempt_count=attempt_count,
                    http_status=None,
                    error_message=str(exc),
                    dead=attempt_count >= 12,
                )

    def run_forever(self, *, interval_seconds: float = 2.0) -> None:
        """持续轮询 Outbox 队列直到收到停止信号。"""
        stop = False

        def _handle(_signum: int, _frame: Any) -> None:
            nonlocal stop
            stop = True

        signal.signal(signal.SIGINT, _handle)
        signal.signal(signal.SIGTERM, _handle)
        logger.info("modarchitect outbox relay started relay_id=%s", self.relay_id)
        while not stop:
            try:
                processed = self.process_once()
            except Exception as exc:  # noqa: BLE001
                logger.exception("outbox relay tick error: %s", exc)
                processed = 0
            if processed == 0 and not stop:
                time.sleep(interval_seconds)
        logger.info("modarchitect outbox relay stopped relay_id=%s", self.relay_id)


def main() -> int:
    """独立进程命令行入口。"""
    parser = argparse.ArgumentParser(description="ModArchitect Research Outbox Relay")
    parser.add_argument("--once", action="store_true", help="仅处理一批后退出")
    parser.add_argument("--interval", type=float, default=float(os.getenv("MODARCHITECT_RELAY_INTERVAL_SECONDS", "2.0")))
    parser.add_argument("--batch-size", type=int, default=int(os.getenv("MODARCHITECT_RELAY_BATCH_SIZE", "20")))
    args = parser.parse_args()

    logging.basicConfig(level=os.getenv("MODARCHITECT_LOG_LEVEL", "INFO"))
    db_url = os.getenv("MODARCHITECT_DATABASE_URL", "").strip()
    push_url = os.getenv("MODARCHITECT_BACKEND_PUSH_URL", "").strip()
    sync_key = os.getenv("MODARCHITECT_BACKEND_SYNC_KEY", "").strip()
    if not db_url or not push_url:
        raise SystemExit("MODARCHITECT_DATABASE_URL and MODARCHITECT_BACKEND_PUSH_URL are required")

    engine = create_engine(db_url, pool_pre_ping=True)
    relay = ResearchOutboxRelay(
        engine,
        push_url=push_url,
        sync_key=sync_key,
        relay_id=os.getenv("MODARCHITECT_RELAY_ID"),
        batch_size=args.batch_size,
    )
    if args.once:
        relay.process_once()
        return 0
    relay.run_forever(interval_seconds=max(0.5, args.interval))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
