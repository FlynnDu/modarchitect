# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 16:26
# @Author  : Codex
# @File    : 0054_research_schema.py
"""2.0 独立新库。功能分组、闭集类型和可检索的日历日期。"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM, JSONB

revision = "0054_research_schema"
down_revision = "0053_manual_routes"
branch_labels = None
depends_on = None

TABLES = {
    "research_current_overviews": "research_dataset_overviews",
    "research_observation_revisions": "research_collection_revisions",
    "research_daily_training": "research_training_daily",
    "research_draft_versions": "research_design_draft_versions",
    "research_dispatch_queue": "research_run_queue",
    "research_trained_models": "research_run_models",
}
CALENDAR = "research_collection_calendar"
STATES = ("queued", "dispatching", "submitted", "running", "succeeded", "failed", "uncertain")
TYPES = {
    "research_run_kind": ("train", "predict", "analyze", "simulate", "calibrate"),
    "research_run_status": STATES,
    "input_acquisition_status": (*STATES, "cancelled"),
    "research_collection_kind": ("manual", "automatic"),
    "research_collection_status": ("planned", "awaiting_stage", "not_applicable", "issued", "queued", "superseded"),
}
FIELDS = (
    ("research_runs", "kind", "research_run_kind", "ck_research_run_kind"),
    ("research_runs", "status", "research_run_status", "ck_research_run_status"),
    ("research_run_queue", "status", "research_run_status", None),
    ("input_acquisitions", "status", "input_acquisition_status", "ck_input_acquisition_status"),
    ("input_acquisition_dispatch", "status", "input_acquisition_status", None),
    (CALENDAR, "kind", "research_collection_kind", "ck_calendar_kind"),
    (CALENDAR, "status", "research_collection_status", "ck_calendar_status"),
)
CALENDAR_CHECKS = {
    "execution_kind": "(task_id IS NULL OR kind='manual') AND (acquisition_id IS NULL OR kind='automatic')",
    "stage_skip": "status <> 'not_applicable' OR (kind='manual' AND stage_json IS NOT NULL)",
    "issued_task": "status <> 'issued' OR task_id IS NOT NULL",
    "queued_source": "status <> 'queued' OR acquisition_id IS NOT NULL",
    "replacement": "(status='superseded') = (superseded_by IS NOT NULL) AND "
                   "(superseded_by IS NULL OR (kind='automatic' AND acquisition_id IS NULL AND superseded_by<>event_id))",
}


def _rename(forward):
    """目录由独立脚本建成，允许先装目录或先装研究主库。"""
    source, target = "business_collection_draft", "collection_catalog"
    if not forward:
        source, target = target, source
    if op.get_bind().scalar(sa.text("SELECT to_regnamespace(:name)"), {"name": source}):
        op.execute(f"ALTER SCHEMA {source} RENAME TO {target}")
        op.execute(f"COMMENT ON SCHEMA {target} IS '采集项目录、表单定义与来源映射'")
    for old, new in TABLES.items():
        source, target = (old, new) if forward else (new, old)
        op.rename_table(source, target)


def _convert(forward):
    """转换列时解除依赖，再原子恢复跨字段一致性及输入变更信号。"""
    op.execute("DROP TRIGGER advance_input ON public.input_acquisitions")
    for name in CALENDAR_CHECKS:
        op.drop_constraint("ck_calendar_" + name, CALENDAR)
    for table, col, name, check in FIELDS:
        if forward and check:
            op.drop_constraint(check, table)
        target = name if forward else ("varchar(16)" if col == "kind" else "varchar(24)")
        op.execute(f"ALTER TABLE public.{table} ALTER COLUMN {col} TYPE {target} USING {col}::text::{target}")
        if not forward and check:
            op.create_check_constraint(check, table, f"{col} IN {TYPES[name]}")
    for name, condition in CALENDAR_CHECKS.items():
        op.create_check_constraint("ck_calendar_" + name, CALENDAR, condition)
    op.execute("""CREATE TRIGGER advance_input AFTER INSERT OR UPDATE OF status, result_sha256
        ON public.input_acquisitions FOR EACH ROW WHEN (NEW.study_id IS NOT NULL)
        EXECUTE FUNCTION public.advance_study_input()""")


def upgrade():
    """只在独立部署窗口执行，旧服务不可混连新结构。"""
    _rename(True)
    for name, values in TYPES.items():
        ENUM(*values, name=name).create(op.get_bind())
    _convert(True)
    op.alter_column(CALENDAR, "spec", type_=JSONB(), postgresql_using="spec::jsonb")
    op.add_column(CALENDAR, sa.Column("window_end", sa.Date, sa.Computed("""CASE WHEN kind='manual' THEN make_date(
    split_part(spec #>> '{collection_window,end_date}', '-', 1)::integer,
    split_part(spec #>> '{collection_window,end_date}', '-', 2)::integer,
    split_part(spec #>> '{collection_window,end_date}', '-', 3)::integer) END""", persisted=True)))
    op.create_check_constraint("ck_calendar_window_order", CALENDAR, "window_end >= business_date")
    op.create_index("ix_collection_calendar_schedule", CALENDAR, ["study_id", "scheduled_at", "event_id"])


def downgrade():
    """恢复旧库名与字段协议，保留原日历来源、关系和既有事实。"""
    op.drop_index("ix_collection_calendar_schedule", table_name=CALENDAR)
    op.drop_constraint("ck_calendar_window_order", CALENDAR)
    op.drop_column(CALENDAR, "window_end")
    op.alter_column(CALENDAR, "spec", type_=sa.JSON(), postgresql_using="spec::json")
    _convert(False)
    for name in TYPES:
        ENUM(name=name).drop(op.get_bind())
    _rename(False)
