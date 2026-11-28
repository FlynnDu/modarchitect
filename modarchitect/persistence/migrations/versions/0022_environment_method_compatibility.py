# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 22:30
# @Author  : Codex
# @File    : 0022_environment_method_compatibility.py
"""撤回环境关系模板新采用时不参与环境 X 的日期拟合方式。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert


revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

_METHODS = sa.table("study_template_methods", sa.column("template_id", sa.String(96)),
                    sa.column("template_sha256", sa.String(64)), sa.column("method_code", sa.String(96)),
                    sa.column("method_revision", sa.Integer()))


def _withdrawn() -> list[dict]:
    """按准确模板摘要列出本次撤回项，原始种子和旧方案不变。"""
    source = files("modarchitect.contracts").joinpath("study-template-method-compatibility-v2.json")
    return [{"template_id": code, "template_sha256": row["sha256"], "method_code": method["code"],
             "method_revision": method["revision"]}
            for code, row in json.loads(source.read_bytes()).items() for method in row["withdrawn_methods"]]


def upgrade() -> None:
    """只撤回准确关系，既有方案仍由原版本和保留方法合同解释。"""
    for row in _withdrawn():
        op.execute(_METHODS.delete().where(*(getattr(_METHODS.c, key) == value for key, value in row.items())))


def downgrade() -> None:
    """恢复本批准确关系，避免覆盖其他发布批次。"""
    op.execute(insert(_METHODS).values(_withdrawn()).on_conflict_do_nothing())
