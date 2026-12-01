# -*- coding: utf-8 -*-
# @Time    : 2026/11/30 17:43
# @Author  : Codex
# @File    : test_business_workspace.py
"""业务 UI 的实际会话、跨企业隔离、退出及正式 API 数据回读。"""

from copy import deepcopy
import time
from uuid import uuid4

from fastapi import Depends
from fastapi.testclient import TestClient
import pytest

from modarchitect.api import create_app
from modarchitect import business_workspace as access
from modarchitect.collection_workspace import issue_ticket
from modarchitect.contracts.research.drafts import draft_file
from modarchitect.runtime.workspace import owner
from test_design_api import SELECTION, fit_file, live_design_api as live_design_api

BASE = "/api/v1/workspace/business-session"
KEY = "isolated-business-ui-key-" * 3
WRITE = {"X-Workspace-Request": "1"}
LOGIN = {**WRITE, "X-Modarchitect-Api-Key": KEY}
SCOPE = {"provider_name": "business-ui-test", "company_id": "17"}


@pytest.fixture
def app(monkeypatch):
    """仅新增身份观察端点，不替换实际认证或签名规则。"""
    monkeypatch.delenv("MODARCHITECT_LOCAL_WORKSPACE_SUBJECT", raising=False)
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "isolated-business-ui-session-" * 3)
    application = create_app(api_key=KEY, authentication_mode="api_key")

    @application.get("/test/identity")
    def identity(principal=Depends(owner)):
        """观察原工作区依赖采用的真实主体。"""
        return {"company": principal.company.company_id, "source": principal.company.source, "subject": principal.subject}

    @application.post("/test/ticket")
    def ticket(principal=Depends(owner)):
        """沿真实单研究票签发和兑换验证身份切换。"""
        return issue_ticket(principal, uuid4(), "manage")

    return application


def test_business_identity_is_shared_between_browsers_and_logout_restores_personal(app):
    """两个浏览器用同企业声明采用同一 API 主体，退出恢复原个人空间。"""
    with TestClient(app, base_url="https://testserver") as first, TestClient(app, base_url="https://testserver") as second:
        personal = first.get("/api/v1/workspace/session").json()["workspace"]
        assert first.get(BASE).json() == {"authorized": False}
        result = first.post(BASE, headers=LOGIN, json=SCOPE)
        assert result.status_code == 200, result.text
        assert "HttpOnly" in result.headers["set-cookie"] and "Secure" in result.headers["set-cookie"]
        assert result.headers["Cache-Control"] == "no-store"
        assert KEY not in result.text and KEY not in first.cookies.get(access.COOKIE)
        assert second.post(BASE, headers=LOGIN, json=SCOPE).status_code == 200
        expected = {"company": 17, "source": SCOPE["provider_name"], "subject": "business_api"}
        assert first.get("/test/identity").json() == second.get("/test/identity").json() == expected
        assert first.get("/api/v1/workspace/session").json()["data_scope"] == "business"
        assert first.get("/api/v1/workspace/research-applications/access").json()["mode"] == "business_direct"
        assert first.delete(BASE, headers=WRITE).status_code == 200
        assert first.get("/api/v1/workspace/session").json()["workspace"] == personal
        assert second.get(BASE).json()["authorized"] is True


@pytest.mark.parametrize(("headers", "scope", "status"), [
    (WRITE, SCOPE, 401), ({**WRITE, "X-Modarchitect-Api-Key": "wrong"}, SCOPE, 401),
    ({"X-Modarchitect-Api-Key": KEY}, SCOPE, 403),
    (LOGIN, {**SCOPE, "company_id": True}, 422), (LOGIN, {**SCOPE, "company_id": "0"}, 422),
    (LOGIN, {"company_id": "17"}, 422), (LOGIN, {**SCOPE, "provider_name": "modarchitect_workspace"}, 422),
])
def test_invalid_login_does_not_replace_existing_identity(app, headers, scope, status):
    """失败兑换不覆盖当前已验证的企业身份。"""
    with TestClient(app) as client:
        client.post(BASE, headers=LOGIN, json=SCOPE).raise_for_status()
        token = client.cookies.get(access.COOKIE)
        assert client.post(BASE, headers=headers, json=scope).status_code == status
        assert client.cookies.get(access.COOKIE) == token


def test_company_identifiers_keep_full_integer_precision(app):
    """浏览器用十进制文本传递超过安全整数的合法企业编号。"""
    with TestClient(app) as client:
        result = client.post(BASE, headers=LOGIN, json={**SCOPE, "company_id": "9223372036854775806"})
        assert result.status_code == 200 and result.json()["company_id"] == "9223372036854775806"
        assert client.get("/test/identity").json()["company"] == 9223372036854775806


def test_browser_cache_identity_includes_company_scope(app):
    """不同企业不共用前端草稿缓存身份，同一企业重新授权保持稳定。"""
    with TestClient(app) as client:
        client.post(BASE, headers=LOGIN, json=SCOPE).raise_for_status()
        original = client.get("/api/v1/workspace/session").json()["workspace"]
        client.post(BASE, headers=LOGIN, json={**SCOPE, "company_id": "18"}).raise_for_status()
        assert client.get("/api/v1/workspace/session").json()["workspace"] != original
        client.post(BASE, headers=LOGIN, json=SCOPE).raise_for_status()
        assert client.get("/api/v1/workspace/session").json()["workspace"] == original


def test_proxy_prefix_and_delegation_mode_do_not_expand_cookie_scope(app):
    """代理部署将会话限定到本应用路径，历史委托模式不接受服务 Key 兑换。"""
    application = create_app(api_key=KEY, authentication_mode="api_key", proxy_prefix="/modarchitect")
    with TestClient(application, base_url="https://testserver") as client:
        result = client.post(BASE, headers={**LOGIN, "X-Forwarded-Prefix": "/modarchitect"}, json=SCOPE)
        assert result.status_code == 200, result.text
        assert "Path=/modarchitect" in result.headers["set-cookie"]
        result = client.delete(BASE, headers={**WRITE, "X-Forwarded-Prefix": "/modarchitect"})
        assert "Path=/modarchitect" in result.headers["set-cookie"]
        application.state.authentication_mode = "delegation"
        assert client.post(BASE, headers=LOGIN, json=SCOPE).status_code == 503


@pytest.mark.parametrize("failure", ["forged", "expired", "rotated"])
def test_invalid_business_session_cannot_fall_back_to_personal(app, monkeypatch, failure):
    """过期、伪造及 Key 轮换均拒绝读取，退出动作仍可恢复原个人身份。"""
    with TestClient(app) as client:
        personal = client.get("/api/v1/workspace/session").json()["workspace"]
        client.post(BASE, headers=LOGIN, json=SCOPE).raise_for_status()
        if failure == "forged":
            client.cookies.set(access.COOKIE, "forged.invalid", domain="testserver.local", path="/")
        elif failure == "expired":
            future = time.time() + access.MAX_AGE + 1
            monkeypatch.setattr(access.time, "time", lambda: future)
        else:
            app.state.api_key = "rotated-business-key"
        assert client.get("/test/identity").status_code == 401
        assert client.get("/api/v1/workspace/session").status_code == 401
        assert client.delete(BASE).status_code == 403
        assert client.delete(BASE, headers=WRITE).status_code == 200
        assert client.get("/api/v1/workspace/session").json()["workspace"] == personal


def test_page_session_is_invalid_after_scope_switch_and_logout(app):
    """路径隔离的详情 Cookie 无须发送给退出接口，也能在身份切换后失效。"""
    with TestClient(app) as client:
        client.post(BASE, headers=LOGIN, json=SCOPE).raise_for_status()
        ticket = client.post("/test/ticket", headers=WRITE).raise_for_status().json()
        client.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"}, json={"ticket": ticket["ticket"]}).raise_for_status()
        page = "/api/v1/collection-workspace/studies/" + ticket["study_id"] + "/session"
        assert client.get(page).status_code == 200
        client.post(BASE, headers=LOGIN, json={**SCOPE, "company_id": "18"}).raise_for_status()
        assert client.get(page).status_code == 401
        client.post(BASE, headers=LOGIN, json=SCOPE).raise_for_status()
        assert client.get(page).status_code == 401
        ticket = client.post("/test/ticket", headers=WRITE).raise_for_status().json()
        client.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"}, json={"ticket": ticket["ticket"]}).raise_for_status()
        page = "/api/v1/collection-workspace/studies/" + ticket["study_id"] + "/session"
        assert client.get(page).status_code == 200
        client.delete(BASE, headers=WRITE).raise_for_status()
        assert client.get(page).status_code == 401


def test_business_api_saved_plan_is_visible_in_ui_only_in_same_company(live_design_api, monkeypatch):
    """真实隔离数据库验证正式保存与 UI 共用主体，切换企业及退出不能越权。"""
    client, _ = live_design_api
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "isolated-business-ui-session-" * 3)
    client.app.state.authentication_mode = "api_key"
    client.app.state.api_key = KEY
    scope = {"provider_name": SCOPE["provider_name"], "company_id": 17}
    configuration = draft_file(deepcopy(fit_file()["definition"]))
    response = client.post("/api/v1/research/design-saves", headers={"X-Modarchitect-Api-Key": KEY, "Idempotency-Key": str(uuid4())},
                           json={**scope, "configuration": configuration})
    assert response.status_code == 200, response.text
    saved = response.json()
    client.get("/api/v1/workspace/session").raise_for_status()
    plan = "/api/v1/workspace/plans/" + saved["design_id"]
    assert client.get(plan).status_code == 404
    client.post(BASE, headers=LOGIN, json=SCOPE).raise_for_status()
    assert client.get(plan).raise_for_status().json()["configuration"]["definition"] == configuration["definition"]
    rows = client.get("/api/v1/workspace/research-plans").raise_for_status().json()["items"]
    assert saved["design_id"] in {row["design_id"] for row in rows}
    version = client.post("/api/v1/research/design-drafts/" + saved["design_id"] + "/publish", params=scope,
                          headers={"X-Modarchitect-Api-Key": KEY}, json={"expected_revision": saved["revision"]}).raise_for_status().json()
    study = client.post("/api/v1/research/studies", params=scope,
                        headers={"X-Modarchitect-Api-Key": KEY, "Idempotency-Key": str(uuid4())},
                        json={"design_version_id": version["design_version_id"], "observation_start": "2025-04-01", "observation_end": "2025-04-30",
                              "fields": {"selection": SELECTION, "field_refs": ["field-a"]}, "point_refs": ["field-a-point"]}).raise_for_status().json()
    studies = client.get("/api/v1/workspace/research-applications").raise_for_status().json()["items"]
    assert study["study_id"] in {row["study_id"] for row in studies}
    opened = client.post("/api/v1/workspace/research-applications/studies/" + study["study_id"] + "/open?view=training", headers=WRITE).raise_for_status().json()
    client.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"}, json={"ticket": opened["ticket"]}).raise_for_status()
    page = "/api/v1/collection-workspace/studies/" + study["study_id"] + "/session"
    assert client.get(page).status_code == 200
    client.post(BASE, headers=LOGIN, json={**SCOPE, "company_id": "18"}).raise_for_status()
    assert client.get(plan).status_code == 404
    assert client.get(page).status_code == 401
    assert client.get("/api/v1/workspace/research-applications").json()["items"] == []
    client.delete(BASE, headers=WRITE).raise_for_status()
    assert client.get(plan).status_code == 404
