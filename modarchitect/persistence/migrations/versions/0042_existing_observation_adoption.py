# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:17
# @Author  : Codex
# @File    : 0042_existing_observation_adoption.py
"""明确授权同一采集人使用已有观测，采用与新采集事实保持分离。"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade():
    """原观测不复制，采用桥只追加原ID、字段集合、准确表单修订和回执。"""
    op.create_table(
        "research_collection_reuse_grants",
        sa.Column("grant_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "target_job_id",
            sa.Uuid(),
            sa.ForeignKey("research_collection_jobs.job_id"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "source_job_id",
            sa.Uuid(),
            sa.ForeignKey("research_collection_jobs.job_id"),
            nullable=False,
        ),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_sha256", sa.String(64), nullable=False),
        sa.Column("manifest_json", JSONB, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "target_job_id <> source_job_id", name="ck_reuse_different_jobs"
        ),
        sa.CheckConstraint(
            "request_sha256 ~ '^[a-f0-9]{64}$'", name="ck_reuse_request_digest"
        ),
    )
    op.add_column(
        "research_collection_adoptions",
        sa.Column(
            "reuse_grant_id",
            sa.Uuid(),
            sa.ForeignKey("research_collection_reuse_grants.grant_id"),
        ),
    )
    op.execute(
        "ALTER TABLE public.research_collection_reuse_grants ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE public.research_collection_reuse_grants FORCE ROW LEVEL SECURITY"
    )
    op.execute(
        "CREATE POLICY ownership ON public.research_collection_reuse_grants USING (target_job_id IN (SELECT job_id FROM public.research_collection_jobs) AND source_job_id IN (SELECT job_id FROM public.research_collection_jobs))"
    )
    op.execute(
        "CREATE TRIGGER preserve_shared_evidence BEFORE UPDATE OR DELETE ON public.research_collection_reuse_grants FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()"
    )
    op.execute("""DO $$ DECLARE entry record; BEGIN
      FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
        WHERE table_schema='public' AND table_name='research_studies' AND privilege_type='INSERT' AND grantee <> 'PUBLIC'
      LOOP EXECUTE format('GRANT SELECT,INSERT ON public.research_collection_reuse_grants TO %I',entry.grantee); END LOOP;
    END $$""")
    op.execute("""CREATE FUNCTION public.check_existing_observation_grant() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
    DECLARE target record; source record; ref text;
    BEGIN
      SELECT * INTO STRICT target FROM public.research_collection_jobs WHERE job_id=NEW.target_job_id;
      SELECT * INTO STRICT source FROM public.research_collection_jobs WHERE job_id=NEW.source_job_id;
      IF target.resource_scope_id <> source.resource_scope_id OR (current_setting('modarchitect.company_source',true)='modarchitect_workspace' AND target.subject <> source.subject)
        OR target.collector_ref <> source.collector_ref OR target.bucket_sha256 <> source.bucket_sha256
        OR EXISTS(SELECT 1 FROM public.research_collection_captures WHERE job_id=NEW.target_job_id)
        OR EXISTS(SELECT 1 FROM public.research_shared_observations WHERE job_id=NEW.target_job_id)
        OR NEW.manifest_json->>'format' IS DISTINCT FROM 'shared_reuse_grant_v1'
        OR COALESCE(jsonb_array_length(NEW.manifest_json->'observation_ids'),0) NOT BETWEEN 1 AND 200
      THEN RAISE EXCEPTION 'Existing-data grant differs from assignee, physical scope or original occurrence'; END IF;
      FOR ref IN SELECT value FROM jsonb_array_elements_text(NEW.manifest_json->'observation_ids') LOOP
        IF NOT EXISTS(SELECT 1 FROM public.research_shared_observations WHERE observation_id=ref::uuid AND job_id=NEW.source_job_id)
        THEN RAISE EXCEPTION 'Existing-data grant requires direct canonical originals, not chained grants'; END IF;
      END LOOP;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER existing_observation_grant BEFORE INSERT ON public.research_collection_reuse_grants FOR EACH ROW EXECUTE FUNCTION public.check_existing_observation_grant()"
    )
    op.execute("""CREATE OR REPLACE FUNCTION public.check_shared_adoption_observations() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
    DECLARE job uuid; source uuid; wanted jsonb; record jsonb; fields jsonb; permitted jsonb;
    BEGIN
      SELECT job_id, (SELECT jsonb_agg(v->>'field_code' ORDER BY v->>'field_code') FROM jsonb_array_elements(rule_json->'indicators') v)
        INTO STRICT job,wanted FROM public.research_collection_job_members WHERE member_id=NEW.member_id;
      source := job;
      IF NEW.reuse_grant_id IS NOT NULL THEN
        SELECT source_job_id,manifest_json->'observation_ids' INTO STRICT source,permitted
          FROM public.research_collection_reuse_grants WHERE grant_id=NEW.reuse_grant_id AND target_job_id=job;
      END IF;
      IF NEW.manifest_json->>'format' IS DISTINCT FROM 'shared_adoption_v1'
        OR COALESCE(jsonb_array_length(NEW.manifest_json->'records'),0) NOT BETWEEN 1 AND 200
      THEN RAISE EXCEPTION 'Shared adoption manifest differs'; END IF;
      FOR record IN SELECT value FROM jsonb_array_elements(NEW.manifest_json->'records') LOOP
        SELECT jsonb_agg(value ORDER BY value) INTO fields FROM jsonb_array_elements(record->'fields');
        IF fields IS DISTINCT FROM wanted OR NOT EXISTS(SELECT 1 FROM public.research_shared_observations o
          WHERE o.observation_id=(record->>'observation_id')::uuid AND o.job_id=source
          AND o.record_ref=record->'header'->>'record_ref' AND o.observed_on=(record->'header'->>'observed_on')::date)
          OR (permitted IS NOT NULL AND NOT (permitted @> jsonb_build_array(record->>'observation_id')))
          OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(record->'fields') f WHERE NOT EXISTS(
            SELECT 1 FROM public.research_shared_observation_fields v WHERE v.observation_id=(record->>'observation_id')::uuid AND v.field_code=f))
        THEN RAISE EXCEPTION 'Shared adoption lacks exact originals or explicit existing-data authorization'; END IF;
      END LOOP;
      RETURN NEW;
    END $$""")
    op.execute("""CREATE FUNCTION public.check_existing_grant_complete() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
    DECLARE expected integer; actual integer;
    BEGIN
      expected := jsonb_array_length(NEW.manifest_json->'receipt'->'adoptions');
      SELECT count(*) INTO actual FROM public.research_collection_adoptions WHERE reuse_grant_id=NEW.grant_id;
      IF expected IS NULL OR expected < 1 OR expected <> actual
        OR NEW.manifest_json->'receipt'->>'grant_id' IS DISTINCT FROM NEW.grant_id::text
        OR EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.manifest_json->'receipt'->'adoptions') r WHERE NOT EXISTS(
          SELECT 1 FROM public.research_collection_adoptions a WHERE a.reuse_grant_id=NEW.grant_id
          AND a.task_id=(r->>'task_id')::uuid AND a.study_id=(r->>'study_id')::uuid AND a.submission_id=(r->>'submission_id')::uuid))
      THEN RAISE EXCEPTION 'Existing-data grant differs from atomic adoption receipt'; END IF;
      RETURN NULL;
    END $$""")
    for function in (
        "check_existing_observation_grant",
        "check_shared_adoption_observations",
        "check_existing_grant_complete",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION public.{function}() FROM PUBLIC")
    op.execute(
        "CREATE CONSTRAINT TRIGGER complete_existing_grant AFTER INSERT ON public.research_collection_reuse_grants DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_existing_grant_complete()"
    )


def downgrade():
    """已采用的来源授权不能通过降级删除。"""
    raise RuntimeError(
        "Existing observation evidence requires a forward corrective migration"
    )
