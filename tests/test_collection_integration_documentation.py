# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 23:35
# @Author  : Codex
# @File    : test_collection_integration_documentation.py
"""通过正式接口生成业务文档样例，同时验证必填、回执、幂等和构表边界。"""

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
from threading import Thread
import time
from uuid import uuid4

from jsonschema import Draft202012Validator, FormatChecker
import uvicorn

from test_collection_tasks_api import maize, _study, _approved_for_test, _order, _actual_values  # noqa: F401
from test_design_api import AUTH, live_design_api  # noqa: F401


def test_documented_collection_roundtrip(maize, monkeypatch):  # noqa: F811
    """双指标整批验收、待办构表拒绝与准确回执读回的样例均来自实际响应。"""
    exchanges = []
    request = maize.request

    def capture(method, url, **kwargs):
        """只存非敏感请求正文和实际响应，不记录授权头。"""
        response = request(method, url, **kwargs)
        exchanges.append({"method": method.upper(), "path": str(url),
                          "request": deepcopy(kwargs.get("json")),
                          "status": response.status_code, "response": response.json()})
        return response

    monkeypatch.setattr(maize, "request", capture)
    study = _study(maize, ["canopy_cover"], ["lai"], points=["field-a-point", "field-b-point"],
                   indicator_versions={"canopy_cover": "1.1.0", "lai": "1.1.0"}, component_revision=2)
    _approved_for_test(monkeypatch)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    assert len(plan["rules"]) == 1
    rule = plan["rules"][0]
    assert set(rule["form_contract"]["fields"]) == {"canopy_cover_point", "lai_point"}
    path = study + "/collection-tasks"
    task = maize.post(path, headers=AUTH, json=_order(rule, point_ref="field-a-point")).raise_for_status().json()
    submission_path = path + "/" + task["task_id"] + "/submission"
    body = {**_actual_values(canopy_cover_point=(0.6, "fraction"), lai_point=(2.4, "m2_m2")),
            "point_ref": "field-a-point"}
    key = str(uuid4())
    headers = {**AUTH, "Idempotency-Key": key}
    invalid = deepcopy(body)
    invalid["observations"][0]["measurements"].pop("lai_point")
    assert maize.post(submission_path, headers=headers, json=invalid).status_code == 422
    assert maize.get(path + "/" + task["task_id"], headers=AUTH).json()["status"] == "pending"
    assert maize.get(study + "/collection-data", headers=AUTH).json()["daily"] == []
    assert maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True}).status_code == 422
    receipt = maize.post(submission_path, headers=headers, json=body).raise_for_status().json()
    assert maize.post(submission_path, headers=headers, json=body).json() == receipt
    conflict = deepcopy(body)
    conflict["observations"][0]["measurements"]["lai_point"]["value"] = 3
    assert maize.post(submission_path, headers=headers, json=conflict).status_code == 409
    assert maize.get(path + "/" + task["task_id"], headers=AUTH).json()["status"] == "completed"
    data = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    assert len(data["daily"]) == 2
    assert all(row["submission_ids"] == [receipt["submission_id"]] for row in data["daily"])
    snapshot = maize.post(study + "/datasets", headers=AUTH,
                          json={"use_collection_tasks": True}).raise_for_status().json()
    maize.get(study + "/datasets/" + snapshot["dataset_snapshot_id"], headers=AUTH).raise_for_status()
    destination = os.environ.get("MODARCHITECT_ACCEPTANCE_REPORT_DIR")
    if destination:
        output = Path(destination) / "collection-api-exchanges.json"
        output.write_text(json.dumps({"evidence_kind": "synthetic_engineering_acceptance",
                                     "external_form_approval": "mocked", "exchanges": exchanges},
                                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_document_package_matches_current_contracts():
    """完整样例必须通过真实请求模型，字典字段和映射不得与当前合同漂移。"""
    root = Path(__file__).resolve().parents[1]
    directory = root / "docs/collection-integration"
    schemas = json.loads((directory / "openapi.json").read_bytes())
    for name in ("forms", "calculations"):
        source = root / "modarchitect/contracts" / ("manual-collection-%s-v1.json" % name)
        assert json.loads((directory / (name + ".json")).read_bytes()) == json.loads(source.read_bytes())
    mappings = json.loads((directory / "indicator-bindings.json").read_bytes())
    assert len(mappings) == 29
    assert sum(len(item["indicators"]) for crop in mappings for item in crop["items"]) == 1219
    examples = json.loads((directory / "examples.json").read_bytes())["exchanges"]
    verified = 0
    for case in examples:
        for path, operations in schemas["paths"].items():
            pattern = re.sub(r"\\\{[^}]+\\\}", r"[^/]+", re.escape(path))
            operation = operations.get(case["method"].lower())
            if operation is None or not re.fullmatch(pattern, case["path"]):
                continue
            if case["request"] is not None:
                schema = operation["requestBody"]["content"]["application/json"]["schema"]
                Draft202012Validator({**schema, "components": schemas["components"]},
                                     format_checker=FormatChecker()).validate(case["request"])
            response_schema = operation["responses"][str(case["status"])].get("content", {}).get("application/json", {}).get("schema")
            if response_schema:
                Draft202012Validator({**response_schema, "components": schemas["components"]},
                                     format_checker=FormatChecker()).validate(case["response"])
            verified += 1
    assert verified == 14


def test_documented_payloads_work_through_real_curl(maize, monkeypatch, tmp_path):  # noqa: F811
    """使用文档正文经过真实 TCP/cURL 完成下单、拒绝漏填、验收及回读。"""
    executable = shutil.which("curl.exe" if os.name == "nt" else "curl")
    assert executable, "curl is required for the documented integration acceptance"
    study = _study(maize, ["canopy_cover"], ["lai"], points=["field-a-point", "field-b-point"],
                   indicator_versions={"canopy_cover": "1.1.0", "lai": "1.1.0"}, component_revision=2)
    _approved_for_test(monkeypatch)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(maize.app, log_level="error", access_log=False))
    thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()

    def curl(method, path, body=None, key=None):
        """认证只走标准输入；测试输出不包含头、凭据或命令正文。"""
        config = ["header = " + json.dumps(name + ": " + value) for name, value in AUTH.items()]
        if key:
            config.append("header = " + json.dumps("Idempotency-Key: " + key))
        command = [executable, "--silent", "--show-error", "--noproxy", "*", "--max-time", "20",
                   "--config", "-", "--request", method, "--write-out", "\n%{http_code}",
                   "http://127.0.0.1:%s%s" % (port, path)]
        if body is not None:
            payload = tmp_path / "curl-request.json"
            payload.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            command.extend(["--header", "Content-Type: application/json", "--data-binary", "@" + payload.as_posix()])
        result = subprocess.run(command, input="\n".join(config), capture_output=True, text=True, encoding="utf-8")
        assert result.returncode == 0, "curl transport failed"
        data, _, status = result.stdout.rpartition("\n")
        return int(status), json.loads(data)

    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started
        status, plan = curl("POST", study + "/collection-plan")
        assert status == 200
        status, task = curl("POST", study + "/collection-tasks", _order(plan["rules"][0], point_ref="field-a-point"))
        assert status == 201
        base = Path(__file__).resolve().parents[1] / "docs/collection-integration/examples"
        path = study + "/collection-tasks/" + task["task_id"]
        submit_key = str(uuid4())
        missing = json.loads((base / "missing-field-request.json").read_bytes())
        assert curl("POST", path + "/submission", missing, submit_key)[0] == 422
        complete = json.loads((base / "submission-request.json").read_bytes())
        status, receipt = curl("POST", path + "/submission", complete, submit_key)
        assert status == 200 and receipt["status"] == "completed"
        assert curl("POST", path + "/submission", complete, submit_key)[1] == receipt
        assert curl("GET", path)[1]["submission"]["submission_id"] == receipt["submission_id"]
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
