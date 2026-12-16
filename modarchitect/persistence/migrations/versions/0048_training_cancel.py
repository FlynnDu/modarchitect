# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 10:00
# @Author  : Codex
# @File    : 0048_training_cancel.py
"""保留取消意图及实际清理确认状态。"""

from alembic import op
import sqlalchemy as sa

revision = "0048"
down_revision = "0047"
states = "'queued','dispatching','submitted','running','succeeded','failed','uncertain'"


def status_constraint(values):
    """保留原状态约束名称。"""
    op.drop_constraint("ck_research_run_status", "research_runs", type_="check")
    op.create_check_constraint("ck_research_run_status", "research_runs", f"status IN ({values})")


def upgrade():
    """已有运行不生成取消记录。"""
    op.add_column("research_runs", sa.Column("cancellation", sa.JSON()))
    status_constraint(states + ",'cancelling','cancelled'")


def downgrade():
    """存在取消历史时由旧约束拒绝有损回退。"""
    status_constraint(states)
    op.drop_column("research_runs", "cancellation")
