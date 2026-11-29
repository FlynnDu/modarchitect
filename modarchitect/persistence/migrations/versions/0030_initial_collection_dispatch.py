# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 17:47
# @Author  : Codex
# @File    : 0030_initial_collection_dispatch.py
"""实施事务记录初始自动补投，保留旧研究日历和来源身份。"""

from alembic import op
import sqlalchemy as sa

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """现有索引补充可恢复领取状态，旧实施保持空值等待明确重放。"""
    op.add_column("research_collection_execution_index", sa.Column("initial_collection_until", sa.DateTime(timezone=True)))
    op.add_column("research_collection_execution_index", sa.Column("initial_dispatch_after", sa.DateTime(timezone=True)))
    op.create_check_constraint("ck_collection_initial_dispatch", "research_collection_execution_index",
        "(initial_collection_until IS NULL) = (initial_dispatch_after IS NULL)")
    # 沿用已有执行索引的列级维护权限，不引入角色、不扩大到整表更新。
    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.column_privileges
          WHERE table_schema='public' AND table_name='research_collection_execution_index'
            AND column_name='last_tick' AND privilege_type='UPDATE'
        LOOP
          EXECUTE format('GRANT UPDATE (initial_collection_until, initial_dispatch_after) ON public.research_collection_execution_index TO %I', entry.grantee);
        END LOOP;
    END $$""")


def downgrade() -> None:
    """有未完成补投时拒绝移除，避免悄悄丢失持久实施请求。"""
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM research_collection_execution_index WHERE initial_collection_until IS NOT NULL)")).scalar_one():
        raise RuntimeError("Pending initial collection dispatch prevents migration downgrade")
    op.drop_constraint("ck_collection_initial_dispatch", "research_collection_execution_index", type_="check")
    op.drop_column("research_collection_execution_index", "initial_dispatch_after")
    op.drop_column("research_collection_execution_index", "initial_collection_until")
