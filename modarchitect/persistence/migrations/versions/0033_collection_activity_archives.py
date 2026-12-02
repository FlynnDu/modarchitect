# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:20
# @Author  : Codex
# @File    : 0033_collection_activity_archives.py
"""增加按准确作业分类的结构化观测表并在数据库核对原始冻结来源。"""

import json

from alembic import op
from sqlalchemy import text
import sqlalchemy as sa

from modarchitect.collection_archives import archive_manifest, archive_profile
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.collection_archive_store import archive_tables, COMMON_COLUMNS
from modarchitect.persistence.register_collection_archives import registrations


revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


_GUARD = r"""
CREATE FUNCTION public.validate_collection_archive() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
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
    expected_context jsonb;
    expected_variety text;
    source_study uuid;
    source_marker text;
    source_digest text;
BEGIN
    definition := (TG_ARGV[1]::jsonb)->(NEW.item_code || '@' || NEW.item_version);
    IF definition IS NULL OR NEW.profile_code <> TG_ARGV[0]
       OR NEW.archive_contract_sha256 <> definition->>'archive_contract_sha256'
       OR NEW.form_code <> definition->>'form_code' OR NEW.form_version <> definition->>'form_version'
    THEN RAISE EXCEPTION 'Collection archive registered contract differs'; END IF;
    SELECT s.context_json::jsonb INTO STRICT context FROM public.research_studies s WHERE s.study_id=NEW.study_id;
    IF NEW.source_kind='manual' THEN
        SELECT t.scope, r.records->NEW.record_index, r.created_at, t.business_date,
            (SELECT x FROM jsonb_array_elements(p.rules) x WHERE x->>'rule_code'=t.rule_code)
        INTO STRICT scope,payload,expected_time,expected_planned,rule
        FROM public.research_collection_tasks t
        JOIN public.research_collection_submissions r ON r.task_id=t.task_id AND r.study_id=t.study_id
        JOIN public.research_collection_plans p ON p.study_id=t.study_id
        WHERE t.task_id=NEW.task_id AND t.study_id=NEW.study_id AND r.submission_id=NEW.submission_id;
        IF payload IS NULL OR rule IS NULL OR rule->>'entry_protocol' IS DISTINCT FROM 'date_results_v1'
           OR rule->>'item_code' IS DISTINCT FROM NEW.item_code OR rule->>'item_version' IS DISTINCT FROM NEW.item_version
           OR rule->'archive'->>'contract_sha256' IS DISTINCT FROM NEW.archive_contract_sha256
           OR rule->>'unit_kind' IS DISTINCT FROM NEW.unit_kind
           OR scope->'business_context' IS DISTINCT FROM context->'business_context'
        THEN RAISE EXCEPTION 'Collection archive frozen task differs'; END IF;
        expected_object := scope->'object';
        expected_variety := scope->>'variety_no';
        expected_context := payload - 'measurements';
        expected_day := (payload->>'observed_on')::date;
        IF NEW.record_ref IS DISTINCT FROM payload->>'record_ref'
           OR NEW.point_ref IS DISTINCT FROM scope->>'point_ref'
           OR NEW.sample_ref IS DISTINCT FROM scope->>'sample_ref'
           OR NEW.collector_ref IS DISTINCT FROM scope->>'collector_ref'
           OR NEW.planned_date IS DISTINCT FROM expected_planned
           OR NEW.reference_windows <> '[]'::jsonb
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
        IF source_study IS DISTINCT FROM NEW.study_id OR NEW.unit_kind<>'field_season'
           OR source_marker IS DISTINCT FROM NEW.archive_contract_sha256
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
        expected_context := jsonb_build_object('format',snapshot->'format','source_snapshot_sha256',source_digest);
        IF NEW.point_ref IS NOT NULL OR NEW.sample_ref IS NOT NULL OR NEW.collector_ref IS NOT NULL
           OR NEW.planned_date IS NOT NULL
           OR NEW.record_ref <> 'source:' || NEW.snapshot_id::text || ':' || NEW.record_index::text
           OR NEW.reference_windows IS DISTINCT FROM COALESCE(snapshot->'request'->'reference_windows','[]'::jsonb)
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
       OR NEW.evidence_kind IS DISTINCT FROM COALESCE(context->>'evidence_kind','unknown')
       OR NEW.field_ref IS DISTINCT FROM expected_object->>'field_ref'
       OR NEW.season_ref IS DISTINCT FROM expected_object->>'season_ref'
       OR NEW.crop_code IS DISTINCT FROM expected_object->>'crop_code'
       OR NEW.observed_on IS DISTINCT FROM expected_day
       OR NEW.recorded_at IS DISTINCT FROM expected_time
       OR NEW.record_context IS DISTINCT FROM expected_context
    THEN RAISE EXCEPTION 'Collection archive original business context differs'; END IF;
    SELECT jsonb_strip_nulls(jsonb_object_agg(key,value)) INTO actual_values
    FROM jsonb_each(to_jsonb(NEW)) WHERE key NOT IN (SELECT jsonb_array_elements_text(TG_ARGV[2]::jsonb));
    IF COALESCE(actual_values,'{}'::jsonb) IS DISTINCT FROM expected_values
    THEN RAISE EXCEPTION 'Collection archive typed values differ from accepted evidence'; END IF;
    RETURN NEW;
END $$
"""


def _literal(value: str) -> str:
    """只为受管DDL中的清单常量生成SQL字面量，不接受用户输入。"""
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    """从同一元数据创建实际类型表并安装来源核验、强制RLS及最小授权。"""
    connection = op.get_bind()
    op.add_column("input_source_snapshots", sa.Column("archive_contract_sha256", sa.String(64)))
    op.create_check_constraint("ck_source_archive_sha", "input_source_snapshots", "archive_contract_sha256 IS NULL OR archive_contract_sha256 ~ '^[a-f0-9]{64}$'")
    op.execute(_GUARD)
    registrations.create(connection)
    op.execute("CREATE TRIGGER preserve_archive_registration BEFORE DELETE ON public.research_collection_archive_registrations FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()")
    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
        WHERE table_schema='public' AND table_name='research_collection_submissions'
          AND privilege_type='SELECT' AND grantee<>'PUBLIC'
        LOOP EXECUTE format('GRANT SELECT ON public.research_collection_archive_registrations TO %I',entry.grantee); END LOOP;
        END $$""")
    manifest = archive_manifest()
    for code, table in archive_tables().items():
        table.create(connection)
        relation = "public." + table.name
        definitions = {}
        for item in (*manifest["items"], *manifest["automatic_items"]):
            if item["profile_code"] == code:
                definitions[item["item_code"] + "@" + item["item_version"]] = {
                    **item, "archive_contract_sha256": identity_sha256({"item": item, "profile": archive_profile(code)})}
        op.execute("ALTER TABLE %s ENABLE ROW LEVEL SECURITY" % relation)
        op.execute("ALTER TABLE %s FORCE ROW LEVEL SECURITY" % relation)
        op.execute("CREATE POLICY ownership ON %s USING (study_id IN (SELECT study_id FROM public.research_studies)) WITH CHECK (study_id IN (SELECT study_id FROM public.research_studies))" % relation)
        op.execute("CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON %s FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()" % relation)
        arguments = ",".join(_literal(v) for v in (code, json.dumps(definitions, ensure_ascii=False), json.dumps(sorted(COMMON_COLUMNS))))
        op.execute("CREATE TRIGGER validate_archive BEFORE INSERT ON %s FOR EACH ROW EXECUTE FUNCTION public.validate_collection_archive(%s)" % (relation, arguments))
        op.execute("""DO $$ DECLARE entry record; BEGIN
            FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
            WHERE table_schema='public' AND table_name='research_collection_submissions'
              AND privilege_type='INSERT' AND grantee<>'PUBLIC'
            LOOP EXECUTE format('GRANT SELECT, INSERT ON %s TO %%I',entry.grantee); END LOOP;
            END $$""" % relation)


def downgrade() -> None:
    """已写入的归档不可破坏性撤回，空表才允许移除。"""
    connection = op.get_bind()
    op.execute("ALTER TABLE public.input_source_snapshots NO FORCE ROW LEVEL SECURITY")
    marked = connection.scalar(text("SELECT EXISTS (SELECT 1 FROM public.input_source_snapshots WHERE archive_contract_sha256 IS NOT NULL)"))
    op.execute("ALTER TABLE public.input_source_snapshots FORCE ROW LEVEL SECURITY")
    if marked:
        raise RuntimeError("Structured source evidence prevents downgrade")
    if connection.scalar(text("SELECT to_regclass('public.research_collection_archive_registrations')")):
        if connection.scalar(text("SELECT EXISTS (SELECT 1 FROM public.research_collection_archive_registrations)")):
            raise RuntimeError("Registered collection archives prevent downgrade")
        registrations.drop(connection)
    for table in reversed(list(archive_tables().values())):
        op.execute("ALTER TABLE public.%s NO FORCE ROW LEVEL SECURITY" % table.name)
        if connection.scalar(text("SELECT EXISTS (SELECT 1 FROM public.%s)" % table.name)):
            raise RuntimeError("Structured collection evidence prevents downgrade")
        table.drop(connection)
    op.execute("DROP FUNCTION public.validate_collection_archive()")
    op.drop_constraint("ck_source_archive_sha", "input_source_snapshots", type_="check")
    op.drop_column("input_source_snapshots", "archive_contract_sha256")
