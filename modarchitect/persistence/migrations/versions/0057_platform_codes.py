# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 17:45
# @Author  : Codex
# @File    : 0057_platform_codes.py
"""Research 平台编号。只改受控目录与关系键，禁止根据本地数据顺序自动发号。"""

from alembic import op
import sqlalchemy as sa

from modarchitect.contracts.platform_codes import BLOCK, KEYS, Space
from modarchitect.persistence.platform_codes import code_table


revision = "0057_platform_codes"
down_revision = "0056_dataset"
branch_labels = None
depends_on = None

CODES = code_table(sa.MetaData())
LINKS = (
    ("model_component_definitions", "code", Space.COMPONENT),
    ("model_component_ports", "code", Space.PORT),
    ("model_component_parameters", "code", Space.PARAMETER),
    ("study_template_methods", "method_code", Space.COMPONENT),
    ("study_template_methods", "template_id", Space.TEMPLATE),
    ("study_template_crops", "template_id", Space.TEMPLATE),
)
METHOD_FK = "fk_study_template_method_component"


def _convert(to_number):
    """在事务内转换完整关系键。未登记名称得到空值，由非空约束中止整次迁移。"""
    op.drop_constraint(METHOD_FK, "study_template_methods", type_="foreignkey")
    for table, field, space in LINKS:
        fk, check = f"fk_{table}_{field}", f"ck_{table}_{field}"
        if not to_number:
            op.drop_constraint(fk, table, type_="foreignkey")
            op.drop_constraint(check, table, type_="check")
        mapping = {n: key for n, key in KEYS.items() if n // BLOCK == space}
        if to_number:
            mapping = {key: n for n, key in mapping.items()}
        expression = sa.case(mapping, value=sa.column(field)).compile(
            dialect=op.get_bind().dialect, compile_kwargs={"literal_binds": True}
        )
        op.alter_column(table, field, type_=sa.Integer() if to_number else sa.String(96),
                        postgresql_using=str(expression))
        if to_number:
            op.create_foreign_key(fk, table, CODES.name, [field], ["code"])
            op.create_check_constraint(check, table, f"{field} / {BLOCK} = {space.value}")
    op.create_foreign_key(METHOD_FK, "study_template_methods", "model_component_definitions",
                          ["method_code", "method_revision"], ["code", "revision"])


def upgrade():
    """登记经过审查的静态字典。原本能读取组件的角色只能查询新字典。"""
    connection = op.get_bind()
    CODES.create(connection)
    connection.execute(CODES.insert(), [dict(code=n, contract_key=k) for n, k in KEYS.items()])
    _convert(True)
    op.execute("""CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON platform_codes
                  FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()""")
    op.execute("""DO $$ DECLARE app name; BEGIN
        FOR app IN SELECT grantee FROM information_schema.table_privileges
            WHERE table_schema='public' AND table_name='model_component_definitions'
            AND privilege_type='SELECT' AND grantee NOT IN (current_user,'PUBLIC')
        LOOP
            EXECUTE format('GRANT SELECT ON public.platform_codes TO %I', app);
        END LOOP;
    END $$""")


def downgrade():
    """按发布的同一张表反解，用于隔离环境迁移复验。"""
    _convert(False)
    CODES.drop(op.get_bind())
