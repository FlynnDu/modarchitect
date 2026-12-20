# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 18:22
# @Author  : Codex
# @File    : summary_store.py
"""保存经验证的冻结统计投影，原快照和成果的科学合同保持不变。"""

from copy import deepcopy

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String, Table, Uuid, select, text
from sqlalchemy.dialects.postgresql import insert

from ..contracts.identifiers import identity_sha256
from ..dataset_partitions import dataset_summary
from .base import DesignConflict, now
from .schema import metadata

SUMMARY_VERSION = 1
COUNTS = ("total_rows", "training_rows", "dev_validation_rows", "independent_test_rows", "unmatched_count")

dataset_summaries = Table(
    "research_dataset_summaries", metadata,
    Column("dataset_id", ForeignKey("dataset.research_dataset_snapshots.dataset_id"), primary_key=True),
    Column("source_sha256", String(64), nullable=False),
    Column("contract_version", Integer, nullable=False),
    *(Column(key, Integer, nullable=key in {"training_rows", "dev_validation_rows"}) for key in COUNTS),
    Column("summary_json", JSON, nullable=False),
    Column("summary_sha256", String(64), nullable=False),
    Column("generated_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("source_sha256 ~ '^[a-f0-9]{64}$' AND summary_sha256 ~ '^[a-f0-9]{64}$'", name="ck_dataset_summary_sha"),
    CheckConstraint("contract_version = 1", name="ck_dataset_summary_version"),
    *(CheckConstraint("%s >= 0" % key, name="ck_dataset_summary_" + key) for key in COUNTS),
    schema="dataset",
)

run_summaries = Table(
    "research_run_summaries", metadata,
    Column("run_id", ForeignKey("research_runs.run_id"), primary_key=True),
    Column("attempt_id", Uuid),
    Column("source_sha256", String(64), nullable=False),
    Column("contract_version", Integer, nullable=False),
    Column("summary_json", JSON, nullable=False),
    Column("summary_sha256", String(64), nullable=False),
    Column("generated_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("source_sha256 ~ '^[a-f0-9]{64}$' AND summary_sha256 ~ '^[a-f0-9]{64}$'", name="ck_run_summary_sha"),
    CheckConstraint("contract_version = 1", name="ck_run_summary_version"),
)


def dataset_projection(content: dict, definition: dict) -> dict:
    """复用原统计规则，仅保留历史显示及成员核权必需的封存上下文。"""
    keys = ("format", "study_id", "source_snapshot_ids", "training_scope", "business_context",
            "collection_through_date", "prediction_input", "independent_validation")
    result = {key: deepcopy(content[key]) for key in keys if key in content}
    if "independent_test" in content:
        result["independent_test"] = {key: deepcopy(content["independent_test"][key])
                                      for key in ("members", "rows", "source_snapshot_ids") if key in content["independent_test"]}
    result["dataset_summary"] = deepcopy(dataset_summary(content, definition))
    return result


def result_projection(result: dict) -> dict:
    """沿用原指标和配对依据，逐行预测与残差仍由完整成果接口提供。"""
    projected = {"metrics": deepcopy(result.get("metrics", []))}
    projected["training_diagnostics"] = {code: {"holdout_metrics": deepcopy(value.get("holdout_metrics", []))}
                                         for code, value in result.get("training_diagnostics", {}).items()}
    if result.get("independent_validation") is not None:
        projected["independent_validation"] = {key: deepcopy(value) for key, value in result["independent_validation"].items()
                                               if key not in {"predictions", "residuals"}}
    return projected


def _save(connection, table: Table, identity: dict, source_sha256: str, payload: dict, **extra) -> None:
    """同事务追加准确摘要，已有身份只允许完全相同的派生结果。"""
    values = {**identity, "source_sha256": source_sha256, "contract_version": SUMMARY_VERSION,
              "summary_json": payload, "summary_sha256": identity_sha256(payload), "generated_at": now(), **extra}
    connection.execute(insert(table).values(**values).on_conflict_do_nothing(index_elements=list(identity)))
    row = connection.execute(select(table).where(*(table.c[key] == value for key, value in identity.items()))).mappings().one()
    if any(row[key] != value for key, value in values.items() if key != "generated_at"):
        raise DesignConflict("Persisted summary differs from its sealed source")


def save_dataset_summary(connection, row: dict, definition: dict) -> None:
    """原内容先验SHA；同一写入事务保存类型化统计与小型封存投影。"""
    if identity_sha256(row["content_json"]) != row["content_sha256"]:
        raise DesignConflict("Research dataset checksum differs")
    payload = dataset_projection(row["content_json"], definition)
    _save(connection, dataset_summaries, {"dataset_id": row["dataset_id"]}, row["content_sha256"], payload,
          **{key: payload["dataset_summary"][key] for key in COUNTS})


def save_run_summary(connection, row: dict) -> None:
    """仅为已经验收的成功成果追加投影，不改变运行状态或重试规则。"""
    if row["result_json"] is None:
        return
    if identity_sha256(row["result_json"]) != row["result_sha256"]:
        raise DesignConflict("Persisted run result checksum differs")
    _save(connection, run_summaries, {"run_id": row["run_id"]}, row["result_sha256"], result_projection(row["result_json"]),
          attempt_id=row["attempt_id"])


def verified_projection(row: dict, source_sha256: str, *, attempt_id=None, run=False) -> dict:
    """核验投影版本、自身摘要和来源身份；不声称本次重读了完整原内容。"""
    if (row["contract_version"] != SUMMARY_VERSION or row["source_sha256"] != source_sha256
            or identity_sha256(row["summary_json"]) != row["summary_sha256"]
            or (run and row["attempt_id"] != attempt_id)
            or (not run and any(row[key] != row["summary_json"]["dataset_summary"][key] for key in COUNTS))):
        raise DesignConflict("Persisted summary checksum or source differs")
    return deepcopy(row["summary_json"])


def verify_summary_runtime_role(engine) -> None:
    """摘要也必须由原低权角色追加和读取，不允许覆盖已验收统计。"""
    with engine.connect() as connection:
        safe = connection.scalar(text("""SELECT count(*)=2 AND bool_and(
          c.relrowsecurity AND c.relforcerowsecurity AND NOT pg_has_role(c.relowner,'MEMBER')
          AND has_table_privilege(current_user,c.oid,'SELECT') AND has_table_privilege(current_user,c.oid,'INSERT')
          AND NOT has_table_privilege(current_user,c.oid,'UPDATE,DELETE,TRUNCATE'))
          FROM pg_class c WHERE c.oid IN ('dataset.research_dataset_summaries'::regclass,'public.research_run_summaries'::regclass)"""))
    if not safe:
        raise RuntimeError("Research summary migration or runtime privileges are unsafe")
