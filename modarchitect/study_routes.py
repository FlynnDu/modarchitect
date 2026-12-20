# -*- coding: utf-8 -*-
# @Time    : 2026/11/18 22:25
# @Author  : Codex
# @File    : study_routes.py
"""提供业务与个人工作区的固定版本实施协议。"""

import os
from typing import Annotated
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from .collection_tasks import (
    CollectionPlanView, CollectionSubmission, CollectionSubmissionView, CollectionTaskRequest,
    CollectionTaskView, ResearchCollectionTasks,
)
from .input_sources.contracts import AcquisitionWindow
from .routes import Principal, RequestKey, require_key
from .runtime.contracts import ModelRequest, RunReportView, RunView, StudyPredictionRequest
from .runtime.dataset_routes import CreateDataset
from .runtime.routes import Owner
from .studies import BusinessStudyStart, ResearchStudies, StudyExecution, WorkspaceStudyStart, study_view
from .contracts.research.business_context import DirectStudyStart, ObservationBinding

workspace = APIRouter(prefix="/api/v1/workspace", tags=["研究实例"])
business = APIRouter(prefix="/api/v1/research", tags=["业务研究实例"], dependencies=[Depends(require_key)])


def service(request: Request) -> ResearchStudies:
    """数据库就绪后复用当前研究环境。"""
    runtime = request.app.state.research_runtime
    if runtime is None:
        raise HTTPException(503, "Study persistence is not configured")
    return ResearchStudies(runtime)


Studies = Annotated[ResearchStudies, Depends(service)]


def manual_collection(studies: Studies) -> ResearchCollectionTasks:
    """从已配置的研究库装配人工采集服务。"""
    return ResearchCollectionTasks(studies)


ManualCollection = Annotated[ResearchCollectionTasks, Depends(manual_collection)]
manual = APIRouter(prefix="/studies/{study_id}", tags=["人工采集计划与任务"])


@manual.post("/collection-plan", response_model=CollectionPlanView)
def confirm_collection_plan(study_id: UUID, owner: Principal, collection: ManualCollection) -> dict:
    """按准确方案及目录版本确认采样计划，重复调用回读已冻结安排。"""
    return collection.confirm(owner, study_id)


@manual.get("/collection-plan", response_model=CollectionPlanView)
def read_collection_plan(study_id: UUID, owner: Principal, collection: ManualCollection) -> dict:
    """回读实施实例已冻结的人工采样计划。"""
    return collection.plan(owner, study_id)


@manual.get("/collection-data")
def read_collection_data(study_id: UUID, owner: Principal, studies: Studies,
                         start_date: date | None = None, end_date: date | None = None) -> dict:
    """分别提供可用日值和报告专用摘要，保留回执可追溯性。"""
    return studies.collection_data(owner, study_id, start_date, end_date)


@manual.post("/collection-tasks", status_code=201, response_model=CollectionTaskView)
def issue_collection_task(study_id: UUID, body: CollectionTaskRequest, owner: Principal, collection: ManualCollection) -> dict:
    """按计划规则和已授权对象下达某日的一条任务。"""
    return collection.issue(owner, study_id, body)


@manual.get("/collection-tasks/{task_id}", response_model=CollectionTaskView)
def read_collection_task(study_id: UUID, task_id: UUID, owner: Principal, collection: ManualCollection) -> dict:
    """读取任务冻结范围、必交字段及验收状态。"""
    return collection.detail(owner, study_id, task_id)


@manual.post("/collection-tasks/{task_id}/submission", response_model=CollectionSubmissionView)
def submit_collection_task(study_id: UUID, task_id: UUID, body: CollectionSubmission, owner: Principal,
                           collection: ManualCollection, key: RequestKey) -> dict:
    """验收一批真实观测，原子提交回执并完成任务。"""
    return collection.submit(owner, study_id, task_id, key, body)


@workspace.post("/studies", status_code=201)
def create_workspace(body: WorkspaceStudyStart, owner: Owner, studies: Studies, key: RequestKey) -> dict:
    """在个人工作区实施固定方案版本。"""
    return studies.create(owner, body, key)


def _binding_result(body: ObservationBinding, owner, studies: ResearchStudies, key: str, *, receipt_only: bool) -> dict:
    """绑定和核对使用相同的版本范围与回执合同。"""
    raw_versions = os.getenv("MODARCHITECT_BIND_VERSIONS")
    if raw_versions is not None:
        allowed = {item.strip() for item in raw_versions.split(",") if item.strip()}
        if "*" not in allowed and str(body.study.design_version_id) not in allowed:
            raise HTTPException(403, "Study version is not enabled for observation binding")
    if receipt_only:
        study = studies.binding_receipt(owner, body, key)
    else:
        study = studies.create(owner, body.study, key, binding_workspace=body.workspace_id)
    return {"mode": body.mode, "revision": 1, "dataset_role": body.study.dataset_role,
            "workspace_id": body.workspace_id, "study": study}


@business.post("/studies/bind", status_code=201)
def bind_observations(body: ObservationBinding, owner: Principal, studies: Studies, key: RequestKey) -> dict:
    """只绑定已批准版本的业务对象，不创建旧采集应用。"""
    return _binding_result(body, owner, studies, key, receipt_only=False)


@business.post("/studies/bind/receipt")
def observation_binding_receipt(body: ObservationBinding, owner: Principal, studies: Studies, key: RequestKey) -> dict:
    """按原键和真实原文核对已提交的绑定。未命中不创建实例。"""
    return _binding_result(body, owner, studies, key, receipt_only=True)


@business.post("/studies", status_code=201)
def create_business(body: BusinessStudyStart | DirectStudyStart, owner: Principal, studies: Studies, key: RequestKey) -> dict:
    """按业务授权绑定地块、作物种植季和采集点。"""
    return studies.create(owner, body, key)


def study_actions(owner_dependency) -> APIRouter:
    """两类入口共用实例操作，各自解析可信主体。"""
    router = APIRouter(prefix="/studies/{study_id}")

    @router.get("")
    def detail(study_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """查询固定版本及实施范围。"""
        return study_view(studies.store.read(owner, study_id))

    @router.post("/input-acquisitions", status_code=202)
    def acquire(study_id: UUID, body: AcquisitionWindow, owner: owner_dependency, studies: Studies, key: RequestKey) -> dict:
        """按已实施范围提交一次采集。"""
        return studies.acquire(owner, study_id, body, key)

    @router.get("/input-acquisitions/{acquisition_id}")
    def acquisition(study_id: UUID, acquisition_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """查询本实例采集状态与不可变来源快照身份。"""
        return studies.runtime.sources.read(owner, acquisition_id, study_id=study_id)

    @router.post("/datasets")
    def dataset(study_id: UUID, body: CreateDataset, owner: owner_dependency, studies: Studies) -> dict:
        """用同一实例的来源快照和人工记录封存数据集。"""
        return studies.dataset(owner, study_id, body.source_snapshot_ids, body.observations, body.data_kind,
                               use_collection_tasks=body.use_collection_tasks, through_date=body.through_date)

    @router.post("/runs", status_code=202, response_model=RunView)
    def run(study_id: UUID, body: StudyExecution, owner: owner_dependency, studies: Studies, key: RequestKey) -> dict:
        """按固定方案及本实例封存数据提交运行。"""
        return studies.run(owner, study_id, body, key)

    @router.get("/runs/{run_id}", response_model=RunReportView, response_model_exclude_unset=True)
    def read_run(study_id: UUID, run_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """读取本实例运行和数据集归属。"""
        return studies.read_run(owner, study_id, run_id)

    @router.post("/models")
    def save_model(study_id: UUID, body: ModelRequest, owner: owner_dependency, studies: Studies) -> dict:
        """保存本实例已经成功训练的准确模型。"""
        return studies.save_model(owner, study_id, body.run_id, body.name)

    @router.post("/predictions", status_code=202, response_model=RunView)
    def predict(study_id: UUID, body: StudyPredictionRequest, owner: owner_dependency, studies: Studies, key: RequestKey) -> dict:
        """按实例授权核验无标签因素并原子封存独立预测。"""
        return studies.predict(owner, study_id, body, key)

    @router.post("/pause")
    def pause_study(study_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """停用本实例的后台采集、自动清洗与概览刷新，保留全部不可变科研证据供只读回溯。"""
        from .study_loop import StudyCollectionLoop

        return StudyCollectionLoop(studies).pause(owner, study_id)

    return router


def lineage_actions(owner_dependency) -> APIRouter:
    """三类主体共用准确历史查询，只挂只读接口而不扩充单研究会话写权限。"""
    router = APIRouter(prefix="/studies/{study_id}", tags=["研究历史与证据"])

    @router.get("/datasets/{dataset_id}")
    def read_dataset(study_id: UUID, dataset_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """复用已有数据集回读，单研究会话仍核验准确实例与范围成员。"""
        return studies.read_dataset(owner, study_id, dataset_id)

    @router.get("/plan")
    def frozen_plan(study_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """读取实施所固定版本，不从当前草稿推测历史方案。"""
        return studies.frozen_plan(owner, study_id)

    @router.get("/runs/{run_id}/plan")
    def run_plan(study_id: UUID, run_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """读取准确运行合同，保留多实施训练所采用的实际组件。"""
        return studies.run_plan(owner, study_id, run_id)

    @router.get("/collection-submissions/{submission_id}")
    def submission(study_id: UUID, submission_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """读取同研究的原采集记录和可核验摘要。"""
        return studies.collection_submission(owner, study_id, submission_id)

    @router.get("/input-snapshots/{snapshot_id}/evidence")
    def input_evidence(study_id: UUID, snapshot_id: UUID, owner: owner_dependency, studies: Studies) -> dict:
        """读取本研究准确来源快照，拒绝跨研究套用快照编号。"""
        return studies.input_evidence(owner, study_id, snapshot_id)

    return router


workspace.include_router(study_actions(Owner))
business.include_router(study_actions(Principal))
workspace.include_router(lineage_actions(Owner))
business.include_router(lineage_actions(Principal))
business.include_router(manual)
