# -*- coding: utf-8 -*-
# @Time    : 2026/11/30 16:53
# @Author  : Codex
# @File    : test_template_system_acceptance.py
"""当前全部模板从正式实施、动态任务回执到训练预测和报告的隔离验收。"""

from copy import deepcopy
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import base64
import math
import os
from importlib.metadata import version
from pathlib import Path
from random import Random
from uuid import UUID, uuid4

import httpx
import numpy as np
import pytest
from sqlalchemy import create_engine, select

from modarchitect.collection_catalog import plan_selection
from modarchitect.collection_forms import RESULT_ENTRY
from modarchitect.input_sources.contracts import source_table, SourceSnapshot
from modarchitect.input_sources.service import execute_acquisition
from modarchitect.input_sources.soil import SoilGridsSource
from modarchitect.persistence.qualify_collection import qualify_collection
from modarchitect.persistence.source_store import dispatch
from modarchitect.persistence.study_loop_store import execution_index
from modarchitect.runtime.store import internal_principal
from modarchitect.studies import ResearchStudies
from modarchitect.study_loop import StudyCollectionLoop
from modarchitect.study_templates import templates, template_view
from test_direct_business_application import BUSINESS, GEOMETRY, POINT
from test_four_crop_acceptance import adopt_methods
from test_input_acquisition import weather_response
from test_milestone_acceptance import _profiles
from test_research_application_portal import BASE as APPLICATIONS
from test_research_runtime import BASE, WRITE, ScientificRunner, calculate_next
from test_research_runtime import runtime_clients as runtime_clients  # noqa: F401
from test_sentinel_inputs import scene_tar, reference_grid

ROOT = Path(__file__).resolve().parents[1]
PLANS = json.loads((ROOT / "tests/fixtures/template-system-acceptance-plans.json").read_text(encoding="utf-8"))["templates"]
START, END = "2025-06-01", "2025-06-30"
COLLECTION = {"X-Collection-Request": "1"}


def write_evidence(plan, value):
    """逐模板保存非敏感证据；即使失败也保留阶段与已完成结果。"""
    directory = os.getenv("MODARCHITECT_ACCEPTANCE_REPORT_DIR")
    if directory:
        Path(directory, "system-%s.json" % plan["template_id"]).write_text(
            json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


@pytest.fixture
def current_catalog(runtime_clients, monkeypatch):
    """使用正式随包资格登记与真实上游响应重放，不改业务校验或审核查询。"""
    client, other = runtime_clients
    path = os.getenv("MODARCHITECT_MLGROWTH_ACCEPTANCE_EVIDENCE")
    if not path:
        pytest.skip("Requires a captured live MLGrowth acceptance catalog")
    assert client.get("/openapi.json").raise_for_status().json()["info"]["version"] == version("modarchitect")
    evidence = json.loads(Path(path).read_text(encoding="utf-8"))
    engine = create_engine(os.environ["MODARCHITECT_TEST_FORM_DATABASE_URL"], hide_parameters=True)
    try:
        qualification = qualify_collection(engine)
    finally:
        engine.dispose()
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_DIRECT_IMPLEMENTATION", "1")
    monkeypatch.delenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", raising=False)
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "isolated-template-system-acceptance-20261130-key")
    monkeypatch.setenv("MODARCHITECT_MLGROWTH_URL", evidence["base"])
    original = httpx.get

    def growth(url, *args, **kwargs):
        """只重放本批在线取得的准确品种及阶段，其余网络调用保留原行为。"""
        address = str(url)
        if address.startswith(evidence["base"] + "/api/crops/"):
            for crop, entry in evidence["crops"].items():
                if address.endswith("/" + crop + "/variety-template"):
                    return httpx.Response(entry["template_http"], json=deepcopy(entry.get("template", {})), request=httpx.Request("GET", url))
                if address.endswith("/varieties/" + entry.get("registration", {}).get("variety_no", "__missing")):
                    return httpx.Response(200, json=deepcopy(entry["registration"]), request=httpx.Request("GET", url))
            return httpx.Response(404, json={}, request=httpx.Request("GET", url))
        return original(url, *args, **kwargs)

    monkeypatch.setattr(httpx, "get", growth)
    return client, other, evidence, qualification


def random_value(seed, code, day, field):
    """完整身份独立播种，变量不使用同一条单调序列以免假造满秩。"""
    token = "%s/%s/%s/%s" % (seed, code, day, field)
    return Random(int(sha256(token.encode()).hexdigest()[:16], 16)).random()


def provider_transport(plan, field, reference_point):
    """供应商传输返回动态气象及独立卫星栅格，保留真实转换器。"""
    seed = plan["seed"]

    def respond(request):
        """只响应登记的供应商协议，不访问真实气象或卫星账户。"""
        if request.url.host == "archive-api.open-meteo.com":
            first, last = [date.fromisoformat(request.url.params[k]) for k in ("start_date", "end_date")]
            raw = weather_response(first, last)
            days = [(first + timedelta(days=n)).isoformat() for n in range((last-first).days+1)]
            daily = {
                "temperature_2m_min": ("°C", 3, 5), "temperature_2m_max": ("°C", 25, 8),
                "precipitation_sum": ("mm", 1, 8), "shortwave_radiation_sum": ("MJ/m²", 10, 10),
                "relative_humidity_2m_mean": ("%", 40, 35), "vapour_pressure_deficit_max": ("kPa", .5, 2),
                "daylight_duration": ("s", 36000, 12000), "et0_fao_evapotranspiration": ("mm", 1, 4),
                "soil_temperature_0_to_7cm_mean": ("°C", 12, 12), "soil_moisture_7_to_28cm_mean": ("m³/m³", .1, .25),
            }
            for code, (unit, low, span) in daily.items():
                raw["daily"][code] = [low + span * random_value(seed, code, day, field) for day in days]
                raw["daily_units"][code] = unit
            for code, low, span in (("temperature_2m", 14, 7), ("wind_speed_10m", 1, 4), ("dew_point_2m", 3, 7)):
                raw["hourly"][code] = [low + span * random_value(seed, code, day, field) for day in days for _ in range(24)]
            return httpx.Response(200, json=raw)
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "synthetic-token", "expires_in": 180})
        body = json.loads(request.content)
        if request.url.path.endswith("/catalog/v1/search"):
            day = (datetime.fromisoformat(body["datetime"].split("/")[0]) + timedelta(hours=8)).date().isoformat()
            instant = day + "T04:00:00Z"
            return httpx.Response(200, json={"features": [{"id": "synthetic-" + day, "properties": {"datetime": instant}}]})
        assert request.url.path.endswith("/process/v1"), request.url
        instant = body["input"]["data"][0]["dataFilter"]["timeRange"]["from"]
        day = instant[:10]
        data = np.empty((8, 3, 3), dtype=np.float32)
        for band, code in enumerate(("B03", "B04", "B05", "B08", "B8A", "B11")):
            data[band] = .1 + .25 * random_value(seed, code, day, field)
        data[3] += .25
        data[4] += .2
        data[-2], data[-1] = 4, 1
        grid = reference_grid(reference_point["longitude"], reference_point["latitude"], neighborhood=True)
        return httpx.Response(200, content=scene_tar(grid, day + "T04:00:00Z", pixels=data))

    return httpx.MockTransport(respond)


def all_calendar(client, prefix):
    """日历按执行日查询；覆盖次日自动采集及实施当天一次静态取数。"""
    rows = []
    last = (date.fromisoformat(END) + timedelta(days=1)).isoformat()
    windows = [(START, last)]
    today = datetime.now().astimezone().date().isoformat()
    if not START <= today <= last:
        windows.append((today, today))
    for start, end in windows:
        offset = 0
        while offset is not None:
            page = client.get(prefix + "/collection-calendar", params={"start_date": start, "end_date": end, "offset": offset, "limit": 37}).raise_for_status().json()
            rows.extend(page["items"])
            offset = page["next_offset"]
    return rows


def open_study(client, study_id):
    """通过正式短票取得当前研究采集会话。"""
    ticket = client.post(APPLICATIONS + "/studies/" + study_id + "/open", headers=WRITE).raise_for_status().json()
    client.post("/api/v1/collection-workspace/sessions", headers=COLLECTION, json={"ticket": ticket["ticket"]}).raise_for_status()
    return "/api/v1/collection-workspace/studies/" + study_id


def collect_sources(client, prefix, owner, study_id, plan, field, monkeypatch):
    """任务队列、领取、适配器及回传保留真实实现，只替换土壤像元和供应商传输。"""
    runtime = client.app.state.research_runtime
    loop = StudyCollectionLoop(ResearchStudies(runtime))
    for _ in range(20):
        if not loop.advance(owner, study_id, train=False, scheduled=True).get("has_pending_work"):
            break
    else:
        raise AssertionError("The collection backlog did not finish within the accepted batch budget")
    source_values, snapshots, dated_sources = {}, [], []

    def pixel(self, code, depth, point):
        """同地块静态不变，不同地块独立像元，保留同像元容重检查。"""
        low, span = {"clay": (150, 150), "soc": (50, 100), "bdod": (110, 30), "sand": (350, 100),
                     "silt": (200, 100), "phh2o": (55, 15), "cec": (100, 100), "cfvo": (20, 80),
                     "wv0010": (400, 100), "wv0033": (300, 50), "wv1500": (100, 60)}[code]
        raw = int(low + span * random_value(plan["seed"], code, "static", field))
        body = json.dumps({"synthetic_raw_pixel": raw, "field": field, "property": code}).encode()
        return raw, (1000, 2000), ({"url": "https://example.invalid/synthetic-soil-pixel", "synthetic": True,
                                  "body_base64": base64.b64encode(body).decode(), "sha256": sha256(body).hexdigest(), "bytes": len(body)},)

    monkeypatch.setattr(SoilGridsSource, "_pixel", pixel)
    for event in all_calendar(client, prefix):
        if event["kind"] != "automatic":
            continue
        acquisition = event["acquisition"]
        identity = UUID(acquisition["acquisition_id"])
        with runtime.sources.store.engine.connect() as connection:
            token = connection.execute(select(dispatch.c.dispatch_token).where(dispatch.c.acquisition_id == identity)).scalar_one()
        claim = runtime.sources.claim(identity, token)
        request = claim["input"]["request"]
        # 工程账户仅提供隔离供应商替身；气象公开科研资格使用显式环境声明。
        monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")
        from modarchitect.input_sources.settings import SourceSettings

        settings = SourceSettings.from_mapping({"MODARCHITECT_WEATHER_ACCESS": "research", "SH_CLIENT_ID": "test-client", "SH_CLIENT_SECRET": "test-secret",
                                               "SH_BASE_URL": "https://sh.dataspace.copernicus.eu", "SH_TOKEN_URL": "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"})
        result = execute_acquisition(claim["input"], lambda: None, transport=provider_transport(plan, field, request["reference_point"]), settings=settings)
        completed = runtime.sources.complete(identity, UUID(claim["attempt_id"]), {"snapshots": result}, None)
        snapshots.extend(str(v) for v in completed["snapshot_ids"])
        for snapshot_id, raw in zip(completed["snapshot_ids"], result, strict=True):
            snapshot = SourceSnapshot.model_validate(raw)
            table = source_table(snapshot)
            dated_sources.append((str(snapshot_id), {str(row["business_date"]) for row in table["rows"]}))
            for row in table["rows"]:
                source_values.setdefault(str(row["business_date"]), {}).update(row["values"])
            if snapshot.static_record:
                assert raw["observations"] is None
    return source_values, snapshots, dated_sources


def manual_values(plan, definition, day, field, source_values):
    """按明确线性真值生成最终指标，保留单位量纲且不填补任何真实观测。"""
    values = dict(source_values.get(day, {}))
    variables = {v["code"]: v for v in definition["variables"]}
    targets = set(definition["evaluation"]["target_codes"])
    for rule in definition["collection_requirements"]:
        code = rule["variable_code"]
        if rule["source"] == "manual" and code not in targets:
            variable = variables[code]
            low = variable.get("minimum") if variable.get("minimum") is not None else 0
            high = variable.get("maximum")
            span = min((high-low) if high is not None else 10, 10000)
            values[code] = low + span * (.2 + .5 * random_value(plan["seed"], code, day, field))
    features = next(recipe["value"]["features"] for recipe in definition["input_recipes"].values() if recipe["kind"] == "configuration")
    signal = sum((i+1) * values[code] / {"kj_m2": 30000, "kg_ha": 10000, "cm2_plant": 10000, "celsius": 50,
                                                     "percent": 100, "h": 24, "g_kg": 100, "g_plant": 1000}.get(variables[code]["unit"], 100 if variables[code]["unit"] == "mm" else 10)
                 for i, code in enumerate(features)) / sum(range(1, len(features)+1))
    for code in targets:
        variable = variables[code]
        low = variable.get("minimum") if variable.get("minimum") is not None else 0
        high = variable.get("maximum")
        span = high-low if high is not None else {"kg_ha": 10000, "g_plant": 1000, "m2_m2": 8}.get(variable["unit"], 10)
        values[code] = low + span * (.2 + .2 * signal)
    return values


@pytest.mark.parametrize("plan", PLANS, ids=lambda plan: plan["template_id"])
def test_every_current_template_implements_collects_trains_predicts_and_reports(current_catalog, monkeypatch, plan):
    """25份准确模板独立走当前正式合同，记录各层事实与模拟边界。"""
    client, other, growth, qualification = current_catalog
    evidence = {"template_id": plan["template_id"], "template_sha256": plan["template_sha256"], "seed": plan["seed"],
                "data_kind": "synthetic_engineering_acceptance", "qualification": qualification, "stages": {}, "status": "running"}
    try:
        detail = template_view(next(row for row in templates() if row["id"] == plan["template_id"]), include_definition=True)
        assert detail["sha256"] == plan["template_sha256"]
        definition = detail["definition"]
        definition["crop_code"] = plan["crop_code"]
        [method] = [item for item in _profiles(client) if item["component"] == plan["method"]]
        [configured] = adopt_methods(client, [{"id": plan["template_id"], "definition": definition}], [method])
        assert "configuration_error" not in configured, configured
        definition = configured["definition"]
        definition["observation_windows"] = plan["observation_windows"]
        definition["collection_timing"] = {"version": "2.0"}
        resolved = client.post("/api/v1/model-center/collection-items/resolve", json=plan_selection(definition).model_dump(mode="json")).raise_for_status().json()
        assert not resolved["unresolved"], resolved
        definition["collection_plan"] = [{"item_code": item["item_code"], "item_version": item["item_version"],
                                          **({"interval_days": 3, "completion_window": {"duration_days": 3},
                                              "assignment": "specified_collector", "collector_ref": "synthetic-collector"}
                                             if not item["is_automatic"] else {})}
                                         for category in resolved["categories"] for item in category["items"]]
        catalog = growth["crops"][plan["crop_code"]]["stage_catalog"]
        for setting in definition["collection_plan"]:
            item = next(item for category in resolved["categories"] for item in category["items"] if item["item_code"] == setting["item_code"])
            if not item["is_automatic"] and catalog["status"] == "approved":
                setting["growth_stages"] = {"mode": "selected", "template_sha256": catalog["template_sha256"],
                                            "stage_codes": [s["code"] for s in catalog["items"] if not item["requires_tuber_formation"] or (s.get("bbch_code") or "").startswith("4")]}
        saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": definition, "data_kind": "synthetic"}).raise_for_status().json()
        version = client.post(BASE + "/plans/" + saved["design_id"] + "/publish", headers=WRITE, json={"expected_revision": saved["revision"]}).raise_for_status().json()
        assert other.get(BASE + "/plans/" + saved["design_id"]).status_code == 404
        assert client.get(BASE + "/plans/" + saved["design_id"]).json()["configuration"]["definition"] == definition
        evidence["stages"]["save_publish_relations"] = "passed"
        static = any(r["variable_code"].startswith("soil_") and r["catalog_binding"].get("source_system") == "soilgrids_reference_normalization" for r in definition["collection_requirements"])
        target_scales = {r["unit_kind"] for r in definition["collection_requirements"] if r["variable_code"] in definition["evaluation"]["target_codes"]}
        samples = ["P01"] if target_scales == {"point", "quadrat"} else ["Q01", "Q02"]
        member_count = 4 if static else 1
        members, expected, source_ids, task_count, rejected = [], {}, [], 0, 0
        member_sources, anchor_object = {}, None
        for field in range(member_count):
            geometry, point = deepcopy(GEOMETRY), deepcopy(POINT)
            for coordinate in geometry["coordinates"][0]:
                coordinate[0] += field * .02
            point["geometry"]["coordinates"][0] += field * .02
            body = {**BUSINESS, "name": "全模板合成验收-%s-%s" % (plan["template_id"], field), "site_id": 1000 + field,
                    "design_id": saved["design_id"], "design_version_id": version["design_version_id"],
                    "crop_variety_no": plan["crop_variety_no"], "sowing_date": plan["sowing_date"], "harvest_date": plan["harvest_date"],
                    "geometry": geometry, "sampling_points": [point],
                    "collection_locations": [{"item_code": item["item_code"], "item_version": item["item_version"], "point_refs": ["P01"] if item["requires_sampling_points"] else []}
                                             for category in resolved["categories"] for item in category["items"]]}
            base = APPLICATIONS + "/plans/" + saved["design_id"]
            response = client.post(base + "/preview", headers=WRITE, json=body)
            assert response.is_success, response.text
            required = response.json()
            if field == 0:
                anchor_object = required["objects"][0]["object"]
            assert required["evidence_kind"] == "user_supplied"
            bindings = [{"rule_code": rule["rule_code"], "field_ref": obj["object"]["field_ref"],
                         "point_ref": None if rule["unit_kind"] == "field_season" else "P01", "variety_no": plan["crop_variety_no"],
                         "collector_ref": "synthetic-collector", **({"sample_refs": samples} if rule["unit_kind"] in {"plant", "quadrat"} else {})}
                        for rule in required["manual_rules"] for obj in required["objects"]]
            payload = {"study": body, "collection": {"bindings": bindings, "auto_train": False}}
            preview = client.post(base + "/collection-preview?limit=200", headers=WRITE, json=payload).raise_for_status().json()
            assert preview["creates_records"] is False
            if field == 0:
                bad = deepcopy(body)
                bad["crop_variety_no"] = "unregistered-variety"
                assert client.post(base + "/preview", headers=WRITE, json=bad).status_code == 422
                bad = deepcopy(body)
                bad["sampling_points"][0]["geometry"] = {"type": "Point", "coordinates": [120, 42]}
                assert client.post(base + "/preview", headers=WRITE, json=bad).status_code == 422
                rejected += 2
            key = {**WRITE, "Idempotency-Key": str(uuid4())}
            activated = client.post(base + "/activate", headers=key, json={**payload, "preview_sha256": preview["preview_sha256"]}).raise_for_status().json()
            identity = activated["study"]["study_id"]
            assert client.post(base + "/activate", headers=key, json={**payload, "preview_sha256": preview["preview_sha256"]}).raise_for_status().json()["study"]["study_id"] == identity
            members.append(identity)
            prefix = open_study(client, identity)
            runtime = client.app.state.research_runtime
            with runtime.store.store.engine.connect() as connection:
                owner = internal_principal(connection.execute(select(execution_index.c.owner_json).where(execution_index.c.study_id == UUID(identity))).scalar_one())
            source_values, snapshots, dated_sources = collect_sources(client, prefix, owner, UUID(identity), plan, field, monkeypatch)
            member_sources[identity] = dated_sources
            source_ids.extend(snapshots)
            rows = all_calendar(client, prefix)
            actual_keys = {(r["kind"], r["business_date"], r["rule"]["rule_code"], r.get("sample_ref")) for r in rows}
            missing = [r for r in preview["items"] if (r["kind"], r["business_date"], r["rule_code"], r.get("sample_ref")) not in actual_keys]
            evidence["calendar_difference"] = missing
            assert len(rows) == preview["total"], missing
            for task in (row for row in rows if row["kind"] == "manual"):
                assert task["task_id"], task
                values = manual_values(plan, definition, task["business_date"], field, source_values)
                measurements = {item["field_code"]: {"value": values[item["code"]], "unit": item["unit"]} for item in task["rule"]["indicators"]}
                record = {"entry_format": RESULT_ENTRY, "object": task["object"], "point_ref": task.get("point_ref"),
                          "sample_ref": task.get("sample_ref"), "variety_no": task["variety_no"], "observations": [{
                              "record_ref": "synthetic-" + task["task_id"], "observed_on": task["business_date"],
                              "context": {}, "measurements": measurements}]}
                path = prefix + "/collection-tasks/" + task["task_id"] + "/submission"
                if task_count == 0:
                    for mutation in ("missing", "unit", "variety"):
                        bad = deepcopy(record)
                        if mutation == "missing":
                            bad["observations"][0]["measurements"].pop(next(iter(measurements)))
                        elif mutation == "unit":
                            bad["observations"][0]["measurements"][next(iter(measurements))]["unit"] = "wrong_unit"
                        else:
                            bad["variety_no"] = "foreign-variety"
                        assert client.post(path, headers={**COLLECTION, "Idempotency-Key": str(uuid4())}, json=bad).status_code == 422
                        rejected += 1
                    not_ready = client.get(prefix + "/training-readiness").raise_for_status().json()
                    assert not_ready["status"] != "ready", not_ready
                headers = {**COLLECTION, "Idempotency-Key": str(uuid4())}
                receipt = client.post(path, headers=headers, json=record).raise_for_status().json()
                assert client.post(path, headers=headers, json=record).raise_for_status().json() == receipt
                identity_key = task["object"]["field_ref"], task["business_date"], task.get("sample_ref") or task.get("point_ref")
                expected[identity_key] = values
                task_count += 1
        prefix = open_study(client, members[0])
        scope = client.post(prefix + "/training-scope", headers=COLLECTION, json={"study_ids": members, "method": plan["method"]}).raise_for_status().json()
        ready = client.get(prefix + "/training-readiness").raise_for_status().json()
        assert ready["status"] == "ready", ready
        started = client.post(prefix + "/scope-training", headers=COLLECTION).raise_for_status().json()
        assert started["run_id"] == client.post(prefix + "/initial-training", headers=COLLECTION).raise_for_status().json()["run_id"]
        dataset_path = BASE + "/studies/" + members[0] + "/datasets/" + started["dataset_snapshot_id"]
        frozen = client.get(dataset_path).raise_for_status().json()
        observations = frozen["observations"]
        assert observations["rows"]
        for row in observations["rows"]:
            sample = row.get("sample", {})
            key = row["object"]["field_ref"], row["business_date"], sample.get("sample_ref") or sample.get("point_ref")
            assert key in expected, key
            assert all(math.isclose(value, expected[key][code], rel_tol=1e-7, abs_tol=1e-7) for code, value in row["values"].items()), row
        evidence["stages"]["implementation_calendar_final_value_sources_dataset"] = "passed"
        completed, _ = calculate_next(client, ScientificRunner())
        assert completed["status"] == "succeeded", completed
        evidence.update(run_id=started["run_id"], dataset_id=started["dataset_snapshot_id"],
                        frozen_observations=observations, training_result=completed["result_json"])
        model = client.post(prefix + "/scope-training/" + started["run_id"] + "/model", headers=COLLECTION).raise_for_status().json()
        dashboard = client.get(prefix + "/training").raise_for_status().json()
        assert dashboard["run"]["run_id"] == started["run_id"]
        assert dashboard["training_detail"]["dataset"]["dataset_id"] == started["dataset_snapshot_id"]
        assert dashboard["results"]["training_diagnostics"]
        features = set(next(recipe["value"]["features"] for recipe in definition["input_recipes"].values() if recipe["kind"] == "configuration"))
        manual_features = {r["variable_code"] for r in definition["collection_requirements"] if r["source"] == "manual"} & features
        selected_rows = [row for row in observations["rows"] if row["object"] == anchor_object][-4:]
        query = {"columns": [c for c in observations["columns"] if c["code"] in manual_features],
                 "rows": [{**row, "values": {k: v for k, v in row["values"].items() if k in manual_features}} for row in selected_rows]}
        dates = {row["business_date"] for row in selected_rows}
        prediction_sources = [identity for identity, covered in member_sources[members[0]] if covered & dates]
        assert features.isdisjoint(definition["evaluation"]["target_codes"])
        prediction = client.post(BASE + "/studies/" + members[0] + "/predictions", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                                 json={"model_id": model["model_id"], "observations": query, "source_snapshot_ids": prediction_sources}).raise_for_status().json()
        runner = ScientificRunner()
        predicted, _ = calculate_next(client, runner)
        assert predicted["status"] == "succeeded", predicted
        evidence["prediction_result"] = predicted["result_json"]
        assert runner.calls and not any(code.endswith("_training") for code in runner.calls)
        assert client.get(dataset_path).raise_for_status().json() == frozen
        assert client.get(prefix + "/training").raise_for_status().json()["run"]["run_id"] == started["run_id"]
        evidence.update(status="passed", studies=members, design_id=saved["design_id"], design_version_id=version["design_version_id"],
                        scope_id=scope["scope_id"], run_id=started["run_id"], dataset_id=started["dataset_snapshot_id"], model_id=model["model_id"],
                        prediction_run_id=prediction["run_id"], tasks=task_count, sources=len(source_ids), rows=len(observations["rows"]),
                        rejected=rejected, metrics=completed["result_json"]["metrics"], training_detail=dashboard["training_detail"], prediction_components=runner.calls)
        evidence["stages"]["train_model_independent_prediction_report"] = "passed"
    except Exception as exc:
        evidence.update(status="failed", error_type=type(exc).__name__, error=str(exc)[:6000])
        if isinstance(exc, httpx.HTTPStatusError):
            evidence["response"] = exc.response.text[:6000]
        raise
    finally:
        write_evidence(plan, evidence)
