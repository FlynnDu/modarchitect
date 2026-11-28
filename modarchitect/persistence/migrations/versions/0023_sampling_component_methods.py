# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 00:00
# @Author  : Codex
# @File    : 0023_sampling_component_methods.py
"""登记保留实际采样对象的准确计算修订及模板采用范围。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from modarchitect.contracts.identifiers import identity_sha256, new_uuid7


revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_COMPONENTS = sa.table("model_component_definitions", sa.column("definition_id", sa.Uuid()),
                       sa.column("code", sa.String(96)), sa.column("revision", sa.Integer()),
                       sa.column("contract_json", sa.JSON()), sa.column("contract_sha256", sa.String(64)))
_METHODS = sa.table("study_template_methods", sa.column("template_id", sa.String(96)),
                    sa.column("template_sha256", sa.String(64)), sa.column("method_code", sa.String(96)),
                    sa.column("method_revision", sa.Integer()))


def _resources() -> tuple[list, dict]:
    """迁移只采用本批准确资源，不查询当前目录的动态采用状态。"""
    root = files("modarchitect.contracts")
    return (json.loads(root.joinpath("sample-learning-components-v2.json").read_bytes()),
            json.loads(root.joinpath("study-template-sample-methods-v2.json").read_bytes()))


def upgrade() -> None:
    """只增加新修订及适配关系，既有组件、研究版本和制品不改写。"""
    definitions, scopes = _resources()
    for definition in definitions:
        op.execute(insert(_COMPONENTS).values(
            definition_id=new_uuid7(), code=definition["code"], revision=definition["revision"],
            contract_json=definition, contract_sha256=identity_sha256(definition),
        ).on_conflict_do_nothing(index_elements=["code", "revision"]))
    for name, scope in scopes.items():
        for method in scope["methods"]:
            if method["revision"] == 2:
                op.execute(insert(_METHODS).values(template_id=name, template_sha256=scope["sha256"],
                                                   method_code=method["code"], method_revision=2).on_conflict_do_nothing())


def downgrade() -> None:
    """撤回本批新采用范围，保留已被研究引用的新组件准确合同。"""
    _, scopes = _resources()
    for name, scope in scopes.items():
        op.execute(_METHODS.delete().where(_METHODS.c.template_id == name,
                                           _METHODS.c.template_sha256 == scope["sha256"],
                                           _METHODS.c.method_revision == 2))
