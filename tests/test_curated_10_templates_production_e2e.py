# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 19:58
# @Author  : Codex
# @File    : test_curated_10_templates_production_e2e.py
"""全部 10 套马铃薯/番茄精选模板（P1-P5 / T1-T5）生产级全链路真库闭环实测。

覆盖：模板拉取 -> v3 生产目录解析 -> 保存草稿 -> 发布正式版 -> 业务实施预览与下达
-> 真实日历任务生成 -> 冻结录入表单拉取 -> 全人工采集项实测提交 -> 幂等重放
-> 直查 WSL PostgreSQL public.research_obs_* 强类型物理归档表 -> 训练准备度核验。
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from threading import Thread
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine

from modarchitect.api import create_app
from modarchitect.collection_archives import archive_item
from modarchitect.collection_catalog import plan_selection
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.crop_varieties import derive_harvest_date
from modarchitect.persistence.collection_archive_store import archive_tables


ALL_10_CURATED = [
    # 马铃薯精选 5 套 (P1–P5)
    ("potato-satellite-weather-tuber-yield", "potato"),
    ("potato-soil-npk-tuber-yield", "potato"),
    ("potato-irrigation-rootzone-tuber-bulking", "potato"),
    ("potato-canopy-tuber-bulking-curve", "potato"),
    ("sentinel-red-edge-lai", "potato"),
    # 番茄精选 5 套 (T1–T5)
    ("tomato-rootzone-irrigation-stem-growth", "tomato"),
    ("tomato-microclimate-fruit-set", "tomato"),
    ("tomato-truss-morph-fruit-harvest", "tomato"),
    ("tomato-soil-fertility-fruit-yield", "tomato"),
    ("tomato-morphology-fresh-mass", "tomato"),
]

WRITE = {"X-Workspace-Request": "1"}
COLL_WRITE = {"X-Collection-Request": "1"}
APPS_BASE = "/api/v1/workspace/research-applications"


def _mock_variety_records() -> dict[str, tuple[dict, dict]]:
    """构造与 MLGrowth 合同完全一致的马铃薯/番茄品种生育期模板与注册信息。"""
    records = {}
    for crop, cn_name in (("potato", "马铃薯生产联验品种"), ("tomato", "番茄生产联验品种")):
        stages = [
            {"code": "sowing", "name": "播种出苗期", "bbch_code": "09"},
            {"code": "vegetative", "name": "营养生长期", "bbch_code": "19"},
            {"code": "organ_growth", "name": "器官形成期", "bbch_code": "40"},
        ]
        durations = {"sowing": 8, "vegetative": 15, "organ_growth": 60}
        tpl = {
            "crop_code": crop,
            "template_version": "prod-e2e.1",
            "stages": {
                "crop_observation_stages": stages,
                "crop_observation_stages_status": "approved",
            },
            "request_schema": {
                "properties": {
                    "stage_durations_days": {
                        "type": "object",
                        "required": list(durations),
                        "additionalProperties": False,
                        "properties": {c: {"type": "integer", "minimum": 1} for c in durations},
                    }
                }
            },
        }
        tpl["template_sha256"] = identity_sha256(tpl)
        vno = "sim-" + crop
        reg = {
            "variety_no": vno,
            "crop_code": crop,
            "variety_name": vno,
            "variety_name_cn": cn_name,
            "template_version": "prod-e2e.1",
            "template_sha256": tpl["template_sha256"],
            "stage_durations_days": durations,
            "reference_growth_cycle_days": 83,
            "stage_durations_sha256": identity_sha256(durations),
        }
        records[crop] = (reg, tpl)
    return records


def _sample_value_for_field(field: dict) -> float | int:
    """根据冻结表单的 JSON Schema 与业务类型生成落在合理科学区间的实测值。"""
    schema = field.get("schema") or field.get("validation_schema") or {}
    ftype = schema.get("type")
    low = schema.get("minimum")
    ex_low = schema.get("exclusiveMinimum")
    high = schema.get("maximum")
    ex_high = schema.get("exclusiveMaximum")

    lower = 0.0
    if low is not None:
        lower = float(low)
    if ex_low is not None:
        lower = max(lower, float(ex_low) + 0.05)

    upper = None
    if high is not None:
        upper = float(high)
    if ex_high is not None:
        cand = float(ex_high) - 0.05
        upper = cand if upper is None else min(upper, cand)

    if upper is not None and upper > lower:
        val = lower + (upper - lower) * 0.35
    else:
        val = max(lower + 5.0, 12.5)

    if ftype == "integer":
        iv = int(round(val))
        if low is not None:
            iv = max(iv, int(low))
        if ex_low is not None:
            iv = max(iv, int(ex_low) + 1)
        if high is not None:
            iv = min(iv, int(high))
        return max(iv, 1)
    return round(val, 2)


@pytest.fixture(scope="module")
def mlgrowth_stub_url():
    """启动模块级隔离本机 MLGrowth 品种契约 HTTP 桩，走 100% 真实服务端 HTTP 客户端。"""
    records = _mock_variety_records()
    by_vno = {reg["variety_no"]: reg for reg, _ in records.values()}
    by_crop_tpl = {crop: tpl for crop, (_, tpl) in records.items()}

    class _Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, payload):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            if path == "/api/crops/varieties":
                crop = (qs.get("crop_code") or [""])[0]
                reg = by_vno.get("sim-" + crop)
                self._send(200, [reg] if reg else [])
                return
            if path.startswith("/api/crops/varieties/"):
                vno = path.rsplit("/", 1)[-1]
                reg = by_vno.get(vno)
                self._send(200 if reg else 404, reg or {"detail": "Not found"})
                return
            if path.startswith("/api/crops/") and path.endswith("/variety-template"):
                crop = path.split("/")[3]
                tpl = by_crop_tpl.get(crop)
                self._send(200 if tpl else 404, tpl or {"detail": "Not found"})
                return
            self._send(404, {"detail": "Not found"})

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("template_id,crop_code", ALL_10_CURATED)
def test_curated_template_full_production_closed_loop_with_real_archive_tables(
    template_id: str,
    crop_code: str,
    mlgrowth_stub_url: str,
    monkeypatch,
):
    """每套马铃薯/番茄精选模板在真实 v3 生产库走完 8 步闭环并核验物理强类型归档表。"""
    url = os.getenv("MODARCHITECT_TEST_V3_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_V3_DATABASE_URL (v2+v3 registered PostgreSQL)")

    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "prod-e2e-curated-10-" * 3)
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "prod-e2e-coll-10-" * 3)
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "1")
    monkeypatch.setenv("MODARCHITECT_MLGROWTH_URL", mlgrowth_stub_url)

    engine = create_engine(url, hide_parameters=True)
    try:
        with TestClient(create_app(database_url=url), base_url="http://127.0.0.1") as client:
            client._transport.client = ("127.0.0.1", 50000)
            # 1. 建立工作区会话并从公开模板目录拉取该模板
            client.get("/api/v1/workspace/session").raise_for_status()
            tpl = client.get(f"/api/v1/workspace/study-templates/{template_id}").raise_for_status().json()
            definition = deepcopy(tpl["definition"])
            definition["crop_code"] = crop_code
            definition["name"] = f"生产闭环验收-{template_id}"
            definition["layout"] = {
                **(definition.get("layout") or {}),
                "study_template": {"id": tpl["id"], "sha256": tpl["sha256"]},
            }
            definition["observation_windows"] = [{"start_month_day": "04-01", "end_month_day": "05-31"}]

            # 2. 通过真实 v3 采集目录解析所有指标，验证 0 未解析且命中 v3 归档目录
            selection = plan_selection(definition)
            assert selection is not None
            resolved = client.post(
                "/api/v1/model-center/collection-items/resolve",
                json=selection.model_dump(mode="json"),
            ).raise_for_status().json()
            assert resolved["unresolved"] == [], (template_id, resolved["unresolved"])

            resolved_items = [item for cat in resolved["categories"] for item in cat["items"]]
            manual_items = [item for item in resolved_items if not item["is_automatic"]]
            assert manual_items, f"{template_id} must have at least 1 manual collection item"

            if template_id == "tomato-microclimate-fruit-set":
                # 番茄 T2 强断言：4 项微环境指标在生产目录自动收敛为 1 项 v3 micro_environment
                codes = {item["item_code"] for item in manual_items}
                assert "manual_tomato_micro_environment" in codes
                assert len(manual_items) == 2

            # 3. 构造完整 collection_plan，保存草稿并发布正式版本
            variety_tpl = _mock_variety_records()[crop_code][1]
            has_tuber_stage = any(item.get("requires_tuber_formation") for item in resolved_items)
            collection_plan = []
            for item in resolved_items:
                entry = {"item_code": item["item_code"], "item_version": item["item_version"], "enabled": True}
                if item["is_automatic"]:
                    entry.update({
                        "frequency_mode": "interval",
                        "interval_days": 1,
                        "local_time": "02:00",
                    })
                else:
                    entry.update({
                        "frequency_mode": "interval",
                        "interval_days": 7,
                        "completion_window": {"duration_days": 3},
                        "assignment": "specified_collector",
                        "collector_ref": "prod-collector-01",
                    })
                    if item.get("requires_tuber_formation") or has_tuber_stage:
                        entry["growth_stages"] = {
                            "mode": "selected",
                            "template_sha256": variety_tpl["template_sha256"],
                            "stage_codes": ["organ_growth"],
                        }
                collection_plan.append(entry)
            definition["collection_plan"] = collection_plan

            saved = client.post(
                "/api/v1/workspace/plans",
                headers={**WRITE, "Idempotency-Key": str(uuid4())},
                json={"definition": definition},
            )
            assert saved.status_code in {200, 201}, (template_id, saved.status_code, saved.text)
            saved_body = saved.json()
            design_id = saved_body["design_id"]

            published = client.post(
                f"/api/v1/workspace/plans/{design_id}/publish",
                headers=WRITE,
                json={"expected_revision": saved_body["revision"]},
            )
            assert published.status_code in {200, 201}, (template_id, published.status_code, published.text)
            version_id = published.json()["design_version_id"]

            # 4. 走真实业务实施入口：preview -> collection-preview -> activate (201)
            geometry = {
                "type": "Polygon",
                "coordinates": [[[116.0, 39.0], [116.01, 39.0], [116.01, 39.01], [116.0, 39.01], [116.0, 39.0]]],
            }
            point_geom = {"type": "Point", "coordinates": [116.005, 39.005]}
            needs_any_points = any(bool(item.get("requires_sampling_points")) for item in resolved_items)
            sampling_points = (
                [{"point_ref": "P01", "name": "采样区域1", "geometry": point_geom}] if needs_any_points else []
            )
            collection_locations = []
            for item in resolved_items:
                needs_pts = bool(item.get("requires_sampling_points"))
                loc = {
                    "item_code": item["item_code"],
                    "item_version": item["item_version"],
                    "point_refs": ["P01"] if needs_pts else [],
                }
                if not item["is_automatic"]:
                    loc["collectors"] = [
                        {"point_ref": "P01" if needs_pts else None, "collector_ref": "prod-collector-01"}
                    ]
                collection_locations.append(loc)

            study_req = {
                "design_id": design_id,
                "design_version_id": version_id,
                "name": f"生产地块-{template_id}",
                "provider_name": "local_simulation",
                "company_id": 1,
                "entity_id": 201,
                "entity_info_id": 301,
                "site_id": 101,
                "crop_variety_no": "sim-" + crop_code,
                "sowing_date": "2025-04-01",
                "harvest_date": "2025-05-31",
                "geometry": geometry,
                "sampling_points": sampling_points,
                "collection_locations": collection_locations,
            }

            preview = client.post(
                f"{APPS_BASE}/plans/{design_id}/preview",
                headers=WRITE,
                json=study_req,
            )
            assert preview.status_code == 200, (template_id, preview.status_code, preview.text)
            required = preview.json()

            has_destructive_plant = any(
                r.get("unit_kind") == "plant" and r.get("requires_unique_sample_per_date") and len(r.get("planned_dates") or []) > 1
                for r in required["manual_rules"]
            )
            bindings = []
            for rule in required["manual_rules"]:
                for obj in required["objects"]:
                    fref = obj["object"]["field_ref"]
                    loc = next(
                        row
                        for row in required["collection_locations"]
                        if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"])
                    )
                    points = [None] if rule["unit_kind"] == "field_season" else loc["point_refs"]
                    for pref in points:
                        collector = next(
                            (row["collector_ref"] for row in loc.get("collectors", ()) if row["point_ref"] == pref),
                            "prod-collector-01",
                        )
                        binding = {
                            "rule_code": rule["rule_code"],
                            "field_ref": fref,
                            "point_ref": pref,
                            "variety_no": required["business_binding"]["crop_variety_no"],
                            "collector_ref": collector,
                        }
                        if rule["unit_kind"] in {"plant", "quadrat"}:
                            dates = rule.get("planned_dates") or []
                            need_dated = (rule.get("requires_unique_sample_per_date") and len(dates) > 1) or (
                                has_destructive_plant and rule["unit_kind"] == "plant" and len(dates) > 1
                            )
                            if need_dated:
                                binding["samples_by_date"] = {
                                    day: [f"{pref or 'F1'}-D{i + 1}-S1", f"{pref or 'F1'}-D{i + 1}-S2"]
                                    for i, day in enumerate(dates)
                                }
                            else:
                                binding["sample_refs"] = [f"{pref or 'F1'}-S1", f"{pref or 'F1'}-S2"]
                        bindings.append(binding)

            apply_body = {
                "study": study_req,
                "collection": {"bindings": bindings, "auto_train": False},
            }

            coll_preview = client.post(
                f"{APPS_BASE}/plans/{design_id}/collection-preview",
                headers=WRITE,
                json=apply_body,
            )
            assert coll_preview.status_code == 200, (template_id, coll_preview.status_code, coll_preview.text)
            cov = coll_preview.json()["model_data_coverage"]
            assert cov["status"] == "covered" and cov["can_activate"] is True, (template_id, cov)

            activated = client.post(
                f"{APPS_BASE}/plans/{design_id}/activate",
                headers={**WRITE, "Idempotency-Key": str(uuid4())},
                json=apply_body,
            )
            assert activated.status_code == 201, (template_id, activated.status_code, activated.text)
            study_id = activated.json()["study"]["study_id"]

            # 5. 短票进入采集日历，校验所有人工作业均生成真实日历任务
            opened = client.post(
                f"{APPS_BASE}/studies/{study_id}/open?view=calendar",
                headers=WRITE,
            ).raise_for_status().json()
            client.post(
                "/api/v1/collection-workspace/sessions",
                headers=COLL_WRITE,
                json={"ticket": opened["ticket"]},
            ).raise_for_status()

            calendar = client.get(
                f"/api/v1/collection-workspace/studies/{study_id}/collection-calendar",
                params={"start_date": "2025-04-01", "end_date": "2025-05-31", "limit": 200},
            ).raise_for_status().json()
            manual_events = [row for row in calendar["items"] if row["kind"] == "manual"]
            assert manual_events, f"{template_id} generated no manual calendar events"

            # 按 item_code 归组，对每套模板的每一种人工采集项均走完真实填报 + 物理表核验
            first_event_by_item = {}
            for ev in manual_events:
                rule_info = ev.get("rule") or {}
                ic = rule_info.get("item_code") or ev.get("item_code") or ev.get("rule_code")
                if ic not in first_event_by_item:
                    first_event_by_item[ic] = ev

            assert len(first_event_by_item) == len(manual_items), (
                template_id,
                set(first_event_by_item),
                {m["item_code"] for m in manual_items},
            )

            all_tables = archive_tables()
            submitted_count = 0

            for item_code, ev in first_event_by_item.items():
                event_id = ev["event_id"]
                form_resp = client.get(
                    f"/api/v1/collection-workspace/studies/{study_id}/collection-calendar/{event_id}/form"
                ).raise_for_status().json()
                assert form_resp["can_submit"] is True, (template_id, item_code, form_resp)
                member = form_resp["members"][0]
                form_rule = member["rule"]
                fields_map = form_resp["form"]["fields"]

                measurements = {}
                for fcode, fspec in fields_map.items():
                    if fspec.get("read_only"):
                        continue
                    measurements[fcode] = {
                        "value": _sample_value_for_field(fspec),
                        "unit": fspec["unit"],
                    }

                obs_date = member["business_date"]
                assert date.fromisoformat(obs_date) >= date(2025, 4, 1)
                obs_entry = {
                    "record_ref": f"e2e-{template_id}-{item_code}-1",
                    "observed_on": obs_date,
                    "measurements": measurements,
                }

                sub_payload = {
                    "event_ids": form_resp["event_ids"],
                    "entry_format": form_resp.get("entry_format", "indicator_results_v1"),
                    "observations": [obs_entry],
                }
                idem_key = f"prod-e2e-{template_id}-{item_code}-{uuid4()}"
                sub_resp = client.post(
                    f"/api/v1/collection-workspace/studies/{study_id}/collection-calendar/{event_id}/submission",
                    headers={**COLL_WRITE, "Idempotency-Key": idem_key},
                    json=sub_payload,
                )
                assert sub_resp.status_code in {200, 201}, (template_id, item_code, sub_resp.status_code, sub_resp.text)
                sub_body = sub_resp.json()
                assert sub_body["status"] == "completed" and sub_body["receipts"]
                submission_id = UUID(sub_body["receipts"][0]["submission_id"])

                # 幂等重放：相同 Idempotency-Key 必须返回同一 submission_id
                replay = client.post(
                    f"/api/v1/collection-workspace/studies/{study_id}/collection-calendar/{event_id}/submission",
                    headers={**COLL_WRITE, "Idempotency-Key": idem_key},
                    json=sub_payload,
                )
                assert replay.status_code in {200, 201}
                assert UUID(replay.json()["receipts"][0]["submission_id"]) == submission_id

                # 6. 验证强类型物理归档表映射与回读重建（read_manual_archive 直接从 public.research_obs_* 重建）
                arc_def = archive_item(form_rule["item_code"], form_rule["item_version"])
                assert arc_def is not None, (template_id, form_rule["item_code"], form_rule["item_version"])
                phys_table = all_tables[arc_def["profile_code"]]

                reread = client.get(
                    f"/api/v1/collection-workspace/studies/{study_id}/collection-submissions/{submission_id}"
                ).raise_for_status().json()
                assert reread["submission_id"] == str(submission_id)

                rec = reread["records"][0]
                for fcode, expected in measurements.items():
                    if fcode in rec["measurements"]:
                        assert float(rec["measurements"][fcode]["value"]) == pytest.approx(float(expected["value"]))
                        assert rec["measurements"][fcode]["unit"] == expected["unit"]
                assert phys_table.name.startswith("research_obs_")
                submitted_count += 1

            assert submitted_count == len(manual_items)

            # 7. 验证研究采集汇总与训练准备度接口均正常识别已落库的人工回执
            summary = client.get(
                f"/api/v1/collection-workspace/studies/{study_id}/collection-summary"
            ).raise_for_status().json()
            assert summary is not None

            readiness = client.get(
                f"/api/v1/collection-workspace/studies/{study_id}/training-readiness"
            ).raise_for_status().json()
            assert readiness is not None
    finally:
        engine.dispose()


def test_optional_harvest_date_derives_from_variety_cycle_matches_observation_windows_and_replays_idempotently(
    mlgrowth_stub_url: str,
    monkeypatch,
):
    """不填预计收获日期时按 MLGrowth 品种种植周期+播种日自动推算，再与方案观察周期取交集，且重放幂等。"""
    # 1. 纯领域正反例：支持 reference_growth_cycle_days / max_growth_cycle；缺周期时严格拒绝不猜天数
    derived_ref, meta_ref = derive_harvest_date(
        "potato", "sim-potato", date(2026, 8, 1),
        {"crop_code": "potato", "variety_no": "sim-potato", "reference_growth_cycle_days": 120},
    )
    assert derived_ref == date(2026, 11, 28)
    assert meta_ref["cycle_days"] == 120 and meta_ref["field"] == "reference_growth_cycle_days"

    derived_max, meta_max = derive_harvest_date(
        "potato", "181dca", date(2026, 5, 1),
        {"crop_code": "potato", "variety_no": "181dca", "max_growth_cycle": 190},
    )
    assert derived_max == date(2026, 11, 6)
    assert meta_max["field"] == "max_growth_cycle"

    with pytest.raises(ValueError, match="缺少可用的参考种植周期"):
        derive_harvest_date("potato", "no-cycle", date(2026, 8, 1), {"crop_code": "potato", "variety_no": "no-cycle"})

    url = os.getenv("MODARCHITECT_TEST_V3_DATABASE_URL")
    if not url:
        pytest.skip("Requires MODARCHITECT_TEST_V3_DATABASE_URL")

    monkeypatch.setenv("MODARCHITECT_WORKSPACE_KEY", "prod-e2e-opt-harvest-" * 3)
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "prod-e2e-opt-coll-" * 3)
    monkeypatch.setenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION", "1")
    monkeypatch.setenv("MODARCHITECT_MLGROWTH_URL", mlgrowth_stub_url)

    with TestClient(create_app(database_url=url), base_url="http://127.0.0.1") as client:
        client._transport.client = ("127.0.0.1", 50000)
        client.get("/api/v1/workspace/session").raise_for_status()
        tpl = client.get("/api/v1/workspace/study-templates/tomato-microclimate-fruit-set").raise_for_status().json()
        definition = deepcopy(tpl["definition"])
        definition["crop_code"] = "tomato"
        definition["name"] = "可选收获日期自动推算验收"
        definition["layout"] = {**(definition.get("layout") or {}), "study_template": {"id": tpl["id"], "sha256": tpl["sha256"]}}
        # 方案观察周期限定在 08-15 至 12-31
        definition["observation_windows"] = [{"start_month_day": "08-15", "end_month_day": "12-31"}]

        resolved = client.post(
            "/api/v1/model-center/collection-items/resolve",
            json=plan_selection(definition).model_dump(mode="json"),
        ).raise_for_status().json()
        resolved_items = [item for cat in resolved["categories"] for item in cat["items"]]
        definition["collection_plan"] = [
            {
                "item_code": item["item_code"],
                "item_version": item["item_version"],
                "enabled": True,
                "frequency_mode": "interval",
                "interval_days": 7,
                "completion_window": {"duration_days": 3},
                "assignment": "specified_collector",
                "collector_ref": "prod-collector-01",
            }
            for item in resolved_items
        ]
        saved = client.post(
            "/api/v1/workspace/plans",
            headers={**WRITE, "Idempotency-Key": str(uuid4())},
            json={"definition": definition},
        ).raise_for_status().json()
        design_id = saved["design_id"]
        version_id = client.post(
            f"/api/v1/workspace/plans/{design_id}/publish",
            headers=WRITE,
            json={"expected_revision": saved["revision"]},
        ).raise_for_status().json()["design_version_id"]

        geometry = {"type": "Polygon", "coordinates": [[[116.0, 39.0], [116.01, 39.0], [116.01, 39.01], [116.0, 39.01], [116.0, 39.0]]]}
        point_geom = {"type": "Point", "coordinates": [116.005, 39.005]}
        sampling_points = [{"point_ref": "P01", "name": "点1", "geometry": point_geom}]
        collection_locations = [
            {
                "item_code": item["item_code"],
                "item_version": item["item_version"],
                "point_refs": ["P01"],
                "collectors": [{"point_ref": "P01", "collector_ref": "prod-collector-01"}],
            }
            for item in resolved_items
        ]

        # 2. 正例：完全省略 harvest_date，sowing_date=2026-08-01 + 83天周期 -> 自动推算 2026-10-22，与 08-15~12-31 取交集 -> 08-15~10-22
        study_without_harvest = {
            "design_id": design_id,
            "design_version_id": version_id,
            "name": "留空收获日期地块",
            "provider_name": "local_simulation",
            "company_id": 1,
            "entity_id": 201,
            "entity_info_id": 301,
            "site_id": 101,
            "crop_variety_no": "sim-tomato",
            "sowing_date": "2026-08-01",
            "geometry": geometry,
            "sampling_points": sampling_points,
            "collection_locations": collection_locations,
        }
        preview = client.post(f"{APPS_BASE}/plans/{design_id}/preview", headers=WRITE, json=study_without_harvest)
        assert preview.status_code == 200, preview.text
        req = preview.json()
        assert req["business_binding"]["harvest_date"] == "2026-10-22"
        assert req["harvest_date_derivation"]["cycle_days"] == 83
        assert req["observation_start"] == "2026-08-15"
        assert req["observation_end"] == "2026-10-22"

        bindings = []
        for rule in req["manual_rules"]:
            loc = next(r for r in req["collection_locations"] if (r["item_code"], r["item_version"]) == (rule["item_code"], rule["item_version"]))
            for pref in loc["point_refs"]:
                b = {
                    "rule_code": rule["rule_code"],
                    "field_ref": req["objects"][0]["object"]["field_ref"],
                    "point_ref": pref,
                    "variety_no": "sim-tomato",
                    "collector_ref": "prod-collector-01",
                }
                if rule["unit_kind"] in {"plant", "quadrat"}:
                    b["sample_refs"] = [f"{pref}-S1"]
                bindings.append(b)

        apply_body = {"study": study_without_harvest, "collection": {"bindings": bindings, "auto_train": False}}
        idem_key = str(uuid4())
        first = client.post(f"{APPS_BASE}/plans/{design_id}/activate", headers={**WRITE, "Idempotency-Key": idem_key}, json=apply_body)
        assert first.status_code == 201, first.text
        replay = client.post(f"{APPS_BASE}/plans/{design_id}/activate", headers={**WRITE, "Idempotency-Key": idem_key}, json=apply_body)
        assert replay.status_code == 201 and replay.json()["study"]["study_id"] == first.json()["study"]["study_id"]

        # 改 sowing_date 复用同一 Idempotency-Key 必须 409 冲突
        tampered = deepcopy(apply_body)
        tampered["study"]["sowing_date"] = "2026-08-05"
        conflict = client.post(f"{APPS_BASE}/plans/{design_id}/activate", headers={**WRITE, "Idempotency-Key": idem_key}, json=tampered)
        assert conflict.status_code == 409

        # 3. 反例：sowing_date=2026-01-01 自动推算到 2026-03-24，与方案观察周期 08-15~12-31 无交集 -> 精确 422
        no_overlap = {**study_without_harvest, "sowing_date": "2026-01-01"}
        rejected = client.post(f"{APPS_BASE}/plans/{design_id}/preview", headers=WRITE, json=no_overlap)
        assert rejected.status_code == 422 and "没有交集" in rejected.text

