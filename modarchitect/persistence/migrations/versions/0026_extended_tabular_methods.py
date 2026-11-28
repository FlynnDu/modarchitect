# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:39
# @Author  : Codex
# @File    : 0026_extended_tabular_methods.py
"""登记新表格方法并增加当前准确模板关系，保留旧方案和原采用范围。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from modarchitect.contracts.identifiers import identity_sha256, new_uuid7

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

COMPONENTS = sa.table("model_component_definitions", sa.column("definition_id", sa.Uuid()),
                      sa.column("code", sa.String(96)), sa.column("revision", sa.Integer()),
                      sa.column("contract_json", sa.JSON()), sa.column("contract_sha256", sa.String(64)))
METHODS = sa.table("study_template_methods", sa.column("template_id", sa.String(96)),
                   sa.column("template_sha256", sa.String(64)), sa.column("method_code", sa.String(96)),
                   sa.column("method_revision", sa.Integer()))


def _resource(name: str):
    """历史迁移仅读取本批冻结资源。"""
    return json.loads(files("modarchitect.contracts").joinpath(name).read_bytes())


def upgrade() -> None:
    """版本冲突时原子拒绝，不覆盖已有准确组件。"""
    connection = op.get_bind()
    for definition in _resource("extended-tabular-components-v1.json"):
        digest = identity_sha256(definition)
        connection.execute(insert(COMPONENTS).values(definition_id=new_uuid7(), code=definition["code"],
            revision=definition["revision"], contract_json=definition, contract_sha256=digest)
            .on_conflict_do_nothing(index_elements=["code", "revision"]))
        actual = connection.execute(sa.select(COMPONENTS.c.contract_sha256).where(
            COMPONENTS.c.code == definition["code"], COMPONENTS.c.revision == definition["revision"])).scalar_one()
        if actual != digest:
            raise ValueError("Extended regression component identity is already occupied")
    for name, row in _resource("study-template-extended-methods-v1.json").items():
        for method in row["added_methods"]:
            connection.execute(insert(METHODS).values(template_id=name, template_sha256=row["sha256"],
                method_code=method["code"], method_revision=method["revision"]).on_conflict_do_nothing())


def downgrade() -> None:
    """只撤回本批新关系，已有方法及历史组件保持可解释。"""
    for name, row in _resource("study-template-extended-methods-v1.json").items():
        for method in row["added_methods"]:
            op.execute(METHODS.delete().where(METHODS.c.template_id == name, METHODS.c.template_sha256 == row["sha256"],
                METHODS.c.method_code == method["code"], METHODS.c.method_revision == method["revision"]))
