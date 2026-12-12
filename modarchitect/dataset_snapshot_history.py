# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 15:00
# @Author  : Codex
# @File    : dataset_snapshot_history.py
"""冻结快照的只读索引：按设计编号后过滤，统计只来自封存内容。"""

from .contracts.identifiers import identity_sha256
from .dataset_partitions import dataset_summary
from .persistence.base import DesignConflict
from .persistence.growth_pipeline_store import GrowthPipelineStore


def field_names(content: dict, *, independent: bool = False) -> list[str]:
    """地块名称来自封存成员，不用当前实施信息覆盖历史。"""
    partition = content.get("independent_test", {}) if independent else content
    members = partition.get("members", []) if independent else content.get("training_scope", {}).get("members", [])
    names = [(row.get("business_context") or {}).get("name", row["study_id"]) for row in members]
    if not independent and not names and content.get("business_context"):
        names = [content["business_context"]["name"]]
    return names


def snapshot_history(store, owner, design_id, *, version_id=None, study_id=None, records=None, summary=False) -> list[dict]:
    """两次批量受权查询，禁止按快照逐次读取版本和运行。"""
    snapshots, runs = records if records is not None else GrowthPipelineStore(store).records(owner, design_id, summary=summary)
    by_snapshot = {}
    for run in runs:
        by_snapshot.setdefault(run["dataset_snapshot_id"], []).append(run)
    result = []
    for index, row in enumerate(snapshots, 1):
        if (version_id and row["design_version_id"] != version_id) or (study_id and row["study_id"] != study_id):
            continue
        content = row["content_json"]
        if row.get("_summary_verified"):
            counts = content["dataset_summary"]
        else:
            if identity_sha256(content) != row["content_sha256"]:
                raise DesignConflict("Research dataset checksum differs")
            definition = content.get("training_scope", {}).get("definition", row["version_definition"]["research_plan"])
            counts = dataset_summary(content, definition)
        associated = by_snapshot.get(row["dataset_id"], [])
        latest = associated[-1] if associated else {}
        result.append({**counts, "dataset_snapshot_id": row["dataset_id"], "snapshot_code": "D%02d" % index,
            **({"exploration": content["training_scope"]["exploration"]} if content.get("training_scope", {}).get("exploration") else {}),
            "design_id": row["design_id"], "design_version_id": row["design_version_id"], "study_id": row["study_id"],
            "status": "frozen", "frozen_at": row["created_at"], "through_date": content.get("collection_through_date"),
            "content_sha256": row["content_sha256"],
            "validation_basis": content.get("training_scope", {}).get("validation_basis", "temporal_holdout_only"),
            "training_fields": field_names(content), "independent_fields": field_names(content, independent=True),
            "run_count": len(associated), "latest_run_id": latest.get("run_id"), "latest_run_status": latest.get("status")})
    return result
