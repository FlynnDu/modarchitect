# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 16:05
# @Author  : Codex
# @File    : schema.py
"""定义独立研究库首批方案及组件引用的持久化约束。"""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Index,
    JSON,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
    text,
)


from ..contracts.platform_codes import Space
from .component_catalog_v1 import catalog_tables
from .classifications import dictionary
from .platform_codes import code_column, code_table, input_table, item_table

metadata = MetaData()
platform_classifications = dictionary(metadata)
platform_codes = code_table(metadata)
platform_collection_versions = item_table(metadata)
platform_input_versions = input_table(metadata)

study_template_crops = Table(
    "study_template_crops",
    metadata,
    code_column("template_id", Space.TEMPLATE, primary_key=True),
    Column("template_sha256", String(64), primary_key=True),
    Column("crop_code", String(96), primary_key=True),
    CheckConstraint("template_sha256 ~ '^[a-f0-9]{64}$'", name="ck_study_template_crop_sha256"),
)

scopes = Table(
    "resource_scopes",
    metadata,
    Column("resource_scope_id", Uuid, primary_key=True),
    Column("company_source", String(128), nullable=False),
    Column("company_id", BigInteger, nullable=False),
    UniqueConstraint("company_source", "company_id", name="uq_scope_company"),
    CheckConstraint("company_id > 0", name="ck_scope_company"),
)

component_tables = catalog_tables(metadata, number_column=code_column)
components, component_ports, component_parameters = component_tables

study_template_methods = Table(
    "study_template_methods",
    metadata,
    code_column("template_id", Space.TEMPLATE, primary_key=True),
    Column("template_sha256", String(64), primary_key=True),
    code_column("method_code", Space.COMPONENT, primary_key=True),
    Column("method_revision", Integer, primary_key=True),
    CheckConstraint("template_sha256 ~ '^[a-f0-9]{64}$'", name="ck_study_template_method_sha256"),
    ForeignKeyConstraint(
        ["method_code", "method_revision"], [components.c.code, components.c.revision],
        name="fk_study_template_method_component",
    ),
)

designs = Table(
    "research_designs",
    metadata,
    Column("design_id", Uuid, primary_key=True),
    Column("resource_scope_id", ForeignKey(scopes.c.resource_scope_id), nullable=False),
    Column("subject", String(256), nullable=False),
    Column("idempotency_key", String(128), nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    UniqueConstraint(
        "resource_scope_id", "subject", "idempotency_key", name="uq_design_request"
    ),
)

drafts = Table(
    "research_design_drafts",
    metadata,
    Column("design_id", ForeignKey(designs.c.design_id), primary_key=True),
    Column("draft_id", Uuid, nullable=False, server_default=text("gen_random_uuid()")),
    Column("revision", Integer, nullable=False),
    Column("configuration_json", JSON, nullable=False),
    Column("configuration_sha256", String(64), nullable=False),
    Column("initial_sha256", String(64), nullable=False),
    Column("version_name", String(128)),
    Column("initial_version_name", String(128)),
    Column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    CheckConstraint("revision >= 1", name="ck_draft_revision"),
    CheckConstraint("configuration_sha256 ~ '^[a-f0-9]{64}$'", name="ck_draft_sha256"),
    CheckConstraint(
        "initial_sha256 ~ '^[a-f0-9]{64}$'", name="ck_draft_initial_sha256"
    ),
    ForeignKeyConstraint(["draft_id", "design_id"], ["research_design_draft_sessions.draft_id", "research_design_draft_sessions.design_id"], name="fk_current_draft_session"),
    UniqueConstraint("draft_id", name="uq_current_draft_id"),
)

draft_versions = Table(
    "research_design_draft_versions",
    metadata,
    Column("design_id", ForeignKey(drafts.c.design_id), primary_key=True),
    Column("revision", Integer, primary_key=True),
    Column("version", String(29), nullable=False),
    Column("configuration_sha256", String(64), nullable=False),
    UniqueConstraint("design_id", "version", name="uq_research_draft_version"),
    CheckConstraint("revision >= 1", name="ck_research_draft_version_revision"),
    CheckConstraint(r"version ~ '^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$'", name="ck_research_draft_version_format"),
    CheckConstraint("configuration_sha256 ~ '^[a-f0-9]{64}$'", name="ck_research_draft_version_sha256"),
)

versions = Table(
    "research_design_versions",
    metadata,
    Column("design_version_id", Uuid, primary_key=True),
    Column("design_id", ForeignKey(designs.c.design_id), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("contract_json", JSON, nullable=False),
    Column("contract_sha256", String(64), nullable=False),
    Column("version_name", String(128), nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    UniqueConstraint("design_id", "revision", name="uq_design_revision"),
    UniqueConstraint("design_id", "version_name", name="uq_design_version_name"),
    CheckConstraint("btrim(version_name) <> ''", name="ck_design_version_name"),
    UniqueConstraint("design_version_id", "design_id", name="uq_version_design"),
    CheckConstraint("revision >= 1", name="ck_design_revision"),
    CheckConstraint("contract_sha256 ~ '^[a-f0-9]{64}$'", name="ck_design_sha256"),
)

draft_sessions = Table(
    "research_design_draft_sessions", metadata,
    Column("draft_id", Uuid, primary_key=True),
    Column("design_id", ForeignKey(designs.c.design_id), nullable=False),
    Column("base_version_id", Uuid),
    Column("published_version_id", Uuid),
    Column("request_key", String(128)),
    Column("opened_revision", Integer, nullable=False),
    Column("configuration_sha256", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("closed_at", DateTime(timezone=True)),
    UniqueConstraint("draft_id", "design_id", name="uq_draft_session_identity"),
    UniqueConstraint("design_id", "request_key", name="uq_draft_session_request"),
    ForeignKeyConstraint(["base_version_id", "design_id"], ["research_design_versions.design_version_id", "research_design_versions.design_id"], name="fk_draft_base_version"),
    ForeignKeyConstraint(["published_version_id", "design_id"], ["research_design_versions.design_version_id", "research_design_versions.design_id"], name="fk_draft_published_version"),
    CheckConstraint("opened_revision >= 1", name="ck_draft_session_revision"),
    CheckConstraint("configuration_sha256 ~ '^[a-f0-9]{64}$'", name="ck_draft_session_sha256"),
    CheckConstraint("(published_version_id IS NULL) = (closed_at IS NULL)", name="ck_draft_session_closed"),
)
Index("uq_active_design_draft", draft_sessions.c.design_id, unique=True,
      postgresql_where=draft_sessions.c.closed_at.is_(None))

bindings = Table(
    "research_design_components",
    metadata,
    Column("design_version_id", Uuid, primary_key=True),
    Column("node_code", String(96), primary_key=True),
    Column("definition_id", ForeignKey(components.c.definition_id), nullable=False),
    ForeignKeyConstraint(["design_version_id"], [versions.c.design_version_id]),
)

studies = Table(
    "research_studies",
    metadata,
    Column("study_id", Uuid, primary_key=True),
    Column("design_id", Uuid, nullable=False),
    Column("design_version_id", Uuid, nullable=False),
    Column("request_key", String(128)),
    Column("context_json", JSON, nullable=False),
    Column("workspace", String, Computed("context_json #>> '{application_origin,workspace}'", persisted=True)),
    Column("observation_start", Date, nullable=False),
    Column("observation_end", Date, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("study_id", "design_id", name="uq_study_design"),
    UniqueConstraint("study_id", "design_id", "design_version_id", name="uq_study_version"),
    UniqueConstraint("design_id", "request_key", name="uq_study_request"),
    ForeignKeyConstraint(["design_version_id", "design_id"],
                         ["research_design_versions.design_version_id", "research_design_versions.design_id"]),
    CheckConstraint("observation_end >= observation_start", name="ck_study_observation_dates"),
)
