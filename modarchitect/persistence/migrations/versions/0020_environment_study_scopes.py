# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 17:07
# @Author  : Codex
# @File    : 0020_environment_study_scopes.py
"""增补环境研究模板准确版本的适用作物与计算方式。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa


revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

_TEMPLATE = sa.column("template_id", sa.String(96))
_CHECKSUM = sa.column("template_sha256", sa.String(64))
_CROPS = sa.table("study_template_crops", _TEMPLATE, _CHECKSUM, sa.column("crop_code", sa.String(96)))
_METHODS = sa.table("study_template_methods", sa.column("template_id", sa.String(96)),
                    sa.column("template_sha256", sa.String(64)), sa.column("method_code", sa.String(96)),
                    sa.column("method_revision", sa.Integer()))


def _scopes() -> dict:
    """从本次增量种子读取模板准确身份。"""
    data = files("modarchitect.contracts").joinpath("study-template-environment-scopes-v1.json").read_bytes()
    return json.loads(data)


def upgrade() -> None:
    """写入两个关系表，沿用既有主键及方法外键。"""
    scopes = _scopes()
    op.bulk_insert(_CROPS, [
        {"template_id": code, "template_sha256": scope["sha256"], "crop_code": crop}
        for code, scope in scopes.items() for crop in scope["crop_codes"]
    ])
    op.bulk_insert(_METHODS, [
        {"template_id": code, "template_sha256": scope["sha256"], "method_code": method["code"],
         "method_revision": method["revision"]}
        for code, scope in scopes.items() for method in scope["methods"]
    ])


def downgrade() -> None:
    """只移除本批准确模板的关系，保留用户研究版本。"""
    for code, scope in _scopes().items():
        for table in (_METHODS, _CROPS):
            op.execute(table.delete().where(table.c.template_id == code, table.c.template_sha256 == scope["sha256"]))
