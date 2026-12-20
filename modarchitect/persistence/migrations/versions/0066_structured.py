# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 22:40
# @Author  : Codex
# @File    : 0066_structured.py
"""2.0 兼容升级，移除重复归档，明确调度主体、范围成员与宽表证据身份。"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from modarchitect.persistence.classifications import records
from modarchitect.persistence.collection_archive_store import TABLES
from modarchitect.persistence.collection_tables import events, tasks
from modarchitect.persistence.register_collection_archives import refresh_staged_archive_schema
from modarchitect.persistence.schema import platform_classifications, studies
from modarchitect.persistence.source_store import snapshots
from modarchitect.persistence.training_scope_store import memberships
from modarchitect.persistence.wide_table import evidence

revision = "0066_structured"
down_revision = "0065_archive_digest"
branch_labels = None
depends_on = None


def _immutable(table, condition):
    """与原件一样强制行权限和仅追加。"""
    table.create(op.get_bind())
    op.execute(f"CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON {table.fullname} "
               "FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()")
    op.execute(f"ALTER TABLE {table.fullname} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table.fullname} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY ownership ON {table.fullname} USING ({condition})")


def upgrade():
    """保留历史冻结内容与摘要，新写采用结构化证据引用。"""
    conn = op.get_bind()
    op.execute(_ARCHIVE_GUARD)
    for table in TABLES.values():
        op.execute(f"ALTER TABLE public.{table.name} DROP COLUMN record_context, DROP COLUMN reference_windows")
    refresh_staged_archive_schema(conn, text_digest=False, legacy_headers=False)
    for table in (tasks, events, studies, snapshots):
        for column in table.c:
            if column.computed is not None and column.name != "window_end":
                op.add_column(table.name, sa.Column(column.name, column.type,
                              sa.Computed(column.computed.sqltext, persisted=True)))
    for name in ("research_run_queue", "input_acquisition_dispatch", "research_report_task_index",
                 "research_report_work", "research_collection_execution_index"):
        op.execute(f"ALTER TABLE {name} ADD COLUMN source text, ADD COLUMN company_id bigint, ADD COLUMN subject text")
        op.execute(f"""UPDATE {name} SET source=owner_json->>'source', company_id=(owner_json->>'company_id')::bigint,
                    subject=owner_json->>'subject' WHERE owner_json IS NOT NULL""")
        op.execute(f"""ALTER TABLE {name} ALTER COLUMN source SET NOT NULL, ALTER COLUMN company_id SET NOT NULL,
                    ALTER COLUMN subject SET NOT NULL, DROP COLUMN owner_json""")

    conn.execute(insert(platform_classifications).on_conflict_do_nothing(), records())
    op.execute("""ALTER TABLE model_component_definitions ADD COLUMN model_kind smallint
               REFERENCES platform_classifications(code) CONSTRAINT ck_class_model_kind CHECK (model_kind BETWEEN 2401 AND 2499)""")
    op.execute("ALTER TABLE model_component_definitions DISABLE TRIGGER immutable_research")
    op.execute("""UPDATE model_component_definitions SET model_kind=(
                SELECT code FROM platform_classifications WHERE family='RESEARCH_MODEL_KIND'
                AND symbol=upper(configuration #>> '{research_model,kind}')),
                configuration=(configuration::jsonb #- '{research_model,kind}')::json
                WHERE configuration #>> '{research_model,kind}' IS NOT NULL""")
    op.execute("ALTER TABLE model_component_definitions ENABLE TRIGGER immutable_research")
    _immutable(memberships, "scope_id IN (SELECT scope_id FROM research_training_scopes) "
                            "AND study_id IN (SELECT study_id FROM research_studies)")
    op.execute("""INSERT INTO research_training_scope_members(scope_id, study_id, independent, position)
               SELECT scope_id, member::uuid, independent, ordinal - 1
               FROM research_training_scopes CROSS JOIN (VALUES ('study_ids', false),
               ('independent_test_study_ids', true)) AS roles(key, independent)
               CROSS JOIN LATERAL json_array_elements_text(scope_json -> key) WITH ORDINALITY AS items(member, ordinal)""")
    _immutable(evidence, "material_id IN (SELECT material_id FROM dataset.wide_tables)")
    for name in ("research_dataset_overviews", "research_dataset_snapshots"):
        op.execute(f"""ALTER TABLE dataset.{name} ADD COLUMN evidence_sha256 varchar(64),
                   ADD FOREIGN KEY (material_id,evidence_sha256) REFERENCES dataset.wide_evidence(material_id,sha256),
                   ADD CHECK (evidence_sha256 IS NULL OR (material_id IS NOT NULL AND content_json IS NULL))""")
    op.execute("""ALTER TABLE dataset.research_dataset_snapshots ALTER COLUMN training_scope_id DROP EXPRESSION,
               ALTER COLUMN content_json DROP NOT NULL,
               ADD CHECK (content_json IS NOT NULL OR evidence_sha256 IS NOT DISTINCT FROM content_sha256)""")


    op.execute("""DO $$ DECLARE app name; BEGIN
      FOR app IN SELECT grantee FROM information_schema.table_privileges
       WHERE table_schema='dataset' AND table_name='wide_tables' AND privilege_type='INSERT'
         AND grantee NOT IN (current_user,'PUBLIC')
      LOOP EXECUTE format('GRANT SELECT,INSERT ON dataset.wide_evidence TO %I',app); END LOOP;
      FOR app IN SELECT grantee FROM information_schema.table_privileges
       WHERE table_schema='public' AND table_name='research_training_scopes' AND privilege_type='INSERT'
         AND grantee NOT IN (current_user,'PUBLIC')
      LOOP EXECUTE format('GRANT SELECT,INSERT ON public.research_training_scope_members TO %I',app); END LOOP;
    END $$""")


def downgrade():
    """规范化后的冻结证据和身份不支持退回重复表示。"""
    raise RuntimeError("Use a clean deployment or restore the pre-0066 backup")


_ARCHIVE_GUARD = r"""
CREATE OR REPLACE FUNCTION public.validate_collection_archive()
 RETURNS trigger
 LANGUAGE plpgsql
 SET search_path TO 'pg_catalog', 'public'
AS $function$
DECLARE
    definition jsonb;
    context jsonb;
    scope jsonb;
    payload jsonb;
    rule jsonb;
    snapshot jsonb;
    expected_values jsonb;
    actual_values jsonb;
    units jsonb;
    entry record;
    source_record jsonb;
    source_column text;
    selected_field text;
    expected_time timestamptz;
    expected_day date;
    expected_planned date;
    expected_object jsonb;
    expected_variety text;
    source_study uuid;
    source_marker text;
    source_digest text;
BEGIN
    definition := (TG_ARGV[1]::jsonb)->((SELECT contract_key FROM public.platform_codes WHERE code=NEW.item_code) || '@' || ('{"1": "2026-11-24.draft.1", "2": "2026-12-02.1", "3": "2026-12-02.2", "4": "2026-12-03.1"}'::jsonb ->> NEW.item_version::text));
    IF definition IS NULL OR (SELECT contract_key FROM public.platform_codes WHERE code=NEW.profile_code) IS DISTINCT FROM TG_ARGV[0]
       OR encode(NEW.archive_contract_sha256, 'hex') IS DISTINCT FROM definition->>'archive_contract_sha256'
       OR (SELECT contract_key FROM public.platform_codes WHERE code=NEW.form_code) IS DISTINCT FROM definition->>'form_code' OR ('{"1": "2026-11-24.draft.2", "2": "2026-11-25.draft.3", "3": "2026-11-25.draft.6"}'::jsonb ->> NEW.form_version::text) IS DISTINCT FROM definition->>'form_version'
    THEN RAISE EXCEPTION 'Collection archive registered contract differs'; END IF;
    SELECT s.context_json::jsonb INTO STRICT context FROM public.research_studies s WHERE s.study_id=NEW.study_id;
    IF NEW.source_kind=201 THEN
        SELECT t.scope, r.records->NEW.record_index, r.created_at, t.business_date,
            (SELECT x FROM jsonb_array_elements(p.rules) x WHERE x->>'rule_code'=t.rule_code)
        INTO STRICT scope,payload,expected_time,expected_planned,rule
        FROM public.research_collection_tasks t
        JOIN public.research_collection_submissions r ON r.task_id=t.task_id AND r.study_id=t.study_id
        JOIN public.research_collection_plans p ON p.study_id=t.study_id
        WHERE t.task_id=NEW.task_id AND t.study_id=NEW.study_id AND r.submission_id=NEW.submission_id;
        IF payload IS NULL OR rule IS NULL OR rule->>'entry_protocol' IS DISTINCT FROM 'date_results_v1'
           OR rule->>'item_code' IS DISTINCT FROM (SELECT contract_key FROM public.platform_codes WHERE code=NEW.item_code) OR rule->>'item_version' IS DISTINCT FROM ('{"1": "2026-11-24.draft.1", "2": "2026-12-02.1", "3": "2026-12-02.2", "4": "2026-12-03.1"}'::jsonb ->> NEW.item_version::text)
           OR rule->'archive'->>'contract_sha256' IS DISTINCT FROM encode(NEW.archive_contract_sha256, 'hex')
           OR rule->>'unit_kind' IS DISTINCT FROM (CASE NEW.unit_kind WHEN 101 THEN 'point' WHEN 102 THEN 'plant' WHEN 103 THEN 'quadrat' WHEN 104 THEN 'field_season' END)
           OR scope->'business_context' IS DISTINCT FROM context->'business_context'
        THEN RAISE EXCEPTION 'Collection archive frozen task differs'; END IF;
        expected_object := scope->'object';
        expected_variety := scope->>'variety_no';
        expected_day := (payload->>'observed_on')::date;
        IF NEW.record_ref IS DISTINCT FROM payload->>'record_ref'
           OR NEW.point_ref IS DISTINCT FROM scope->>'point_ref'
           OR NEW.sample_ref IS DISTINCT FROM scope->>'sample_ref'
           OR NEW.collector_ref IS DISTINCT FROM scope->>'collector_ref'
           OR NEW.planned_date IS DISTINCT FROM expected_planned
        THEN RAISE EXCEPTION 'Collection archive manual identity differs'; END IF;
        SELECT jsonb_object_agg(x->>'field_code',x->'unit') INTO units FROM jsonb_array_elements(rule->'indicators') x;
        IF (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(payload->'measurements') k)
           IS DISTINCT FROM (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(units) k)
        THEN RAISE EXCEPTION 'Collection archive measurement members differ'; END IF;
        expected_values := '{}'::jsonb;
        FOR entry IN SELECT key,value FROM jsonb_each(payload->'measurements') LOOP
            IF entry.value->'unit' IS DISTINCT FROM units->entry.key
            THEN RAISE EXCEPTION 'Collection archive measurement unit differs'; END IF;
            expected_values := expected_values || jsonb_build_object(entry.key,entry.value->'value');
        END LOOP;
    ELSE
        SELECT a.study_id, s.snapshot_json::jsonb, s.archive_contract_sha256,s.snapshot_sha256 INTO STRICT source_study,snapshot,source_marker,source_digest
        FROM public.input_acquisitions a JOIN public.input_source_snapshots s ON s.acquisition_id=a.acquisition_id
        WHERE a.acquisition_id=NEW.acquisition_id AND s.snapshot_id=NEW.snapshot_id;
        IF source_study IS DISTINCT FROM NEW.study_id OR (CASE NEW.unit_kind WHEN 101 THEN 'point' WHEN 102 THEN 'plant' WHEN 103 THEN 'quadrat' WHEN 104 THEN 'field_season' END)<>'field_season'
           OR source_marker IS DISTINCT FROM encode(NEW.archive_contract_sha256, 'hex')
        THEN RAISE EXCEPTION 'Collection archive automatic identity differs'; END IF;
        expected_variety := COALESCE(context->>'crop_variety_no',context->'business_binding'->>'crop_variety_no');
        SELECT x->>'field_code' INTO selected_field FROM jsonb_array_elements(definition->'mappings') x
        WHERE x->>'source_kind'=snapshot->'binding'->>'kind'
          AND x->>'source_code'=snapshot->'binding'->>'code'
          AND x->>'source_version'=snapshot->'binding'->>'definition_version'
          AND x->>'source_sha256'=snapshot->'binding'->>'contract_sha256';
        IF selected_field IS NULL THEN RAISE EXCEPTION 'Collection archive exact source differs'; END IF;
        IF snapshot->>'format'='static_source_snapshot_v2' THEN
            IF NEW.record_index<>0 THEN RAISE EXCEPTION 'Static archive has one source record'; END IF;
            expected_day := NULL;
            expected_object := snapshot->'request'->'object';
            expected_values := jsonb_build_object(selected_field,snapshot->'static_record'->'value');
        ELSE
            source_record := snapshot->'observations'->'rows'->NEW.record_index;
            source_column := snapshot->'observations'->'columns'->0->>'code';
            IF source_record IS NULL THEN RAISE EXCEPTION 'Collection archive source record differs'; END IF;
            expected_day := (source_record->>'business_date')::date;
            expected_object := source_record->'object';
            expected_values := jsonb_build_object(selected_field,source_record->'values'->source_column);
        END IF;
        expected_time := (snapshot->>'acquired_at')::timestamptz;
        IF NEW.point_ref IS NOT NULL OR NEW.sample_ref IS NOT NULL OR NEW.collector_ref IS NOT NULL
           OR NEW.planned_date IS NOT NULL
           OR NEW.record_ref <> 'source:' || NEW.snapshot_id::text || ':' || NEW.record_index::text
        THEN RAISE EXCEPTION 'Collection archive source support differs'; END IF;
    END IF;
    IF context->'business_context' IS NULL OR expected_variety IS NULL
       OR NEW.provider_name IS DISTINCT FROM context->'business_context'->>'provider_name'
       OR NEW.company_id IS DISTINCT FROM (context->'business_context'->>'company_id')::bigint
       OR NEW.site_id IS DISTINCT FROM (context->'business_context'->>'site_id')::bigint
       OR NEW.entity_id IS DISTINCT FROM (context->'business_context'->>'entity_id')::bigint
       OR NEW.entity_info_id IS DISTINCT FROM (context->'business_context'->>'entity_info_id')::bigint
       OR NEW.crop_variety_no IS DISTINCT FROM expected_variety
       OR NEW.crop_variety_no IS DISTINCT FROM COALESCE(context->>'crop_variety_no',context->'business_binding'->>'crop_variety_no')
       OR (CASE NEW.evidence_kind WHEN 301 THEN 'business' WHEN 302 THEN 'user_supplied' WHEN 303 THEN 'engineering_simulation' WHEN 304 THEN 'unknown' END) IS DISTINCT FROM COALESCE(context->>'evidence_kind','unknown')
       OR NEW.field_ref IS DISTINCT FROM expected_object->>'field_ref'
       OR NEW.season_ref IS DISTINCT FROM expected_object->>'season_ref'
       OR NEW.crop_code IS DISTINCT FROM expected_object->>'crop_code'
       OR NEW.observed_on IS DISTINCT FROM expected_day
       OR NEW.recorded_at IS DISTINCT FROM expected_time
    THEN RAISE EXCEPTION 'Collection archive original business context differs'; END IF;
    SELECT jsonb_strip_nulls(jsonb_object_agg(key,value)) INTO actual_values
    FROM jsonb_each(to_jsonb(NEW)) WHERE key NOT IN (SELECT jsonb_array_elements_text(TG_ARGV[2]::jsonb));
    IF COALESCE(actual_values,'{}'::jsonb) IS DISTINCT FROM expected_values
    THEN RAISE EXCEPTION 'Collection archive typed values differ from accepted evidence'; END IF;
    RETURN NEW;
END $function$
"""
