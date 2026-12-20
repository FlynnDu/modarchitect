# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:10
# @Author  : Antigravity
# @File    : asset_sync_store.py
"""多源观测资产表与内网研究侧 Outbox 投递队列的持久化与 RLS 校验。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Index,
    Integer,
    JSON,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    and_,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert
from sqlalchemy.engine import Connection, Engine

from ..contracts.identifiers import identity_sha256, new_uuid7
from .schema import metadata

asset_observations = Table(
    "research_asset_observations",
    metadata,
    Column("observation_id", Uuid, primary_key=True),
    Column("company_source", String(128), nullable=False),
    Column("company_id", BigInteger, nullable=False),
    Column("entity_id", BigInteger, nullable=False, server_default="0"),
    Column("entity_info_id", BigInteger, nullable=False, server_default="0"),
    Column("dept_id", BigInteger, nullable=False, server_default="0"),
    Column("site_id", BigInteger, nullable=False),
    Column("season_ref", String(64), nullable=False, server_default=""),
    Column("crop_code", String(96), nullable=False),
    Column("crop_variety_no", String(128), nullable=False, server_default=""),
    Column("unit_kind", String(32), nullable=False),
    Column("point_ref", String(128), nullable=False, server_default=""),
    Column("sample_ref", String(128), nullable=False, server_default=""),
    Column("item_code", String(128), nullable=False),
    Column("item_version", String(64), nullable=False, server_default=""),
    Column("form_code", String(128), nullable=False, server_default=""),
    Column("form_version", String(64), nullable=False, server_default=""),
    Column("observed_on", Date, nullable=False),
    Column("observed_at", DateTime(timezone=True)),
    Column("available_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("sampler_id", String(128), nullable=False, server_default=""),
    Column("operator_id", BigInteger, nullable=False, server_default="0"),
    Column("source_channel", String(32), nullable=False, server_default="manual"),
    Column("source_system", String(64), nullable=False, server_default="service-agentp"),
    Column("source_record_id", String(128), nullable=False),
    Column("revision", Integer, nullable=False, server_default="1"),
    Column("void_reason", String(128), nullable=False, server_default=""),
    Column("measurements_json", JSON().with_variant(JSONB(none_as_null=True), "postgresql"), nullable=False),
    Column("source_record_sha256", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint(
        "company_id",
        "source_system",
        "source_record_id",
        "revision",
        name="uq_asset_obs_source_rev",
    ),
    CheckConstraint("company_id > 0 AND site_id > 0 AND revision >= 1", name="ck_asset_obs_positive"),
    CheckConstraint(
        "source_channel IN ('manual', 'weather', 'soil', 'satellite', 'iot', 'third_party')",
        name="ck_asset_obs_channel",
    ),
    CheckConstraint("source_record_sha256 ~ '^[a-f0-9]{64}$'", name="ck_asset_obs_sha256"),
)

Index(
    "ix_asset_obs_scope_query",
    asset_observations.c.company_id,
    asset_observations.c.entity_info_id,
    asset_observations.c.crop_code,
    asset_observations.c.site_id,
    asset_observations.c.item_code,
    asset_observations.c.observed_on,
)

delivery_outbox = Table(
    "research_delivery_outbox",
    metadata,
    Column("delivery_id", BigInteger, primary_key=True, autoincrement=True),
    Column("company_source", String(128), nullable=False),
    Column("company_id", BigInteger, nullable=False),
    Column("topic", String(64), nullable=False),
    Column("idempotency_key", String(128), nullable=False),
    Column("payload_json", JSON().with_variant(JSONB(none_as_null=True), "postgresql"), nullable=False),
    Column("payload_sha256", String(64), nullable=False),
    Column("status", String(16), nullable=False, server_default="pending"),
    Column("attempt_count", Integer, nullable=False, server_default="0"),
    Column("next_attempt_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("lease_owner", String(128)),
    Column("lease_until", DateTime(timezone=True)),
    Column("last_http_status", Integer),
    Column("last_error", Text),
    Column("delivered_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("idempotency_key", name="uq_delivery_outbox_idempotency"),
    CheckConstraint("company_id > 0 AND attempt_count >= 0", name="ck_delivery_outbox_positive"),
    CheckConstraint("status IN ('pending', 'sending', 'delivered', 'dead')", name="ck_delivery_outbox_status"),
    CheckConstraint("payload_sha256 ~ '^[a-f0-9]{64}$'", name="ck_delivery_outbox_sha256"),
)

Index(
    "ix_delivery_outbox_poll",
    delivery_outbox.c.status,
    delivery_outbox.c.next_attempt_at,
    delivery_outbox.c.delivery_id,
)


class AssetSyncConflict(ValueError):
    """同一来源主键和修订号的观测载荷摘要与已落库内容冲突。"""


def verify_asset_sync_runtime_role(engine: Engine) -> None:
    """确认资产表与投递队列已启用强制 RLS 且应用角色无高危权限。"""
    with engine.connect() as connection:
        ok = connection.scalar(
            text("""
            SELECT count(*) = 2 FROM pg_class c
            WHERE c.relnamespace = 'public'::regnamespace
              AND c.relname IN ('research_asset_observations', 'research_delivery_outbox')
              AND c.relrowsecurity AND c.relforcerowsecurity
              AND NOT pg_has_role(c.relowner, 'MEMBER')
              AND has_table_privilege(c.oid, 'SELECT')
              AND has_table_privilege(c.oid, 'INSERT')
              AND NOT has_table_privilege(c.oid, 'DELETE,TRUNCATE')
        """)
        )
    if not ok:
        raise RuntimeError("Asset sync tables or runtime role privileges are unsafe")


def upsert_asset_observation(connection: Connection, record: dict[str, Any]) -> tuple[UUID, str]:
    """幂等写入观测资产行；同源同修订同摘要返回 replayed，摘要冲突抛出 AssetSyncConflict。"""
    sha = record["source_record_sha256"]
    values = {
        "observation_id": record.get("observation_id") or new_uuid7(),
        "company_source": record["company_source"],
        "company_id": int(record["company_id"]),
        "entity_id": int(record.get("entity_id") or 0),
        "entity_info_id": int(record.get("entity_info_id") or 0),
        "dept_id": int(record.get("dept_id") or 0),
        "site_id": int(record["site_id"]),
        "season_ref": str(record.get("season_ref") or ""),
        "crop_code": str(record["crop_code"]),
        "crop_variety_no": str(record.get("crop_variety_no") or ""),
        "unit_kind": str(record["unit_kind"]),
        "point_ref": str(record.get("point_ref") or ""),
        "sample_ref": str(record.get("sample_ref") or ""),
        "item_code": str(record["item_code"]),
        "item_version": str(record.get("item_version") or ""),
        "form_code": str(record.get("form_code") or ""),
        "form_version": str(record.get("form_version") or ""),
        "observed_on": record["observed_on"],
        "observed_at": record.get("observed_at"),
        "available_at": record.get("available_at") or datetime.now(timezone.utc),
        "sampler_id": str(record.get("sampler_id") or ""),
        "operator_id": int(record.get("operator_id") or 0),
        "source_channel": str(record.get("source_channel") or "manual"),
        "source_system": str(record.get("source_system") or "service-agentp"),
        "source_record_id": str(record["source_record_id"]),
        "revision": int(record.get("revision") or 1),
        "void_reason": str(record.get("void_reason") or ""),
        "measurements_json": record["measurements_json"],
        "source_record_sha256": sha,
    }
    inserted = connection.scalar(
        pg_insert(asset_observations)
        .values(**values)
        .on_conflict_do_nothing(constraint="uq_asset_obs_source_rev")
        .returning(asset_observations.c.observation_id)
    )
    if inserted is not None:
        return inserted, "created"
    existing = connection.execute(
        select(asset_observations.c.observation_id, asset_observations.c.source_record_sha256).where(
            asset_observations.c.company_id == values["company_id"],
            asset_observations.c.source_system == values["source_system"],
            asset_observations.c.source_record_id == values["source_record_id"],
            asset_observations.c.revision == values["revision"],
        )
    ).mappings().one()
    if existing["source_record_sha256"] != sha:
        raise AssetSyncConflict(
            f"Observation {values['source_system']}:{values['source_record_id']}@r{values['revision']} digest mismatch"
        )
    return existing["observation_id"], "replayed"


def query_asset_observations(
    connection: Connection,
    *,
    company_id: int,
    crop_code: str,
    site_ids: list[int],
    item_codes: list[str] | None = None,
    entity_info_id: int | None = None,
    point_refs: list[str] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """按企业、团队、作物、地块、样方与采集项从统一资产池检索观测事实（过滤作废行）。"""
    if not site_ids:
        return []
    t = asset_observations.c
    clauses = [
        t.company_id == int(company_id),
        t.crop_code == crop_code,
        t.site_id.in_([int(s) for s in site_ids]),
        t.void_reason == "",
    ]
    if entity_info_id is not None and entity_info_id > 0:
        clauses.append(t.entity_info_id == int(entity_info_id))
    if item_codes:
        clauses.append(t.item_code.in_(list(item_codes)))
    if point_refs:
        clauses.append(or_(t.point_ref == "", t.point_ref.in_(list(point_refs))))
    if start_date is not None:
        clauses.append(t.observed_on >= start_date)
    if end_date is not None:
        clauses.append(t.observed_on <= end_date)
    rows = connection.execute(
        select(asset_observations)
        .where(and_(*clauses))
        .order_by(t.site_id, t.point_ref, t.observed_on, t.item_code, t.revision, t.available_at)
    ).mappings().all()
    return [dict(row) for row in rows]


def enqueue_delivery(
    connection: Connection,
    *,
    company_source: str,
    company_id: int,
    topic: str,
    idempotency_key: str,
    payload: dict[str, Any],
) -> int | None:
    """在同一业务事务内幂等写入研究侧回推 Outbox。"""
    sha = identity_sha256(payload)
    return connection.scalar(
        pg_insert(delivery_outbox)
        .values(
            company_source=company_source,
            company_id=int(company_id),
            topic=topic,
            idempotency_key=idempotency_key,
            payload_json=payload,
            payload_sha256=sha,
            status="pending",
            attempt_count=0,
            next_attempt_at=func.now(),
        )
        .on_conflict_do_nothing(constraint="uq_delivery_outbox_idempotency")
        .returning(delivery_outbox.c.delivery_id)
    )


def claim_deliveries(
    connection: Connection,
    *,
    lease_owner: str,
    lease_seconds: int = 60,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """跳过已锁行并领取一批到期或租约过期的待回推事件。"""
    t = delivery_outbox.c
    now = datetime.now(timezone.utc)
    lease_until = now + timedelta(seconds=lease_seconds)
    sub = (
        select(t.delivery_id)
        .where(
            or_(
                and_(t.status == "pending", t.next_attempt_at <= now),
                and_(t.status == "sending", or_(t.lease_until.is_(None), t.lease_until <= now)),
            )
        )
        .order_by(t.next_attempt_at, t.delivery_id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    rows = connection.execute(
        update(delivery_outbox)
        .where(t.delivery_id.in_(sub))
        .values(
            status="sending",
            lease_owner=lease_owner,
            lease_until=lease_until,
            attempt_count=t.attempt_count + 1,
        )
        .returning(
            t.delivery_id,
            t.company_source,
            t.company_id,
            t.topic,
            t.idempotency_key,
            t.payload_json,
            t.payload_sha256,
            t.attempt_count,
        )
    ).mappings().all()
    return [dict(row) for row in rows]


def mark_delivered(connection: Connection, delivery_id: int, http_status: int) -> None:
    """标记事件已成功回推至线上业务端。"""
    t = delivery_outbox.c
    connection.execute(
        update(delivery_outbox)
        .where(t.delivery_id == delivery_id)
        .values(
            status="delivered",
            lease_owner=None,
            lease_until=None,
            last_http_status=http_status,
            last_error=None,
            delivered_at=datetime.now(timezone.utc),
        )
    )


def mark_retry_or_dead(
    connection: Connection,
    delivery_id: int,
    *,
    attempt_count: int,
    http_status: int | None,
    error_message: str,
    dead: bool,
) -> None:
    """根据错误类型进入指数退避重试或转入死信队列。"""
    t = delivery_outbox.c
    now = datetime.now(timezone.utc)
    backoff = min(10 * (2 ** max(attempt_count - 1, 0)), 3600)
    connection.execute(
        update(delivery_outbox)
        .where(t.delivery_id == delivery_id)
        .values(
            status="dead" if dead else "pending",
            lease_owner=None,
            lease_until=None,
            last_http_status=http_status,
            last_error=error_message[:2000],
            next_attempt_at=now + timedelta(seconds=backoff),
        )
    )
