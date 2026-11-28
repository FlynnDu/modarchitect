# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:08
# @Author  : Codex
# @File    : 0017_collection_tasks.py
"""将实例采样规则、任务和验收回执接入研究库的版本与权限约束。"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

_TABLES = ("research_collection_plans", "research_collection_tasks", "research_collection_submissions")


def upgrade() -> None:
    """新增三张表，沿固定研究实例限制访问并保护不可变证据。"""
    op.create_table(
        "research_collection_plans",
        sa.Column("study_id", sa.Uuid(), primary_key=True),
        sa.Column("design_id", sa.Uuid(), nullable=False),
        sa.Column("design_version_id", sa.Uuid(), nullable=False),
        sa.Column("rules", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["study_id", "design_id", "design_version_id"],
                                ["research_studies.study_id", "research_studies.design_id", "research_studies.design_version_id"],
                                name="fk_collection_plan_study_version"),
    )
    op.create_table(
        "research_collection_tasks",
        sa.Column("task_id", sa.Uuid(), primary_key=True),
        sa.Column("study_id", sa.Uuid(), nullable=False),
        sa.Column("rule_code", sa.String(96), nullable=False),
        sa.Column("window_sha256", sa.String(64), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("scope", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["study_id"], ["research_collection_plans.study_id"], name="fk_collection_task_plan"),
        sa.UniqueConstraint("study_id", "task_id", name="uq_collection_task_study"),
        sa.UniqueConstraint("study_id", "window_sha256", name="uq_collection_task_window"),
    )
    op.create_table(
        "research_collection_submissions",
        sa.Column("task_id", sa.Uuid(), primary_key=True),
        sa.Column("study_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_sha256", sa.String(64), nullable=False),
        sa.Column("submitted_by", sa.String(2000), nullable=False),
        sa.Column("records", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["study_id", "task_id"], ["research_collection_tasks.study_id", "research_collection_tasks.task_id"],
                                name="fk_collection_submission_task"),
    )
    for table in _TABLES:
        relation = "public." + table
        op.execute("ALTER TABLE %s ENABLE ROW LEVEL SECURITY" % relation)
        op.execute("ALTER TABLE %s FORCE ROW LEVEL SECURITY" % relation)
        op.execute("CREATE POLICY ownership ON %s USING (study_id IN (SELECT study_id FROM public.research_studies))" % relation)
        op.execute("CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON %s "
                   "FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()" % relation)


def downgrade() -> None:
    """仅允许在三张表均无业务数据时撤回结构。"""
    connection = op.get_bind()
    for table in reversed(_TABLES):
        op.execute("ALTER TABLE public.%s NO FORCE ROW LEVEL SECURITY" % table)
        if connection.execute(sa.text("SELECT EXISTS (SELECT 1 FROM public.%s)" % table)).scalar_one():
            raise RuntimeError("Collection evidence prevents migration downgrade")
        op.drop_table(table)
