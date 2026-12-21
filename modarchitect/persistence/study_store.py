# -*- coding: utf-8 -*-
# @Time    : 2026/11/18 22:25
# @Author  : Codex
# @File    : study_store.py
"""在既有行级授权事务中创建和读取不可变研究实例。"""

from contextlib import nullcontext
from datetime import date
from uuid import UUID

from sqlalchemy import insert, select

from ..contracts.enterprise.identity import VerifiedPrincipal
from ..contracts.identifiers import new_uuid7
from .design_store import DesignConflict, DesignStore
from .schema import studies, versions


class StudyStore:
    """研究实例绑定准确版本和作用范围。"""

    def __init__(self, store: DesignStore):
        """复用方案存储和可信主体事务。"""
        self.store = store

    def find_request(self, owner: VerifiedPrincipal, design_id: UUID, key: str) -> dict | None:
        """在原主体范围恢复同一实施请求已固定的版本，不随最新发布漂移。"""
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(select(studies).where(studies.c.design_id == design_id, studies.c.request_key == key)).mappings().one_or_none()
            return dict(row) if row is not None else None

    def create(self, owner: VerifiedPrincipal, design_id: UUID, version_id: UUID, key: str,
               context: dict, start: date, end: date, *, transaction=None) -> dict:
        """同一方案内的幂等键只可用于一个准确应用请求。"""
        if transaction is not None:
            self.store.validate_transaction(owner, transaction)
        with nullcontext(transaction) if transaction is not None else self.store.transaction(owner) as tx:
            tx.lock_design(design_id)
            previous = tx.connection.execute(select(studies).where(
                studies.c.design_id == design_id, studies.c.request_key == key,
            )).mappings().one_or_none()
            if previous is not None:
                if previous["context_json"]["request_sha256"] != context["request_sha256"]:
                    raise DesignConflict("Study request key refers to different inputs")
                return dict(previous)
            return dict(tx.connection.execute(insert(studies).values(
                study_id=new_uuid7(), design_id=design_id, design_version_id=version_id,
                request_key=key, context_json=context, observation_start=start, observation_end=end,
            ).returning(studies)).mappings().one())

    def read(self, owner: VerifiedPrincipal, study_id: UUID) -> dict:
        """只向所属主体返回固定应用上下文。"""
        return self.read_many(owner, (study_id,))[study_id]

    def read_many(self, owner: VerifiedPrincipal, study_ids: tuple[UUID, ...]) -> dict[UUID, dict]:
        """同一授权事务批取实施，任一成员缺失或被行权限过滤时整组拒绝。"""
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(select(studies).where(studies.c.study_id.in_(study_ids))).mappings()
            result = {row["study_id"]: dict(row) for row in rows}
        if result.keys() != set(study_ids):
            raise LookupError("Research study was not found")
        return result

    def applications(self, owner: VerifiedPrincipal, workspace: str | None) -> list[dict]:
        """企业会话沿原 RLS 列实例，个人入口额外限制来源工作区。"""
        from .study_loop_store import applications

        query = select(studies, applications.c.status.label("application_status"), applications.c.training_json,
                       applications.c.model_id, versions.c.version_name.label("source_version_name"),
                       versions.c.contract_json.label("version_contract")).join(
            versions, versions.c.design_version_id == studies.c.design_version_id,
        ).outerjoin(applications, applications.c.study_id == studies.c.study_id)
        if workspace is not None:
            query = query.where(studies.c.workspace == workspace)
        query = query.order_by(studies.c.created_at.desc(), studies.c.study_id).limit(201)
        with self.store.transaction(owner) as tx:
            return [dict(row) for row in tx.connection.execute(query).mappings()]
