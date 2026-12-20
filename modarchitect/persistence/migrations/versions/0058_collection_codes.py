# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 17:45
# @Author  : Codex
# @File    : 0058_collection_codes.py
"""正式采集项、表单、作物、归档及来源的受控编号与准确版本。"""

from contextlib import contextmanager
from importlib import import_module
import json

from alembic import op
import sqlalchemy as sa

from modarchitect.contracts.platform_codes import BLOCK, KEYS, Space
from modarchitect.persistence.collection_archive_store import TABLES
from modarchitect.persistence.platform_codes import (
    COLLECTION_TYPES, CatalogNumber, ReleaseNumber, code_table, input_releases, input_table, item_releases,
)
from modarchitect.persistence.schema import platform_collection_versions


revision = "0058_collection_codes"
down_revision = "0057_platform_codes"
branch_labels = None
depends_on = None

SCHEMA = "collection_catalog"
ITEMS = "collection_item_versions"
FIELDS = "collection_item_fields"
BINDINGS = "collection_item_indicators"
# 0058 的来源外键两侧均为文本，后续迁移同时切换其物理类型。
_legacy = sa.MetaData()
code_table(_legacy)
platform_input_versions = input_table(_legacy, source_type=sa.Text)
PLATFORM = ((platform_collection_versions, item_releases), (platform_input_versions, input_releases))
COMMON = ("item_code", "item_version")
FORM = (*COMMON, "form_code", "form_version")
SOURCE = ("catalog_key", "source_kind", "source_code", "source_version", "source_sha256")


def _keys(kind):
    """只允许版本清单中已分配的号码。"""
    if isinstance(kind, ReleaseNumber):
        return dict(kind.revisions)
    return {key: n for n, key in KEYS.items() if n // BLOCK == kind.space}


def _convert(relation, types, forward, original="text"):
    """一次 ALTER 转换同表所有列。新安装时早期归档 DDL 已采用数字列。"""
    current = dict(op.get_bind().execute(sa.text(
        "SELECT attname,atttypid::regtype::text FROM pg_attribute "
        "WHERE attrelid=to_regclass(:relation) AND attnum>0 AND NOT attisdropped"
    ), dict(relation=relation)).all())
    actions = []
    for field, kind in types.items():
        target = ("smallint" if isinstance(kind, ReleaseNumber) else "integer") if forward else original
        if current[field] == target:
            continue
        mapping = _keys(kind)
        if not forward:
            mapping = {v: k for k, v in mapping.items()}
        encoded = json.dumps(mapping).replace("'", "''")
        expr = f"('{encoded}'::jsonb ->> {field}::text)"
        if forward:
            # 未登记的非空值必须使迁移失败，不能误写为允许的空值。
            expr = f"(CASE WHEN {field} IS NOT NULL THEN coalesce({expr}, 'unregistered') END)"
        actions.append(f"ALTER COLUMN {field} TYPE {target} USING {expr}::{target}")
    if actions:
        op.get_bind().exec_driver_sql(f"ALTER TABLE {relation} " + ", ".join(actions))


def _guard(forward):
    """在原始核验函数入口解码受控编号，沿用任务、快照、采样对象及逐列取值校验。"""
    guard = import_module("modarchitect.persistence.migrations.versions.0033_collection_activity_archives")._GUARD
    guard = guard.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")
    if forward:
        for field, kind in COLLECTION_TYPES.items():
            names = json.dumps({n: k for k, n in _keys(kind).items()}).replace("'", "''")
            guard = guard.replace(f"NEW.{field}", f"('{names}'::jsonb ->> NEW.{field}::text)")
        guard = guard.replace("<> TG_ARGV[0]", "IS DISTINCT FROM TG_ARGV[0]").replace(
            "<> definition->>", "IS DISTINCT FROM definition->>"
        )
    op.get_bind().exec_driver_sql(guard)
    shared = op.get_bind().scalar(sa.text(
        "SELECT pg_get_functiondef('public.check_shared_field_source()'::regprocedure)"
    ))
    before = "CASE NEW.profile_code "
    after = "CASE (SELECT contract_key FROM public.platform_codes WHERE code=NEW.profile_code) "
    source, target = (before, after) if forward else (after, before)
    if shared.count(source) != 1:
        raise ValueError("Shared observation profile guard differs")
    op.get_bind().execute(sa.text(shared.replace(source, target)))


def _archives(forward):
    """强制来源编号与注册修订，原件合同和租户权限不动。"""
    for table in TABLES.values():
        _convert("public." + table.name, COLLECTION_TYPES, forward)
    for table, field, kind, original in (
        ("public.input_source_snapshots", "variable_code", CatalogNumber(Space.VARIABLE), "varchar(96)"),
        ("public.research_shared_observation_fields", "profile_code", COLLECTION_TYPES["profile_code"], "text"),
        ("public.research_collection_archive_registrations", "version", COLLECTION_TYPES["item_version"], "varchar(128)"),
    ):
        schema, name = table.split(".")
        constraint = f"ck_{name}_{field}"
        if not forward:
            op.drop_constraint(constraint, name, schema=schema, type_="check")
        _convert(table, {field: kind}, forward, original)
        if forward:
            allowed = tuple(_keys(kind).values())
            op.create_check_constraint(constraint, name, f"{field} IN {allowed}", schema=schema)
    _guard(forward)


@contextmanager
def catalog_view(unit_type="text", *, rewrite=None):
    """在同一事务内替换依赖列类型的视图，保留读取授权与所有者。"""
    conn = op.get_bind()
    view = "collection_catalog.collection_item_catalog_view"
    definition = conn.scalar(sa.text(f"SELECT pg_get_viewdef('{view}'::regclass)"))
    readers = conn.scalars(sa.text(
        "SELECT DISTINCT quote_ident(grantee) FROM information_schema.table_privileges "
        "WHERE table_schema='collection_catalog' AND table_name='collection_item_catalog_view' "
        "AND privilege_type='SELECT' AND grantee NOT IN (current_user,'PUBLIC')"
    )).all()
    owner = conn.scalar(sa.text(f"SELECT quote_ident(pg_get_userbyid(relowner)) FROM pg_class WHERE oid='{view}'::regclass"))
    op.execute(f"DROP VIEW {view}")
    yield
    for cast in ("text", "integer"):
        definition = definition.replace(f"NULL::{cast} AS unit_code", f"NULL::{unit_type} AS unit_code")
    if rewrite:
        definition = rewrite(definition)
    conn.exec_driver_sql(f"CREATE VIEW {view} AS " + definition)
    for role in readers:
        conn.exec_driver_sql(f"GRANT SELECT ON {view} TO {role}")
    conn.exec_driver_sql(f"ALTER VIEW {view} OWNER TO {owner}")


def _catalog(forward):
    """表单目录独立于用户数据。"""
    conn = op.get_bind()
    if conn.scalar(sa.text("SELECT to_regnamespace('collection_catalog')")):
        with catalog_view():
            _catalog_columns(conn, forward)


def _catalog_columns(conn, forward):
    fks = conn.execute(sa.text(
        "SELECT conrelid::regclass::text,conname,pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid IN ('collection_catalog.collection_item_fields'::regclass,"
        "'collection_catalog.collection_item_indicators'::regclass) AND contype='f' "
        "AND confrelid IN ('collection_catalog.collection_item_versions'::regclass,"
        "'collection_catalog.collection_item_fields'::regclass)"
    )).all()
    if len(fks) != 3:
        raise ValueError("Collection catalog relationships differ")
    for table, name, _ in fks:
        op.execute(f'ALTER TABLE {table} DROP CONSTRAINT "{name}"')
    if not forward:
        op.drop_constraint("fk_platform_item_release", ITEMS, schema=SCHEMA, type_="foreignkey")
        op.drop_constraint("fk_platform_input_release", BINDINGS, schema=SCHEMA, type_="foreignkey")
        op.drop_constraint("ck_platform_unit", FIELDS, schema=SCHEMA, type_="check")
        op.execute("DROP TRIGGER check_platform_field ON collection_catalog.collection_item_fields")
        op.execute("DROP FUNCTION public.check_platform_field()")
    for name, fields in ((ITEMS, FORM), (FIELDS, COMMON), (BINDINGS, COMMON)):
        _convert(f"{SCHEMA}.{name}", {key: COLLECTION_TYPES[key] for key in fields},
                 forward, "collection_catalog.entity_ref")
    for table, name, ddl in fks:
        op.execute(f'ALTER TABLE {table} ADD CONSTRAINT "{name}" {ddl}')
    if forward:
        op.create_foreign_key("fk_platform_item_release", ITEMS, platform_collection_versions.name,
                              list(FORM), list(FORM), source_schema=SCHEMA, referent_schema="public")
        op.create_foreign_key("fk_platform_input_release", BINDINGS, platform_input_versions.name,
                              list(SOURCE), list(SOURCE), source_schema=SCHEMA, referent_schema="public")
        units = tuple(_keys(CatalogNumber(Space.UNIT)))
        op.create_check_constraint("ck_platform_unit", FIELDS, f"unit_code IN {units}", schema=SCHEMA)
        op.execute("""CREATE FUNCTION public.check_platform_field() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
            BEGIN
              IF NOT EXISTS(SELECT 1 FROM platform_codes item JOIN platform_codes field
                  ON field.namespace=43 AND field.contract_key=item.contract_key||'/'||NEW.field_code
                  WHERE item.code=NEW.item_code) THEN
                RAISE EXCEPTION 'Field is not registered for this item';
              END IF;
              RETURN NEW;
            END $$""")
        op.execute("""CREATE TRIGGER check_platform_field BEFORE INSERT OR UPDATE OF item_code,field_code
            ON collection_catalog.collection_item_fields FOR EACH ROW EXECUTE FUNCTION public.check_platform_field()""")


def upgrade():
    """一次发布所有允许的组合。迁移遇到未知组合会整体回滚。"""
    conn = op.get_bind()
    for table, records in PLATFORM:
        table.create(conn)
        conn.execute(table.insert(), records())
        op.execute(f"CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON {table.name} "
                   "FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()")
    _catalog(True)
    _archives(True)
    op.execute("""DO $$ DECLARE app name; BEGIN
        FOR app IN SELECT grantee FROM information_schema.table_privileges
            WHERE table_schema='public' AND table_name='platform_codes'
            AND privilege_type='SELECT' AND grantee NOT IN (current_user,'PUBLIC')
        LOOP
            EXECUTE format('GRANT SELECT ON public.platform_collection_versions,public.platform_input_versions TO %I', app);
        END LOOP;
    END $$""")


def downgrade():
    """仅用于独立回退演练，恢复原表单目录协议。"""
    _archives(False)
    _catalog(False)
    for table, _ in reversed(PLATFORM):
        table.drop(op.get_bind())
