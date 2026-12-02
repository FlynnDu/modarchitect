# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 17:08
# @Author  : Codex
# @File    : 0034_collection_work_groups.py
"""追加实际生产作业的统一结果表，完整保留0033历史表、回执及来源标记。"""

from alembic import op
from sqlalchemy import text

from modarchitect.collection_archives import archive_manifest
from modarchitect.persistence.collection_archive_ddl import install_archive_tables
from modarchitect.persistence.collection_archive_store import archive_tables

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def new_tables():
    """只返回v2相对于v1新增的物理表，未变化项共用原表。"""
    previous = archive_tables("2026-12-02.1")
    return {code: table for code, table in archive_tables("2026-12-02.2").items() if code not in previous}


def upgrade():
    """新增表使用同一安全安装器，不复制来源检查或修改旧触发器。"""
    install_archive_tables(op.get_bind(), archive_manifest("2026-12-02.2"), new_tables())


def downgrade():
    """只有无登记、无结果的v2才允许撤销，原v1的表和证据全部保留。"""
    connection = op.get_bind()
    if connection.scalar(text("SELECT EXISTS (SELECT 1 FROM public.research_collection_archive_registrations WHERE version='2026-12-02.2')")):
        raise RuntimeError("Registered collection work groups prevent downgrade")
    for table in reversed(list(new_tables().values())):
        op.execute("ALTER TABLE public.%s NO FORCE ROW LEVEL SECURITY" % table.name)
        if connection.scalar(text("SELECT EXISTS (SELECT 1 FROM public.%s)" % table.name)):
            raise RuntimeError("Structured collection work group evidence prevents downgrade")
        table.drop(connection)
