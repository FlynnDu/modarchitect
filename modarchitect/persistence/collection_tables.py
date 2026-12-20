# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:05
# @Author  : Codex
# @File    : collection_tables.py
"""集中声明采集计划、任务、回执及研究执行日历表定义，避免存储间循环依赖。"""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Computed,
    Enum,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from .base import owner_columns
from .schema import metadata
from .classifications import CALENDAR
from .vocabulary import APPLICATION

plans = Table(
    "research_collection_plans", metadata,
    Column("study_id", Uuid, primary_key=True),
    Column("design_id", Uuid, nullable=False),
    Column("design_version_id", Uuid, nullable=False),
    Column("rules", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["study_id", "design_id", "design_version_id"],
                         ["research_studies.study_id", "research_studies.design_id", "research_studies.design_version_id"],
                         name="fk_collection_plan_study_version"),
)

tasks = Table(
    "research_collection_tasks", metadata,
    Column("task_id", Uuid, primary_key=True),
    Column("study_id", Uuid, nullable=False),
    Column("rule_code", String(96), nullable=False),
    Column("window_sha256", String(64), nullable=False),
    Column("business_date", Date, nullable=False),
    Column("scope", JSONB, nullable=False),
    *(Column(key, String, Computed(f"scope #>> '{{object,{key}}}'", persisted=True))
      for key in ("field_ref", "season_ref")),
    *(Column(key, String, Computed(f"scope ->> '{key}'", persisted=True)) for key in ("point_ref", "sample_ref")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["study_id"], ["research_collection_plans.study_id"], name="fk_collection_task_plan"),
    UniqueConstraint("study_id", "task_id", name="uq_collection_task_study"),
    UniqueConstraint("study_id", "window_sha256", name="uq_collection_task_window"),
)

submissions = Table(
    "research_collection_submissions", metadata,
    Column("task_id", Uuid, primary_key=True),
    Column("study_id", Uuid, nullable=False),
    Column("submission_id", Uuid, nullable=False, unique=True),
    Column("request_key", String(128), nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("submitted_by", String(2000), nullable=False),
    Column("records", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["study_id", "task_id"], ["research_collection_tasks.study_id", "research_collection_tasks.task_id"],
                         name="fk_collection_submission_task"),
)

applications = Table(
    "research_collection_applications", metadata,
    Column("study_id", Uuid, primary_key=True),
    Column("design_id", Uuid, nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("settings_json", JSON, nullable=False),
    Column("dataset_id", Uuid),
    Column("run_id", Uuid),
    Column("model_id", ForeignKey("research_run_models.model_id")),
    Column("status", APPLICATION, nullable=False),
    Column("training_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["study_id", "design_id"], ["research_studies.study_id", "research_studies.design_id"]),
    ForeignKeyConstraint(["dataset_id", "study_id"], ["dataset.research_dataset_snapshots.dataset_id", "dataset.research_dataset_snapshots.study_id"]),
    ForeignKeyConstraint(["run_id", "study_id"], ["research_runs.run_id", "research_runs.study_id"]),
    ForeignKeyConstraint(["run_id", "dataset_id"], ["research_runs.run_id", "research_runs.dataset_snapshot_id"]),
    ForeignKeyConstraint(["model_id", "run_id"], ["research_run_models.model_id", "research_run_models.run_id"]),
)

events = Table(
    "research_collection_calendar", metadata,
    Column("event_id", Uuid, primary_key=True),
    Column("study_id", ForeignKey(applications.c.study_id), nullable=False),
    Column("identity_sha256", String(64), nullable=False),
    CALENDAR.column("kind"),
    Column("business_date", Date, nullable=False),
    Column("scheduled_at", DateTime(timezone=True), nullable=False),
    Column("spec", JSONB, nullable=False),
    Column("rule_code", String(96), Computed("spec #>> '{request,rule_code}'", persisted=True)),
    Column("window_end", Date, Computed("CASE WHEN kind=%d THEN make_date(" % CALENDAR.codes["manual"] + """
    split_part(spec #>> '{collection_window,end_date}', '-', 1)::integer,
    split_part(spec #>> '{collection_window,end_date}', '-', 2)::integer,
    split_part(spec #>> '{collection_window,end_date}', '-', 3)::integer) END""", persisted=True)),
    CheckConstraint("window_end >= business_date", name="ck_calendar_window_order"),
    Column("task_id", Uuid),
    Column("acquisition_id", Uuid),
    Column("stage_json", JSON),
    Column("status", Enum("planned", "awaiting_stage", "not_applicable", "issued", "queued", "superseded",
                          name="research_collection_status"), nullable=False),
    UniqueConstraint("study_id", "identity_sha256", name="uq_collection_calendar_identity"),
    Column("superseded_by", Uuid),
    ForeignKeyConstraint(["study_id", "superseded_by"], ["research_collection_calendar.study_id", "research_collection_calendar.event_id"]),
    UniqueConstraint("study_id", "event_id", name="uq_collection_calendar_study"),
    ForeignKeyConstraint(["study_id", "task_id"], ["research_collection_tasks.study_id", "research_collection_tasks.task_id"]),
    ForeignKeyConstraint(["acquisition_id", "study_id"], ["input_acquisitions.acquisition_id", "input_acquisitions.study_id"]),
)
Index("ix_collection_submissions_study_created", submissions.c.study_id, submissions.c.created_at)
Index("ix_collection_calendar_study_kind_date", events.c.study_id, events.c.kind, events.c.business_date, events.c.event_id)
Index("ix_collection_calendar_schedule", events.c.study_id, events.c.scheduled_at, events.c.event_id)
Index("ix_collection_calendar_window", events.c.study_id, events.c.business_date, events.c.event_id)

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
    *owner_columns(),
    Column("last_tick", DateTime(timezone=True), nullable=False),
    Column("input_revision", BigInteger, nullable=False, server_default="0"),
    Column("overview_scope_id", Uuid),
    Column("overview_after", DateTime(timezone=True)),
    Column("initial_collection_until", DateTime(timezone=True)),
    Column("initial_dispatch_after", DateTime(timezone=True)),
    Column("manual_dispatch_after", DateTime(timezone=True)),
    Column("manual_dispatch_attempts", Integer, nullable=False, server_default="0"),
    CheckConstraint("manual_dispatch_attempts >= 0", name="ck_manual_dispatch_attempts"),
    CheckConstraint("(initial_collection_until IS NULL) = (initial_dispatch_after IS NULL)", name="ck_collection_initial_dispatch"),
)
Index("ix_manual_dispatch_due", execution_index.c.manual_dispatch_after, execution_index.c.study_id,
      postgresql_where=execution_index.c.manual_dispatch_after.is_not(None))
Index("ix_overview_due", execution_index.c.overview_after, execution_index.c.study_id,
      postgresql_where=execution_index.c.overview_after.is_not(None))

progress_summaries = Table(
    "research_collection_progress_summaries", metadata,
    Column("study_id", ForeignKey(applications.c.study_id), primary_key=True),
    Column("total_manual_events", Integer, nullable=False, server_default="0"),
    Column("issued_count", Integer, nullable=False, server_default="0"),
    Column("completed_count", Integer, nullable=False, server_default="0"),
    Column("pending_executable_count", Integer, nullable=False, server_default="0"),
    Column("awaiting_stage_count", Integer, nullable=False, server_default="0"),
    Column("terminal_excluded_count", Integer, nullable=False, server_default="0"),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        "total_manual_events >= 0 AND issued_count >= 0 AND completed_count >= 0 "
        "AND pending_executable_count >= 0 AND awaiting_stage_count >= 0 AND terminal_excluded_count >= 0",
        name="ck_collection_progress_non_negative",
    ),
    CheckConstraint(
        "issued_count + pending_executable_count + awaiting_stage_count + terminal_excluded_count = total_manual_events "
        "AND completed_count <= issued_count",
        name="ck_collection_progress_balance",
    ),
)

revisions = Table(
    "research_collection_revisions", metadata,
    Column("study_id", ForeignKey("research_studies.study_id"), nullable=False),
    Column("submission_id", ForeignKey("research_collection_adoptions.submission_id"), primary_key=True),
    Column("observation_id", Uuid, primary_key=True),
    Column("field_code", String(128), primary_key=True),
    Column("revision", Integer, primary_key=True),
    Column("value", Float),
    Column("reason", String(500), nullable=False),
    Column("available_at", DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()),
    CheckConstraint("revision >= 2", name="ck_observation_revision"),
)

training_cycles = Table(
    "research_training_daily", metadata,
    Column("study_id", ForeignKey(applications.c.study_id), primary_key=True),
    Column("scheduled_date", Date, primary_key=True),
    Column("training_json", JSON, nullable=False),
    Column("dataset_id", Uuid), Column("run_id", Uuid), Column("model_id", Uuid),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["dataset_id", "study_id"], ["dataset.research_dataset_snapshots.dataset_id", "dataset.research_dataset_snapshots.study_id"]),
    ForeignKeyConstraint(["run_id", "study_id"], ["research_runs.run_id", "research_runs.study_id"]),
    ForeignKeyConstraint(["run_id", "dataset_id"], ["research_runs.run_id", "research_runs.dataset_snapshot_id"]),
    ForeignKeyConstraint(["model_id", "run_id"], ["research_run_models.model_id", "research_run_models.run_id"]),
)
