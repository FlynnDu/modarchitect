# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:05
# @Author  : Codex
# @File    : ui_claims.py
"""工作区 Cookie 与短期页面会话声明的签名和核验原语。"""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import re
import time

from fastapi import HTTPException

from .contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal

COOKIE = "modarchitect_workspace"
MAX_AGE = 365 * 24 * 60 * 60


def signing_key() -> bytes:
    """签名密钥只来自部署环境，缺配置时关闭工作区入口。"""
    key = os.getenv("MODARCHITECT_WORKSPACE_KEY", "")
    if len(key) < 32:
        raise HTTPException(503, "Workspace identity is not configured")
    return key.encode("utf-8")


def principal(token: str, *, now_ts: float | None = None) -> VerifiedPrincipal:
    """核对服务器签名和期限后形成仅属本地工作区的可信主体。"""
    current_ts = time.time() if now_ts is None else now_ts
    try:
        subject, issued, signature = token.split(".")
        message = (subject + "." + issued).encode("ascii")
        expected = hmac.new(signing_key(), message, hashlib.sha256).hexdigest()
        if (
            not re.fullmatch(r"[a-f0-9]{32}", subject)
            or not hmac.compare_digest(signature, expected)
            or not 0 <= current_ts - int(issued) < MAX_AGE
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
