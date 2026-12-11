# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 22:43
# @Author  : Codex
# @File    : manual_dispatch_store.py
"""维护手工日历物化的持久信号、短租期和只读批量进度。"""

from datetime import date, timedelta

from sqlalchemy import and_, func, select, text, update

from ..collection_schedule import planned_growth_stage
from .base import internal_principal, now
from .collection_tables import applications, events, execution_index
from .schema import studies


def verify_manual_dispatch_runtime_role(engine):
    """新增状态列必须可维护，执行索引的身份字段仍禁止更新。"""
    with engine.connect() as connection:
        safe = connection.scalar(text("""SELECT count(*)=3 AND bool_and(
          has_column_privilege(current_user,'research_collection_execution_index',column_name,'UPDATE'))
          AND NOT has_column_privilege(current_user,'research_collection_execution_index','owner_json','UPDATE')
          FROM information_schema.columns WHERE table_schema='public'
          AND table_name='research_collection_execution_index'
          AND column_name IN ('manual_dispatch_after','manual_dispatch_attempts','manual_dispatch_error')"""))
    if not safe:
        raise RuntimeError("Manual collection dispatch migration or runtime column privileges are unsafe")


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
                manual_dispatch_attempts=0, manual_dispatch_error=None))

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
        return internal_principal(row["owner_json"]), row["study_id"], lease

    def finish(self, owner, study_id, lease, *, more=False, error=None):
        """只完成当前租期；状态失败保留退避，迟到响应不清除新领取。"""
        with self.store.transaction(owner) as tx:
            tx.connection.execute(select(applications.c.study_id).where(applications.c.study_id == study_id)).scalar_one()
            values = {"manual_dispatch_after": now() if more else None,
                      "manual_dispatch_attempts": 0, "manual_dispatch_error": None}
            if error:
                attempts = tx.connection.execute(select(execution_index.c.manual_dispatch_attempts)
                    .where(execution_index.c.study_id == study_id)).scalar_one()
                values.update(manual_dispatch_after=now() + timedelta(seconds=min(300, 5 * 2 ** min(attempts, 6))),
                              manual_dispatch_attempts=attempts + 1, manual_dispatch_error=error)
            tx.connection.execute(update(execution_index).where(execution_index.c.study_id == study_id,
                execution_index.c.manual_dispatch_after == lease).values(**values))

    def progress(self, owner, study_ids):
        """一次聚合全部成员；阶段候选在内存复用权威规则，不增加逐任务SQL。"""
        if not study_ids:
            return {}
        excluded = events.c.status.in_(("not_applicable", "superseded"))
        pending = and_(events.c.task_id.is_(None), ~excluded)
        candidates = func.json_agg(func.json_build_object("business_date", events.c.business_date,
            "rule", events.c.spec["rule"])).filter(and_(pending, events.c.stage_json.is_(None),
                events.c.spec["rule"]["growth_stages"].as_json().is_not(None)))
        aggregate = select(events.c.study_id, func.count().label("total"),
            func.count().filter(and_(events.c.task_id.is_not(None), ~excluded)).label("issued"),
            func.count().filter(excluded).label("excluded"), func.count().filter(pending).label("pending"),
            candidates.label("stages")).where(events.c.study_id.in_(study_ids), events.c.kind == "manual").group_by(events.c.study_id).subquery()
        query = select(applications.c.study_id, applications.c.status, studies.c.context_json,
            execution_index.c.manual_dispatch_after, execution_index.c.manual_dispatch_error,
            aggregate.c.total, aggregate.c.issued, aggregate.c.excluded, aggregate.c.pending, aggregate.c.stages
        ).join(studies, studies.c.study_id == applications.c.study_id).join(execution_index,
            execution_index.c.study_id == applications.c.study_id).outerjoin(aggregate,
            aggregate.c.study_id == applications.c.study_id).where(applications.c.study_id.in_(study_ids))
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(query).mappings().all()
        result = {}
        for row in rows:
            awaiting = sum(bool(item["rule"].get("growth_stages")) and planned_growth_stage(
                row["context_json"], item["rule"], date.fromisoformat(item["business_date"])) is None
                for item in row["stages"] or [])
            pending_count = (row["pending"] or 0) - awaiting
            error = row["manual_dispatch_error"]
            if pending_count and row["status"] != "active":
                error = "application_inactive"
            state = ("failed" if error and pending_count else "dispatching" if pending_count and
                row["manual_dispatch_after"] and row["manual_dispatch_after"] > now() else "pending" if pending_count else
                "waiting_stage" if awaiting else "completed")
            result[row["study_id"]] = {"status": state, "total_manual_events": row["total"] or 0,
                "issued_count": row["issued"] or 0, "pending_executable_count": pending_count,
                "awaiting_stage_count": awaiting, "terminal_excluded_count": row["excluded"] or 0,
                "last_error": {"code": error, "message": "采集任务下发暂不可用，请核查执行资格或稍后重试。"} if error else None}
        return result
