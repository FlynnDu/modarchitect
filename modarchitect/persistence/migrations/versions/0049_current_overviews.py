# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 12:30
# @Author  : Codex
# @File    : 0049_current_overviews.py
"""单实施当前代次的全量结果、双摘要和刷新租约。无历史回填。"""

from alembic import op
import sqlalchemy as sa

revision = "0049_current_overviews"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """保持研究行权限，不依赖旧计划事件或默认企业身份。"""
    op.create_table(
        "research_current_overviews",
        sa.Column("study_id", sa.Uuid(), nullable=False),
        sa.Column("generation", sa.BigInteger(), nullable=False),
        sa.Column("scope_sha256", sa.String(64), nullable=False),
        sa.Column("input_sha256", sa.String(64), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_id", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("as_of", sa.DateTime(timezone=True)),
        sa.Column("content_json", sa.JSON(none_as_null=True)),
        sa.Column("summary_json", sa.JSON(none_as_null=True)),
        sa.Column("summary_sha256", sa.String(64)),
        sa.CheckConstraint("generation > 0 AND valid_until > requested_at", name="ck_overview_version"),
        sa.CheckConstraint("(lease_id IS NULL) = (lease_until IS NULL)", name="ck_overview_lease"),
        sa.CheckConstraint("scope_sha256 ~ '^[a-f0-9]{64}$' AND input_sha256 ~ '^[a-f0-9]{64}$' "
                           "AND summary_sha256 ~ '^[a-f0-9]{64}$'", name="ck_overview_hashes"),
        sa.CheckConstraint("(as_of IS NULL AND summary_json IS NULL AND summary_sha256 IS NULL AND content_json IS NULL) "
                           "OR (as_of < valid_until AND as_of IS NOT NULL AND summary_json IS NOT NULL "
                           "AND summary_sha256 IS NOT NULL AND lease_id IS NULL)", name="ck_overview_publication"),
        sa.ForeignKeyConstraint(["study_id"], ["research_studies.study_id"]),
        sa.PrimaryKeyConstraint("study_id"),
    )
    op.create_index("ix_overview_pending", "research_current_overviews", ["requested_at", "study_id"],
                    postgresql_where=sa.text("as_of IS NULL"))
    op.execute("ALTER TABLE public.research_current_overviews ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_current_overviews FORCE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY ownership ON public.research_current_overviews USING (
        current_setting('modarchitect.subject', true) = 'business_api' AND EXISTS (
            SELECT 1 FROM public.research_studies s WHERE s.study_id = research_current_overviews.study_id))""")
    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
          WHERE table_schema='public' AND table_name='research_studies' AND privilege_type='INSERT'
            AND grantee <> current_user AND grantee <> 'PUBLIC'
        LOOP EXECUTE format('GRANT SELECT, INSERT, UPDATE ON public.research_current_overviews TO %I',entry.grantee);
        END LOOP;
    END $$""")


def downgrade() -> None:
    """仅撤回可重算结果与待刷新状态，冻结历史不变。"""
    op.drop_table("research_current_overviews")
