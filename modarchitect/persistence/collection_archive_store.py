# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:17
# @Author  : Codex
# @File    : collection_archive_store.py
"""在原验收事务内保存受管采集类型列，并核对不可变原回执。"""

from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal
import re

from sqlalchemy import BigInteger, CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, LargeBinary, MetaData, String, Table, Text, Uuid, insert, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator

from ..collection_archives import ARCHIVE_VERSIONS, archive_item, archive_manifest, archive_profile, require_archive_context
from ..contracts.identifiers import identity_sha256, new_uuid7, valid_sha256
from ..read_context import source_reuse_enabled
from .base import DesignConflict
from .collection_numeric_columns import scientific_columns
from .schema import metadata, studies
from .platform_codes import COLLECTION_TYPES
from . import vocabulary
from .classifications import SOURCE, EVIDENCE, SCALE


class ArchiveDigest(TypeDecorator):
    """库内保留完整 32 字节，归档及原回执仍按规范十六进制核对。"""

    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not valid_sha256(value):
            raise ValueError("Invalid archive contract SHA-256")
        return bytes.fromhex(value)

    def process_result_value(self, value, dialect):
        return None if value is None else value.hex()


def _columns(legacy) -> list:
    """新表按最终物理对齐分组，变长文本不穿插在定长业务列之间。"""
    return [
        Column("archive_id", Uuid, primary_key=True),
        Column("study_id", Uuid, ForeignKey("research_studies.study_id"), nullable=False),
        Column("company_id", BigInteger, nullable=False),
        Column("entity_id", BigInteger, nullable=False),
        Column("entity_info_id", BigInteger, nullable=False),
        Column("site_id", BigInteger, nullable=False),
        Column("recorded_at", DateTime(timezone=True), nullable=False),
        Column("task_id", Uuid, ForeignKey("research_collection_tasks.task_id")),
        Column("submission_id", Uuid, ForeignKey("research_collection_submissions.submission_id")),
        Column("acquisition_id", Uuid, ForeignKey("input_acquisitions.acquisition_id")),
        Column("snapshot_id", Uuid, ForeignKey("input_source_snapshots.snapshot_id")),
        Column("record_index", Integer, nullable=False),
        Column("planned_date", Date), Column("observed_on", Date),
        *(Column(key, kind, nullable=False) for key, kind in COLLECTION_TYPES.items()),
        Column("evidence_kind", vocabulary.EVIDENCE, nullable=False) if legacy else EVIDENCE.column("evidence_kind"),
        Column("source_kind", vocabulary.ARCHIVE_SOURCE, nullable=False) if legacy else SOURCE.column("source_kind"),
        Column("unit_kind", vocabulary.SCALE, nullable=False) if legacy else SCALE.column("unit_kind"),
        Column("archive_contract_sha256", String(64) if legacy else ArchiveDigest(), nullable=False),
        Column("provider_name", Text, nullable=False), Column("crop_variety_no", Text, nullable=False),
        Column("crop_code", String(96), nullable=False), Column("record_ref", Text, nullable=False),
        Column("field_ref", Text, nullable=False), Column("season_ref", Text, nullable=False),
        Column("point_ref", Text), Column("sample_ref", Text), Column("collector_ref", Text),
        *([Column("record_context", JSONB, nullable=False),
           Column("reference_windows", JSONB, nullable=False)] if legacy else []),
    ]


SOURCE_IDS = ("submission_id", "snapshot_id")


def _build_tables(*, legacy=False) -> dict[str, Table]:
    """只从随包准确清单建立归档表元数据，字段保持可选子集。"""
    meta = MetaData() if legacy else metadata
    if legacy:
        for column in _columns(True):
            for fk in column.foreign_keys:
                parent, field = fk.target_fullname.split(".")
                Table(parent, meta, Column(field, Uuid))
    source = {key: repr(key) if legacy else value for key, value in SOURCE.codes.items()}
    unit = {key: repr(key) if legacy else value for key, value in SCALE.codes.items()}
    result = {}
    profiles = {profile["code"]: profile for version in ARCHIVE_VERSIONS for profile in
                (*archive_manifest(version)["profiles"], *archive_manifest(version)["automatic_profiles"])}
    for profile in profiles.values():
        name = profile["storage_table"]
        if not re.fullmatch(r"research_obs_[a-z][a-z0-9_]{0,49}", name):
            raise ValueError("Invalid registered archive relation")
        columns = _columns(legacy)
        numeric, constraints = scientific_columns(profile, {c.name for c in columns})
        columns.extend(numeric)
        result[profile["code"]] = Table(name, meta, *columns, *constraints,
            CheckConstraint("company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0"),
            CheckConstraint("record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''"),
            CheckConstraint(f"(unit_kind = {unit['field_season']}) = (point_ref IS NULL)"),
            CheckConstraint(f"(unit_kind IN ({unit['plant']},{unit['quadrat']})) = (sample_ref IS NOT NULL)"),
            CheckConstraint(f"(source_kind={source['manual']} AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind={source['third_party']} AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)"),
            # 两种来源互斥。仅索引实际回执或快照，保留各自记录序号的唯一性。
            *(Index(None, key, "record_index", unique=True, postgresql_where=text(f"{key} IS NOT NULL"))
              for key in SOURCE_IDS),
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


def archive_source_indexes(connection) -> dict:
    """一次核对所有表的来源唯一键及非空条件，防止缺索引或缩小唯一性范围。"""
    indexes = {table.name: [] for table in TABLES.values()}
    rows = connection.execute(text("""
        SELECT c.relname, pg_get_indexdef(i.indexrelid,1,true) AS source,
               pg_get_indexdef(i.indexrelid,2,true) AS position,
               pg_get_expr(i.indpred,i.indrelid,true) AS predicate
        FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid
        WHERE c.relnamespace='public'::regnamespace AND c.relname=ANY(:names)
          AND i.indisunique AND i.indisvalid AND i.indisready AND i.indnkeyatts=2
          AND i.indpred IS NOT NULL
        ORDER BY 1,2
    """), {"names": list(indexes)})
    for name, key, position, predicate in rows:
        indexes[name].append((key, position, predicate))
    required = sorted((key, "record_index", f"{key} IS NOT NULL") for key in SOURCE_IDS)
    for name, definitions in indexes.items():
        if definitions != required:
            raise ValueError(f"Collection archive source indexes differ: {name}")
    return indexes


def verify_archive_runtime_role(engine) -> None:
    """启动时要求0033真实类型表、强制RLS及最小追加权限，不静默降级旧数据库。"""
    registry_name = "research_collection_archive_registrations"
    with engine.connect() as connection:
        rows = connection.execute(text("""SELECT c.relname,c.relkind,c.relrowsecurity,c.relforcerowsecurity,
            EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attname='archive_contract_sha256'
                    AND a.atttypid='bytea'::regtype AND a.attnotnull AND NOT a.attisdropped) AS binary_digest,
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
    if not source_marker or unsafe_registry or len(archive_rows) != len(TABLES) or any(not (r["relrowsecurity"] and r["relforcerowsecurity"] and r["binary_digest"] and r["reads"] and r["appends"])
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
    if (rule.get("archive") or {}).get("storage_table", "").startswith("research_shared_"):
        raise DesignConflict("A unified collection task must retain its shared job link")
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
        payloads.append(dict(
            archive_id=new_uuid7(), study_id=task["study_id"], **business, source_kind="manual",
            profile_code=item["profile_code"], archive_contract_sha256=contract_sha,
            **{key: item[key] for key in ("item_code", "item_version", "form_code", "form_version")},
            task_id=task["task_id"], submission_id=receipt["submission_id"], record_index=index,
            record_ref=record["record_ref"], **scope["object"], point_ref=scope["point_ref"], sample_ref=scope.get("sample_ref"),
            unit_kind=rule["unit_kind"], collector_ref=scope.get("collector_ref"), planned_date=task["business_date"],
            observed_on=date.fromisoformat(record["observed_on"]), recorded_at=receipt["created_at"], **values))
    connection.execute(insert(table), payloads)


def read_manual_archive(connection, rule: dict, task: dict, receipt: dict) -> list[dict]:
    """单条回执和构表批量回读共享准确版本及原值校验。"""
    return read_manual_archives(connection, [(rule, task, receipt)])[task.get("task_id")]


def read_manual_archives(connection, entries) -> dict:
    """按归档表合批。只接受同一研究、任务和回执的行，不能只靠日期或作物匹配。"""
    groups, result = {}, {}
    for rule, task, receipt in entries:
        item = _manual_item(rule)
        if item is None:
            result[task.get("task_id")] = receipt["records"]
            continue
        key = (receipt["submission_id"], task["task_id"], task["study_id"])
        groups.setdefault(item["profile_code"], {})[key] = (rule, receipt)
    for profile, members in groups.items():
        table = TABLES[profile]
        c = table.c
        fields = {i["field_code"] for rule, _ in members.values() for i in rule["indicators"]}
        query = select(c.submission_id, c.task_id, c.study_id, c.record_index, c.record_ref, c.observed_on,
                       *(c[code] for code in sorted(fields))).where(
            c.submission_id.in_([key[0] for key in members])
        ).order_by(c.submission_id, c.record_index)
        indexed = {}
        for row in connection.execute(query).mappings():
            key = row["submission_id"], row["task_id"], row["study_id"]
            if key not in members:
                raise DesignConflict("Structured collection archive ownership differs")
            indexed.setdefault(key, []).append(row)
        for key, (rule, receipt) in members.items():
            result[key[1]] = _manual_from_rows(rule, receipt, indexed.get(key, []))
    return result


def _manual_from_rows(rule, receipt, rows):
    """重建每份回执时核对数量、顺序、原值及摘要。"""
    if len(rows) != len(receipt["records"]):
        raise DesignConflict("Structured collection archive members differ from the receipt")
    indicators = {i["field_code"]: i for i in rule["indicators"]}
    records = []
    for index, row in enumerate(rows):
        record = receipt["records"][index]
        if (row["record_index"], row["record_ref"], row["observed_on"].isoformat()) != (
            index, record["record_ref"], record["observed_on"]
        ):
            raise DesignConflict("Structured collection archive order differs")
        values = {}
        for field, indicator in indicators.items():
            if row[field] is None:
                continue
            # 原JSON的数值表示参与摘要；只借它保留int/float表示，数值本身一律取实际类型列。
            original = record["measurements"][field]["value"]
            if row[field] != Decimal(str(original)):
                raise DesignConflict("Structured archive numeric value differs")
            values[field] = {"value": original, "unit": indicator["unit"]}
        records.append({**deepcopy(record), "measurements": values})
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


def _source_contract(binding: dict) -> dict | None:
    """读写共用同一份准确映射和归档版本指纹，不含观测值或业务身份。"""
    selected = _source_item(binding)
    if selected is None:
        return None
    item, mapping = selected
    return {"item": item, "mapping": mapping,
            "contract_sha256": identity_sha256({"item": item, "profile": archive_profile(item["profile_code"])})}


def prepare_source_archive(connection, acquisition: dict, raw: dict) -> dict | None:
    """在新快照插入前准确判断归档合同，旧无来源身份路径保持不适用。"""
    if acquisition["study_id"] is None:
        return None
    context = _study_context(connection, acquisition["study_id"])
    business = archive_business_context(context, required=False)
    if business is None:
        return None
    contract = _source_contract(raw["binding"])
    return {"business": business, **contract} if contract else None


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
            recorded_at=datetime.fromisoformat(raw["acquired_at"]), **{field: Decimal(str(value))}))
    connection.execute(insert(table), payloads)


def _source_from_rows(row: dict, archived: list, fields: set[str], field_code: str) -> dict:
    """用实际数值列重建源快照，任何缺行或漂移都不能回退JSON。"""
    raw = deepcopy(row["snapshot_json"])
    static = raw["format"] == "static_source_snapshot_v2"
    expected = 1 if static else len(raw["observations"]["rows"])
    if len(archived) != expected:
        raise DesignConflict("Structured source archive members differ from the snapshot")
    for index, record in enumerate(archived):
        if record["record_index"] != index or {field for field in fields if record[field] is not None} != {field_code}:
            raise DesignConflict("Structured source archive value members differ")
        if record["archive_contract_sha256"] != row["archive_contract_sha256"]:
            raise DesignConflict("Structured source archive row contract differs")
        value = record[field_code]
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
    reuse = source_reuse_enabled()
    result, groups, contracts = {}, {}, {}
    for raw in rows:
        row = dict(raw)
        if identity_sha256(row["snapshot_json"]) != row["snapshot_sha256"]:
            raise DesignConflict("Persisted source snapshot checksum differs")
        if row.get("archive_contract_sha256") is None:
            result[row["snapshot_id"]] = row["snapshot_json"]
            continue
        binding = row["snapshot_json"]["binding"]
        key = identity_sha256(binding) if reuse else None
        if not reuse or key not in contracts:
            contracts[key] = _source_contract(binding)
        contract = contracts[key]
        if contract is None:
            raise DesignConflict("Structured source archive mapping is unavailable")
        if contract["contract_sha256"] != row["archive_contract_sha256"]:
            raise DesignConflict("Structured source archive contract changed")
        groups.setdefault(contract["item"]["profile_code"], []).append((row, contract["mapping"]["field_code"]))
    for code, members in groups.items():
        table = TABLES[code]
        fields = {column["code"] for column in archive_profile(code)["columns"]}
        c = table.c
        query = select(c.snapshot_id, c.record_index, c.archive_contract_sha256, *(c[k] for k in sorted(fields)))
        stored = connection.execute(query.where(c.snapshot_id.in_(
            [row["snapshot_id"] for row, _ in members])).order_by(c.snapshot_id, c.record_index)).mappings()
        indexed = {}
        for record in stored:
            indexed.setdefault(record["snapshot_id"], []).append(record)
        for row, field_code in members:
            result[row["snapshot_id"]] = _source_from_rows(row, indexed.get(row["snapshot_id"], []), fields, field_code)
    return result


def read_source_archive(connection, row: dict) -> dict:
    """单快照与批量取源共用相同重建规则。"""
    return read_source_archives(connection, [row])[row["snapshot_id"]]
