# -*- coding: utf-8 -*-
# @Time    : 2026/11/30 15:53
# @Author  : Codex
# @File    : test_collection_worker.py
"""核对日历Worker的空巡检、慢批次、分页和结果未知边界。"""

import json

from fastapi.testclient import TestClient
import httpx
import pytest

from modarchitect.runtime import worker


@pytest.fixture
def calendar_worker(monkeypatch):
    """隔离凭据和内部HTTP传输，不访问生产服务。"""
    key = "isolated-calendar-key-00000000000000000000"
    monkeypatch.setenv("MODARCHITECT_COLLECTION_TRIGGER_KEY", key)
    return TestClient(worker.app, raise_server_exceptions=False), {"X-Collection-Trigger-Key": key}


def install_transport(monkeypatch, handler):
    """仅替换Worker到研究API的网络边界。"""
    monkeypatch.setattr(worker, "api_client", lambda: httpx.Client(
        base_url="http://isolated-api.invalid", timeout=20, transport=httpx.MockTransport(handler)))


def test_empty_calendar_completes_without_training(calendar_worker, monkeypatch):
    """确认无研究或任务为成功，而非通过吞掉错误伪造成功。"""
    client, headers = calendar_worker
    install_transport(monkeypatch, lambda request: httpx.Response(200, json={
        "done": True, "items": [], "next_after_study_id": None}))
    result = client.post("/collection-tick", headers=headers, json={"scheduler_instance_id": "42", "purpose": "maintenance"})
    assert result.status_code == 200
    assert result.json() == {"status": "completed", "batches": 0}


def test_maintenance_has_a_bounded_budget_for_slow_valid_batches(calendar_worker, monkeypatch):
    """真实客户端的超时扩展必须允许40秒批次，不能继续受20秒截断。"""
    client, headers = calendar_worker

    def respond(request):
        """按HTTPX传给传输层的实际预算模拟本次慢响应。"""
        budget = request.extensions["timeout"]
        assert budget["connect"] <= 20 and budget["write"] <= 20 and budget["pool"] <= 20
        if budget["read"] < 40:
            raise httpx.ReadTimeout("Simulated 40-second maintenance batch", request=request)
        assert budget["read"] <= 1800
        return httpx.Response(200, json={"done": True, "items": [], "next_after_study_id": None})

    install_transport(monkeypatch, respond)
    result = client.post("/collection-tick", headers=headers, json={"scheduler_instance_id": "42", "purpose": "maintenance"})
    assert result.status_code == 200


def test_timed_out_page_is_unknown_and_is_not_blindly_retried(calendar_worker, monkeypatch):
    """已完成前页后丢失响应，保留准确游标并拒绝伪造完成或再次POST。"""
    client, headers = calendar_worker
    seen = []
    study = "10000000-0000-4000-8000-000000000001"

    def respond(request):
        """首个分页完成，第二页模拟回执超时。"""
        seen.append(json.loads(request.content))
        if len(seen) == 1:
            return httpx.Response(200, json={"done": False, "items": [{"study_id": study, "status": "advanced"}],
                                                   "next_after_study_id": study})
        raise httpx.ReadTimeout("Simulated missing maintenance receipt", request=request)

    install_transport(monkeypatch, respond)
    result = client.post("/collection-tick", headers=headers, json={"scheduler_instance_id": "42", "purpose": "maintenance"})
    assert result.status_code == 504
    assert result.json()["detail"] == {"code": "collection_tick_result_unknown", "scheduler_instance_id": "42",
                                       "purpose": "maintenance", "after_study_id": study}
    assert len(seen) == 2 and seen[0]["after_study_id"] is None and seen[1]["after_study_id"] == study


def test_upstream_error_is_not_reported_as_empty_success(calendar_worker, monkeypatch):
    """真实API错误仍拒绝完成，不能统一转换成没有待办。"""
    client, headers = calendar_worker
    install_transport(monkeypatch, lambda request: httpx.Response(500, text="Simulated upstream failure"))
    result = client.post("/collection-tick", headers=headers, json={"scheduler_instance_id": "42", "purpose": "maintenance"})
    assert result.status_code == 500


@pytest.mark.parametrize("status", ["blocked", "superseded"])
def test_overview_continues_after_one_unpublished_study(calendar_worker, monkeypatch, status):
    """保留首个失败，下一研究仍被处理。整批不能误报成功。"""
    client, headers = calendar_worker
    cursors = [None, "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002"]
    seen = []

    def page(request):
        """海豚实例号贯穿所有页。"""
        body = json.loads(request.content)
        assert body["purpose"] == "overview" and body["scheduler_instance_id"] == "42"
        assert request.extensions["timeout"]["read"] == 900
        seen.append(body["after_study_id"])
        index = len(seen)
        done = index == len(cursors)
        return httpx.Response(200, json={
            "done": done, "next_after_study_id": None if done else cursors[index],
            "items": [] if done else [{"status": status if index == 1 else "published"}],
        })

    install_transport(monkeypatch, page)
    result = client.post("/collection-tick", headers=headers, json={"scheduler_instance_id": "42", "purpose": "overview"})
    assert seen == cursors
    assert result.status_code == 409
    assert result.json()["detail"] == {"code": "overview_incomplete", "batches": 2, "blocked": 1}
