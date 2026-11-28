# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:17
# @Author  : Codex
# @File    : 0028_study_collection_loop.py
"""新增应用日历和首轮训练关联；原采集回执及模型继续不可变。"""

from alembic import op
import sqlalchemy as sa
from importlib.resources import files
import json

from modarchitect.contracts.identifiers import identity_sha256, new_uuid7

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建强制行级授权及跨研究外键，阻止修改冻结设置。"""
    op.create_unique_constraint("uq_run_study_identity", "research_runs", ["run_id", "study_id"])
    op.create_unique_constraint("uq_run_dataset_identity", "research_runs", ["run_id", "dataset_snapshot_id"])
    op.create_unique_constraint("uq_model_run_identity", "research_trained_models", ["model_id", "run_id"])
    op.create_unique_constraint("uq_acquisition_study_identity", "input_acquisitions", ["acquisition_id", "study_id"])
    definition = json.loads(files("modarchitect.contracts").joinpath("training-diagnostics-v1.json").read_bytes())[0]
    op.get_bind().execute(sa.text("INSERT INTO model_component_definitions "
        "(definition_id,code,revision,contract_json,contract_sha256) VALUES (:id,:code,1,CAST(:body AS json),:sha)"),
        {"id": new_uuid7(), "code": definition["code"], "body": json.dumps(definition), "sha": identity_sha256(definition)})
    op.create_table(
        "research_collection_applications",
        sa.Column("study_id", sa.Uuid(), primary_key=True),
        sa.Column("design_id", sa.Uuid(), nullable=False),
        sa.Column("request_sha256", sa.String(64), nullable=False),
        sa.Column("settings_json", sa.JSON(), nullable=False),
        sa.Column("dataset_id", sa.Uuid()), sa.Column("run_id", sa.Uuid()),
        sa.Column("model_id", sa.Uuid(), sa.ForeignKey("research_trained_models.model_id")),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("training_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["study_id", "design_id"], ["research_studies.study_id", "research_studies.design_id"]),
        sa.ForeignKeyConstraint(["dataset_id", "study_id"], ["research_dataset_snapshots.dataset_id", "research_dataset_snapshots.study_id"]),
        sa.ForeignKeyConstraint(["run_id", "study_id"], ["research_runs.run_id", "research_runs.study_id"]),
        sa.ForeignKeyConstraint(["run_id", "dataset_id"], ["research_runs.run_id", "research_runs.dataset_snapshot_id"]),
        sa.ForeignKeyConstraint(["model_id", "run_id"], ["research_trained_models.model_id", "research_trained_models.run_id"]),
        sa.CheckConstraint("status IN ('active','paused')", name="ck_collection_application_status"),
        sa.CheckConstraint("request_sha256 ~ '^[a-f0-9]{64}$'", name="ck_collection_application_sha"),
        sa.CheckConstraint("run_id IS NULL OR dataset_id IS NOT NULL", name="ck_collection_application_run"),
        sa.CheckConstraint("model_id IS NULL OR run_id IS NOT NULL", name="ck_collection_application_model"),
    )
    op.create_table(
        "research_collection_calendar",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("study_id", sa.Uuid(), sa.ForeignKey("research_collection_applications.study_id"), nullable=False),
        sa.Column("identity_sha256", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("task_id", sa.Uuid()), sa.Column("acquisition_id", sa.Uuid()),
        sa.Column("stage_json", sa.JSON()), sa.Column("status", sa.String(24), nullable=False),
        sa.UniqueConstraint("study_id", "identity_sha256", name="uq_collection_calendar_identity"),
        sa.UniqueConstraint("study_id", "event_id", name="uq_collection_calendar_study"),
        sa.ForeignKeyConstraint(["study_id", "task_id"], ["research_collection_tasks.study_id", "research_collection_tasks.task_id"]),
        sa.ForeignKeyConstraint(["acquisition_id", "study_id"], ["input_acquisitions.acquisition_id", "input_acquisitions.study_id"]),
        sa.CheckConstraint("kind IN ('manual','automatic')", name="ck_calendar_kind"),
        sa.CheckConstraint("status IN ('planned','awaiting_stage','not_applicable','issued','queued')", name="ck_calendar_status"),
        sa.CheckConstraint("identity_sha256 ~ '^[a-f0-9]{64}$'", name="ck_calendar_sha"),
        sa.CheckConstraint("(task_id IS NULL OR kind='manual') AND (acquisition_id IS NULL OR kind='automatic')", name="ck_calendar_execution_kind"),
        sa.CheckConstraint("status <> 'not_applicable' OR (kind='manual' AND stage_json IS NOT NULL)", name="ck_calendar_stage_skip"),
        sa.CheckConstraint("status <> 'issued' OR task_id IS NOT NULL", name="ck_calendar_issued_task"),
        sa.CheckConstraint("status <> 'queued' OR acquisition_id IS NOT NULL", name="ck_calendar_queued_source"),
    )
    op.create_index("ix_collection_calendar_window", "research_collection_calendar", ["study_id", "business_date", "event_id"])
    op.create_table(
        "research_collection_source_retries",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("previous_acquisition_id", sa.Uuid(), primary_key=True),
        sa.Column("study_id", sa.Uuid(), nullable=False),
        sa.Column("acquisition_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["study_id", "event_id"], ["research_collection_calendar.study_id", "research_collection_calendar.event_id"]),
        sa.ForeignKeyConstraint(["previous_acquisition_id", "study_id"], ["input_acquisitions.acquisition_id", "input_acquisitions.study_id"]),
        sa.ForeignKeyConstraint(["acquisition_id", "study_id"], ["input_acquisitions.acquisition_id", "input_acquisitions.study_id"]),
        sa.CheckConstraint("acquisition_id <> previous_acquisition_id", name="ck_collection_source_retry_new_identity"),
    )
    op.create_index("ix_collection_source_retry_head", "research_collection_source_retries", ["event_id", sa.text("created_at DESC")])
    op.execute("ALTER TABLE public.research_collection_source_retries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_collection_source_retries FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY ownership ON public.research_collection_source_retries USING (study_id IN (SELECT study_id FROM public.research_studies))")
    op.execute("CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON public.research_collection_source_retries "
               "FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()")
    op.create_table(
        "research_collection_execution_index",
        sa.Column("study_id", sa.Uuid(), sa.ForeignKey("research_collection_applications.study_id"), primary_key=True),
        sa.Column("owner_json", sa.JSON(), nullable=False),
        sa.Column("last_tick", sa.DateTime(timezone=True), nullable=False),
    )
    for name in ("research_collection_applications", "research_collection_calendar"):
        op.execute("ALTER TABLE public.%s ENABLE ROW LEVEL SECURITY" % name)
        op.execute("ALTER TABLE public.%s FORCE ROW LEVEL SECURITY" % name)
        op.execute("CREATE POLICY ownership ON public.%s USING (study_id IN (SELECT study_id FROM public.research_studies))" % name)
    op.execute("""
        CREATE FUNCTION public.protect_collection_loop() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Collection execution evidence is immutable'; END IF;
          IF TG_TABLE_NAME='research_collection_applications' THEN
            IF ROW(NEW.study_id,NEW.design_id,NEW.request_sha256,NEW.settings_json::jsonb,NEW.created_at)
               IS DISTINCT FROM ROW(OLD.study_id,OLD.design_id,OLD.request_sha256,OLD.settings_json::jsonb,OLD.created_at)
               OR (OLD.dataset_id IS NOT NULL AND NEW.dataset_id IS DISTINCT FROM OLD.dataset_id)
               OR (OLD.run_id IS NOT NULL AND NEW.run_id IS DISTINCT FROM OLD.run_id)
               OR (OLD.model_id IS NOT NULL AND NEW.model_id IS DISTINCT FROM OLD.model_id)
            THEN RAISE EXCEPTION 'Collection application settings are immutable'; END IF;
          ELSE
            IF ROW(NEW.event_id,NEW.study_id,NEW.identity_sha256,NEW.kind,NEW.business_date,NEW.scheduled_at,NEW.spec::jsonb)
               IS DISTINCT FROM ROW(OLD.event_id,OLD.study_id,OLD.identity_sha256,OLD.kind,OLD.business_date,OLD.scheduled_at,OLD.spec::jsonb)
               OR (OLD.task_id IS NOT NULL AND NEW.task_id IS DISTINCT FROM OLD.task_id)
               OR (OLD.acquisition_id IS NOT NULL AND NEW.acquisition_id IS DISTINCT FROM OLD.acquisition_id)
               OR (OLD.stage_json IS NOT NULL AND NEW.stage_json::jsonb IS DISTINCT FROM OLD.stage_json::jsonb)
            THEN RAISE EXCEPTION 'Collection calendar evidence is immutable'; END IF;
          END IF;
          RETURN NEW;
        END $$
    """)
    for name in ("research_collection_applications", "research_collection_calendar"):
        op.execute("CREATE TRIGGER protect_collection_loop BEFORE UPDATE OR DELETE ON public.%s "
                   "FOR EACH ROW EXECUTE FUNCTION public.protect_collection_loop()" % name)


def downgrade() -> None:
    """仅空日历可撤回迁移，禁止删除业务采集与训练证据。"""
    for name in ("research_collection_calendar", "research_collection_applications"):
        op.execute("ALTER TABLE public.%s NO FORCE ROW LEVEL SECURITY" % name)
        if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM public.%s)" % name)).scalar_one():
            raise RuntimeError("Collection application evidence prevents migration downgrade")
    for name in ("research_collection_execution_index", "research_collection_source_retries", "research_collection_calendar", "research_collection_applications"):
        op.drop_table(name)
    op.execute("DROP FUNCTION public.protect_collection_loop()")
    op.drop_constraint("uq_acquisition_study_identity", "input_acquisitions")
    op.drop_constraint("uq_run_study_identity", "research_runs")
    op.drop_constraint("uq_run_dataset_identity", "research_runs")
    op.drop_constraint("uq_model_run_identity", "research_trained_models")
    # 仅撤回本次尚无业务证据的登记；外键继续阻止删除已被方案引用的组件。
    # DDL持有表锁且在同一迁移事务内，失败会恢复原触发器状态。
    op.execute("ALTER TABLE model_component_definitions DISABLE TRIGGER immutable_research")
    op.execute("DELETE FROM model_component_definitions WHERE code='research_training_diagnostics' AND revision=1")
    op.execute("ALTER TABLE model_component_definitions ENABLE TRIGGER immutable_research")
