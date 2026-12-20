# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 19:08
# @Author  : Codex
# @File    : 0061_platform_vocabulary.py
"""按领域收紧平台值域。每张归档表一次换列，保留组合校验。"""

from contextlib import nullcontext
from importlib import import_module

from alembic import op
import sqlalchemy as sa

from modarchitect.contracts.platform_codes import BLOCK, KEYS, Space
from modarchitect.persistence import vocabulary as v
from modarchitect.persistence.collection_archive_store import TABLES
from modarchitect.persistence.platform_codes import UNIT_NUMBER


revision = "0061_platform_vocabulary"
down_revision = "0060_archive_indexes"
branch_labels = None
depends_on = None

prior = import_module("modarchitect.persistence.migrations.versions.0058_collection_codes")
SCHEMA = "collection_catalog"
ARCHIVE = {"source_kind": (v.ARCHIVE_SOURCE, "varchar(16)"), "unit_kind": (v.SCALE, "varchar(16)"),
           "evidence_kind": (v.EVIDENCE, "text")}
MANUAL = {"sample_kind": (v.SCALE, "text"), "quality_status": (v.QUALITY, "text")}
CHANNEL = {"collection_kind": (v.CHANNEL, "text")}
PUBLIC = {
    "research_report_tasks": {"status": (v.REPORT_TASK, "varchar(24)")},
    "research_report_batches": {"status": (v.REPORT_BATCH, "varchar(24)")},
    "research_report_work": {"status": (v.REPORT_WORK, "varchar(24)")},
    "research_report_task_index": {"active": (sa.Boolean(), "integer")},
    "research_collection_applications": {"status": (v.APPLICATION, "varchar(24)")},
    "research_collection_archive_registrations": {"state": (v.REGISTRATION, "varchar(16)")},
    "research_shared_observation_fields": {"number_kind": (v.NUMBER, "varchar(8)")},
    "research_design_data": {"data_kind": (v.DATA_ORIGIN, "varchar(24)")},
    "platform_input_versions": {"source_kind": (v.INPUT_SOURCE, "text")},
    "model_component_definitions": {"operations": (sa.ARRAY(v.OPERATION), "text[]"),
                                    "sampling_units": (sa.ARRAY(v.SCALE), "text[]"),
                                    "related_capabilities": (sa.ARRAY(v.CAPABILITY), "text[]")},
    "model_component_ports": {"semantic": (v.PORT_SEMANTIC, "varchar(96)"),
                              "output_view": (v.OUTPUT_VIEW, "varchar(96)")},
    **{table.name: ARCHIVE for table in TABLES.values()},
}
CATALOG = {
    "collection_item_versions": {**CHANNEL, "state": (v.ITEM_STATE, "text")},
    "collection_item_fields": {"field_role": (v.FIELD_ROLE, "text"),
                               "observation_scales": (sa.ARRAY(v.SCALE), "text[]")},
    "collection_item_indicators": {"source_kind": (v.INPUT_SOURCE, "text"), "unit_kind": (v.SCALE, "text"),
                                   "binding_state": (v.BINDING, "text"), "mapping_kind": (v.MAPPING, "text")},
    "third_party_snapshots": {**CHANNEL, "soil_statistic": (v.SOIL_STATISTIC, "text")},
    "third_party_form_records": CHANNEL,
    "third_party_metrics": CHANNEL,
    **{key: MANUAL for code, key in KEYS.items() if code // BLOCK == Space.FORM and key.startswith("manual_obs_")},
}


def _base(kind):
    return kind.item_type if isinstance(kind, sa.ARRAY) else kind


def _typed(sql, kinds, forward):
    """仅改参与表达式的枚举常量类型。"""
    for kind in kinds:
        for label in kind.enums:
            old, new = f"'{label}'::text", f"'{label}'::{kind.name}"
            sql = sql.replace(old, new) if forward else sql.replace(new, old)
    return sql


def _view(sql, forward):
    for field, kind in (("field_role", v.FIELD_ROLE.name), ("observation_scales", v.SCALE.name + "[]")):
        old = "text[]" if field == "observation_scales" else "text"
        source, target = (old, kind) if forward else (kind, old)
        sql = sql.replace(f"NULL::{source} AS {field}", f"NULL::{target} AS {field}")
    return _typed(sql, [v.BINDING, v.ITEM_STATE], forward)


def _old_checks(rel, fields):
    """只替换原本与新类型等价的单列白名单，第三方来源等子集仍受额外限制。"""
    if fields is ARCHIVE:
        return [f"source_kind IN {tuple(v.ARCHIVE_SOURCE.enums)} AND unit_kind IN {tuple(v.SCALE.enums)}"]
    if "active" in fields:
        return ["active IN (0,1)"]
    result = []
    for key, (kind, _) in fields.items():
        if key == "observation_scales":
            result.append(f"observation_scales <@ ARRAY{v.SCALE.enums}")
        elif kind in (v.APPLICATION, v.REGISTRATION, v.REPORT_BATCH, v.REPORT_WORK, v.NUMBER, v.ITEM_STATE,
                      v.FIELD_ROLE, v.SCALE, v.BINDING, v.MAPPING, v.QUALITY) or (kind is v.CHANNEL and "item_versions" in rel):
            result.append(f"{key} IN {tuple(kind.enums)}")
    return result


def _change(rel, fields, forward):
    """组合条件保留。值域不匹配时由 PostgreSQL 拒绝整个事务。"""
    conn = op.get_bind()
    columns = dict(conn.execute(sa.text(
        "SELECT attname,atttypid::regtype::text FROM pg_attribute WHERE attrelid=to_regclass(:rel) "
        "AND attnum>0 AND NOT attisdropped"), {"rel": rel}).all())
    actions, restore = [], []
    for name, (kind, old) in fields.items():
        target = kind.compile(dialect=conn.dialect) if forward else old
        if columns[name] == target:
            continue
        default = {"quality_status": "pending", "state": "draft"}.get(name)
        if rel.startswith(SCHEMA + ".") and default:
            actions.append(f"ALTER COLUMN {name} DROP DEFAULT")
            restore.append(f"ALTER COLUMN {name} SET DEFAULT '{default}'")
        source = name if isinstance(kind, sa.Boolean) else f"{name}::text"
        actions.append(f"ALTER COLUMN {name} TYPE {target} USING {source}::{target}")
    if not actions:
        return
    checks = conn.execute(sa.text("""
        SELECT conname,pg_get_constraintdef(x.oid),
          ARRAY(SELECT attname FROM pg_attribute WHERE attrelid=x.conrelid AND attnum=ANY(x.conkey))
        FROM pg_constraint x WHERE x.conrelid=to_regclass(:rel) AND contype='c'
    """), {"rel": rel}).all()
    for name, definition, keys in checks:
        if not fields.keys() & set(keys):
            continue
        conn.exec_driver_sql(f'ALTER TABLE {rel} DROP CONSTRAINT "{name}"')
        if forward and ((fields is ARCHIVE and set(keys) == {"unit_kind", "source_kind"}) or
                        (len(keys) == 1 and (" = ANY " in definition or " <@ ARRAY" in definition)
                         and any(rule.startswith(keys[0] + " ") for rule in _old_checks(rel, fields)))):
            continue
        if name == "ck_report_task_state":
            definition = "CHECK (revision >= 1)" if forward else "CHECK (status IN ('active','paused','completed') AND revision>=1)"
        # 新安装时早期版本可能已创建枚举列，回退时同时恢复组合约束中的枚举常量。
        if not forward or rel.startswith(SCHEMA + "."):
            kinds = [_base(x) for x, _ in fields.values() if isinstance(_base(x), sa.Enum)]
            definition = _typed(definition, kinds, forward)
        restore.append(f'ADD CONSTRAINT "{name}" {definition}')
    conn.exec_driver_sql(f"ALTER TABLE {rel} " + ", ".join(actions))
    if not forward:
        restore.extend(f"ADD CHECK ({rule})" for rule in _old_checks(rel, fields))
    if restore:
        conn.exec_driver_sql(f"ALTER TABLE {rel} " + ", ".join(restore))


def _dependencies(conn, forward, *, channel_type=None, rewrite=None):
    """仅重建数据库生成的常量和日期，恢复原表达式、注释及日期外键。"""
    links = conn.execute(sa.text("""
        SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid)
        FROM pg_constraint WHERE connamespace='collection_catalog'::regnamespace AND
        ((contype='f' AND conrelid IN ('collection_catalog.third_party_snapshots'::regclass,
          'collection_catalog.third_party_form_records'::regclass,'collection_catalog.collection_item_indicators'::regclass)
          AND conname <> 'fk_class_collection_kind'
          AND (conname='fk_platform_input_release' OR pg_get_constraintdef(oid) LIKE '%collection_kind%'))
         OR (contype='u' AND conrelid='collection_catalog.third_party_snapshots'::regclass
          AND pg_get_constraintdef(oid) LIKE '%source_observation_date%'))
        ORDER BY contype
    """)).all()
    if len(links) != 5:
        raise ValueError("Unexpected collection source links")
    for rel, name, _ in links:
        conn.exec_driver_sql(f'ALTER TABLE {rel} DROP CONSTRAINT "{name}"')
    derived = conn.execute(sa.text("""
        SELECT c.relname,a.attname,pg_get_expr(d.adbin,d.adrelid),col_description(c.oid,a.attnum)
        FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
        JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
        WHERE c.relnamespace='collection_catalog'::regnamespace AND c.relkind='r'
          AND a.attgenerated='s' AND c.relname=ANY(:tables)
          AND a.attname IN ('collection_kind','matched_source_date','source_observation_date')
    """), {"tables": list(CATALOG)}).all()
    if len(derived) != 2 + sum(fields is MANUAL for fields in CATALOG.values()):
        raise ValueError("Unexpected source date or manual form definitions")
    restore = []
    for name, key, expression, comment in derived:
        rel = f"{SCHEMA}.{name}"
        conn.exec_driver_sql(f"ALTER TABLE {rel} DROP COLUMN {key}")
        target = (channel_type or (v.CHANNEL.name if forward else "text")) if key == "collection_kind" else "date"
        expr = rewrite(expression) if rewrite else _typed(expression, [v.CHANNEL], forward)
        restore.append(f"ALTER TABLE {rel} ADD COLUMN {key} {target} GENERATED ALWAYS AS ({expr}) STORED")
        if comment:
            restore.append(f"COMMENT ON COLUMN {rel}.{key} IS " + sa.literal(comment).compile(
                dialect=conn.dialect, compile_kwargs={"literal_binds": True}).string)
    return restore + [f'ALTER TABLE {rel} ADD CONSTRAINT "{name}" {ddl}' for rel, name, ddl in reversed(links)]


def _migrate(forward):
    conn = op.get_bind()
    enums = {kind.name: kind for fields in (*PUBLIC.values(), *CATALOG.values())
             for col, _ in fields.values() if isinstance(kind := _base(col), sa.Enum) and kind is not v.OPERATION}
    if forward:
        for kind in enums.values():
            kind.create(conn, checkfirst=True)
    trigger = conn.execute(sa.text("""
        SELECT pg_get_triggerdef(oid) FROM pg_trigger
        WHERE tgrelid='public.research_collection_applications'::regclass
          AND tgname='advance_input' AND tgenabled='O'
    """)).scalar_one()
    conn.exec_driver_sql("DROP TRIGGER advance_input ON public.research_collection_applications")
    installed = conn.scalar(sa.text("SELECT to_regnamespace('collection_catalog')"))
    with prior.catalog_view("integer", rewrite=lambda sql: _view(sql, forward)) if installed else nullcontext():
        restore = _dependencies(conn, forward) if installed else []
        for name, fields in PUBLIC.items():
            _change("public." + name, fields, forward)
        if installed:
            for name, fields in CATALOG.items():
                _change(SCHEMA + "." + name, fields, forward)
        for sql in restore:
            conn.exec_driver_sql(sql)
    conn.exec_driver_sql(trigger)
    table = "model_component_ports"
    if not forward:
        op.drop_constraint("fk_port_unit", table, type_="foreignkey")
        op.drop_constraint("ck_port_unit", table, type_="check")
    prior._convert("public." + table, {"unit": UNIT_NUMBER}, forward)
    if forward:
        op.create_foreign_key("fk_port_unit", table, "platform_codes", ["unit"], ["code"])
        op.create_check_constraint("ck_port_unit", table, f"unit / {BLOCK} = {Space.UNIT.value}")
    guard = conn.scalar(sa.text("SELECT pg_get_functiondef('public.validate_collection_archive()'::regprocedure)"))
    for col in ("unit_kind", "evidence_kind"):
        old = f"NEW.{col}"
        new = old + "::text"
        guard = guard.replace(old, new) if forward else guard.replace(new, old)
    conn.exec_driver_sql(guard)
    if not forward:
        for kind in enums.values():
            kind.drop(conn)


def upgrade():
    """收紧平台值域，未知值或依赖不一致时整批失败。"""
    _migrate(True)


def downgrade():
    """回退至 0060 的原类型和限定。"""
    _migrate(False)
