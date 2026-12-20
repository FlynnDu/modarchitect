# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:05
# @Author  : Codex
# @File    : collection_task_store.py
"""持久化研究实例的冻结采样计划、任务和人工观测验收回执。"""

from contextlib import nullcontext
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import Uuid, column, func, insert, or_, select, tuple_, update, values
from sqlalchemy.exc import ProgrammingError

from ..contracts.enterprise.identity import VerifiedPrincipal
from ..contracts.identifiers import identity_sha256, new_uuid7
from ..contracts.research.collection_application import MAX_CALENDAR_OCCURRENCES
from ..collection_schedule import planned_growth_stage, manual_collection_window, record_business_date
from .base import DesignConflict
from .collection_catalog_store import CollectionCatalogUnavailable
from .collection_tables import applications, events, plans, revisions, submissions, tasks
from .design_store import DesignStore
from .shared_collection_tables import adoptions
from .shared_observation_reader import adopted_task, adoption_records, adoption_records_batch


ACCEPTED_BATCH = 1_000


def _specimen_identity(row):
    """保留原研究内破坏性样本去重的完整对象和点位身份。"""
    scope = row["scope"]
    return identity_sha256([row["rule_code"], scope["object"], scope["point_ref"], scope.get("sample_ref")])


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
        return self.create_tasks(owner, plan, [(rule_code, business_date, scope, unique_sample_per_date)])[0]

    def create_tasks(self, owner, plan, entries, *, context=None, link_calendar=False, event_ids=None):
        """同一短事务核对全部窗口、物候和破坏性样本，批量写任务及共享关联。"""
        from .schema import studies
        from .shared_collection_registration import link_tasks, require_legacy_dispatch

        if not entries:
            return []
        with self.store.transaction(owner) as tx:
            tx.lock_design(plan["design_id"])
            prepared = []
            for rule_code, business_date, scope, unique in entries:
                identity = [rule_code, scope["object"], scope["point_ref"], business_date.isoformat()]
                if "sample_ref" in scope:
                    identity.append(scope["sample_ref"])
                prepared.append({"rule_code": rule_code, "business_date": business_date,
                    "scope": scope, "window_sha256": identity_sha256(identity), "unique": unique})
            found = {row["window_sha256"]: dict(row) for row in tx.connection.execute(select(tasks).where(
                tasks.c.study_id == plan["study_id"], tasks.c.window_sha256.in_([row["window_sha256"] for row in prepared]))).mappings()}
            application = tx.connection.execute(select(applications.c.status).where(applications.c.study_id == plan["study_id"])).scalar_one_or_none()
            calendar = {}
            if application is not None:
                query = select(events).where(events.c.study_id == plan["study_id"],
                        events.c.kind == "manual", events.c.business_date.in_([row["business_date"] for row in prepared]),
                        events.c.rule_code.in_([row["rule_code"] for row in prepared]))
                if event_ids is not None:
                    query = query.where(events.c.event_id.in_(event_ids))
                for event in tx.connection.execute(query.order_by(events.c.event_id).with_for_update()).mappings():
                    request = event["spec"]["request"]
                    key = tuple(request.get(key) for key in ("rule_code", "business_date", "field_ref", "point_ref", "sample_ref", "variety_no"))
                    if key in calendar:
                        raise DesignConflict("Collection calendar contains an ambiguous task window")
                    calendar[key] = event
                if context is None:
                    context = tx.connection.execute(select(studies.c.context_json).where(studies.c.study_id == plan["study_id"])).scalar_one()
            destructive_rules = {row["rule_code"] for row in prepared if row["unique"]}
            specimens = {}
            if destructive_rules:
                for row in tx.connection.execute(select(tasks.c.rule_code, tasks.c.business_date, tasks.c.scope).where(
                        tasks.c.study_id == plan["study_id"], tasks.c.rule_code.in_(destructive_rules))).mappings():
                    specimens[_specimen_identity(row)] = row["business_date"]
            new, links, results, transitions = {}, [], [], []
            for row in prepared:
                scope, day = row["scope"], row["business_date"]
                key = (row["rule_code"], day.isoformat(), scope["object"]["field_ref"], scope["point_ref"], scope.get("sample_ref"), scope["variety_no"])
                event = calendar.get(key)
                task = found.get(row["window_sha256"]) or new.get(row["window_sha256"])
                if task is not None and task["scope"] != scope:
                    raise DesignConflict("Collection task window already uses a different scope")
                if application is not None:
                    if application != "active" or event is None or event["status"] in {"not_applicable", "superseded"}:
                        raise ValueError("Collection task is outside the frozen applied calendar")
                    if event["spec"]["rule"].get("growth_stages"):
                        if event["stage_json"] is not None:
                            if scope.get("growth_stage") != event["stage_json"]:
                                raise ValueError("Collection task differs from the calendar's observed-stage evidence")
                        else:
                            planned = planned_growth_stage(context, event["spec"]["rule"], day)
                            if planned is None or scope.get("planned_growth_stage") != planned:
                                raise ValueError("Collection task requires a permitted frozen reference stage or observed-stage evidence")
                if row["unique"] and scope.get("sample_ref"):
                    identity = _specimen_identity(row)
                    if identity in specimens and specimens[identity] != day:
                        raise ValueError("Destructive harvest cannot reuse the same sample_ref across different collection dates")
                    specimens[identity] = day
                if task is None:
                    task = {key: row[key] for key in ("rule_code", "business_date", "scope", "window_sha256")}
                    task.update(study_id=plan["study_id"], task_id=new_uuid7())
                    new[row["window_sha256"]] = task
                if event is not None:
                    if event["task_id"] not in (None, task["task_id"]):
                        raise DesignConflict("Calendar event already uses different execution evidence")
                    transitions.append({"target_event": event["event_id"], "linked_task": task["task_id"]})
                links.append((task, event["event_id"] if event is not None else None))
                results.append(task)
            if new:
                # 旧日历已登记的成员会跳过共享登记器，物化前也须核对独占地块。
                if application is not None:
                    require_legacy_dispatch(context)
                saved = {row["window_sha256"]: dict(row) for row in tx.connection.execute(insert(tasks).returning(tasks), list(new.values())).mappings()}
                for row in results:
                    if row["window_sha256"] in saved:
                        row.update(saved[row["window_sha256"]])
            link_tasks(tx, plan, links)
            if link_calendar and transitions:
                linked = values(column("event", Uuid), column("task", Uuid), name="linked").data(
                    [(row["target_event"], row["linked_task"]) for row in transitions])
                tx.connection.execute(update(events).where(events.c.study_id == plan["study_id"],
                    events.c.event_id == linked.c.event).values(task_id=linked.c.task, status="issued"))
                from .manual_dispatch_store import sync_progress_summary_in

                sync_progress_summary_in(tx, plan["study_id"])
            return results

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

    @staticmethod
    def latest_revisions(tx, submissions, cutoff=None):
        """列表和构表共用逐原件、逐字段的可用时点规则。"""
        c = revisions.c
        keys = (c.submission_id, c.observation_id, c.field_code)
        versions = select(*keys, func.max(c.revision)).where(c.submission_id.in_(submissions),
            c.available_at <= (cutoff or func.statement_timestamp())).group_by(*keys)
        latest = select(revisions).where(tuple_(*keys, c.revision).in_(versions))
        return tx.connection.execute(latest).mappings()

    @classmethod
    def apply_revisions(cls, tx, rows, cutoff=None):
        """批量选截止时已可用的最高版，再判作废。原始回执及历史快照均不改写。"""
        adopted = {row["submission_id"]: row for row in rows if row["records"]
                   and row["records"][0].get("source_observation_id")}
        if not adopted:
            return
        for change in cls.latest_revisions(tx, adopted, cutoff):
            row = adopted[change["submission_id"]]
            if not row["records"]:
                continue
            record = row["records"][0]
            code = change["field_code"]
            if (len(row["records"]) != 1 or row["study_id"] != change["study_id"]
                    or record["source_observation_id"] != str(change["observation_id"])
                    or code not in record["source_fields"]):
                raise DesignConflict("Observation revision does not match its original")
            if change["value"] is None:
                # 任务要求原记录的全部字段，任一必填值作废后不能丢列继续训练。
                row["submission_id"] = row["records"] = None
                continue
            measurement = record["measurements"][code]
            measurement["value"] = change["value"]
            record["source_fields"][code].update(revision=change["revision"],
                revision_sha256=identity_sha256(measurement), available_at=change["available_at"].isoformat())

    def accepted(self, owner: VerifiedPrincipal, study_id: UUID, start: date, end: date,
                 *, require_complete_rules: tuple[str, ...] = (), for_dataset: bool = False) -> list[dict]:
        """构表按日历上限读取，明细限一批。所有批次统一核验修订与缺测。"""
        from .collection_archive_store import read_manual_archives

        limit = MAX_CALENDAR_OCCURRENCES if for_dataset else ACCEPTED_BATCH
        plan = self.plan(owner, study_id)
        rules = {rule["rule_code"]: rule for rule in (plan or {}).get("rules", ())}
        lookback = max(((rule.get("completion_window") or {}).get("duration_days") or 1 for rule in rules.values()), default=1) - 1
        lower = start - timedelta(days=min(lookback, (start - date.min).days))
        query = select(
            tasks, func.coalesce(submissions.c.submission_id, adoptions.c.submission_id).label("submission_id"),
            submissions.c.records, func.coalesce(submissions.c.request_sha256, adoptions.c.request_sha256).label("request_sha256"),
            adoptions.c.manifest_json,
        ).outerjoin(
            submissions, tasks.c.task_id == submissions.c.task_id,
        ).outerjoin(adoptions, tasks.c.task_id == adoptions.c.task_id).where(tasks.c.study_id == study_id, tasks.c.business_date.between(lower, end),
                or_(submissions.c.submission_id.is_not(None), adoptions.c.submission_id.is_not(None), tasks.c.rule_code.in_(require_complete_rules))).order_by(
            tasks.c.business_date, tasks.c.task_id,
        ).limit(limit + 1)
        with self.store.transaction(owner) as tx:
            rows = []
            result_rows = tx.connection.execute(query.execution_options(yield_per=ACCEPTED_BATCH))
            for page in result_rows.mappings().partitions(ACCEPTED_BATCH):
                if len(rows) + len(page) > limit:
                    raise ValueError("Select a smaller collection data window")
                batch = [dict(row) for row in page]
                shared = adoption_records_batch(tx, [
                    row for row in batch if row["records"] is None and row["submission_id"] is not None
                ])
                manual = read_manual_archives(tx.connection, (
                    (rules[row["rule_code"]], row, row) for row in batch if row["records"] is not None
                ))
                for row in batch:
                    del row["manifest_json"]
                    source = manual if row["records"] is not None else shared
                    row["records"] = source.get(row["task_id"])
                rows.extend(batch)
            self.apply_revisions(tx, rows)
        result = []
        for row in rows:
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
            from .manual_dispatch_store import sync_progress_summary_in

            sync_progress_summary_in(tx, [task["study_id"] for task, _, _ in entries])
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
