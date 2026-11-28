# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 19:10
# @Author  : Codex
# @File    : 0025_sigmoid_curve_methods.py
"""追加准确经验曲线合同与有限模板范围，保留既有科学关系。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from modarchitect.contracts.identifiers import identity_sha256, new_uuid7

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

COMPONENTS = sa.table("model_component_definitions", sa.column("definition_id", sa.Uuid()),
                      sa.column("code", sa.String(96)), sa.column("revision", sa.Integer()),
                      sa.column("contract_json", sa.JSON()), sa.column("contract_sha256", sa.String(64)))
METHODS = sa.table("study_template_methods", sa.column("template_id", sa.String(96)),
                   sa.column("template_sha256", sa.String(64)), sa.column("method_code", sa.String(96)),
                   sa.column("method_revision", sa.Integer()))
CROPS = sa.table("study_template_crops", sa.column("template_id", sa.String(96)),
                 sa.column("template_sha256", sa.String(64)), sa.column("crop_code", sa.String(96)))


def _resources() -> tuple[list, dict]:
    """只读取本次冻结资源，不随后续目录变化改变历史迁移。"""
    root = files("modarchitect.contracts")
    definitions = json.loads(root.joinpath("sigmoid-curve-components-v1.json").read_bytes())
    scopes = json.loads(root.joinpath("study-template-curve-methods-v1.json").read_bytes())
    return definitions, scopes


def upgrade() -> None:
    """准确版本冲突时原子拒绝，仅添加本批审查过的方法关系。"""
    definitions, scopes = _resources()
    connection = op.get_bind()
    for definition in definitions:
        digest = identity_sha256(definition)
        connection.execute(insert(COMPONENTS).values(
            definition_id=new_uuid7(), code=definition["code"], revision=definition["revision"],
            contract_json=definition, contract_sha256=digest,
        ).on_conflict_do_nothing(index_elements=["code", "revision"]))
        actual = connection.execute(sa.select(COMPONENTS.c.contract_sha256).where(
            COMPONENTS.c.code == definition["code"], COMPONENTS.c.revision == definition["revision"],
        )).scalar_one()
        if actual != digest:
            raise ValueError("Curve component identity is already occupied")
    for name, scope in scopes.items():
        for method in scope["methods"]:
            connection.execute(insert(METHODS).values(template_id=name, template_sha256=scope["sha256"],
                method_code=method["code"], method_revision=method["revision"]).on_conflict_do_nothing())
        for crop in scope["crop_codes"]:
            connection.execute(insert(CROPS).values(template_id=name, template_sha256=scope["sha256"],
                crop_code=crop).on_conflict_do_nothing())


def downgrade() -> None:
    """只撤回本批采用关系，准确合同留给已经保存的历史方案。"""
    _, scopes = _resources()
    for name, scope in scopes.items():
        for table in (METHODS, CROPS):
            op.execute(table.delete().where(table.c.template_id == name, table.c.template_sha256 == scope["sha256"]))
