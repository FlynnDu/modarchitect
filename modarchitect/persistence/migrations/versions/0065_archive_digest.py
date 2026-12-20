# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 21:30
# @Author  : Codex
# @File    : 0065_archive_digest.py
"""原位转换归档合同摘要，保留完整签名、来源校验和既有对象身份。"""

from alembic import op
import sqlalchemy as sa

from modarchitect.persistence.collection_archive_store import TABLES
from modarchitect.persistence.register_collection_archives import refresh_staged_archive_schema


revision = "0065_archive_digest"
down_revision = "0064_shared_classes"
branch_labels = None
depends_on = None


def _migrate(forward):
    """仅转换受管采集表中的副本，人工及第三方原件仍以原格式核对。"""
    conn = op.get_bind()
    guard = conn.scalar(sa.text("SELECT pg_get_functiondef('public.validate_collection_archive()'::regprocedure)"))
    marker = "NEW.archive_contract_sha256"
    encoded = f"encode({marker}, 'hex')"
    if guard.count(marker) != 3 or guard.count(encoded) != (0 if forward else 3):
        raise ValueError("Unexpected archive contract guard")
    # 利用原有 NOT NULL 拒绝非规范旧值，避免 decode 接受大写或空格后无法原样回退。
    conversion = ("""bytea USING CASE WHEN length(archive_contract_sha256)=64 AND
                  archive_contract_sha256=encode(decode(archive_contract_sha256, 'hex'), 'hex')
                  THEN decode(archive_contract_sha256, 'hex') END""" if forward
                  else "varchar(64) USING encode(archive_contract_sha256, 'hex')")
    for table in TABLES.values():
        conn.exec_driver_sql(f"ALTER TABLE public.{table.name} ALTER COLUMN archive_contract_sha256 TYPE {conversion}")
    conn.exec_driver_sql(guard.replace(marker, encoded) if forward else guard.replace(encoded, marker))
    refresh_staged_archive_schema(conn, text_digest=not forward)


def upgrade():
    """完整的 SHA-256 按 32 字节存储。"""
    _migrate(True)


def downgrade():
    """无损恢复规范小写十六进制。"""
    _migrate(False)
