# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 18:48
# @Author  : Codex
# @File    : 0036_collection_micro_environment.py
"""追加微环境原位观测统一结果表（v3），完整保留0033与0034全部既有归档表及回执。"""

from alembic import op
from sqlalchemy import text

from modarchitect.collection_archives import archive_manifest
from modarchitect.persistence.collection_archive_ddl import install_archive_tables
from modarchitect.persistence.collection_archive_store import archive_tables

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def new_tables():
    """只返回v3相对于v1/v2新增的微环境原位观测物理表，未变化项共用原表。"""
    previous = {**archive_tables("2026-12-02.1"), **archive_tables("2026-12-02.2")}
    return {
        code: table
        for code, table in archive_tables("2026-12-03.1").items()
        if code not in previous
    }


def upgrade():
    """新增表复用同一安全安装器（强制RLS、不可变触发器与强类型校验）。"""
    install_archive_tables(op.get_bind(), archive_manifest("2026-12-03.1"), new_tables())


def downgrade():
    """仅当v3未登记且新表无任何记录时允许回退，原v1/v2表和历史证据全部保留。"""
    connection = op.get_bind()
    if connection.scalar(
        text(
            "SELECT EXISTS (SELECT 1 FROM public.research_collection_archive_registrations "
            "WHERE version='2026-12-03.1')"
        )
    ):
        raise RuntimeError("Registered v3 collection work groups prevent downgrade")
    for table in reversed(list(new_tables().values())):
        op.execute("ALTER TABLE public.%s NO FORCE ROW LEVEL SECURITY" % table.name)
        if connection.scalar(text("SELECT EXISTS (SELECT 1 FROM public.%s)" % table.name)):
            raise RuntimeError("Structured v3 micro-environment evidence prevents downgrade")
        table.drop(connection)
