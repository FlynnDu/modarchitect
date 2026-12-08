# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:43
# @Author  : Codex
# @File    : test_shared_collection_datasets.py
"""用明确模拟田间值跑真实采集/构表/科学算法，核对原观测追溯与采样门槛。"""

from uuid import uuid4

import pytest

from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    plan_case,
    post,
)
from test_shared_collection_jobs import implement, jobs
from test_research_runtime import (
    ScientificRunner,
    WORKER,
    calculate_next,
    profiles_file,
)


def collect_model_inputs(client, site):
    """值为明示工程模拟线性关系，不称为真实农艺证据或真实来源接通资格。"""
    originals = []
    for job in jobs(client, site=site):
        day = int(job["window"]["start_date"][-2:])
        measurements = {
            code: {
                "value": 10.0 + day
                if code == "soil_nitrate_n_0_20cm"
                else 0.5 + 0.1 * day,
                "unit": field["unit"],
            }
            for code, field in job["form"]["fields"].items()
        }
        response = post(
            client,
            "/collection-jobs/" + job["job_id"] + "/submission",
            {
                "revision_sha256": job["revision_sha256"],
                "observations": [
                    {
                        "record_ref": "SIMULATED-PRODUCTION-" + str(day),
                        "observed_on": job["window"]["start_date"],
                        "measurements": measurements,
                    }
                ],
            },
            query={"collector_ref": "C1"},
        )
        assert response.status_code == 200, response.text
        originals.extend(response.json()["observation_ids"])
    return originals


def dataset(client, study):
    """资料只能从该研究已验收采用构表，不上传数值伪造业务观测。"""
    response = post(
        client, "/studies/" + study + "/datasets", {"use_collection_tasks": True}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_two_studies_use_same_originals_but_keep_independent_datasets_and_models(
    research_client, monkeypatch, tmp_path
):
    """一次24项采集同时供两个研究，各12行，真实算法各自训练及保存不同模型。"""
    client = research_client
    monkeypatch.setenv(
        "MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json"))
    )
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    site = 1000 + uuid4().int % 1000000
    first, second = implement(client, site=site), implement(client, site=site)
    originals = collect_model_inputs(client, site)
    assert len(originals) == len(set(originals)) == 24
    snapshots, runs = [], []
    for study in (first, second):
        saved = dataset(client, study)
        snapshot_id = saved["dataset_snapshot_id"]
        snapshots.append(snapshot_id)
        content = (
            client.get(
                BASE + "/studies/" + study + "/datasets/" + snapshot_id,
                params=SCOPE,
                headers=HEADERS,
            )
            .raise_for_status()
            .json()
        )
        assert len(content["observations"]["rows"]) == 12
        assert len(content["collection_lineage"]["values"]) == 24
        assert {
            row["observation_id"]
            for value in content["collection_lineage"]["values"]
            for row in value["source_observations"]
        } == set(originals)
        readiness = (
            client.get(
                BASE + "/studies/" + study + "/training-readiness",
                params=SCOPE,
                headers=HEADERS,
            )
            .raise_for_status()
            .json()
        )
        assert readiness["status"] == "ready", readiness
        run = post(
            client,
            "/studies/" + study + "/runs",
            {"dataset_snapshot_id": snapshot_id, "operation": "train"},
        )
        assert run.status_code == 202, run.text
        runs.append(run.json()["run_id"])
    assert len(set(snapshots)) == len(set(runs)) == 2
    models = []
    for study, run_id in zip((first, second), runs):
        runner = ScientificRunner()
        finished, _ = calculate_next(client, runner)
        assert finished["run_id"] == run_id and finished["status"] == "succeeded"
        assert "multivariate_linear_training" in runner.calls
        model = post(
            client,
            "/studies/" + study + "/models",
            {"run_id": run_id, "name": "模拟验收模型"},
        )
        assert model.status_code == 200, model.text
        models.append(model.json()["model_id"])
    assert len(set(models)) == 2


@pytest.mark.parametrize("threshold", ["observations", "independent_units"])
def test_real_training_refuses_unmet_research_sampling_specification(
    research_client, monkeypatch, tmp_path, threshold
):
    """算法有9条拟合/3条留出仍必须遵守研究的1000次观测或1000独立单元门槛。"""
    client = research_client
    monkeypatch.setenv(
        "MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json"))
    )
    definition = plan_case()
    field = (
        "minimum_observations_per_unit"
        if threshold == "observations"
        else "minimum_independent_units"
    )
    for requirement in definition["collection_requirements"]:
        requirement[field] = 1000
    site = 1000 + uuid4().int % 1000000
    study = implement(client, site=site, definition=definition)
    collect_model_inputs(client, site)
    saved = dataset(client, study)
    response = post(
        client,
        "/studies/" + study + "/runs",
        {"dataset_snapshot_id": saved["dataset_snapshot_id"], "operation": "train"},
    )
    assert response.status_code == 422, response.text
    assert "sampling_requirements" in response.text
    readiness = (
        client.get(
            BASE + "/studies/" + study + "/training-readiness",
            params=SCOPE,
            headers=HEADERS,
        )
        .raise_for_status()
        .json()
    )
    assert readiness["status"] != "ready", readiness
