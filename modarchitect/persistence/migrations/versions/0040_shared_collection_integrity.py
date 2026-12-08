# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:17
# @Author  : Codex
# @File    : 0040_shared_collection_integrity.py
"""约束共享成员与准确计划、任务、类型结果及采用关系，原业务ID保留BIGINT。"""

from alembic import op
import sqlalchemy as sa

from modarchitect.collection_archives import archive_manifest

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade():
    """只追加来源列及不可绕过的关系约束，既有观测数值和准确摘要不改写。"""
    columns = {
        "provider_name": sa.Text(),
        "company_id": sa.BigInteger(),
        "entity_id": sa.BigInteger(),
        "entity_info_id": sa.BigInteger(),
        "site_id": sa.BigInteger(),
        "crop_variety_no": sa.Text(),
    }
    existing = {
        row["name"]
        for row in sa.inspect(op.get_bind()).get_columns("research_collection_jobs")
    }
    if not set(columns) <= existing:
        for name, kind in columns.items():
            if name not in existing:
                op.add_column("research_collection_jobs", sa.Column(name, kind))
        op.execute(
            "ALTER TABLE public.research_collection_jobs DISABLE TRIGGER preserve_shared_evidence"
        )
        for name, kind in columns.items():
            path = (
                "signature_json->>'crop_variety_no'"
                if name == "crop_variety_no"
                else f"signature_json->'business_context'->>'{name}'"
            )
            cast = "bigint" if isinstance(kind, sa.BigInteger) else "text"
            op.execute(
                f"UPDATE public.research_collection_jobs SET {name}=({path})::{cast} WHERE {name} IS NULL"
            )
            op.alter_column("research_collection_jobs", name, nullable=False)
        op.execute(
            "ALTER TABLE public.research_collection_jobs ENABLE TRIGGER preserve_shared_evidence"
        )
        op.create_check_constraint(
            "ck_shared_job_business_ids",
            "research_collection_jobs",
            "company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0",
        )
        op.create_index(
            "ix_collection_job_assignee_site",
            "research_collection_jobs",
            ["resource_scope_id", "subject", "collector_ref", "site_id"],
        )
    specimen_columns = {
        row["name"]
        for row in sa.inspect(op.get_bind()).get_columns(
            "research_collection_specimen_uses"
        )
    }
    if "task_id" not in specimen_columns:
        op.alter_column("research_collection_specimen_uses", "job_id", nullable=True)
        op.add_column(
            "research_collection_specimen_uses",
            sa.Column(
                "task_id", sa.Uuid(), sa.ForeignKey("research_collection_tasks.task_id")
            ),
        )
        op.create_check_constraint(
            "ck_specimen_one_origin",
            "research_collection_specimen_uses",
            "(job_id IS NULL) <> (task_id IS NULL)",
        )
    op.execute("DROP POLICY ownership ON public.research_collection_specimen_uses")
    op.execute("""CREATE POLICY ownership ON public.research_collection_specimen_uses USING (
      resource_scope_id IN (SELECT resource_scope_id FROM public.resource_scopes) AND
      (job_id IN (SELECT job_id FROM public.research_collection_jobs) OR task_id IN (SELECT task_id FROM public.research_collection_tasks)))""")
    op.execute("""CREATE FUNCTION public.check_shared_job_business() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM public.resource_scopes s WHERE s.resource_scope_id=NEW.resource_scope_id
        AND (s.company_source='modarchitect_workspace' OR (s.company_source=NEW.provider_name AND s.company_id=NEW.company_id)))
        OR NEW.signature_json->'business_context' IS DISTINCT FROM jsonb_build_object('provider_name',NEW.provider_name,
          'company_id',NEW.company_id,'entity_id',NEW.entity_id,'entity_info_id',NEW.entity_info_id,'site_id',NEW.site_id)
        OR NEW.signature_json->>'crop_variety_no' IS DISTINCT FROM NEW.crop_variety_no
      THEN RAISE EXCEPTION 'Shared job original business identity differs'; END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER shared_job_business BEFORE INSERT ON public.research_collection_jobs FOR EACH ROW EXECUTE FUNCTION public.check_shared_job_business()"
    )
    op.execute("""CREATE FUNCTION public.check_shared_member_plan() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE job record; event record; context jsonb;
    BEGIN
      SELECT * INTO STRICT job FROM public.research_collection_jobs WHERE job_id=NEW.job_id;
      SELECT context_json::jsonb INTO STRICT context FROM public.research_studies WHERE study_id=NEW.study_id;
      IF NOT EXISTS(SELECT 1 FROM public.research_collection_plans p, jsonb_array_elements(p.rules) r
        WHERE p.study_id=NEW.study_id AND r->>'rule_code'=NEW.rule_code AND
        r=NEW.rule_json-ARRAY['requires_unique_sample_per_date','planned_dates'])
        OR NEW.rule_json->'archive'->>'profile_code' IS DISTINCT FROM job.signature_json->>'profile_code'
        OR NEW.rule_json->>'unit_kind' IS DISTINCT FROM job.signature_json->>'unit_kind'
        OR NEW.rule_json->>'item_code' IS DISTINCT FROM job.signature_json->>'item_code'
        OR NEW.rule_json->>'item_version' IS DISTINCT FROM job.signature_json->>'item_version'
        OR NOT (context->'objects' @> jsonb_build_array(jsonb_build_object('object',job.signature_json->'object')))
        OR ((context->'business_context')-'name') IS DISTINCT FROM job.signature_json->'business_context'
      THEN RAISE EXCEPTION 'Shared member differs from frozen study plan or business scope'; END IF;
      IF NEW.event_id IS NOT NULL THEN
        SELECT * INTO STRICT event FROM public.research_collection_calendar WHERE event_id=NEW.event_id AND study_id=NEW.study_id;
        IF event.kind <> 'manual' OR event.spec->'rule'->>'rule_code' IS DISTINCT FROM NEW.rule_code
          OR NEW.start_date IS DISTINCT FROM COALESCE((event.spec->'collection_window'->>'start_date')::date,event.business_date)
          OR NEW.end_date IS DISTINCT FROM COALESCE((event.spec->'collection_window'->>'end_date')::date,event.business_date)
        THEN RAISE EXCEPTION 'Shared member differs from original calendar window'; END IF;
      END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER shared_member_plan BEFORE INSERT ON public.research_collection_job_members FOR EACH ROW EXECUTE FUNCTION public.check_shared_member_plan()"
    )
    op.execute("""CREATE FUNCTION public.check_shared_task_link() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE task record; member record; signature jsonb; person text;
    BEGIN
      SELECT * INTO STRICT task FROM public.research_collection_tasks WHERE task_id=NEW.task_id AND study_id=NEW.study_id;
      SELECT * INTO STRICT member FROM public.research_collection_job_members WHERE member_id=NEW.member_id AND study_id=NEW.study_id;
      SELECT signature_json,collector_ref INTO STRICT signature,person FROM public.research_collection_jobs WHERE job_id=member.job_id;
      IF task.rule_code <> member.rule_code OR task.scope->'object' IS DISTINCT FROM signature->'object'
        OR task.scope->'point_ref' IS DISTINCT FROM signature->'point_ref'
        OR COALESCE(task.scope->'sample_ref','null'::jsonb) IS DISTINCT FROM signature->'sample_ref'
        OR task.scope->>'collector_ref' IS DISTINCT FROM person OR task.scope->>'variety_no' IS DISTINCT FROM signature->>'crop_variety_no'
        OR EXISTS(SELECT 1 FROM public.research_collection_submissions WHERE task_id=NEW.task_id)
      THEN RAISE EXCEPTION 'Shared task link differs from frozen assignment or already has legacy evidence'; END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER shared_task_assignment BEFORE INSERT ON public.research_collection_job_tasks FOR EACH ROW EXECUTE FUNCTION public.check_shared_task_link()"
    )
    op.execute("""CREATE FUNCTION public.reject_shared_legacy_submission() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF EXISTS(SELECT 1 FROM public.research_collection_job_tasks WHERE task_id=NEW.task_id)
      THEN RAISE EXCEPTION 'Shared task must use original observation adoption'; END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER shared_task_no_legacy_copy BEFORE INSERT ON public.research_collection_submissions FOR EACH ROW EXECUTE FUNCTION public.reject_shared_legacy_submission()"
    )
    op.execute("""CREATE FUNCTION public.check_shared_result_job() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS(SELECT 1 FROM public.research_shared_observations o JOIN public.research_collection_captures c ON o.job_id=c.job_id
        JOIN public.research_collection_jobs j ON j.job_id=o.job_id WHERE o.observation_id=NEW.observation_id AND c.capture_id=NEW.capture_id
        AND j.signature_json->>'profile_code'=TG_ARGV[0])
      THEN RAISE EXCEPTION 'Typed result differs from original observation/capture profile'; END IF;
      RETURN NEW;
    END $$""")
    for profile in archive_manifest("2026-12-03.1")["profiles"]:
        code = profile["code"]
        op.execute(
            f"CREATE TRIGGER shared_result_job BEFORE INSERT ON public.research_shared_{code} FOR EACH ROW EXECUTE FUNCTION public.check_shared_result_job('{code}')"
        )
    op.execute("""CREATE FUNCTION public.check_shared_adoption_observations() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE job uuid; wanted jsonb; record jsonb; fields jsonb;
    BEGIN
      SELECT job_id, (SELECT jsonb_agg(v->>'field_code' ORDER BY v->>'field_code') FROM jsonb_array_elements(rule_json->'indicators') v)
        INTO STRICT job,wanted FROM public.research_collection_job_members WHERE member_id=NEW.member_id;
      IF NEW.manifest_json->>'format' IS DISTINCT FROM 'shared_adoption_v1'
        OR COALESCE(jsonb_array_length(NEW.manifest_json->'records'),0) NOT BETWEEN 1 AND 200
      THEN RAISE EXCEPTION 'Shared adoption manifest differs'; END IF;
      FOR record IN SELECT value FROM jsonb_array_elements(NEW.manifest_json->'records') LOOP
        SELECT jsonb_agg(value ORDER BY value) INTO fields FROM jsonb_array_elements(record->'fields');
        IF fields IS DISTINCT FROM wanted OR NOT EXISTS(SELECT 1 FROM public.research_shared_observations o
          WHERE o.observation_id=(record->>'observation_id')::uuid AND o.job_id=job
          AND o.record_ref=record->'header'->>'record_ref' AND o.observed_on=(record->'header'->>'observed_on')::date)
          OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(record->'fields') f WHERE NOT EXISTS(
            SELECT 1 FROM public.research_shared_observation_fields v WHERE v.observation_id=(record->>'observation_id')::uuid AND v.field_code=f))
        THEN RAISE EXCEPTION 'Shared adoption lacks exact original fields or task scope'; END IF;
      END LOOP;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER shared_adoption_observations BEFORE INSERT ON public.research_collection_adoptions FOR EACH ROW EXECUTE FUNCTION public.check_shared_adoption_observations()"
    )
    op.execute("""CREATE FUNCTION public.check_shared_capture_complete() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE record jsonb; expected_fields integer := 0; actual_ids jsonb;
    BEGIN
      SELECT jsonb_agg(r->'observation_id' ORDER BY r->>'observation_id') INTO actual_ids
        FROM jsonb_array_elements(NEW.manifest_json->'records') r;
      IF NEW.manifest_json->>'format' IS DISTINCT FROM 'shared_capture_v1'
        OR NEW.manifest_json->'receipt'->>'capture_id' IS DISTINCT FROM NEW.capture_id::text
        OR NEW.manifest_json->'receipt'->>'job_id' IS DISTINCT FROM NEW.job_id::text
        OR COALESCE(jsonb_array_length(NEW.manifest_json->'records'),0) NOT BETWEEN 1 AND 200
        OR actual_ids IS DISTINCT FROM (SELECT jsonb_agg(v ORDER BY v) FROM jsonb_array_elements(NEW.manifest_json->'receipt'->'observation_ids') v)
      THEN RAISE EXCEPTION 'Capture receipt differs from original command'; END IF;
      FOR record IN SELECT value FROM jsonb_array_elements(NEW.manifest_json->'records') LOOP
        expected_fields := expected_fields + jsonb_array_length(record->'fields');
        IF NOT EXISTS(SELECT 1 FROM public.research_shared_observations o
          WHERE o.observation_id=(record->>'observation_id')::uuid AND o.job_id=NEW.job_id)
          OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(record->'fields') f WHERE NOT EXISTS(
            SELECT 1 FROM public.research_shared_observation_fields v WHERE v.observation_id=(record->>'observation_id')::uuid
            AND v.field_code=f AND v.capture_id=NEW.capture_id))
        THEN RAISE EXCEPTION 'Capture lost its original observation or exact typed fields'; END IF;
      END LOOP;
      IF expected_fields <> (SELECT count(*) FROM public.research_shared_observation_fields WHERE capture_id=NEW.capture_id)
      THEN RAISE EXCEPTION 'Capture has undeclared original fields'; END IF;
      RETURN NULL;
    END $$""")
    op.execute(
        "CREATE CONSTRAINT TRIGGER complete_shared_capture AFTER INSERT ON public.research_collection_captures DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_shared_capture_complete()"
    )


def downgrade():
    """增强后的共享事实不降级为可绕过关系约束的版本。"""
    raise RuntimeError(
        "Shared observation integrity migration is forward-only; retain evidence and use a new corrective migration"
    )
