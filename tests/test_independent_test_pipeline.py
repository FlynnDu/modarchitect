# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 22:07
# @Author  : Codex
# @File    : test_independent_test_pipeline.py
"""独立地块隔离、冻结统计及只读评分的真实授权与采集链路验收。"""

from copy import deepcopy

import pytest

from batch_shared_fixtures import (
    research_client as research_client, BASE, HEADERS, SCOPE,
    application_payload, binding, post, publish,
)
from test_batch_implementation import batch_payload


def get(client, path, **params):
    """通过业务授权读回，保留企业及主体边界。"""
    return client.get(BASE + path, params={**SCOPE, **params}, headers=HEADERS)


def test_optional_role_preserves_original_binding_and_batch_hash(research_client):
    """None 不增加任何键；显式用途影响摘要且逐条封存。"""
    from modarchitect.contracts.identifiers import identity_sha256
    from modarchitect.contracts.research.business_context import DirectStudyStart
    from modarchitect.contracts.research.batch_implementation import BatchPreview

    client = research_client
    saved, version = publish(client)
    original = binding(saved, version)
    body = DirectStudyStart.model_validate(original)
    before = body.model_dump(mode="json")
    assert "dataset_role" not in before
    assert body.model_copy(update={"dataset_role": None}).model_dump(mode="json") == before
    explicit = body.model_copy(update={"dataset_role": "train"}).model_dump(mode="json")
    assert identity_sha256(explicit) != identity_sha256(before)
    batch = batch_payload(client, saved, version)
    parsed = BatchPreview.model_validate(batch).model_dump(mode="json")
    assert all("dataset_role" not in entry and "dataset_role" not in entry["study"] for entry in parsed["entries"])
    assert identity_sha256(parsed) == identity_sha256(BatchPreview.model_validate(deepcopy(batch)).model_dump(mode="json"))


@pytest.mark.parametrize("schedule", [{"auto_train": True}, {"auto_train": True, "daily_training_time": "18:00"}])
def test_independent_field_refuses_automatic_training(research_client, schedule):
    """单地块和批次测试地块不能触发自我拟合。"""
    client = research_client
    saved, version = publish(client)
    item = application_payload(client, {**binding(saved, version), "dataset_role": "independent_test"})
    item["collection"].update(schedule)
    assert post(client, "/studies/collection-preview", item).status_code == 422
    batch = batch_payload(client, saved, version)
    batch["entries"][0].update(dataset_role="independent_test")
    batch["entries"][0]["collection"].update(schedule)
    assert post(client, "/study-batches/collection-preview", batch).status_code == 422


def test_test_only_batch_can_collect_and_candidates_echo_role(research_client):
    """全测试批次可正式下达，但明确需要训练地块配合。"""
    client = research_client
    saved, version = publish(client)
    batch = batch_payload(client, saved, version)
    for entry in batch["entries"]:
        entry["dataset_role"] = "independent_test"
    preview = post(client, "/study-batches/collection-preview", batch).raise_for_status().json()
    assert preview["can_confirm"] and "训练地块" in preview["recommendation"]
    receipt = post(client, "/study-batches", {**batch, "preview_sha256": preview["preview_sha256"]}).raise_for_status().json()
    study = receipt["entries"][0]["study_id"]
    candidates = get(client, "/studies/" + study + "/training-scope").raise_for_status().json()["candidates"]
    assert len(candidates) == 2 and all(row["dataset_role"] == "independent_test" for row in candidates)
    assert post(client, "/studies/" + study + "/initial-training", {}).status_code == 422
    readiness = get(client, "/studies/" + study + "/training-readiness").raise_for_status().json()
    assert readiness["status"] == "independent_test_only"


def implement_fields(client, *, count=3, definition=None):
    """同一准确方案实施不重叠的模拟地块，最后一块明确留作独立测试。"""
    from uuid import uuid4

    saved, version = publish(client, definition)
    base = 1000 + uuid4().int % 1000000
    result = []
    for index in range(count):
        field = binding(saved, version, site=base + index)
        field["name"] = chr(65 + index) + " 地块"
        if index == count - 1:
            field["dataset_role"] = "independent_test"
        response = post(client, "/studies/implement", application_payload(client, field))
        assert response.status_code == 201, response.text
        from manual_dispatch_fixtures import materialize_study

        materialize_study(client, response.json()["study"]["study_id"])
        result.append(response.json()["study"]["study_id"])
    return saved, result, base


def test_partition_scope_rejects_overlap_and_preserves_old_request(research_client):
    """旧范围 JSON 保持不变；同实例、同物理地块改名或跨季均不能跨分区。"""
    from uuid import UUID
    from modarchitect.training_scope import TrainingScopeRequest

    client = research_client
    saved, ids, site = implement_fields(client)
    anchor = "/studies/" + ids[0]
    original = TrainingScopeRequest(study_ids=(UUID(ids[0]),)).model_dump(mode="json")
    assert "independent_test_study_ids" not in original
    assert post(client, anchor + "/training-scope", {"study_ids": ids[:2], "independent_test_study_ids": [ids[0]]}).status_code == 422
    response = post(client, anchor + "/training-scope", {"study_ids": ids[:2], "independent_test_study_ids": ids[2:]})
    assert response.status_code == 201, response.text
    assert response.json()["scope_json"]["independent_test_study_ids"] == ids[2:]
    # 两个不同实施ID仍可指向同一真实地块，不能仅靠ID互斥蒙混通过。
    from modarchitect.persistence.base import internal_principal
    from modarchitect.studies import ResearchStudies

    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    applied, _ = ResearchStudies(client.app.state.research_runtime).applied(owner, UUID(ids[0]))
    duplicate = {**binding(saved, {"design_version_id": str(applied["design_version_id"])}, site=site),
                 "name": "同一物理地块的另一个实施", "dataset_role": "independent_test"}
    duplicated = post(client, "/studies/implement", application_payload(client, duplicate)).raise_for_status().json()["study"]["study_id"]
    rejected = post(client, anchor + "/training-scope", {"study_ids": ids[:2], "independent_test_study_ids": [duplicated],
                    "expected_scope_id": response.json()["scope_id"]})
    assert rejected.status_code == 422 and "physical fields overlap" in rejected.text
    foreign = get(client, "/designs/" + saved["design_id"], company_id=2)
    assert foreign.status_code == 404


@pytest.mark.parametrize("change", ["same", "overlap", "missing_boundary"])
def test_physical_partition_gate(change):
    """完整地块隔离不依赖点位标签；相邻不交面积地块允许。"""
    from modarchitect.dataset_partitions import validate_partition_fields

    def study(ref, x):
        """以矩形作为明确工程边界，非田间效果证据。"""
        return {"context_json": {"field_units": [{"object": {"field_ref": ref}, "geometry": {
            "type": "Polygon", "coordinates": [[[x, 0], [x + 1, 0], [x + 1, 1], [x, 1], [x, 0]]]}}]}}
    train, test = study("A", 0), study("C", 1)
    validate_partition_fields([train], [test])
    if change == "same":
        test["context_json"]["field_units"][0]["object"]["field_ref"] = "A"
    elif change == "overlap":
        test = study("C", 0.5)
    else:
        test["context_json"]["field_units"] = []
    with pytest.raises(ValueError):
        validate_partition_fields([train], [test])


@pytest.mark.parametrize("reference", ["observation_id", "source_observation_id", "submission_id", "capture_id", "collection_submission_ids", "source_snapshot_ids"])
def test_canonical_originals_cannot_cross_partitions(reference):
    """采用回执不同仍不能把同一原始观测、提交或来源用于两边。"""
    from modarchitect.dataset_partitions import validate_partition_originals

    left, right = {}, {}
    for content in (left, right):
        if reference.endswith("_ids"):
            content[reference] = ["canonical-original"]
        else:
            content["collection_lineage"] = {"values": [{"source_observations": [{reference: "canonical-original"}]}]}
    with pytest.raises(ValueError, match="share original"):
        validate_partition_originals(left, right)


def test_frozen_scope_keeps_test_rows_outside_training(research_client, monkeypatch, tmp_path):
    """A+B 仅24行供拟合门禁，C的12行在独立区块；旧快照不增加任何角色字段。"""
    from modarchitect.study_loop import StudyCollectionLoop
    from modarchitect.studies import ResearchStudies
    from modarchitect.persistence.base import internal_principal
    from modarchitect.training_scope import scope_readiness
    from test_shared_collection_datasets import collect_model_inputs
    from test_research_runtime import profiles_file
    from uuid import UUID

    client = research_client
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    saved, ids, site = implement_fields(client)
    for offset in range(3):
        collect_model_inputs(client, site + offset)
    scope = post(client, "/studies/" + ids[0] + "/training-scope", {"study_ids": ids[:2], "independent_test_study_ids": ids[2:]}).raise_for_status().json()
    loop = StudyCollectionLoop(ResearchStudies(client.app.state.research_runtime))
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    evidence, dataset = scope_readiness(loop, owner, UUID(ids[0]), scope)
    assert evidence["status"] == "ready", evidence
    content = dataset["content_json"]
    assert len(content["observations"]["rows"]) == 24
    assert len(content["independent_test"]["observations"]["rows"]) == 12
    assert len(content["field_units"]) == 2
    assert content["dataset_summary"]["total_rows"] == 36
    assert content["dataset_summary"]["training_rows"] == 18
    assert content["dataset_summary"]["dev_validation_rows"] == 6
    assert content["dataset_summary"]["independent_test_rows"] == 12
    assert content["dataset_summary"]["organization_unit"] == "point"
    assert post(client, "/studies/" + ids[2] + "/datasets", {"use_collection_tasks": True}).status_code == 422
    from modarchitect.sampling_requirements import sampling_readiness

    threshold = deepcopy(scope["scope_json"]["definition"])
    for requirement in threshold["collection_requirements"]:
        requirement["minimum_independent_units"] = 3
    sampling = sampling_readiness(threshold, content["observations"], field_units=content["field_units"],
                                  sampling_observations=content["sampling_observations"])
    assert sampling["ready"] is False  # C地块不能使A+B达到三个训练独立单元。
    from test_research_runtime import ScientificRunner, WORKER, calculate_next
    from modarchitect.contracts.identifiers import identity_sha256

    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    started = post(client, "/studies/" + ids[0] + "/scope-training", {}).raise_for_status().json()
    run_id = started["run_id"]
    # 排队阶段绝不提前评分或把测试地块当成自己的训练数据。
    path = "/studies/" + ids[0] + "/scope-training/" + run_id + "/independent-validation"
    assert post(client, path, {}).status_code == 422
    finished, _ = calculate_next(client, ScientificRunner())
    assert finished["run_id"] == run_id and finished["status"] == "succeeded"
    original = loop.studies.read_run(owner, UUID(ids[0]), UUID(run_id))
    diagnostics = identity_sha256(original["result_json"]["training_diagnostics"])
    pending = post(client, path, {}).raise_for_status().json()
    assert pending["status"] == "pending" and pending["independent_test_rows"] == 12
    assert post(client, path, {}).raise_for_status().json()["run_id"] == pending["run_id"]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=2) as executor:
        replies = list(executor.map(lambda _: post(client, path, {}).raise_for_status().json(), range(2)))
    assert {reply["run_id"] for reply in replies} == {pending["run_id"]}
    runner = ScientificRunner()
    evaluated, _ = calculate_next(client, runner)
    assert evaluated["run_id"] == pending["run_id"] and evaluated["status"] == "succeeded"
    assert "multivariate_linear_training" not in runner.calls
    checked = post(client, path, {}).raise_for_status().json()
    assert checked["status"] == "completed", checked
    assert checked["metric_details"][0]["rows"] == 12
    assert checked["metrics"]["mae"] == pytest.approx(0, abs=1e-10)
    assert checked["metrics"]["rmse"] == pytest.approx(0, abs=1e-10)
    assert checked["metrics"]["r2"] == pytest.approx(1)
    assert len(checked["residuals"]) == 12
    assert checked["fields"] == ["C 地块"]
    assert post(client, path, {}).json() == checked
    after = loop.studies.read_run(owner, UUID(ids[0]), UUID(run_id))
    assert after["result_sha256"] == original["result_sha256"]
    assert identity_sha256(after["result_json"]["training_diagnostics"]) == diagnostics
    validation_data = loop.studies.runtime.store.read(owner, UUID(pending["run_id"]))
    assert validation_data["result_json"]["metrics"][0]["rows"] == 12
    refused = post(client, "/studies/" + ids[0] + "/runs", {"dataset_snapshot_id": str(validation_data["dataset_snapshot_id"]), "operation": "train"})
    assert refused.status_code == 422
    pipeline = get(client, "/designs/" + saved["design_id"] + "/growth-pipeline", study_id=ids[0]).raise_for_status().json()
    assert pipeline["dataset_card"]["snapshot_code"] == "D01"
    assert pipeline["dataset_card"]["total_rows"] == 36
    assert pipeline["training_card"]["dataset_snapshot_code"] == "D01"
    assert pipeline["training_card"]["model_version_code"] == "V1"
    assert set(pipeline["training_card"]["training_fields"]) == {"A 地块", "B 地块"}
    assert pipeline["independent_validation_card"]["independent_fields"] == ["C 地块"]
    assert pipeline["summary"]["primary_metric"]["basis"] == "independent_validation"
    assert pipeline["summary"]["delta_vs_previous"] is None
    dashboard = get(client, "/studies/" + ids[0] + "/training").raise_for_status().json()
    assert dashboard["dataset_summary"]["total_rows"] == 36
    assert dashboard["independent_validation"]["metrics"] == checked["metrics"]
    assert get(client, "/designs/" + saved["design_id"] + "/growth-pipeline", company_id=2).status_code == 404
    # 同一参考集合采用准确兼容新修订，必须产生 D02/V2，旧成果永久可回读。
    adopted = post(client, "/studies/" + ids[0] + "/training-scope", {
        "study_ids": ids[:2], "independent_test_study_ids": ids[2:], "expected_scope_id": scope["scope_id"],
        "method": {"code": "multivariate_linear_training", "revision": 3}}).raise_for_status().json()
    assert adopted["scope_id"] != scope["scope_id"]
    next_run = post(client, "/studies/" + ids[0] + "/scope-training", {}).raise_for_status().json()
    assert next_run["run_id"] != run_id
    calculate_next(client, ScientificRunner())
    next_path = "/studies/" + ids[0] + "/scope-training/" + next_run["run_id"] + "/independent-validation"
    post(client, next_path, {}).raise_for_status()
    calculate_next(client, ScientificRunner())
    updated = get(client, "/designs/" + saved["design_id"] + "/growth-pipeline").raise_for_status().json()
    assert updated["dataset_card"]["snapshot_code"] == "D02"
    assert updated["training_card"]["model_version_code"] == "V2"
    assert updated["summary"]["iteration_count"] == 2
    assert updated["summary"]["delta_vs_previous"] is not None or checked["metrics"]["mae"] == 0
    assert loop.studies.read_run(owner, UUID(ids[0]), UUID(run_id))["result_sha256"] == original["result_sha256"]


def test_growth_without_independent_partition_and_new_observations(research_client, monkeypatch, tmp_path):
    """真实晚到采集只提示新资料，D01及旧请求内容不漂移，未配置不得冒充独立测试。"""
    from uuid import UUID
    from modarchitect.study_loop import StudyCollectionLoop
    from modarchitect.studies import ResearchStudies
    from modarchitect.persistence.base import internal_principal
    from test_shared_collection_jobs import jobs
    from test_research_runtime import profiles_file, WORKER, ScientificRunner, calculate_next
    from batch_shared_fixtures import plan_case

    client = research_client
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    definition = plan_case()
    definition["input_recipes"]["regression_config"]["value"]["training_end"] = "2025-04-08"
    saved, ids, site = implement_fields(client, count=2, definition=definition)
    study_id = ids[0]
    for job in jobs(client, site=site):
        if job["window"]["start_date"] > "2025-04-10":
            continue
        day = int(job["window"]["start_date"][-2:])
        post(client, "/collection-jobs/" + job["job_id"] + "/submission", {
            "revision_sha256": job["revision_sha256"], "observations": [{"record_ref": "EARLY-" + str(day),
                "observed_on": job["window"]["start_date"], "measurements": {
                    code: {"value": 10 + day if code == "soil_nitrate_n_0_20cm" else 0.5 + day * 0.1, "unit": field["unit"]}
                    for code, field in job["form"]["fields"].items()}}]}, query={"collector_ref": "C1"}).raise_for_status()
    loop = StudyCollectionLoop(ResearchStudies(client.app.state.research_runtime))
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    from datetime import date

    _, data = loop.readiness(owner, UUID(study_id), through_date=date(2025, 4, 10), _member_only=True)
    assert data
    frozen = loop.studies.runtime.datasets.store.save(owner, UUID(saved["design_id"]), data["content_json"], study_id=UUID(study_id))
    path = "/designs/" + saved["design_id"] + "/growth-pipeline"
    # 未关联训练的通用旧输入不授予D号；真实旧训练关联后仍可只读统计缺summary内容。
    assert get(client, path, study_id=study_id).raise_for_status().json()["dataset_snapshots"] == []
    started = post(client, "/studies/" + study_id + "/runs", {
        "dataset_snapshot_id": str(frozen["dataset_id"]), "operation": "train", "include_training_diagnostics": True}).raise_for_status().json()
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["run_id"] == started["run_id"] and completed["status"] == "succeeded"
    # v0.5.28未绑定实施/快照的历史失败运行仍合法存在；不得拿其null快照生成D/V。
    from sqlalchemy import insert
    from uuid import uuid4
    from modarchitect.runtime.store import runs, now
    from modarchitect.contracts.identifiers import identity_sha256

    applied, _ = loop.studies.applied(owner, UUID(study_id))
    with loop.studies.runtime.designs.store.transaction(owner) as tx:
        tx.connection.execute(insert(runs).values(run_id=uuid4(), design_id=UUID(saved["design_id"]),
            design_version_id=applied["design_version_id"], request_key="legacy-unbound-" + str(uuid4()), kind="train",
            input_json={}, input_sha256=identity_sha256({}), status="failed", error="Historical unbound run",
            created_at=now(), updated_at=now()))
    assert "independent_test" not in frozen["content_json"] and "dataset_summary" not in frozen["content_json"]
    before = get(client, path, study_id=study_id).raise_for_status().json()
    assert before["dataset_card"]["total_rows"] == 10
    assert before["independent_validation_card"]["status"] == "not_configured"
    assert before["dataset_card"]["has_newer_observations"] is False
    design_view = get(client, path).raise_for_status().json()
    assert design_view["training_card"]["run_status"] == "failed"
    assert design_view["training_card"]["training_rows"] is None
    assert design_view["training_card"]["dataset_snapshot_code"] is None
    # 只提交未完成的两天，既有十天不可覆盖。
    for job in jobs(client, site=site):
        if job["window"]["start_date"] <= "2025-04-10":
            continue
        day = int(job["window"]["start_date"][-2:])
        post(client, "/collection-jobs/" + job["job_id"] + "/submission", {
            "revision_sha256": job["revision_sha256"], "observations": [{"record_ref": "LATE-" + str(day),
                "observed_on": job["window"]["start_date"], "measurements": {
                    code: {"value": 10 + day if code == "soil_nitrate_n_0_20cm" else 0.5 + day * 0.1, "unit": field["unit"]}
                    for code, field in job["form"]["fields"].items()}}]}, query={"collector_ref": "C1"}).raise_for_status()
    after = get(client, path, study_id=study_id).raise_for_status().json()
    assert after["dataset_card"]["total_rows"] == 10 and after["dataset_card"]["has_newer_observations"] is True
    restored = loop.studies.runtime.datasets.store.read(owner, frozen["dataset_id"])
    assert restored["content_sha256"] == frozen["content_sha256"]
    dashboard = get(client, "/studies/" + study_id + "/training").raise_for_status().json()
    assert dashboard["independent_validation"]["status"] == "not_configured"


@pytest.mark.parametrize("case", ["varied", "constant", "missing_prediction", "estimated_target", "wrong_unit"])
def test_independent_metrics_use_all_dates_and_reject_false_coverage(case):
    """手算误差与常数R²边界，单独检查早于训练截止日的独立资料不被排除。"""
    from modarchitect.runtime.evaluation_ops import independent_evaluation

    observed = {"columns": [{"code": "lai", "name": "叶面积指数", "unit": "m2_m2", "value_kind": "observed"}],
                "rows": [{"object": {"field_ref": "C", "season_ref": "2025", "crop_code": "maize"},
                          "business_date": "2025-04-0" + str(index), "values": {"lai": value}}
                         for index, value in enumerate([1, 1 if case == "constant" else 2], 1)]}
    predicted = deepcopy(observed)
    predicted["columns"][0]["value_kind"] = "predicted"
    for row in predicted["rows"]:
        row["values"]["lai"] += 2
    if case == "missing_prediction":
        predicted["rows"].pop()
    if case == "estimated_target":
        observed["columns"][0]["value_kind"] = "estimated"
    if case == "wrong_unit":
        predicted["columns"][0]["unit"] = "cm"
    result = independent_evaluation({"prediction": predicted}, observed, {})
    assert result["independent_test_rows"] == 2
    if case in {"constant", "varied"}:
        assert result["status"] == "completed"
        assert result["metrics"]["mae"] == 2 and result["metrics"]["rmse"] == 2
        assert result["metrics"]["r2"] == (None if case == "constant" else -15)
    else:
        assert result["status"] == "failed" and result["metrics"] is None


def test_metric_comparison_requires_same_scientific_reference():
    """改测试集合、目标或口径时不能把差异说成模型成长。"""
    from modarchitect.growth_pipeline import metric_delta

    previous = {"code": "mae", "value": 2, "target": "lai", "unit": "m2_m2", "basis": "independent_validation", "reference_sha256": "same"}
    current = {**previous, "value": 1}
    assert metric_delta(current, previous) == -50
    for key in ("target", "unit", "basis", "reference_sha256"):
        assert metric_delta({**current, key: "different"}, previous) is None
    assert metric_delta(current, {**previous, "value": 0}) is None


def test_partition_unmatched_keeps_source_exclusions_without_double_counting_fields():
    """同一行缺两个外部列仍计一行，两成员引用同一排除身份也不重复计数。"""
    from modarchitect.dataset_partitions import partition_unmatched

    missing = {"object": {"field_ref": "A", "season_ref": "s", "crop_code": "maize"}, "business_date": "2025-04-12", "sample": None}
    first = {"excluded_source_rows": [{**missing, "missing_indicators": ["x"]}]}
    second = {"excluded_source_rows": [{**missing, "missing_indicators": ["y"]}]}
    assert partition_unmatched([({}, first), ({}, second)]) == 1


def test_legacy_member_without_business_name_remains_readable(monkeypatch):
    """历史网关实例成员可明确保存null业务名称，不得导致统计回读500。"""
    from modarchitect.growth_pipeline import training_summaries

    content = {"dataset_summary": {"training_rows": 8, "dev_validation_rows": 2},
               "training_scope": {"members": [{"study_id": "legacy", "business_context": None}]},
               "independent_test": {"rows": 2, "members": [{"study_id": "C", "business_context": None}]}}
    monkeypatch.setattr("modarchitect.independent_validation.validation_run", lambda *args, **kwargs: None)
    result = training_summaries(None, None, {"run_id": "run"}, content, {})
    assert result["training_summary"]["training_fields"] == ["legacy"]
    assert result["independent_validation"]["fields"] == ["C"]


def test_legacy_ambiguous_fit_boundaries_do_not_invent_row_counts():
    """多节点历史拟合边界不一致时，保留总数并明确训练/开发数未知。"""
    from modarchitect.dataset_partitions import dataset_summary

    content = {"observations": {"rows": [{"business_date": "2025-04-01", "sample": None}]}}
    definition = {"input_recipes": {"a": {"kind": "configuration", "value": {"training_end": "2025-04-01"}},
                                    "b": {"kind": "configuration", "value": {"training_end": "2025-04-02"}}}}
    result = dataset_summary(content, definition)
    assert result["total_rows"] == 1
    assert result["training_rows"] is None and result["dev_validation_rows"] is None


def test_openapi_advertises_optional_roles_and_independent_scope(research_client):
    """公开规范包含新增可选请求字段、查询参数及明确评分触发路径。"""
    spec = research_client.get("/openapi.json").raise_for_status().json()
    schemas = spec["components"]["schemas"]
    for name in ("DirectStudyBinding", "DirectStudyStart", "BatchRequirementEntry"):
        assert "dataset_role" in schemas[name]["properties"]
        assert "dataset_role" not in schemas[name].get("required", [])
    assert "independent_test_study_ids" in schemas["TrainingScopeRequest"]["properties"]
    assert "/api/v1/research/designs/{design_id}/growth-pipeline" in spec["paths"]
    assert "/api/v1/research/studies/{study_id}/scope-training/{run_id}/independent-validation" in spec["paths"]
