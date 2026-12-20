# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 19:18
# @Author  : Codex
# @File    : 0062_form_choices.py
"""由已发布的表单合同生成共享选项类型，按作物限制可选子集。"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import DOMAIN, ENUM

from modarchitect.collection_forms import _contracts, _schema


revision = "0062_form_choices"
down_revision = "0061_platform_vocabulary"
branch_labels = None
depends_on = None

SCHEMA = "collection_catalog"


def _migrate(forward):
    conn = op.get_bind()
    if not conn.scalar(sa.text("SELECT to_regnamespace('collection_catalog')")):
        return
    # 枚举只检查非空元素，原 <@ 白名单还排除了 NULL 成员。
    if forward:
        op.create_check_constraint("ck_scales_present", "collection_item_fields",
                                   "array_position(observation_scales, NULL) IS NULL", schema=SCHEMA)
    else:
        op.drop_constraint("ck_scales_present", "collection_item_fields", schema=SCHEMA, type_="check")
    contract, _ = _contracts()
    if contract["version"] != "2026-11-25.draft.6":
        raise ValueError("0062 requires the original manual form contract")
    for key, name in (("production_use", "crop_production_use"), ("moisture_basis", "grain_moisture_basis")):
        choices = {table: _schema(field)["enum"] for table, form in contract["forms"].items()
                   for field in form["fields"] if field["code"] == key}
        kind = ENUM(*sorted({value for values in choices.values() for value in values}), name=name)
        if forward:
            kind.create(conn)
        for table, values in choices.items():
            check = f"ck_{table}_{key}"
            limited = len(values) < len(kind.enums)
            if limited and not forward:
                op.drop_constraint(check, table, schema=SCHEMA, type_="check")
            target = kind if forward else DOMAIN("entity_ref", sa.Text, schema=SCHEMA, create_type=False)
            op.alter_column(table, key, schema=SCHEMA, type_=target,
                            postgresql_using=f"{key}::text::{target.compile(dialect=conn.dialect)}")
            if limited and forward:
                op.create_check_constraint(check, table, sa.column(key).in_(values), schema=SCHEMA)
        if not forward:
            kind.drop(conn)


def upgrade():
    """生产用途受作物约束，含水率口径由规程指定。"""
    _migrate(True)


def downgrade():
    """恢复原业务表引用类型。"""
    _migrate(False)
