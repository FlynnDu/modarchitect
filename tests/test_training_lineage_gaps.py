# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 23:11
# @Author  : Codex
# @File    : test_training_lineage_gaps.py
"""用真实低权限API固定模型追溯缺口，仅明确的最终缺口断言允许预期失败。"""

from copy import deepcopy
from uuid import uuid4

from modarchitect.runtime.executor import execute
from test_collection_tasks_api import _approved_for_test, _study, maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_research_runtime import (
    BASE, INTERNAL, WORKER, WRITE, ScientificRunner, calculate_next, profiles_file,
    runtime_clients as runtime_clients,
)
from test_study_collection_loop import _application, _calendar, _submit_model


class KnownTrainingLineageGap(AssertionError):
    """只表示已抵达最终断言且准确复现本轮追溯缺口，不掩盖准备阶段失败。"""


def test_worker_completion_rejects_pipeline_from_different_plan(runtime_clients):
    """准确租约不能把改过训练因素的pipeline挂到原运行及模型上。"""
    client, other = runtime_clients
    example = client.get(BASE + "/examples/multivariable").raise_for_status().json()
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={
        "definition": example["definition"], "observations": example["observations"], "data_kind": "synthetic",
    }).raise_for_status().json()
    started = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={
        "design_id": saved["design_id"], "expected_revision": saved["revision"],
        "observations": example["observations"], "data_kind": "synthetic",
    }).raise_for_status().json()
    run_id = started["run_id"]
    assert other.get(BASE + "/runs/" + run_id).status_code == 404
    job = client.post(INTERNAL + "/dispatch/next", headers=WORKER).raise_for_status().json()["job"]
    assert job["run_id"] == run_id, "隔离队列中出现非本例运行，不能据此判定追溯缺口"
    claim = client.post(INTERNAL + "/claim", headers=WORKER, json={
        "run_id": run_id, "dispatch_token": job["dispatch_token"],
    }).raise_for_status().json()
    assert not claim["finished"]
    original = execute(claim["input"], ScientificRunner())
    assert original["pipeline"]["plan"] == claim["input"]["plan"]
    changed = deepcopy(original)
    configuration = next(recipe["value"] for recipe in changed["pipeline"]["plan"]["input_recipes"].values()
                         if "features" in recipe.get("value", {}))
    assert len(configuration["features"]) > 1
    configuration["features"] = configuration["features"][:-1]
    assert changed["pipeline"]["plan"] != claim["input"]["plan"]
    endpoint = INTERNAL + "/runs/" + run_id + "/complete"
    response = client.post(endpoint, headers=WORKER, json={"attempt_id": claim["attempt_id"], "result": changed})
    if response.status_code == 200:
        completed = response.json()
        assert completed["status"] == "succeeded"
        assert completed["result_json"]["pipeline"]["plan"] == changed["pipeline"]["plan"]
        frozen = client.get(BASE + "/runs/" + run_id + "/plan").raise_for_status().json()
        assert frozen == claim["input"]["plan"]
        registered = client.post(BASE + "/models", headers=WRITE, json={
            "run_id": run_id, "name": "隔离验收：错误Worker方案不得登记",
        })
        if registered.status_code == 200:
            model = registered.json()
            assert model["run_id"] == run_id
            assert model["model_json"]["plan"] == changed["pipeline"]["plan"]
            assert model["model_json"]["plan"] != frozen
        else:
            assert registered.status_code in {409, 422}, registered.text
        raise KnownTrainingLineageGap(
            "应拒绝与封存plan不同的Worker pipeline；实际complete返回200且status=succeeded，模型登记HTTP=%s"
            % registered.status_code
        )
    assert response.status_code in {409, 422}, response.text
    # 产品修复后仍用准确尝试结束本例运行，避免回归库留下可被后例误领取的工作。
    current = client.get(BASE + "/runs/" + run_id).raise_for_status().json()
    if current["status"] == "running":
        client.post(endpoint, headers=WORKER, json={
            "attempt_id": claim["attempt_id"], "error": "隔离追溯验收已确认错误方案回传被拒绝",
        }).raise_for_status()


def test_initial_training_exposes_the_sealed_dataset_digest(maize, monkeypatch, tmp_path):
    """实际任务回执完成训练后，展示的资料摘要必须能核对准确封存数据集。"""
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "lineage-profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    applied = maize.post(study + "/collection-application", headers=AUTH, json=_application(maize, study))
    assert applied.status_code == 201, applied.text
    events = [row for row in _calendar(maize, study) if row["rule"]["use"] == "model"]
    assert events and all(row["task_id"] and row["status"] == "pending" for row in events)
    for event in events:
        _submit_model(maize, study, event).raise_for_status()
    ready = maize.get(study + "/training-readiness", headers=AUTH).raise_for_status().json()
    assert ready["status"] == "ready", ready
    started = maize.post(study + "/initial-training", headers=AUTH).raise_for_status().json()
    assert started["run_id"] and started["dataset_id"]
    completed, _ = calculate_next(maize, ScientificRunner())
    assert completed["status"] == "succeeded" and completed["run_id"] == started["run_id"]
    finished = maize.post(study + "/collection-application/advance", headers=AUTH).raise_for_status().json()
    assert finished["model_id"] and finished["run_id"] == started["run_id"]
    dashboard = maize.get(study + "/training", headers=AUTH).raise_for_status().json()
    run = maize.get(study + "/runs/" + started["run_id"], headers=AUTH).raise_for_status().json()
    dataset = maize.get(study + "/datasets/" + started["dataset_id"], headers=AUTH).raise_for_status().json()
    assert run["dataset_snapshot_id"] == dataset["dataset_snapshot_id"] == started["dataset_id"]
    assert dashboard["application"]["dataset_id"] == started["dataset_id"]
    assert dashboard["training"]["status"] == "succeeded" and dataset["collection_submission_ids"]
    advertised, sealed = dashboard["training"]["dataset_sha256"], dataset["sha256"]
    assert len(advertised) == len(sealed) == 64
    if advertised != sealed:
        raise KnownTrainingLineageGap(
            "应展示封存数据集摘要；training.dataset_sha256=%s，dataset.sha256=%s" % (advertised, sealed)
        )


def test_model_registration_rejects_legacy_success_with_wrong_pipeline(runtime_clients, monkeypatch):
    """旧成功回传原样可读重放，但不得首次登记不属于冻结方案的模型。"""
    from uuid import UUID

    from sqlalchemy import func, select

    from modarchitect.contracts.identifiers import identity_sha256
    from modarchitect.runtime import result_lineage
    from modarchitect.runtime.store import models
    from modarchitect.runtime.workspace import COOKIE, principal

    client, other = runtime_clients
    example = client.get(BASE + "/examples/multivariable").raise_for_status().json()
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={
        "definition": example["definition"], "observations": example["observations"], "data_kind": "synthetic",
    }).raise_for_status().json()
    started = client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={
        "design_id": saved["design_id"], "expected_revision": saved["revision"],
        "observations": example["observations"], "data_kind": "synthetic",
    }).raise_for_status().json()
    run_id = started["run_id"]
    job = client.post(INTERNAL + "/dispatch/next", headers=WORKER).raise_for_status().json()["job"]
    assert job["run_id"] == run_id
    claim = client.post(INTERNAL + "/claim", headers=WORKER, json={
        "run_id": run_id, "dispatch_token": job["dispatch_token"],
    }).raise_for_status().json()
    legitimate = execute(claim["input"], ScientificRunner())
    result_lineage.validate_result_lineage(claim["input"], legitimate)
    changed = deepcopy(legitimate)
    configuration = next(recipe["value"] for recipe in changed["pipeline"]["plan"]["input_recipes"].values()
                         if "features" in recipe.get("value", {}))
    assert len(configuration["features"]) > 1
    configuration["features"].pop()
    assert changed["pipeline"]["plan"] != claim["input"]["plan"]

    def previous_completion_check(payload, result):
        """仅播种旧版成功记录；实际冻结输入和结果必须是本例准确对象。"""
        assert payload == claim["input"] and result == changed

    endpoint = INTERNAL + "/runs/" + run_id + "/complete"
    body = {"attempt_id": claim["attempt_id"], "result": changed}
    current_validator = result_lineage.validate_result_lineage
    with monkeypatch.context() as history:
        history.setattr(result_lineage, "validate_result_lineage", previous_completion_check)
        completed = client.post(endpoint, headers=WORKER, json=body).raise_for_status().json()
    assert result_lineage.validate_result_lineage is current_validator
    assert completed["status"] == "succeeded" and completed["result_sha256"] == identity_sha256(changed)
    run_path = BASE + "/runs/" + run_id
    original = client.get(run_path).raise_for_status().json()
    assert original["result_json"] == changed
    assert client.get(run_path + "/plan").raise_for_status().json() == claim["input"]["plan"]
    request = {"run_id": run_id, "name": "历史错误成果不得首次登记"}
    assert other.get(run_path).status_code == 404
    assert other.post(BASE + "/models", headers=WRITE, json=request).status_code == 404
    rejected = client.post(BASE + "/models", headers=WRITE, json=request)
    assert rejected.status_code in {409, 422}, rejected.text
    assert "pipeline.plan" in rejected.json()["detail"]
    runtime = client.app.state.research_runtime
    with runtime.designs.store.transaction(principal(client.cookies[COOKIE])) as tx:
        assert tx.connection.execute(select(func.count()).select_from(models).where(
            models.c.run_id == UUID(run_id))).scalar_one() == 0
    assert client.get(run_path).raise_for_status().json() == original
    replayed = client.post(endpoint, headers=WORKER, json=body).raise_for_status().json()
    assert replayed == completed
    assert client.get(run_path).raise_for_status().json() == original
