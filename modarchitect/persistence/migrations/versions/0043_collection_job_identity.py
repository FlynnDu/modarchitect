# -*- coding: utf-8 -*-
# @Time    : 2026/12/09 20:26
# @Author  : Codex
# @File    : 0043_collection_job_identity.py
"""共享作业增加独立物理相容键，保留既有签名、样本、作业与回执。"""

import sqlalchemy as sa
from alembic import op

from modarchitect.shared_collection_rules import physical_bucket

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

TABLE = "research_collection_jobs"


def _backfill(connection):
    """只为已有作业补索引键，分批读取，原证据列不参与更新。"""
    last = None
    while True:
        condition = " WHERE job_id > :last" if last else ""
        rows = (
            connection.execute(
                sa.text(
                    "SELECT job_id, signature_json FROM public.research_collection_jobs"
                    + condition
                    + " ORDER BY job_id LIMIT 1000"
                ),
                {"last": last} if last else {},
            )
            .mappings()
            .all()
        )
        if not rows:
            break
        connection.execute(
            sa.text(
                "UPDATE public.research_collection_jobs SET physical_sha256=:digest WHERE job_id=:job_id"
            ),
            [
                {
                    "digest": physical_bucket(row["signature_json"]),
                    "job_id": row["job_id"],
                }
                for row in rows
            ],
        )
        last = rows[-1]["job_id"]


def upgrade():
    """在同一迁移事务补键后恢复强制 RLS 与不可变证据守卫。"""
    op.add_column(TABLE, sa.Column("physical_sha256", sa.String(64)))
    op.execute(
        "ALTER TABLE public.research_collection_jobs NO FORCE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE public.research_collection_jobs DISABLE TRIGGER preserve_shared_evidence"
    )
    _backfill(op.get_bind())
    op.execute(
        "ALTER TABLE public.research_collection_jobs ENABLE TRIGGER preserve_shared_evidence"
    )
    op.execute("ALTER TABLE public.research_collection_jobs FORCE ROW LEVEL SECURITY")
    op.alter_column(TABLE, "physical_sha256", nullable=False)
    op.create_check_constraint(
        "ck_shared_job_physical_digest", TABLE, "physical_sha256 ~ '^[a-f0-9]{64}$'"
    )
    op.drop_index("ix_collection_job_candidates", table_name=TABLE)
    op.create_index(
        "ix_collection_job_candidates",
        TABLE,
        ["resource_scope_id", "collector_ref", "physical_sha256"],
    )
    op.create_index("ix_collection_job_site", TABLE, ["resource_scope_id", "site_id"])
    op.create_index(
        "ix_collection_job_entity_info", TABLE, ["resource_scope_id", "entity_info_id"]
    )
    op.execute("""CREATE OR REPLACE FUNCTION public.check_shared_member_plan() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE job record; event record; context jsonb;
    BEGIN
      SELECT * INTO STRICT job FROM public.research_collection_jobs WHERE job_id=NEW.job_id;
      SELECT context_json::jsonb INTO STRICT context FROM public.research_studies WHERE study_id=NEW.study_id;
      IF NOT EXISTS(SELECT 1 FROM public.research_collection_plans p, jsonb_array_elements(p.rules) r
        WHERE p.study_id=NEW.study_id AND r->>'rule_code'=NEW.rule_code AND
        r=NEW.rule_json-ARRAY['requires_unique_sample_per_date','planned_dates'])
        OR NEW.rule_json->'archive'->>'profile_code' IS DISTINCT FROM job.signature_json->>'profile_code'
        OR NEW.rule_json->>'unit_kind' IS DISTINCT FROM job.signature_json->>'unit_kind'
        OR NOT (context->'objects' @> jsonb_build_array(jsonb_build_object('object',job.signature_json->'object')))
        OR ((context->'business_context')-'name') IS DISTINCT FROM job.signature_json->'business_context'
      THEN RAISE EXCEPTION 'Shared member differs from frozen study plan or business scope'; END IF;
      IF NEW.event_id IS NOT NULL THEN
        SELECT * INTO STRICT event FROM public.research_collection_calendar WHERE event_id=NEW.event_id AND study_id=NEW.study_id;
        IF event.kind <> 'manual' OR event.spec->'rule'->>'rule_code' IS DISTINCT FROM NEW.rule_code
          OR event.spec->'request'->>'point_ref' IS DISTINCT FROM job.signature_json->>'point_ref'
          OR event.spec->'request'->>'sample_ref' IS DISTINCT FROM job.signature_json->>'sample_ref'
          OR event.spec->'request'->>'collector_ref' IS DISTINCT FROM job.collector_ref
          OR event.spec->'request'->>'variety_no' IS DISTINCT FROM job.crop_variety_no
          OR event.spec->'request'->>'field_ref' IS DISTINCT FROM job.signature_json->'object'->>'field_ref'
          OR NEW.start_date IS DISTINCT FROM COALESCE((event.spec->'collection_window'->>'start_date')::date,event.business_date)
          OR NEW.end_date IS DISTINCT FROM COALESCE((event.spec->'collection_window'->>'end_date')::date,event.business_date)
        THEN RAISE EXCEPTION 'Shared member differs from original calendar window'; END IF;
      END IF;
      RETURN NEW;
    END $$""")
    op.execute("""CREATE OR REPLACE FUNCTION public.check_existing_observation_grant() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
    DECLARE target record; source record; ref text;
    BEGIN
      SELECT * INTO STRICT target FROM public.research_collection_jobs WHERE job_id=NEW.target_job_id;
      SELECT * INTO STRICT source FROM public.research_collection_jobs WHERE job_id=NEW.source_job_id;
      IF target.resource_scope_id <> source.resource_scope_id OR (current_setting('modarchitect.company_source',true)='modarchitect_workspace' AND target.subject <> source.subject)
        OR target.collector_ref <> source.collector_ref OR target.physical_sha256 <> source.physical_sha256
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
    op.execute("""CREATE OR REPLACE FUNCTION public.shared_job_execution_members(request_job uuid, request_person text)
      RETURNS TABLE(payload jsonb) LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
      SELECT jsonb_build_object(
        'member_id',m.member_id,'job_id',m.job_id,'study_id',m.study_id,'event_id',m.event_id,
        'rule_code',m.rule_code,'rule_json',m.rule_json,'start_date',m.start_date,'end_date',m.end_date,
        'task_id',l.task_id,'business_date',t.business_date,'task_scope',t.scope,
        'adoption_id',a.submission_id,'owner_subject',d.subject,
        'event_status',e.status,'application_status',app.status,
        'stage_context',jsonb_build_object('variety_stage_schedule',s.context_json->'variety_stage_schedule'),
        'design_id',s.design_id,'design_version_id',s.design_version_id,
        'point_name',(SELECT p->>'name' FROM jsonb_array_elements(COALESCE(s.context_json::jsonb->'sampling_points','[]'::jsonb)) p
          WHERE p->>'point_ref'=j.signature_json->>'point_ref' LIMIT 1),
        'field_name',s.context_json->'business_context'->>'name',
        'research_name',COALESCE(s.context_json->'application_origin'->>'source_name',v.contract_json->'research_plan'->>'name'))
      FROM public.research_collection_jobs j
      JOIN public.resource_scopes rs ON rs.resource_scope_id=j.resource_scope_id
      JOIN public.research_collection_job_members m ON m.job_id=j.job_id
      JOIN public.research_studies s ON s.study_id=m.study_id
      JOIN public.research_designs d ON d.design_id=s.design_id AND d.resource_scope_id=j.resource_scope_id
      JOIN public.research_design_versions v ON v.design_version_id=s.design_version_id
      LEFT JOIN public.research_collection_job_tasks l ON l.member_id=m.member_id
      LEFT JOIN public.research_collection_tasks t ON t.task_id=l.task_id AND t.study_id=m.study_id
      LEFT JOIN public.research_collection_adoptions a ON a.member_id=m.member_id
      LEFT JOIN public.research_collection_calendar e ON e.event_id=m.event_id
      LEFT JOIN public.research_collection_applications app ON app.study_id=m.study_id
      WHERE j.job_id=request_job AND j.collector_ref=request_person
        AND rs.company_source=current_setting('modarchitect.company_source',true)
        AND rs.company_id::text=current_setting('modarchitect.company_id',true)
        AND (rs.company_source<>'modarchitect_workspace' OR j.subject=current_setting('modarchitect.subject',true))
        AND (COALESCE(current_setting('modarchitect.collector_ref',true),'')=''
          OR j.collector_ref=current_setting('modarchitect.collector_ref',true))
      ORDER BY m.member_id
    $$""")


def downgrade():
    """跨版本已登记的成员保留原证据，需向前纠正。"""
    raise RuntimeError(
        "Shared job identity evidence requires a forward corrective migration"
    )
