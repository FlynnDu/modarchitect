# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 22:43
# @Author  : Codex
# @File    : manual_dispatch_store.py
"""维护手工日历物化的持久信号、短租期、落库进度投影和只读批量进度。"""

from datetime import date, timedelta

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..collection_schedule import planned_growth_stage
from .base import internal_principal, now
from .collection_tables import (
    applications,
    events,
    execution_index,
    progress_summaries,
    submissions,
)
from .schema import studies
from .shared_collection_tables import adoptions


def verify_manual_dispatch_runtime_role(engine):
    """新增状态列必须可维护，执行索引的身份字段仍禁止更新。"""
    with engine.connect() as connection:
        safe = connection.scalar(text("""SELECT count(*)=2 AND bool_and(
          has_column_privilege(current_user,'research_collection_execution_index',column_name,'UPDATE'))
          AND NOT (has_column_privilege(current_user,'research_collection_execution_index','source','UPDATE') OR has_column_privilege(current_user,'research_collection_execution_index','company_id','UPDATE') OR has_column_privilege(current_user,'research_collection_execution_index','subject','UPDATE'))
          FROM information_schema.columns WHERE table_schema='public'
          AND table_name='research_collection_execution_index'
          AND column_name IN ('manual_dispatch_after','manual_dispatch_attempts')"""))
    if not safe:
        raise RuntimeError("Manual collection dispatch migration or runtime column privileges are unsafe")


def verify_progress_summary_runtime_role(engine):
    """进度投影表强制启用RLS，运行角色仅能读写更新，不能删除或截断。"""
    with engine.connect() as connection:
        safe = connection.scalar(text("""SELECT count(*)=1 AND bool_and(
          c.relrowsecurity AND c.relforcerowsecurity AND NOT pg_has_role(c.relowner,'MEMBER')
          AND has_table_privilege(current_user,c.oid,'SELECT')
          AND has_table_privilege(current_user,c.oid,'INSERT')
          AND has_table_privilege(current_user,c.oid,'UPDATE')
          AND NOT has_table_privilege(current_user,c.oid,'DELETE,TRUNCATE'))
          FROM pg_class c WHERE c.oid='public.research_collection_progress_summaries'::regclass"""))
    if not safe:
        raise RuntimeError("Collection progress summary migration or runtime privileges are unsafe")


def _build_dispatch_view(row, *, total, issued, pending_count, awaiting, excluded):
    """复用统一状态口径，保持对外dispatch协议字段与历史完全一致。"""
    error = "manual_dispatch_unavailable" if row["manual_dispatch_attempts"] else None
    if pending_count and row["status"] != "active":
        error = "application_inactive"
    state = (
        "failed" if error and pending_count
        else "dispatching" if pending_count and row["manual_dispatch_after"] and row["manual_dispatch_after"] > now()
        else "pending" if pending_count
        else "waiting_stage" if awaiting
        else "completed"
    )
    return {
        "status": state,
        "total_manual_events": total,
        "issued_count": issued,
        "pending_executable_count": pending_count,
        "awaiting_stage_count": awaiting,
        "terminal_excluded_count": excluded,
        "last_error": {
            "code": error,
            "message": "采集任务下发暂不可用，请核查执行资格或稍后重试。",
        } if error else None,
    }


def _compute_live_study_counts(tx, study_ids):
    """按权威日历与回执计算精确进度，用于同事务回写或未回填行回退。"""
    excluded = events.c.status.in_(("not_applicable", "superseded"))
    issued_cond = and_(events.c.task_id.is_not(None), ~excluded)
    pending_cond = and_(events.c.task_id.is_(None), ~excluded)
    completed_cond = and_(
        issued_cond,
        or_(submissions.c.task_id.is_not(None), adoptions.c.task_id.is_not(None)),
    )
    candidates = func.json_agg(
        func.json_build_object("business_date", events.c.business_date, "rule", events.c.spec["rule"])
    ).filter(
        and_(
            pending_cond,
            events.c.stage_json.is_(None),
            events.c.spec["rule"]["growth_stages"].as_json().is_not(None),
        )
    )
    aggregate = (
        select(
            events.c.study_id,
            func.count().label("total"),
            func.count().filter(issued_cond).label("issued"),
            func.count().filter(completed_cond).label("completed"),
            func.count().filter(excluded).label("excluded"),
            func.count().filter(pending_cond).label("pending"),
            candidates.label("stages"),
        )
        .select_from(
            events.outerjoin(submissions, submissions.c.task_id == events.c.task_id)
            .outerjoin(adoptions, adoptions.c.task_id == events.c.task_id)
        )
        .where(events.c.study_id.in_(study_ids), events.c.kind == "manual")
        .group_by(events.c.study_id)
        .subquery()
    )
    query = (
        select(
            applications.c.study_id,
            studies.c.context_json,
            aggregate.c.total,
            aggregate.c.issued,
            aggregate.c.completed,
            aggregate.c.excluded,
            aggregate.c.pending,
            aggregate.c.stages,
        )
        .join(studies, studies.c.study_id == applications.c.study_id)
        .outerjoin(aggregate, aggregate.c.study_id == applications.c.study_id)
        .where(applications.c.study_id.in_(study_ids))
    )
    rows = tx.connection.execute(query).mappings().all()
    out = {}
    for row in rows:
        awaiting = sum(
            bool(item["rule"].get("growth_stages"))
            and planned_growth_stage(
                row["context_json"],
                item["rule"],
                date.fromisoformat(item["business_date"]),
            )
            is None
            for item in (row["stages"] or [])
        )
        total = int(row["total"] or 0)
        issued = int(row["issued"] or 0)
        completed = int(row["completed"] or 0)
        excluded_count = int(row["excluded"] or 0)
        pending_count = int(row["pending"] or 0) - awaiting
        out[row["study_id"]] = {
            "study_id": row["study_id"],
            "total_manual_events": total,
            "issued_count": issued,
            "completed_count": completed,
            "pending_executable_count": pending_count,
            "awaiting_stage_count": awaiting,
            "terminal_excluded_count": excluded_count,
        }
    return out


def sync_progress_summary_in(tx, study_ids):
    """在当前RLS写事务内同步更新可见研究的落库进度投影，绝不越权或绕过RLS。"""
    ids = tuple(dict.fromkeys([study_ids] if not isinstance(study_ids, (list, tuple, set)) else study_ids))
    if not ids:
        return
    computed = _compute_live_study_counts(tx, ids)
    if not computed:
        return
    instant = now()
    values = [{**row, "updated_at": instant} for row in computed.values()]
    stmt = pg_insert(progress_summaries).values(values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[progress_summaries.c.study_id],
        set_={
            "total_manual_events": stmt.excluded.total_manual_events,
            "issued_count": stmt.excluded.issued_count,
            "completed_count": stmt.excluded.completed_count,
            "pending_executable_count": stmt.excluded.pending_executable_count,
            "awaiting_stage_count": stmt.excluded.awaiting_stage_count,
            "terminal_excluded_count": stmt.excluded.terminal_excluded_count,
            "updated_at": stmt.excluded.updated_at,
        },
    )
    tx.connection.execute(stmt)


class ManualDispatchStore:
    """只从受信索引恢复身份，所有研究操作仍在原主体RLS事务内。"""

    def __init__(self, store):
        """复用研究存储与连接池。"""
        self.store = store

    def request_in(self, tx, study_id, *, wake=False):
        """阶段变化替换令牌使旧ACK失效，避免扫描结束与阶段确认之间丢唤醒。"""
        query = update(execution_index).where(execution_index.c.study_id == study_id)
        if not wake:
            query = query.where(execution_index.c.manual_dispatch_after.is_(None))
        tx.connection.execute(query.values(manual_dispatch_after=now(),
                manual_dispatch_attempts=0))

    def request(self, owner, study_id):
        """准确重放可恢复历史信号，停用研究不可被重放重新执行。"""
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(select(applications).where(applications.c.study_id == study_id)).mappings().one()
            tx.lock_design(row["design_id"])
            if row["status"] == "active":
                self.request_in(tx, study_id)

    def claim(self):
        """短事务独占一次有界物化，租期超时后可被其他进程恢复。"""
        instant = now()
        with self.store.engine.begin() as connection:
            row = connection.execute(select(execution_index).where(execution_index.c.manual_dispatch_after <= instant)
                .order_by(execution_index.c.manual_dispatch_after, execution_index.c.study_id)
                .limit(1).with_for_update(skip_locked=True)).mappings().one_or_none()
            if row is None:
                return None
            lease = instant + timedelta(seconds=30)
            connection.execute(update(execution_index).where(execution_index.c.study_id == row["study_id"])
                .values(manual_dispatch_after=lease))
        return internal_principal(row), row["study_id"], lease

    def finish(self, owner, study_id, lease, *, more=False, failed=False):
        """只完成当前租期；状态失败保留退避，迟到响应不清除新领取。"""
        with self.store.transaction(owner) as tx:
            tx.connection.execute(select(applications.c.study_id).where(applications.c.study_id == study_id)).scalar_one()
            values = {"manual_dispatch_after": now() if more else None,
                      "manual_dispatch_attempts": 0}
            if failed:
                attempts = tx.connection.execute(select(execution_index.c.manual_dispatch_attempts)
                    .where(execution_index.c.study_id == study_id)).scalar_one()
                values.update(manual_dispatch_after=now() + timedelta(seconds=min(300, 5 * 2 ** min(attempts, 6))),
                              manual_dispatch_attempts=attempts + 1)
            tx.connection.execute(update(execution_index).where(execution_index.c.study_id == study_id,
                execution_index.c.manual_dispatch_after == lease).values(**values))

    def progress(self, owner, study_ids):
        """优先单次主键直读落库进度投影，零扫描日历表；仅对缺失历史投影行回退实时计算。"""
        if not study_ids:
            return {}
        query = (
            select(
                applications.c.study_id,
                applications.c.status,
                execution_index.c.manual_dispatch_after,
                execution_index.c.manual_dispatch_attempts,
                progress_summaries.c.study_id.label("summary_study_id"),
                progress_summaries.c.total_manual_events,
                progress_summaries.c.issued_count,
                progress_summaries.c.pending_executable_count,
                progress_summaries.c.awaiting_stage_count,
                progress_summaries.c.terminal_excluded_count,
            )
            .join(execution_index, execution_index.c.study_id == applications.c.study_id)
            .outerjoin(progress_summaries, progress_summaries.c.study_id == applications.c.study_id)
            .where(applications.c.study_id.in_(study_ids))
        )
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(query).mappings().all()
            missing_ids = [row["study_id"] for row in rows if row["summary_study_id"] is None]
            fallback = _compute_live_study_counts(tx, missing_ids) if missing_ids else {}
        result = {}
        for row in rows:
            sid = row["study_id"]
            if row["summary_study_id"] is not None:
                result[sid] = _build_dispatch_view(
                    row,
                    total=int(row["total_manual_events"]),
                    issued=int(row["issued_count"]),
                    pending_count=int(row["pending_executable_count"]),
                    awaiting=int(row["awaiting_stage_count"]),
                    excluded=int(row["terminal_excluded_count"]),
                )
            else:
                counts = fallback[sid]
                result[sid] = _build_dispatch_view(
                    row,
                    total=counts["total_manual_events"],
                    issued=counts["issued_count"],
                    pending_count=counts["pending_executable_count"],
                    awaiting=counts["awaiting_stage_count"],
                    excluded=counts["terminal_excluded_count"],
                )
        return result

    def collection_summary(self, owner, study_ids):
        """O(1) 批量直读落库采集完成统计（含 completed_count），供外层列表概览复用。"""
        if not study_ids:
            return {}
        query = (
            select(
                applications.c.study_id,
                progress_summaries.c.study_id.label("summary_study_id"),
                progress_summaries.c.total_manual_events,
                progress_summaries.c.issued_count,
                progress_summaries.c.completed_count,
                progress_summaries.c.pending_executable_count,
                progress_summaries.c.awaiting_stage_count,
                progress_summaries.c.terminal_excluded_count,
                progress_summaries.c.updated_at,
            )
            .outerjoin(progress_summaries, progress_summaries.c.study_id == applications.c.study_id)
            .where(applications.c.study_id.in_(study_ids))
        )
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(query).mappings().all()
            missing_ids = [row["study_id"] for row in rows if row["summary_study_id"] is None]
            fallback = _compute_live_study_counts(tx, missing_ids) if missing_ids else {}
        out = {}
        for row in rows:
            sid = row["study_id"]
            if row["summary_study_id"] is not None:
                out[sid] = {
                    "total_manual_events": int(row["total_manual_events"]),
                    "issued_count": int(row["issued_count"]),
                    "completed_count": int(row["completed_count"]),
                    "pending_executable_count": int(row["pending_executable_count"]),
                    "awaiting_stage_count": int(row["awaiting_stage_count"]),
                    "terminal_excluded_count": int(row["terminal_excluded_count"]),
                    "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
                }
            else:
                counts = fallback[sid]
                out[sid] = {
                    "total_manual_events": counts["total_manual_events"],
                    "issued_count": counts["issued_count"],
                    "completed_count": counts["completed_count"],
                    "pending_executable_count": counts["pending_executable_count"],
                    "awaiting_stage_count": counts["awaiting_stage_count"],
                    "terminal_excluded_count": counts["terminal_excluded_count"],
                    "updated_at": None,
                }
        return out
