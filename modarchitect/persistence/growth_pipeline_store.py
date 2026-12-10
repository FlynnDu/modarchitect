# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 22:18
# @Author  : Codex
# @File    : growth_pipeline_store.py
"""方案成长统计的只读受权索引，快照与运行序号在过滤前确定。"""

from sqlalchemy import select

from .dataset_store import datasets
from .schema import studies, versions
from .collection_tables import submissions
from .source_store import acquisitions
from .shared_collection_tables import adoptions
from ..runtime.store import runs, models


class GrowthPipelineStore:
    """所有查询复用主体企业 RLS，禁止用管理员会话聚合。"""

    def __init__(self, store):
        """只注入权威授权事务。"""
        self.store = store

    def records(self, owner, design_id):
        """完整受权设计内稳定排序，不受页面选择研究或版本重编号。"""
        with self.store.transaction(owner) as tx:
            snapshots = tx.connection.execute(select(datasets, studies.c.design_version_id,
                versions.c.contract_json.label("version_definition")).join(
                studies, studies.c.study_id == datasets.c.study_id).join(
                versions, versions.c.design_version_id == studies.c.design_version_id).where(datasets.c.design_id == design_id,
                    select(runs.c.run_id).where(runs.c.dataset_snapshot_id == datasets.c.dataset_id,
                        runs.c.kind == "train").exists())
                .order_by(datasets.c.created_at, datasets.c.dataset_id)).mappings().all()
            training = tx.connection.execute(select(runs, models.c.model_id).outerjoin(
                models, models.c.run_id == runs.c.run_id).where(runs.c.design_id == design_id, runs.c.kind == "train")
                .order_by(runs.c.created_at, runs.c.run_id)).mappings().all()
        return [dict(row) for row in snapshots if not (row["content_json"].get("independent_validation")
            or row["content_json"].get("prediction_input"))], [dict(row) for row in training]

    def has_newer_observations(self, owner, study_ids, frozen_at):
        """采集回执或成功来源后到时只提示，不修改历史行数。"""
        with self.store.transaction(owner) as tx:
            manual = tx.connection.scalar(select(submissions.c.submission_id).where(
                submissions.c.study_id.in_(study_ids), submissions.c.created_at > frozen_at).limit(1))
            automatic = tx.connection.scalar(select(acquisitions.c.acquisition_id).where(
                acquisitions.c.study_id.in_(study_ids), acquisitions.c.status == "succeeded",
                acquisitions.c.updated_at > frozen_at).limit(1))
            shared = tx.connection.scalar(select(adoptions.c.submission_id).where(
                adoptions.c.study_id.in_(study_ids), adoptions.c.created_at > frozen_at).limit(1))
        return manual is not None or automatic is not None or shared is not None
