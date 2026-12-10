# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:05
# @Author  : Codex
# @File    : collection_task_store.py
"""持久化研究实例的冻结采样计划、任务和人工观测验收回执。"""

from contextlib import nullcontext
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import insert, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import ProgrammingError

from ..contracts.enterprise.identity import VerifiedPrincipal
from ..contracts.identifiers import identity_sha256, new_uuid7
from ..collection_schedule import planned_growth_stage, manual_collection_window, record_business_date
from .base import DesignConflict
from .collection_catalog_store import CollectionCatalogUnavailable
from .collection_tables import applications, events, plans, submissions, tasks
from .design_store import DesignStore
from .shared_collection_tables import adoptions
from .shared_observation_reader import adopted_task, adopted_tasks, adoption_records


class CollectionTaskStore:
    """在已有企业作用域事务内读写采集链路。"""

    def __init__(self, store: DesignStore):
        """复用现有研究库与授权事务。"""
        self.store = store

    def plan(self, owner: VerifiedPrincipal, study_id: UUID) -> dict | None:
        """回读已冻结计划，允许该实例尚未确认安排。"""
        with self.store.transaction(owner) as tx:
            try:
                row = tx.connection.execute(select(plans).where(plans.c.study_id == study_id)).mappings().one_or_none()
            except ProgrammingError as exc:
                if getattr(exc.orig, "sqlstate", None) in {"42P01", "42501"}:
                    raise CollectionCatalogUnavailable("Collection plan storage is unavailable") from exc
                raise
            return dict(row) if row is not None else None

    def save_plan(self, owner: VerifiedPrincipal, study: dict, rules: list[dict], *, transaction=None) -> dict:
        """同一研究实例仅登记一个不可变计划，并发确认沿用首个计划。"""
        if transaction is not None:
            self.store.validate_transaction(owner, transaction)
        with nullcontext(transaction) if transaction is not None else self.store.transaction(owner) as tx:
            tx.lock_design(study["design_id"])
            lineage = {key: study[key] for key in ("study_id", "design_id", "design_version_id")}
            found = tx.connection.execute(select(plans).where(plans.c.study_id == study["study_id"])).mappings().one_or_none()
            if found is not None:
                return dict(found)
            return dict(tx.connection.execute(insert(plans).values(**lineage, rules=rules).returning(plans)).mappings().one())

    def create_task(self, owner: VerifiedPrincipal, plan: dict, rule_code: str, business_date: date, scope: dict,
                    *, unique_sample_per_date=False) -> dict:
        """用业务对象和日窗去重，拒绝相同任务的品种或作用域变更。"""
        with self.store.transaction(owner) as tx:
            tx.lock_design(plan["design_id"])
            identity = [rule_code, scope["object"], scope["point_ref"], business_date.isoformat()]
            if "sample_ref" in scope:
                identity.append(scope["sample_ref"])
            window = identity_sha256(identity)
            query = select(tasks).where(tasks.c.study_id == plan["study_id"], tasks.c.window_sha256 == window)
            found = tx.connection.execute(query).mappings().one_or_none()
            if found is not None:
                if found["scope"] != scope:
                    raise DesignConflict("Collection task window already uses a different scope")
                return dict(found)
            if unique_sample_per_date and scope.get("sample_ref"):
                previous = tx.connection.execute(select(tasks.c.scope).where(tasks.c.study_id == plan["study_id"],
                    tasks.c.rule_code == rule_code, tasks.c.business_date != business_date)).scalars()
                if any(all(row.get(key) == scope.get(key) for key in ("object", "point_ref", "sample_ref")) for row in previous):
                    raise ValueError("Destructive harvest cannot reuse the same sample_ref across different collection dates")
            event = None
            application = tx.connection.execute(select(applications.c.status).where(applications.c.study_id == plan["study_id"])).scalar_one_or_none()
            if application is not None:
                expected = {"rule_code": rule_code, "business_date": business_date.isoformat(),
                            "field_ref": scope["object"]["field_ref"], "point_ref": scope["point_ref"],
                            "sample_ref": scope.get("sample_ref"), "variety_no": scope["variety_no"]}
                event = tx.connection.execute(select(events).where(events.c.study_id == plan["study_id"],
                    events.c.kind == "manual", events.c.spec["request"].cast(JSONB).contains(expected)).with_for_update()).mappings().one_or_none()
                if application != "active" or event is None or event["status"] == "not_applicable":
                    raise ValueError("Collection task is outside the frozen applied calendar")
                if event["spec"]["rule"].get("growth_stages"):
                    if event["stage_json"] is not None:
                        if scope.get("growth_stage") != event["stage_json"]:
                            raise ValueError("Collection task differs from the calendar's observed-stage evidence")
                    else:
                        from .schema import studies

                        context = tx.connection.execute(select(studies.c.context_json).where(studies.c.study_id == plan["study_id"])).scalar_one()
                        planned = planned_growth_stage(context, event["spec"]["rule"], business_date)
                        if planned is None or scope.get("planned_growth_stage") != planned:
                            raise ValueError("Collection task requires a permitted frozen reference stage or observed-stage evidence")
            values = {"study_id": plan["study_id"], "rule_code": rule_code, "business_date": business_date,
                      "window_sha256": window, "task_id": new_uuid7(), "scope": scope}
            task = dict(tx.connection.execute(insert(tasks).values(**values).returning(tasks)).mappings().one())
            from .shared_collection_registration import link_task

            link_task(tx, plan, task, event["event_id"] if event is not None else None)
            if unique_sample_per_date:
                from .shared_collection_registration import reserve_legacy_specimen
                from .shared_collection_tables import task_links

                if tx.connection.execute(select(task_links.c.task_id).where(task_links.c.task_id == task["task_id"])).first() is None:
                    reserve_legacy_specimen(tx, plan, task)
            return task

    def task(self, owner: VerifiedPrincipal, study_id: UUID, task_id: UUID) -> tuple[dict, dict | None]:
        """原子读取同一实例下的任务与回执摘要。"""
        columns = (submissions.c.submission_id, submissions.c.created_at.label("submitted_at"))
        query = select(tasks, *columns).outerjoin(submissions, tasks.c.task_id == submissions.c.task_id).where(
            tasks.c.study_id == study_id, tasks.c.task_id == task_id,
        )
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(query).mappings().one_or_none()
            if row is None:
                raise LookupError("Collection task was not found")
            data = dict(row)
            receipt = {key: data.pop(key) for key in ("submission_id", "submitted_at")}
            if receipt["submission_id"] is None:
                adopted = adopted_task(tx, task_id)
                if adopted is not None:
                    receipt = {"submission_id": adopted["submission_id"], "submitted_at": adopted["created_at"]}
            return data, receipt if receipt["submission_id"] is not None else None

    def submission(self, owner: VerifiedPrincipal, study_id: UUID, submission_id: UUID) -> dict:
        """同一受权事务核对原回执和任务身份，返回最小可追溯记录并检查摘要。"""
        query = select(submissions.c.submission_id, submissions.c.study_id, submissions.c.task_id,
                       submissions.c.records, submissions.c.request_sha256, submissions.c.created_at,
                       tasks.c.rule_code, tasks.c.business_date, tasks.c.scope, tasks.c.window_sha256).join(
            tasks, (tasks.c.study_id == submissions.c.study_id) & (tasks.c.task_id == submissions.c.task_id),
        ).where(submissions.c.study_id == study_id, submissions.c.submission_id == submission_id)
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(query).mappings().one_or_none()
            shared = False
            if row is None:
                adopted = tx.connection.execute(select(adoptions).where(adoptions.c.study_id == study_id,
                    adoptions.c.submission_id == submission_id)).mappings().one_or_none()
                if adopted is None:
                    raise LookupError("Collection submission was not found")
                task = tx.connection.execute(select(tasks).where(tasks.c.study_id == study_id,
                    tasks.c.task_id == adopted["task_id"])).mappings().one()
                row = {**dict(task), **dict(adopted), "records": adoption_records(tx, adopted)}
                shared = True
            if identity_sha256(row["records"]) != row["request_sha256"]:
                raise DesignConflict("Persisted collection submission checksum differs")
            from .collection_archive_store import read_manual_archive

            frozen = tx.connection.execute(select(plans.c.rules).where(plans.c.study_id == study_id)).scalar_one()
            rule = next(item for item in frozen if item["rule_code"] == row["rule_code"])
            records = row["records"] if shared else read_manual_archive(tx.connection, rule, dict(row), dict(row))
            identity = [row["rule_code"], row["scope"]["object"], row["scope"]["point_ref"], row["business_date"].isoformat()]
            if "sample_ref" in row["scope"]:
                identity.append(row["scope"]["sample_ref"])
            if identity_sha256(identity) != row["window_sha256"]:
                raise DesignConflict("Persisted collection task window checksum differs")
            return {"submission_id": row["submission_id"], "study_id": row["study_id"],
                    "records": records, "sha256": row["request_sha256"], "created_at": row["created_at"],
                    "task": {"task_id": row["task_id"], "rule_code": row["rule_code"], "business_date": row["business_date"],
                             **{key: row["scope"][key] for key in ("object", "point_ref", "sample_ref", "variety_no",
                                                                   "sampling_geometry", "growth_stage", "planned_growth_stage")
                                if key in row["scope"]}}}

    def accepted(self, owner: VerifiedPrincipal, study_id: UUID, start: date, end: date,
                 *, require_complete_rules: tuple[str, ...] = ()) -> list[dict]:
        """一次查询核对必需任务与回执，避免未完成样本被内连接静默排除。"""
        plan = self.plan(owner, study_id)
        rules = {rule["rule_code"]: rule for rule in (plan or {}).get("rules", ())}
        lookback = max(((rule.get("completion_window") or {}).get("duration_days") or 1 for rule in rules.values()), default=1) - 1
        lower = start - timedelta(days=min(lookback, (start - date.min).days))
        query = select(tasks, submissions.c.submission_id, submissions.c.records, submissions.c.request_sha256).outerjoin(
            submissions, tasks.c.task_id == submissions.c.task_id,
        ).outerjoin(adoptions, tasks.c.task_id == adoptions.c.task_id).where(tasks.c.study_id == study_id, tasks.c.business_date.between(lower, end),
                or_(submissions.c.submission_id.is_not(None), adoptions.c.submission_id.is_not(None), tasks.c.rule_code.in_(require_complete_rules))).order_by(
            tasks.c.business_date, tasks.c.task_id,
        ).limit(1001)
        with self.store.transaction(owner) as tx:
            from .collection_archive_store import read_manual_archive

            rows = [dict(row) for row in tx.connection.execute(query).mappings()]
            shared = adopted_tasks(tx, [row["task_id"] for row in rows if row["records"] is None])
            for row in rows:
                if row["records"] is not None:
                    row["records"] = read_manual_archive(tx.connection, rules[row["rule_code"]], row, row)
                else:
                    adopted = shared.get(row["task_id"])
                    if adopted is not None:
                        row.update({key: adopted[key] for key in ("submission_id", "records", "request_sha256")})
        if len(rows) > 1000:
            raise ValueError("Select a smaller collection data window")
        result = []
        for raw in rows:
            row = dict(raw)
            rule = rules[row["rule_code"]]
            window = manual_collection_window(rule, row["business_date"])
            if row["business_date"] < start and (not window or window["end_date"] < start.isoformat()):
                continue
            if row["records"] is not None:
                row["records"] = [record for record in row["records"] if start <= record_business_date(rule, row["business_date"], record) <= end]
                if not row["records"]:
                    continue
            result.append(row)
        if any(row["submission_id"] is None for row in result):
            raise ValueError("Issued model collection tasks must be accepted before freezing the dataset")
        return result

    def submit(self, owner: VerifiedPrincipal, plan: dict, task: dict, key: str, records: list[dict]) -> dict:
        """保存唯一完整回执，重复提交不会覆盖已验收的原始证据。"""
        return self.submit_many(owner, plan, [(task, key, records)])[0]

    def submit_many(self, owner: VerifiedPrincipal, plan: dict, entries: list[tuple[dict, str, list[dict]]], *, preview: bool = False, transaction=None) -> list[dict]:
        """同一设计锁内先查全部冲突再入库，任一失败整批回滚；预检只读。"""
        results = []
        if transaction is not None:
            self.store.validate_transaction(owner, transaction)
        with nullcontext(transaction) if transaction is not None else self.store.transaction(owner) as tx:
            tx.lock_design(plan["design_id"])
            from .shared_collection_tables import task_links

            if tx.connection.execute(select(task_links.c.task_id).where(task_links.c.task_id.in_(
                    [task["task_id"] for task, _, _ in entries])).limit(1)).first() is not None:
                raise ValueError("Shared collection tasks require the common observation/adoption submission entry")
            for task, key, records in entries:
                digest = identity_sha256(records)
                found = tx.connection.execute(select(submissions).where(
                    submissions.c.study_id == task["study_id"], submissions.c.task_id == task["task_id"],
                )).mappings().one_or_none()
                if found is not None:
                    if found["request_key"] != key or found["request_sha256"] != digest:
                        raise DesignConflict("Collection task already has an accepted submission: %s" % task["task_id"])
                    results.append(dict(found))
                else:
                    results.append(None)
            if preview:
                return []
            for index, (task, key, records) in enumerate(entries):
                if results[index] is None:
                    results[index] = dict(tx.connection.execute(insert(submissions).values(
                        study_id=task["study_id"], task_id=task["task_id"], submission_id=new_uuid7(),
                        submitted_by=owner.subject, request_key=key, request_sha256=identity_sha256(records), records=records,
                    ).returning(submissions)).mappings().one())
                    from .collection_archive_store import persist_manual_archive

                    rule = next(row for row in plan["rules"] if row["rule_code"] == task["rule_code"])
                    persist_manual_archive(tx.connection, rule, task, results[index])
        return results

    def pending_tasks(self, owner: VerifiedPrincipal, study_id: UUID, rule_code: str, start: date, end: date) -> list[dict]:
        """只下载已下达未验收任务，有界查询且不代用户创建不存在的任务。"""
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(select(tasks).outerjoin(submissions, tasks.c.task_id == submissions.c.task_id)
                .outerjoin(adoptions, tasks.c.task_id == adoptions.c.task_id).where(
                tasks.c.study_id == study_id, tasks.c.rule_code == rule_code, tasks.c.business_date.between(start, end),
                submissions.c.task_id.is_(None), adoptions.c.task_id.is_(None),
            ).order_by(tasks.c.business_date, tasks.c.task_id).limit(501)).mappings().all()
        if len(rows) > 500:
            raise ValueError("Select at most 500 pending tasks per spreadsheet")
        return [dict(row) for row in rows]
