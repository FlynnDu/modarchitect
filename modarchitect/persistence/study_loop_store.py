# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:16
# @Author  : Codex
# @File    : study_loop_store.py
"""持久化研究执行设置和日历，复用原任务、来源及运行证据。"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from uuid import UUID

from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, JSON, String, Table, UniqueConstraint, Uuid, and_, cast, func, insert, or_, select, text, update

from ..contracts.identifiers import new_uuid7
from ..runtime.store import internal_principal, now
from .design_store import DesignConflict
from .schema import metadata


applications = Table(
    "research_collection_applications", metadata,
    Column("study_id", Uuid, primary_key=True),
    Column("design_id", Uuid, nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("settings_json", JSON, nullable=False),
    Column("dataset_id", Uuid),
    Column("run_id", Uuid),
    Column("model_id", ForeignKey("research_trained_models.model_id")),
    Column("status", String(24), nullable=False),
    Column("training_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["study_id", "design_id"], ["research_studies.study_id", "research_studies.design_id"]),
    ForeignKeyConstraint(["dataset_id", "study_id"], ["research_dataset_snapshots.dataset_id", "research_dataset_snapshots.study_id"]),
    ForeignKeyConstraint(["run_id", "study_id"], ["research_runs.run_id", "research_runs.study_id"]),
    ForeignKeyConstraint(["run_id", "dataset_id"], ["research_runs.run_id", "research_runs.dataset_snapshot_id"]),
    ForeignKeyConstraint(["model_id", "run_id"], ["research_trained_models.model_id", "research_trained_models.run_id"]),
)
events = Table(
    "research_collection_calendar", metadata,
    Column("event_id", Uuid, primary_key=True),
    Column("study_id", ForeignKey(applications.c.study_id), nullable=False),
    Column("identity_sha256", String(64), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("business_date", Date, nullable=False),
    Column("scheduled_at", DateTime(timezone=True), nullable=False),
    Column("spec", JSON, nullable=False),
    Column("task_id", Uuid),
    Column("acquisition_id", Uuid),
    Column("stage_json", JSON),
    Column("status", String(24), nullable=False),
    UniqueConstraint("study_id", "identity_sha256", name="uq_collection_calendar_identity"),
    Column("superseded_by", Uuid),
    ForeignKeyConstraint(["study_id", "superseded_by"], ["research_collection_calendar.study_id", "research_collection_calendar.event_id"]),
    UniqueConstraint("study_id", "event_id", name="uq_collection_calendar_study"),
    ForeignKeyConstraint(["study_id", "task_id"], ["research_collection_tasks.study_id", "research_collection_tasks.task_id"]),
    ForeignKeyConstraint(["acquisition_id", "study_id"], ["input_acquisitions.acquisition_id", "input_acquisitions.study_id"]),
)
source_retries = Table(
    "research_collection_source_retries", metadata,
    Column("event_id", Uuid, primary_key=True),
    Column("previous_acquisition_id", Uuid, primary_key=True),
    Column("study_id", Uuid, nullable=False),
    Column("acquisition_id", Uuid, nullable=False, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["study_id", "event_id"], ["research_collection_calendar.study_id", "research_collection_calendar.event_id"]),
    ForeignKeyConstraint(["previous_acquisition_id", "study_id"], ["input_acquisitions.acquisition_id", "input_acquisitions.study_id"]),
    ForeignKeyConstraint(["acquisition_id", "study_id"], ["input_acquisitions.acquisition_id", "input_acquisitions.study_id"]),
)
Index("ix_collection_source_retry_head", source_retries.c.event_id, source_retries.c.created_at.desc())
execution_index = Table(
    "research_collection_execution_index", metadata,
    Column("study_id", ForeignKey(applications.c.study_id), primary_key=True),
    Column("owner_json", JSON, nullable=False),
    Column("last_tick", DateTime(timezone=True), nullable=False),
    Column("initial_collection_until", DateTime(timezone=True)),
    Column("initial_dispatch_after", DateTime(timezone=True)),
    CheckConstraint("(initial_collection_until IS NULL) = (initial_dispatch_after IS NULL)", name="ck_collection_initial_dispatch"),
)
training_cycles = Table(
    "research_daily_training", metadata,
    Column("study_id", ForeignKey(applications.c.study_id), primary_key=True),
    Column("scheduled_date", Date, primary_key=True),
    Column("training_json", JSON, nullable=False),
    Column("dataset_id", Uuid), Column("run_id", Uuid), Column("model_id", Uuid),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["dataset_id", "study_id"], ["research_dataset_snapshots.dataset_id", "research_dataset_snapshots.study_id"]),
    ForeignKeyConstraint(["run_id", "study_id"], ["research_runs.run_id", "research_runs.study_id"]),
    ForeignKeyConstraint(["run_id", "dataset_id"], ["research_runs.run_id", "research_runs.dataset_snapshot_id"]),
    ForeignKeyConstraint(["model_id", "run_id"], ["research_trained_models.model_id", "research_trained_models.run_id"]),
)


def effective_acquisition():
    """最新重试与首个不可变采集身份分别保留，失败恢复不覆盖历史。"""
    latest = select(source_retries.c.acquisition_id).where(source_retries.c.event_id == events.c.event_id).order_by(
        source_retries.c.created_at.desc(), source_retries.c.acquisition_id.desc()).limit(1).correlate(events).scalar_subquery()
    return func.coalesce(latest, events.c.acquisition_id)


def event_query():
    """所有读取使用同一条实际采集尝试关系。"""
    return select(events, effective_acquisition().label("effective_acquisition_id"))


class StudyLoopStore:
    """领域服务决定规则；本层只维护授权、原子性、唯一性及可恢复关联。"""

    def __init__(self, store):
        """共享准确方案的企业行级事务。"""
        self.store = store

    def verify_role(self) -> None:
        """启动时确认新采集链表由非所有者身份访问并启用强制行级授权。"""
        with self.store.engine.connect() as connection:
            count = connection.execute(text("""
                SELECT count(*) FROM pg_class c WHERE c.relnamespace='public'::regnamespace
                  AND c.relname IN ('research_collection_applications','research_collection_calendar','research_collection_source_retries','research_daily_training')
                  AND c.relrowsecurity AND c.relforcerowsecurity AND NOT pg_has_role(c.relowner,'MEMBER')
            """)).scalar_one()
        if count != 4:
            raise RuntimeError("Collection application row security is not configured")

    def read(self, owner, study_id: UUID) -> dict:
        """回读当前主体能够访问的执行设置。"""
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(select(applications).where(applications.c.study_id == study_id)).mappings().one_or_none()
            if row is None:
                raise LookupError("Study collection application was not found")
            return dict(row)

    def activate(self, owner, study: dict, digest: str, settings: dict, occurrences: list[dict]) -> dict:
        """全部日历安排一次写入；重复应用只能回读原绑定。"""
        with self.store.transaction(owner) as tx:
            tx.lock_design(study["design_id"])
            old = tx.connection.execute(select(applications).where(applications.c.study_id == study["study_id"])).mappings().one_or_none()
            if old is not None:
                if old["request_sha256"] != digest:
                    raise DesignConflict("Applied collection settings are immutable")
                return dict(old)
            from .collection_task_store import tasks
            from .source_store import acquisitions

            if tx.connection.execute(select(tasks.c.task_id).where(tasks.c.study_id == study["study_id"]).limit(1)).first() is not None or tx.connection.execute(
                    select(acquisitions.c.acquisition_id).where(acquisitions.c.study_id == study["study_id"]).limit(1)).first() is not None:
                raise DesignConflict("Collection calendar activation requires a fresh applied study; existing task and source evidence stays in its original study")
            row = tx.connection.execute(insert(applications).values(
                study_id=study["study_id"], design_id=study["design_id"], request_sha256=digest,
                settings_json=settings, status="active", training_json={"status": "collecting_data"},
            ).returning(applications)).mappings().one()
            tx.connection.execute(insert(events), [{**event, "event_id": new_uuid7(), "study_id": study["study_id"],
                                                     "scheduled_at": (row["created_at"] if event["spec"]["rule"].get("acquisition_mode") == "static_reference_v2" else event["scheduled_at"]),
                                                     "status": "awaiting_stage" if event["spec"]["rule"].get("growth_stages") else "planned"}
                                                    for event in occurrences])
            tx.connection.execute(insert(execution_index).values(study_id=study["study_id"],
                owner_json={"source": owner.company.source, "company_id": owner.company.company_id, "subject": owner.subject},
                last_tick=now(),
                initial_collection_until=row["created_at"] if any(event["kind"] == "automatic" for event in occurrences) else None,
                initial_dispatch_after=now() if any(event["kind"] == "automatic" for event in occurrences) else None))
            return dict(row)

    def request_initial_dispatch(self, owner, study_id: UUID) -> None:
        """准确重放实施可恢复旧未下达任务，截止仍取原实施时间。"""
        with self.store.transaction(owner) as tx:
            application = tx.connection.execute(select(applications).where(applications.c.study_id == study_id)).mappings().one()
            pending = tx.connection.execute(select(events.c.event_id).where(events.c.study_id == study_id,
                events.c.kind == "automatic", events.c.acquisition_id.is_(None), events.c.status != "superseded",
                events.c.scheduled_at <= application["created_at"]).limit(1)).first()
            if application["status"] == "active" and pending:
                tx.connection.execute(update(execution_index).where(execution_index.c.study_id == study_id,
                    execution_index.c.initial_collection_until.is_(None)).values(
                    initial_collection_until=application["created_at"], initial_dispatch_after=now()))

    def claim_initial_dispatch(self) -> tuple | None:
        """短事务认领一次初始补投，租期过后可恢复；不同研究不会互相锁住。"""
        instant = now()
        with self.store.engine.begin() as connection:
            row = connection.execute(select(execution_index).where(
                execution_index.c.initial_dispatch_after <= instant).order_by(
                execution_index.c.initial_dispatch_after, execution_index.c.study_id).limit(1)
                .with_for_update(skip_locked=True)).mappings().one_or_none()
            if row is None:
                return None
            lease = instant + timedelta(minutes=2)
            connection.execute(update(execution_index).where(execution_index.c.study_id == row["study_id"])
                .values(initial_dispatch_after=lease))
        return internal_principal(row["owner_json"]), row["study_id"], row["initial_collection_until"], lease

    def finish_initial_dispatch(self, owner, study_id: UUID, lease: datetime, *, done: bool, blocked: bool = False) -> None:
        """只结束本次租期；中断/迟到响应不能清掉后来认领的补投。"""
        with self.store.transaction(owner) as tx:
            # 索引没有 RLS，必须先确认所属研究在恢复的主体下可见。
            tx.connection.execute(select(applications.c.study_id).where(applications.c.study_id == study_id)).scalar_one()
            values = {"initial_dispatch_after": None if done else now() + timedelta(seconds=30 if blocked else 0)}
            if done:
                values["initial_collection_until"] = None
            tx.connection.execute(update(execution_index).where(execution_index.c.study_id == study_id,
                execution_index.c.initial_dispatch_after == lease).values(**values))

    def list_events(self, owner, study_id: UUID, start: date, end: date, *, offset=0, limit=100, kind=None) -> list[dict]:
        """稳定分页，明确返回真实窗口内的日历安排。"""
        query = event_query().where(events.c.study_id == study_id, events.c.business_date.between(start, end))
        if kind:
            query = query.where(events.c.kind == kind)
        with self.store.transaction(owner) as tx:
            return [dict(row) for row in tx.connection.execute(query.order_by(events.c.business_date, events.c.event_id)
                                                            .offset(offset).limit(limit)).mappings()]

    def event(self, owner, study_id: UUID, event_id: UUID) -> dict:
        """单项查询不接受跨研究身份替代。"""
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(event_query().where(events.c.study_id == study_id, events.c.event_id == event_id)).mappings().one_or_none()
            if row is None:
                raise LookupError("Study calendar event was not found")
            return dict(row)

    def calendar_events(self, owner, study_id: UUID, start: date, end: date, *, offset=0, limit=100, kind=None) -> list[dict]:
        """日历按实际执行日筛选；采集数据所属业务日另行保留。"""
        zone = ZoneInfo("Asia/Shanghai")
        lower = datetime.combine(start, time.min, zone)
        upper = datetime.combine(end + timedelta(days=1), time.min, zone)
        overlap = and_(events.c.kind == "manual", cast(events.c.spec["collection_window"]["end_date"].as_string(), Date) >= start)
        query = event_query().where(events.c.study_id == study_id, or_(events.c.scheduled_at >= lower, overlap), events.c.scheduled_at < upper)
        if kind:
            query = query.where(events.c.kind == kind)
        with self.store.transaction(owner) as tx:
            return [dict(row) for row in tx.connection.execute(query.order_by(events.c.scheduled_at, events.c.event_id)
                                                            .offset(offset).limit(limit)).mappings()]

    def link(self, owner, study_id: UUID, event_id: UUID, **values) -> None:
        """并发恢复只允许关联相同证据，不覆盖原阶段或原执行身份。"""
        if not values or values.keys() - {"task_id", "acquisition_id", "stage_json", "status"}:
            raise ValueError("Invalid calendar transition")
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(select(events).where(events.c.study_id == study_id, events.c.event_id == event_id).with_for_update()).mappings().one()
            for key in ("task_id", "acquisition_id", "stage_json"):
                if key in values and row[key] is not None and row[key] != values[key]:
                    raise DesignConflict("Calendar event already uses different execution evidence")
            tx.connection.execute(update(events).where(events.c.event_id == event_id).values(**values))

    def training(self, owner, study_id: UUID, evidence: dict, *, dataset_id=None, run_id=None, model_id=None) -> dict:
        """首轮数据集和运行只绑定一次，竞争者复用先封存的身份。"""
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(select(applications).where(applications.c.study_id == study_id).with_for_update()).mappings().one()
            if dataset_id is not None and row["dataset_id"] is not None and row["dataset_id"] != dataset_id:
                return dict(row)
            if run_id is not None and row["run_id"] is not None and row["run_id"] != run_id:
                raise DesignConflict("Initial training already uses a different run")
            values = {"training_json": evidence, "updated_at": now()}
            for key, value in (("dataset_id", dataset_id), ("run_id", run_id), ("model_id", model_id)):
                if value is not None and row[key] is None:
                    values[key] = value
            if row["run_id"] and run_id is None:
                return dict(row)
            return dict(tx.connection.execute(update(applications).where(applications.c.study_id == study_id)
                                             .values(**values).returning(applications)).mappings().one())

    def daily_cycles(self, owner, study_id: UUID, *, limit=100) -> list[dict]:
        """仅回读所属研究的每日周期，最新记录在前。"""
        with self.store.transaction(owner) as tx:
            return [dict(row) for row in tx.connection.execute(select(training_cycles).where(
                training_cycles.c.study_id == study_id).order_by(training_cycles.c.scheduled_date.desc())
                .limit(limit)).mappings()]

    def daily_training(self, owner, study_id: UUID, day: date, evidence: dict, *, dataset_id=None, run_id=None, model_id=None, recheck_waiting=False) -> dict:
        """按研究锁合并同日周期，首个封存身份获胜，拒绝运行覆盖。"""
        with self.store.transaction(owner) as tx:
            tx.connection.execute(select(applications).where(applications.c.study_id == study_id).with_for_update()).mappings().one()
            query = select(training_cycles).where(training_cycles.c.study_id == study_id, training_cycles.c.scheduled_date == day)
            old = tx.connection.execute(query).mappings().one_or_none()
            if old is None:
                tx.connection.execute(insert(training_cycles).values(study_id=study_id, scheduled_date=day, training_json=evidence))
                old = tx.connection.execute(query).mappings().one()
            waiting = old["training_json"]["status"] in {"waiting_collection", "waiting_data", "insufficient_data", "collecting_data", "waiting_execution"}
            if evidence["status"] == "preparing" and old["training_json"]["status"] != "preparing" and not (
                    recheck_waiting and waiting and old["dataset_id"] is None and old["run_id"] is None):
                return dict(old)
            if dataset_id is not None and old["dataset_id"] is not None and old["dataset_id"] != dataset_id:
                return dict(old)
            if run_id is not None and old["run_id"] is not None and old["run_id"] != run_id:
                raise DesignConflict("Daily training already uses a different run")
            if old["run_id"] and run_id is None:
                return dict(old)
            values = {"training_json": evidence, "updated_at": now()}
            for key, value in (("dataset_id", dataset_id), ("run_id", run_id), ("model_id", model_id)):
                if value is not None and old[key] is None:
                    values[key] = value
            return dict(tx.connection.execute(update(training_cycles).where(training_cycles.c.study_id == study_id,
                training_cycles.c.scheduled_date == day).values(**values).returning(training_cycles)).mappings().one())

    def confirm_stages(self, owner, study_id: UUID, field_ref: str, day: date, stage: dict) -> None:
        """同地块同日的阶段校验和更新在同一个锁内原子完成。"""
        with self.store.transaction(owner) as tx:
            application = tx.connection.execute(select(applications).where(applications.c.study_id == study_id)).mappings().one()
            tx.lock_design(application["design_id"])
            rows = list(tx.connection.execute(select(events).where(events.c.study_id == study_id, events.c.business_date == day,
                                                                   events.c.kind == "manual").with_for_update()).mappings())
            related = [row for row in rows if row["spec"]["request"]["field_ref"] == field_ref and row["spec"]["rule"].get("growth_stages")]
            if any(row["stage_json"] is not None and row["stage_json"] != stage for row in related):
                raise DesignConflict("This field and date already use different observed-stage evidence")
            for row in related:
                if row["stage_json"] is not None:
                    continue
                allowed = stage["code"] in row["spec"]["rule"]["growth_stages"]["stage_codes"]
                tx.connection.execute(update(events).where(events.c.event_id == row["event_id"])
                                      .values(stage_json=stage, status="planned" if allowed else "not_applicable"))

    def progress(self, owner, study_id: UUID, start: date, end: date) -> list[dict]:
        """批量读取回执与来源状态，避免就绪检查逐项访问数据库。"""
        from .collection_task_store import submissions
        from .source_store import acquisitions, snapshots

        current = effective_acquisition()
        query = select(events, current.label("effective_acquisition_id"), submissions.c.submission_id, acquisitions.c.status.label("source_status")).outerjoin(
            submissions, events.c.task_id == submissions.c.task_id).outerjoin(
            acquisitions, current == acquisitions.c.acquisition_id).where(
                events.c.study_id == study_id, events.c.business_date.between(start, end))
        with self.store.transaction(owner) as tx:
            rows = [dict(row) for row in tx.connection.execute(query).mappings()]
            identities = [row["effective_acquisition_id"] for row in rows if row["effective_acquisition_id"]]
            source_ids = {}
            if identities:
                for row in tx.connection.execute(select(snapshots.c.acquisition_id, snapshots.c.snapshot_id).where(
                        snapshots.c.acquisition_id.in_(identities))).mappings():
                    source_ids.setdefault(row["acquisition_id"], []).append(str(row["snapshot_id"]))
        for row in rows:
            row["snapshot_ids"] = source_ids.get(row["effective_acquisition_id"], [])
        return rows

    def retry_for(self, owner, study_id: UUID, event_id: UUID, previous_id: UUID) -> dict | None:
        """相同前次身份的重试请求总是回读同一个新采集身份。"""
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(select(source_retries).where(source_retries.c.study_id == study_id,
                source_retries.c.event_id == event_id, source_retries.c.previous_acquisition_id == previous_id)).mappings().one_or_none()
            return dict(row) if row is not None else None

    def retry_candidates(self, owner, study_id: UUID, instant: datetime) -> list[dict]:
        """只重试确定失败且隔日的近期取数；取消、结果未知及无限重试均排除。"""
        from .source_store import acquisitions

        current = effective_acquisition()
        local_day = instant.astimezone(ZoneInfo("Asia/Shanghai")).date()
        boundary = datetime.combine(local_day, time.min, ZoneInfo("Asia/Shanghai"))
        attempts = select(func.count()).select_from(source_retries).where(source_retries.c.event_id == events.c.event_id).correlate(events).scalar_subquery()
        query = select(events.c.event_id, current.label("previous_id")).select_from(events).join(acquisitions, current == acquisitions.c.acquisition_id).where(
            events.c.study_id == study_id, events.c.kind == "automatic", acquisitions.c.created_at >= boundary - timedelta(days=14),
            events.c.scheduled_at <= instant, acquisitions.c.status == "failed", acquisitions.c.updated_at < boundary, attempts < 10
        ).order_by(events.c.business_date, events.c.event_id).limit(50)
        with self.store.transaction(owner) as tx:
            return [dict(row) for row in tx.connection.execute(query).mappings()]

    def append_retry(self, owner, study_id: UUID, event_id: UUID, previous_id: UUID, acquisition_id: UUID) -> None:
        """锁定日历项并检查尝试链，重复请求不增加尝试、不回退当前身份。"""
        with self.store.transaction(owner) as tx:
            tx.connection.execute(select(events).where(events.c.study_id == study_id, events.c.event_id == event_id).with_for_update()).mappings().one()
            existing = tx.connection.execute(select(source_retries).where(source_retries.c.event_id == event_id,
                source_retries.c.previous_acquisition_id == previous_id)).mappings().one_or_none()
            if existing is not None:
                if existing["acquisition_id"] != acquisition_id:
                    raise DesignConflict("Source retry already uses different acquisition evidence")
                return
            current = tx.connection.execute(select(effective_acquisition()).where(events.c.event_id == event_id)).scalar_one()
            if current != previous_id:
                raise DesignConflict("Source retry predecessor is no longer current")
            tx.connection.execute(insert(source_retries).values(study_id=study_id, event_id=event_id,
                previous_acquisition_id=previous_id, acquisition_id=acquisition_id))

    def due_studies(self) -> list[tuple]:
        """内部服务只从持久索引恢复受限主体，轮询顺序避免单个研究占满批次。"""
        with self.store.engine.connect() as connection:
            # 此处尚未恢复企业主体；不能连接强制 RLS 的应用表，否则所有研究都不可见。
            # advance 在恢复受限主体后核验应用状态。
            rows = list(connection.execute(select(execution_index).order_by(execution_index.c.last_tick).limit(20)).mappings())
        return [(internal_principal(row["owner_json"]), row["study_id"]) for row in rows]

    def next_study(self, after: UUID | None) -> tuple | None:
        """按不可变身份逐研究分页，不受推进时last_tick变化影响。"""
        query = select(execution_index).order_by(execution_index.c.study_id).limit(1)
        if after is not None:
            query = query.where(execution_index.c.study_id > after)
        with self.store.engine.connect() as connection:
            row = connection.execute(query).mappings().one_or_none()
        return (internal_principal(row["owner_json"]), row["study_id"]) if row else None

    def ticked(self, owner, study_id: UUID) -> None:
        """完成一次有界推进后更新调度顺序。"""
        with self.store.transaction(owner) as tx:
            tx.connection.execute(update(execution_index).where(execution_index.c.study_id == study_id).values(last_tick=now()))
