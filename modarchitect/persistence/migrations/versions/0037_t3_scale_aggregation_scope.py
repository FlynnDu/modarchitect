# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:17
# @Author  : Codex
# @File    : 0037_t3_scale_aggregation_scope.py
"""登记番茄 T3 模板显式同位置跨尺度聚合修订范围，保留原摘要历史可读。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

revision = "0037"
down_revision = "0036"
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
    """只读取本次冻结的 T3 显式跨尺度聚合修订范围。"""
    return json.loads(
        files("modarchitect.contracts")
        .joinpath("study-template-scale-agg-scopes-v1.json")
        .read_bytes()
    )


def upgrade() -> None:
    """追加 T3 新摘要的作物与方法采用范围，保留旧摘要行兼容历史方案。"""
    connection = op.get_bind()
    for name, row in _scopes().items():
        key = {"template_id": name, "template_sha256": row["sha256"]}
        for crop in row["crop_codes"]:
            connection.execute(
                insert(CROPS).values(**key, crop_code=crop).on_conflict_do_nothing()
            )
        for method in row["methods"]:
            connection.execute(
                insert(METHODS)
                .values(
                    **key,
                    method_code=method["code"],
                    method_revision=method["revision"],
                )
                .on_conflict_do_nothing()
            )


def downgrade() -> None:
    """仅撤回本次新增摘要行，历史模板及已保存方案保持不变。"""
    for name, row in _scopes().items():
        for table in (METHODS, CROPS):
            op.execute(
                table.delete().where(
                    table.c.template_id == name,
                    table.c.template_sha256 == row["sha256"],
                )
            )
