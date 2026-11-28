# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 00:27
# @Author  : Codex
# @File    : test_sample_scheduler_live.py
"""在显式指定的隔离环境验证真实调度、Worker、镜像和模拟业务观测闭环。"""

import json
import os
from pathlib import Path
import subprocess
from threading import Thread
import time

import httpx
import pytest
import uvicorn

from modarchitect.runtime.scheduler import DolphinScheduler
from test_collection_sample_contracts import sample_cycle
from test_collection_tasks_api import maize  # noqa: F401
from test_design_api import AUTH, live_design_api  # noqa: F401
from test_research_runtime import INTERNAL, WORKER, profiles_file


@pytest.mark.provider_live
@pytest.mark.parametrize(("algorithm", "kind", "target", "version"), [
    ("multivariate_linear", "point", "canopy_cover", "1.1.0"),
    ("random_forest", "plant", "ear_height_cm", "1.0.0"),
    ("xgboost", "quadrat", "agb_kg_ha", "1.1.0"),
    ("gaussian_process", "quadrat", "agb_kg_ha", "1.1.0"),
])
def test_real_scheduler_and_images_with_explicit_simulated_data(
        maize, monkeypatch, tmp_path, algorithm, kind, target, version):  # noqa: F811
    """新增独立工作流执行模拟采样资料，绝不连接业务生产写入。"""
    private = os.getenv("MODARCHITECT_LIVE_SCHEDULER_SETTINGS")
    if not private:
        pytest.skip("Requires explicit isolated scheduler settings and local component images")
    settings = json.loads(Path(private).read_text(encoding="utf-8"))
    for key in ("MODARCHITECT_DS_PROJECT", "MODARCHITECT_DS_WORKFLOW", "MODARCHITECT_DS_URL",
                "MODARCHITECT_DS_TENANT", "MODARCHITECT_DS_TOKEN"):
        monkeypatch.setenv(key, settings[key])
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    profile_path = profiles_file(Path(tmp_path) / "profiles.json")
    profiles = json.loads(profile_path.read_text(encoding="utf-8"))
    root = Path(__file__).resolve().parents[1]
    exact_profiles = json.loads((root / "components/sample_learning/runtime-profiles.json").read_text(encoding="utf-8"))
    images = {}
    for name in ("multivariate_linear", "random_forest", "xgboost", "gaussian_process"):
        for action in ("training", "predict"):
            code = name + "_" + action
            tag = "modarchitect-closure-" + code.replace("_", "-") + ":2"
            image = subprocess.check_output(["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True).strip()
            assert exact_profiles[code + "@2"]["image"] == image
            profiles[code + "@2"] = exact_profiles[code + "@2"]
            images[code + "@2"] = image
    profile_path.write_text(json.dumps(profiles), encoding="utf-8")
    server = uvicorn.Server(uvicorn.Config(maize.app, host="0.0.0.0", port=19281, lifespan="off", log_level="warning"))
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    assert server.started
    envfile = root / ".ops/closure-worker.private.env"
    envfile.write_text("\n".join([
        "MODARCHITECT_INTERNAL_API=http://host.docker.internal:19281",
        "MODARCHITECT_WORKER_KEY=" + WORKER["X-Research-Worker-Key"],
        "MODARCHITECT_RUNTIME_PROFILES=/etc/modarchitect/profiles.json",
        "PYTHONDONTWRITEBYTECODE=1",
    ]) + "\n", encoding="utf-8")
    container = "modarchitect-closure-worker-20261126"
    scheduler = DolphinScheduler()
    receipts = []

    def calculate(client, runner, study_path):
        """沿正式队列投递，等待实际镜像回执与海豚任务成功两项证据。"""
        job = client.post(INTERNAL + "/dispatch/next", headers=WORKER).raise_for_status().json()["job"]
        identity = scheduler.submit(job)
        client.post(INTERNAL + "/runs/" + job["run_id"] + "/dispatch", headers=WORKER,
                    json={"scheduler_id": identity}).raise_for_status()
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            run = client.get(study_path + "/runs/" + job["run_id"], headers=AUTH).raise_for_status()
            status = run.json()["status"]
            if status == "failed":
                raise AssertionError("Real worker execution failed: %s" % run.json()["error"])
            reply = scheduler.client.get("projects/%s/workflow-instances/%s" % (scheduler.project, identity))
            reply.raise_for_status()
            workflow = reply.json()["data"]
            if workflow["state"] == "SUCCESS" and status == "succeeded":
                tasks = scheduler.client.get("projects/%s/workflow-instances/%s/tasks" % (scheduler.project, identity)).json()["data"]
                tasks = tasks["taskList"] if isinstance(tasks, dict) else tasks
                assert tasks and all(task["state"] == "SUCCESS" for task in tasks)
                receipts.append({"scheduler_id": identity, "workflow_state": workflow["state"],
                                 "task_states": [task["state"] for task in tasks]})
                break
            assert workflow["state"] not in {"FAILURE", "STOP", "KILL"}, workflow["state"]
            time.sleep(1)
        else:
            raise AssertionError("Isolated scheduler acceptance exceeded its bounded wait")
        runner.calls.append(algorithm + ("_predict" if len(receipts) == 2 else "_training"))
        return run.json(), {}

    try:
        subprocess.run(["docker", "run", "-d", "--rm", "--name", container, "-p", "19282:8001",
                        "--env-file", str(envfile), "-v", str(root) + ":/workspace:ro", "-w", "/workspace",
                        "-v", str(profile_path) + ":/etc/modarchitect/profiles.json:ro",
                        "-v", "/var/run/docker.sock:/var/run/docker.sock", "--entrypoint", "python",
                        "modarchitect-closure-worker:20261126", "-m", "uvicorn", "modarchitect.runtime.worker:app",
                        "--host", "0.0.0.0", "--port", "8001"], check=True, capture_output=True)
        with httpx.Client() as health:
            for _ in range(60):
                try:
                    if health.get("http://127.0.0.1:19282/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            else:
                raise AssertionError("Isolated Worker failed to become ready")
        outcome = sample_cycle(maize, monkeypatch, tmp_path, kind, target, version, algorithm,
                               calculate=calculate, profile_path=profile_path)
        output = os.getenv("MODARCHITECT_ACCEPTANCE_REPORT_DIR")
        if output:
            Path(output, "closure-scheduler-%s-20261126.json" % algorithm).write_text(json.dumps({
                "evidence_kind": "real_scheduler_worker_images_with_simulated_business_data",
                "images": images, "algorithm": algorithm, "sampling_kind": kind, "receipts": receipts, **outcome,
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    finally:
        subprocess.run(["docker", "stop", container], capture_output=True)
        scheduler.close()
        server.should_exit = True
        thread.join(timeout=10)
