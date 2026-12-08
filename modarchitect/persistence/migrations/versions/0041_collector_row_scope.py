# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:17
# @Author  : Codex
# @File    : 0041_collector_row_scope.py
"""企业田间作业按采集员授权，研究层与个人工作区保留主体隔离。"""

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade():
    """执行投影只提供受权作业的冻结合同，不开放他方研究表。"""
    op.execute("DROP POLICY ownership ON public.research_collection_jobs")
    op.execute("""CREATE POLICY ownership ON public.research_collection_jobs USING (
      resource_scope_id IN (SELECT resource_scope_id FROM public.resource_scopes)
      AND (current_setting('modarchitect.company_source',true)<>'modarchitect_workspace'
        OR subject=current_setting('modarchitect.subject',true))
      AND (COALESCE(current_setting('modarchitect.collector_ref',true),'')='' OR
        collector_ref=current_setting('modarchitect.collector_ref',true)))""")
    for name, origin in (
        (
            "research_collection_job_members",
            "job_id IN (SELECT job_id FROM public.research_collection_jobs)",
        ),
        (
            "research_collection_job_tasks",
            "member_id IN (SELECT member_id FROM public.research_collection_job_members)",
        ),
    ):
        op.execute(f"DROP POLICY ownership ON public.{name}")
        op.execute(
            f"CREATE POLICY execution_read ON public.{name} FOR SELECT USING ({origin})"
        )
        op.execute(
            f"CREATE POLICY research_register ON public.{name} FOR INSERT WITH CHECK ({origin} AND study_id IN (SELECT study_id FROM public.research_studies))"
        )
    op.execute("DROP POLICY ownership ON public.research_collection_adoptions")
    op.execute("""CREATE POLICY research_read ON public.research_collection_adoptions FOR SELECT USING (
      study_id IN (SELECT study_id FROM public.research_studies))""")
    op.execute("""CREATE POLICY execution_adopt ON public.research_collection_adoptions FOR INSERT WITH CHECK (
      member_id IN (SELECT member_id FROM public.research_collection_job_members))""")
    op.execute("""CREATE FUNCTION public.shared_job_execution_members(request_job uuid, request_person text)
      RETURNS TABLE(payload jsonb) LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
      SELECT jsonb_build_object(
        'member_id',m.member_id,'job_id',m.job_id,'study_id',m.study_id,'event_id',m.event_id,
        'rule_code',m.rule_code,'rule_json',m.rule_json,'start_date',m.start_date,'end_date',m.end_date,
        'task_id',l.task_id,'business_date',t.business_date,'task_scope',t.scope,
        'adoption_id',a.submission_id,'owner_subject',d.subject,
        'event_status',e.status,'application_status',app.status,
        'stage_context',jsonb_build_object('variety_stage_schedule',s.context_json->'variety_stage_schedule'),
        'field_name',s.context_json->'business_context'->>'name',
        'research_name',s.context_json->'application_origin'->>'source_name')
      FROM public.research_collection_jobs j
      JOIN public.resource_scopes rs ON rs.resource_scope_id=j.resource_scope_id
      JOIN public.research_collection_job_members m ON m.job_id=j.job_id
      JOIN public.research_studies s ON s.study_id=m.study_id
      JOIN public.research_designs d ON d.design_id=s.design_id AND d.resource_scope_id=j.resource_scope_id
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
    op.execute(
        "REVOKE ALL ON FUNCTION public.shared_job_execution_members(uuid,text) FROM PUBLIC"
    )
    op.execute("""DO $$ DECLARE entry record; BEGIN
      FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
        WHERE table_schema='public' AND table_name='research_studies' AND privilege_type='INSERT' AND grantee<>'PUBLIC'
      LOOP EXECUTE format('GRANT EXECUTE ON FUNCTION public.shared_job_execution_members(uuid,text) TO %I',entry.grantee); END LOOP;
    END $$""")
    # 触发器只服务受RLS保护的插入，用于核对准确关系，不开放通用研究数据。
    for name in ("check_shared_adoption", "check_shared_adoption_observations"):
        op.execute(
            f"ALTER FUNCTION public.{name}() SECURITY DEFINER SET search_path=pg_catalog,public"
        )
        op.execute(f"REVOKE ALL ON FUNCTION public.{name}() FROM PUBLIC")
    for name, suffix in (
        ("ix_collection_job_candidates", "bucket_sha256"),
        ("ix_collection_job_assignee_site", "site_id"),
    ):
        op.drop_index(name, table_name="research_collection_jobs")
        op.create_index(
            name,
            "research_collection_jobs",
            ["resource_scope_id", "collector_ref", suffix],
        )


def downgrade():
    """跨主体采集证据不能退回错误的研究创建者边界。"""
    raise RuntimeError(
        "Collector authorization boundaries require a forward corrective migration"
    )
