# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 17:08
# @Author  : Codex
# @File    : collection_archive_ddl.py
"""复用准确合同安装结果表的来源核验、强制RLS及最小权限，不改变科学定义。"""

import json
from sqlalchemy import text
from ..collection_archives import archive_profile
from ..contracts.identifiers import identity_sha256
from .collection_archive_store import COMMON_COLUMNS


def _literal(value: str) -> str:
    """只接受随包准确合同序列化结果作为DDL常量。"""
    return "'" + value.replace("'", "''") + "'"


def install_archive_tables(connection, manifest: dict, tables: dict) -> None:
    """在迁移事务为指定的新表安装同一安全合同；调用方固定准确版本。"""
    def execute(statement):
        """按SQLAlchemy文本执行，保留格式字符串的原始百分号。"""
        connection.execute(text(statement))
    # 0033–0036 的物理定义必须先按旧类型安装，再由 0064 统一转换。
    from .collection_archive_store import _build_tables
    original = _build_tables(legacy=True)
    for code in tables:
        table = original[code]
        table.create(connection, checkfirst=True)
        relation = "public." + table.name
        definitions = {}
        for item in (*manifest["items"], *manifest["automatic_items"]):
            if item["profile_code"] == code:
                definitions[item["item_code"] + "@" + item["item_version"]] = {
                    **item, "archive_contract_sha256": identity_sha256({"item": item, "profile": archive_profile(code)})}
        execute("ALTER TABLE %s ENABLE ROW LEVEL SECURITY" % relation)
        execute("ALTER TABLE %s FORCE ROW LEVEL SECURITY" % relation)
        execute("CREATE POLICY ownership ON %s USING (study_id IN (SELECT study_id FROM public.research_studies)) WITH CHECK (study_id IN (SELECT study_id FROM public.research_studies))" % relation)
        execute("CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON %s FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()" % relation)
        arguments = ",".join(_literal(v) for v in (code, json.dumps(definitions, ensure_ascii=False), json.dumps(sorted(COMMON_COLUMNS))))
        execute("CREATE TRIGGER validate_archive BEFORE INSERT ON %s FOR EACH ROW EXECUTE FUNCTION public.validate_collection_archive(%s)" % (relation, arguments))
        execute("""DO $$ DECLARE entry record; BEGIN
            FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
            WHERE table_schema='public' AND table_name='research_collection_submissions'
              AND privilege_type='INSERT' AND grantee<>'PUBLIC'
            LOOP EXECUTE format('GRANT SELECT, INSERT ON %s TO %%I',entry.grantee); END LOOP;
            END $$""" % relation)
