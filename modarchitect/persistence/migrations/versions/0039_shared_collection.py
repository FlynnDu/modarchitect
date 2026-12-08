# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:17
# @Author  : Codex
# @File    : 0039_shared_collection.py
"""安装人员作业与原始观测采用合同，不改写旧study归档。"""

from alembic import op
from sqlalchemy import text
from importlib.resources import files

from modarchitect.collection_archives import archive_manifest

RESULT_RELATIONS = {
    profile["code"]: "research_shared_" + profile["code"]
    for profile in archive_manifest("2026-12-03.1")["profiles"]
}
RELATIONS = (
    "research_collection_jobs",
    "research_collection_job_members",
    "research_collection_job_tasks",
    "research_collection_captures",
    "research_shared_observations",
    "research_shared_observation_fields",
    "research_collection_adoptions",
    "research_collection_specimen_uses",
    *RESULT_RELATIONS.values(),
)

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade():
    """准确科学列、强制RLS与追加约束共用安装，不允许依赖JSON数值兜底。"""
    connection = op.get_bind()
    connection.execute(
        text(
            files("modarchitect.persistence.migrations")
            .joinpath("sql/0038_shared_collection.sql")
            .read_text(encoding="utf-8")
        )
    )
    conditions = {
        "research_collection_jobs": "resource_scope_id IN (SELECT resource_scope_id FROM public.resource_scopes) AND subject=current_setting('modarchitect.subject',true)",
        "research_collection_job_members": "job_id IN (SELECT job_id FROM public.research_collection_jobs) AND study_id IN (SELECT study_id FROM public.research_studies)",
        "research_collection_job_tasks": "member_id IN (SELECT member_id FROM public.research_collection_job_members) AND task_id IN (SELECT task_id FROM public.research_collection_tasks)",
        "research_collection_captures": "job_id IN (SELECT job_id FROM public.research_collection_jobs)",
        "research_shared_observations": "job_id IN (SELECT job_id FROM public.research_collection_jobs)",
        "research_shared_observation_fields": "observation_id IN (SELECT observation_id FROM public.research_shared_observations) AND capture_id IN (SELECT capture_id FROM public.research_collection_captures)",
        "research_collection_adoptions": "member_id IN (SELECT member_id FROM public.research_collection_job_members) AND task_id IN (SELECT task_id FROM public.research_collection_tasks)",
        "research_collection_specimen_uses": "resource_scope_id IN (SELECT resource_scope_id FROM public.resource_scopes) AND job_id IN (SELECT job_id FROM public.research_collection_jobs)",
    }
    result_condition = conditions["research_shared_observation_fields"]
    for name in RELATIONS:
        condition = conditions.get(name, result_condition)
        op.execute(f"ALTER TABLE public.{name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY ownership ON public.{name} USING ({condition}) WITH CHECK ({condition})"
        )
        op.execute(
            f"CREATE TRIGGER preserve_shared_evidence BEFORE UPDATE OR DELETE ON public.{name} FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()"
        )
        connection.execute(
            text(
                """DO $$ DECLARE entry record; BEGIN
          FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
            WHERE table_schema='public' AND table_name='research_studies' AND privilege_type='INSERT' AND grantee <> 'PUBLIC'
          LOOP EXECUTE format('GRANT SELECT,INSERT ON public."""
                + name
                + """ TO %I',entry.grantee); END LOOP;
        END $$"""
            )
        )
    cases = " ".join(
        "WHEN " + "'" + code + "' THEN relation_name := '" + name + "';"
        for code, name in RESULT_RELATIONS.items()
    )
    op.execute(
        """CREATE FUNCTION public.check_shared_field_source() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE relation_name text; valid boolean;
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM public.research_shared_observations o JOIN public.research_collection_captures c
        ON o.job_id=c.job_id WHERE o.observation_id=NEW.observation_id AND c.capture_id=NEW.capture_id)
      THEN RAISE EXCEPTION 'Observation and capture jobs differ'; END IF;
      CASE NEW.profile_code """
        + cases
        + """ ELSE RAISE EXCEPTION 'Unknown shared profile'; END CASE;
      EXECUTE format('SELECT EXISTS(SELECT 1 FROM public.%I WHERE result_id=$1 AND observation_id=$2 AND capture_id=$3 AND %I IS NOT NULL)',relation_name,NEW.field_code)
        INTO valid USING NEW.result_id,NEW.observation_id,NEW.capture_id;
      IF NOT valid THEN RAISE EXCEPTION 'Shared field lacks its exact typed result'; END IF;
      RETURN NEW;
    END $$"""
    )
    op.execute(
        "CREATE TRIGGER shared_field_source BEFORE INSERT ON public.research_shared_observation_fields FOR EACH ROW EXECUTE FUNCTION public.check_shared_field_source()"
    )
    op.execute("""CREATE FUNCTION public.check_shared_adoption() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM public.research_collection_job_tasks l
        WHERE l.task_id=NEW.task_id AND l.member_id=NEW.member_id AND l.study_id=NEW.study_id)
        OR EXISTS (SELECT 1 FROM public.research_collection_submissions WHERE task_id=NEW.task_id)
      THEN RAISE EXCEPTION 'Adoption task membership differs or has historical receipt'; END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER shared_adoption_source BEFORE INSERT ON public.research_collection_adoptions FOR EACH ROW EXECUTE FUNCTION public.check_shared_adoption()"
    )


def downgrade():
    """任何已登记作业即保留关系证据；只允许空环境回退。"""
    connection = op.get_bind()
    for name in RELATIONS:
        if connection.scalar(text(f"SELECT EXISTS(SELECT 1 FROM public.{name})")):
            raise RuntimeError("Shared collection evidence prevents downgrade")
    for name in reversed(RELATIONS):
        op.drop_table(name)
    op.execute("DROP FUNCTION public.check_shared_field_source()")
    op.execute("DROP FUNCTION public.check_shared_adoption()")
