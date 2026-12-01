# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 23:13
# @Author  : Codex
# @File    : test_model_dataset_lineage.py
"""经真实接口验证晚到观测形成新模型，旧数据、运行及模型仍能准确回查。"""

from copy import deepcopy
from uuid import uuid4

from modarchitect.contracts.identifiers import identity_sha256
from test_research_runtime import BASE, WRITE, ScientificRunner, calculate_next
from test_research_runtime import runtime_clients as runtime_clients


def test_later_observations_create_new_model_without_rewriting_original_lineage(runtime_clients):
    """同一版本两次封存训练独立追溯，重存与新版实施不能覆盖或借用旧身份。"""
    client, other = runtime_clients
    example = client.get(BASE + "/examples/multivariable").raise_for_status().json()
    table = example["observations"]
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": example["definition"], "data_kind": "synthetic",
                              "version_name": "数据追溯基线"}).raise_for_status().json()
    draft_path = BASE + "/plans/" + saved["design_id"]
    original = client.post(draft_path + "/publish", headers=WRITE,
                           json={"expected_revision": saved["revision"]}).raise_for_status().json()

    def apply(version_id: str) -> tuple[str, dict]:
        """通过实施入口固定准确版本和完整观测日期范围。"""
        body = {"design_version_id": version_id,
                "observation_start": min(row["business_date"] for row in table["rows"]),
                "observation_end": max(row["business_date"] for row in table["rows"]),
                "objects": [{"object": table["rows"][0]["object"],
                             "reference_point": {"latitude": 39, "longitude": 116}}]}
        study = client.post(BASE + "/studies", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                            json=body).raise_for_status().json()
        return BASE + "/studies/" + study["study_id"], study

    path, study = apply(original["design_version_id"])
    runner = ScientificRunner()

    def freeze_and_train(observations: dict) -> tuple[dict, dict, dict, dict]:
        """只走公开封存与保存入口，科学计算复用真实实现的 Worker 夹具。"""
        body = {"observations": observations, "data_kind": "synthetic"}
        frozen = client.post(path + "/datasets", headers=WRITE, json=body).raise_for_status().json()
        assert client.post(path + "/datasets", headers=WRITE, json=body).raise_for_status().json() == frozen
        dataset_id = frozen["dataset_snapshot_id"]
        dataset = client.get(path + "/datasets/" + dataset_id).raise_for_status().json()
        assert dataset["observations"]["rows"] == observations["rows"]
        assert dataset["data_kind"] == "synthetic"
        headers = {**WRITE, "Idempotency-Key": str(uuid4())}
        request = {"dataset_snapshot_id": dataset_id, "operation": "train"}
        queued = client.post(path + "/runs", headers=headers, json=request).raise_for_status().json()
        completed, _ = calculate_next(client, runner)
        assert completed["run_id"] == queued["run_id"] and completed["status"] == "succeeded"
        run = client.get(path + "/runs/" + completed["run_id"]).raise_for_status().json()
        assert client.post(path + "/runs", headers=headers, json=request).raise_for_status().json() == run
        assert run["design_version_id"] == original["design_version_id"]
        assert run["study_id"] == study["study_id"] and run["dataset_snapshot_id"] == dataset_id
        frozen_plan = client.get(BASE + "/runs/" + run["run_id"] + "/plan").raise_for_status().json()
        model = client.post(path + "/models", headers=WRITE,
                            json={"run_id": run["run_id"], "name": "同版数据迭代模型"}).raise_for_status().json()
        reopened = client.get(BASE + "/models/" + model["model_id"]).raise_for_status().json()
        assert reopened == model
        assert model["run_id"] == run["run_id"]
        assert model["study_id"] == study["study_id"]
        assert model["design_version_id"] == original["design_version_id"]
        assert model["dataset_snapshot_id"] == dataset_id
        assert model["model_json"]["plan"] == frozen_plan
        assert model["model_sha256"] == identity_sha256(model["model_json"])
        return dataset, run, model, frozen_plan

    # 保留完整留出期，只让一部分训练日期的合成观测晚到；不伪装成生产补录回执。
    early = deepcopy(table)
    early["rows"] = early["rows"][:20] + early["rows"][40:]
    first_dataset, first_run, first_model, first_plan = freeze_and_train(early)
    second_dataset, second_run, second_model, second_plan = freeze_and_train(table)
    assert len(second_dataset["observations"]["rows"]) > len(first_dataset["observations"]["rows"])
    assert first_dataset["dataset_snapshot_id"] != second_dataset["dataset_snapshot_id"]
    assert first_dataset["sha256"] != second_dataset["sha256"]
    assert first_run["run_id"] != second_run["run_id"]
    assert first_run["input_sha256"] != second_run["input_sha256"]
    assert first_model["model_id"] != second_model["model_id"]
    assert first_model["name"] == second_model["name"]
    assert first_plan == second_plan == first_model["model_json"]["plan"]
    assert runner.calls == ["multivariate_linear_training", "multivariate_linear_training"]

    # 模型名称不是身份；重复保存同一个训练运行不得借改名修改已发布模型。
    repeated = client.post(path + "/models", headers=WRITE,
                           json={"run_id": first_run["run_id"], "name": "不应覆盖的名称"}).raise_for_status().json()
    assert repeated == first_model
    assert client.get(BASE + "/models/" + second_model["model_id"]).raise_for_status().json() == second_model

    # 新版仅改名称也仍有独立版本身份，旧版模型不能被认作新版实施的训练成果。
    opened = client.post(BASE + "/design-versions/" + original["design_version_id"] + "/drafts",
                          headers={**WRITE, "Idempotency-Key": str(uuid4())}).raise_for_status().json()
    changed = deepcopy(example["definition"])
    changed["name"] += "新版"
    updated = client.put(draft_path, headers=WRITE,
                          json={"definition": changed, "expected_revision": opened["revision"],
                                "data_kind": "synthetic", "version_name": "第二方案版本"}).raise_for_status().json()
    newer = client.post(draft_path + "/publish", headers=WRITE,
                        json={"expected_revision": updated["revision"]}).raise_for_status().json()
    assert newer["design_version_id"] != original["design_version_id"]
    newer_path, newer_study = apply(newer["design_version_id"])
    assert newer_study["study_id"] != study["study_id"]
    assert client.get(newer_path + "/runs/" + first_run["run_id"]).status_code == 404
    assert client.post(newer_path + "/models", headers=WRITE,
                       json={"run_id": first_run["run_id"], "name": "错误实施的模型"}).status_code == 404
    rejected = client.post(newer_path + "/predictions", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                            json={"model_id": first_model["model_id"], "observations": example["prediction_observations"],
                                  "data_kind": "synthetic"})
    assert rejected.status_code == 422, rejected.text
    assert "different study design version" in rejected.json()["detail"]

    # 最后按准确 ID 回读；不能通过当前草稿或最新模型的内容冒充旧证据。
    assert client.get(path).raise_for_status().json() == study
    for dataset, run, model, plan in ((first_dataset, first_run, first_model, first_plan),
                                      (second_dataset, second_run, second_model, second_plan)):
        dataset_url = path + "/datasets/" + dataset["dataset_snapshot_id"]
        run_url = path + "/runs/" + run["run_id"]
        model_url = BASE + "/models/" + model["model_id"]
        assert client.get(dataset_url).raise_for_status().json() == dataset
        assert client.get(run_url).raise_for_status().json() == run
        assert client.get(model_url).raise_for_status().json() == model
        assert client.get(BASE + "/runs/" + run["run_id"] + "/plan").raise_for_status().json() == plan
        assert client.get(newer_path + "/datasets/" + dataset["dataset_snapshot_id"]).status_code == 404
        assert other.get(dataset_url).status_code == 404
        assert other.get(run_url).status_code == 404
        assert other.get(model_url).status_code == 404
