# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 21:15
# @Author  : Codex
# @File    : workspace.py
"""为独立项目的自有数据工作区签发和核验持久 Cookie。"""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import re
import time
from ipaddress import ip_address
from uuid import uuid4

from fastapi import HTTPException, Request, Response

from ..contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal

COOKIE = "modarchitect_workspace"
MAX_AGE = 365 * 24 * 60 * 60


def local_simulation(request: Request) -> bool:
    """显式本地开关且真实入口和对端均为私有地址，不能从转发头扩权。"""
    if os.getenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION") != "1" or request.client is None:
        return False
    try:
        host = ip_address("127.0.0.1" if request.url.hostname == "localhost" else request.url.hostname)
        peer = ip_address(request.client.host)
        return (host.is_private or host.is_loopback) and (peer.is_private or peer.is_loopback)
    except ValueError:
        return False


def signing_key() -> bytes:
    """签名密钥只来自部署环境，缺配置时关闭工作区入口。"""
    key = os.getenv("MODARCHITECT_WORKSPACE_KEY", "")
    if len(key) < 32:
        raise HTTPException(503, "Workspace identity is not configured")
    return key.encode("utf-8")


def principal(token: str) -> VerifiedPrincipal:
    """核对服务器签名和期限后形成仅属本地工作区的可信主体。"""
    try:
        subject, issued, signature = token.split(".")
        message = (subject + "." + issued).encode("ascii")
        expected = hmac.new(signing_key(), message, hashlib.sha256).hexdigest()
        if (
            not re.fullmatch(r"[a-f0-9]{32}", subject)
            or not hmac.compare_digest(signature, expected)
            or not 0 <= time.time() - int(issued) < MAX_AGE
        ):
            raise ValueError("Invalid workspace identity")
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(401, "Workspace session has expired") from exc
    now = datetime.now(timezone.utc)
    return VerifiedPrincipal(
        CompanyIdentity("modarchitect_workspace", 1),
        subject,
        "modarchitect_workspace",
        "signed_cookie_v1",
        now,
        now + timedelta(minutes=10),
    )


def local_subject(request: Request) -> str | None:
    """仅为明确启用且客户端和入口均为本机回环的验收环境固定主体。"""
    subject = os.getenv("MODARCHITECT_LOCAL_WORKSPACE_SUBJECT", "")
    if not subject:
        return None
    loopback = {"127.0.0.1", "localhost", "::1"}
    if (
        not re.fullmatch(r"[a-f0-9]{32}", subject)
        or request.url.hostname not in loopback
        or request.client is None
        or request.client.host not in loopback
    ):
        raise HTTPException(503, "Local workspace requires a valid subject and loopback access")
    return subject


def session(request: Request, response: Response) -> dict:
    """复用有效的个人空间，并为缺失或失效的 Cookie 签发独立会话。"""
    from ..business_workspace import business_owner, session_view

    if business := business_owner(request):
        from ..contracts.identifiers import identity_sha256

        response.headers["Cache-Control"] = "no-store"
        workspace = identity_sha256([business.company.source, business.company.company_id, business.subject])
        return {"workspace": workspace, "persistent": False, "data_scope": "business", **session_view(business)}
    token = request.cookies.get(COOKIE, "")
    fixed_subject = local_subject(request)
    verified = None
    if token and not fixed_subject:
        try:
            verified = principal(token)
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
    if verified is None:
        message = (fixed_subject or uuid4().hex) + "." + str(int(time.time()))
        signature = hmac.new(
            signing_key(), message.encode("ascii"), hashlib.sha256
        ).hexdigest()
        token = message + "." + signature
        verified = principal(token)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE,
        token,
        max_age=MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return {
        "workspace": verified.subject,
        "data_scope": "user_supplied",
        "persistent": True,
    }


def owner(request: Request) -> VerifiedPrincipal:
    """所有工作区写操作要求同源自定义请求头，避免跨站表单提交。"""
    if request.method != "GET" and request.headers.get("X-Workspace-Request") != "1":
        raise HTTPException(403, "A workspace request header is required")
    from ..business_workspace import business_owner

    if business := business_owner(request):
        return business
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Open the workspace session first")
    verified = principal(token)
    fixed_subject = local_subject(request)
    if fixed_subject and verified.subject != fixed_subject:
        raise HTTPException(401, "Reopen the configured local workspace session")
    return verified
