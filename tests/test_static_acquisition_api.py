# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 21:00
# @Author  : Codex
# @File    : test_static_acquisition_api.py
"""静态快照通过真实API领取、回传、隔离存储和投影，不伪造逐日源记录。"""

import base64
from hashlib import sha256
from uuid import uuid4

import pytest

from modarchitect.input_sources.service import execute_acquisition
from modarchitect.input_sources.contracts import SourceSnapshot, source_table, match_snapshots
from modarchitect.input_sources.soil import SoilGridsSource
from modarchitect.system_inputs import configure_input
from test_input_acquisition import source_plan, source_request, SOURCE_INTERNAL
from test_research_runtime import BASE, WORKER, WRITE, runtime_clients as runtime_clients


@pytest.mark.usefixtures("legacy_field_directory")
def test_static_source_api_seals_one_value_preserves_windows_and_authorization(runtime_clients, monkeypatch):
    """官方网络用明确替身；准确合同、数据库和所有服务端质量校验都真实执行。"""
    client, other = runtime_clients
    plan = source_plan()
    soil = configure_input("variable_source:soil_clay@1.0.0", {"depth": "0-5cm", "statistic": "mean"})
    plan["variables"][1] = soil["variable"]
    plan["collection_requirements"][1] = soil["requirement"]
    plan["input_recipes"]["observations"]["variable_codes"] = ["lai", "soil_clay"]
    plan["input_recipes"]["regression_config"]["value"]["features"] = ["soil_clay"]
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan}).raise_for_status().json()
    request = {**source_request(), "end_date": "2025-04-01", "reference_windows": [{"start_date": "2025-04-01", "end_date": "2025-04-30"}]}
    url = BASE + "/plans/" + saved["design_id"] + "/input-acquisitions"
    headers = {**WRITE, "Idempotency-Key": str(uuid4())}
    acquisition = client.post(url, headers=headers, json=request).raise_for_status().json()
    assert client.post(url, headers=headers, json=request).json() == acquisition
    identity = acquisition["acquisition_id"]
    job = client.post(SOURCE_INTERNAL + "/dispatch/next", headers=WORKER).raise_for_status().json()["job"]
    assert job["acquisition_id"] == identity
    claim = client.post(SOURCE_INTERNAL + "/claim", headers=WORKER, json=job).raise_for_status().json()
    calls = []
    def pixel(self, name, depth, point):
        """替换外部像元读取，证据保存替身性质及准确摘要。"""
        calls.append(name)
        raw = b"explicit simulated soil pixel for isolated acceptance"
        return (233 if name == "clay" else 130), (1000, 2000), ({"url": "https://example.invalid/simulated-soil",
            "sha256": sha256(raw).hexdigest(), "body_base64": base64.b64encode(raw).decode()},)
    monkeypatch.setattr(SoilGridsSource, "_pixel", pixel)
    result = execute_acquisition(claim["input"], lambda: None)
    assert len(result) == 1 and calls == ["clay", "bdod"]
    complete = {"attempt_id": claim["attempt_id"], "result": {"snapshots": result}}
    done = client.post(SOURCE_INTERNAL + "/" + identity + "/complete", headers=WORKER, json=complete).raise_for_status().json()
    assert done == client.post(SOURCE_INTERNAL + "/" + identity + "/complete", headers=WORKER, json=complete).json()
    [snapshot_id] = done["snapshot_ids"]
    path = BASE + "/input-snapshots/" + snapshot_id
    assert other.get(path).status_code == 404
    view = client.get(path).raise_for_status().json()
    assert view["observations"] is None and view["static_record"]["value"] == 23.3
    assert view["reference_windows"] == request["reference_windows"]
    snapshot = SourceSnapshot.model_validate(client.get(path + "/evidence").raise_for_status().json()["snapshot"])
    projected = source_table(snapshot, {"2025-04-01", "2025-04-15", "2025-04-30", "2025-05-01"})
    assert len(projected["rows"]) == 3
    match_snapshots([snapshot], soil["requirement"], projected, "soil_clay")
