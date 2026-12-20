# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 15:18
# @Author  : Codex
# @File    : 0053_manual_routes.py
"""仅切换 2.0 当前人工项的物理路由，不更改历史版本、资格或原始值。"""

from alembic import op
from sqlalchemy import text

from modarchitect.collection_archives import archive_manifest

revision = "0053_manual_routes"
down_revision = "0052_shared_readings"
branch_labels = None
depends_on = None


def _route(*, reverse: bool) -> None:
    """独立安装的业务目录可晚于 Research 建立，已有目录只接受准确的源表或目标表。"""
    conn = op.get_bind()
    if not conn.scalar(text("SELECT to_regclass('business_collection_draft.collection_item_versions')")):
        return
    conn.execute(text("SET LOCAL lock_timeout='5s'"))
    conn.execute(text("LOCK TABLE business_collection_draft.collection_item_versions IN SHARE ROW EXCLUSIVE MODE"))
    manifest = archive_manifest("2026-12-03.1")
    profiles = {p["code"]: p["storage_table"] for p in manifest["profiles"]}
    rows = {(code, version): relation for code, version, relation in conn.execute(text("""
        SELECT item_code,item_version,storage_relation::oid
        FROM business_collection_draft.collection_item_versions WHERE collection_kind='manual'
    """))}
    tables = dict(conn.execute(text("SELECT relname,oid FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r'")).all())
    changes = []
    for item in manifest["items"]:
        pair = item["item_code"], item["item_version"]
        if pair not in rows:
            continue
        profile = item["profile_code"]
        old, new = tables[profiles[profile]], tables["research_shared_" + profile]
        if reverse:
            old, new = new, old
        if rows[pair] not in (old, new):
            raise ValueError("Unexpected manual collection storage relation")
        if rows[pair] != new:
            changes.append(dict(code=pair[0], version=pair[1], target=new))
    if changes:
        conn.execute(text("""
            UPDATE business_collection_draft.collection_item_versions SET storage_relation=CAST(:target AS regclass)
            WHERE item_code=:code AND item_version=:version AND collection_kind='manual'
        """), changes)


def upgrade() -> None:
    """切换当前人工项目录。"""
    _route(reverse=False)


def downgrade() -> None:
    """恢复原登记表名，不动共享作业及其采用关系。"""
    _route(reverse=True)
