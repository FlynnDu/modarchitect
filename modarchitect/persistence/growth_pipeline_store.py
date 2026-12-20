# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 22:18
# @Author  : Codex
# @File    : growth_pipeline_store.py
"""方案成长统计的只读受权索引，快照与运行序号在过滤前确定。"""

from sqlalchemy import select

from .dataset_store import datasets
from .wide_table import restore_matrices
from .schema import studies, versions
from .collection_tables import revisions, submissions
from .source_store import acquisitions
from .shared_collection_tables import adoptions
from ..runtime.store import runs, models
from .summary_store import dataset_summaries, run_summaries, verified_projection, dataset_projection, result_projection
from ..contracts.identifiers import identity_sha256
from .base import DesignConflict


def _projection_columns(table):
    """派生列显式命名，避免与原对象身份及时间字段混淆。"""
    return [column.label("projection_" + column.name) for column in table.c]


def _run_projection(connection, row):
    """运行状态取当前元数据，已完成指标取准确成果投影；旧记录只读回退。"""
    result = {key: value for key, value in row.items() if not key.startswith("projection_")}
    result["result_json"] = None
    if row["status"] == "succeeded" and row["result_sha256"] is not None:
        if row["projection_run_id"] is not None:
            projection = {column.name: row["projection_" + column.name] for column in run_summaries.c}
            result["result_json"] = verified_projection(projection, row["result_sha256"], attempt_id=row["attempt_id"], run=True)
        else:
            stored = connection.execute(select(runs.c.result_json).where(runs.c.run_id == row["run_id"])).scalar_one()
            if identity_sha256(stored) != row["result_sha256"]:
                raise DesignConflict("Persisted run result checksum differs")
            result["result_json"] = result_projection(stored)
    return result


class GrowthPipelineStore:
    """所有查询复用主体企业 RLS，禁止用管理员会话聚合。"""

    def __init__(self, store):
        """只注入权威授权事务。"""
        self.store = store

    def records(self, owner, design_id, *, summary=False):
        """完整受权设计内稳定排序，不受页面选择研究或版本重编号。"""
        with self.store.transaction(owner) as tx:
            columns = [column for column in datasets.c if not summary or column.name != "content_json"]
            columns.append(studies.c.design_version_id)
            query = select(*columns).join(studies, studies.c.study_id == datasets.c.study_id)
            if summary:
                query = query.add_columns(*_projection_columns(dataset_summaries)).outerjoin(dataset_summaries)
            else:
                query = query.add_columns(versions.c.contract_json.label("version_definition")).join(
                    versions, versions.c.design_version_id == studies.c.design_version_id)
            snapshots = tx.connection.execute(query.where(datasets.c.design_id == design_id,
                    select(runs.c.run_id).where(runs.c.dataset_snapshot_id == datasets.c.dataset_id,
                        runs.c.kind == "train").exists())
                .order_by(datasets.c.created_at, datasets.c.dataset_id)).mappings().all()
            query = select(*(column for column in runs.c if column.name not in {"input_json", "result_json"}), models.c.model_id).outerjoin(
                models, models.c.run_id == runs.c.run_id)
            training = tx.connection.execute(query.where(runs.c.design_id == design_id, runs.c.kind == "train")
                .order_by(runs.c.created_at, runs.c.run_id)).mappings().all()
            if not summary:
                snapshots = restore_matrices(tx.connection, snapshots)
            if summary:
                projected = []
                missing = [row["dataset_id"] for row in snapshots if row["projection_dataset_id"] is None]
                legacy = {}
                if missing:
                    legacy = {row["dataset_id"]: row for row in restore_matrices(tx.connection, tx.connection.execute(select(datasets,
                        versions.c.contract_json.label("version_definition")).join(studies, studies.c.study_id == datasets.c.study_id).join(
                        versions, versions.c.design_version_id == studies.c.design_version_id).where(datasets.c.dataset_id.in_(missing))).mappings())}
                for row in snapshots:
                    item = {key: value for key, value in row.items() if not key.startswith("projection_")}
                    if row["projection_dataset_id"] is None:
                        original = legacy[row["dataset_id"]]
                        if identity_sha256(original["content_json"]) != row["content_sha256"]:
                            raise DesignConflict("Research dataset checksum differs")
                        content = original["content_json"]
                        definition = content.get("training_scope", {}).get("definition", original["version_definition"]["research_plan"])
                        item["content_json"] = dataset_projection(content, definition)
                    else:
                        projection = {column.name: row["projection_" + column.name] for column in dataset_summaries.c}
                        item["content_json"] = verified_projection(projection, row["content_sha256"])
                    item["_summary_verified"] = True
                    projected.append(item)
                snapshots = projected
        return [dict(row) for row in snapshots if not (row["content_json"].get("independent_validation")
            or row["content_json"].get("prediction_input"))], [dict(row) for row in training]

    def run_summary(self, owner, run_id):
        """只读取当前主体可见的准确运行及已验收指标，不装配原始预测明细。"""
        with self.store.transaction(owner) as tx:
            row = tx.connection.execute(select(*(column for column in runs.c if column.name not in {"input_json", "result_json"}),
                *_projection_columns(run_summaries)).outerjoin(run_summaries).where(runs.c.run_id == run_id)).mappings().first()
            if row is None:
                raise LookupError("Research run was not found")
            return _run_projection(tx.connection, row)

    def has_newer_observations(self, owner, study_ids, frozen_at):
        """采集回执或成功来源后到时只提示，不修改历史行数。"""
        with self.store.transaction(owner) as tx:
            manual = tx.connection.scalar(select(submissions.c.submission_id).where(
                submissions.c.study_id.in_(study_ids), submissions.c.created_at > frozen_at).limit(1))
            automatic = tx.connection.scalar(select(acquisitions.c.acquisition_id).where(
                acquisitions.c.study_id.in_(study_ids), acquisitions.c.status == "succeeded",
                acquisitions.c.updated_at > frozen_at).limit(1))
            revised = tx.connection.scalar(select(revisions.c.submission_id).where(
                revisions.c.study_id.in_(study_ids), revisions.c.available_at > frozen_at).limit(1))
            shared = tx.connection.scalar(select(adoptions.c.submission_id).where(
                adoptions.c.study_id.in_(study_ids), adoptions.c.created_at > frozen_at).limit(1))
        return any(value is not None for value in (manual, automatic, revised, shared))
