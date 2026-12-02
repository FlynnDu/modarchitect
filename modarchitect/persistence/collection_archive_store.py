# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:17
# @Author  : Codex
# @File    : collection_archive_store.py
"""在原验收事务内保存受管采集类型列，并核对不可变原回执。"""

from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal
import re

from sqlalchemy import BigInteger, CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Table, Text, UniqueConstraint, Uuid, insert, select, text
from sqlalchemy.dialects.postgresql import JSONB

from ..collection_archives import ARCHIVE_VERSIONS, archive_item, archive_manifest, archive_profile, require_archive_context
from ..contracts.identifiers import identity_sha256, new_uuid7
from .design_store import DesignConflict
from .schema import metadata, studies


def _columns() -> list:
    """所有分类表复用实际身份列，不把业务原ID转换为浮点或哈希。"""
    return [
        Column("archive_id", Uuid, primary_key=True),
        Column("study_id", Uuid, ForeignKey("research_studies.study_id"), nullable=False),
        Column("provider_name", Text, nullable=False),
        Column("company_id", BigInteger, nullable=False),
        Column("entity_id", BigInteger, nullable=False),
        Column("entity_info_id", BigInteger, nullable=False),
        Column("site_id", BigInteger, nullable=False),
        Column("crop_variety_no", Text, nullable=False),
        Column("evidence_kind", Text, nullable=False),
        Column("source_kind", String(16), nullable=False),
        Column("profile_code", Text, nullable=False),
        Column("archive_contract_sha256", String(64), nullable=False),
        Column("item_code", Text, nullable=False), Column("item_version", Text, nullable=False),
        Column("form_code", Text, nullable=False), Column("form_version", Text, nullable=False),
        Column("task_id", Uuid, ForeignKey("research_collection_tasks.task_id")),
        Column("submission_id", Uuid, ForeignKey("research_collection_submissions.submission_id")),
        Column("acquisition_id", Uuid, ForeignKey("input_acquisitions.acquisition_id")),
        Column("snapshot_id", Uuid, ForeignKey("input_source_snapshots.snapshot_id")),
        Column("record_index", Integer, nullable=False), Column("record_ref", Text, nullable=False),
        Column("field_ref", Text, nullable=False), Column("season_ref", Text, nullable=False),
        Column("crop_code", Text, nullable=False), Column("point_ref", Text), Column("sample_ref", Text),
        Column("unit_kind", String(16), nullable=False), Column("collector_ref", Text),
        Column("planned_date", Date), Column("observed_on", Date),
        Column("recorded_at", DateTime(timezone=True), nullable=False),
        Column("record_context", JSONB, nullable=False),
        Column("reference_windows", JSONB, nullable=False),
    ]


def _build_tables() -> dict[str, Table]:
    """只从随包准确清单建立56种类型元数据，字段保持可选子集。"""
    result = {}
    profiles = {profile["code"]: profile for version in ARCHIVE_VERSIONS for profile in
                (*archive_manifest(version)["profiles"], *archive_manifest(version)["automatic_profiles"])}
    for profile in profiles.values():
        name = profile["storage_table"]
        if not re.fullmatch(r"research_obs_[a-z][a-z0-9_]{0,49}", name):
            raise ValueError("Invalid registered archive relation")
        columns, constraints = _columns(), []
        for field in profile["columns"]:
            code, schema = field["code"], field["schema"]
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", code) or code in {c.name for c in columns}:
                raise ValueError("Invalid registered archive field")
            columns.append(Column(code, Numeric, comment=field["name"] + " / " + field["unit"]))
            expression = "%s > '-Infinity'::numeric AND %s < 'Infinity'::numeric" % (code, code)
            if schema.get("type") == "integer":
                expression += " AND %s = trunc(%s)" % (code, code)
            for key, operator in (("minimum", ">="), ("maximum", "<="), ("exclusiveMinimum", ">"), ("exclusiveMaximum", "<")):
                if key in schema:
                    expression += " AND %s %s %s" % (code, operator, Decimal(str(schema[key])))
            constraints.append(CheckConstraint(expression))
        result[profile["code"]] = Table(name, metadata, *columns, *constraints,
            CheckConstraint("company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0"),
            CheckConstraint("record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''"),
            CheckConstraint("source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')"),
            CheckConstraint("(unit_kind = 'field_season') = (point_ref IS NULL)"),
            CheckConstraint("(unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)"),
            CheckConstraint("(source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)"),
            UniqueConstraint("submission_id", "record_index"), UniqueConstraint("snapshot_id", "record_index"),
            comment=profile["name"] + "；不可变已验收观测的结构化归档。")
    return result


TABLES = _build_tables()
COMMON_COLUMNS = frozenset(c.name for c in next(iter(TABLES.values())).c if c.name not in {
    field["code"] for field in archive_manifest()["profiles"][0]["columns"]})


def archive_tables(version: str | None = None) -> dict[str, Table]:
    """迁移、写入和验收共享同一类型表元数据。"""
    if version is None:
        return TABLES
    manifest = archive_manifest(version)
    return {profile["code"]: TABLES[profile["code"]] for profile in (*manifest["profiles"], *manifest["automatic_profiles"])}


def verify_archive_runtime_role(engine) -> None:
    """启动时要求0033真实类型表、强制RLS及最小追加权限，不静默降级旧数据库。"""
    registry_name = "research_collection_archive_registrations"
    with engine.connect() as connection:
        rows = connection.execute(text("""SELECT c.relname,c.relkind,c.relrowsecurity,c.relforcerowsecurity,
            pg_has_role(c.relowner,'MEMBER') AS owns,
            has_table_privilege(current_user,c.oid,'SELECT') AS reads,
            has_table_privilege(current_user,c.oid,'INSERT') AS appends,
            has_table_privilege(current_user,c.oid,'UPDATE') AS updates,
            has_table_privilege(current_user,c.oid,'DELETE') AS deletes,
            has_table_privilege(current_user,c.oid,'TRUNCATE') AS truncates
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relname=ANY(:names)"""),
            {"names": [table.name for table in TABLES.values()] + [registry_name]}).mappings().all()
        source_marker = connection.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid=to_regclass('public.input_source_snapshots') AND attname='archive_contract_sha256' AND NOT attisdropped)"))
    registry = next((row for row in rows if row["relname"] == registry_name), None)
    archive_rows = [row for row in rows if row["relname"] != registry_name]
    unsafe_registry = registry is None or registry["relkind"] != "r" or registry["owns"] or not registry["reads"] or any(
        registry[privilege] for privilege in ("appends", "updates", "deletes", "truncates"))
    if not source_marker or unsafe_registry or len(archive_rows) != len(TABLES) or any(not (r["relrowsecurity"] and r["relforcerowsecurity"] and r["reads"] and r["appends"])
            or r["owns"] or r["updates"] or r["deletes"] or r["truncates"] for r in archive_rows):
        raise RuntimeError("Structured collection archive migration or runtime row security is unsafe")


def archive_business_context(context: dict, *, required: bool = True) -> dict | None:
    """从准确实施上下文读取五字段；旧无来源上下文不猜值。"""
    business = context.get("business_context")
    variety = context.get("crop_variety_no") or (context.get("business_binding") or {}).get("crop_variety_no")
    if business is None or variety is None:
        if required:
            raise ValueError("Structured collection archives require the original complete business context and variety")
        return None
    original = require_archive_context(context)
    return {key: original[key] for key in ("provider_name", "company_id", "entity_id", "entity_info_id", "site_id", "crop_variety_no")} | {
        "evidence_kind": context.get("evidence_kind", "unknown")}


def _study_context(connection, study_id) -> dict:
    """在同一RLS事务读取不可变研究来源，避免使用浏览器重复声明。"""
    return connection.execute(select(studies.c.context_json).where(studies.c.study_id == study_id)).scalar_one()


def _manual_item(rule: dict) -> dict | None:
    """旧无标记规则保持原协议，带归档标记的未知版本必须明确拒绝。"""
    item = archive_item(rule["item_code"], rule["item_version"])
    automatic = {row["item_code"] for row in archive_manifest()["automatic_items"]}
    if item is None or rule["item_code"] in automatic:
        if rule.get("archive") is not None:
            raise DesignConflict("Marked manual archive contract is unavailable")
        return None
    expected = identity_sha256({"item": item, "profile": archive_profile(item["profile_code"])})
    if (rule.get("archive") or {}).get("contract_sha256") != expected:
        raise DesignConflict("Marked manual archive contract differs from its exact version")
    return item


def persist_manual_archive(connection, rule: dict, task: dict, receipt: dict) -> None:
    """新准确人工项在回执相同事务写入实际数值列；历史项不补写。"""
    item = _manual_item(rule)
    if item is None:
        return
    if rule.get("entry_protocol") != "date_results_v1":
        raise ValueError("Structured manual archives require date_results_v1")
    if identity_sha256(receipt["records"]) != receipt["request_sha256"]:
        raise DesignConflict("Validated collection records changed during persistence")
    contract_sha = identity_sha256({"item": item, "profile": archive_profile(item["profile_code"])})
    context = _study_context(connection, task["study_id"])
    business = archive_business_context(context)
    scope = task["scope"]
    if scope.get("business_context") != context.get("business_context") or scope["variety_no"] != business["crop_variety_no"]:
        raise ValueError("Structured archive business identity differs from the frozen task")
    table = TABLES[item["profile_code"]]
    payloads = []
    for index, record in enumerate(receipt["records"]):
        values = {field: Decimal(str(measurement["value"])) for field, measurement in record["measurements"].items()}
        if not values.keys() <= set(table.c.keys()) - COMMON_COLUMNS:
            raise ValueError("Structured archive contains an unregistered measurement column")
        header = {key: value for key, value in record.items() if key != "measurements"}
        payloads.append(dict(
            archive_id=new_uuid7(), study_id=task["study_id"], **business, source_kind="manual",
            profile_code=item["profile_code"], archive_contract_sha256=contract_sha,
            **{key: item[key] for key in ("item_code", "item_version", "form_code", "form_version")},
            task_id=task["task_id"], submission_id=receipt["submission_id"], record_index=index,
            record_ref=record["record_ref"], **scope["object"], point_ref=scope["point_ref"], sample_ref=scope.get("sample_ref"),
            unit_kind=rule["unit_kind"], collector_ref=scope.get("collector_ref"), planned_date=task["business_date"],
            observed_on=date.fromisoformat(record["observed_on"]), recorded_at=receipt["created_at"],
            record_context=header, reference_windows=[], **values))
    connection.execute(insert(table), payloads)


def read_manual_archive(connection, rule: dict, task: dict, receipt: dict) -> list[dict]:
    """从实际类型列重建新协议值并核对整个原回执摘要，旧记录原样读取。"""
    item = _manual_item(rule)
    if item is None:
        return receipt["records"]
    table = TABLES[item["profile_code"]]
    rows = connection.execute(select(table).where(table.c.submission_id == receipt["submission_id"],
        table.c.task_id == task["task_id"], table.c.study_id == task["study_id"]).order_by(table.c.record_index)).mappings().all()
    if len(rows) != len(receipt["records"]):
        raise DesignConflict("Structured collection archive members differ from the receipt")
    indicators = {i["field_code"]: i for i in rule["indicators"]}
    records = []
    for index, row in enumerate(rows):
        if row["record_index"] != index:
            raise DesignConflict("Structured collection archive order differs")
        values = {}
        for field, indicator in indicators.items():
            if row[field] is None:
                continue
            # 原JSON的数值表示参与摘要；只借它保留int/float表示，数值本身一律取实际类型列。
            original = receipt["records"][index]["measurements"][field]["value"]
            if row[field] != Decimal(str(original)):
                raise DesignConflict("Structured archive numeric value differs")
            values[field] = {"value": original, "unit": indicator["unit"]}
        records.append({**deepcopy(row["record_context"]), "measurements": values})
    if identity_sha256(records) != receipt["request_sha256"]:
        raise DesignConflict("Structured collection archive checksum differs from the receipt")
    return records


def _source_item(binding: dict) -> tuple[dict, dict] | None:
    """按准确源绑定定位已登记的自动项，不凭变量同名替代来源。"""
    matches = []
    for item in archive_manifest()["automatic_items"]:
        for mapping in item["mappings"]:
            if (mapping["source_kind"], mapping["source_code"], mapping["source_version"], mapping["source_sha256"]) == (
                    binding["kind"], binding["code"], binding["definition_version"], binding["contract_sha256"]):
                matches.append((item, mapping))
    if len(matches) > 1:
        raise ValueError("Structured automatic archive mapping is ambiguous")
    return matches[0] if matches else None


def prepare_source_archive(connection, acquisition: dict, raw: dict) -> dict | None:
    """在新快照插入前准确判断归档合同，旧无来源身份路径保持不适用。"""
    if acquisition["study_id"] is None:
        return None
    context = _study_context(connection, acquisition["study_id"])
    business = archive_business_context(context, required=False)
    if business is None:
        return None
    selected = _source_item(raw["binding"])
    if selected is None:
        return None
    item, mapping = selected
    return {"business": business, "item": item, "mapping": mapping,
        "contract_sha256": identity_sha256({"item": item, "profile": archive_profile(item["profile_code"])})}


def persist_source_archive(connection, acquisition: dict, snapshot_row: dict, selection: dict | None = None) -> None:
    """新源快照同事务投影，静态参考只存一次，旧无业务身份来源保持原样。"""
    marker = snapshot_row.get("archive_contract_sha256")
    if marker is None:
        return
    raw = snapshot_row["snapshot_json"]
    selection = selection or prepare_source_archive(connection, acquisition, raw)
    if selection is None or selection["contract_sha256"] != marker:
        raise ValueError("Structured source archive contract differs from its sealed marker")
    business, item, mapping = (selection[key] for key in ("business", "item", "mapping"))
    table = TABLES[item["profile_code"]]
    static = raw["format"] == "static_source_snapshot_v2"
    rows = [None] if static else raw["observations"]["rows"]
    field = mapping["field_code"]
    record_context = {"format": raw["format"], "source_snapshot_sha256": snapshot_row["snapshot_sha256"]}
    payloads = []
    for index, row in enumerate(rows):
        value = raw["static_record"]["value"] if static else row["values"][snapshot_row["variable_code"]]
        obj = raw["request"]["object"] if static else row["object"]
        payloads.append(dict(
            archive_id=new_uuid7(), study_id=acquisition["study_id"], **business, source_kind="third_party",
            profile_code=item["profile_code"],
            archive_contract_sha256=marker,
            **{key: item[key] for key in ("item_code", "item_version", "form_code", "form_version")},
            acquisition_id=acquisition["acquisition_id"], snapshot_id=snapshot_row["snapshot_id"], record_index=index,
            record_ref="source:%s:%s" % (snapshot_row["snapshot_id"], index), **obj, unit_kind="field_season",
            observed_on=None if static else date.fromisoformat(row["business_date"]),
            recorded_at=datetime.fromisoformat(raw["acquired_at"]), record_context=record_context,
            reference_windows=raw["request"].get("reference_windows", []), **{field: Decimal(str(value))}))
    connection.execute(insert(table), payloads)


def _source_from_rows(row: dict, archived: list) -> dict:
    """用实际数值列重建源快照，任何缺行或漂移都不能回退JSON。"""
    raw = deepcopy(row["snapshot_json"])
    selected = _source_item(raw["binding"])
    if selected is None:
        raise DesignConflict("Structured source archive mapping is unavailable")
    item, mapping = selected
    contract = identity_sha256({"item": item, "profile": archive_profile(item["profile_code"])})
    if contract != row["archive_contract_sha256"]:
        raise DesignConflict("Structured source archive contract changed")
    static = raw["format"] == "static_source_snapshot_v2"
    expected = 1 if static else len(raw["observations"]["rows"])
    if len(archived) != expected:
        raise DesignConflict("Structured source archive members differ from the snapshot")
    fields = {column["code"] for column in archive_profile(item["profile_code"])["columns"]}
    for index, record in enumerate(archived):
        if record["record_index"] != index or {field for field in fields if record[field] is not None} != {mapping["field_code"]}:
            raise DesignConflict("Structured source archive value members differ")
        if record["archive_contract_sha256"] != contract:
            raise DesignConflict("Structured source archive row contract differs")
        value = record[mapping["field_code"]]
        original = raw["static_record"]["value"] if static else raw["observations"]["rows"][index]["values"][row["variable_code"]]
        if value != Decimal(str(original)):
            raise DesignConflict("Structured source numeric value differs")
        # 已实际核对类型列数值，序列化表示沿不可变原文，避免NUMERIC归一负零改变快照摘要。
        value = original
        if static:
            raw["static_record"]["value"] = value
        else:
            raw["observations"]["rows"][index]["values"][row["variable_code"]] = value
    if identity_sha256(raw) != row["snapshot_sha256"]:
        raise DesignConflict("Structured source archive checksum differs from the snapshot")
    return raw


def read_source_archives(connection, rows) -> dict:
    """每个真实类型表最多查询一次，准确marker要求完整重建，旧NULL保留原文。"""
    result, groups = {}, {}
    for raw in rows:
        row = dict(raw)
        if identity_sha256(row["snapshot_json"]) != row["snapshot_sha256"]:
            raise DesignConflict("Persisted source snapshot checksum differs")
        if row.get("archive_contract_sha256") is None:
            result[row["snapshot_id"]] = row["snapshot_json"]
            continue
        selected = _source_item(row["snapshot_json"]["binding"])
        if selected is None:
            raise DesignConflict("Structured source archive mapping is unavailable")
        groups.setdefault(selected[0]["profile_code"], []).append(row)
    for code, members in groups.items():
        table = TABLES[code]
        stored = connection.execute(select(table).where(table.c.snapshot_id.in_(
            [row["snapshot_id"] for row in members])).order_by(table.c.snapshot_id, table.c.record_index)).mappings()
        indexed = {}
        for record in stored:
            indexed.setdefault(record["snapshot_id"], []).append(record)
        for row in members:
            result[row["snapshot_id"]] = _source_from_rows(row, indexed.get(row["snapshot_id"], []))
    return result


def read_source_archive(connection, row: dict) -> dict:
    """单快照与批量取源共用相同重建规则。"""
    return read_source_archives(connection, [row])[row["snapshot_id"]]
