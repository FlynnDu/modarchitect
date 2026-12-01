# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:43
# @Author  : Codex
# @File    : collection_workspace.py
"""业务后端签发单研究短期页面凭证，不将业务 API 密钥交给浏览器。"""

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field

from .contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from .contracts.model_center.components import Contract

router = APIRouter(prefix="/api/v1/collection-workspace", tags=["单研究采集页面会话"])


@dataclass(frozen=True, slots=True)
class CollectionPrincipal(VerifiedPrincipal):
    """保留单研究边界；联合训练另需可验证的同工作区身份。"""

    collection_study_id: UUID
    workspace_subject: str | None


class ViewerPermission(Contract):
    """业务端明确授权只读或管理该研究的采集与训练。"""

    access: Literal["read", "manage"] = "read"


class ExchangeTicket(Contract):
    """前端立即兑换片段中的短期凭证并清理地址栏。"""

    ticket: str = Field(min_length=1, max_length=8192)


def _key() -> bytes:
    """独立会话密钥可单独轮换，兼容已有工作区密钥并使用不同签名域。"""
    key = os.getenv("MODARCHITECT_COLLECTION_SESSION_KEY") or os.getenv("MODARCHITECT_WORKSPACE_KEY", "")
    if len(key) < 32:
        raise HTTPException(503, "Collection page session key is not configured")
    return key.encode()


def sign_ui_claims(value: dict) -> str:
    """只签发服务端已核验的研究和主体，不包含服务凭据。"""
    body = base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(_key(), ("collection-ui-v1." + body).encode(), hashlib.sha256).hexdigest()
    return body + "." + signature


def verify_ui_claims(token: str, purpose: str) -> dict:
    """限制长度、签名用途和有效期，拒绝替换研究或扩大操作权限。"""
    try:
        if len(token) > 8192:
            raise ValueError("Oversized collection ticket")
        body, signature = token.split(".")
        expected = hmac.new(_key(), ("collection-ui-v1." + body).encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid signature")
        value = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if value["purpose"] != purpose or not value["issued_at"] <= time.time() < value["expires_at"]:
            raise ValueError("Expired collection ticket")
        if value["access"] not in {"read", "manage"}:
            raise ValueError("Invalid collection permission")
        return value
    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        raise HTTPException(401, "Collection page session is invalid or expired") from exc


def issue_ticket(owner: VerifiedPrincipal, study_id: UUID, access: str) -> dict:
    """仅由已核验业务入口为一个准确研究生成两分钟兑换凭证。"""
    instant = int(time.time())
    value = {"purpose": "ticket", "study_id": str(study_id), "access": access,
                    "source": owner.company.source, "company_id": owner.company.company_id, "subject": owner.subject,
                    "issued_at": instant, "expires_at": instant + 120}
    if session_id := getattr(owner, "business_session_id", None):
        value["business_session_id"] = session_id
    ticket = sign_ui_claims(value)
    return {"study_id": study_id, "ticket": ticket, "expires_in": 120, "viewer_path": "/designer/collection.html"}


def _cookie(study_id: UUID) -> str:
    """不同研究标签页互不覆盖会话范围。"""
    return "modarchitect_collection_" + study_id.hex


@router.post("/sessions")
def exchange(body: ExchangeTicket, request: Request, response: Response) -> dict:
    """短期凭证兑换 HttpOnly 会话，浏览器不保存 API 服务密钥。"""
    if request.headers.get("X-Collection-Request") != "1":
        raise HTTPException(403, "A collection page request header is required")
    value = verify_ui_claims(body.ticket, "ticket")
    study_id = UUID(value["study_id"])
    value.update(purpose="session", issued_at=int(time.time()), expires_at=int(time.time()) + 3600)
    response.set_cookie(_cookie(study_id), sign_ui_claims(value), max_age=3600, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https",
                        path=request.scope.get("root_path", "") + "/api/v1/collection-workspace/studies/" + str(study_id))
    response.headers["Cache-Control"] = "no-store"
    return {"study_id": study_id, "access": value["access"], "expires_in": 3600}


def viewer_owner(request: Request) -> VerifiedPrincipal:
    """单研究会话不能读取其他研究，写入仍需明确管理权限和同源请求头。"""
    study_id = UUID(request.path_params["study_id"])
    value = verify_ui_claims(request.cookies.get(_cookie(study_id), ""), "session")
    if value["study_id"] != str(study_id):
        raise HTTPException(403, "Collection session belongs to a different study")
    from .business_workspace import business_owner

    business = business_owner(request)
    if value.get("business_session_id") and (
        business is None or value["business_session_id"] != business.business_session_id
    ):
        raise HTTPException(401, "Business collection page authorization has expired")
    if business and (value["source"], value["company_id"], value["subject"]) != (
        business.company.source, business.company.company_id, business.subject
    ):
        raise HTTPException(401, "Collection page belongs to a different workspace")
    if request.method != "GET" and (value["access"] != "manage" or request.headers.get("X-Collection-Request") != "1"):
        raise HTTPException(403, "Collection management permission is required")
    instant = datetime.now(timezone.utc)
    from .runtime.workspace import COOKIE, principal

    workspace_subject = business.subject if business else None
    if business is None and (token := request.cookies.get(COOKIE)):
        try:
            workspace_subject = principal(token).subject
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
    return CollectionPrincipal(CompanyIdentity(value["source"], value["company_id"]), value["subject"],
                             "modarchitect_collection_ui", "scoped_collection_session_v1", instant,
                             datetime.fromtimestamp(value["expires_at"], timezone.utc), study_id, workspace_subject)


@router.get("/studies/{study_id}/session")
def session_info(study_id: UUID, request: Request, owner=Depends(viewer_owner)) -> dict:
    """刷新页面时读取原会话权限，不暴露签名票据。"""
    value = verify_ui_claims(request.cookies.get(_cookie(study_id), ""), "session")
    return {"study_id": study_id, "access": value["access"], "expires_at": value["expires_at"]}
