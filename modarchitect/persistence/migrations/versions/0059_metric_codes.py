# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 18:23
# @Author  : Codex
# @File    : 0059_metric_codes.py
"""按已登记变量、单位和准确发行签名约束采集目录。"""

from importlib import import_module

from alembic import op
import sqlalchemy as sa

from modarchitect.collection_archives import ARCHIVE_VERSIONS, archive_manifest
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.platform_codes import ITEM_REVISIONS, Space, platform_code
from modarchitect.persistence.platform_codes import CatalogNumber, UNIT_NUMBER
from modarchitect.system_inputs import input_catalog


revision = "0059_metric_codes"
down_revision = "0058_collection_codes"
branch_labels = None
depends_on = None

catalog = import_module("modarchitect.persistence.migrations.versions.0058_collection_codes")
METRICS = "third_party_metrics"
SNAPSHOTS = "third_party_snapshots"
METRIC_LINK = "third_party_snapshots_metric_code_collection_kind_unit_cod_fkey"
COLUMNS = ["metric_code", "collection_kind", "unit_code"]
REGISTRY = "research_collection_archive_registrations"


def _metric_contracts():
    """沿用系统输入的来源分类、变量和科学单位，不能任意组合合法编号。"""
    return sorted({
        (platform_code(Space.VARIABLE, row["variable"]["code"]),
         row["subcategory"].removeprefix("third_party_"),
         platform_code(Space.UNIT, row["variable"]["unit"]))
        for row in input_catalog()["items"] if row["category"] == "third_party"
    })


def _migrate(forward):
    """目录可独立安装。版本校验始终生效，已有第三方快照保留三列外键。"""
    name = f"ck_{REGISTRY}_version"
    op.drop_constraint(name, REGISTRY, type_="check")
    releases = [(ITEM_REVISIONS[v], identity_sha256(archive_manifest(v))) for v in ARCHIVE_VERSIONS]
    valid = (f"(version,manifest_sha256) IN {tuple(releases)}" if forward
             else f"version IN {tuple(ITEM_REVISIONS.values())}")
    op.create_check_constraint(name, REGISTRY, valid)
    schema = catalog.SCHEMA
    if not op.get_bind().scalar(sa.text("SELECT to_regnamespace('collection_catalog')")):
        return
    units = catalog._keys(UNIT_NUMBER)
    op.drop_constraint("ck_platform_unit", catalog.FIELDS, type_="check", schema=schema)
    with catalog.catalog_view("integer" if forward else "text"):
        catalog._convert(f"{schema}.{catalog.FIELDS}", {"unit_code": UNIT_NUMBER}, forward,
                         "collection_catalog.entity_ref")
    allowed = tuple(units.values() if forward else units)
    op.create_check_constraint("ck_platform_unit", catalog.FIELDS, f"unit_code IN {allowed}", schema=schema)
    op.drop_constraint(METRIC_LINK, SNAPSHOTS, type_="foreignkey", schema=schema)
    if not forward:
        op.drop_constraint("ck_platform_metric", METRICS, type_="check", schema=schema)
    for table in (METRICS, SNAPSHOTS):
        catalog._convert(f"{schema}.{table}", {"metric_code": CatalogNumber(Space.VARIABLE),
                         "unit_code": UNIT_NUMBER}, forward, "collection_catalog.entity_ref")
    if forward:
        op.create_check_constraint("ck_platform_metric", METRICS,
                                   f"({','.join(COLUMNS)}) IN {tuple(_metric_contracts())}", schema=schema)
    op.create_foreign_key(METRIC_LINK, SNAPSHOTS, METRICS, COLUMNS, COLUMNS,
                          source_schema=schema, referent_schema=schema)


def upgrade():
    """启用数字单位、指标及准确签名。"""
    _migrate(True)


def downgrade():
    """恢复上一版目录的物理类型。"""
    _migrate(False)
