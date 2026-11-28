# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 16:46
# @Author  : Codex
# @File    : test_direct_business_application.py
"""直接基础信息与GeoJSON从方案、实施到任务的正反例及生产隔离。"""

from copy import deepcopy
import json
from uuid import uuid4

import httpx
import pytest

from test_collection_tasks_api import maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_research_application_portal import portal as portal, BASE, WRITE
from test_four_crop_acceptance import organ_case, submission
from test_study_collection_loop import _record_exchange

BUSINESS = {"name": "模拟业务地块研究", "provider_name": "local_simulation", "company_id": 1,
            "site_id": 101, "entity_id": 201, "entity_info_id": 301}
GEOMETRY = {"type": "Polygon", "coordinates": [[[116, 39], [116.01, 39], [116.01, 39.01], [116, 39.01], [116, 39]]]}
POINT = {"point_ref": "P01", "name": "采样区域一", "geometry": {"type": "Point", "coordinates": [116.003, 39.003]}}


@pytest.fixture
def direct(portal, monkeypatch):
    """仅为本机测试开启模拟，原业务授权测试仍使用原默认边界。"""
    client, original, _, _ = portal
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "1")
    client.base_url = httpx.URL("http://127.0.0.1")
    client._transport.client = ("127.0.0.1", 50000)
    client.cookies.clear()
    client.get("/api/v1/workspace/session").raise_for_status()
    original_get = httpx.get

    def catalog(url, **kwargs):
        """模拟缺失的上游品种API，其余来源仍沿原隔离环境。"""
        if str(url).endswith("/api/crops/varieties"):
            crop = kwargs["params"]["crop_code"]
            return httpx.Response(200, json=[{"variety_no": "sim-" + crop, "crop_code": crop, "variety_name": "模拟品种"}], request=httpx.Request("GET", url))
        if "/api/crops/varieties/sim-" in str(url):
            number = str(url).rsplit("/", 1)[1]
            return httpx.Response(200, json={"variety_no": number, "crop_code": number.removeprefix("sim-")}, request=httpx.Request("GET", url))
        if str(url).rsplit("/", 1)[-1] in {"another-variety", "business-variety-B"}:
            return httpx.Response(200, json={"variety_no": str(url).rsplit("/", 1)[-1], "crop_code": "maize"}, request=httpx.Request("GET", url))
        return original_get(url, **kwargs)

    monkeypatch.setattr(httpx, "get", catalog)
    plan = deepcopy(original["configuration"]["definition"])
    for item in plan["collection_plan"]:
        item.update(execution_window={"start_date": "2025-04-01", "end_date": "2025-04-20"}, interval_days=1, local_time="09:00")
    saved = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan, **BUSINESS}).raise_for_status().json()
    version = client.post("/api/v1/workspace/plans/" + saved["design_id"] + "/publish", headers=WRITE, json={"expected_revision": saved["revision"]}).raise_for_status().json()
    items = client.get(BASE + "/plans/" + saved["design_id"]).raise_for_status().json()["collection"]["categories"]
    locations = [{"item_code": item["item_code"], "item_version": item["item_version"], "point_refs": ["P01"] if item["requires_sampling_points"] else []} for category in items for item in category["items"]]
    body = {**BUSINESS, "design_id": saved["design_id"], "design_version_id": version["design_version_id"], "crop_variety_no": "sim-maize", "sowing_date": "2025-04-01", "harvest_date": "2025-08-10", "geometry": GEOMETRY, "sampling_points": [POINT], "collection_locations": locations}
    return client, saved, version, body


def preview_and_bind(client, saved, body):
    """按真实预检合同绑定，不另传执行范围或伪造规则代码。"""
    required = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body).raise_for_status().json()
    bindings = []
    for rule in required["manual_rules"]:
        for entry in required["objects"]:
            assigned = next(row["point_refs"] for row in required["collection_locations"] if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"]))
            refs = [None] if rule["unit_kind"] == "field_season" else assigned
            for point in refs:
                location = next(row for row in required["collection_locations"] if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"]))
                collector = next((row["collector_ref"] for row in location.get("collectors", ()) if row["point_ref"] == point), "sim-collector")
                bindings.append({"rule_code": rule["rule_code"], "field_ref": entry["object"]["field_ref"], "point_ref": point,
                                 "variety_no": required["business_binding"]["crop_variety_no"], "collector_ref": collector,
                                 **({"sample_refs": ["Q1"]} if rule["unit_kind"] in {"plant", "quadrat"} else {})})
    return required, {"study": body, "collection": {"bindings": bindings, "auto_train": False}}


def public_direct(client, monkeypatch):
    """公开域名只开启工作区实施，不开启本地工程映射许可。"""
    monkeypatch.delenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", raising=False)
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_DIRECT_IMPLEMENTATION", "1")
    token = client.cookies.get("modarchitect_workspace")
    client.cookies.clear()
    client.base_url = httpx.URL("https://example.com")
    client._transport.client = ("8.8.8.8", 50000)
    client.cookies.set("modarchitect_workspace", token, domain="example.com", path="/")


def test_public_workspace_direct_implements_without_business_grant(direct, monkeypatch):
    """正式工作区直接实施可预览、下达及回读，伪造企业编号不改变所有权。"""
    client, saved, _, body = direct
    public_direct(client, monkeypatch)
    assert client.get(BASE + "/access").json() == {"authorized": True, "mode": "workspace_direct", "evidence_kind": "user_supplied"}
    assert client.post(BASE + "/plans/" + saved["design_id"] + "/preview", json=body).status_code == 403
    assert client.post(BASE + "/plans/" + str(uuid4()) + "/preview", headers=WRITE, json=body).status_code == 422
    required, payload = preview_and_bind(client, saved, body)
    assert required["evidence_kind"] == "user_supplied"
    assert client.get(BASE).json()["items"] == []
    result, prefix, rows = open_calendar(client, saved, payload)
    assert rows and result["study"]["evidence_kind"] == "user_supplied"
    assert client.get(prefix + "/collection-calendar?start_date=2025-04-01&end_date=2025-04-20").status_code == 200
    client.cookies.clear()
    assert client.get(BASE + "/access").status_code == 401
    client.get("/api/v1/workspace/session").raise_for_status()
    assert client.get(BASE).json()["items"] == []
    assert client.get(BASE + "/plans/" + saved["design_id"]).status_code == 404
    assert client.post(BASE + "/studies/" + result["study"]["study_id"] + "/open", headers=WRITE).status_code == 404


def test_public_defaults_are_workspace_scoped_and_independent_of_plan_version(direct, monkeypatch, tmp_path):
    """统一默认资料适用于同工作区的不同方案，私有内容不跨工作区传播。"""
    client, saved, _, body = direct
    public_direct(client, monkeypatch)
    workspace = client.get("/api/v1/workspace/session").json()["workspace"]
    path = tmp_path / "defaults.json"
    path.write_text(json.dumps({"workspace": workspace, "study": {**body, "design_id": str(uuid4()), "design_version_id": str(uuid4())}}), encoding="utf-8")
    monkeypatch.setenv("MODARCHITECT_IMPLEMENTATION_DEFAULTS_FILE", str(path))
    response = client.get(BASE + "/plans/" + saved["design_id"]).raise_for_status()
    initial = response.json()["implementation_defaults"]
    assert response.headers["cache-control"] == "no-store"
    assert initial["geometry"] == body["geometry"] and initial["sampling_points"] == body["sampling_points"]
    assert not {"design_id", "design_version_id", "collection_locations"} & initial.keys()
    for same_workspace in (True, False):
        if not same_workspace:
            client.cookies.clear()
            client.get("/api/v1/workspace/session").raise_for_status()
        other = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": saved["configuration"]["definition"]}).raise_for_status().json()
        client.post("/api/v1/workspace/plans/" + other["design_id"] + "/publish", headers=WRITE, json={"expected_revision": other["revision"]}).raise_for_status()
        details = client.get(BASE + "/plans/" + other["design_id"]).raise_for_status().json()
        assert (details.get("implementation_defaults") == initial) is same_workspace


def test_public_direct_does_not_promote_unapproved_mapping(direct, monkeypatch):
    """正式直接实施不能沿本地映射捷径执行未审核采集关系。"""
    from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore

    client, saved, _, body = direct
    public_direct(client, monkeypatch)
    original = CollectionCatalogStore.read

    def unapproved(self, *args, **kwargs):
        """仅撤去正式资格，保持已通过的准确字段关系。"""
        return [{**row, "eligible_for_new_plan": False, "binding_state": "source_matched"} for row in original(self, *args, **kwargs)]

    monkeypatch.setattr(CollectionCatalogStore, "read", unapproved)
    response = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body)
    assert response.status_code == 422
    assert client.get(BASE).json()["items"] == []


def open_calendar(client, saved, payload):
    """真实下达后通过原单研究页面会话读取日历，不注入企业Key。"""
    result = client.post(BASE + "/plans/" + saved["design_id"] + "/activate", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload).raise_for_status().json()
    study = result["study"]["study_id"]
    opened = client.post(BASE + "/studies/" + study + "/open", headers=WRITE).raise_for_status().json()
    client.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"}, json={"ticket": opened["ticket"]}).raise_for_status()
    prefix = "/api/v1/collection-workspace/studies/" + study
    rows = client.get(prefix + "/collection-calendar?start_date=2025-04-01&end_date=2025-04-20&limit=200").raise_for_status().json()["items"]
    return result, prefix, rows


def test_business_context_survives_publish_apply_calendar_and_task(direct):
    """六项关联及几何真正落库，计划决定20天日历，工作区访问权不变。"""
    client, saved, version, body = direct
    assert saved["configuration"]["definition"]["business_context"] == BUSINESS
    assert version["definition"]["research_plan"]["business_context"] == BUSINESS
    assert client.get(BASE + "/access").json()["mode"] == "local_simulation"
    required, payload = preview_and_bind(client, saved, body)
    assert required["business_context"] == BUSINESS and required["observation_end"] == "2025-04-20"
    result, prefix, rows = open_calendar(client, saved, payload)
    assert result["study"]["design_version_id"] == version["design_version_id"]
    assert result["study"]["business_context"] == BUSINESS and result["study"]["geometry"] == GEOMETRY
    assert len(rows) == 40 and len({row["business_date"] for row in rows}) == 20
    assert all(row["business_context"] == BUSINESS for row in rows)
    task = client.get(prefix + "/collection-tasks/" + rows[0]["task_id"]).raise_for_status().json()
    assert task["business_context"] == BUSINESS and task["geometry"] == GEOMETRY and task["sampling_geometry"] == POINT["geometry"]
    actual = deepcopy(organ_case("maize")[1]["rows"][0])
    actual.update(object=task["object"], business_date=task["business_date"])
    actual["sample"].update(point_ref=task["point_ref"], sample_ref=task.get("sample_ref", task["point_ref"]), variety_no=task["variety_no"])
    record = submission(actual, task["rule"])
    invalid = deepcopy(record)
    invalid["observations"][0]["measurements"].pop(next(iter(invalid["observations"][0]["measurements"])))
    assert client.post(prefix + "/collection-tasks/" + task["task_id"] + "/submission", headers={"X-Collection-Request": "1", "Idempotency-Key": str(uuid4())}, json=invalid).status_code == 422
    accepted = client.post(prefix + "/collection-tasks/" + task["task_id"] + "/submission", headers={"X-Collection-Request": "1", "Idempotency-Key": str(uuid4())}, json=record).raise_for_status().json()
    assert accepted["business_context"] == BUSINESS
    [applied] = client.get(BASE).json()["items"]
    assert applied["business_context"] == BUSINESS
    original = httpx.Cookies(client.cookies)
    client.cookies.clear()
    client.get("/api/v1/workspace/session").raise_for_status()
    assert client.get(BASE).json()["items"] == []
    assert client.post(BASE + "/studies/" + result["study"]["study_id"] + "/open", headers=WRITE).status_code == 404
    client.cookies = original


@pytest.mark.parametrize("failure", ["missing_id", "point_missing", "point_outside", "region_outside", "invalid_polygon", "duplicate_ref", "window_override", "plan_after_harvest", "plan_before_sowing", "wrong_variety"])
def test_direct_binding_rejects_incomplete_or_wrong_scope_before_write(direct, failure):
    """基础信息、几何、样本与原计划一项不符即拒绝，不先写半成品。"""
    client, saved, _, original = direct
    body = deepcopy(original)
    if failure == "missing_id":
        body.pop("entity_info_id")
    elif failure == "point_missing":
        body["sampling_points"] = []
    elif failure == "point_outside":
        body["sampling_points"][0]["geometry"]["coordinates"] = [117, 40]
    elif failure == "region_outside":
        body["sampling_points"][0]["geometry"] = {"type": "Polygon", "coordinates": [[[116, 39], [117, 39], [117, 40], [116, 40], [116, 39]]]}
    elif failure == "invalid_polygon":
        body["geometry"]["coordinates"][0].pop()
    elif failure == "duplicate_ref":
        body["sampling_points"].append(deepcopy(POINT))
    elif failure == "window_override":
        body["observation_end"] = "2025-04-10"
    elif failure == "plan_after_harvest":
        body.update(sowing_date="2025-03-01", harvest_date="2025-03-31")
    elif failure == "plan_before_sowing":
        body["sowing_date"] = "2025-05-01"
    if failure == "wrong_variety":
        _, payload = preview_and_bind(client, saved, body)
        payload["collection"]["bindings"][0]["variety_no"] = "wrong"
        response = client.post(BASE + "/plans/" + saved["design_id"] + "/activate", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload)
    else:
        response = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body)
    assert response.status_code == 422, response.text
    if failure in {"plan_after_harvest", "plan_before_sowing"}:
        detail = response.json()["detail"]
        assert "没有可执行日期" in detail
        assert f"实际种植周期（{body['sowing_date']} 至 {body['harvest_date']}）" in detail
    assert client.get(BASE).json()["items"] == []


@pytest.mark.parametrize("sowing,harvest", [("2025-04-05", "2025-08-10"), ("2025-04-01", "2025-04-10"), ("2025-04-05", "2025-04-10")])
def test_broader_plan_window_uses_actual_indicator_dates_without_changing_planting_facts(direct, sowing, harvest):
    """计划可覆盖播种前或收获后；实际作物任务仍只使用有效观测窗。"""
    client, saved, _, original = direct
    body = {**original, "sowing_date": sowing, "harvest_date": harvest}
    required, payload = preview_and_bind(client, saved, body)
    assert required["business_binding"]["sowing_date"] == sowing
    assert required["business_binding"]["harvest_date"] == harvest
    assert required["observation_start"] == "2025-04-01"
    assert required["observation_end"] == "2025-04-20"
    preview = client.post(BASE + "/plans/" + saved["design_id"] + "/collection-preview", headers=WRITE, json=payload).raise_for_status().json()
    assert preview["total"] > 0 and not preview["has_more"]
    assert all(sowing <= row["business_date"] <= harvest for row in preview["items"])
    assert client.get(BASE).raise_for_status().json()["items"] == []


def test_private_simulation_switch_does_not_authorize_public_or_default_requests(direct, monkeypatch):
    """没有显式开关或公开入口均不能取得本地模拟资格。"""
    client, saved, _, body = direct
    monkeypatch.delenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION")
    assert client.get(BASE + "/access").json()["authorized"] is False
    assert client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body).status_code == 401
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "1")
    session_cookie = next(cookie for cookie in client.cookies.jar if cookie.name.startswith("modarchitect_workspace"))
    client.base_url = httpx.URL("https://example.com")
    assert client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers={**WRITE, "Cookie": session_cookie.name + "=" + session_cookie.value}, json=body).status_code == 401
    client.base_url = httpx.URL("http://127.0.0.1")
    client._transport.client = ("8.8.8.8", 50000)
    assert client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body).status_code == 401


def test_business_api_direct_request_checks_authenticated_company(direct, monkeypatch):
    """正式API直收信息但保持Key和企业范围，不能冒充其他公司。"""
    client, saved, _, body = direct
    client.app.state.authentication_mode = "api_key"
    headers = {"X-Modarchitect-Api-Key": AUTH["X-MLGrowth-Business-Key"]}
    def no_business_gateway(*args, **kwargs):
        """本路径不得发起业务登录或地块检索请求。"""
        raise AssertionError("Direct requests must not contact a business gateway")
    monkeypatch.setattr(client.app.state.gateway, "identify", no_business_gateway)
    monkeypatch.setattr(client.app.state.gateway, "resolve", no_business_gateway)
    plan = deepcopy(saved["configuration"]["definition"])
    plan["business_context"] = {**BUSINESS, "provider_name": "engineering"}
    from modarchitect.contracts.research.drafts import draft_file

    saved_body = {"configuration": draft_file(plan), **BUSINESS, "provider_name": "engineering"}
    saved_response = client.post("/api/v1/research/design-saves", headers={**headers, "Idempotency-Key": str(uuid4())}, json=saved_body).raise_for_status()
    _record_exchange("POST", "/api/v1/research/design-saves", saved_body, saved_response)
    source = saved_response.json()
    published = client.post("/api/v1/research/design-drafts/" + source["design_id"] + "/publish", headers=headers, params={"provider_name": "engineering", "company_id": 1}, json={"expected_revision": source["revision"]}).raise_for_status().json()
    body = {**body, "design_id": source["design_id"], "design_version_id": published["design_version_id"], "provider_name": "engineering"}
    body.pop("design_version_id")
    denied = client.post("/api/v1/research/studies", headers={**headers, "Idempotency-Key": str(uuid4())}, json={**body, "company_id": 99})
    assert denied.status_code in {404, 422}
    assert client.post("/api/v1/research/studies", json=body).status_code == 401
    response = client.post("/api/v1/research/studies", headers={**headers, "Idempotency-Key": str(uuid4())}, json=body).raise_for_status()
    _record_exchange("POST", "/api/v1/research/studies", body, response)
    accepted = response.json()
    assert accepted["business_context"]["site_id"] == 101
    assert accepted["design_id"] == source["design_id"] and accepted["design_version_id"] == published["design_version_id"]


def test_multipolygon_and_holes_keep_exact_spatial_scope(direct):
    """多面地块可用，孔洞内点仍在地块外，不用外接矩形替代真实边界。"""
    client, saved, _, original = direct
    body = deepcopy(original)
    second = [[[116.02, 39], [116.03, 39], [116.03, 39.01], [116.02, 39.01], [116.02, 39]]]
    body["geometry"] = {"type": "MultiPolygon", "coordinates": [deepcopy(GEOMETRY["coordinates"]), second]}
    result, _ = preview_and_bind(client, saved, body)
    assert result["geometry"] == body["geometry"]
    body["geometry"]["coordinates"][0].append([[116.001, 39.001], [116.004, 39.001], [116.004, 39.004], [116.001, 39.004], [116.001, 39.001]])
    assert client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body).status_code == 422


def test_direct_application_replay_retains_business_identity(direct):
    """原键原请求返回原实例；改entity_info_id不得静默覆盖关联。"""
    client, saved, _, body = direct
    _, payload = preview_and_bind(client, saved, body)
    key = {**WRITE, "Idempotency-Key": str(uuid4())}
    url = BASE + "/plans/" + saved["design_id"] + "/activate"
    first = client.post(url, headers=key, json=payload).raise_for_status().json()
    second = client.post(url, headers=key, json=payload).raise_for_status().json()
    assert first["study"] == second["study"]
    payload["study"]["entity_info_id"] = 302
    assert client.post(url, headers=key, json=payload).status_code == 409


def test_direct_binding_keeps_business_context_through_dataset_and_training(direct, monkeypatch):
    """双位置的全部任务验收后才能构表训练，业务ID不进入特征列。"""
    from test_research_runtime import WORKER, ScientificRunner, calculate_next

    client, saved, _, body = direct
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    body = deepcopy(body)
    body["sampling_points"].append({"point_ref": "P02", "name": "第二采样点", "geometry": {"type": "Point", "coordinates": [116.007, 39.007]}})
    for row in body["collection_locations"]:
        if row["point_refs"]:
            row["point_refs"].append("P02")
    _, payload = preview_and_bind(client, saved, body)
    payload["collection"]["auto_train"] = True
    _, prefix, rows = open_calendar(client, saved, payload)
    assert len(rows) == 80
    source = organ_case("maize")[1]["rows"][0]
    for index, event in enumerate(rows):
        actual = deepcopy(source)
        actual.update(object=event["object"], business_date=event["business_date"])
        actual["values"] = {code: value + index * .01 for code, value in source["values"].items()}
        actual["sample"].update(point_ref=event["point_ref"], sample_ref=event.get("sample_ref") or event["point_ref"], variety_no="sim-maize")
        record = submission(actual, event["rule"])
        record["observations"][0]["record_ref"] = "simulated-record-%s" % index
        client.post(prefix + "/collection-tasks/" + event["task_id"] + "/submission", headers={"X-Collection-Request": "1", "Idempotency-Key": str(uuid4())}, json=record).raise_for_status()
    ready = client.get(prefix + "/training-readiness").raise_for_status().json()
    assert ready["status"] == "ready", ready
    queued = client.post(prefix + "/collection-application/advance", headers={"X-Collection-Request": "1"}).raise_for_status().json()
    assert queued["run_id"]
    calculate_next(client, ScientificRunner())
    finished = client.post(prefix + "/collection-application/advance", headers={"X-Collection-Request": "1"}).raise_for_status().json()
    assert finished["model_id"]
    dashboard = client.get(prefix + "/training").raise_for_status().json()
    assert dashboard["business_context"] == BUSINESS and dashboard["results"]["training_diagnostics"]
    assert not {column["code"] for column in dashboard["observations"]["columns"]} & set(BUSINESS)


def test_plan_repeat_dates_do_not_shift_when_sowing_date_differs(direct):
    """4月1日开始每7天采集，3月播种不能将首日移成4月5日。"""
    client, saved, _, body = direct
    plan = deepcopy(saved["configuration"]["definition"])
    for item in plan["collection_plan"]:
        item["interval_days"] = 7
    source = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan}).raise_for_status().json()
    version = client.post("/api/v1/workspace/plans/" + source["design_id"] + "/publish", headers=WRITE, json={"expected_revision": source["revision"]}).raise_for_status().json()
    body = {**body, "design_id": source["design_id"], "design_version_id": version["design_version_id"], "sowing_date": "2025-03-01"}
    _, payload = preview_and_bind(client, source, body)
    _, _, rows = open_calendar(client, source, payload)
    assert sorted({row["business_date"] for row in rows}) == ["2025-04-01", "2025-04-08", "2025-04-15"]


@pytest.mark.parametrize("failure", ["missing_uuid", "unknown_uuid", "wrong_source", "missing_item", "wrong_item", "wrong_revision", "duplicate_item", "missing_points", "unknown_point", "duplicate_point", "missing_variety"])
def test_saved_plan_and_each_exact_item_are_required(direct, failure):
    """方案身份、逐项位置及实际周期品种必须完整。"""
    client, saved, _, original = direct
    body = deepcopy(original)
    if failure == "missing_uuid":
        body.pop("design_id")
    elif failure == "unknown_uuid":
        body.update(design_id=str(uuid4()), design_version_id=None)
    elif failure == "wrong_source":
        body["design_id"] = str(uuid4())
    elif failure == "missing_item":
        body["collection_locations"].pop()
    elif failure == "wrong_item":
        body["collection_locations"][0]["item_code"] = "unknown"
    elif failure == "wrong_revision":
        body["collection_locations"][0]["item_version"] = "unknown"
    elif failure == "duplicate_item":
        body["collection_locations"].append(deepcopy(body["collection_locations"][0]))
    elif failure == "missing_points":
        body["collection_locations"][0]["point_refs"] = []
        body["sampling_points"] = []
    elif failure == "unknown_point":
        body["collection_locations"][0]["point_refs"] = ["UNKNOWN"]
    elif failure == "duplicate_point":
        body["collection_locations"][0]["point_refs"] *= 2
    else:
        body.pop("crop_variety_no")
    response = client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body)
    assert response.status_code in {404, 422}, response.text
    assert client.get(BASE).json()["items"] == []


def test_saved_uuid_resolves_version_and_replay_survives_new_publication(direct):
    """仅方案UUID可解析版本；发布更新后原幂等键仍返回原封存版本。"""
    client, saved, version, original = direct
    body = deepcopy(original)
    body.pop("design_version_id")
    required, payload = preview_and_bind(client, saved, body)
    assert required["design_id"] == saved["design_id"]
    assert required["design_version_id"] == version["design_version_id"]
    assert required["business_binding"]["crop_variety_no"] == "sim-maize"
    url, headers = BASE + "/plans/" + saved["design_id"] + "/activate", {**WRITE, "Idempotency-Key": str(uuid4())}
    first = client.post(url, headers=headers, json=payload).raise_for_status().json()
    plan = deepcopy(saved["configuration"]["definition"])
    plan["name"] += "新版"
    client.post("/api/v1/workspace/design-versions/" + version["design_version_id"] + "/drafts", headers={**WRITE, "Idempotency-Key": str(uuid4())}).raise_for_status()
    current = client.get("/api/v1/workspace/plans/" + saved["design_id"]).raise_for_status().json()
    changed = client.put("/api/v1/workspace/plans/" + saved["design_id"], headers=WRITE, json={"definition": plan, "expected_revision": current["revision"]}).raise_for_status().json()
    latest = client.post("/api/v1/workspace/plans/" + saved["design_id"] + "/publish", headers=WRITE, json={"expected_revision": changed["revision"]}).raise_for_status().json()
    assert latest["design_version_id"] != version["design_version_id"]
    replay = client.post(url, headers=headers, json=payload).raise_for_status().json()
    assert replay["study"] == first["study"]
    assert replay["study"]["design_id"] == saved["design_id"]
    fresh = client.post(url, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload).raise_for_status().json()
    assert fresh["study"]["design_version_id"] == latest["design_version_id"]
    client.cookies.clear()
    client.get("/api/v1/workspace/session").raise_for_status()
    assert client.post(url, headers=WRITE, json=body).status_code in {404, 422}
    assert client.post(BASE + "/plans/" + saved["design_id"] + "/preview", headers=WRITE, json=body).status_code == 404


def test_unpublished_plan_is_blocked_and_published_generic_plan_uses_field_season_variety(direct):
    """研究固定作物，发布后品种由实际业务种植周期提供。"""
    client, saved, _, original = direct
    plan = deepcopy(saved["configuration"]["definition"])
    source = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan}).raise_for_status().json()
    body = {**original, "design_id": source["design_id"], "design_version_id": None}
    path = BASE + "/plans/" + source["design_id"]
    assert client.post(path + "/preview", headers=WRITE, json={**body, "design_version_id": original["design_version_id"]}).status_code == 404
    assert client.post(path + "/preview", headers=WRITE, json=body).status_code == 422
    client.post("/api/v1/workspace/plans/" + source["design_id"] + "/publish", headers=WRITE, json={"expected_revision": source["revision"]}).raise_for_status()
    assert "crop_variety_no" not in client.get(path).raise_for_status().json()["definition"]
    required = client.post(path + "/preview", headers=WRITE, json=body).raise_for_status().json()
    assert required["business_binding"]["crop_variety_no"] == body["crop_variety_no"]
    other = client.post(path + "/preview", headers=WRITE, json={**body, "crop_variety_no": "another-variety"}).raise_for_status().json()
    assert other["business_binding"]["crop_variety_no"] == "another-variety"
    assert other["objects"][0]["object"]["crop_code"] == "maize"


def test_same_research_uses_distinct_business_variety_seasons_and_keeps_idempotency(direct):
    """实际周期品种进入任务身份，不能在原请求键下改种植事实。"""
    client, saved, _, body = direct
    assert "crop_variety_no" not in saved["configuration"]["definition"]
    _, payload = preview_and_bind(client, saved, body)
    path = BASE + "/plans/" + saved["design_id"] + "/activate"
    headers = {**WRITE, "Idempotency-Key": str(uuid4())}
    first = client.post(path, headers=headers, json=payload).raise_for_status().json()["study"]
    other_body = {**body, "crop_variety_no": "business-variety-B"}
    _, other = preview_and_bind(client, saved, other_body)
    assert client.post(path, headers=headers, json=other).status_code == 409
    second = client.post(path, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=other).raise_for_status().json()["study"]
    assert second["crop_variety_no"] == "business-variety-B"
    assert first["objects"][0]["field_ref"] == second["objects"][0]["field_ref"]
    assert first["objects"][0]["season_ref"] != second["objects"][0]["season_ref"]


def test_explicit_historical_variety_scope_is_preserved(direct):
    """不静默放宽已发布版本明确保留的品种范围。"""
    client, saved, _, original = direct
    plan = deepcopy(saved["configuration"]["definition"])
    plan["crop_variety_no"] = "sim-maize"
    source = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan}).raise_for_status().json()
    client.post("/api/v1/workspace/plans/" + source["design_id"] + "/publish", headers=WRITE, json={"expected_revision": source["revision"]}).raise_for_status()
    body = {**original, "design_id": source["design_id"], "design_version_id": None}
    path = BASE + "/plans/" + source["design_id"] + "/preview"
    assert client.post(path, headers=WRITE, json=body).status_code == 200
    assert client.post(path, headers=WRITE, json={**body, "crop_variety_no": "different"}).status_code == 422


def test_different_item_locations_control_calendar_and_single_task_scope(direct):
    """从真实规则复用日历展开及单任务校验，不能将全局位置套给各项。"""
    from modarchitect.collection_tasks import CollectionTaskRequest, _scope
    from modarchitect.study_calendar import ActivateCollection, expand_calendar

    client, saved, _, body = direct
    required, payload = preview_and_bind(client, saved, body)
    rules = deepcopy(required["manual_rules"])
    assert len(rules) == 2
    obj = required["objects"][0]["object"]
    second = {**POINT, "point_ref": "P02", "object": obj}
    context = {"objects": required["objects"], "sampling_points": [*required["sampling_points"], second], "crop_variety_no": "sim-maize"}
    assignments = []
    for index, rule in enumerate(rules):
        rule["item_code"] = "isolated-item-" + str(index)
        assignments.append({"item_code": rule["item_code"], "item_version": rule["item_version"], "point_refs": ["P0" + str(index + 1)]})
    context["collection_locations"] = assignments
    bindings = payload["collection"]["bindings"]
    bindings[1]["point_ref"] = "P02"
    expanded = expand_calendar({"study_id": None, "context_json": context}, rules, [], ActivateCollection.model_validate(payload["collection"]))
    assert len(expanded) == 40
    for index, rule in enumerate(rules):
        selected = [row for row in expanded if row["spec"]["rule"]["rule_code"] == rule["rule_code"]]
        assert {row["spec"]["request"]["point_ref"] for row in selected} == {"P0" + str(index + 1)}
    wrong = CollectionTaskRequest(rule_code=rules[0]["rule_code"], field_ref=obj["field_ref"], point_ref="P02", variety_no="sim-maize", business_date="2025-04-01", sample_ref="Q1" if rules[0]["unit_kind"] in {"plant", "quadrat"} else None)
    with pytest.raises(ValueError, match="authorized sampling point"):
        _scope({"context_json": context}, rules[0], wrong)


def test_actual_manual_and_weather_items_keep_point_and_whole_field_separate(direct, monkeypatch):
    """实际目录中的人工项必绑点，气象项绑定地块，错误点位在写入前拒绝。"""
    from modarchitect.system_inputs import configure_input
    from test_four_crop_acceptance import approved_fixture
    from test_growth_research_catalog import confirm_template_collection

    client, saved, _, body = direct
    plan = deepcopy(saved["configuration"]["definition"])
    weather = configure_input("variable_source:temperature_mean_daily@1.0.0", {}, "covariate")
    code = weather["variable"]["code"]
    plan["variables"].append(weather["variable"])
    plan["collection_requirements"].append(weather["requirement"])
    plan["input_recipes"]["observations"]["variable_codes"].append(code)
    configuration = next(recipe["value"] for recipe in plan["input_recipes"].values() if recipe.get("kind") == "configuration" and "features" in recipe.get("value", {}))
    configuration["features"].append(code)
    approved_fixture(monkeypatch, "maize", plan)
    confirm_template_collection(client, plan)
    for item in plan["collection_plan"]:
        item.update(execution_window={"start_date": "2025-04-01", "end_date": "2025-04-20"}, interval_days=1, local_time="09:00")
    source = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan}).raise_for_status().json()
    version = client.post("/api/v1/workspace/plans/" + source["design_id"] + "/publish", headers=WRITE, json={"expected_revision": source["revision"]}).raise_for_status().json()
    categories = client.get(BASE + "/plans/" + source["design_id"]).raise_for_status().json()["collection"]["categories"]
    assignments = [{"item_code": item["item_code"], "item_version": item["item_version"], "point_refs": ["P01"] if item["requires_sampling_points"] else []} for category in categories for item in category["items"]]
    body = {**body, "design_id": source["design_id"], "design_version_id": version["design_version_id"], "collection_locations": assignments}
    whole = next(row for row in assignments if not row["point_refs"])
    invalid = deepcopy(body)
    next(row for row in invalid["collection_locations"] if row["item_code"] == whole["item_code"])["point_refs"] = ["P01"]
    assert client.post(BASE + "/plans/" + source["design_id"] + "/preview", headers=WRITE, json=invalid).status_code == 422
    assert client.get(BASE).json()["items"] == []
    required, payload = preview_and_bind(client, source, body)
    assert required["automatic_rules"]
    result, prefix, rows = open_calendar(client, source, payload)
    assert result["application"]["settings_json"]["occurrence_count"] == 60
    next_day = client.get(prefix + "/collection-calendar?start_date=2025-04-21&end_date=2025-04-21&limit=200").raise_for_status().json()["items"]
    assert len(rows) + len(next_day) == 60
    assert len(next_day) == 1 and next_day[0]["business_date"] == "2025-04-20"
    rows.extend(next_day)
    assert {row.get("point_ref") for row in rows if row["kind"] == "automatic"} == {None}
    assert {row["point_ref"] for row in rows if row["kind"] == "manual"} == {"P01"}
    # 本例只验收绑定与日历，撤销自己产生的取数，避免污染随后全局Worker领取测试。
    for row in rows:
        if row.get("acquisition"):
            identity = row["acquisition"]["acquisition_id"]
            client.post("/api/v1/workspace/input-acquisitions/" + identity + "/cancel", headers=WRITE).raise_for_status()
