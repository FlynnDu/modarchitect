GRANT USAGE ON SCHEMA public TO modarchitect_app;
GRANT SELECT ON platform_codes, platform_classifications, platform_collection_versions, platform_input_versions, study_template_crops TO modarchitect_app;
GRANT SELECT ON study_template_methods TO modarchitect_app;
GRANT SELECT ON resource_scopes, model_component_definitions, model_component_ports,
    model_component_parameters, research_designs,
    research_design_drafts, research_design_versions, research_design_components TO modarchitect_app;
GRANT INSERT ON resource_scopes, research_designs, research_design_drafts,
    research_design_versions, research_design_components TO modarchitect_app;
GRANT UPDATE (design_id, draft_id, revision, configuration_json, configuration_sha256, updated_at, version_name)
    ON research_design_drafts TO modarchitect_app;
GRANT SELECT, INSERT ON research_design_saves TO modarchitect_app;
GRANT SELECT, INSERT ON research_design_draft_versions TO modarchitect_app;
GRANT SELECT, INSERT ON research_studies TO modarchitect_app;
GRANT SELECT, INSERT ON research_implementation_batches, research_implementation_batch_members,
    research_collection_jobs, research_collection_job_members, research_collection_job_tasks,
    research_collection_captures, research_shared_observations, research_shared_observation_fields,
    research_collection_adoptions, research_collection_specimen_uses, research_collection_reuse_grants TO modarchitect_app;
-- 新共享profile结果表只授追加；限定本项目准确结果验证器，不按宽泛表名前缀授权。
DO $shared_permissions$
DECLARE relation record;
BEGIN
    FOR relation IN SELECT DISTINCT c.oid::regclass AS name
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_trigger t ON t.tgrelid=c.oid
        WHERE n.nspname='public' AND t.tgname='shared_result_job'
          AND (t.tgfoid=to_regprocedure('public.check_shared_result_job()')
               OR (c.relname='research_shared_micro_environment'
                   AND t.tgfoid=to_regprocedure('public.check_micro_readings()')))
    LOOP EXECUTE format('GRANT SELECT, INSERT ON %s TO modarchitect_app',relation.name); END LOOP;
END
$shared_permissions$;
GRANT SELECT, INSERT ON research_collection_plans, research_collection_tasks,
    research_collection_submissions TO modarchitect_app;
-- 归档表仅授读写追加，触发器标识限定为本项目受管类型表；不开放旧业务候选宽表。
DO $archive_permissions$
DECLARE relation record;
BEGIN
    FOR relation IN SELECT DISTINCT c.oid::regclass AS name
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_trigger t ON t.tgrelid=c.oid
        WHERE n.nspname='public' AND t.tgname='validate_archive'
          AND t.tgfoid=to_regprocedure('public.validate_collection_archive()')
    LOOP EXECUTE format('GRANT SELECT, INSERT ON %s TO modarchitect_app',relation.name); END LOOP;
    IF to_regclass('public.research_collection_archive_registrations') IS NOT NULL THEN
        GRANT SELECT ON public.research_collection_archive_registrations TO modarchitect_app;
    END IF;
END
$archive_permissions$;
GRANT SELECT, INSERT ON research_design_draft_sessions TO modarchitect_app;
GRANT UPDATE (published_version_id, closed_at) ON research_design_draft_sessions TO modarchitect_app;

GRANT SELECT, INSERT ON research_runs, research_run_models,
    research_design_data, research_run_queue TO modarchitect_app;
GRANT UPDATE (status, attempt_id, lease_until, scheduler_id, result_json,
    result_sha256, error, updated_at) ON research_runs TO modarchitect_app;
GRANT UPDATE (status, claimed_at) ON research_run_queue TO modarchitect_app;
GRANT UPDATE (observations_json, observations_sha256, data_kind, draft_revision)
    ON research_design_data TO modarchitect_app;
GRANT UPDATE (source_snapshot_ids) ON research_design_data TO modarchitect_app;

GRANT SELECT, INSERT ON input_acquisitions, input_source_snapshots,
    input_acquisition_dispatch TO modarchitect_app;
GRANT UPDATE (status, attempt_id, lease_until, scheduler_id, result_sha256,
    error, updated_at) ON input_acquisitions TO modarchitect_app;
GRANT UPDATE (status, claimed_at) ON input_acquisition_dispatch TO modarchitect_app;

GRANT USAGE ON SCHEMA dataset TO modarchitect_app;
GRANT SELECT, INSERT ON dataset.wide_tables, dataset.wide_evidence, dataset.wide_columns, dataset.wide_rows TO modarchitect_app;
GRANT SELECT, INSERT ON dataset.research_dataset_snapshots, research_report_tasks,
    research_report_batches, research_report_task_index, research_report_work TO modarchitect_app;
GRANT UPDATE (status, revision, updated_at) ON research_report_tasks TO modarchitect_app;
GRANT UPDATE (active, next_observation_day) ON research_report_task_index TO modarchitect_app;
GRANT UPDATE (status, acquisition_ids, dataset_id, run_id, manual_json, attempts_json,
    lease_token, lease_until, error, updated_at) ON research_report_batches TO modarchitect_app;
GRANT UPDATE (status, next_check_at) ON research_report_work TO modarchitect_app;

GRANT SELECT, INSERT ON research_collection_applications, research_collection_calendar,
    research_collection_execution_index, research_collection_source_retries TO modarchitect_app;
GRANT UPDATE (dataset_id, run_id, model_id, status, training_json, updated_at)
    ON research_collection_applications TO modarchitect_app;
GRANT UPDATE (task_id, acquisition_id, stage_json, status, superseded_by)
    ON research_collection_calendar TO modarchitect_app;
GRANT UPDATE (last_tick, initial_collection_until, initial_dispatch_after,
    manual_dispatch_after, manual_dispatch_attempts,
    input_revision, overview_scope_id, overview_after)
    ON research_collection_execution_index TO modarchitect_app;
GRANT SELECT, INSERT ON research_training_daily TO modarchitect_app;
GRANT SELECT, INSERT, UPDATE ON research_collection_progress_summaries TO modarchitect_app;
GRANT SELECT, INSERT ON research_training_scopes, research_training_scope_members, research_collection_revisions,
    dataset.research_dataset_summaries, research_run_summaries TO modarchitect_app;
GRANT SELECT, INSERT, UPDATE ON dataset.research_dataset_overviews TO modarchitect_app;
GRANT UPDATE (dataset_id, run_id, model_id, training_json, updated_at)
    ON research_training_daily TO modarchitect_app;

-- 业务采集目录由独立的建表脚本安装，应用只读总表和投影视图。
DO $collection_permissions$
BEGIN
    IF to_regclass('collection_catalog.collection_item_versions') IS NOT NULL
        AND to_regclass('collection_catalog.collection_item_catalog_view') IS NOT NULL THEN
        GRANT USAGE ON SCHEMA collection_catalog TO modarchitect_app;
        GRANT SELECT ON collection_catalog.collection_item_versions,
            collection_catalog.collection_item_catalog_view TO modarchitect_app;
    END IF;
END
$collection_permissions$;

GRANT SELECT, INSERT ON research_asset_observations TO modarchitect_app;
GRANT SELECT, INSERT, UPDATE ON research_delivery_outbox TO modarchitect_app;
GRANT USAGE, SELECT ON SEQUENCE public.research_delivery_outbox_delivery_id_seq TO modarchitect_app;

GRANT EXECUTE ON FUNCTION public.shared_job_execution_members(uuid,text) TO modarchitect_app;
