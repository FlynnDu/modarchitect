# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 12:49
# @Author  : Codex
# @File    : 0051_daily_overviews.py
"""保留上一份发布摘要，训练运行状态不再推进采集输入。"""

from alembic import op
import sqlalchemy as sa

revision = "0051_daily_overviews"
down_revision = "0050_study_inputs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """成功来源和替换关系影响构表，训练状态只影响显示与提交资格。"""
    op.add_column("research_current_overviews", sa.Column("last_published", sa.JSON()))
    op.execute("DROP TRIGGER advance_input ON public.research_runs")
    op.execute("""CREATE TRIGGER advance_input AFTER INSERT OR UPDATE OF status, result_sha256
        ON public.input_acquisitions FOR EACH ROW WHEN (NEW.study_id IS NOT NULL)
        EXECUTE FUNCTION public.advance_study_input()""")
    op.execute("""CREATE TRIGGER advance_input AFTER INSERT ON public.research_collection_source_retries
        FOR EACH ROW EXECUTE FUNCTION public.advance_study_input()""")


def downgrade() -> None:
    """恢复原先的事件来源，冻结快照保持不变。"""
    op.execute("DROP TRIGGER advance_input ON public.research_collection_source_retries")
    op.execute("DROP TRIGGER advance_input ON public.input_acquisitions")
    op.execute("""CREATE TRIGGER advance_input AFTER INSERT OR UPDATE OF status, attempt_id
        ON public.research_runs FOR EACH ROW EXECUTE FUNCTION public.advance_study_input()""")
    op.drop_column("research_current_overviews", "last_published")
