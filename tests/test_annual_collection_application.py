# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 22:19
# @Author  : Codex
# @File    : test_annual_collection_application.py
"""共享月日窗口经真实API、隔离数据库和封存日历的闭环验收。"""

from copy import deepcopy
from datetime import date
from uuid import uuid4

import httpx
import pytest

from modarchitect.crop_growth_stages import CropGrowthStages
from modarchitect.system_inputs import configure_input
from test_annual_collection_schedule import variety_boundary
from test_collection_tasks_api import maize as maize
from test_design_api import live_design_api as live_design_api
from test_direct_business_application import direct as direct, preview_and_bind
from test_research_application_portal import BASE, WRITE, portal as portal


def publish_annual(client, saved, body, windows, stages=None):
    """显式另存新共享周期版本，原绝对日期方案继续可读。"""
    definition = deepcopy(saved["configuration"]["definition"])
    definition["observation_windows"] = windows
    for row in definition["collection_plan"]:
        row.pop("execution_window", None)
        row["interval_days"] = 5
        if stages:
            row["growth_stages"] = stages
    saved = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": definition}).raise_for_status().json()
    version = client.post("/api/v1/workspace/plans/" + saved["design_id"] + "/publish", headers=WRITE, json={"expected_revision": saved["revision"]}).raise_for_status().json()
    return saved, {**body, "design_id": saved["design_id"], "design_version_id": version["design_version_id"]}


def test_annual_preview_and_calendar_match_and_keep_legacy(direct):
    """不连续观察窗口预览零写入，正式下达成员相同，旧方案绝对日期不改变。"""
    client, original, _, body = direct
    windows = [{"start_month_day": "04-01", "end_month_day": "04-06"}, {"start_month_day": "04-10", "end_month_day": "04-15"}]
    saved, body = publish_annual(client, original, body, windows)
    required, payload = preview_and_bind(client, saved, body)
    assert all(len(rule["execution_windows"]) == 2 for rule in required["manual_rules"])
    path = BASE + "/plans/" + saved["design_id"]
    preview = client.post(path + "/collection-preview", headers=WRITE, json=payload).raise_for_status().json()
    assert preview["total"] == 8 and preview["creates_records"] is False
    assert {row["business_date"] for row in preview["items"]} == {"2025-04-01", "2025-04-06", "2025-04-10", "2025-04-15"}
    assert client.get(BASE).json()["items"] == []
    payload["preview_sha256"] = preview["preview_sha256"]
    headers = {**WRITE, "Idempotency-Key": str(uuid4())}
    response = client.post(path + "/activate", headers=headers, json=payload).raise_for_status().json()
    assert response["application"]["settings_json"]["occurrence_count"] == 8
    assert client.post(path + "/activate", headers=headers, json=payload).json()["study"]["study_id"] == response["study"]["study_id"]
    old = client.get("/api/v1/workspace/plans/" + original["design_id"]).json()["configuration"]["definition"]
    assert "observation_windows" not in old and old["collection_plan"][0]["execution_window"]["start_date"] == "2025-04-01"


@pytest.mark.parametrize("month", ["02", "09"])
def test_nonoverlapping_annual_period_rejects_preview_and_direct_activation(direct, month):
    """观察窗口完全在真实种植周期前或后时，绕过预览也不能下达空实施。"""
    client, original, _, body = direct
    _, old_payload = preview_and_bind(client, original, body)
    saved, body = publish_annual(client, original, body, [{"start_month_day": month + "-01", "end_month_day": month + "-28"}])
    path = BASE + "/plans/" + saved["design_id"]
    for action, payload in [("preview", body), ("activate", {**old_payload, "study": body})]:
        response = client.post(path + "/" + action, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload)
        assert response.status_code == 422 and "没有交集" in response.json()["detail"], response.text
    assert client.get(BASE).json()["items"] == []


def test_reference_stages_freeze_and_replay_without_upstream(direct, monkeypatch):
    """真实规则从预计阶段起日展开，重试只读封存版本，上游失联不会重排已下达任务。"""
    client, original, _, body = direct
    template, _ = variety_boundary(monkeypatch, "maize")
    catalog = CropGrowthStages(crop_code="maize", status="approved", template_sha256=template["template_sha256"],
                              items=template["stages"]["crop_observation_stages"])
    monkeypatch.setattr("modarchitect.collection_catalog.read_crop_growth_stages", lambda crop: catalog)
    selected = {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]}
    saved, body = publish_annual(client, original, body, [{"start_month_day": "04-01", "end_month_day": "05-04"}], selected)
    required, payload = preview_and_bind(client, saved, body)
    assert required["variety_stage_schedule"]["stages"][2]["start_date"] == "2025-04-24"
    path = BASE + "/plans/" + saved["design_id"]
    preview = client.post(path + "/collection-preview", headers=WRITE, json=payload).raise_for_status().json()
    assert {row["business_date"] for row in preview["items"]} == {"2025-04-24", "2025-04-29", "2025-05-04"}
    assert all(not row["requires_stage_confirmation"] and row["expected_stages"][0]["code"] == "organ_growth" for row in preview["items"])
    payload["preview_sha256"] = preview["preview_sha256"]
    headers = {**WRITE, "Idempotency-Key": str(uuid4())}
    result = client.post(path + "/activate", headers=headers, json=payload).raise_for_status().json()

    def unavailable(*args, **kwargs):
        """已封存任务重放不再访问远端品种接口。"""
        pytest.fail("Frozen implementation must not reread variety durations")

    monkeypatch.setattr(httpx, "get", unavailable)
    repeated = client.post(path + "/activate", headers=headers, json=payload).raise_for_status().json()
    assert repeated["study"]["study_id"] == result["study"]["study_id"]
    changed = deepcopy(payload)
    changed["study"]["sowing_date"] = "2025-04-02"
    assert client.post(path + "/activate", headers=headers, json=changed).status_code == 409
    monkeypatch.delenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION")
    assert client.post(path + "/activate", headers=headers, json=payload).status_code == 401


def test_missing_variety_duration_blocks_before_writes(direct, monkeypatch):
    """品种没有阶段时长，保留计划可设计但禁止生成虚假任务。"""
    client, original, _, body = direct
    template, registration = variety_boundary(monkeypatch, "maize")
    monkeypatch.setattr("modarchitect.collection_catalog.read_crop_growth_stages", lambda crop: CropGrowthStages(
        crop_code=crop, status="approved", template_sha256=template["template_sha256"], items=template["stages"]["crop_observation_stages"]))
    saved, body = publish_annual(client, original, body, [{"start_month_day": "01-01", "end_month_day": "12-31"}],
                                {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]})
    registration.pop("stage_durations_days")
    response = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body)
    assert response.status_code == 422
    assert client.get(BASE).json()["items"] == []


@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("platform", [False, True])
def test_automatic_and_manual_windows_share_dates_and_enforce_source_scope(direct, monkeypatch, selected, platform):
    """自动项与人工项使用同一交集；历史日值次日获取，间隙取数不能绕过计划。"""
    client, original, _, body = direct
    original = deepcopy(original)
    definition = original["configuration"]["definition"]
    if platform:
        definition["collection_timing"] = {"version": "1.0", "manual_interval_days": 5}
    weather = configure_input("variable_source:precipitation_daily@1.0.0", {})
    definition["variables"].append(weather["variable"])
    definition["collection_requirements"].append(weather["requirement"])
    definition["report"] = {"summaries": [{"variable_code": "precipitation_daily", "operation": "mean", "period": "week"}]}
    item = client.post("/api/v1/model-center/collection-items/resolve", json={"crop_code": "maize", "indicators": [
        {"key": "variable_source:precipitation_daily@1.0.0", "source_binding": weather["requirement"]["catalog_binding"]}
    ]}).raise_for_status().json()["categories"][0]["items"][0]
    definition["collection_plan"].append({"item_code": item["item_code"], "item_version": item["item_version"], "local_time": "06:00"})
    body = deepcopy(body)
    body["collection_locations"].append({"item_code": item["item_code"], "item_version": item["item_version"], "point_refs": []})
    stages = None
    if selected:
        template, _ = variety_boundary(monkeypatch, "maize")
        monkeypatch.setattr("modarchitect.collection_catalog.read_crop_growth_stages", lambda crop: CropGrowthStages(
            crop_code=crop, status="approved", template_sha256=template["template_sha256"], items=template["stages"]["crop_observation_stages"]))
        stages = {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]}
    windows = [{"start_month_day": "04-24", "end_month_day": "04-29"}, {"start_month_day": "05-04", "end_month_day": "05-09"}]
    saved, body = publish_annual(client, original, body, windows, stages)
    required, payload = preview_and_bind(client, saved, body)
    path = BASE + "/plans/" + saved["design_id"]
    preview = client.post(path + "/collection-preview", headers=WRITE, json=payload).raise_for_status().json()
    assert (preview["manual_count"], preview["automatic_count"]) == (8, 12 if platform else 4)
    dates = {"2025-04-24", "2025-04-29", "2025-05-04", "2025-05-09"}
    if platform:
        dates = {date(2025, 4, day).isoformat() for day in range(24, 30)} | {date(2025, 5, day).isoformat() for day in range(4, 10)}
    assert {row["business_date"] for row in preview["items"] if row["kind"] == "automatic"} == dates
    assert all(row["scheduled_at"].endswith("T02:00:00+08:00" if platform else "T06:00:00+08:00") and date.fromisoformat(row["scheduled_at"][:10]).toordinal() == date.fromisoformat(row["business_date"]).toordinal() + 1
               for row in preview["items"] if row["kind"] == "automatic")
    payload["preview_sha256"] = preview["preview_sha256"]
    result = client.post(path + "/activate", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload).raise_for_status().json()
    assert result["application"]["settings_json"]["occurrence_count"] == (20 if platform else 12)
    check = client.app.state.design_service.check_source_collection_window
    plan = saved["configuration"]["definition"]
    context = {"variety_stage_schedule": required.get("variety_stage_schedule")}
    check(plan, (), date(2025, 4, 24), date(2025, 4, 24), context=context)
    with pytest.raises(ValueError, match="observation windows"):
        check(plan, (), date(2025, 4, 29), date(2025, 5, 4), context=context)


def test_unavailable_registration_is_explained_without_exposing_upstream(direct, monkeypatch):
    """缺品种登记返回可处理提示，响应不包含地址、密钥或上游正文。"""
    client, original, _, body = direct
    template, _ = variety_boundary(monkeypatch, "maize")
    monkeypatch.setattr("modarchitect.collection_catalog.read_crop_growth_stages", lambda crop: CropGrowthStages(
        crop_code=crop, status="approved", template_sha256=template["template_sha256"], items=template["stages"]["crop_observation_stages"]))
    saved, body = publish_annual(client, original, body, [{"start_month_day": "01-01", "end_month_day": "12-31"}],
                                {"mode": "selected", "template_sha256": template["template_sha256"], "stage_codes": ["organ_growth"]})
    monkeypatch.setattr(httpx, "get", lambda url, **kwargs: httpx.Response(404, text="private upstream diagnostic", request=httpx.Request("GET", url)))
    response = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body)
    assert response.status_code == 422 and "不存在该作物品种" in response.json()["detail"]
    assert "private" not in response.text and "http" not in response.text
    assert client.get(BASE).json()["items"] == []


def test_annual_and_absolute_windows_cannot_be_published_together(direct):
    """草稿可暂存待修改内容，混用日期语义不能发布，也不改原研究版本。"""
    client, original, _, _ = direct
    definition = deepcopy(original["configuration"]["definition"])
    definition["observation_windows"] = [{"start_month_day": "04-01", "end_month_day": "04-20"}]
    result = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": definition})
    draft = result.raise_for_status().json()
    rejected = client.post("/api/v1/workspace/plans/" + draft["design_id"] + "/publish", headers=WRITE, json={"expected_revision": draft["revision"]})
    assert rejected.status_code == 422 and "cannot coexist" in rejected.text
    assert client.get("/api/v1/workspace/plans/" + original["design_id"]).json()["configuration_sha256"] == original["configuration_sha256"]
