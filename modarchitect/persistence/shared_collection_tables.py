# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:21
# @Author  : Codex
# @File    : shared_collection_tables.py
"""独立人员作业、唯一原始观测及研究采用；科学数值只保存在profile类型列。"""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from ..collection_archives import archive_manifest, shared_result_table
from .collection_numeric_columns import scientific_columns
from .schema import metadata
from .platform_codes import COLLECTION_TYPES
from .classifications import TYPES

SHARED_ARCHIVE_VERSION = "2026-12-03.1"


jobs = Table(
    "research_collection_jobs",
    metadata,
    Column("job_id", Uuid, primary_key=True),
    Column(
        "resource_scope_id",
        Uuid,
        ForeignKey("resource_scopes.resource_scope_id"),
        nullable=False,
    ),
    Column("subject", Text, nullable=False),
    Column("collector_ref", Text, nullable=False),
    Column("provider_name", Text, nullable=False),
    Column("company_id", BigInteger, nullable=False),
    Column("entity_id", BigInteger, nullable=False),
    Column("entity_info_id", BigInteger, nullable=False),
    Column("site_id", BigInteger, nullable=False),
    Column("crop_variety_no", Text, nullable=False),
    Column("bucket_sha256", String(64), nullable=False),
    Column("physical_sha256", String(64), nullable=False),
    Column("signature_json", JSONB, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    CheckConstraint("btrim(collector_ref) <> ''"),
    CheckConstraint("bucket_sha256 ~ '^[a-f0-9]{64}$'"),
    CheckConstraint("physical_sha256 ~ '^[a-f0-9]{64}$'", name="ck_shared_job_physical_digest"),
    CheckConstraint(
        "company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0",
        name="ck_shared_job_business_ids",
    ),
)
Index(
    "ix_collection_job_candidates",
    jobs.c.resource_scope_id,
    jobs.c.collector_ref,
    jobs.c.physical_sha256,
)
Index("ix_collection_job_site", jobs.c.resource_scope_id, jobs.c.site_id)
Index("ix_collection_job_entity_info", jobs.c.resource_scope_id, jobs.c.entity_info_id)
Index(
    "ix_collection_job_assignee_site",
    jobs.c.resource_scope_id,
    jobs.c.collector_ref,
    jobs.c.site_id,
)

members = Table(
    "research_collection_job_members",
    metadata,
    Column("member_id", Uuid, primary_key=True),
    Column("job_id", Uuid, ForeignKey(jobs.c.job_id), nullable=False),
    Column("study_id", Uuid, ForeignKey("research_studies.study_id"), nullable=False),
    Column("event_id", Uuid, unique=True),
    Column("rule_code", String(96), nullable=False),
    Column("start_date", Date, nullable=False),
    Column("end_date", Date, nullable=False),
    Column("rule_json", JSONB, nullable=False),
    ForeignKeyConstraint(
        ["study_id", "event_id"],
        [
            "research_collection_calendar.study_id",
            "research_collection_calendar.event_id",
        ],
    ),
    CheckConstraint("end_date >= start_date"),
    UniqueConstraint("member_id", "study_id"),
)
Index("ix_collection_job_members", members.c.job_id)

task_links = Table(
    "research_collection_job_tasks",
    metadata,
    Column("task_id", Uuid, primary_key=True),
    Column("member_id", Uuid, nullable=False, unique=True),
    Column("study_id", Uuid, nullable=False),
    ForeignKeyConstraint(
        ["member_id", "study_id"], [members.c.member_id, members.c.study_id]
    ),
    ForeignKeyConstraint(
        ["study_id", "task_id"],
        ["research_collection_tasks.study_id", "research_collection_tasks.task_id"],
    ),
)

captures = Table(
    "research_collection_captures",
    metadata,
    Column("capture_id", Uuid, primary_key=True),
    Column("job_id", Uuid, ForeignKey(jobs.c.job_id), nullable=False),
    Column("request_key", String(128), nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("manifest_json", JSONB, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    UniqueConstraint("job_id", "request_key"),
    CheckConstraint("request_sha256 ~ '^[a-f0-9]{64}$'"),
)

observations = Table(
    "research_shared_observations",
    metadata,
    Column("observation_id", Uuid, primary_key=True),
    Column("job_id", Uuid, ForeignKey(jobs.c.job_id), nullable=False),
    Column("record_ref", Text, nullable=False),
    Column("observed_on", Date, nullable=False),
    Column("header_json", JSONB, nullable=False),
    UniqueConstraint("job_id", "record_ref"),
)

field_refs = Table(
    "research_shared_observation_fields",
    metadata,
    Column(
        "observation_id",
        Uuid,
        ForeignKey(observations.c.observation_id),
        primary_key=True,
    ),
    Column("field_code", String(63), primary_key=True),
    Column("result_id", Uuid, nullable=False),
    Column("profile_code", COLLECTION_TYPES["profile_code"], nullable=False),
    Column("capture_id", Uuid, ForeignKey(captures.c.capture_id), nullable=False),
    Column("value_sha256", String(64), nullable=False),
    TYPES["observation_number"].column("number_kind"),
)

reuse_grants = Table(
    "research_collection_reuse_grants",
    metadata,
    Column("grant_id", Uuid, primary_key=True),
    Column(
        "target_job_id", Uuid, ForeignKey(jobs.c.job_id), nullable=False, unique=True
    ),
    Column("source_job_id", Uuid, ForeignKey(jobs.c.job_id), nullable=False),
    Column("request_key", String(128), nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("manifest_json", JSONB, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    CheckConstraint("target_job_id <> source_job_id", name="ck_reuse_different_jobs"),
    CheckConstraint(
        "request_sha256 ~ '^[a-f0-9]{64}$'", name="ck_reuse_request_digest"
    ),
)

adoptions = Table(
    "research_collection_adoptions",
    metadata,
    Column("task_id", Uuid, primary_key=True),
    Column("study_id", Uuid, nullable=False),
    Column("submission_id", Uuid, nullable=False, unique=True),
    Column("member_id", Uuid, nullable=False, unique=True),
    Column("request_sha256", String(64), nullable=False),
    Column("manifest_json", JSONB, nullable=False),
    Column("reuse_grant_id", Uuid, ForeignKey(reuse_grants.c.grant_id)),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    ForeignKeyConstraint(
        ["study_id", "task_id"],
        ["research_collection_tasks.study_id", "research_collection_tasks.task_id"],
    ),
    ForeignKeyConstraint(
        ["member_id", "study_id"], [members.c.member_id, members.c.study_id]
    ),
)

Index("ix_collection_adoptions_study_created", adoptions.c.study_id, adoptions.c.created_at)

specimens = Table(
    "research_collection_specimen_uses",
    metadata,
    Column(
        "resource_scope_id",
        Uuid,
        ForeignKey("resource_scopes.resource_scope_id"),
        primary_key=True,
    ),
    Column("specimen_sha256", String(64), primary_key=True),
    Column("job_id", Uuid, ForeignKey(jobs.c.job_id)),
    Column("task_id", Uuid, ForeignKey("research_collection_tasks.task_id")),
    CheckConstraint(
        "(job_id IS NULL) <> (task_id IS NULL)", name="ck_specimen_one_origin"
    ),
)


def result_tables():
    """27类当前人工profile共用旧科学列生成器；不修改任何历史67表。"""
    result = {}
    for profile in archive_manifest(SHARED_ARCHIVE_VERSION)["profiles"]:
        numeric, constraints = scientific_columns(
            profile, {"result_id", "observation_id", "capture_id"}
        )
        name = shared_result_table(profile["code"])
        if len(name) > 63:
            raise ValueError(
                "Shared profile relation exceeds PostgreSQL identifier limit"
            )
        result[profile["code"]] = Table(
            name,
            metadata,
            Column("result_id", Uuid, primary_key=True),
            *([Column("reading_no", Integer, primary_key=True, server_default="0")]
              if profile["code"] == "micro_environment" else []),
            Column(
                "observation_id",
                Uuid,
                ForeignKey(observations.c.observation_id),
                nullable=False,
            ),
            Column(
                "capture_id", Uuid, ForeignKey(captures.c.capture_id), nullable=False
            ),
            *numeric,
            *constraints,
        )
    return result


RESULT_TABLES = result_tables()
TABLES = (
    jobs,
    members,
    task_links,
    captures,
    observations,
    field_refs,
    reuse_grants,
    adoptions,
    specimens,
    *RESULT_TABLES.values(),
)
