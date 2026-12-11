# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 22:42
# @Author  : Codex
# @File    : 0044_manual_collection_dispatch.py
"""同事务记录手工任务派发意图、租期及脱敏失败，保留自动取数截止语义。"""

from alembic import op
import sqlalchemy as sa

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """旧记录仅恢复活跃未下发任务，列级维护授权不扩大至身份字段。"""
    op.add_column("research_collection_execution_index", sa.Column("manual_dispatch_after", sa.DateTime(timezone=True)))
    op.add_column("research_collection_execution_index", sa.Column("manual_dispatch_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("research_collection_execution_index", sa.Column("manual_dispatch_error", sa.String(64)))
    op.create_check_constraint("ck_manual_dispatch_attempts", "research_collection_execution_index", "manual_dispatch_attempts >= 0")
    op.create_index("ix_manual_dispatch_due", "research_collection_execution_index", ["manual_dispatch_after", "study_id"],
                    postgresql_where=sa.text("manual_dispatch_after IS NOT NULL"))
    op.execute("""UPDATE research_collection_execution_index x SET manual_dispatch_after=now()
      FROM research_collection_applications a WHERE a.study_id=x.study_id AND a.status='active'
      AND EXISTS (SELECT 1 FROM research_collection_calendar e WHERE e.study_id=x.study_id
        AND e.kind='manual' AND e.task_id IS NULL AND e.status NOT IN ('superseded','not_applicable'))""")
    op.execute("""DO $$ DECLARE entry record; BEGIN
      FOR entry IN SELECT DISTINCT grantee FROM information_schema.column_privileges
        WHERE table_schema='public' AND table_name='research_collection_execution_index'
          AND column_name='last_tick' AND privilege_type='UPDATE'
      LOOP
        EXECUTE format('GRANT UPDATE (manual_dispatch_after, manual_dispatch_attempts, manual_dispatch_error) ON public.research_collection_execution_index TO %I', entry.grantee);
      END LOOP;
    END $$""")


def downgrade() -> None:
    """存在未完成派发时拒绝丢弃执行意图。"""
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM research_collection_execution_index WHERE manual_dispatch_after IS NOT NULL)")):
        raise RuntimeError("Pending manual collection dispatch prevents migration downgrade")
    op.drop_index("ix_manual_dispatch_due", table_name="research_collection_execution_index")
    op.drop_constraint("ck_manual_dispatch_attempts", "research_collection_execution_index", type_="check")
    for column in ("manual_dispatch_error", "manual_dispatch_attempts", "manual_dispatch_after"):
        op.drop_column("research_collection_execution_index", column)
