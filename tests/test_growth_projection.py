# -*- coding: utf-8 -*-
# @Time    : 2026/12/12 22:41
# @Author  : Codex
# @File    : test_growth_projection.py
"""合成双地块观测，仅替换容器传输，核对派生表、准确回执与独立评分边界。"""

from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from random import Random
from uuid import uuid4

import pytest

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.runtime.contracts import ObservationTable
from modarchitect.runtime.executor import execute
from modarchitect.runtime.preparation import prepare_observations, prepare_prediction
from modarchitect.runtime.result_lineage import validate_result_lineage
from modarchitect.runtime.service import execution_profiles, profiles
from modarchitect.runtime.training_diagnostics import enable_training_diagnostics
from modarchitect.runtime.training_readiness import training_readiness
from modarchitect.study_templates import template
from test_collection_frequency_alignment import source_records
from test_research_runtime import ScientificRunner


def _case(field="east"):
    """以十个样方构造原表和已核验的投影，日值设为常量以区分两个拟合输入。"""
    from modarchitect.potato_growth import FEATURES, PROFILE, TARGETS, growth_columns, growth_definition

    plan = growth_definition(deepcopy(template("potato-soil-npk-tuber-yield")["definition"]))
    variables = {v["code"]: v for v in plan["variables"]}
    columns = {r["variable_code"]: {"code": r["variable_code"], "name": variables[r["variable_code"]]["name"],
                                    "unit": variables[r["variable_code"]]["unit"], "value_kind": r["catalog_binding"]["value_nature"]}
               for r in plan["collection_requirements"]}
    obj = {"field_ref": field, "season_ref": "2026", "crop_code": "potato"}
    weather = ["temperature_mean_daily", "precipitation_daily"]
    raw, growth, daily = [], [], []
    rng = Random(field)
    for i in range(10):
        day = (date(2026, 7, 1) + timedelta(days=i * 4)).isoformat()
        base = {"object": obj, "business_date": day}
        sample = {"kind": "quadrat", "point_ref": field, "sample_ref": "%s-%s" % (field, day), "variety_no": "test"}
        values = {code: 10 + rng.random() * 10 for code in [*FEATURES[3:], *TARGETS]}
        readings = {weather[0]: 20.0, weather[1]: 1.0}
        derived = dict(zip(FEATURES[:3], [61 + 4 * i, 20 + rng.random(), 5 + rng.random()], strict=True))
        daily.append({**base, "values": readings})
        raw.append({**base, "sample": sample, "values": {**values, **readings}})
        growth.append({**base, "sample": sample, "values": {**values, **derived}})
    sources = source_records(plan, {"columns": [columns[c] for c in weather], "rows": daily})
    table = ObservationTable.model_validate({"columns": list(columns.values()), "rows": raw})
    derived_columns = growth_columns() + [columns[c] for c in [*FEATURES[3:], *TARGETS]]
    projection = {"profile": PROFILE, "study_id": str(uuid4()), "sowing_date": "2026-05-01",
                  "source_snapshot_ids": [str(uuid4()) for _ in range(14 * len(raw))],
                  "table": ObservationTable.model_validate({"columns": derived_columns, "rows": growth}).sealed()}
    return plan, table, sources, projection


@pytest.fixture
def growth_training(monkeypatch):
    """使用已登记训练、诊断及独立推理制品合同，原始气象来源按模拟快照验收。"""
    registry = Path(__file__).parents[1] / "components" / "adaptive_regression" / "runtime-profiles.json"
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(registry))
    plan, table, sources, projection = _case()
    payload = prepare_observations(plan, "train", table, "user_supplied", "synthetic-test", execution_profiles,
                                   source_snapshots=sources, alignment_evidence={"policy": plan["observation_alignment"]},
                                   exploration=projection).payload
    enable_training_diagnostics(payload)
    return payload


def test_growth_training_uses_frozen_projection_instead_of_daily_weather(growth_training):
    """原表、方案不变，训练就绪、容器、诊断与回执复核均采用同一六因素表。"""
    from modarchitect.potato_growth import FEATURES

    payload = growth_training
    before = deepcopy(payload)
    check = training_readiness(payload)
    assert check["status"] == "ready"
    assert check["nodes"][0]["feature_selection"]["active_features"] == list(FEATURES)
    result = execute(payload, ScientificRunner())
    validate_result_lineage(payload, result)
    model = result["pipeline"]
    assert payload == before and model["plan"] == before["plan"]
    assert model["exploration"]["training_projection_sha256"] == identity_sha256(payload["exploration"])
    assert model["input_columns"] == payload["exploration"]["table"]["columns"]
    assert model["states"]["regression"]["feature_selection"]["active_features"] == list(FEATURES)
    assert len(result["training_diagnostics"]["regression"]["fitted_values"]["rows"]) == 8
    assert [m["rows"] for m in result["metrics"]] == [2, 2]
    altered = deepcopy(result)
    altered["pipeline"]["exploration"]["features"] = []
    with pytest.raises(ValueError):
        validate_result_lineage(payload, altered)
    swapped = deepcopy(result)
    swapped["pipeline"]["states"]["regression"]["base_model"]["source_sha256"] = ["0" * 64]
    with pytest.raises(ValueError):
        validate_result_lineage(payload, swapped)
    with pytest.raises(ValueError):
        prepare_prediction({"model_json": model}, ObservationTable.model_validate(payload["observations"]),
                           "user_supplied", "synthetic-test", profiles(), [])


def test_readiness_rejects_collinearity_in_derived_features(growth_training):
    """仅派生列共线也应在训练前阻断。"""
    from modarchitect.potato_growth import FEATURES

    projection = growth_training["exploration"]
    for row in projection["table"]["rows"]:
        row["values"][FEATURES[2]] = 2 * row["values"][FEATURES[1]]
    projection["table"] = ObservationTable.model_validate(projection["table"]).sealed()
    assert training_readiness(growth_training)["nodes"][0]["reason"] == "unidentifiable_features"


@pytest.mark.parametrize("change", ["origin", "unit", "label", "window", "plan", "missing"])
def test_projection_rejects_mismatched_observations_before_execution(growth_training, change):
    """即使派生表重算了摘要，也不能更换样本、目标、准确单位、方案或来源。"""
    from modarchitect.potato_growth import TARGETS

    projection = growth_training["exploration"]
    row = projection["table"]["rows"][0]
    if change == "origin":
        row["sample"]["sample_ref"] = "other"
    elif change == "unit":
        projection["table"]["columns"][1]["unit"] = "mm"
    elif change == "label":
        row["values"][TARGETS[0]] += 1
    elif change == "window":
        projection["source_snapshot_ids"] = []
    elif change == "plan":
        growth_training["plan"]["observation_alignment"]["past_inputs"][0]["max_age_days"] = 3
    else:
        projection["table"]["rows"].pop()
    projection["table"] = ObservationTable.model_validate(projection["table"]).sealed()
    runner = ScientificRunner()
    with pytest.raises(ValueError):
        execute(growth_training, runner)
    assert not runner.calls


def test_validation_uses_saved_training_state_and_only_frozen_west_features(growth_training, monkeypatch):
    """SQLite 仅代替存储环境，实际验证模型登记、队列载荷、独立制品调用和指标回执。"""
    from contextlib import nullcontext
    from types import SimpleNamespace
    from unittest.mock import Mock
    from uuid import UUID

    from sqlalchemy import create_engine, select

    from modarchitect.independent_validation import start_validation
    from modarchitect.potato_growth import FEATURES, PROFILE
    from modarchitect.report_tasks.contracts import WorkspaceReportStart
    from modarchitect.report_tasks.service import ReportTasks
    from modarchitect.runtime.evaluation_ops import observation_input
    from modarchitect.runtime.store import RuntimeStore, models, now, queue, runs
    from modarchitect.studies import ResearchStudies

    training = growth_training
    result = execute(training, ScientificRunner())
    run_id, study_id = uuid4(), UUID(training["exploration"]["study_id"])
    version, design, train_snapshot, test_snapshot = uuid4(), uuid4(), uuid4(), uuid4()
    west_plan, west_table, test_sources, test_projection = _case("west")
    source_ids = [row["snapshot_id"] for row in test_sources]
    test = {"members": [{"study_id": test_projection["study_id"], "source_snapshot_ids": source_ids}],
            "rows": len(west_table.rows), "source_snapshot_ids": source_ids, "observations": west_table.sealed(),
            "observation_alignment": {"policy": west_plan["observation_alignment"]}, "exploration": test_projection}
    content = {"training_scope": {"members": [{"study_id": str(study_id)}], "definition": training["plan"],
                                  "exploration": PROFILE}, "observations": training["observations"],
               "exploration": training["exploration"], "data_kind": "user_supplied", "independent_test": test}
    owner = SimpleNamespace(subject="synthetic-test", company=SimpleNamespace(source="mock", company_id=1))
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        for table in (runs, models, queue):
            table.create(connection)
        connection.execute(runs.insert().values(
            run_id=run_id, design_id=design, design_version_id=version, study_id=study_id,
            dataset_snapshot_id=train_snapshot, kind="train", status="succeeded", request_key="test-train",
            input_json=training, input_sha256=identity_sha256(training), result_json=result,
            result_sha256=identity_sha256(result), created_at=now(), updated_at=now()))
        stage = Mock(connection=connection)
        runtime = Mock()
        runtime.designs.store.transaction.side_effect = lambda owner: nullcontext(stage)
        runtime.store = RuntimeStore(runtime.designs.store)
        runtime.datasets.resolve.return_value = content
        def save_scoring_snapshot(owner, design_id, frozen, **kwargs):
            """实际保存会先为评分快照构造摘要，不能把独立行计入拟合或再次排除。"""
            from modarchitect.persistence.summary_store import dataset_projection

            assert "observation_alignment" not in frozen
            counts = dataset_projection(frozen, training["plan"])["dataset_summary"]
            assert counts["total_rows"] == counts["independent_test_rows"] == len(west_table.rows)
            assert counts["training_rows"] == counts["dev_validation_rows"] == counts["unmatched_count"] == 0
            assert counts["training_cutoff"] is None and counts["organization_unit"] == "quadrat"
            return {"dataset_id": test_snapshot}

        runtime.datasets.store.save.side_effect = save_scoring_snapshot
        studies = ResearchStudies(runtime)
        studies.applied = Mock(return_value=({"design_version_id": version, "design_id": design}, {}))
        studies.read_run = Mock(return_value=runtime.store.read(owner, run_id))
        resolved = Mock(side_effect=lambda *args, independent_sources: independent_sources.extend(test_sources))
        monkeypatch.setattr("modarchitect.training_scope.resolve_dataset_sources", resolved)
        receipt = start_validation(studies, owner, study_id, run_id)
        assert receipt["status"] == "pending"
        resolved.assert_called_once()
        model = connection.execute(select(models)).mappings().one()
        assert model["model_json"] == result["pipeline"]
        runtime.designs.version.return_value = {"design_id": design, "definition": {"research_plan": training["plan"]}}
        reports = Mock()
        reports.replay.return_value = None
        start = WorkspaceReportStart.model_validate({
            "design_version_id": version, "model_id": model["model_id"],
            "observation_start": "2026-09-01", "observation_end": "2026-09-07",
            "objects": [{"object": training["observations"]["rows"][0]["object"],
                         "reference_point": {"latitude": 41, "longitude": 111}}]})
        with pytest.raises(ValueError, match="不能发布持续预测任务"):
            ReportTasks(runtime, reports).launch(owner, start, "test-publish")
        packet = connection.scalar(select(runs.c.input_json).where(runs.c.kind == "predict"))
        assert packet["model_sha256"] == model["model_sha256"]
        assert packet["independent_validation"]["partition_sha256"] == identity_sha256(test)
        assert packet["observations"] == test["observations"] and packet["exploration"] == test_projection
        runner = ScientificRunner()
        evaluated = execute(packet, runner)
        validate_result_lineage(packet, evaluated)
        assert runner.calls == ["multivariate_linear_predict"]
        assert evaluated["receipts"][0]["inputs"]["observations"] == observation_input(
            test_projection["table"], list(FEATURES)).digest
        assert evaluated["pipeline"] == model["model_json"]
        assert evaluated["independent_validation"]["status"] == "completed"
        assert len(evaluated["independent_validation"]["residuals"]) == 2 * len(west_table.rows)
        assert start_validation(studies, owner, study_id, run_id) == receipt
        runtime.datasets.store.save.assert_called_once()
        for key in ("independent_validation", "exploration"):
            with pytest.raises(ValueError):
                execute({k: v for k, v in packet.items() if k != key}, runner)
        packet["independent_validation"]["projection_sha256"] = "0" * 64
        with pytest.raises(ValueError):
            execute(packet, runner)
        assert runner.calls == ["multivariate_linear_predict"]
    engine.dispose()
