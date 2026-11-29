# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 17:38
# @Author  : Codex
# @File    : test_runtime_adversarial.py
"""验证带数据保存、预检和运行的一致性及准确快照的性质与工作区隔离。"""

from copy import deepcopy
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from test_growth_research_catalog import confirm_template_collection
from test_research_runtime import BASE, WRITE, ScientificRunner, calculate_next
from test_research_runtime import runtime_clients  # noqa: F401
from test_tomato_paper_templates import observations, variant
from modarchitect.execution_contracts import execution_capability, reference_key


def draft_and_data(client) -> tuple[dict, dict, dict]:
    """创建有真实目录关系的番茄草稿，测试资料明确为模拟，保留完整样株身份。"""
    definition = variant()
    for node in definition["composition"]["nodes"]:
        if node["component"]["code"] == "multivariate_linear_training":
            node["component"]["revision"] = 3
    confirm_template_collection(client, definition)
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": definition, "data_kind": "synthetic"})
    assert saved.status_code == 200, saved.text
    return definition, observations(definition), saved.json()


def snapshot(client, saved: dict, table: dict, data_kind: str = "synthetic") -> dict:
    """经受权数据集入口封存资料，调用方随后只携带准确引用。"""
    response = client.post(BASE + "/plans/" + saved["design_id"] + "/datasets", headers=WRITE,
                           json={"observations": table, "data_kind": data_kind})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("mode", ["inline_create", "inline_update", "snapshot_update"])
def test_synthetic_sample_preflight_save_and_run_use_the_same_qualification(runtime_clients, mode):  # noqa: F811
    """模拟单株数据预检成功后，页面的带数据保存必须成功，快照不丢失模拟性质。"""
    client, _ = runtime_clients
    definition, table, saved = draft_and_data(client)
    supplied = snapshot(client, saved, table) if mode == "snapshot_update" else {
        "observations": table, "data_kind": "synthetic"}
    check = client.post(BASE + "/check-execution", headers=WRITE,
                        json={"definition": definition, "operation": "train", **supplied})
    assert check.status_code == 200 and check.json()["can_execute"], check.text
    if mode == "inline_create":
        written = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                              json={"definition": definition, **supplied})
    else:
        written = client.put(BASE + "/plans/" + saved["design_id"], headers=WRITE,
                             json={"definition": definition, "expected_revision": saved["revision"], **supplied})
    assert written.status_code == 200, written.text
    current = written.json()
    reopened = client.get(BASE + "/plans/" + current["design_id"]).raise_for_status().json()
    assert reopened["data_kind"] == "synthetic"
    assert reopened["observations"]["rows"] == table["rows"]
    queued = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                         json={"design_id": current["design_id"], "expected_revision": current["revision"], **supplied})
    assert queued.status_code == 200, queued.text
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["status"] == "succeeded", completed
    result = completed["result_json"]
    assert result["data_kind"] == result["pipeline"]["training_data_kind"] == "synthetic"
    assert all(row["channel"] == "synthetic_demo" for row in result["input_sources"]["inputs"])


@pytest.mark.parametrize("channel", ["inline", "snapshot"])
def test_actual_sample_data_cannot_use_private_save_preflight_or_run_as_collection_receipts(runtime_clients, channel):  # noqa: F811
    """声明实测的采样数据不能借私人保存、预检或运行绕过实际研究和采集任务。"""
    client, _ = runtime_clients
    definition, table, saved = draft_and_data(client)
    supplied = snapshot(client, saved, table, "user_supplied") if channel == "snapshot" else {
        "observations": table, "data_kind": "user_supplied"}
    before = client.get(BASE + "/plans/" + saved["design_id"]).raise_for_status().json()
    denied_save = client.put(BASE + "/plans/" + saved["design_id"], headers=WRITE,
                             json={"definition": definition, "expected_revision": saved["revision"], **supplied})
    assert denied_save.status_code == 422, denied_save.text
    after = client.get(BASE + "/plans/" + saved["design_id"]).raise_for_status().json()
    assert after == before
    denied_check = client.post(BASE + "/check-execution", headers=WRITE,
                               json={"definition": definition, "operation": "train", **supplied})
    assert denied_check.status_code == 422 and "applied study" in denied_check.json()["detail"]
    denied_run = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                             json={"design_id": saved["design_id"], "expected_revision": saved["revision"], **supplied})
    assert denied_run.status_code == 422 and "applied study" in denied_run.json()["detail"]
    assert client.get(BASE + "/runs").raise_for_status().json()["items"] == []


def test_foreign_workspace_snapshot_cannot_be_read_saved_checked_or_enqueued(runtime_clients):  # noqa: F811
    """合法格式的他人快照身份仍不可读取或借当前空间的方案消费，失败不改变草稿。"""
    owner, other = runtime_clients
    _, table, saved = draft_and_data(owner)
    ref = snapshot(owner, saved, table)
    definition, _, own = draft_and_data(other)
    path = BASE + "/plans/" + own["design_id"]
    before = other.get(path).raise_for_status().json()
    assert other.get(BASE + "/datasets/" + ref["dataset_snapshot_id"]).status_code == 404
    written = other.put(path, headers=WRITE,
                        json={"definition": definition, "expected_revision": own["revision"], **ref})
    assert written.status_code == 404, written.text
    checked = other.post(BASE + "/check-execution", headers=WRITE,
                         json={"definition": definition, "operation": "train", **ref})
    assert checked.status_code == 200 and not checked.json()["can_execute"], checked.text
    queued = other.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"design_id": own["design_id"], "expected_revision": own["revision"], **ref})
    assert queued.status_code == 404, queued.text
    assert other.get(path).raise_for_status().json() == before
    assert other.get(BASE + "/runs").raise_for_status().json()["items"] == []


@pytest.mark.parametrize("conflict", ["observations", "data_kind", "source_snapshot_ids"])
def test_snapshot_input_cannot_accept_conflicting_client_data_or_provenance(runtime_clients, conflict):  # noqa: F811
    """快照引用与第二份数值、性质或来源冲突时三处均拒绝，不发生草稿或队列写入。"""
    client, _ = runtime_clients
    definition, table, saved = draft_and_data(client)
    ref = snapshot(client, saved, table)
    supplied = {**ref, conflict: {"observations": deepcopy(table), "data_kind": "user_supplied",
                                "source_snapshot_ids": [str(uuid4())]}[conflict]}
    path = BASE + "/plans/" + saved["design_id"]
    before = client.get(path).raise_for_status().json()
    responses = [
        client.put(path, headers=WRITE,
                   json={"definition": definition, "expected_revision": saved["revision"], **supplied}),
        client.post(BASE + "/check-execution", headers=WRITE,
                    json={"definition": definition, "operation": "train", **supplied}),
        client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                    json={"design_id": saved["design_id"], "expected_revision": saved["revision"], **supplied}),
    ]
    assert all(response.status_code == 422 for response in responses), [response.text for response in responses]
    assert client.get(path).raise_for_status().json() == before
    assert client.get(BASE + "/runs").raise_for_status().json()["items"] == []


@pytest.mark.parametrize("defect", ["model_input", "missing_inference", "output_ports"])
def test_invalid_inference_profile_is_consistently_unavailable_before_enqueue(runtime_clients, defect):  # noqa: F811
    """目录、预检与启动共用模型关系检查；拒绝无入队，修复登记后同键可正常运行。"""
    client, _ = runtime_clients
    definition, table, saved = draft_and_data(client)
    reference = definition["composition"]["nodes"][-1]["component"]
    capability = execution_capability(reference)
    inference = reference_key(capability.inference.model_dump(mode="json"))
    path = Path(os.environ["MODARCHITECT_RUNTIME_PROFILES"])
    original = path.read_bytes()
    profiles = json.loads(original)
    if defect == "missing_inference":
        profiles.pop(inference)
    elif defect == "model_input":
        profiles[inference]["model_input"] = "unknown_state_port"
    else:
        profiles[inference]["outputs"] = []
    path.write_text(json.dumps(profiles), encoding="utf-8")
    record = client.get("/api/v1/model-center/components/" + reference["code"], params={"revision": reference["revision"]}).json()
    assert record["research_contract"]["execution"]["status"] == "unavailable"
    directory = client.get("/api/v1/model-center/research-methods").raise_for_status().json()
    assert next(row["execution"] for row in directory["items"] if row["component"] == reference) == "design_only"
    supplied = {"observations": table, "data_kind": "synthetic"}
    checked = client.post(BASE + "/check-execution", headers=WRITE,
                          json={"definition": definition, "operation": "train", **supplied})
    assert checked.status_code == 200 and not checked.json()["can_execute"], checked.text
    headers = {**WRITE, "Idempotency-Key": str(uuid4())}
    body = {"design_id": saved["design_id"], "expected_revision": saved["revision"], **supplied}
    denied = client.post(BASE + "/runs", headers=headers, json=body)
    assert denied.status_code == 422, denied.text
    assert client.get(BASE + "/runs").raise_for_status().json()["items"] == []
    path.write_bytes(original)
    allowed = client.post(BASE + "/runs", headers=headers, json=body)
    assert allowed.status_code == 200, allowed.text
    result, _ = calculate_next(client, ScientificRunner())
    assert result["status"] == "succeeded", result
