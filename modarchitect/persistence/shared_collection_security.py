# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:09
# @Author  : Codex
# @File    : shared_collection_security.py
"""启动时核实批次/共享事实的真实RLS、追加权限和关键关系触发器。"""

from sqlalchemy import text

from .batch_implementation_store import batches, members
from .shared_collection_tables import TABLES


def verify_shared_runtime_role(engine):
    """新库未迁移或运行角色能覆盖事实时关闭执行，不静默降级到复制JSON。"""
    names = [batches.name, members.name, *(table.name for table in TABLES)]
    required_triggers = {
        "shared_member_plan",
        "shared_task_assignment",
        "shared_adoption_observations",
        "complete_shared_capture",
        "shared_task_no_legacy_copy",
        "shared_job_business",
        "existing_observation_grant",
        "complete_existing_grant",
    }
    with engine.connect() as connection:
        rows = (
            connection.execute(
                text("""SELECT c.relname,c.relkind,c.relrowsecurity,c.relforcerowsecurity,
          pg_has_role(c.relowner,'MEMBER') AS owns,
          has_table_privilege(current_user,c.oid,'SELECT') AS reads,
          has_table_privilege(current_user,c.oid,'INSERT') AS appends,
          has_table_privilege(current_user,c.oid,'UPDATE') AS updates,
          has_table_privilege(current_user,c.oid,'DELETE') AS deletes,
          has_table_privilege(current_user,c.oid,'TRUNCATE') AS truncates
          FROM pg_class c WHERE c.relnamespace='public'::regnamespace AND c.relname=ANY(:names)"""),
                {"names": names},
            )
            .mappings()
            .all()
        )
        triggers = set(
            connection.execute(
                text("""SELECT t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
          WHERE c.relnamespace='public'::regnamespace AND t.tgname=ANY(:names) AND t.tgenabled='O'"""),
                {"names": sorted(required_triggers)},
            ).scalars()
        )
        identity_columns = connection.scalar(
            text("""SELECT count(*) FROM information_schema.columns
          WHERE table_schema='public' AND table_name='research_collection_jobs' AND data_type='bigint'
          AND column_name IN ('company_id','entity_id','entity_info_id','site_id') AND is_nullable='NO'""")
        )
        series_ready = connection.scalar(text("""
          SELECT EXISTS(SELECT FROM pg_trigger t JOIN pg_attribute a ON a.attrelid=t.tgrelid
            WHERE t.tgrelid='public.research_shared_micro_environment'::regclass
              AND t.tgname='shared_result_job' AND t.tgenabled='O'
              AND t.tgfoid=to_regprocedure('public.check_micro_readings()')
              AND a.attname='reading_no' AND a.attnotnull AND NOT a.attisdropped)
            AND has_function_privilege(current_user,
              'public.shared_job_execution_members(uuid,text)', 'EXECUTE')
        """))
        physical_key = connection.scalar(
            text("""SELECT count(*) FROM information_schema.columns
              WHERE table_schema='public' AND table_name='research_collection_jobs'
              AND column_name='physical_sha256' AND is_nullable='NO'""")
        )
    if (
        len(rows) != len(names)
        or not series_ready
        or physical_key != 1
        or triggers != required_triggers
        or identity_columns != 4
        or any(
            row["relkind"] != "r"
            or not (
                row["relrowsecurity"]
                and row["relforcerowsecurity"]
                and row["reads"]
                and row["appends"]
            )
            or row["owns"]
            or row["updates"]
            or row["deletes"]
            or row["truncates"]
            for row in rows
        )
    ):
        raise RuntimeError(
            "Batch/shared collection migration, immutable relationships or runtime row security is unsafe"
        )
