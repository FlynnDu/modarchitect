# -*- coding: utf-8 -*-
# @Time    : 2026/11/30 17:40
# @Author  : Codex
# @File    : business_workspace.py
"""将已核验的业务 Key 和企业范围兑换为浏览器短期身份。"""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from secrets import compare_digest
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import field_validator

from .collection_workspace import sign_ui_claims, verify_ui_claims
from .contracts.enterprise.business_scope import BusinessScope
from .contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from .routes import require_key

router = APIRouter(prefix="/api/v1/workspace/business-session", tags=["业务工作区授权"])
COOKIE = "modarchitect_business_workspace"
AUDIENCE = "modarchitect_business_ui"
MAX_AGE = 3600


@dataclass(frozen=True, slots=True)
class BusinessUIPrincipal(VerifiedPrincipal):
    """单研究页面票必须继续绑定当前业务浏览器会话。"""

    business_session_id: str


class BusinessLogin(BusinessScope):
    """企业编号允许十进制文本，避免浏览器大整数精度丢失。"""

    @field_validator("company_id", mode="before")
    @classmethod
    def decimal_company_id(cls, value):
        """只将有界正整数文本转为整数，其他类型沿用原合同拒绝。"""
        if isinstance(value, str) and value.isascii() and value.isdecimal() and 1 <= len(value) <= 19:
            return int(value)
        return value


def _credential_digest(request: Request) -> str:
    """会话绑定当前服务 Key；轮换后旧浏览器会话随即失效。"""
    configured = request.app.state.api_key
    if request.app.state.authentication_mode != "api_key" or not configured:
        raise HTTPException(503, "Business UI requires API key authentication")
    return hashlib.sha256(configured.encode("utf-8")).hexdigest()


def _claims(request: Request) -> dict:
    """签名、期限、用途及 Key 版本全部成立后才采用企业声明。"""
    value = verify_ui_claims(request.cookies.get(COOKIE, ""), "business_workspace_session")
    if not compare_digest(value.get("credential_digest", ""), _credential_digest(request)):
        raise HTTPException(401, "Business UI authorization has expired")
    scope = BusinessScope(provider_name=value["source"], company_id=value["company_id"])
    if scope.provider_name == "modarchitect_workspace" or value.get("subject") != "business_api":
        raise HTTPException(401, "Business UI authorization is invalid")
    return value


def business_owner(request: Request) -> BusinessUIPrincipal | None:
    """存在业务会话时必须核验，失效时不静默切换个人身份。"""
    if COOKIE not in request.cookies:
        return None
    value = _claims(request)
    return BusinessUIPrincipal(CompanyIdentity(value["source"], value["company_id"]), "business_api",
                             AUDIENCE, "business_ui_v1", datetime.now(timezone.utc),
                             datetime.fromtimestamp(value["expires_at"], timezone.utc), value["session_id"])


def session_view(owner: VerifiedPrincipal) -> dict:
    """页面只取得当前范围和期限，不取得服务凭据或签名票。"""
    return {"authorized": True, "provider_name": owner.company.source,
            "company_id": str(owner.company.company_id), "expires_at": int(owner.expires_at.timestamp())}


def _require_page_request(request: Request) -> None:
    """兑换与退出沿用工作区同源自定义头约束。"""
    if request.headers.get("X-Workspace-Request") != "1":
        raise HTTPException(403, "A workspace request header is required")


def _clear_page_sessions(request: Request, response: Response) -> None:
    """清理旧企业应用票；路径隔离的单研究票通过会话身份绑定失效。"""
    prefix = request.scope.get("root_path", "")
    response.delete_cookie("modarchitect_application_access", path=prefix + "/api/v1/workspace/research-applications")


@router.post("", dependencies=[Depends(require_key)])
def authorize(body: BusinessLogin, request: Request, response: Response) -> dict:
    """核验服务 Key 后签发企业会话，浏览器不长期保存原 Key。"""
    _require_page_request(request)
    digest = _credential_digest(request)
    if body.provider_name == "modarchitect_workspace":
        raise HTTPException(422, "Business UI cannot adopt a personal workspace")
    instant = int(time.time())
    value = {"purpose": "business_workspace_session", "access": "manage", "source": body.provider_name,
             "company_id": body.company_id, "subject": "business_api", "credential_digest": digest,
             "session_id": uuid4().hex, "issued_at": instant, "expires_at": instant + MAX_AGE}
    _clear_page_sessions(request, response)
    # 保留失效标记以便明确要求重新授权，不能在一小时后悄悄切回个人空间。
    response.set_cookie(COOKIE, sign_ui_claims(value), max_age=365 * 24 * 60 * 60, httponly=True,
                        samesite="lax", secure=request.url.scheme == "https", path=request.scope.get("root_path") or "/")
    response.headers["Cache-Control"] = "no-store"
    return {"authorized": True, "provider_name": body.provider_name, "company_id": str(body.company_id),
            "expires_at": value["expires_at"]}


@router.get("")
def current(request: Request, response: Response) -> dict:
    """不创建个人身份，查询已核验的业务授权状态。"""
    response.headers["Cache-Control"] = "no-store"
    owner = business_owner(request)
    return session_view(owner) if owner else {"authorized": False}


@router.delete("")
def logout(request: Request, response: Response) -> dict:
    """即使会话过期也允许退出；保留原个人身份和全部研究记录。"""
    _require_page_request(request)
    _clear_page_sessions(request, response)
    response.delete_cookie(COOKIE, path=request.scope.get("root_path") or "/")
    response.headers["Cache-Control"] = "no-store"
    return {"authorized": False}
