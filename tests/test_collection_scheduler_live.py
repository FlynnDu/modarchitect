# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 13:40
# @Author  : Codex
# @File    : test_collection_scheduler_live.py
"""WSL 独立海豚的真实分钟计划、采集投递、隔离训练和模型闭环。"""

from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
from threading import Thread
import time
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
import pytest

from modarchitect.input_sources.transport import ProviderSession
from modarchitect.runtime import worker
from modarchitect.runtime.containers import Artifact
from modarchitect.runtime.scheduler import DolphinScheduler
from modarchitect.system_inputs import configure_input
from test_collection_tasks_api import _approved_for_test, maize as maize
from test_design_api import AUTH, ROOT as BUSINESS, SELECTION, live_design_api as live_design_api
from test_input_acquisition import weather_response

ROOT = Path(__file__).parents[1]
FOLDER = ROOT / ".ops/study-loop-20261127"


class WslRunner:
    """只替换 Windows 到 WSL 的传输，内部继续使用生产 ContainerRunner。"""

    def call(self, component, profile, parameters, inputs):
        """每次准确调用在本任务目录封存；实际容器仍无网络、只读且为普通用户。"""
        directory = FOLDER / "live-component-calls" / str(uuid4())
        directory.mkdir(parents=True)
        for port, artifact in inputs.items():
            (directory / ("input-" + port + ".json")).write_bytes(artifact.raw)
        (directory / "request.json").write_text(json.dumps({"component": component, "profile": profile, "parameters": parameters, "inputs": list(inputs)}), encoding="utf-8")
        relative = directory.relative_to(ROOT).as_posix()
        command = ["wsl.exe", "-d", "Ubuntu", "--exec", "env", "PYTHONPATH=/mnt/e/python/modarchitect:/mnt/e/python/modarchitect/.ops/sigmoid-curves-20261126/verifier-deps", "python3", "/mnt/e/python/modarchitect/.ops/study-loop-20261127/wsl_component_call.py", "/mnt/e/python/modarchitect/" + relative]
        result = subprocess.run(command, capture_output=True, timeout=150, check=False)
        if result.returncode:
            raise ValueError("WSL isolated component verification failed")
        ports = json.loads((directory / "outputs.json").read_bytes())
        return {port: Artifact((directory / ("output-" + port + ".json")).read_bytes()) for port in ports}

    def close(self):
        """每次调用的原生客户端和匿名卷由生产运行器自行释放。"""


@pytest.mark.scheduler_live
def test_real_minute_scheduler_collects_then_trains_in_isolated_containers(maize, monkeypatch):
    """只模拟业务授权、表单审核和外部天气，实际海豚及计算镜像不替换。"""
    if os.getenv("MODARCHITECT_TEST_LOCAL_DS") != "1":
        pytest.skip("Explicit dedicated local WSL scheduler acceptance is required")
    settings = json.loads((FOLDER / "scheduler.private.json").read_bytes())
    resources = json.loads((FOLDER / "scheduler-resources.json").read_bytes())
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    key = secrets.token_hex(32)
    trigger_key = secrets.token_hex(32)
    worker_headers = {"X-Research-Worker-Key": key}
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", key)
    monkeypatch.setenv("MODARCHITECT_COLLECTION_TRIGGER_KEY", trigger_key)
    monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")
    profile_map = {key: value for key, value in json.loads((FOLDER / "sample-profiles.json").read_bytes()).items()
                   if key.startswith("random_forest_")}
    profile_map.update(json.loads((ROOT / "components/training_diagnostics/runtime-profiles.json").read_bytes()))
    profiles_path = FOLDER / "live-runtime-profiles.json"
    profiles_path.write_text(json.dumps(profile_map), encoding="utf-8")
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_path))
    _approved_for_test(monkeypatch)
    plan = json.loads((ROOT / "modarchitect/web/designer/system-study.json").read_bytes())["definition"]
    inputs = [configure_input("variable_source:temperature_mean_daily@1.0.0", {}),
              configure_input("sampling_indicator:lai@1.1.0", {}, "target")]
    plan.update(schema_version="1.5", crop_code="maize", name="模拟工程验收：采集日历与训练闭环",
                variables=[row["variable"] for row in inputs], collection_requirements=[{**row["requirement"], "interval_days": 1} for row in inputs])
    plan["composition"]["nodes"][-1]["component"] = {"code": "random_forest_training", "revision": 2}
    plan["input_recipes"]["observations"]["variable_codes"] = [row["variable"]["code"] for row in inputs]
    plan["input_recipes"]["regression_config"] = {"kind": "configuration", "value": {"features": ["temperature_mean_daily"], "targets": ["lai"], "seed": 17}, "runtime_fields": {"training_end": "training_holdout_cutoff_date"}}
    plan["evaluation"]["target_codes"] = ["lai"]
    from modarchitect.collection_catalog import plan_selection

    resolved = maize.post("/api/v1/model-center/collection-items/resolve", json=plan_selection(plan).model_dump(mode="json")).raise_for_status().json()
    assert not resolved["unresolved"]
    plan["collection_plan"] = [{"item_code": item["item_code"], "item_version": item["item_version"], "interval_days": 1,
                                 "local_time": "09:00", "assignment": "field_manager"}
                                for category in resolved["categories"] for item in category["items"]]
    configuration = maize.post(BUSINESS + "/configurations/draft", headers=AUTH, json=plan).raise_for_status().json()
    saved = maize.post(BUSINESS + "/design-saves", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={"configuration": configuration}).raise_for_status().json()
    published = maize.post(BUSINESS + "/design-drafts/" + saved["design_id"] + "/publish", headers=AUTH,
                           json={"expected_revision": saved["revision"]}).raise_for_status().json()
    created = maize.post(BUSINESS + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
        "design_version_id": published["design_version_id"], "observation_start": "2025-04-01", "observation_end": "2025-04-20",
        "fields": {"selection": {**SELECTION, "crop_code": "maize"}, "field_refs": ["field-a", "field-b"]},
        "point_refs": ["field-a-point", "field-b-point"],
    }).raise_for_status().json()
    study = BUSINESS + "/studies/" + created["study_id"]
    exchanges = []
    original_request = maize.request

    def capture(method, url, **kwargs):
        """只收集业务协议，内部派发凭据与授权头不进入验收文档。"""
        response = original_request(method, url, **kwargs)
        if str(url).startswith(study) and not str(url).endswith("viewer-sessions"):
            exchanges.append({"method": method, "path": str(url), "request": kwargs.get("json"),
                              "status": response.status_code, "response": response.json()})
        return response

    monkeypatch.setattr(maize, "request", capture)
    required = maize.get(study + "/collection-application/requirements", headers=AUTH).raise_for_status().json()
    bindings = [{"rule_code": rule["rule_code"], "field_ref": point["object"]["field_ref"], "point_ref": point["point_ref"],
                 "variety_no": "simulated-maize-variety", "collector_ref": "simulated-collector"}
                for rule in required["manual_rules"] for point in required["sampling_points"]]
    maize.post(study + "/collection-application", headers=AUTH, json={"bindings": bindings}).raise_for_status()
    window = {"start_date": "2025-04-01", "end_date": "2025-04-21", "limit": 200}
    calendar = maize.get(study + "/collection-calendar", headers=AUTH, params=window).raise_for_status().json()["items"]
    for task in calendar:
        if task["kind"] != "manual":
            continue
        day = task["business_date"]
        value = 1 + (date.fromisoformat(day) - date(2025, 4, 1)).days * .04
        payload = {"object": task["object"], "point_ref": task["point_ref"], "variety_no": task["variety_no"], "observations": [{
            "record_ref": "simulated-" + task["point_ref"] + "-" + day, "observed_at": day + "T09:00:00+08:00",
            "evidence_refs": ["simulated-field-observation"], "measurements": {"lai_point": {"value": value, "unit": "m2_m2"}},
        }]}
        maize.post(study + "/collection-tasks/" + task["task_id"] + "/submission", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=payload).raise_for_status()
    assert maize.get(study + "/training-readiness", headers=AUTH).json()["status"] == "waiting_collection"

    class InternalClient:
        """只替换 Worker 到本次隔离 API 的网络传输，内部 HTTP 协议照常校验。"""
        def __enter__(self):
            """复用当前测试服务生命周期。"""
            return self

        def __exit__(self, *args):
            """测试夹具负责 API 最终清理。"""

        def post(self, path, **kwargs):
            """全局 Worker 凭据只在内部传输使用。"""
            return maize.post(path, headers=worker_headers, **kwargs)

    def provider(request):
        """模拟未提供的天气 HTTP 边界，实际适配器仍核验单位、日期与来源。"""
        assert request.url.host == "archive-api.open-meteo.com"
        first = date.fromisoformat(request.url.params["start_date"])
        last = date.fromisoformat(request.url.params["end_date"])
        data = weather_response(first, last)
        offset = (first - date(2025, 4, 1)).days
        data["daily"]["temperature_2m_mean"] = [15 + offset * .2]
        data["daily_units"]["temperature_2m_mean"] = "°C"
        return httpx.Response(200, json=data)

    def source_session(transport=None, **kwargs):
        """仅本测试的提供商连接使用模拟传输，海豚客户端保持真实 HTTP。"""
        return ProviderSession(httpx.MockTransport(provider), **kwargs)

    monkeypatch.setattr(worker, "api_client", InternalClient)
    monkeypatch.setattr(worker, "ContainerRunner", WslRunner)
    monkeypatch.setattr("modarchitect.input_sources.service.ProviderSession", source_session)
    callbacks = []
    worker_client = TestClient(worker.app, raise_server_exceptions=False)

    class Handler(BaseHTTPRequestHandler):
        """局域网仅开放三个 Worker 受限回调，不开放业务或通用内部 API。"""
        def log_message(self, *args):
            """不记录请求中的单任务凭据或触发头。"""

        def do_GET(self):
            """仅用于本地容器到回调端点的连通检查。"""
            content = b'{"status":"ok","scope":"simulated_acceptance"}'
            self.send_response(200 if self.path == "/health" else 404)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self):
            """原封不动进入正式 Worker 路由，身份、租约、校验及回传均保留。"""
            if self.path not in {"/collection-tick", "/acquire", "/execute"}:
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                self.send_error(413)
                return
            content = self.rfile.read(length)
            result = worker_client.post(self.path, content=content, headers={"Content-Type": "application/json",
                "X-Collection-Trigger-Key": self.headers.get("X-Collection-Trigger-Key", "")})
            callbacks.append({"path": self.path, "status": result.status_code})
            self.send_response(result.status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(result.content)))
            self.end_headers()
            self.wfile.write(result.content)

    server = ThreadingHTTPServer(("127.0.0.1", 19283), Handler)
    server.daemon_threads = True
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    docker = ["wsl.exe", "-d", "Ubuntu", "--exec", "docker"]
    container = "modarchitect-loop-ds-test-20261127"
    result = subprocess.run([*docker, "exec", container, "id", "loop_test"], capture_output=True)
    if result.returncode:
        subprocess.run([*docker, "exec", container, "useradd", "--create-home", "loop_test"], check=True, capture_output=True)
    secret_path = FOLDER / "trigger-curl.private.conf"
    secret_path.write_text('header = "X-Collection-Trigger-Key: %s"\n' % trigger_key, encoding="utf-8")
    subprocess.run([*docker, "cp", "/mnt/e/python/modarchitect/.ops/study-loop-20261127/trigger-curl.private.conf", container + ":/tmp/collection-trigger-curl.conf"], check=True, capture_output=True)
    for command in (("chown", "loop_test:loop_test", "/tmp/collection-trigger-curl.conf"), ("chmod", "0400", "/tmp/collection-trigger-curl.conf")):
        subprocess.run([*docker, "exec", container, *command], check=True, capture_output=True)
    connectivity = subprocess.run([*docker, "exec", container, "curl", "--silent", "--fail", "--max-time", "8", "http://127.0.0.1:19283/health"], capture_output=True)
    assert connectivity.returncode == 0, "Local Dolphin worker cannot reach the restricted acceptance callback"
    scheduler = DolphinScheduler()
    dispatches = []
    clock_base = "projects/" + settings["MODARCHITECT_DS_PROJECT"]
    try:
        scheduler.prepare_source_environment()
        response = scheduler.client.post(clock_base + "/schedules/%s/online" % resources["schedule_id"])
        assert response.json()["code"] == 0
        checked = maize.get("/internal/v1/collection-calendar/scheduler", headers=worker_headers).raise_for_status().json()
        assert checked["status"] == "online"
        deadline = time.monotonic() + 330
        previous = None
        while time.monotonic() < deadline:
            for base, submit, identity, segment in (("/internal/v1/input-acquisitions", scheduler.submit_acquisition, "acquisition_id", "/"),
                                                     ("/internal/v1/research", scheduler.submit, "run_id", "/runs/")):
                job = maize.post(base + "/dispatch/next", headers=worker_headers).raise_for_status().json()["job"]
                if job:
                    scheduler_id = submit(job)
                    maize.post(base + segment + job[identity] + "/dispatch", headers=worker_headers,
                               json={"scheduler_id": scheduler_id}).raise_for_status()
                    dispatches.append({"kind": identity, "identity": job[identity], "scheduler_id": scheduler_id})
            view = maize.get(study + "/training", headers=AUTH).raise_for_status().json()
            progress = (view["training"]["status"], len(dispatches), len(callbacks))
            if progress != previous:
                print("Local live loop", progress, flush=True)
                previous = progress
            if view["application"]["model_id"]:
                break
            time.sleep(.25)
        assert view["application"]["model_id"], {"training": view["training"], "callbacks": callbacks, "dispatches": len(dispatches)}
        assert len([row for row in dispatches if row["kind"] == "acquisition_id"]) == 40
        assert len([row for row in dispatches if row["kind"] == "run_id"]) == 1
        assert all(row["status"] == 200 for row in callbacks), callbacks
        assert view["results"]["training_diagnostics"] and len(view["observations"]["rows"]) == 40
        final_calendar = maize.get(study + "/collection-calendar", headers=AUTH, params=window).raise_for_status().json()["items"]
        assert len(final_calendar) == 80 and all(row["status"] == "completed" for row in final_calendar)
        automatic = next(row for row in final_calendar if row["kind"] == "automatic")
        source_form = maize.get(study + "/collection-calendar/" + automatic["event_id"] + "/source-data", headers=AUTH).raise_for_status().json()
        assert source_form["forms"] and source_form["forms"][0]["observations"]["rows"]
        (FOLDER / "live-scheduler-proof.json").write_text(json.dumps({"evidence_kind": "real_local_scheduler_and_isolated_components_with_simulated_business_and_provider_boundary",
            "study_id": created["study_id"], "resources": resources, "dispatches": dispatches, "callbacks": callbacks,
            "calendar_events": len(final_calendar), "dataset_rows": len(view["observations"]["rows"]),
            "run": view["run"], "model_id": view["application"]["model_id"], "metrics": view["results"]["metrics"]}, ensure_ascii=False, indent=2), encoding="utf-8")
        (FOLDER / "collection-loop-api-exchanges.json").write_text(json.dumps({"evidence_kind": "simulated_external_boundary", "exchanges": exchanges}, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        scheduler.client.post(clock_base + "/schedules/%s/offline" % resources["schedule_id"])
        scheduler.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        worker_client.close()
