# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 22:11
# @Author  : Codex
# @File    : 0019_study_template_methods.py
"""登记准确模板版本允许采用的组件版本。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建适用关系表并写入首次发布的策略种子。"""
    table = op.create_table(
        "study_template_methods",
        sa.Column("template_id", sa.String(96), primary_key=True),
        sa.Column("template_sha256", sa.String(64), primary_key=True),
        sa.Column("method_code", sa.String(96), primary_key=True),
        sa.Column("method_revision", sa.Integer(), primary_key=True),
        sa.CheckConstraint("template_sha256 ~ '^[a-f0-9]{64}$'", name="ck_study_template_method_sha256"),
        sa.ForeignKeyConstraint(
            ["method_code", "method_revision"], ["model_component_definitions.code", "model_component_definitions.revision"],
            name="fk_study_template_method_component",
        ),
    )
    seeds = json.loads(files("modarchitect.contracts").joinpath("study-template-methods-v1.json").read_bytes())
    op.bulk_insert(table, [
        {"template_id": template_id, "template_sha256": row["sha256"],
         "method_code": method["code"], "method_revision": method["revision"]}
        for template_id, row in seeds.items() for method in row["methods"]
    ])


def downgrade() -> None:
    """移除方法适用关系，保留已保存的模板方案及组件。"""
    op.drop_table("study_template_methods")
