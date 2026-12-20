# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 13:03
# @Author  : Codex
# @File    : 0050_study_inputs.py
"""登记当前研究，原件和修订提交时推进输入版本。"""

from alembic import op
import sqlalchemy as sa

revision = "0050_study_inputs"
down_revision = "0049_current_overviews"
branch_labels = None
depends_on = None

INDEX = "research_collection_execution_index"
REVISIONS = "research_observation_revisions"
SOURCES = ("research_collection_submissions", "research_collection_adoptions", REVISIONS,
           "research_training_scopes", "research_runs", "research_collection_applications")


def upgrade() -> None:
    """触发器跟随原事务回滚，只唤醒已登记的研究，不授予跨企业访问。"""
    op.add_column(INDEX, sa.Column("input_revision", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column(INDEX, sa.Column("overview_scope_id", sa.Uuid()))
    op.add_column(INDEX, sa.Column("overview_after", sa.DateTime(timezone=True)))
    op.create_index("ix_overview_due", INDEX, ["overview_after", "study_id"],
                    postgresql_where=sa.text("overview_after IS NOT NULL"))
    op.create_table(REVISIONS,
        sa.Column("study_id", sa.Uuid(), sa.ForeignKey("research_studies.study_id"), nullable=False),
        sa.Column("submission_id", sa.Uuid(), sa.ForeignKey("research_collection_adoptions.submission_id"), primary_key=True),
        sa.Column("observation_id", sa.Uuid(), primary_key=True),
        sa.Column("field_code", sa.String(128), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("value", sa.Float()),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.clock_timestamp()),
        sa.CheckConstraint("revision >= 2", name="ck_observation_revision"))
    op.execute("ALTER TABLE public.research_observation_revisions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_observation_revisions FORCE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY ownership ON public.research_observation_revisions USING (
        current_setting('modarchitect.subject', true) = 'business_api' AND EXISTS (
        SELECT 1 FROM public.research_collection_adoptions a WHERE a.submission_id =
        research_observation_revisions.submission_id AND a.study_id = research_observation_revisions.study_id))""")
    op.execute("""CREATE TRIGGER preserve_revision BEFORE UPDATE OR DELETE ON public.research_observation_revisions
        FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()""")
    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.column_privileges
        WHERE table_schema='public' AND table_name='research_collection_execution_index' AND column_name='manual_dispatch_after'
        AND privilege_type='UPDATE' AND grantee <> current_user AND grantee <> 'PUBLIC'
        LOOP
            EXECUTE format('GRANT UPDATE (input_revision, overview_scope_id, overview_after)
                ON public.research_collection_execution_index TO %I',entry.grantee);
            EXECUTE format('GRANT SELECT, INSERT ON public.research_observation_revisions TO %I',entry.grantee);
        END LOOP;
    END $$""")
    op.execute("""CREATE FUNCTION public.advance_study_input() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE public.research_collection_execution_index SET input_revision=input_revision+1,
                overview_after=CASE WHEN overview_scope_id IS NOT NULL THEN clock_timestamp() END
                WHERE study_id=NEW.study_id;
            RETURN NULL;
        END $$""")
    for name in SOURCES:
        event = {"research_runs": "INSERT OR UPDATE OF status, attempt_id",
                 "research_collection_applications": "UPDATE OF status"}.get(name, "INSERT")
        op.execute("CREATE TRIGGER advance_input AFTER %s ON public.%s FOR EACH ROW "
                   "EXECUTE FUNCTION public.advance_study_input()" % (event, name))


def downgrade() -> None:
    """已有更正记录时禁止自动删除审计历史。"""
    op.execute("LOCK TABLE public.research_observation_revisions IN ACCESS EXCLUSIVE MODE")
    op.execute("SET LOCAL row_security = off")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT FROM public.research_observation_revisions)")):
        raise RuntimeError("Preserve observation revisions before downgrade")
    for name in SOURCES:
        op.execute("DROP TRIGGER advance_input ON public.%s" % name)
    op.execute("DROP FUNCTION public.advance_study_input()")
    op.drop_table(REVISIONS)
    op.drop_index("ix_overview_due", table_name=INDEX)
    for name in ("input_revision", "overview_scope_id", "overview_after"):
        op.drop_column(INDEX, name)
