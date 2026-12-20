# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:26
# @Author  : Codex
# @File    : register_collection_archives.py
"""显式核验新采集目录与真实归档结构，分开暂存登记和带证据的资格批准。"""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from sqlalchemy import CheckConstraint, Column, DateTime, MetaData, SmallInteger, String, Table, create_engine, inspect, insert, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import DOMAIN, JSONB

from ..collection_archives import archive_manifest, archive_profile, current_manual_routes
from ..collection_forms import freeze_form
from ..contracts.identifiers import identity_sha256
from .collection_catalog_store import _READ
from .qualify_collection import IDENTITY, LIFECYCLE, qualification_manifest
from .schema import metadata
from .platform_codes import CATALOG_TYPES, item_reference
from .classifications import Classification
from .vocabulary import REGISTRATION


registrations = Table(
    "research_collection_archive_registrations", metadata,
    Column("manifest_sha256", String(64), primary_key=True),
    Column("version", CATALOG_TYPES["item_version"], nullable=False),
    Column("schema_sha256", String(64), nullable=False),
    Column("state", REGISTRATION, nullable=False),
    Column("requirements_json", JSONB, nullable=False),
    Column("evidence_json", JSONB),
    Column("registered_at", DateTime(timezone=True), nullable=False),
    Column("approved_at", DateTime(timezone=True)),
    CheckConstraint("manifest_sha256 ~ '^[a-f0-9]{64}$' AND schema_sha256 ~ '^[a-f0-9]{64}$'"),
    CheckConstraint("(state='approved') = (evidence_json IS NOT NULL AND approved_at IS NOT NULL)"),
)


def archive_environment_fingerprint(connection) -> str:
    """将资格绑定实际集群标识、数据库OID与名称，无法读取时不猜测环境。"""
    system_id = connection.scalar(text("SELECT system_identifier::text FROM pg_control_system()"))
    database = connection.execute(text("SELECT oid::text AS database_oid,datname FROM pg_database WHERE datname=current_database()" )).mappings().one()
    if not system_id:
        raise ValueError("Collection archive database identity is unavailable")
    return identity_sha256({"system_identifier": system_id, **dict(database)})


def _require_engineering_database(connection) -> None:
    """工程临时资格只限本机受控test数据库，不能原样用于正式连接。"""
    # 使用驱动最终连接参数，避免无URL主机时被PGHOST环境变量改到远端。
    driver = connection.connection.driver_connection
    host = getattr(getattr(driver, "info", None), "host", connection.engine.url.host)
    local = host in {"localhost", "127.0.0.1", "::1"} or isinstance(host, str) and host.startswith("/")
    name = connection.scalar(text("SELECT current_database()"))
    if not local or re.fullmatch(r"modarchitect_[a-z0-9_]*test[a-z0-9_]*", name) is None:
        raise ValueError("Engineering archive qualification requires a local dedicated test database")


def refresh_staged_archive_schema(connection, *, text_digest: bool, legacy_headers=True) -> None:
    """仅迁移未审批且没有证据的待审指纹，已签证据保持原样。"""
    pending = (registrations.c.state == "staged") & registrations.c.approved_at.is_(None) & registrations.c.evidence_json.is_(None)
    if connection.scalar(select(registrations.c.manifest_sha256).where(pending).limit(1)):
        digest = archive_schema_fingerprint(connection, text_digest=text_digest, legacy_headers=legacy_headers)
        connection.execute(registrations.update().where(pending).values(schema_sha256=digest))


def archive_schema_fingerprint(connection, *, text_digest: bool = False, legacy_headers=False) -> str:
    """反射真实表列、约束、触发器与强制RLS，结构不完整时拒绝资格指纹。"""
    from .collection_archive_store import archive_source_indexes, archive_tables

    inspector = inspect(connection)
    source_indexes = archive_source_indexes(connection)
    result = []
    for table in sorted(archive_tables().values(), key=lambda value: value.name):
        reflected = {row["name"]: row for row in inspector.get_columns(table.name, schema="public")}
        if reflected.keys() != set(table.c.keys()) | ({"record_context", "reference_windows"} if legacy_headers else set()):
            raise ValueError("Collection archive physical columns differ: %s" % table.name)
        for column in table.c:
            actual = reflected[column.name]
            expected = String(64) if text_digest and column.name == "archive_contract_sha256" else column.type
            if actual["nullable"] != column.nullable or actual["type"]._type_affinity is not expected._type_affinity:
                raise ValueError("Collection archive physical column contract differs: %s / %s" % (table.name, column.name))
            if isinstance(column.type, Classification) and not isinstance(actual["type"], SmallInteger):
                raise ValueError("Collection archive classification type differs: %s / %s" % (table.name, column.name))
            if any(getattr(actual["type"], attribute, None) != getattr(expected, attribute, None)
                   for attribute in ("length", "timezone", "precision", "scale")):
                raise ValueError("Collection archive physical column length differs: %s / %s" % (table.name, column.name))
        relation = connection.execute(text("SELECT c.relrowsecurity,c.relforcerowsecurity,pg_get_userbyid(c.relowner) AS owner,c.relacl::text AS privileges FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=:name"),
            {"name": table.name}).mappings().one()
        if not relation["relrowsecurity"] or not relation["relforcerowsecurity"]:
            raise ValueError("Collection archive requires forced row security: %s" % table.name)
        constraints = [dict(row) for row in connection.execute(text("SELECT x.contype,pg_get_constraintdef(x.oid) AS definition "
            "FROM pg_constraint x JOIN pg_class c ON c.oid=x.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='public' AND c.relname=:name ORDER BY x.contype,pg_get_constraintdef(x.oid)"), {"name": table.name}).mappings()]
        policies = [dict(row) for row in connection.execute(text("SELECT polname,polcmd,polpermissive,polroles::text AS roles,"
            "pg_get_expr(polqual,polrelid) AS using_expression,pg_get_expr(polwithcheck,polrelid) AS check_expression "
            "FROM pg_policy WHERE polrelid=to_regclass(:relation) ORDER BY polname"), {"relation": "public." + table.name}).mappings()]
        triggers = [dict(row) for row in connection.execute(text("SELECT t.tgname,t.tgenabled,pg_get_triggerdef(t.oid) AS definition,"
            "pg_get_functiondef(p.oid) AS function_definition,p.provolatile,p.prosecdef,p.proleakproof,p.proconfig,"
            "pg_get_userbyid(p.proowner) AS function_owner,p.proacl::text AS function_privileges "
            "FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid "
            "WHERE t.tgrelid=to_regclass(:relation) AND NOT t.tgisinternal ORDER BY t.tgname"),
            {"relation": "public." + table.name}).mappings()]
        checks = sum(isinstance(rule, CheckConstraint) for parent in (table, *table.c) for rule in parent.constraints)
        if (not policies or not any(row["contype"] == "p" for row in constraints)
                or sum(row["contype"] == "c" for row in constraints) != checks
                or sum(row["contype"] == "f" for row in constraints) != len(table.foreign_key_constraints)
                or not {"immutable_research", "validate_archive"} <= {row["tgname"] for row in triggers}
                or any(row["tgenabled"] != "O" for row in triggers)):
            raise ValueError("Collection archive physical safety contract is incomplete: %s" % table.name)
        columns = [dict(row) for row in connection.execute(text("SELECT a.attname,format_type(a.atttypid,a.atttypmod) AS data_type,"
            "a.attnotnull,pg_get_expr(d.adbin,d.adrelid) AS default_expression FROM pg_attribute a "
            "LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum "
            "WHERE a.attrelid=to_regclass(:relation) AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum"),
            {"relation": "public." + table.name}).mappings()]
        result.append({"table": table.name, "relation": dict(relation), "columns": columns, "constraints": constraints,
                       "source_indexes": source_indexes[table.name], "policies": policies, "triggers": triggers})
    return identity_sha256(result)


def _qualified_parent(item: dict, mapping: dict, parents: dict, formal: dict) -> tuple[dict, dict]:
    """人工与自动来源共用准确父合同核验，不以批准状态代替指纹比较。"""
    parent_id = (item["parent_item_code"], item["parent_item_version"], mapping["catalog_key"], mapping["field_code"], mapping["unit_kind"])
    candidates = parents.get(parent_id, [])
    if len(candidates) != 1:
        raise ValueError("Collection archive parent mapping is missing or ambiguous")
    [parent] = candidates
    contract = {key: value for key, value in parent.items() if key not in LIFECYCLE}
    expected = formal.get(parent_id)
    if (expected is None or not parent["eligible_for_new_plan"]
            or identity_sha256(contract) != mapping["parent_contract_sha256"]
            or expected["contract_sha256"] != mapping["parent_contract_sha256"]):
        raise ValueError("Collection archive parent qualification differs: %s" % mapping["catalog_key"])
    if any(parent[key] != mapping[key] for key in ("source_kind", "source_code", "source_version", "source_sha256", "mapping_kind")):
        raise ValueError("Collection archive exact source differs")
    if (parent["form_code"], parent["form_version"]) != (item["form_code"], item["form_version"]):
        raise ValueError("Collection archive exact form differs")
    return parent, expected


def _registration_entries(rows: list[dict], *, version: str | None = None, legacy: bool = False) -> list[dict]:
    """核对每个准确父映射及科学闭包，生成新项与受管路由合同。"""
    manifest = archive_manifest(version) if version is not None else archive_manifest()
    formal = {tuple(row[key] for key in IDENTITY): row for row in qualification_manifest()["mappings"]}
    parents = {}
    for row in rows:
        parents.setdefault(tuple(row[key] for key in IDENTITY), []).append(row)
    for item in manifest["automatic_items"]:
        for mapping in item["mappings"]:
            _qualified_parent(item, mapping, parents, formal)
    result = []
    for item in manifest["items"]:
        profile = archive_profile(item["profile_code"])
        pair = item["item_code"], item["item_version"]
        relation = "public." + current_manual_routes().get(pair, profile["storage_table"])
        selected = {row["field_code"] for row in item["mappings"]}
        for mapping in item["mappings"]:
            parent, expected = _qualified_parent(item, mapping, parents, formal)
            frozen = freeze_form(item["form_code"], item["form_version"], mapping["unit_kind"], [parent], parent["validation_rules"])
            if frozen["sha256"] != expected["form_sha256"]:
                raise ValueError("Collection archive parent scientific form differs")
            parent_final = {row["field_code"] for row in rows if row["item_code"] == item["parent_item_code"]
                            and row["item_version"] == item["parent_item_version"] and row["eligible_for_new_plan"]
                            and row["unit_kind"] == mapping["unit_kind"]}
            if (set(frozen["fields"]) & parent_final) - selected:
                raise ValueError("Collection archive classification separates a scientific dependency")
            column = next((row for row in profile["columns"] if row["code"] == mapping["field_code"]), None)
            if column is None or column["unit"] != parent["unit_code"]:
                raise ValueError("Collection archive physical field unit differs")
            child = {**parent, **{key: item[key] for key in ("item_code", "item_version", "display_name", "crop_code", "form_code", "form_version")},
                     "state": "draft", "binding_state": "source_matched", "eligible_for_new_plan": False}
            routing = {"item": item, "profile": profile, "mapping": mapping, "form_sha256": frozen["sha256"],
                       "storage_relation": "public." + profile["storage_table"] if legacy else relation,
                       "storage_column": mapping["field_code"]}
            requirement = {**{key: child[key] for key in IDENTITY}, "contract_sha256": identity_sha256(routing)}
            result.append({"item": item, "relation": relation, "profile": profile, "parent": parent, "child": child, "requirement": requirement})
    if len(result) != 349:
        raise ValueError("Collection archive reviewed mapping membership changed")
    return result


def _validate_evidence(evidence: dict, manifest_sha: str, schema_sha: str, environment_sha: str, requirements: list[dict]) -> None:
    """每个准确映射必须提供真实验收制品指纹，不以数量或父批准状态替代。"""
    if evidence.get("kind") not in {"engineering_acceptance", "production_acceptance"}:
        raise ValueError("Collection archive qualification evidence kind is invalid")
    if (evidence.get("manifest_sha256") != manifest_sha or evidence.get("schema_sha256") != schema_sha
            or evidence.get("environment_sha256") != environment_sha):
        raise ValueError("Collection archive qualification evidence does not match current contracts")
    actual = evidence.get("mappings")
    if not isinstance(actual, list) or len(actual) != len(requirements):
        raise ValueError("Collection archive qualification evidence is incomplete")
    approved = {}
    for entry in actual:
        if (entry.get("status") != "passed" or not isinstance(entry.get("evidence_sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", entry["evidence_sha256"])):
            raise ValueError("Collection archive mapping has no successful exact evidence")
        identity = tuple(entry.get(key) for key in IDENTITY)
        if identity in approved:
            raise ValueError("Collection archive qualification repeats an exact mapping")
        approved[identity] = {key: entry.get(key) for key in (*IDENTITY, "contract_sha256")}
    if any(approved.get(tuple(row[key] for key in IDENTITY)) != row for row in requirements):
        raise ValueError("Collection archive qualification exact mapping differs")


def register_collection_archives(engine, *, qualification_evidence: dict | None = None, version: str | None = None) -> dict:
    """在专用迁移事务中暂存新目录；只有完整准确证据才发布，任何漂移整批拒绝。"""
    manifest = archive_manifest(version) if version is not None else archive_manifest()
    manifest_sha = identity_sha256(manifest)
    with engine.begin() as connection:
        connection.execute(text("SET LOCAL lock_timeout='5s'"))
        connection.execute(text("LOCK TABLE collection_catalog.collection_item_versions, "
            "collection_catalog.collection_item_fields,collection_catalog.collection_item_indicators, "
            "public.research_collection_archive_registrations IN SHARE ROW EXCLUSIVE MODE"))
        rows = [dict(row) for row in connection.execute(_READ, {"list_details": True, "keys": []}).mappings()]
        entries = _registration_entries(rows, version=version)
        requirements = [entry["requirement"] for entry in entries]
        existing = connection.execute(select(registrations).where(registrations.c.manifest_sha256 == manifest_sha)).mappings().one_or_none()
        if existing is not None and existing["requirements_json"] != requirements:
            # 老登记只能核对原证据。旧签名不用于新批准，也不决定当前写入路由。
            if qualification_evidence is not None and existing["state"] != "approved":
                raise ValueError("Legacy staged registration requires a new qualification")
            entries = _registration_entries(rows, version=version, legacy=True)
            requirements = [entry["requirement"] for entry in entries]
        schema_sha = archive_schema_fingerprint(connection)
        environment_sha = archive_environment_fingerprint(connection)
        if qualification_evidence is not None:
            if qualification_evidence.get("kind") == "engineering_acceptance":
                _require_engineering_database(connection)
            _validate_evidence(qualification_evidence, manifest_sha, schema_sha, environment_sha, requirements)
        if existing is not None and (existing["schema_sha256"] != schema_sha or existing["requirements_json"] != requirements):
            raise ValueError("Collection archive registration contract changed")
        if existing is not None and existing["state"] == "approved" and qualification_evidence is not None and existing["evidence_json"] != qualification_evidence:
            raise ValueError("Collection archive approved evidence cannot be replaced")
        catalog_meta = MetaData(schema="collection_catalog")
        items = Table("collection_item_versions", catalog_meta, autoload_with=connection)
        # PostgreSQL jsonb域的反射类型没有JSON适配器；显式保留底层JSONB绑定，约束仍由数据库域执行。
        fields = Table("collection_item_fields", catalog_meta, Column("validation_schema", JSONB), autoload_with=connection)
        mappings = Table("collection_item_indicators", catalog_meta, autoload_with=connection)
        # 适配器绑定使用域的底层类型；数据库中的原始域约束不变，也不屏蔽驱动警告。
        for table in (items, fields, mappings):
            for column in table.c:
                if column.name in CATALOG_TYPES:
                    column.type = CATALOG_TYPES[column.name]
                while isinstance(column.type, DOMAIN):
                    column.type = column.type.data_type
        current = {tuple(row[key] for key in IDENTITY): row for row in rows}
        child_refs = {(entry["item"]["item_code"], entry["item"]["item_version"]) for entry in entries}
        expected_identities = {tuple(entry["child"][key] for key in IDENTITY) for entry in entries}
        actual_identities = [tuple(row[key] for key in IDENTITY) for row in rows
                             if (row["item_code"], row["item_version"]) in child_refs and row["catalog_key"] is not None]
        if len(actual_identities) != len(set(actual_identities)) or set(actual_identities) - expected_identities:
            raise ValueError("Collection archive registered mapping membership changed")
        inserted_items, inserted_mappings = set(), 0
        for entry in entries:
            item, profile, parent, child = (entry[key] for key in ("item", "profile", "parent", "child"))
            identity = tuple(child[key] for key in IDENTITY)
            found = current.get(identity)
            if found is not None:
                if {key: value for key, value in found.items() if key not in LIFECYCLE} != {key: value for key, value in child.items() if key not in LIFECYCLE}:
                    raise ValueError("Collection archive registered mapping changed")
                if found["state"] == "retired":
                    raise ValueError("Revoked collection archive items cannot be registered again")
                stored_column = connection.execute(select(fields.c.storage_column).where(fields.c.item_code == child["item_code"],
                    fields.c.item_version == child["item_version"], fields.c.field_code == child["field_code"])).scalar_one()
                correct_relation = connection.scalar(text("SELECT storage_relation=to_regclass(:relation) FROM "
                    "collection_catalog.collection_item_versions WHERE item_code=:item_code AND item_version=:item_version"),
                    {"relation": entry["relation"], **item_reference(child)})
                if stored_column != child["field_code"] or not correct_relation:
                    raise ValueError("Collection archive registered storage routing changed")
                continue
            if existing is not None:
                raise ValueError("Collection archive registered item has missing mappings")
            pair = (item["item_code"], item["item_version"])
            if pair not in inserted_items:
                if connection.execute(select(items.c.item_code).where(items.c.item_code == pair[0], items.c.item_version == pair[1])).first():
                    if existing is not None:
                        raise ValueError("Collection archive registered item has missing mappings")
                else:
                    connection.execute(insert(items).values(**{key: item[key] for key in ("item_code", "item_version", "display_name", "crop_code", "form_code", "form_version")},
                        collection_kind="manual", storage_relation=entry["relation"], validation_rules=parent["validation_rules"], state="draft"))
                inserted_items.add(pair)
            if not connection.execute(select(fields.c.field_code).where(fields.c.item_code == pair[0], fields.c.item_version == pair[1], fields.c.field_code == child["field_code"])).first():
                connection.execute(insert(fields).values(item_code=pair[0], item_version=pair[1], field_code=child["field_code"],
                    storage_column=child["field_code"], field_role="derived" if child["read_only"] else "observation",
                    **{key: child[key] for key in ("field_label", "observation_scales", "read_only", "unit_code", "unit_label", "validation_schema")}))
            connection.execute(insert(mappings).values(**{key: child[key] for key in (
                "item_code", "item_version", "catalog_key", "source_kind", "source_code", "source_version", "source_sha256", "unit_kind", "field_code", "mapping_kind")},
                binding_state="source_matched", review_note="Reviewed archive mapping staged / " + entry["requirement"]["contract_sha256"]))
            inserted_mappings += 1
        actual_fields = {tuple(row) for row in connection.execute(select(fields.c.item_code, fields.c.item_version, fields.c.field_code).where(
            tuple_(fields.c.item_code, fields.c.item_version).in_(sorted(child_refs))))}
        expected_fields = {(entry["child"]["item_code"], entry["child"]["item_version"], entry["child"]["field_code"]) for entry in entries}
        if actual_fields != expected_fields:
            raise ValueError("Collection archive registered field membership changed")
        now = datetime.now(timezone.utc)
        if existing is None:
            connection.execute(insert(registrations).values(manifest_sha256=manifest_sha, version=manifest["version"], schema_sha256=schema_sha,
                state="staged", requirements_json=requirements, registered_at=now))
        approved = qualification_evidence is not None or existing is not None and existing["state"] == "approved"
        if qualification_evidence is not None:
            for entry in entries:
                child = entry["child"]
                connection.execute(update(mappings).where(*(mappings.c[key] == child[key] for key in IDENTITY)).values(
                    binding_state="approved", review_note="Exact archive qualification / " + identity_sha256(qualification_evidence)))
            for code, item_version in sorted({(entry["item"]["item_code"], entry["item"]["item_version"]) for entry in entries}):
                connection.execute(update(items).where(items.c.item_code == code, items.c.item_version == item_version, items.c.state == "draft").values(state="published", published_at=now))
            if existing is None or existing["state"] != "approved":
                connection.execute(update(registrations).where(registrations.c.manifest_sha256 == manifest_sha).values(
                    state="approved", evidence_json=deepcopy(qualification_evidence), approved_at=now))
    return {"version": manifest["version"], "manifest_sha256": manifest_sha, "schema_sha256": schema_sha,
            "environment_sha256": environment_sha,
            "state": "approved" if approved else "staged", "inserted_items": len(inserted_items), "inserted_mappings": inserted_mappings,
            "qualification_requirements": requirements}


def main() -> None:
    """仅专用连接的显式命令读取本地证据，不接受HTTP请求传来的批准。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--version", type=str, default=None)
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text(encoding="utf-8")) if args.evidence else None
    engine = create_engine(os.environ["MODARCHITECT_MIGRATION_DATABASE_URL"], hide_parameters=True)
    try:
        print(json.dumps(register_collection_archives(engine, qualification_evidence=evidence, version=args.version)))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
