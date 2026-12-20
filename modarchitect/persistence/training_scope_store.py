# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:41
# @Author  : Codex
# @File    : training_scope_store.py
"""训练范围采用记录只追加，旧数据集引用原范围不随新成员漂移。"""

from uuid import UUID

from sqlalchemy import (Boolean, Column, DateTime, ForeignKey, Index, Integer, JSON, String, Table,
                        UniqueConstraint, Uuid, func, insert, select, update)
from sqlalchemy.dialects.postgresql import aggregate_order_by

from .schema import metadata
from .collection_tables import execution_index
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


memberships = Table("research_training_scope_members", metadata,
    Column("scope_id", ForeignKey(scopes.c.scope_id), primary_key=True),
    Column("study_id", ForeignKey("research_studies.study_id"), primary_key=True),
    Column("independent", Boolean, nullable=False),
    Column("position", Integer, nullable=False),
    UniqueConstraint("scope_id", "independent", "position"))
_MEMBER_LISTS = ("study_ids", "independent_test_study_ids")


def registered_scope(tx, study_id):
    """停刷或移出名单后仍保留登记，禁止借旧训练入口绕过。"""
    index = execution_index.c
    return tx.connection.scalar(select(index.overview_scope_id).where(index.study_id == study_id))


class TrainingScopeStore:
    """按实施行级授权读写训练采用记录。"""

    def __init__(self, store, registered_studies=frozenset()):
        """复用权威授权事务。"""
        self.store = store
        self.registered_studies = registered_studies

    @staticmethod
    def read_in(tx, study_id, scope_id=None):
        """同一条授权查询恢复两组有序成员，再校验完整签名。"""
        m = memberships.c
        groups = [
            select(func.array_agg(aggregate_order_by(m.study_id, m.position))).where(
                m.scope_id == scopes.c.scope_id, m.independent == bool(role)
            ).scalar_subquery().label(key) for role, key in enumerate(_MEMBER_LISTS)
        ]
        query = select(scopes, *groups).where(scopes.c.study_id == study_id)
        query = query.where(scopes.c.scope_id == scope_id) if scope_id else query.order_by(
            scopes.c.created_at.desc(), scopes.c.scope_id.desc()).limit(1)
        row = tx.connection.execute(query).mappings().one_or_none()
        if row is None:
            return None
        result = dict(row)
        for key in _MEMBER_LISTS:
            if ids := result.pop(key):
                result["scope_json"][key] = [str(value) for value in ids]
        if identity_sha256(result["scope_json"]) != row["scope_sha256"]:
            raise DesignConflict("Training scope checksum differs")
        return result

    @request_read
    def read(self, owner, study_id, scope_id=None):
        """可读取准确历史范围；未指定时读取最近一次明确采用。"""
        with self.store.transaction(owner) as tx:
            row = self.read_in(tx, study_id, scope_id)
        if scope_id and row is None:
            raise LookupError("Training scope was not found")
        return row

    def save(self, owner, study, content, expected_id):
        """锁定方案后校验乐观版本，重放同一采用不新增记录。"""
        digest = identity_sha256(content)
        with self.store.transaction(owner) as tx:
            tx.lock_design(study["design_id"])
            previous = self.read_in(tx, study["study_id"])
            if previous and previous["scope_sha256"] == digest:
                return self._register(tx, previous)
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
            saved = dict(tx.connection.execute(insert(scopes).values(scope_id=new_uuid7(), study_id=study["study_id"],
                scope_json={key: value for key, value in content.items() if key not in _MEMBER_LISTS},
                scope_sha256=digest, created_at=now()).returning(scopes)).mappings().one())
            tx.connection.execute(insert(memberships), [
                dict(scope_id=saved["scope_id"], study_id=UUID(value), independent=bool(role), position=index)
                for role, key in enumerate(_MEMBER_LISTS) for index, value in enumerate(content.get(key, ()))
            ])
            saved["scope_json"] = content
            return self._register(tx, saved)

    def _register(self, tx, scope):
        """仅受权业务采用启用调度。重放同一范围不改变输入代次。"""
        from ..cleaning import uses_cleaning_pipeline

        plan = (scope.get("scope_json") or {}).get("definition") or {}
        uses_cleaning = uses_cleaning_pipeline(plan)
        if (scope["study_id"] in self.registered_studies or uses_cleaning) and tx.principal.subject == "business_api":
            result = tx.connection.execute(update(execution_index).where(
                execution_index.c.study_id == scope["study_id"],
            ).values(overview_scope_id=scope["scope_id"], overview_after=now()))
            if not result.rowcount:
                if uses_cleaning:
                    from .base import owner_fields
                    from .collection_tables import applications
                    from .schema import studies

                    if tx.connection.scalar(
                        select(applications.c.study_id).where(applications.c.study_id == scope["study_id"]).limit(1)
                    ) is None:
                        design_id = tx.connection.scalar(
                            select(studies.c.design_id).where(studies.c.study_id == scope["study_id"])
                        )
                        tx.connection.execute(insert(applications).values(
                            study_id=scope["study_id"],
                            design_id=design_id,
                            request_sha256=scope["scope_sha256"],
                            settings_json={"mode": "observation_binding"},
                            status="active",
                            training_json={"status": "collecting_data"},
                        ))
                    tx.connection.execute(insert(execution_index).values(
                        study_id=scope["study_id"],
                        **owner_fields(tx.principal),
                        last_tick=now(),
                        overview_scope_id=scope["scope_id"],
                        overview_after=now(),
                    ))
                else:
                    raise DesignConflict("Study dispatch owner is missing")
        return scope

    def latest_run(self, owner, study_id, scope_id):
        """读取该准确范围最近训练，复用同一数据集的预测不得覆盖训练详情。"""
        from .dataset_store import datasets
        from ..runtime.store import runs, models

        query = select(runs.c.run_id, runs.c.dataset_snapshot_id, models.c.model_id).join(datasets, datasets.c.dataset_id == runs.c.dataset_snapshot_id).outerjoin(models, models.c.run_id == runs.c.run_id).where(
            runs.c.study_id == study_id, runs.c.kind == "train",
            datasets.c.training_scope_id == scope_id
        ).order_by(runs.c.created_at.desc(), runs.c.run_id.desc()).limit(1)
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(query).mappings().one_or_none()
            return dict(row) if row else None

    def candidates(self, owner, anchor):
        """仅列相同准确方案及工作区的受权实施，完整执行授权在采用时再次检查。"""
        from .schema import studies
        from .collection_tables import applications

        if (anchor.get("context_json") or {}).get("binding_mode") == "observations":
            query = select(studies).where(
                studies.c.design_id == anchor["design_id"], studies.c.design_version_id == anchor["design_version_id"])
        else:
            query = select(studies).join(applications, applications.c.study_id == studies.c.study_id).where(
                studies.c.design_id == anchor["design_id"], studies.c.design_version_id == anchor["design_version_id"])
        origin = anchor["context_json"].get("application_origin", {}).get("workspace")
        if hasattr(owner, "collection_study_id"):
            if owner.collection_study_id != anchor["study_id"]:
                raise LookupError("Training scope is outside this collection session")
            if not origin or owner.workspace_subject != origin:
                query = query.where(studies.c.study_id == anchor["study_id"])
        query = query.where(studies.c.workspace.is_not_distinct_from(origin))
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(query.order_by(studies.c.created_at.desc()).limit(101)).mappings().all()
        return [{"study_id": row["study_id"], "name": row["context_json"].get("business_context", {}).get("name", str(row["study_id"])),
                 "observation_start": row["observation_start"], "observation_end": row["observation_end"],
                 "dataset_role": row["context_json"].get("dataset_role", "train"),
                 "fields": [item["object"]["field_ref"] for item in row["context_json"]["objects"]]}
                for row in rows]

    def training_history(self, owner, study_id, scope_id):
        """只读同实施及准确采用范围的最近20次训练，预测不能混入历史。"""
        from .dataset_store import datasets
        from ..runtime.store import runs, models, run_view
        from ..training_report import training_record

        scope = datasets.c.training_scope_id
        query = select(runs, models.c.model_id).join(datasets, datasets.c.dataset_id == runs.c.dataset_snapshot_id).outerjoin(
            models, models.c.run_id == runs.c.run_id).where(runs.c.study_id == study_id, runs.c.kind == "train",
                scope == scope_id if scope_id else scope.is_(None)).order_by(runs.c.created_at.desc(), runs.c.run_id.desc()).limit(20)
        with self.store.transaction(owner) as tx:
            return [training_record(run_view(row), row["model_id"]) for row in tx.connection.execute(query).mappings()]
