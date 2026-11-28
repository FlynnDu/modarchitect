# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 16:31
# @Author  : Codex
# @File    : 0024_tomato_paper_templates.py
"""登记论文启发的番茄单株参考研究，保留原有模板和组件准确版本。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa


revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

_CROPS = sa.table("study_template_crops", sa.column("template_id", sa.String(96)),
                  sa.column("template_sha256", sa.String(64)), sa.column("crop_code", sa.String(96)))
_METHODS = sa.table("study_template_methods", sa.column("template_id", sa.String(96)),
                    sa.column("template_sha256", sa.String(64)), sa.column("method_code", sa.String(96)),
                    sa.column("method_revision", sa.Integer()))


def _scopes() -> dict:
    """迁移仅读取本批准确数据，不引用动态精选目录。"""
    return json.loads(files("modarchitect.contracts").joinpath("study-template-tomato-scopes-v1.json").read_bytes())


def upgrade() -> None:
    """写入一套番茄模板及四种准确采样回归关系。"""
    scopes = _scopes()
    op.bulk_insert(_CROPS, [{"template_id": code, "template_sha256": scope["sha256"], "crop_code": crop}
                           for code, scope in scopes.items() for crop in scope["crop_codes"]])
    op.bulk_insert(_METHODS, [{"template_id": code, "template_sha256": scope["sha256"],
                             "method_code": method["code"], "method_revision": method["revision"]}
                            for code, scope in scopes.items() for method in scope["methods"]])


def downgrade() -> None:
    """只撤回本批采用关系，不修改已经保存的研究或模型。"""
    for code, scope in _scopes().items():
        for table in (_METHODS, _CROPS):
            op.execute(table.delete().where(table.c.template_id == code, table.c.template_sha256 == scope["sha256"]))
