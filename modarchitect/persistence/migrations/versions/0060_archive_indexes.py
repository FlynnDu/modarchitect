# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 18:41
# @Author  : Codex
# @File    : 0060_archive_indexes.py
"""仅让实际来源占用唯一索引，不改动任何观测、回执、审批或 RLS。"""

from alembic import op
from sqlalchemy import inspect

from modarchitect.persistence.collection_archive_store import archive_source_indexes, archive_tables


revision = "0060_archive_indexes"
down_revision = "0059_metric_codes"
branch_labels = None
depends_on = None


def upgrade():
    """安装包新建表已带条件索引。已有表先建新索引，再撤去同列的全表唯一约束。"""
    conn = op.get_bind()
    tables = {table.name: table for table in archive_tables().values()}
    old = inspect(conn).get_multi_unique_constraints(schema="public", filter_names=list(tables))
    for name, table in tables.items():
        constraints = {tuple(c["column_names"]): c["name"] for c in old.get(("public", name), ())}
        for index in table.indexes:
            legacy = constraints.get(tuple(index.columns.keys()))
            if legacy:
                index.create(conn)
                op.drop_constraint(legacy, name, schema="public", type_="unique")
    archive_source_indexes(conn)


def downgrade():
    """在同一事务中恢复包含空来源的原唯一约束。"""
    conn = op.get_bind()
    for table in archive_tables().values():
        for index in table.indexes:
            op.create_unique_constraint(None, table.name, index.columns.keys(), schema="public")
            index.drop(conn)
