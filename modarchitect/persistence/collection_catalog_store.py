# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 14:53
# @Author  : Codex
# @File    : collection_catalog_store.py
"""只读查询业务采集项和已登记的指标关系。"""

from collections.abc import Iterable

from sqlalchemy import RowMapping, bindparam, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError

from ..collection_archives import CollectionCatalogRows
from .platform_codes import CATALOG_TYPES


class CollectionCatalogUnavailable(RuntimeError):
    """采集项目录尚未初始化或应用角色没有读取权限。"""


_READ = text("""
    SELECT i.item_code, i.item_version, i.display_name, i.collection_kind, i.crop_code,
           i.form_code, i.form_version, i.state, i.validation_rules,
           b.catalog_key, b.source_kind, b.source_code, b.source_version, b.source_sha256,
           b.unit_kind, b.field_code, b.proposed_field_code, b.mapping_kind, b.binding_state,
           b.eligible_for_new_plan, b.field_label, b.observation_scales, b.read_only,
           b.unit_code, b.unit_label, b.validation_schema
    FROM collection_catalog.collection_item_versions i
    LEFT JOIN collection_catalog.collection_item_catalog_view b
        ON b.item_code = i.item_code AND b.item_version = i.item_version
        AND CASE WHEN :list_details THEN b.field_role IN (:observed, :derived)
                 ELSE b.catalog_key = ANY(CAST(:keys AS text[])) END
    ORDER BY i.item_code, i.item_version, b.catalog_key, b.field_code
""").bindparams(
    bindparam("observed", "observation", type_=CATALOG_TYPES["field_role"]),
    bindparam("derived", "derived", type_=CATALOG_TYPES["field_role"]),
).columns(**CATALOG_TYPES)


class CollectionCatalogStore:
    """通过同一条查询获得采集项及指标关系的一致快照。"""

    def __init__(self, engine: Engine) -> None:
        """复用应用已有数据库连接池。"""
        self.engine = engine

    def read(self, keys: Iterable[str] | None = None) -> list[RowMapping]:
        """列出指标字段，或仅读取指定指标键对应的归组关系。"""
        with self.engine.connect() as connection:
            try:
                installed = False
                installed_versions = []
                if connection.scalar(text("SELECT to_regclass('public.research_collection_archive_registrations')")) is not None:
                    installed_versions = list(connection.scalars(text("SELECT version FROM public.research_collection_archive_registrations")
                        .columns(version=CATALOG_TYPES["item_version"])))
                    installed = bool(installed_versions)
                return CollectionCatalogRows(connection.execute(
                    _READ, {"list_details": keys is None, "keys": list(keys or ())}
                ).mappings(), archive_installed=installed, installed_versions=installed_versions)
            except ProgrammingError as exc:
                if getattr(exc.orig, "sqlstate", None) in {"42P01", "3F000", "42501"}:
                    raise CollectionCatalogUnavailable("Collection catalog is unavailable") from exc
                raise
