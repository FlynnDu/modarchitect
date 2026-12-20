# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 16:45
# @Author  : Codex
# @File    : 0068_collection_progress_summaries.py
"""持久化单研究采集进度汇总投影并启用强制RLS，支持O(1)读取与历史精确回填。"""

from datetime import date

from alembic import op
import sqlalchemy as sa

from modarchitect.collection_schedule import planned_growth_stage
from modarchitect.persistence.classifications import CALENDAR

revision = "0068_collection_progress"
down_revision = "0067_wide_missing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """新建受RLS保护的进度汇总表、授权运行角色，并按权威规则回填存量实施。"""
    op.create_table(
        "research_collection_progress_summaries",
        sa.Column("study_id", sa.Uuid(), nullable=False),
        sa.Column("total_manual_events", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("issued_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pending_executable_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("awaiting_stage_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("terminal_excluded_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "total_manual_events >= 0 AND issued_count >= 0 AND completed_count >= 0 "
            "AND pending_executable_count >= 0 AND awaiting_stage_count >= 0 AND terminal_excluded_count >= 0",
            name="ck_collection_progress_non_negative",
        ),
        sa.CheckConstraint(
            "issued_count + pending_executable_count + awaiting_stage_count + terminal_excluded_count = total_manual_events "
            "AND completed_count <= issued_count",
            name="ck_collection_progress_balance",
        ),
        sa.ForeignKeyConstraint(["study_id"], ["research_collection_applications.study_id"]),
        sa.PrimaryKeyConstraint("study_id"),
    )
    op.execute("ALTER TABLE public.research_collection_progress_summaries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_collection_progress_summaries FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY ownership ON public.research_collection_progress_summaries "
        "USING (study_id IN (SELECT study_id FROM public.research_studies))"
    )
    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
          WHERE table_schema='public' AND table_name='research_collection_applications' AND privilege_type='INSERT'
            AND grantee <> current_user AND grantee <> 'PUBLIC'
        LOOP
          EXECUTE format('GRANT SELECT, INSERT, UPDATE ON public.research_collection_progress_summaries TO %I', entry.grantee);
        END LOOP;
    END $$""")

    conn = op.get_bind()
    rows = conn.execute(sa.text("""
        SELECT
            a.study_id,
            s.context_json,
            COALESCE(agg.total, 0) AS total,
            COALESCE(agg.issued, 0) AS issued,
            COALESCE(agg.completed, 0) AS completed,
            COALESCE(agg.excluded, 0) AS excluded,
            COALESCE(agg.pending, 0) AS pending,
            agg.stages
        FROM public.research_collection_applications a
        JOIN public.research_studies s ON s.study_id = a.study_id
        LEFT JOIN (
            SELECT
                e.study_id,
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE e.task_id IS NOT NULL AND e.status NOT IN ('not_applicable', 'superseded')) AS issued,
                COUNT(*) FILTER (WHERE e.task_id IS NOT NULL AND e.status NOT IN ('not_applicable', 'superseded')
                    AND (sub.task_id IS NOT NULL OR ado.task_id IS NOT NULL)) AS completed,
                COUNT(*) FILTER (WHERE e.status IN ('not_applicable', 'superseded')) AS excluded,
                COUNT(*) FILTER (WHERE e.task_id IS NULL AND e.status NOT IN ('not_applicable', 'superseded')) AS pending,
                json_agg(json_build_object('business_date', e.business_date, 'rule', e.spec -> 'rule'))
                    FILTER (WHERE e.task_id IS NULL AND e.status NOT IN ('not_applicable', 'superseded')
                        AND e.stage_json IS NULL AND (e.spec -> 'rule' -> 'growth_stages') IS NOT NULL) AS stages
            FROM public.research_collection_calendar e
            LEFT JOIN public.research_collection_submissions sub ON sub.task_id = e.task_id
            LEFT JOIN public.research_collection_adoptions ado ON ado.task_id = e.task_id
            WHERE e.kind = :manual_kind
            GROUP BY e.study_id
        ) agg ON agg.study_id = a.study_id
    """), {"manual_kind": CALENDAR.codes["manual"]}).mappings().all()
    if rows:
        payload = []
        for row in rows:
            awaiting = sum(
                bool(item["rule"].get("growth_stages"))
                and planned_growth_stage(
                    row["context_json"],
                    item["rule"],
                    date.fromisoformat(item["business_date"]),
                )
                is None
                for item in (row["stages"] or [])
            )
            pending_exec = int(row["pending"]) - awaiting
            payload.append(
                {
                    "study_id": row["study_id"],
                    "total_manual_events": int(row["total"]),
                    "issued_count": int(row["issued"]),
                    "completed_count": int(row["completed"]),
                    "pending_executable_count": pending_exec,
                    "awaiting_stage_count": awaiting,
                    "terminal_excluded_count": int(row["excluded"]),
                }
            )
        conn.execute(
            sa.text("""
                INSERT INTO public.research_collection_progress_summaries (
                    study_id, total_manual_events, issued_count, completed_count,
                    pending_executable_count, awaiting_stage_count, terminal_excluded_count, updated_at
                ) VALUES (
                    :study_id, :total_manual_events, :issued_count, :completed_count,
                    :pending_executable_count, :awaiting_stage_count, :terminal_excluded_count, now()
                )
                ON CONFLICT (study_id) DO NOTHING
            """),
            payload,
        )


def downgrade() -> None:
    """仅移除可重算进度投影表，原日历、任务与回执保持不变。"""
    op.drop_table("research_collection_progress_summaries")
