# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 15:39
# @Author  : Codex
# @File    : test_research_application_portal.py
"""工作区方案列表、企业短票、采用及批量下达的真实数据库正反例。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from uuid import uuid4

import httpx
import pytest

from test_collection_tasks_api import maize as maize
from test_design_api import AUTH, SELECTION, live_design_api as live_design_api
from test_four_crop_acceptance import adopt_methods, approved_fixture, organ_case
from test_growth_research_catalog import confirm_template_collection
from test_milestone_acceptance import _profiles
from test_research_runtime import profiles_file

BASE = "/api/v1/workspace/research-applications"
WRITE = {"X-Workspace-Request": "1"}


@pytest.fixture
def portal(maize, monkeypatch, tmp_path):
    """只模拟未提供的业务/审核边界，所有原保存、授权、采集与日历执行真实代码。"""
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "portal-workspace-test-" * 3)
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "portal-application-test-" * 3)
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    plan, _ = organ_case("maize")
    [method] = [row for row in _profiles(maize) if row["component"] == {"code": "random_forest_training", "revision": 2}]
    [configured] = adopt_methods(maize, [{"id": "portal-test", "definition": plan}], [method])
    plan = configured["definition"]
    confirm_template_collection(maize, plan)
    for item in plan["collection_plan"]:
        item.update(interval_days=1, local_time="09:00")
    approved_fixture(monkeypatch, "maize", plan)
    maize.get("/api/v1/workspace/session").raise_for_status()
    saved = maize.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan}).raise_for_status().json()
    version = maize.post("/api/v1/workspace/plans/" + saved["design_id"] + "/publish", headers=WRITE, json={"expected_revision": saved["revision"]}).raise_for_status().json()
    grant = {"evidence_kind": "engineering_simulation", "selection": {**SELECTION, "crop_code": "maize"},
             "field_assignments": [{"field_ref": field, "crop_code": "maize", "season_ref": "season", "variety_no": "simulated-maize", "collectors": [{"ref": "collector", "name": "模拟采集员"}]} for field in ("field-a", "field-b")]}
    return maize, saved, version, grant


def authorize(client, grant):
    """服务Key仅在业务端签发，浏览器只兑换短票。"""
    ticket = client.post("/api/v1/research/application-access", headers=AUTH, json=grant).raise_for_status().json()
    response = client.post(BASE + "/access", headers=WRITE, json={"ticket": ticket["ticket"]}).raise_for_status()
    assert "HttpOnly" in response.headers["set-cookie"]
    return ticket


def application_request(client, saved, version):
    """从真实预检合同生成全部选中位置的绑定，不猜规则代码。"""
    study = {"design_version_id": version["design_version_id"], "observation_start": "2025-04-01", "observation_end": "2025-04-20",
             "fields": {"selection": {**SELECTION, "crop_code": "maize"}, "field_refs": ["field-a", "field-b"]},
             "point_refs": ["field-a-point", "field-b-point"]}
    required = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=study).raise_for_status().json()
    bindings = []
    for rule in required["manual_rules"]:
        for field in required["objects"]:
            points = [None] if rule["unit_kind"] == "field_season" else [p["point_ref"] for p in required["sampling_points"] if p["object"] == field["object"]]
            for point in points:
                bindings.append({"rule_code": rule["rule_code"], "field_ref": field["object"]["field_ref"], "point_ref": point,
                                 "variety_no": "simulated-maize", "collector_ref": "collector",
                                 **({"sample_refs": [point]} if rule["unit_kind"] in {"plant", "quadrat"} else {})})
    return {"study": study, "collection": {"bindings": bindings, "auto_train": False}}


def test_private_source_adoption_calendar_and_scoped_viewer_are_idempotent(portal):
    """源方案不改，企业采用与完整下达并发重放只生成一个实例，日历单页凭证准确。"""
    client, saved, version, grant = portal
    source = client.get("/api/v1/workspace/plans/" + saved["design_id"]).raise_for_status().json()
    rows = client.get("/api/v1/workspace/research-plans?limit=1").raise_for_status().json()
    assert rows["items"][0]["design_id"] == saved["design_id"] and "configuration" not in rows["items"][0]
    assert client.get(BASE + "/access").json()["authorized"] is False
    authorize(client, grant)
    detail = client.get(BASE + "/plans/" + saved["design_id"]).raise_for_status().json()
    assert detail["design_version_id"] == version["design_version_id"] and detail["requires_sampling_points"] is True
    assert detail["collection"]["categories"] and not detail["collection"]["unresolved"]
    candidates = client.post(BASE + "/plans/" + saved["design_id"] + "/field-selections", headers=WRITE,
                             json=grant["selection"]).raise_for_status().json()["candidates"]
    assert {row["context"]["units"][0]["field_ref"] for row in candidates} == {"field-a", "field-b"}
    body = application_request(client, saved, version)
    key = str(uuid4())

    def activate(_):
        """同一准确请求通过HTTP并发重放，保存和日历使用原权威锁。"""
        return client.post(BASE + "/plans/" + saved["design_id"] + "/activate", headers={**WRITE, "Idempotency-Key": key}, json=body).raise_for_status().json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(activate, range(2)))
    assert first["study"]["study_id"] == second["study"]["study_id"]
    assert first["study"]["design_version_id"] != version["design_version_id"]
    assert first["application"]["settings_json"]["occurrence_count"] > 20
    assert client.get("/api/v1/workspace/plans/" + saved["design_id"]).json()["configuration_sha256"] == source["configuration_sha256"]
    [applied] = client.get(BASE).raise_for_status().json()["items"]
    assert applied["source_design_id"] == saved["design_id"] and applied["application_status"] == "active"
    study = applied["study_id"]
    opened = client.post(BASE + "/studies/" + study + "/open?view=calendar", headers=WRITE).raise_for_status().json()
    assert opened["viewer_path"] == "/designer/calendar.html"
    client.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"}, json={"ticket": opened["ticket"]}).raise_for_status()
    calendar = client.get("/api/v1/collection-workspace/studies/" + study + "/collection-calendar?start_date=2025-04-01&end_date=2025-04-21&limit=200").raise_for_status().json()
    assert calendar["items"] and all(row["task_id"] for row in calendar["items"])
    assert client.get("/api/v1/collection-workspace/studies/" + study + "/collection-summary").json().get("observations") is None
    changed = deepcopy(body)
    changed["collection"]["bindings"][0]["collector_ref"] = "foreign-person"
    assert client.post(BASE + "/plans/" + saved["design_id"] + "/activate", headers={**WRITE, "Idempotency-Key": key}, json=changed).status_code == 422


@pytest.mark.parametrize("failure", ["point", "variety", "collector", "source"])
def test_bad_application_cannot_create_a_study(portal, failure):
    """缺位置、伪品种、越权人员或他人版本在实例写入前拒绝。"""
    client, saved, version, grant = portal
    authorize(client, grant)
    body = application_request(client, saved, version)
    if failure == "point":
        body["study"]["point_refs"].pop()
    elif failure == "variety":
        body["collection"]["bindings"][0]["variety_no"] = "wrong-variety"
    elif failure == "collector":
        body["collection"]["bindings"][0]["collector_ref"] = "unassigned-person"
    else:
        body["study"]["design_version_id"] = str(uuid4())
    denied = client.post(BASE + "/plans/" + saved["design_id"] + "/activate", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=body)
    assert denied.status_code in {404, 422}, denied.text
    assert client.get(BASE).json()["items"] == []


def test_explicit_plan_collector_survives_save_and_constrains_authorized_application(portal):
    """只简化人员选择界面；原合同保存、历史摘要及授权后人员一致性仍有效。"""
    client, original, _, grant = portal
    old = client.get("/api/v1/workspace/plans/" + original["design_id"]).raise_for_status().json()
    grant = deepcopy(grant)
    for field in grant["field_assignments"]:
        field["collectors"].append({"ref": "other-authorized-collector", "name": "另一已授权采集员"})
    authorize(client, grant)
    directory = client.get(BASE + "/plans/" + original["design_id"]).raise_for_status().json()["collection"]["categories"]
    manual = {item["item_code"] for category in directory for item in category["items"] if not item["is_automatic"]}
    definition = deepcopy(old["configuration"]["definition"])
    for setting in definition["collection_plan"]:
        if setting["item_code"] in manual:
            setting.update(assignment="specified_collector", collector_ref="collector")
    assert manual
    path = "/api/v1/workspace/plans"
    saved = client.post(path, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": definition}).raise_for_status().json()
    reopened = client.get(path + "/" + saved["design_id"]).raise_for_status().json()
    assert reopened["configuration"]["definition"]["collection_plan"] == definition["collection_plan"]
    assert client.get(path + "/" + original["design_id"]).json()["configuration_sha256"] == old["configuration_sha256"]
    before = {row["design_id"] for row in client.get("/api/v1/workspace/research-plans?limit=100").raise_for_status().json()["items"]}
    for failure in ("missing_mode", "missing_person", "empty_person", "blank_person"):
        invalid = deepcopy(definition)
        setting = next(row for row in invalid["collection_plan"] if row["item_code"] in manual)
        if failure == "missing_mode":
            setting.pop("assignment")
        elif failure == "missing_person":
            setting.pop("collector_ref")
        else:
            setting["collector_ref"] = "" if failure == "empty_person" else "   "
        rejected = client.post(path, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": invalid})
        assert rejected.status_code == 422, (failure, rejected.text)
    assert {row["design_id"] for row in client.get("/api/v1/workspace/research-plans?limit=100").raise_for_status().json()["items"]} == before
    version = client.post(path + "/" + saved["design_id"] + "/publish", headers=WRITE, json={"expected_revision": saved["revision"]}).raise_for_status().json()
    body = application_request(client, saved, version)
    wrong = deepcopy(body)
    wrong["collection"]["bindings"][0]["collector_ref"] = "other-authorized-collector"
    activation = BASE + "/plans/" + saved["design_id"] + "/activate"
    rejected = client.post(activation, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=wrong)
    assert rejected.status_code == 422 and "frozen collector" in rejected.text
    assert client.get(BASE).raise_for_status().json()["items"] == []
    applied = client.post(activation, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=body).raise_for_status().json()
    study = applied["study"]["study_id"]
    opened = client.post(BASE + "/studies/" + study + "/open?view=calendar", headers=WRITE).raise_for_status().json()
    client.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"}, json={"ticket": opened["ticket"]}).raise_for_status()
    calendar = client.get("/api/v1/collection-workspace/studies/" + study + "/collection-calendar?start_date=2025-04-01&end_date=2025-04-21&limit=200").raise_for_status().json()
    tasks = [row for row in calendar["items"] if row["kind"] == "manual"]
    assert tasks and all(row["task_id"] and row["collector_ref"] == "collector" for row in tasks)
    assert client.get(path + "/" + original["design_id"]).json()["configuration_sha256"] == old["configuration_sha256"]


def test_business_grant_is_not_a_cross_workspace_or_forged_identity(portal):
    """缺Key、伪票、缺同源头、错工作区和跨源版本均不能取得应用权。"""
    client, saved, _, grant = portal
    assert client.post("/api/v1/research/application-access", json=grant).status_code == 401
    ticket = client.post("/api/v1/research/application-access", headers=AUTH, json=grant).raise_for_status().json()["ticket"]
    assert client.post(BASE + "/access", json={"ticket": ticket}).status_code == 403
    assert client.post(BASE + "/access", headers=WRITE, json={"ticket": ticket + "1"}).status_code == 401
    authorize(client, grant)
    original = httpx.Cookies(client.cookies)
    copied = client.cookies.get("modarchitect_application_access")
    client.cookies.clear()
    client.get("/api/v1/workspace/session").raise_for_status()
    client.cookies.set("modarchitect_application_access", copied, path="/api/v1/workspace/research-applications")
    assert client.get(BASE + "/access").status_code == 403
    assert client.get(BASE + "/plans/" + saved["design_id"]).status_code == 404
    client.cookies = original
