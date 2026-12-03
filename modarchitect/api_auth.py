# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:05
# @Author  : Codex
# @File    : api_auth.py
"""业务 API Key 校验和本地私有地址模拟判定原语。"""

from ipaddress import ip_address
import os
from secrets import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader

api_key_header = APIKeyHeader(
    name="X-Modarchitect-Api-Key",
    scheme_name="ModarchitectApiKey",
    auto_error=False,
)


def require_key(
    request: Request,
    key: Annotated[str | None, Depends(api_key_header)] = None,
) -> None:
    """验证接入方业务凭据，部署缺少凭据时关闭业务入口。"""
    configured = request.app.state.api_key
    if request.app.state.authentication_mode == "delegation" and key is None:
        key = request.headers.get("X-MLGrowth-Business-Key")
    if not configured:
        raise HTTPException(503, "Research business access is not configured")
    if not key or not compare_digest(configured.encode("utf-8"), key.encode("utf-8")):
        raise HTTPException(401, "Research business credential is invalid")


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
