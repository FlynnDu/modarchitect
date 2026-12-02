# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:50
# @Author  : Codex
# @File    : test_collection_activity_chain.py
"""以正式HTTP串联多作业独立安排、三种录入、真实类型列和模型版本血缘。"""

from copy import deepcopy
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url

from modarchitect.persistence.collection_archive_store import archive_tables
from modarchitect.collection_archives import archive_manifest
from modarchitect.persistence.qualify_collection import qualify_collection
from modarchitect.persistence.register_collection_archives import register_collection_archives
from modarchitect.system_inputs import configure_input
from test_direct_business_application import preview_and_bind, open_calendar, POINT, BUSINESS, GEOMETRY
from test_design_api import live_design_api as live_design_api
from test_research_application_portal import WRITE
from test_research_runtime import WORKER, ScientificRunner, calculate_next, profiles_file


def _install_accepted_archive(engine) -> None:
    """仅独立测试库采用已有349份真实投影证据，不用静态计数冒充已验收。"""
    directory = os.getenv("MODARCHITECT_ARCHIVE_PROJECTION_EVIDENCE_DIR")
    if not directory:
        pytest.skip("Requires the exact 349 mapping storage-projection evidence files")
    records = {}
    identity = ("item_code", "item_version", "catalog_key", "field_code", "unit_kind")
    expected = {(item["item_code"], item["item_version"], mapping["catalog_key"], mapping["field_code"], mapping["unit_kind"])
                for item in archive_manifest()["items"] for mapping in item["mappings"]}
    for path in Path(directory).glob("*.json"):
        proof = json.loads(path.read_text(encoding="utf-8"))
        assert proof["status"] == "passed"
        reference = tuple(proof["mapping"][key] for key in identity)
        if reference in expected:
            records[reference] = sha256(path.read_bytes()).hexdigest()
    assert set(records) == expected
    qualify_collection(engine)
    staged = register_collection_archives(engine)
    evidence = {"kind": "engineering_acceptance", **{key: staged[key] for key in (
        "manifest_sha256", "schema_sha256", "environment_sha256")}, "mappings": [
        {**requirement, "status": "passed", "evidence_sha256": records[tuple(requirement[key] for key in identity)]}
        for requirement in staged["qualification_requirements"]]}
    assert register_collection_archives(engine, qualification_evidence=evidence)["state"] == "approved"


def _save(client, plan: dict, business: dict) -> tuple[dict, dict]:
    """经原工作区保存发布，不绕过方案编译或准确目录检查。"""
    saved = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": plan, **business}).raise_for_status().json()
    response = client.post("/api/v1/workspace/plans/" + saved["design_id"] + "/publish", headers=WRITE,
                           json={"expected_revision": saved["revision"]})
    assert response.status_code == 200, response.text
    version = response.json()
    return saved, version


def _revise(client, saved: dict, version: dict, plan: dict) -> tuple[dict, dict]:
    """从准确发布版显式打开草稿，同方案新增版本而不覆盖旧版。"""
    opened = client.post("/api/v1/workspace/design-versions/" + version["design_version_id"] + "/drafts",
                         headers={**WRITE, "Idempotency-Key": str(uuid4())}).raise_for_status().json()
    path = "/api/v1/workspace/plans/" + saved["design_id"]
    updated = client.put(path, headers=WRITE, json={"definition": plan,
                         "expected_revision": opened["revision"]}).raise_for_status().json()
    published = client.post(path + "/publish", headers=WRITE,
                           json={"expected_revision": updated["revision"]}).raise_for_status().json()
    return updated, published


def _values(day: str) -> dict:
    """明确合成资料：两个独立变化因素及线性目标，不作为农业实测或精度结论。"""
    index = (date.fromisoformat(day) - date(2025, 4, 1)).days
    water, phosphorus = 1 + index % 3, 10 + index * index
    return {"irrigation_depth_daily": water, "soil_olsen_p_0_20cm": phosphorus, "soil_nitrate_n_0_20cm": 50 + index, "soil_exchangeable_k_0_20cm": 5 + index ** 3,
            "lai": 0.3 + water * 0.1 + phosphorus * 0.02}


def test_current_archives_save_apply_three_entry_paths_and_preserve_model_lineage(live_design_api, monkeypatch, tmp_path):  # noqa: F811
    """三个人工项独立配置，后经JSON、组JSON、Excel实际落列并用于冻结训练。"""
    client, _ = live_design_api
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "archive-chain-workspace-" * 3)
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "archive-chain-session-" * 3)
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "1")
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    client.base_url = httpx.URL("http://127.0.0.1")
    client._transport.client = ("127.0.0.1", 50000)
    client.get("/api/v1/workspace/session").raise_for_status()
    original_get = httpx.get

    def varieties(url, **kwargs):
        """仅提供明确模拟的品种主档，原采用、实施和采集质量逻辑保持真实。"""
        if "/api/crops/varieties/sim-" in str(url):
            number = str(url).rsplit("/", 1)[1]
            return httpx.Response(200, json={"variety_no": number, "crop_code": number.removeprefix("sim-")},
                                  request=httpx.Request("GET", url))
        return original_get(url, **kwargs)

    monkeypatch.setattr(httpx, "get", varieties)
    url = os.getenv("MODARCHITECT_TEST_ARCHIVE_ADMIN_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated archive PostgreSQL database")
    assert "test" in make_url(url).database and make_url(url).host == "127.0.0.1"
    admin = create_engine(url, hide_parameters=True)
    try:
        qualify_collection(admin)
        source = Path(__file__).parents[1] / "modarchitect/web/designer/system-study.json"
        baseline = json.loads(source.read_bytes())["definition"]
        baseline.update(crop_code="potato", schema_version="1.5", variables=[], collection_requirements=[],
                        collection_timing={"version": "2.0"},
                        observation_windows=[{"start_month_day": "04-01", "end_month_day": "04-12"}])
        for code, role in (("canopy_cover", "covariate"), ("lai", "target")):
            configured = configure_input("sampling_indicator:%s@1.1.0" % code, {}, role)
            baseline["variables"].append(configured["variable"])
            baseline["collection_requirements"].append(configured["requirement"])
        baseline["composition"]["nodes"][-1]["component"]["revision"] = 2
        baseline["input_recipes"]["observations"]["variable_codes"] = ["canopy_cover", "lai"]
        baseline["input_recipes"]["regression_config"] = {"kind": "configuration", "value": {"features": ["canopy_cover"], "targets": ["lai"]},
            "runtime_fields": {"training_end": "training_holdout_cutoff_date"}}
        baseline["evaluation"]["target_codes"] = ["lai"]
        baseline["collection_plan"] = [{"item_code": "manual_obs_potato", "item_version": "2026-11-24.draft.1",
            "interval_days": 1, "completion_window": {"duration_days": 1}, "assignment": "specified_collector", "collector_ref": "original-person"}]
        original, old_version = _save(client, baseline, BUSINESS)
        old_definition = deepcopy(old_version["definition"])
        body = {**BUSINESS, "sowing_date": "2025-04-01", "harvest_date": "2025-08-10", "geometry": GEOMETRY}
        _install_accepted_archive(admin)
        plan = deepcopy(original["configuration"]["definition"])
        plan.update(crop_code="potato", name="合成工程验收：独立作业与实体表", variables=[],
                    collection_requirements=[], collection_timing={"version": "2.0"},
                    observation_windows=[{"start_month_day": "04-01", "end_month_day": "04-12"}])
        plan.pop("collection_plan", None)
        for code, role in (("lai", "target"), ("irrigation_depth_daily", "covariate"), ("soil_olsen_p_0_20cm", "covariate"), ("soil_nitrate_n_0_20cm", "covariate"), ("soil_exchangeable_k_0_20cm", "covariate")):
            key = "sampling_indicator:%s@%s" % (code, "1.1.0" if code == "lai" else "1.0.0")
            configured = configure_input(key, {}, role)
            plan["variables"].append(configured["variable"])
            plan["collection_requirements"].append(configured["requirement"])
        plan["composition"]["nodes"][-1]["component"] = {"code": "multivariate_linear_training", "revision": 2}
        plan["input_recipes"]["observations"]["variable_codes"] = ["irrigation_depth_daily", "soil_olsen_p_0_20cm", "soil_nitrate_n_0_20cm", "soil_exchangeable_k_0_20cm", "lai"]
        plan["input_recipes"]["regression_config"] = {"kind": "configuration",
            "value": {"features": ["irrigation_depth_daily", "soil_olsen_p_0_20cm", "soil_nitrate_n_0_20cm", "soil_exchangeable_k_0_20cm"], "targets": ["lai"],
                      "training_end": "2025-04-08"}, "runtime_fields": {}}
        plan["evaluation"]["target_codes"] = ["lai"]
        response = client.post("/api/v1/model-center/collection-items/resolve", json={"crop_code": "potato",
            "indicators": [{"key": "sampling_indicator:%s@%s" % (r["variable_code"], r["catalog_binding"]["definition_version"])}
                           for r in plan["collection_requirements"]]}).raise_for_status().json()
        assert response["unresolved"] == []
        items = [item for category in response["categories"] for item in category["items"]]
        assert {item["archive"]["profile_code"] for item in items} == {"canopy_survey", "irrigation_daily", "soil_testing"}
        plan["collection_plan"] = [{"item_code": item["item_code"], "item_version": item["item_version"],
            "interval_days": index + 1, "completion_window": {"duration_days": index + 1},
            "assignment": "specified_collector", "collector_ref": "person-%s" % index}
            for index, item in enumerate(items)]
        business = {**{key: body[key] for key in ("name", "provider_name", "company_id", "entity_id", "entity_info_id", "site_id")},
                    "entity_id": 9223372036854775807, "entity_info_id": 9007199254740995, "site_id": 0}
        saved, first = _save(client, plan, business)
        assert [r["interval_days"] for r in first["definition"]["research_plan"]["collection_plan"]] == [1, 2, 3]
        assert len({r["collector_ref"] for r in first["definition"]["research_plan"]["collection_plan"]}) == 3
        frozen_first = deepcopy(first)
        plan = deepcopy(first["definition"]["research_plan"])
        for setting in plan["collection_plan"]:
            setting.update(interval_days=1, completion_window={"duration_days": 1})
        saved, current = _revise(client, saved, first, plan)
        body = {**body, **business, "design_id": saved["design_id"], "design_version_id": current["design_version_id"],
                "crop_variety_no": "sim-potato", "sampling_points": [deepcopy(POINT)],
                "collection_locations": [{"item_code": item["item_code"], "item_version": item["item_version"],
                    "point_refs": ["P01"] if item["requires_sampling_points"] else [],
                    "collectors": [{"point_ref": "P01" if item["requires_sampling_points"] else None,
                        "collector_ref": next(r["collector_ref"] for r in plan["collection_plan"] if r["item_code"] == item["item_code"])}]}
                    for item in items]}
        _, payload = preview_and_bind(client, saved, body)
        payload["collection"]["auto_train"] = True
        result, prefix, events = open_calendar(client, saved, payload)
        assert len(events) == 36
        assert len({e["rule"]["item_code"] for e in events}) == 3
        imports = client.get(prefix + "/collection-import/items").raise_for_status().json()["items"]
        assert len(imports) == 3
        assert client.get(prefix + "/collection-import/group-template").status_code == 422
        soil = next(item for item in imports if "soil_testing" in item["item_code"])
        for event in events:
            if "soil_testing" in event["rule"]["item_code"]:
                continue
            measurements = {i["field_code"]: {"value": _values(event["business_date"])[i["code"]], "unit": i["unit"]}
                            for i in event["rule"]["indicators"]}
            observations = [{"record_ref": "synthetic-" + event["event_id"], "observed_on": event["business_date"],
                             "measurements": measurements}]
            headers = {"X-Collection-Request": "1", "Idempotency-Key": str(uuid4())}
            if event["rule"]["unit_kind"] == "field_season":
                assert event["point_ref"] is None
                endpoint = prefix + "/collection-tasks/" + event["task_id"] + "/submission"
                submission = {"entry_format": "indicator_results_v1", "object": event["object"], "point_ref": None,
                              "variety_no": "sim-potato", "observations": observations}
            else:
                endpoint = prefix + "/collection-calendar/" + event["event_id"] + "/submission"
                detail = client.get(prefix + "/collection-calendar/" + event["event_id"] + "/form").raise_for_status().json()
                submission = {"entry_format": "indicator_results_v1", "event_ids": detail["event_ids"], "observations": observations}
            receipt = client.post(endpoint, headers=headers, json=submission).raise_for_status().json()
            assert client.post(endpoint, headers=headers, json=submission).raise_for_status().json() == receipt
        selected = {key: soil[key] for key in ("item_code", "item_version", "form_code", "form_version")}
        workbook = load_workbook(BytesIO(client.get(prefix + "/collection-import/group-template", params=selected).raise_for_status().content))
        sheet = workbook["采集填报"]
        keys = [cell.value for cell in sheet[1]]
        assert {key for key in keys if key.startswith("value:")} == {"value:soil_olsen_p_0_20cm", "value:soil_nitrate_n_0_20cm", "value:soil_exchangeable_k_0_20cm"}
        for index in range(3, sheet.max_row + 1):
            day = sheet.cell(index, keys.index("business_date") + 1).value
            sheet.cell(index, keys.index("observed_on") + 1).value = day
            for code in ("soil_olsen_p_0_20cm", "soil_nitrate_n_0_20cm", "soil_exchangeable_k_0_20cm"):
                sheet.cell(index, keys.index("value:" + code) + 1).value = _values(day)[code]
        output = BytesIO()
        workbook.save(output)
        workbook.close()
        content = output.getvalue()
        upload = prefix + "/collection-import/groups"
        headers = {"X-Collection-Request": "1", "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
        invalid_book = load_workbook(BytesIO(content))
        invalid_book["采集填报"].cell(3, keys.index("value:soil_nitrate_n_0_20cm") + 1).value = None
        invalid_content = BytesIO()
        invalid_book.save(invalid_content)
        invalid_book.close()
        assert client.post(upload, params={"preview": "false"}, headers=headers, content=invalid_content.getvalue()).status_code == 422
        assert client.post(upload, headers=headers, content=content).status_code == 200
        with admin.connect() as connection:
            table = archive_tables()["soil_testing"]
            assert connection.execute(select(table).where(table.c.study_id == result["study"]["study_id"])).all() == []
        client.post(upload, params={"preview": "false"}, headers=headers, content=content).raise_for_status()
        with admin.connect() as connection:
            for item in items:
                table = archive_tables()[item["archive"]["profile_code"]]
                rows = connection.execute(select(table).where(table.c.study_id == result["study"]["study_id"])).mappings().all()
                assert len(rows) == 12
                assert all(row["company_id"] == business["company_id"] and row["entity_id"] == business["entity_id"]
                           and row["entity_info_id"] == business["entity_info_id"] and row["site_id"] == 0
                           and row["crop_variety_no"] == "sim-potato" for row in rows)
                if item["archive"]["profile_code"] == "soil_testing":
                    assert all(all(row[code] is not None for code in ("soil_olsen_p_0_20cm", "soil_nitrate_n_0_20cm", "soil_exchangeable_k_0_20cm")) for row in rows)
        monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
        readiness = client.get(prefix + "/training-readiness").raise_for_status().json()
        assert readiness["status"] == "ready", readiness
        queued = client.post(prefix + "/collection-application/advance", headers={"X-Collection-Request": "1"}).raise_for_status().json()
        assert queued["run_id"]
        calculate_next(client, ScientificRunner())
        finished = client.post(prefix + "/collection-application/advance", headers={"X-Collection-Request": "1"}).raise_for_status().json()
        assert finished["model_id"], finished
        dashboard = client.get(prefix + "/training").raise_for_status().json()
        assert dashboard["business_context"] == business
        assert dashboard["results"]["training_diagnostics"]
        assert not set(business) & {column["code"] for column in dashboard["observations"]["columns"]}
        assert first == frozen_first and old_version["definition"] == old_definition
        plan["name"] += "：后续编辑"
        _, later = _revise(client, saved, current, plan)
        assert later["design_version_id"] != current["design_version_id"]
        assert client.get(prefix + "/training").raise_for_status().json() == dashboard
    finally:
        admin.dispose()
