# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 21:15
# @Author  : Codex
# @File    : workspace.py
"""为独立项目的自有数据工作区签发和核验持久 Cookie。"""

import hashlib
import hmac
import os
import re
import time
from uuid import uuid4

from fastapi import HTTPException, Request, Response

from ..api_auth import local_simulation as local_simulation
from ..contracts.enterprise.identity import VerifiedPrincipal
from ..ui_claims import COOKIE, MAX_AGE, principal as _principal, signing_key


def principal(token: str) -> VerifiedPrincipal:
    """复用共享核验原语并沿用本模块时钟，保持时间替换测试兼容。"""
    return _principal(token, now_ts=time.time())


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
