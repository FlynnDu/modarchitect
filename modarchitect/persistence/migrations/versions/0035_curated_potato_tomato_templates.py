# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 18:45
# @Author  : Codex
# @File    : 0035_curated_potato_tomato_templates.py
"""登记马铃薯与番茄精选模板及修订范围，保留全部历史模板摘要，并补齐日历筛选索引。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

CROPS = sa.table(
    "study_template_crops",
    sa.column("template_id", sa.String(96)),
    sa.column("template_sha256", sa.String(64)),
    sa.column("crop_code", sa.String(96)),
)
METHODS = sa.table(
    "study_template_methods",
    sa.column("template_id", sa.String(96)),
    sa.column("template_sha256", sa.String(64)),
    sa.column("method_code", sa.String(96)),
    sa.column("method_revision", sa.Integer()),
)


def _scopes() -> dict:
    """只读取本次冻结的新增与修订模板关系，不随未来目录漂移。"""
    return json.loads(
        files("modarchitect.contracts")
        .joinpath("study-template-curated-scopes-v2.json")
        .read_bytes()
    )


def upgrade() -> None:
    """追加精选马铃薯/番茄模板与修订版本的作物/方法范围，并创建日历推进复合索引。"""
    connection = op.get_bind()
    for name, row in _scopes().items():
        key = {"template_id": name, "template_sha256": row["sha256"]}
        for crop in row["crop_codes"]:
            connection.execute(insert(CROPS).values(**key, crop_code=crop).on_conflict_do_nothing())
        for method in row["methods"]:
            connection.execute(
                insert(METHODS)
                .values(**key, method_code=method["code"], method_revision=method["revision"])
                .on_conflict_do_nothing()
            )
    op.create_index(
        "ix_collection_calendar_study_kind_date",
        "research_collection_calendar",
        ["study_id", "kind", "business_date", "event_id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    """仅撤回本批新增与修订范围及复合索引，历史模板与已保存方案保持不变。"""
    op.drop_index(
        "ix_collection_calendar_study_kind_date",
        table_name="research_collection_calendar",
        if_exists=True,
    )
    for name, row in _scopes().items():
        for table in (METHODS, CROPS):
            op.execute(
                table.delete().where(
                    table.c.template_id == name,
                    table.c.template_sha256 == row["sha256"],
                )
            )
