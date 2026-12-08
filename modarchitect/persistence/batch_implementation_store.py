# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:02
# @Author  : Codex
# @File    : batch_implementation_store.py
"""保存批次固定回执和逐地块映射，幂等与成员原子性由同一受权事务维护。"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
    insert,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB

from .base import DesignConflict
from .schema import metadata


batches = Table(
    "research_implementation_batches",
    metadata,
    Column("batch_id", Uuid, primary_key=True),
    Column(
        "resource_scope_id",
        Uuid,
        ForeignKey("resource_scopes.resource_scope_id"),
        nullable=False,
    ),
    Column("subject", String(256), nullable=False),
    Column("request_key", String(128), nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("design_id", Uuid, nullable=False),
    Column("design_version_id", Uuid, nullable=False),
    Column("entry_count", Integer, nullable=False),
    Column("receipt_json", JSONB, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    ForeignKeyConstraint(
        ["design_version_id", "design_id"],
        [
            "research_design_versions.design_version_id",
            "research_design_versions.design_id",
        ],
    ),
    UniqueConstraint(
        "resource_scope_id",
        "subject",
        "request_key",
        name="uq_implementation_batch_request",
    ),
    CheckConstraint(
        "entry_count BETWEEN 1 AND 100", name="ck_implementation_batch_count"
    ),
    CheckConstraint(
        "request_sha256 ~ '^[a-f0-9]{64}$'", name="ck_implementation_batch_digest"
    ),
)

members = Table(
    "research_implementation_batch_members",
    metadata,
    Column("batch_id", Uuid, ForeignKey(batches.c.batch_id), primary_key=True),
    Column("client_item_id", String(128), primary_key=True),
    Column(
        "study_id",
        Uuid,
        ForeignKey("research_studies.study_id"),
        nullable=False,
        unique=True,
    ),
    CheckConstraint(
        "btrim(client_item_id) <> ''", name="ck_implementation_batch_member_name"
    ),
)


class BatchImplementationStore:
    """只维护持久化约束；科学与人员校验由实施准备统一执行。"""

    def __init__(self, store):
        """复用研究的主体与数据库事务装配。"""
        self.store = store

    @staticmethod
    def previous_in(transaction, key):
        """RLS限定后查同一请求，调用方持方案锁或全局请求锁防空集竞争。"""
        row = (
            transaction.connection.execute(
                select(batches).where(batches.c.request_key == key)
            )
            .mappings()
            .one_or_none()
        )
        return dict(row) if row is not None else None

    def previous(self, owner, key):
        """重放先回读首次封存身份，不重新采用最新版本。"""
        with self.store.transaction(owner) as tx:
            return self.previous_in(tx, key)

    def save(self, owner, transaction, request_key, request_sha256, receipt):
        """与全部实例/计划/日历共用事务；延迟约束核完整条目映射。"""
        self.store.validate_transaction(owner, transaction)
        transaction.connection.execute(
            insert(batches).values(
                batch_id=receipt.batch_id,
                resource_scope_id=transaction._scope_id(),
                subject=owner.subject,
                request_key=request_key,
                request_sha256=request_sha256,
                design_id=receipt.design_id,
                design_version_id=receipt.design_version_id,
                entry_count=len(receipt.entries),
                receipt_json=receipt.model_dump(mode="json"),
            )
        )
        transaction.connection.execute(
            insert(members),
            [
                {
                    "batch_id": receipt.batch_id,
                    "client_item_id": row.client_item_id,
                    "study_id": row.study_id,
                }
                for row in receipt.entries
            ],
        )

    def read(self, owner, batch_id):
        """批次回读仍受公司及原主体限制，不以可猜UUID授予访问权。"""
        with self.store.transaction(owner) as tx:
            row = (
                tx.connection.execute(
                    select(batches).where(batches.c.batch_id == batch_id)
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise LookupError("Implementation batch was not found")
            return dict(row)

    @staticmethod
    def check_replay(row, digest):
        """同请求键不能改变准确版本、成员、绑定或确认摘要。"""
        if row["request_sha256"] != digest:
            raise DesignConflict(
                "Implementation batch request key refers to different inputs"
            )
        return row["receipt_json"]
