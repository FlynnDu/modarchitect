# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 16:38
# @Author  : Codex
# @File    : 0055_component_catalog.py
"""将组件注册表改为版本、方向端口和原生参数，校验准确版本后移除整包定义。"""

from alembic import op
import sqlalchemy as sa

from modarchitect.persistence.component_catalog_v1 import catalog_tables, split_contract, verified_components

revision = "0055_component_catalog"
down_revision = "0054_research_schema"
branch_labels = None
depends_on = None

TABLES = catalog_tables(sa.MetaData())
PARENT = TABLES[0]
ATTRIBUTES = [column for column in PARENT.c if column.name not in {"definition_id", "code", "revision", "contract_sha256"}]
OLD = sa.column("contract_json", sa.JSON)


def upgrade():
    """只在当前事务持有写锁期间换列。原件与复原摘要不一致时整批回滚。"""
    connection = op.get_bind()
    op.execute("ALTER TABLE model_component_definitions DISABLE TRIGGER immutable_research")
    for column in ATTRIBUTES:
        if isinstance(column.type, sa.Enum):
            column.type.create(connection)
        op.add_column(PARENT.name, sa.Column(column.name, column.type))
    for table in TABLES[1:]:
        table.create(connection)
        op.execute(f"CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON {table.name} "
                   "FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()")
    for identity, original in connection.execute(sa.select(PARENT.c.definition_id, OLD)):
        values, ports, parameters = split_contract(identity, original, legacy=True)
        connection.execute(PARENT.update().where(PARENT.c.definition_id == identity).values(
            {column.name: values.get(column.name) for column in ATTRIBUTES}
        ))
        for table, items in zip(TABLES[1:], (ports, parameters)):
            if items:
                connection.execute(table.insert(), [{col.name: item.get(col.name) for col in table.c} for item in items])
    op.execute("""DO $body$ DECLARE app name; BEGIN
        FOR app IN SELECT grantee FROM information_schema.table_privileges
            WHERE table_schema='public' AND table_name='model_component_definitions'
              AND privilege_type='SELECT' AND grantee NOT IN (current_user,'PUBLIC')
        LOOP
            EXECUTE format('GRANT SELECT ON model_component_ports,model_component_parameters TO %I', app);
        END LOOP;
    END $body$""")
    verified_components(connection, TABLES, sa.select(PARENT))
    for column in ATTRIBUTES:
        if not column.nullable:
            op.alter_column(PARENT.name, column.name, nullable=False)
    op.create_check_constraint("ck_component_source_sha256", PARENT.name, "source_sha256 ~ '^[a-f0-9]{64}$'")
    op.drop_column(PARENT.name, OLD.name)
    op.execute("ALTER TABLE model_component_definitions ENABLE TRIGGER immutable_research")


def downgrade():
    """按原声明顺序重建完整合同，校验失败则不移除子表。"""
    connection = op.get_bind()
    op.execute("ALTER TABLE model_component_definitions DISABLE TRIGGER immutable_research")
    op.add_column(PARENT.name, sa.Column(OLD.name, sa.JSON))
    rows = verified_components(connection, TABLES, sa.select(PARENT))
    connection.execute(sa.text("UPDATE model_component_definitions SET contract_json=:contract WHERE definition_id=:id")
                       .bindparams(sa.bindparam("contract", type_=sa.JSON)),
                       [{"id": row["definition_id"], "contract": row["contract"]} for row in rows])
    op.alter_column(PARENT.name, OLD.name, nullable=False)
    for table in TABLES[1:]:
        table.drop(connection)
    for column in ATTRIBUTES:
        op.drop_column(PARENT.name, column.name)
        if isinstance(column.type, sa.Enum):
            column.type.drop(connection)
    op.execute("ALTER TABLE model_component_definitions ENABLE TRIGGER immutable_research")
