# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 00:19
# @Author  : Codex
# @File    : 0045_shared_relationship_lookup.py
"""以等价主键关联替代共享关系RLS历史集合扫描，保持原授权和科学触发器。"""

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """父表仍由原强制RLS裁决，关联主键存在与原非空IN条件严格等价。"""
    op.execute("""ALTER POLICY execution_read ON public.research_collection_job_members USING (
      EXISTS (SELECT 1 FROM public.research_collection_jobs allowed_job
        WHERE allowed_job.job_id=research_collection_job_members.job_id))""")
    op.execute("""ALTER POLICY execution_read ON public.research_collection_job_tasks USING (
      EXISTS (SELECT 1 FROM public.research_collection_job_members allowed_member
        WHERE allowed_member.member_id=research_collection_job_tasks.member_id))""")
    op.execute("""ALTER POLICY research_register ON public.research_collection_job_tasks WITH CHECK (
      EXISTS (SELECT 1 FROM public.research_collection_job_members allowed_member
        WHERE allowed_member.member_id=research_collection_job_tasks.member_id)
      AND study_id IN (SELECT study_id FROM public.research_studies))""")
    op.execute("""ALTER POLICY execution_adopt ON public.research_collection_adoptions WITH CHECK (
      EXISTS (SELECT 1 FROM public.research_collection_job_members allowed_member
        WHERE allowed_member.member_id=research_collection_adoptions.member_id))""")
    op.execute("""ALTER POLICY ownership ON public.research_collection_reuse_grants USING (
      EXISTS (SELECT 1 FROM public.research_collection_jobs allowed_target
        WHERE allowed_target.job_id=research_collection_reuse_grants.target_job_id)
      AND EXISTS (SELECT 1 FROM public.research_collection_jobs allowed_source
        WHERE allowed_source.job_id=research_collection_reuse_grants.source_job_id))""")


def downgrade() -> None:
    """只恢复0041的原策略表达式，角色、触发器和历史事实始终保留。"""
    op.execute("""ALTER POLICY execution_read ON public.research_collection_job_members USING (
      job_id IN (SELECT job_id FROM public.research_collection_jobs))""")
    op.execute("""ALTER POLICY execution_read ON public.research_collection_job_tasks USING (
      member_id IN (SELECT member_id FROM public.research_collection_job_members))""")
    op.execute("""ALTER POLICY research_register ON public.research_collection_job_tasks WITH CHECK (
      member_id IN (SELECT member_id FROM public.research_collection_job_members)
      AND study_id IN (SELECT study_id FROM public.research_studies))""")
    op.execute("""ALTER POLICY execution_adopt ON public.research_collection_adoptions WITH CHECK (
      member_id IN (SELECT member_id FROM public.research_collection_job_members))""")
    op.execute("""ALTER POLICY ownership ON public.research_collection_reuse_grants USING (
      target_job_id IN (SELECT job_id FROM public.research_collection_jobs)
      AND source_job_id IN (SELECT job_id FROM public.research_collection_jobs))""")
