# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 13:31
# @Author  : Codex
# @File    : 0029_daily_training.py
"""每日训练只追加独立周期，保留首轮与所有已封存身份。"""

from alembic import op
import sqlalchemy as sa

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """新增按研究隔离的日周期及不可覆盖的运行关联。"""
    op.create_table("research_daily_training",
        sa.Column("study_id", sa.Uuid(), sa.ForeignKey("research_collection_applications.study_id"), primary_key=True),
        sa.Column("scheduled_date", sa.Date(), primary_key=True),
        sa.Column("training_json", sa.JSON(), nullable=False),
        sa.Column("dataset_id", sa.Uuid()), sa.Column("run_id", sa.Uuid()), sa.Column("model_id", sa.Uuid()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["dataset_id", "study_id"], ["research_dataset_snapshots.dataset_id", "research_dataset_snapshots.study_id"]),
        sa.ForeignKeyConstraint(["run_id", "study_id"], ["research_runs.run_id", "research_runs.study_id"]),
        sa.ForeignKeyConstraint(["run_id", "dataset_id"], ["research_runs.run_id", "research_runs.dataset_snapshot_id"]),
        sa.ForeignKeyConstraint(["model_id", "run_id"], ["research_trained_models.model_id", "research_trained_models.run_id"]),
        sa.CheckConstraint("run_id IS NULL OR dataset_id IS NOT NULL", name="ck_daily_training_run"),
        sa.CheckConstraint("model_id IS NULL OR run_id IS NOT NULL", name="ck_daily_training_model"))
    op.execute("ALTER TABLE public.research_daily_training ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_daily_training FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY ownership ON public.research_daily_training USING (study_id IN (SELECT study_id FROM public.research_studies))")
    op.execute("""
        CREATE FUNCTION public.protect_daily_training() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Daily training evidence is immutable'; END IF;
          IF ROW(NEW.study_id,NEW.scheduled_date,NEW.created_at) IS DISTINCT FROM ROW(OLD.study_id,OLD.scheduled_date,OLD.created_at)
             OR (OLD.dataset_id IS NOT NULL AND NEW.dataset_id IS DISTINCT FROM OLD.dataset_id)
             OR (OLD.run_id IS NOT NULL AND NEW.run_id IS DISTINCT FROM OLD.run_id)
             OR (OLD.model_id IS NOT NULL AND NEW.model_id IS DISTINCT FROM OLD.model_id)
          THEN RAISE EXCEPTION 'Daily training identities are immutable'; END IF;
          RETURN NEW;
        END $$
    """)
    op.execute("CREATE TRIGGER protect_daily_training BEFORE UPDATE OR DELETE ON public.research_daily_training FOR EACH ROW EXECUTE FUNCTION public.protect_daily_training()")


def downgrade() -> None:
    """有周期证据时拒绝撤回，避免丢失每日训练历史。"""
    op.execute("ALTER TABLE public.research_daily_training NO FORCE ROW LEVEL SECURITY")
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM public.research_daily_training)")).scalar_one():
        raise RuntimeError("Daily training evidence prevents migration downgrade")
    op.drop_table("research_daily_training")
    op.execute("DROP FUNCTION public.protect_daily_training()")
