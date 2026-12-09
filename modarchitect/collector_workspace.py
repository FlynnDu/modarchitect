# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:48
# @Author  : Codex
# @File    : collector_workspace.py
"""可信后端签发企业与人员日历会话，主体仅用于签发审计和个人工作区隔离。"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
import time
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from .collection_workspace import ExchangeTicket
from .contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from .contracts.model_center.components import Contract
from .contracts.research.business_context import BusinessName
from .routes import RequestKey
from .shared_collection import SharedCollection, SharedCollectionSubmission
from .existing_observations import ExistingObservationAdoption
from .study_routes import Studies
from .ui_claims import sign_ui_claims, verify_ui_claims

router = APIRouter(prefix="/api/v1/collector-workspace", tags=["按人员汇总的采集日历"])
COOKIE = "modarchitect_collector"


@dataclass(frozen=True, slots=True)
class CollectorPrincipal(VerifiedPrincipal):
    """实际采集人的稳定引用由受信业务授权给出，不从表单或URL相信人员声明。"""

    collector_ref: str


class CollectorAccess(Contract):
    """业务后端先完成登录和人员权限核验，再签发一个人员的短期票据。"""

    collector_ref: BusinessName
    access: Literal["read", "manage"] = "read"


def issue_access(owner, body):
    """票据用途与旧单研究票据分开，复制旧凭证不能扩成全部研究权限。"""
    instant = int(time.time())
    claims = {
        **body.model_dump(mode="json"),
        "purpose": "collector_ticket",
        "source": owner.company.source,
        "company_id": owner.company.company_id,
        "subject": owner.subject,
        "issued_at": instant,
        "expires_at": instant + 120,
    }
    if session := getattr(owner, "business_session_id", None):
        claims["business_session_id"] = session
    return {
        "ticket": sign_ui_claims(claims),
        "expires_in": 120,
        "viewer_path": "/designer/collector-calendar.html",
    }


@router.post("/sessions")
def exchange(body: ExchangeTicket, request: Request, response: Response):
    """短票换HttpOnly会话，界面应立即清除地址片段。"""
    if request.headers.get("X-Collection-Request") != "1":
        raise HTTPException(403, "A collector page request header is required")
    value = verify_ui_claims(body.ticket, "collector_ticket")
    value.update(
        purpose="collector_session",
        issued_at=int(time.time()),
        expires_at=int(time.time()) + 3600,
    )
    response.set_cookie(
        COOKIE,
        sign_ui_claims(value),
        max_age=3600,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path=request.scope.get("root_path", "") + "/api/v1/collector-workspace",
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "collector_ref": value["collector_ref"],
        "access": value["access"],
        "expires_in": 3600,
    }


def collector_owner(request: Request):
    """人员身份和写权限取自服务器签名；单研究cookie、任意collector参数均不能代替。"""
    value = verify_ui_claims(request.cookies.get(COOKIE, ""), "collector_session")
    from .business_workspace import business_owner

    business = business_owner(request)
    if value.get("business_session_id") and (
        business is None or value["business_session_id"] != business.business_session_id
    ):
        raise HTTPException(401, "Business collector authorization has expired")
    if business and (value["source"], value["company_id"], value["subject"]) != (
        business.company.source,
        business.company.company_id,
        business.subject,
    ):
        raise HTTPException(
            401, "Collector session belongs to a different business workspace"
        )
    if request.method != "GET" and (
        value["access"] != "manage"
        or request.headers.get("X-Collection-Request") != "1"
    ):
        raise HTTPException(403, "Collector management permission is required")
    instant = datetime.now(timezone.utc)
    owner = CollectorPrincipal(
        CompanyIdentity(value["source"], value["company_id"]),
        value["subject"],
        "modarchitect_collector_ui",
        "scoped_collector_session_v1",
        instant,
        datetime.fromtimestamp(value["expires_at"], timezone.utc),
        value["collector_ref"],
    )
    return owner, value


Owner = Annotated[tuple, Depends(collector_owner)]


@router.get("/session")
def session_info(owner: Owner, response: Response):
    """返回当前人员和只读/录入权限，不返回签名票据或API凭据。"""
    response.headers["Cache-Control"] = "no-store"
    _, claims = owner
    return {key: claims[key] for key in ("collector_ref", "access", "expires_at")}


@router.get("/jobs")
def calendar(
    owner: Owner,
    studies: Studies,
    start_date: date,
    end_date: date,
    offset: int = Query(0, ge=0, le=20000),
    limit: int = Query(100, ge=1, le=500),
    site_id: int | None = Query(None, ge=0),
    entity_info_id: int | None = Query(None, ge=0),
):
    """同一人员跨研究日历，实际过滤条件沿权威查询实现。"""
    principal, _ = owner
    return SharedCollection(studies).list(
        principal,
        principal.collector_ref,
        start_date,
        end_date,
        offset=offset,
        limit=limit,
        site_id=site_id,
        entity_info_id=entity_info_id,
    )


@router.get("/jobs/{job_id}")
def detail(job_id: UUID, owner: Owner, studies: Studies):
    """URL不能切换受权人员。"""
    principal, _ = owner
    return SharedCollection(studies).detail(principal, principal.collector_ref, job_id)


@router.post("/jobs/{job_id}/submission")
def submit(
    job_id: UUID,
    body: SharedCollectionSubmission,
    key: RequestKey,
    owner: Owner,
    studies: Studies,
    preview: bool = False,
):
    """统一人员页面支持准确字段子集，其原始事实与研究采用一次提交。"""
    principal, _ = owner
    return SharedCollection(studies).submit(
        principal, principal.collector_ref, job_id, key, body, preview=preview
    )


@router.get("/jobs/{job_id}/reuse-candidates")
def reuse_candidates(job_id: UUID, owner: Owner, studies: Studies):
    """人员只看到本人且能满足当前需求的准确原观测。"""
    from .existing_observations import ExistingObservations

    principal, _ = owner
    return ExistingObservations(SharedCollection(studies)).candidates(
        principal, principal.collector_ref, job_id
    )


@router.post("/jobs/{job_id}/adoption")
def adopt_existing(
    job_id: UUID,
    body: ExistingObservationAdoption,
    key: RequestKey,
    owner: Owner,
    studies: Studies,
):
    """管理授权下明确采用旧事实，服务器仍限定同一人员和全部准确需求。"""
    from .existing_observations import ExistingObservations

    principal, _ = owner
    return ExistingObservations(SharedCollection(studies)).adopt(
        principal, principal.collector_ref, job_id, key, body
    )
