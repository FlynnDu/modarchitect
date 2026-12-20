# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 19:20
# @Author  : Codex
# @File    : 0063_dispatch_attempts.py
"""派发失败只保留连续失败次数，固定的对外错误码由读取端还原。"""

from alembic import op
import sqlalchemy as sa


revision = "0063_dispatch_attempts"
down_revision = "0062_form_choices"
branch_labels = None
depends_on = None

TABLE = "research_collection_execution_index"


def upgrade():
    """遇到其他错误含义或次数矛盾时保留原记录并中断迁移。"""
    op.execute(f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(sa.text(f"""
        SELECT EXISTS (SELECT FROM {TABLE} WHERE manual_dispatch_error IS DISTINCT FROM
          CASE WHEN manual_dispatch_attempts > 0 THEN 'manual_dispatch_unavailable' END)
    """)):
        raise ValueError("Manual dispatch failures differ from retry counters")
    op.drop_column(TABLE, "manual_dispatch_error")


def downgrade():
    """只恢复原有可修改重试次数的角色所需的列权限。"""
    op.add_column(TABLE, sa.Column("manual_dispatch_error", sa.String(64)))
    op.execute(f"UPDATE {TABLE} SET manual_dispatch_error='manual_dispatch_unavailable' WHERE manual_dispatch_attempts>0")
    op.execute(f"""DO $$ DECLARE entry record; BEGIN
      FOR entry IN SELECT DISTINCT grantee FROM information_schema.column_privileges
        WHERE table_schema='public' AND table_name='{TABLE}'
          AND column_name='manual_dispatch_attempts' AND privilege_type='UPDATE'
      LOOP
        EXECUTE format('GRANT UPDATE (manual_dispatch_error) ON public.{TABLE} TO %I', entry.grantee);
      END LOOP;
    END $$""")
