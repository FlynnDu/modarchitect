# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 16:41
# @Author  : Codex
# @File    : wide_table.py
"""同一研究的发布与冻结共享清洗矩阵。原始采集、可变血缘及训练归属仍由原合同管理。"""

from datetime import date

from sqlalchemy import (
    ARRAY, Boolean, CheckConstraint, Column, Date, Enum, ForeignKey, ForeignKeyConstraint,
    Integer, JSON, MetaData, String, Table, Text, UniqueConstraint, Uuid, select, tuple_,
)
from sqlalchemy.dialects.postgresql import DOUBLE_PRECISION, insert

from ..contracts.identifiers import identity_sha256, new_uuid7
from .base import DesignConflict
from .schema import metadata
from .classifications import SCALE, TYPES

materials = Table(
    "wide_tables", metadata,
    Column("material_id", Uuid, primary_key=True),
    Column("study_id", ForeignKey("research_studies.study_id"), nullable=False),
    Column("sha256", String(64), nullable=False),
    UniqueConstraint("study_id", "sha256", name="uq_wide_content"),
    UniqueConstraint("study_id", "material_id", name="uq_wide_study"),
    CheckConstraint("sha256 ~ '^[a-f0-9]{64}$'", name="ck_wide_sha"),
    schema="dataset",
)


evidence = Table(
    "wide_evidence", metadata,
    Column("material_id", ForeignKey(materials.c.material_id), primary_key=True),
    Column("sha256", String(64), primary_key=True),
    Column("document", JSON, nullable=False),
    schema="dataset",
)


def material_link():
    """引用不能跨研究，包括有权限同时查看两个研究的情形。"""
    return (Column("material_id", Uuid), Column("evidence_sha256", String(64)),
            ForeignKeyConstraint(["material_id", "evidence_sha256"], [evidence.c.material_id, evidence.c.sha256]),
            CheckConstraint("evidence_sha256 IS NULL OR (material_id IS NOT NULL AND content_json IS NULL)"),
            ForeignKeyConstraint(["study_id", "material_id"],
                                 [materials.c.study_id, materials.c.material_id]),
            CheckConstraint("material_id IS NULL OR study_id IS NOT NULL"))


def _key():
    return (Column("material_id", ForeignKey(materials.c.material_id), primary_key=True),
            Column("independent", Boolean, primary_key=True),
            Column("position", Integer, primary_key=True),
            CheckConstraint("position >= 0"))


def matrix_tables(*, legacy=False):
    """0056 迁移沿用原矩阵合同，当前存储按共享分类号读写。"""
    meta = MetaData() if legacy else metadata
    point = "'point'" if legacy else SCALE.codes["point"]
    columns = Table(
        "wide_columns", meta, *_key(),
        Column("code", String(96), nullable=False),
        Column("name", Text, nullable=False),
        Column("unit", Text, nullable=False),
        Column("value_kind", Enum(*TYPES["value_kind"].codes, name="value_kind", schema="dataset"), nullable=False)
        if legacy else TYPES["value_kind"].column("value_kind"),
        UniqueConstraint("material_id", "independent", "code", name="uq_wide_code"),
        schema="dataset",
    )
    samples = Table(
        "wide_rows", meta, *_key(),
        Column("business_date", Date, nullable=False),
        Column("field_ref", Text, nullable=False),
        Column("season_ref", Text, nullable=False),
        Column("crop_code", String(96), nullable=False),
        Column("kind", Enum("point", "plant", "quadrat", name="sample_kind", schema="dataset"))
        if legacy else SCALE.column("kind", nullable=True),
        Column("point_ref", Text),
        Column("sample_ref", Text),
        Column("variety_no", Text),
        Column("readings", ARRAY(DOUBLE_PRECISION), nullable=False),
        CheckConstraint("num_nonnulls(kind, point_ref, sample_ref, variety_no) IN (0,4) AND "
                        f"(kind <> {point} OR point_ref=sample_ref)", name="ck_wide_sample"),
        CheckConstraint("array_ndims(readings)=1 AND cardinality(readings) BETWEEN 1 AND 256 " +
                        ("AND array_position(readings,NULL) IS NULL " if legacy else "") + "AND '-Infinity' < ALL(readings) "
                        "AND 'Infinity' > ALL(readings)", name="ck_wide_finite"),
        schema="dataset",
    )
    if not legacy:
        samples.append_constraint(CheckConstraint(f"kind IN {tuple(SCALE.codes[k] for k in ('point','plant','quadrat'))}",
                                                  name="ck_wide_kind"))
    return columns, samples


columns, samples = matrix_tables()
_SAMPLE = ("kind", "point_ref", "sample_ref", "variety_no")


def _parts(content):
    """只复制被拆装的层，保留原始证据与训练合同。"""
    result = dict(content)
    if "independent_test" in result:
        result["independent_test"] = dict(result["independent_test"])
    parts = {}
    for flag, part in ((False, result), (True, result.get("independent_test", {}))):
        if "observations" in part:
            parts[flag] = part["observations"] = dict(part["observations"])
    return result, parts


def store_matrix(connection, study_id, content, *, tables=(columns, samples)):
    """按研究及两组矩阵的规范内容去重。只有首次发布需要写入样本行。"""
    columns, samples = tables
    if not study_id or not content or "observations" not in content:
        return None, content
    result, parts = _parts(content)
    matrices = [(flag, part.pop("columns"), part.pop("rows")) for flag, part in parts.items()]
    digest = identity_sha256(matrices)
    key = dict(study_id=study_id, sha256=digest)
    identity = connection.scalar(insert(materials).values(material_id=new_uuid7(), **key)
                                 .on_conflict_do_nothing(constraint="uq_wide_content").returning(materials.c.material_id))
    if identity is None:
        return connection.execute(select(materials.c.material_id).filter_by(**key)).scalar_one(), result
    for flag, fields, rows in matrices:
        base = dict(material_id=identity, independent=flag)
        codes = [field["code"] for field in fields]
        expected = set(codes)
        if not codes or not rows or any(row["values"].keys() != expected for row in rows):
            raise DesignConflict("Wide table rows differ from their columns")
        connection.execute(columns.insert(), [dict(base, position=i, **field) for i, field in enumerate(fields)])
        connection.execute(samples.insert(), [
            dict(base, position=i, **row["object"], business_date=date.fromisoformat(row["business_date"]),
                 **{key: (row.get("sample") or {}).get(key) for key in _SAMPLE},
                 readings=[row["values"][code] for code in codes]) for i, row in enumerate(rows)
        ])
    return identity, result


def persist_content(connection, study_id, content):
    """矩阵和完整证据独立寻址，发布、冻结仅引用相同研究的不可变版本。"""
    material, document = store_matrix(connection, study_id, content)
    if material is None:
        return dict(material_id=None, evidence_sha256=None, content_json=document)
    digest = identity_sha256(content)
    connection.execute(insert(evidence).values(
        material_id=material, sha256=digest, document=document).on_conflict_do_nothing())
    return dict(material_id=material, evidence_sha256=digest, content_json=None)


def restore_matrices(connection, records, *, tables=(columns, samples)):
    """按批回读完整数据集，不让列表或摘要接口装载数值。"""
    columns, samples = tables
    result = [dict(row) for row in records]
    grouped = {}
    keys = {(row["material_id"], row["evidence_sha256"]) for row in result if row.get("evidence_sha256")}
    if keys:
        query = select(evidence).where(tuple_(evidence.c.material_id, evidence.c.sha256).in_(keys))
        documents = {(mid, digest): doc for mid, digest, doc in connection.execute(query)}
        if documents.keys() != keys:
            raise DesignConflict("Wide table evidence missing")
    for row in result:
        if row.get("evidence_sha256"):
            row["content_json"] = documents[row["material_id"], row["evidence_sha256"]]
        identity = row.get("material_id")
        if identity:
            row["content_json"], parts = _parts(row["content_json"])
            for flag, part in parts.items():
                target = grouped.setdefault((identity, flag), {"columns": [], "rows": []})
                part.update(target)
    if not grouped:
        return result
    identities = {key[0] for key in grouped}
    for table in (columns, samples):
        query = select(table).where(table.c.material_id.in_(identities)).order_by(*table.primary_key)
        for record in connection.execute(query).mappings():
            item = dict(record)
            part = grouped.get((item.pop("material_id"), item.pop("independent")))
            key = "columns" if table is columns else "rows"
            if part is None or item.pop("position") != len(part[key]):
                raise DesignConflict("Wide table partition or order differs")
            if table is samples:
                sample = {k: item.pop(k) for k in _SAMPLE}
                readings = item.pop("readings")
                if len(readings) != len(part["columns"]):
                    raise DesignConflict("Wide table width differs")
                day = item.pop("business_date")
                item = dict(object=item, business_date=day.isoformat(),
                            values={col["code"]: value for col, value in zip(part["columns"], readings)})
                if sample["kind"] is not None:
                    item["sample"] = sample
            part[key].append(item)
    for row in result:
        if row.get("evidence_sha256") and identity_sha256(row["content_json"]) != row["evidence_sha256"]:
            raise DesignConflict("Wide table evidence checksum differs")
    return result
