# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 15:20
# @Author  : Codex
# @File    : application_routes.py
"""方案列表、受信实施会话及正式实施协议，浏览器不接触服务Key。"""

from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Annotated, Literal
from uuid import UUID
from pydantic import Field

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from .collection_workspace import ExchangeTicket, sign_ui_claims, verify_ui_claims
from .contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from .contracts.model_center.components import Contract
from .contracts.research.application_access import ApplicationGrant
from .contracts.research.batch_implementation import BatchConfirmation, BatchPreview, BatchReceipt, BatchRequirements
from .contracts.research.business_context import DirectStudyStart
from .contracts.research.collection_diagnostics_openapi import BATCH_PREVIEW_RESPONSE, COLLECTION_PREVIEW_RESPONSE
from .contracts.research.field_selection import FieldSelectionQuery
from .research_applications import ResearchApplications
from .batch_implementation import BatchImplementations
from .shared_collection import SharedCollection, SharedCollectionSubmission
from .point_readings import PointReadings
from .collector_workspace import CollectorAccess, issue_access as issue_collector_access
from .existing_observations import ExistingObservations, ExistingObservationAdoption
from .routes import Principal, RequestKey, require_key
from .runtime.routes import Owner, Runtime
from .runtime.workspace import local_simulation
from .studies import BusinessStudyStart
from .study_calendar import ActivateCollection
from .study_routes import Studies

business = APIRouter(prefix="/api/v1/research", dependencies=[Depends(require_key)], tags=["浏览器正式实施授权"])
workspace = APIRouter(prefix="/api/v1/workspace/research-applications", tags=["工作区研究实施"])
summaries = APIRouter(prefix="/api/v1/workspace", tags=["研究方案列表"])
COOKIE = "modarchitect_application_access"


class ApplyResearch(Contract):
    """一次确认同时固定研究对象及完整采集绑定。"""

    study: DirectStudyStart | BusinessStudyStart
    collection: ActivateCollection
    preview_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None


class DirectApplyResearch(ApplyResearch):
    """正式业务直接实施必须引用保存方案UUID和实际周期。"""

    study: DirectStudyStart


@business.post("/application-access")
def grant_access(body: ApplicationGrant, response: Response, principal: Principal) -> dict:
    """业务后端为已登录且有实施权限的人签发两分钟凭证。"""
    instant = int(time.time())
    claims = {**body.model_dump(mode="json"), "purpose": "application_ticket", "access": "manage",
              "source": principal.company.source, "company_id": principal.company.company_id, "subject": principal.subject,
              "issued_at": instant, "expires_at": instant + 120}
    ticket = sign_ui_claims(claims)
    if len(ticket) > 3500:
        raise ValueError("Application grant exceeds the browser session budget; issue a smaller field selection")
    response.headers["Cache-Control"] = "no-store"
    return {"ticket": ticket, "expires_in": 120, "viewer_path": "/designer/apply.html"}


def access_claims(request: Request, owner) -> dict:
    """企业权限绑定当前工作区，复制cookie到另一工作区不能使用。"""
    value = verify_ui_claims(request.cookies.get(COOKIE, ""), "application_session")
    if value["workspace"] != owner.subject:
        raise HTTPException(403, "Application permission belongs to a different workspace")
    return value


def application_access(request: Request, owner: Owner) -> tuple:
    """恢复短期受信企业主体，后续对象仍逐次在线核验。"""
    if owner.audience == "modarchitect_business_ui":
        return owner, {"mode": "business_direct", "evidence_kind": "user_supplied"}
    if local_simulation(request):
        return owner, {"mode": "local_simulation", "evidence_kind": "engineering_simulation"}
    try:
        value = access_claims(request, owner)
    except HTTPException as exc:
        if exc.status_code == 401 and os.getenv("MODARCHITECT_WORKSPACE_DIRECT_IMPLEMENTATION") == "1":
            return owner, {"mode": "workspace_direct", "evidence_kind": "user_supplied"}
        raise
    instant = datetime.now(timezone.utc)
    business_owner = VerifiedPrincipal(CompanyIdentity(value["source"], value["company_id"]), value["subject"],
                                       "modarchitect_application_ui", "business_application_session_v1", instant,
                                       datetime.fromtimestamp(value["expires_at"], timezone.utc))
    return business_owner, value


Access = Annotated[tuple, Depends(application_access)]


def applications(studies: Studies) -> ResearchApplications:
    """沿现有研究服务装配页面入口。"""
    return ResearchApplications(studies)


Applications = Annotated[ResearchApplications, Depends(applications)]


@business.post("/collector-access")
def collector_access(body: CollectorAccess, principal: Principal, response: Response) -> dict:
    """仅可信业务后端可为已确权人员签发统一日历短票。"""
    response.headers["Cache-Control"] = "no-store"
    return issue_collector_access(principal, body)


@business.get("/collection-jobs")
def collection_jobs(principal: Principal, studies: Studies,
                    start_date: date = Query(), end_date: date = Query(),
                    collector_ref: str | None = Query(None, min_length=1, max_length=128),
                    offset: int = Query(0, ge=0, le=20000), limit: int = Query(100, ge=1, le=500),
                    site_id: int | None = Query(None, ge=0), entity_info_id: int | None = Query(None, ge=0)) -> dict:
    """可信业务后端按采集员或地块读取统一工作计划。"""
    return SharedCollection(studies).list(principal, collector_ref, start_date, end_date,
        offset=offset, limit=limit, site_id=site_id, entity_info_id=entity_info_id)


@business.get("/collection-jobs/{job_id}")
def collection_job(job_id: UUID, principal: Principal, studies: Studies,
                   collector_ref: str = Query(min_length=1, max_length=128)) -> dict:
    """作业ID不能替代企业及采集人访问边界。"""
    return SharedCollection(studies).detail(principal, collector_ref, job_id)


@business.post("/collection-jobs/{job_id}/submission")
def submit_collection_job(job_id: UUID, body: SharedCollectionSubmission | PointReadings, principal: Principal, studies: Studies,
                          key: RequestKey, collector_ref: str = Query(min_length=1, max_length=128), preview: bool = False) -> dict:
    """按当前表单修订验收一次真实采集，支持新版完整测量字段的部分进度。"""
    return SharedCollection(studies).submit(principal, collector_ref, job_id, key, body, preview=preview)


@business.get("/collection-jobs/{job_id}/reuse-candidates")
def existing_candidates(job_id: UUID, principal: Principal, studies: Studies,
                        collector_ref: str = Query(min_length=1, max_length=128)) -> dict:
    """实际日期、对象和准确字段全部满足新需求的本人历史观测候选。"""
    return ExistingObservations(SharedCollection(studies)).candidates(principal, collector_ref, job_id)


@business.post("/collection-jobs/{job_id}/adoption")
def adopt_existing(job_id: UUID, body: ExistingObservationAdoption, principal: Principal, studies: Studies,
                   key: RequestKey, collector_ref: str = Query(min_length=1, max_length=128)) -> dict:
    """显式采用既有观测，不复制数值、不冒充又采一次或免除其他人待办。"""
    return ExistingObservations(SharedCollection(studies)).adopt(principal, collector_ref, job_id, key, body)


@business.post("/study-batches/collection-requirements")
def batch_requirements(body: BatchRequirements, principal: Principal, service: Applications) -> dict:
    """逐地块需求预检不创建占位研究或改变其他人的分派。"""
    return BatchImplementations(service).requirements(principal, body)


@business.post("/study-batches/collection-preview", responses=BATCH_PREVIEW_RESPONSE)
def batch_preview(body: BatchPreview, principal: Principal, service: Applications) -> dict:
    """全量校验批次，每块地沿同一最小单元及科学合同展开。"""
    return BatchImplementations(service).preview(principal, body)


@business.post("/study-batches", status_code=201, response_model=BatchReceipt)
def batch_confirm(body: BatchConfirmation, principal: Principal, service: Applications, key: RequestKey) -> dict:
    """准确版本与全部成员在同一事务确认，响应丢失可同键恢复。"""
    return BatchImplementations(service).confirm(principal, body, key)


@business.get("/study-batches/{batch_id}")
def batch_read(batch_id: UUID, principal: Principal, service: Applications) -> dict:
    """分开回读不可变回执与当前真实采集执行状态。"""
    return BatchImplementations(service).read(principal, batch_id)


@business.post("/studies/collection-requirements")
def business_requirements(body: DirectStudyStart, principal: Principal, service: Applications) -> dict:
    """正式企业范围内读取实施需求，预检不写实例。"""
    return service.preview(principal, principal, {"mode": "business_direct"}, body.design_id, body)[2]


@business.post("/studies/collection-preview", responses=COLLECTION_PREVIEW_RESPONSE)
def business_task_preview(body: DirectApplyResearch, principal: Principal, service: Applications,
                          offset: int = Query(0, ge=0, le=20000), limit: int = Query(200, ge=1, le=1000)) -> dict:
    """正式业务分页预览全部已验证任务，不写队列。"""
    return service.task_preview(principal, principal, {"mode": "business_direct"}, body.study.design_id,
                                body.study, body.collection, offset=offset, limit=limit)


@business.post("/studies/implement", status_code=201)
def business_implement(body: DirectApplyResearch, principal: Principal, service: Applications, key: RequestKey) -> dict:
    """正式业务使用相同预览和封存规则一次实施并下达。"""
    return service.activate(principal, principal, {"mode": "business_direct"}, body.study.design_id,
                            body.study, body.collection, key, preview_sha256=body.preview_sha256)


@workspace.post("/access")
def exchange_access(body: ExchangeTicket, request: Request, response: Response, owner: Owner) -> dict:
    """源工作区cookie和业务短票同时有效后才建立企业会话。"""
    value = verify_ui_claims(body.ticket, "application_ticket")
    value.update(purpose="application_session", workspace=owner.subject, issued_at=int(time.time()), expires_at=int(time.time()) + 3600)
    token = sign_ui_claims(value)
    if len(token) > 3900:
        raise ValueError("Application session exceeds the browser cookie budget")
    response.set_cookie(COOKIE, token, max_age=3600, httponly=True, samesite="lax", secure=request.url.scheme == "https",
                        path=request.scope.get("root_path", "") + "/api/v1/workspace/research-applications")
    response.headers["Cache-Control"] = "no-store"
    return {"authorized": True, "expires_in": 3600}


@workspace.get("/access")
def current_access(request: Request, response: Response, owner: Owner) -> dict:
    """工作区直接实施与企业授权分开，填写企业资料不产生企业访问权。"""
    response.headers["Cache-Control"] = "no-store"
    try:
        _, value = application_access(request, owner)
    except HTTPException as exc:
        if exc.status_code != 401:
            raise
        return {"authorized": False, "business_configured": bool(request.app.state.api_key and request.app.state.gateway.settings.selection_url)}
    if value.get("mode"):
        return {"authorized": True, **value}
    return {"authorized": True, **{key: value[key] for key in ("source", "company_id", "expires_at", "selection", "field_assignments", "evidence_kind")}}


@summaries.get("/research-plans")
def list_plans(owner: Owner, runtime: Runtime, offset: Annotated[int, Query(ge=0)] = 0,
               limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict:
    """分页输出自己的方案摘要，不把完整配置塞进列表。"""
    rows = runtime.designs.list_drafts(owner, limit=limit + 1, offset=offset)
    result = []
    for row in rows[:limit]:
        plan = row["configuration"]["definition"]
        result.append({**{key: row[key] for key in ("design_id", "draft_state", "revision", "version_name", "updated_at")},
                       "name": plan["name"], "question": plan.get("question", ""), "crop_code": plan.get("crop_code"),
                       "responsible_user_id": plan.get("responsible_user_id"),
                       "published_version_id": row["published_version_id"] or row["base_version_id"]})
    return {"items": result, "next_offset": offset + limit if len(rows) > limit else None}


@workspace.get("")
def list_applications(owner: Owner, access: Access, service: Applications) -> dict:
    """独立列出由当前工作区采用且当前企业可访问的研究实例。"""
    return service.listing(owner, access[0])


@workspace.get("/plans/{design_id}")
def source(design_id: UUID, request: Request, response: Response, owner: Owner, service: Applications) -> dict:
    """缺业务接入时仍可核对自己的准确发布版本。"""
    result = service.details(owner, design_id)
    response.headers["Cache-Control"] = "no-store"
    if local_simulation(request):
        initial = getattr(request.app.state, "implementation_defaults", None)
        if initial is not None:
            result["implementation_defaults"] = initial.model_dump(mode="json", exclude={"design_id", "design_version_id", "collection_locations"})
    elif os.getenv("MODARCHITECT_WORKSPACE_DIRECT_IMPLEMENTATION") == "1" and os.getenv("MODARCHITECT_IMPLEMENTATION_DEFAULTS_FILE"):
        try:
            defaults = json.loads(Path(os.environ["MODARCHITECT_IMPLEMENTATION_DEFAULTS_FILE"]).read_text(encoding="utf-8"))
            if defaults["workspace"] == owner.subject:
                initial = DirectStudyStart.model_validate(defaults["study"])
                result["implementation_defaults"] = initial.model_dump(mode="json", exclude={"design_id", "design_version_id", "collection_locations"})
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Implementation defaults are not configured correctly") from None
    return result


@workspace.post("/plans/{design_id}/field-selections")
def fields(design_id: UUID, body: FieldSelectionQuery, owner: Owner, access: Access, service: Applications) -> dict:
    """返回在线授权范围内且受实施短票允许的真实候选地块。"""
    return {"candidates": service.fields(owner, access[0], access[1], design_id, body)}


@workspace.post("/plans/{design_id}/preview")
def preview(design_id: UUID, body: DirectStudyStart | BusinessStudyStart, owner: Owner, access: Access, service: Applications) -> dict:
    """共享范围与采集规则预检，失败不产生实施实例。"""
    return service.preview(owner, access[0], access[1], design_id, body)[2]


@workspace.post("/plans/{design_id}/activate", status_code=201)
def activate(design_id: UUID, body: ApplyResearch, owner: Owner, access: Access, service: Applications, key: RequestKey) -> dict:
    """采用发布版本、创建实际实例并下达完整计划；相同请求可恢复。"""
    return service.activate(owner, access[0], access[1], design_id, body.study, body.collection, key, preview_sha256=body.preview_sha256)


@workspace.post("/plans/{design_id}/collection-preview", responses=COLLECTION_PREVIEW_RESPONSE)
def task_preview(design_id: UUID, body: ApplyResearch, owner: Owner, access: Access, service: Applications,
                 offset: int = Query(0, ge=0, le=20000), limit: int = Query(200, ge=1, le=1000)) -> dict:
    """工作区分页预览完整任务，确认前不产生实施记录。"""
    return service.task_preview(owner, access[0], access[1], design_id, body.study, body.collection, offset=offset, limit=limit)


@workspace.post("/studies/{study_id}/open")
def open_study(study_id: UUID, owner: Owner, access: Access, service: Applications,
               view: Literal["calendar", "training"] = "calendar") -> dict:
    """只签发当前工作区自己的实施日历或训练页面凭证。"""
    return service.viewer(owner, access[0], study_id, view)
