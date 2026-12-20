# -*- coding: utf-8 -*-
# @Time    : 2026/11/13 13:41
# @Author  : Codex
# @File    : dataset_store.py
"""保存不可变研究数据集，复用方案归属与低权限事务。"""

from uuid import UUID
from contextlib import nullcontext

from sqlalchemy import (
    CheckConstraint,
    Column,
    Index,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    JSON,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    select,
)
from sqlalchemy.dialects.postgresql import insert

from ..contracts.enterprise.identity import VerifiedPrincipal
from ..contracts.identifiers import identity_sha256, new_uuid7
from ..read_context import request_read
from .base import DesignConflict, now
from .design_store import DesignStore, DesignTransaction
from .schema import metadata
from .wide_table import material_link, persist_content, restore_matrices

datasets = Table(
    "research_dataset_snapshots",
    metadata,
    Column("dataset_id", Uuid, primary_key=True),
    Column("design_id", ForeignKey("research_designs.design_id"), nullable=False),
    Column("study_id", Uuid),
    *material_link(),
    Column("content_json", JSON(none_as_null=True)),
    CheckConstraint("content_json IS NOT NULL OR evidence_sha256 IS NOT DISTINCT FROM content_sha256"),
    Column("training_scope_id", Uuid),
    Column("content_sha256", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("design_id", "content_sha256", name="uq_research_dataset_content"),
    UniqueConstraint("dataset_id", "study_id", name="uq_dataset_study"),
    ForeignKeyConstraint(["study_id", "design_id"],
                         ["research_studies.study_id", "research_studies.design_id"], name="fk_dataset_study"),
    CheckConstraint(
        "content_sha256 ~ '^[a-f0-9]{64}$'", name="ck_research_dataset_sha"
    ),
    schema="dataset",
)
Index("ix_dataset_study_scope", datasets.c.study_id, datasets.c.training_scope_id, datasets.c.created_at.desc())


def snapshot_content(content, study_id):
    """当前结果与正式冻结使用相同的实施身份和摘要输入。"""
    return {**content, "study_id": str(study_id)} if study_id is not None else content


class DatasetStore:
    """内容寻址去重不扩大读取权限，同一内容的历史快照不能更新。"""

    def __init__(self, store: DesignStore):
        """复用已装配的授权事务和连接池。"""
        self.store = store

    def save(
        self,
        owner: VerifiedPrincipal,
        design_id: UUID,
        content: dict,
        *,
        transaction: DesignTransaction | None = None,
        study_id: UUID | None = None,
    ) -> dict:
        """锁定受权方案后保存准确内容，相同内容返回原身份。"""
        if transaction is not None:
            self.store.validate_transaction(owner, transaction)
        content = snapshot_content(content, study_id)
        digest = identity_sha256(content)
        with (
            self.store.transaction(owner)
            if transaction is None
            else nullcontext(transaction)
        ) as tx:
            tx.lock_design(design_id)
            link = persist_content(tx.connection, study_id, content)
            row = tx.connection.execute(
                insert(datasets)
                .values(
                    dataset_id=new_uuid7(),
                    design_id=design_id,
                    study_id=study_id,
                    **link, training_scope_id=(content.get("training_scope") or {}).get("scope_id"),
                    content_sha256=digest,
                    created_at=now(),
                )
                .on_conflict_do_nothing(constraint="uq_research_dataset_content").returning(datasets)
            ).mappings().one_or_none()
            if row is None:
                query = select(datasets).where(datasets.c.design_id == design_id, datasets.c.content_sha256 == digest)
                row, = restore_matrices(tx.connection, tx.connection.execute(query).mappings())
                if identity_sha256(row["content_json"]) != digest:
                    raise DesignConflict("Persisted dataset checksum differs")
            else:
                row = dict(row, content_json=content)
            if study_id is not None:
                from .schema import studies, versions
                from .summary_store import save_dataset_summary

                contract = tx.connection.execute(select(versions.c.contract_json).join(
                    studies, studies.c.design_version_id == versions.c.design_version_id
                ).where(studies.c.study_id == study_id)).scalar_one()
                definition = content.get("training_scope", {}).get("definition", contract.get("research_plan"))
                if definition is not None:
                    save_dataset_summary(tx.connection, row, definition)
            return row

    @request_read
    def read(self, owner: VerifiedPrincipal, identity: UUID, *, transaction: DesignTransaction | None = None) -> dict:
        """按方案行级安全读取，篡改摘要视为存储冲突。"""
        if transaction is not None:
            self.store.validate_transaction(owner, transaction)
        with self.store.transaction(owner) if transaction is None else nullcontext(transaction) as tx:
            row = (
                tx.connection.execute(
                    select(datasets).where(datasets.c.dataset_id == identity)
                )
                .mappings()
                .first()
            )
            if row is None:
                raise LookupError("Research dataset was not found")
            row, = restore_matrices(tx.connection, [row])
            if identity_sha256(row["content_json"]) != row["content_sha256"]:
                raise DesignConflict("Research dataset checksum differs")
            return dict(row)
