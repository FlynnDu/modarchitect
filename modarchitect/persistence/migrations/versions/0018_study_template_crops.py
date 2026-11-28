# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 18:33
# @Author  : Codex
# @File    : 0018_study_template_crops.py
"""登记每个精选模板准确版本与可用作物的关系。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa


revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建目录关系表并写入已核对的首次发布数据。"""
    table = op.create_table(
        "study_template_crops",
        sa.Column("template_id", sa.String(96), primary_key=True),
        sa.Column("template_sha256", sa.String(64), primary_key=True),
        sa.Column("crop_code", sa.String(96), primary_key=True),
        sa.CheckConstraint("template_sha256 ~ '^[a-f0-9]{64}$'", name="ck_study_template_crop_sha256"),
    )
    source = files("modarchitect.contracts").joinpath("study-template-crops-v1.json")
    seeds = json.loads(source.read_text(encoding="utf-8"))
    op.bulk_insert(table, [
        {"template_id": template_id, "template_sha256": value["sha256"], "crop_code": crop}
        for template_id, value in seeds.items() for crop in value["crop_codes"]
    ])


def downgrade() -> None:
    """移除模板适用关系表，保留方案、模板及其历史版本。"""
    op.drop_table("study_template_crops")
