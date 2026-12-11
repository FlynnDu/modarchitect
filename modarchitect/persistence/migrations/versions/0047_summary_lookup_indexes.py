# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 18:25
# @Author  : Codex
# @File    : 0047_summary_lookup_indexes.py
"""将查询索引并发构建独立于摘要回填事务，保留可诊断的重试状态。"""

from alembic import op
import sqlalchemy as sa

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_research_runs_dataset_kind_created", "research_runs", "dataset_snapshot_id, kind, created_at DESC, run_id DESC"),
    ("ix_collection_adoptions_study_created", "research_collection_adoptions", "study_id, created_at"),
    ("ix_collection_submissions_study_created", "research_collection_submissions", "study_id, created_at"),
)


def upgrade() -> None:
    """事务外构建；同名无效或不同定义索引必须显式处置，不能误报成功。"""
    with op.get_context().autocommit_block():
        for name, table, columns in INDEXES:
            op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS %s ON public.%s (%s)" % (name, table, columns))
            valid = op.get_bind().execute(sa.text("""SELECT i.indisvalid AND pg_get_indexdef(i.indexrelid)=:definition
              FROM pg_index i WHERE i.indexrelid=to_regclass(:name)"""),
              {"name": "public." + name, "definition": "CREATE INDEX %s ON public.%s USING btree (%s)" % (name, table, columns)}).scalar_one()
            if not valid:
                raise RuntimeError("Summary lookup index is invalid or differs: %s" % name)


def downgrade() -> None:
    """只移除本迁移的非唯一查询索引，不触及任何业务事实。"""
    with op.get_context().autocommit_block():
        for name, _, _ in reversed(INDEXES):
            op.execute("DROP INDEX CONCURRENTLY IF EXISTS public.%s" % name)
