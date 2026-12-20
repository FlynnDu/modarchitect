# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 12:29
# @Author  : Codex
# @File    : overview_store.py
"""当前研究结果与刷新租约共用一行。已冻结的历史始终独立保存。"""

from sqlalchemy import (
    BigInteger, CheckConstraint, Column, Computed, DateTime, ForeignKey, Index, JSON, String, Table, Uuid,
    case, func, or_, select, text, update,
)
from sqlalchemy.dialects.postgresql import insert

from ..contracts.identifiers import identity_sha256, new_uuid7
from ..published_overview import OverviewVersion, PublishedOverview
from .schema import metadata
from .wide_table import material_link, persist_content

current = Table(
    "research_dataset_overviews", metadata,
    Column("study_id", ForeignKey("research_studies.study_id"), primary_key=True),
    Column("generation", BigInteger, nullable=False),
    Column("scope_sha256", String(64), nullable=False),
    Column("input_sha256", String(64), nullable=False),
    Column("requested_at", DateTime(timezone=True), nullable=False),
    Column("valid_until", DateTime(timezone=True), nullable=False),
    Column("lease_id", Uuid),
    Column("lease_until", DateTime(timezone=True)),
    Column("as_of", DateTime(timezone=True)),
    *material_link(),
    Column("request_key", String(128), Computed("summary_json ->> 'request_key'", persisted=True)),
    Column("content_json", JSON(none_as_null=True)),
    Column("summary_json", JSON(none_as_null=True)),
    Column("last_published", JSON(none_as_null=True)),
    Column("summary_sha256", String(64)),
    CheckConstraint("generation > 0 AND valid_until > requested_at", name="ck_overview_version"),
    CheckConstraint("(lease_id IS NULL) = (lease_until IS NULL)", name="ck_overview_lease"),
    CheckConstraint("scope_sha256 ~ '^[a-f0-9]{64}$' AND input_sha256 ~ '^[a-f0-9]{64}$' "
                    "AND summary_sha256 ~ '^[a-f0-9]{64}$'", name="ck_overview_hashes"),
    CheckConstraint("(as_of IS NULL AND summary_json IS NULL AND summary_sha256 IS NULL AND content_json IS NULL) "
                    "OR (as_of < valid_until AND as_of IS NOT NULL AND summary_json IS NOT NULL "
                    "AND summary_sha256 IS NOT NULL AND lease_id IS NULL)", name="ck_overview_publication"),
    schema="dataset",
)
c = current.c
Index("ix_overview_pending", c.requested_at, c.study_id, postgresql_where=c.as_of.is_(None))


def verify_runtime_role(engine, *, study_inputs=False) -> None:
    """仅安装概览时要求新表已迁移且强制行隔离。"""
    with engine.connect() as connection:
        safe = connection.scalar(text("""SELECT relrowsecurity AND relforcerowsecurity
            AND NOT pg_has_role(relowner, 'MEMBER') AND has_table_privilege(oid,'SELECT')
            AND has_table_privilege(oid,'INSERT') AND has_table_privilege(oid,'UPDATE')
            AND NOT has_table_privilege(oid,'DELETE,TRUNCATE')
            FROM pg_class WHERE oid=to_regclass('dataset.research_dataset_overviews')"""))
        if study_inputs:
            safe = safe and connection.scalar(text("""SELECT relrowsecurity AND relforcerowsecurity
                AND NOT pg_has_role(relowner,'MEMBER') AND has_table_privilege(oid,'SELECT')
                AND has_table_privilege(oid,'INSERT') AND NOT has_table_privilege(oid,'UPDATE,DELETE,TRUNCATE')
                AND NOT (has_column_privilege('research_collection_execution_index','source','UPDATE') OR has_column_privilege('research_collection_execution_index','company_id','UPDATE') OR has_column_privilege('research_collection_execution_index','subject','UPDATE'))
                AND (SELECT bool_and(has_column_privilege('research_collection_execution_index',col,'UPDATE'))
                     FROM unnest(ARRAY['input_revision','overview_scope_id','overview_after']) AS col)
                FROM pg_class WHERE oid=to_regclass('public.research_collection_revisions')"""))
    if not safe:
        raise RuntimeError("Current overview migration or runtime privileges are unsafe")


def request(tx, target) -> bool:
    """事件与失效原子提交。同代重放不会抹掉租约或已发布结果。"""
    version = target.version
    values = dict(generation=version.generation, scope_sha256=version.scope_sha256,
                  input_sha256=version.input_sha256, requested_at=func.clock_timestamp(),
                  valid_until=target.valid_until)
    if target.members and target.summary_row and target.summary_row["generation"] == version.generation:
        # 已结束季次在每日重新核验后续期。同日重放不写库，不改构建时刻或材料。
        if target.summary_row["valid_until"] < target.valid_until:
            tx.connection.execute(update(current).where(
                c.study_id == target.study_id, c.generation == version.generation,
                c.scope_sha256 == version.scope_sha256, c.input_sha256 == version.input_sha256,
                c.as_of.is_not(None), c.valid_until < target.valid_until,
            ).values(valid_until=target.valid_until, requested_at=func.clock_timestamp()))
        return False
    # 只保留上次成功的小摘要，不能拿它提交训练或跨采用范围回显。
    previous = case(
        (c.scope_sha256 != version.scope_sha256, None),
        (c.as_of.is_(None), c.last_published),
        else_=func.json_build_object("generation", c.generation, "as_of", c.as_of,
                                     "summary", c.summary_json, "sha256", c.summary_sha256),
    )
    statement = insert(current).values(study_id=target.study_id, **values)
    return tx.connection.scalar(statement.on_conflict_do_update(
        index_elements=[c.study_id], where=c.generation < version.generation,
        set_={**values, "last_published": previous, "lease_id": None, "lease_until": None, "as_of": None,
              "summary_json": None, "summary_sha256": None, "content_json": None, "material_id": None, "evidence_sha256": None},
    ).returning(c.study_id)) is not None


def claim(tx, lease, study_id=None):
    """有序跳过已锁行。工作进程中断后，过期租约可由同一受权队列重新领取。"""
    instant = func.statement_timestamp()
    first = select(c.study_id).where(
        c.as_of.is_(None), c.valid_until > instant, or_(c.lease_until.is_(None), c.lease_until <= instant),
    ).order_by(c.requested_at, c.study_id).limit(1).with_for_update(skip_locked=True)
    if study_id is not None:
        first = first.where(c.study_id == study_id)
    return tx.connection.execute(update(current).where(c.study_id == first.scalar_subquery()).values(
        lease_id=new_uuid7(), lease_until=instant + lease,
    ).returning(c.study_id, c.generation, c.input_sha256, c.scope_sha256, c.valid_until, c.lease_id)
    ).mappings().one_or_none()


def publish(tx, job, as_of, content, summary) -> bool:
    """在发布事务中比较代次与本次租约。材料和摘要同时生效，迟到回执无副作用。"""
    # 租约在大批写入中途过期时，连同本批新增宽表一起撤销。
    with tx.connection.begin_nested() as batch:
        link = persist_content(tx.connection, job["study_id"], content)
        published = tx.connection.scalar(update(current).where(
            c.study_id == job["study_id"], c.generation == job["generation"], c.lease_id == job["lease_id"],
            c.lease_until > func.clock_timestamp(), c.valid_until > func.clock_timestamp(),
        ).values(as_of=as_of, last_published=None, **link,
                 summary_json=summary, summary_sha256=identity_sha256(summary),
                 lease_id=None, lease_until=None).returning(c.study_id))
        if published is None:
            batch.rollback()
            return False
        from .asset_sync_store import enqueue_delivery

        summary_sha = identity_sha256(summary)
        enqueue_delivery(
            tx.connection,
            company_source=tx.principal.company.source,
            company_id=tx.principal.company.company_id,
            topic="dataset.overview",
            idempotency_key=f"overview:{job['study_id']}:g{job['generation']}",
            payload={
                "study_id": str(job["study_id"]),
                "entity_info_id": 0,
                "generation": int(job["generation"]),
                "summary": summary,
                "summary_sha256": summary_sha,
                "as_of": as_of.isoformat() if hasattr(as_of, "isoformat") else str(as_of),
                "valid_until": (
                    job["valid_until"].isoformat()
                    if hasattr(job["valid_until"], "isoformat")
                    else str(job["valid_until"])
                ),
            },
        )
        return True


def projection(tx, study_id, *, design_id=None):
    """只取小摘要。需显示提交资格时，复用已经授权的方案主键核对同输入运行。"""
    query = select(c.generation, c.scope_sha256, c.input_sha256, c.as_of, c.valid_until,
                   c.summary_json, c.summary_sha256, c.requested_at).where(c.study_id == study_id)
    if design_id is not None:
        from ..runtime.store import runs

        query = query.add_columns(runs.c.status.label("run_status")).outerjoin(runs, (
            (runs.c.design_id == design_id) & (runs.c.study_id == c.study_id) & (runs.c.kind == "train")
            & (runs.c.request_key == c.request_key)
        ))
    return tx.connection.execute(query).mappings().one_or_none()


def read(tx, study_id, scope_sha256):
    """独立读取一份已授权范围的摘要。"""
    return from_projection(tx, scope_sha256, projection(tx, study_id))


def from_projection(tx, scope_sha256, row):
    """版本解析已读过当前代时复用该行，包括未命中的结果。"""
    if row is None or row["scope_sha256"] != scope_sha256 or row["as_of"] is None:
        return None
    version = OverviewVersion(tx.principal.company, scope_sha256, row["input_sha256"], row["generation"])
    return PublishedOverview(version, row["as_of"], row["valid_until"], row["summary_json"], row["summary_sha256"])
