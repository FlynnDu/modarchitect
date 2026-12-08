# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:00
# @Author  : Codex
# @File    : test_collector_workspace.py
"""人员日历真实HTTP授权：可信后端短票、企业/人员范围、只读权限及防越权。"""

from uuid import uuid4

import pytest

from batch_shared_fixtures import research_client as research_client, SCOPE, post
from test_shared_collection_jobs import implement, jobs

PAGE = "/api/v1/collector-workspace"
PAGE_HEADERS = {"X-Collection-Request": "1"}


def exchange(client, monkeypatch, *, person="C1", access="manage"):
    """测试密钥只用于页面签名，业务服务Key不传给页面。"""
    monkeypatch.setenv(
        "MODARCHITECT_COLLECTION_SESSION_KEY",
        "isolated-collector-session-key-1234567890",
    )
    ticket = (
        post(client, "/collector-access", {"collector_ref": person, "access": access})
        .raise_for_status()
        .json()
    )
    response = client.post(
        PAGE + "/sessions", headers=PAGE_HEADERS, json={"ticket": ticket["ticket"]}
    )
    assert response.status_code == 200, response.text
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "Path=/api/v1/collector-workspace" in cookie
    return ticket


def test_collector_session_lists_all_own_studies_and_cannot_switch_actor(
    research_client, monkeypatch
):
    """同人两方案在本人日历合并；改查询参数、作业UUID不能切换为另一个人。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first, second = implement(client, site=site), implement(client, site=site)
    other = implement(client, site=site, collector="C2")
    unauthorized = client.get(
        PAGE + "/jobs", params={"start_date": "2025-04-01", "end_date": "2025-04-12"}
    )
    assert unauthorized.status_code == 401
    exchange(client, monkeypatch)
    assert client.get(PAGE + "/session").json()["collector_ref"] == "C1"
    response = client.get(
        PAGE + "/jobs",
        params={
            "start_date": "2025-04-01",
            "end_date": "2025-04-12",
            "site_id": site,
            "collector_ref": "C2",
            "company_id": 2,
        },
    )
    assert response.status_code == 200, response.text
    rows = response.json()["items"]
    assert len(rows) == 24
    assert all(
        {member["study_id"] for member in row["members"]} == {first, second}
        for row in rows
    )
    other_job = next(
        row
        for row in jobs(client, "C2", site=site)
        if any(member["study_id"] == other for member in row["members"])
    )
    assert client.get(PAGE + "/jobs/" + other_job["job_id"]).status_code == 404


@pytest.mark.parametrize("permission", ["read", "missing_write_header"])
def test_collector_submission_requires_explicit_management_permission(
    research_client, monkeypatch, permission
):
    """只读票据或缺同源写头不能写入，即使表单内容和作业ID都合法。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    job = jobs(client, site=site)[0]
    exchange(client, monkeypatch, access="read" if permission == "read" else "manage")
    field, contract = next(iter(job["form"]["fields"].items()))
    payload = {
        "revision_sha256": job["revision_sha256"],
        "observations": [
            {
                "record_ref": "SIMULATED-READONLY",
                "observed_on": job["window"]["start_date"],
                "measurements": {field: {"value": 2.0, "unit": contract["unit"]}},
            }
        ],
    }
    response = client.post(
        PAGE + "/jobs/" + job["job_id"] + "/submission",
        json=payload,
        headers={
            "Idempotency-Key": str(uuid4()),
            **(PAGE_HEADERS if permission == "read" else {}),
        },
    )
    assert response.status_code == 403, response.text
    assert client.get(PAGE + "/jobs/" + job["job_id"]).json()["status"] == "pending"


def test_single_study_ticket_cannot_be_exchanged_for_person_calendar(
    research_client, monkeypatch
):
    """签名有效也必须核用途，旧单研究票据不能扩权为人员的全部研究。"""
    from modarchitect.collection_workspace import issue_ticket
    from modarchitect.persistence.base import internal_principal
    from uuid import UUID

    client = research_client
    site = 1000 + uuid4().int % 1000000
    study = implement(client, site=site)
    monkeypatch.setenv(
        "MODARCHITECT_COLLECTION_SESSION_KEY",
        "isolated-collector-session-key-1234567890",
    )
    owner = internal_principal(
        {"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"}
    )
    old = issue_ticket(owner, UUID(study), "manage")
    response = client.post(
        PAGE + "/sessions", headers=PAGE_HEADERS, json={"ticket": old["ticket"]}
    )
    assert response.status_code == 401


def test_expired_or_tampered_collector_ticket_is_rejected(research_client, monkeypatch):
    """有效签名、准确用途和未过期必须同时成立。"""
    import time

    client = research_client
    monkeypatch.setenv(
        "MODARCHITECT_COLLECTION_SESSION_KEY",
        "isolated-collector-session-key-1234567890",
    )
    ticket = (
        post(client, "/collector-access", {"collector_ref": "C1", "access": "manage"})
        .raise_for_status()
        .json()["ticket"]
    )
    tampered = ticket[:-1] + ("0" if ticket[-1] != "0" else "1")
    assert (
        client.post(
            PAGE + "/sessions", headers=PAGE_HEADERS, json={"ticket": tampered}
        ).status_code
        == 401
    )
    now = time.time()
    monkeypatch.setattr("modarchitect.ui_claims.time.time", lambda: now + 121)
    assert (
        client.post(
            PAGE + "/sessions", headers=PAGE_HEADERS, json={"ticket": ticket}
        ).status_code
        == 401
    )
