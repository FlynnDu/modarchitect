# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 21:39
# @Author  : Codex
# @File    : 0032_static_event_replacement.py
"""为历史未下达自动事件增加显式替代身份，保留原任务和成功证据。"""

from alembic import op
import sqlalchemy as sa

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """仅允许同实施、尚无采集身份的自动事件被替代。"""
    op.add_column("research_collection_calendar", sa.Column("superseded_by", sa.Uuid()))
    op.create_foreign_key("fk_calendar_replacement", "research_collection_calendar", "research_collection_calendar",
                          ["study_id", "superseded_by"], ["study_id", "event_id"])
    op.drop_constraint("ck_calendar_status", "research_collection_calendar", type_="check")
    op.create_check_constraint("ck_calendar_status", "research_collection_calendar",
        "status IN ('planned','awaiting_stage','not_applicable','issued','queued','superseded')")
    op.create_check_constraint("ck_calendar_replacement", "research_collection_calendar",
        "(status='superseded') = (superseded_by IS NOT NULL) AND (superseded_by IS NULL OR (kind='automatic' AND acquisition_id IS NULL AND superseded_by<>event_id))")
    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.column_privileges
          WHERE table_schema='public' AND table_name='research_collection_calendar'
            AND column_name='status' AND privilege_type='UPDATE'
        LOOP EXECUTE format('GRANT UPDATE(superseded_by) ON public.research_collection_calendar TO %I', entry.grantee); END LOOP;
        END $$""")


def downgrade() -> None:
    """存在替代审计时拒绝丢弃关系。"""
    if op.get_bind().execute(sa.text("SELECT EXISTS(SELECT 1 FROM research_collection_calendar WHERE superseded_by IS NOT NULL)")).scalar_one():
        raise RuntimeError("Static replacement evidence prevents downgrade")
    op.drop_constraint("ck_calendar_replacement", "research_collection_calendar", type_="check")
    op.drop_constraint("fk_calendar_replacement", "research_collection_calendar", type_="foreignkey")
    op.drop_column("research_collection_calendar", "superseded_by")
    op.drop_constraint("ck_calendar_status", "research_collection_calendar", type_="check")
    op.create_check_constraint("ck_calendar_status", "research_collection_calendar", "status IN ('planned','awaiting_stage','not_applicable','issued','queued')")
