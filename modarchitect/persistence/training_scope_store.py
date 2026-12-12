# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:41
# @Author  : Codex
# @File    : training_scope_store.py
"""训练范围采用记录只追加，旧数据集引用原范围不随新成员漂移。"""

from uuid import UUID

from sqlalchemy import Column, DateTime, ForeignKey, Index, JSON, String, Table, Uuid, insert, select

from .schema import metadata
from .base import DesignConflict, now
from ..contracts.identifiers import identity_sha256, new_uuid7
from ..read_context import request_read

scopes = Table("research_training_scopes", metadata,
    Column("scope_id", Uuid, primary_key=True),
    Column("study_id", ForeignKey("research_studies.study_id"), nullable=False),
    Column("scope_json", JSON, nullable=False),
    Column("scope_sha256", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False))
Index("ix_training_scope_study", scopes.c.study_id, scopes.c.created_at)


class TrainingScopeStore:
    """按实施行级授权读写训练采用记录。"""

    def __init__(self, store):
        """复用权威授权事务。"""
        self.store = store

    @staticmethod
    def checked(row):
        """数据库内容不得偏离封存摘要。"""
        if row is None:
            return None
        if identity_sha256(row["scope_json"]) != row["scope_sha256"]:
            raise DesignConflict("Training scope checksum differs")
        return dict(row)

    @request_read
    def read(self, owner, study_id, scope_id=None):
        """可读取准确历史范围；未指定时读取最近一次明确采用。"""
        query = select(scopes).where(scopes.c.study_id == study_id)
        query = query.where(scopes.c.scope_id == scope_id) if scope_id else query.order_by(scopes.c.created_at.desc(), scopes.c.scope_id.desc()).limit(1)
        with self.store.transaction(owner) as tx:
            row = self.checked(tx.connection.execute(query).mappings().one_or_none())
        if scope_id and row is None:
            raise LookupError("Training scope was not found")
        return row

    def save(self, owner, study, content, expected_id):
        """锁定方案后校验乐观版本，重放同一采用不新增记录。"""
        digest = identity_sha256(content)
        with self.store.transaction(owner) as tx:
            tx.lock_design(study["design_id"])
            previous = self.checked(tx.connection.execute(select(scopes).where(scopes.c.study_id == study["study_id"])
                .order_by(scopes.c.created_at.desc(), scopes.c.scope_id.desc()).limit(1)).mappings().one_or_none())
            if previous and previous["scope_sha256"] == digest:
                return previous
            if (previous["scope_id"] if previous else None) != expected_id:
                raise DesignConflict("Training scope has changed; reload before adopting members")
            if previous and previous["scope_json"].get("exploration"):
                raise DesignConflict("该实施已采用探索训练范围，请勿用普通范围覆盖已确认的探索规则。")
            if content.get("exploration"):
                from .dataset_store import datasets
                from ..runtime.store import runs

                members = [UUID(value) for value in (*content["study_ids"], *content["independent_test_study_ids"])]
                if any(tx.connection.scalar(select(table.c.study_id).where(table.c.study_id.in_(members)).limit(1))
                       for table in (datasets, runs)):
                    raise DesignConflict("任一地块已有冻结数据集或运行，不能更改其首次训练配对规则。")
            return dict(tx.connection.execute(insert(scopes).values(scope_id=new_uuid7(), study_id=study["study_id"],
                scope_json=content, scope_sha256=digest, created_at=now()).returning(scopes)).mappings().one())

    def latest_run(self, owner, study_id, scope_id):
        """读取该准确范围最近训练，复用同一数据集的预测不得覆盖训练详情。"""
        from .dataset_store import datasets
        from ..runtime.store import runs, models

        query = select(runs.c.run_id, runs.c.dataset_snapshot_id, models.c.model_id).join(datasets, datasets.c.dataset_id == runs.c.dataset_snapshot_id).outerjoin(models, models.c.run_id == runs.c.run_id).where(
            runs.c.study_id == study_id, runs.c.kind == "train",
            datasets.c.content_json["training_scope"]["scope_id"].as_string() == str(scope_id)
        ).order_by(runs.c.created_at.desc(), runs.c.run_id.desc()).limit(1)
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(query).mappings().one_or_none()
            return dict(row) if row else None

    def candidates(self, owner, anchor):
        """仅列相同准确方案及工作区的受权实施，完整执行授权在采用时再次检查。"""
        from .schema import studies
        from .collection_tables import applications

        query = select(studies).join(applications, applications.c.study_id == studies.c.study_id).where(
            studies.c.design_id == anchor["design_id"], studies.c.design_version_id == anchor["design_version_id"])
        origin = anchor["context_json"].get("application_origin", {}).get("workspace")
        if hasattr(owner, "collection_study_id"):
            if owner.collection_study_id != anchor["study_id"]:
                raise LookupError("Training scope is outside this collection session")
            if not origin or owner.workspace_subject != origin:
                query = query.where(studies.c.study_id == anchor["study_id"])
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(query.order_by(studies.c.created_at.desc()).limit(101)).mappings().all()
        return [{"study_id": row["study_id"], "name": row["context_json"].get("business_context", {}).get("name", str(row["study_id"])),
                 "observation_start": row["observation_start"], "observation_end": row["observation_end"],
                 "dataset_role": row["context_json"].get("dataset_role", "train"),
                 "fields": [item["object"]["field_ref"] for item in row["context_json"]["objects"]]}
                for row in rows if row["context_json"].get("application_origin", {}).get("workspace") == origin]

    def training_history(self, owner, study_id, scope_id):
        """只读同实施及准确采用范围的最近20次训练，预测不能混入历史。"""
        from .dataset_store import datasets
        from ..runtime.store import runs, models, run_view
        from ..training_report import training_record

        scope = datasets.c.content_json["training_scope"]["scope_id"].as_string()
        query = select(runs, models.c.model_id).join(datasets, datasets.c.dataset_id == runs.c.dataset_snapshot_id).outerjoin(
            models, models.c.run_id == runs.c.run_id).where(runs.c.study_id == study_id, runs.c.kind == "train",
                scope == str(scope_id) if scope_id else scope.is_(None)).order_by(runs.c.created_at.desc(), runs.c.run_id.desc()).limit(20)
        with self.store.transaction(owner) as tx:
            return [training_record(run_view(row), row["model_id"]) for row in tx.connection.execute(query).mappings()]
