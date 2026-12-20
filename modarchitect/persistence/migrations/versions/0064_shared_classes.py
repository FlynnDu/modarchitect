# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 19:52
# @Author  : Codex
# @File    : 0064_shared_classes.py
"""按合同分类编号，原位迁移 0063 的业务枚举，保留工作流状态。"""

from contextlib import nullcontext
from importlib import import_module

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM

from modarchitect.persistence.classifications import CALENDAR, CHANNEL, EVIDENCE, SCALE, SOURCE, TYPES, records
from modarchitect.persistence.schema import platform_classifications as dictionary


revision = "0064_shared_classes"
down_revision = "0063_dispatch_attempts"
branch_labels = None
depends_on = None

prior = import_module("modarchitect.persistence.migrations.versions.0061_platform_vocabulary")
CATALOG = "collection_catalog"
CAL = "public.research_collection_calendar"
SAMPLE = "dataset.sample_kind"
WIDE = "dataset.wide_rows"
# 只处理 0063 已确认的表和列。宽表样本是采样尺度的真子集。
FIELDS = {
    CAL: {"kind": "research_collection_kind"},
    "public.research_runs": {"kind": "research_run_kind"},
    WIDE: {"kind": SAMPLE},
    "dataset.wide_columns": {"value_kind": "dataset.value_kind"},
    "public.model_component_definitions": {
        "category": "model_component_category", "execution_mode": "model_execution_mode"},
    "public.model_component_ports": {
        "alignment": "model_port_alignment", "projection": "model_port_projection", "shape": "model_port_shape"},
}
for schema, tables in (("public", prior.PUBLIC), (CATALOG, prior.CATALOG)):
    for table, fields in tables.items():
        for key, (kind, _) in fields.items():
            name = getattr(prior._base(kind), "name", None)
            if name in TYPES:
                FIELDS.setdefault(f"{schema}.{table}", {})[key] = name + ("[]" if isinstance(kind, sa.ARRAY) else "")
for crop in ("cowpea", "fababean", "maize", "melilotoides", "seed_onion", "soybean"):
    FIELDS[f"{CATALOG}.manual_obs_{crop}"]["production_use"] = "crop_production_use"
FIELDS[f"{CATALOG}.manual_obs_maize"]["moisture_basis"] = "grain_moisture_basis"


def _type(name):
    return SCALE if name == SAMPLE else TYPES[name.split(".")[-1].removesuffix("[]")]


def _labels(name):
    labels = _type(name).codes
    return {k: v for k, v in labels.items() if k != "field_season"} if name == SAMPLE else labels


def _expression(sql, name, forward):
    """保留跨列约束，使用显式类型常量以便原样回退。"""
    for label, number in _labels(name).items():
        old, new = f"'{label}'::{name}", f"({number})::smallint"
        sql = sql.replace(old, new) if forward else sql.replace(new, old)
    return sql


def _using(key, name, forward):
    target = ("smallint[]" if name.endswith("[]") else "smallint") if forward else name
    pairs = _labels(name).items()
    if not forward:
        pairs = [(code, label) for label, code in pairs]
    if name.endswith("[]"):
        expr = key + "::text[]"
        for old, new in pairs:
            expr = f"array_replace({expr},'{old}','{new}')"
    else:
        # 原生 CASE 一次顺序转换，不对每行执行字典查询。未知的非空值必须报错。
        cases = " ".join(f"WHEN '{old}' THEN '{new}'" for old, new in pairs)
        expr = f"CASE WHEN {key} IS NOT NULL THEN CASE {key} {cases} ELSE 'unregistered' END END"
    return f"ALTER COLUMN {key} TYPE {target} USING ({expr})::{target}"


def _change(conn, rel, fields, forward):
    """一个表只执行一次改变列类型的 ALTER。所有外键立即验证。"""
    sql = conn.exec_driver_sql
    before, after = [], []
    if rel == CAL:
        # 此生成列引用 kind，先解除依赖，原日期公式来自同一张表。
        expr = conn.scalar(sa.text(f"""SELECT pg_get_expr(adbin,adrelid) FROM pg_attrdef
            WHERE adrelid='{CAL}'::regclass AND adnum=(SELECT attnum FROM pg_attribute
            WHERE attrelid=adrelid AND attname='window_end')"""))
        sql(f"ALTER TABLE {rel} DROP COLUMN window_end")
        expr = _expression(expr, fields["kind"], forward)
        after += [f"ADD COLUMN window_end date GENERATED ALWAYS AS ({expr}) STORED",
                  "ADD CONSTRAINT ck_calendar_window_order CHECK (window_end >= business_date)"]
    if rel == WIDE:
        if forward:
            allowed = tuple(_labels(SAMPLE).values())
            after.append(f"ADD CONSTRAINT ck_wide_kind CHECK (kind IN {allowed})")
        else:
            sql(f"ALTER TABLE {rel} DROP CONSTRAINT ck_wide_kind")
    for key, name in fields.items():
        if key == "quality_status":
            before.append("ALTER COLUMN quality_status DROP DEFAULT")
            value = _type(name).codes["pending"] if forward else "'pending'"
            after.append(f"ALTER COLUMN quality_status SET DEFAULT {value}")
        many = name.endswith("[]")
        if forward:
            rule = _type(name).constraint(key, many=many)
            after.append(f"ADD CONSTRAINT ck_class_{key} CHECK ({rule})")
            if not many:
                after.append(f"ADD CONSTRAINT fk_class_{key} FOREIGN KEY ({key}) REFERENCES public.platform_classifications(code)")
        else:
            before.append(f"DROP CONSTRAINT ck_class_{key}")
            if not many:
                before.append(f"DROP CONSTRAINT fk_class_{key}")
    if before:
        sql(f"ALTER TABLE {rel} " + ", ".join(before))
    checks = conn.execute(sa.text("""
        SELECT conname,pg_get_constraintdef(c.oid),
               ARRAY(SELECT attname FROM pg_attribute WHERE attrelid=c.conrelid AND attnum=ANY(c.conkey))
        FROM pg_constraint c WHERE conrelid=to_regclass(:rel) AND contype='c'
    """), {"rel": rel}).all()
    for constraint, definition, keys in checks:
        involved = fields.keys() & set(keys)
        if not involved:
            continue
        sql(f'ALTER TABLE {rel} DROP CONSTRAINT "{constraint}"')
        if constraint == "ck_scales_present":
            # SMALLINT[] 的子集检查本身已排除空成员。
            continue
        for key in involved:
            name = fields[key]
            if forward and name in ("archive_source", "observation_scale") and rel.startswith("public.research_obs_"):
                # 部分 0060 升级库保留了原 varchar 白名单的显式文本转换。
                definition = definition.replace(f"({key})::text", key)
                for label in _labels(name):
                    for original in (f"'{label}'::text", f"('{label}'::character varying)::text"):
                        definition = definition.replace(original, f"'{label}'::{name}")
            definition = _expression(definition, name, forward)
        after.append(f'ADD CONSTRAINT "{constraint}" {definition}')
    if not forward and "observation_scales" in fields:
        after.append("ADD CONSTRAINT ck_scales_present CHECK (array_position(observation_scales,NULL) IS NULL)")
    sql(f"ALTER TABLE {rel} " + ", ".join(_using(k, n, forward) for k, n in fields.items()))
    if after:
        sql(f"ALTER TABLE {rel} " + ", ".join(after))


def _view(sql, forward):
    for key, old, new in (("field_role", "collection_field_role", "smallint"),
                          ("observation_scales", "observation_scale[]", "smallint[]")):
        a, b = (old, new) if forward else (new, old)
        sql = sql.replace(f"NULL::{a} AS {key}", f"NULL::{b} AS {key}")
    return sql


def _guards(conn, forward):
    """只在 JSON 证据与分类交界处还原标签，保留全部身份、单位及来源校验。"""
    def decode(key, kind):
        cases = " ".join(f"WHEN {n} THEN '{label}'" for n, label in kind.labels.items())
        return f"(CASE NEW.{key} {cases} END)"

    for function, changes in (
        ("validate_collection_archive", [
            ("NEW.source_kind='manual'", f"NEW.source_kind={SOURCE.codes['manual']}"),
            ("NEW.unit_kind::text", decode("unit_kind", SCALE)),
            ("NEW.evidence_kind::text", decode("evidence_kind", EVIDENCE))]),
        ("check_shared_member_plan", [("event.kind <> 'manual'", f"event.kind <> {CALENDAR.codes['manual']}")]),
    ):
        ddl = conn.scalar(sa.text(f"SELECT pg_get_functiondef('public.{function}()'::regprocedure)"))
        for old, new in changes:
            a, b = (old, new) if forward else (new, old)
            if a not in ddl:
                raise ValueError(f"Unexpected classification guard in {function}")
            ddl = ddl.replace(a, b)
        conn.exec_driver_sql(ddl)


def _migrate(forward):
    conn = op.get_bind()
    catalog = conn.scalar(sa.text("SELECT to_regnamespace('collection_catalog')"))
    enums = {name.removesuffix("[]") for fields in FIELDS.values() for name in fields.values()}
    if not catalog:
        enums.difference_update(("grain_moisture_basis", "crop_production_use"))
    if forward:
        dictionary.create(conn)
        conn.execute(dictionary.insert(), records())
        op.execute("""DO $$ DECLARE reader name; BEGIN
          FOR reader IN SELECT grantee FROM information_schema.table_privileges
            WHERE table_schema='public' AND table_name='platform_codes' AND privilege_type='SELECT'
              AND grantee NOT IN ('PUBLIC',current_user)
          LOOP EXECUTE format('GRANT SELECT ON public.platform_classifications TO %I', reader);
          END LOOP;
        END $$""")
    else:
        for name in enums:
            schema, _, key = name.rpartition(".")
            ENUM(*_labels(name), name=key, schema=schema or None).create(conn)
    view = prior.prior.catalog_view("integer", rewrite=lambda sql: _view(sql, forward)) if catalog else nullcontext()
    with view:
        restore = prior._dependencies(conn, forward, channel_type="smallint" if forward else "collection_channel",
                                      rewrite=lambda sql: _expression(sql, "collection_channel", forward)) if catalog else []
        for rel, fields in FIELDS.items():
            if catalog or not rel.startswith(CATALOG + "."):
                _change(conn, rel, fields, forward)
        for statement in restore:
            conn.exec_driver_sql(statement)
    _guards(conn, forward)
    if forward:
        for name in enums:
            conn.exec_driver_sql(f"DROP TYPE {name}")
        from modarchitect.persistence.register_collection_archives import refresh_staged_archive_schema
        refresh_staged_archive_schema(conn, text_digest=True)
    else:
        dictionary.drop(conn)


def upgrade():
    """共享分类切换到平台小整数，保留内部流程状态。"""
    _migrate(True)


def downgrade():
    """在独立库恢复 0063 的原生枚举与合同时序。"""
    _migrate(False)
