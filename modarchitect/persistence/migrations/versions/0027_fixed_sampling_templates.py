# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 21:58
# @Author  : Codex
# @File    : 0027_fixed_sampling_templates.py
"""登记固定采样来源模板的新准确关系，历史方案及其方法范围保持不变。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

CROPS = sa.table("study_template_crops", sa.column("template_id", sa.String(96)),
                 sa.column("template_sha256", sa.String(64)), sa.column("crop_code", sa.String(96)))
METHODS = sa.table("study_template_methods", sa.column("template_id", sa.String(96)),
                   sa.column("template_sha256", sa.String(64)), sa.column("method_code", sa.String(96)),
                   sa.column("method_revision", sa.Integer()))


def _scopes():
    """迁移只读本次冻结的模板关系，不跟随未来目录变化。"""
    return json.loads(files("modarchitect.contracts").joinpath("study-template-fixed-sampling-v1.json").read_bytes())


def upgrade() -> None:
    """新摘要分别登记全部作物和计算方式，保留旧摘要已有关系。"""
    connection = op.get_bind()
    for name, row in _scopes().items():
        key = {"template_id": name, "template_sha256": row["sha256"]}
        for crop in row["crop_codes"]:
            connection.execute(insert(CROPS).values(**key, crop_code=crop).on_conflict_do_nothing())
        for method in row["methods"]:
            connection.execute(insert(METHODS).values(**key, method_code=method["code"],
                               method_revision=method["revision"]).on_conflict_do_nothing())


def downgrade() -> None:
    """仅撤回本次新模板采用关系，来源、旧关系及历史模型不变。"""
    for name, row in _scopes().items():
        for table in (METHODS, CROPS):
            op.execute(table.delete().where(table.c.template_id == name, table.c.template_sha256 == row["sha256"]))
