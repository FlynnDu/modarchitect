# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 15:11
# @Author  : Codex
# @File    : test_scientific_acceptance.py
"""按完整样本、参考成员和封存时间验收研究评分，避免虚增覆盖或证据。"""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from modarchitect.runtime.executor import evaluate, execute
from modarchitect.runtime.contracts import ObservationTable
from modarchitect.runtime.preparation import prepare_observations
from test_research_runtime import ScientificRunner, profiles_file


def example_tables():
    """同一点两株各两次观测，四条记录只有两个被观测对象。"""
    column = {"code": "mass", "name": "茎叶鲜重", "unit": "g_plant", "value_kind": "observed"}
    rows = [{"object": {"field_ref": "field-a", "crop_code": "tomato", "season_ref": "season-a"},
             "business_date": day,
             "sample": {"kind": "plant", "point_ref": "point-a", "sample_ref": sample, "variety_no": "variety-a"},
             "values": {"mass": value}}
            for day, sample, value in [("2025-04-01", "plant-a", 10.0), ("2025-04-01", "plant-b", 20.0),
                                       ("2025-04-02", "plant-a", 30.0), ("2025-04-02", "plant-b", 40.0)]]
    observed = {"columns": [column], "rows": rows}
    predicted = {"columns": [{**column, "value_kind": "predicted"}], "rows": deepcopy(rows)}
    return observed, predicted


def test_duplicate_component_predictions_cannot_inflate_coverage():
    """组件重复回传同一株同日的结果时拒绝评分，不能得到超过一的覆盖率。"""
    observed, predicted = example_tables()
    predicted["rows"].append(deepcopy(predicted["rows"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        evaluate({"prediction": predicted}, observed, {})


def test_evaluation_honors_the_sealed_holdout_end():
    """结束日外的极端误差不参与冻结窗口，窗口内误差由独立算例确定为一克。"""
    observed, predicted = example_tables()
    for row in predicted["rows"]:
        row["values"]["mass"] += 1 if row["business_date"] == "2025-04-01" else 1000
    metric, = evaluate({"prediction": predicted}, observed, {}, holdout_end="2025-04-01")
    assert metric["rows"] == metric["expected_rows"] == 2
    assert metric["rmse"] == metric["mae"] == metric["bias"] == 1.0
    assert metric["coverage"] == 1.0


def test_comparisons_identify_reference_members_pairs_and_repeated_units():
    """同一参考集合可核对，少预测一行的评分不与完整集合混为一谈。"""
    observed, predicted = example_tables()
    complete, = evaluate({"prediction": predicted}, observed, {})
    assert complete["observation_units"] == 2 and complete["rows"] == 4
    assert complete["reference_sha256"] == complete["paired_reference_sha256"]
    predicted["rows"].pop()
    partial, = evaluate({"prediction": predicted}, observed, {})
    assert partial["reference_sha256"] == complete["reference_sha256"]
    assert partial["paired_reference_sha256"] != complete["paired_reference_sha256"]
    assert partial["missing_prediction_rows"] == 1 and partial["coverage"] == 0.75
    observed["rows"].reverse()
    predicted["rows"].reverse()
    reordered, = evaluate({"prediction": predicted}, observed, {})
    assert reordered == partial
    observed["rows"][0]["values"]["mass"] += 2
    changed, = evaluate({"prediction": predicted}, observed, {})
    assert changed["reference_sha256"] != partial["reference_sha256"]


@pytest.mark.parametrize("scope", ["empty", "sample_ref", "point_ref", "variety_no", "field_ref", "crop_code", "season_ref"])
def test_no_pairs_reports_missing_coverage_instead_of_omitting_evaluation(scope):
    """空预测或任何对象身份错位都保留零覆盖及缺失数量，不静默省略评价。"""
    observed, predicted = example_tables()
    predicted["rows"] = [] if scope == "empty" else predicted["rows"][:1]
    if scope != "empty":
        identity = "sample" if scope in {"sample_ref", "point_ref", "variety_no"} else "object"
        predicted["rows"][0][identity][scope] = "another_identity"
    metric, = evaluate({"prediction": predicted}, observed, {})
    assert metric["status"] == "no_paired_observations"
    assert metric["rows"] == metric["observation_units"] == 0
    assert metric["missing_prediction_rows"] == 4 and metric["coverage"] == 0
    assert metric["unmatched_prediction_rows"] == int(scope != "empty")
    assert "rmse" not in metric and "r2" not in metric


@pytest.mark.parametrize("defect", ["duplicate_reference", "missing_value", "nonfinite", "boolean", "duplicate_column", "malformed_rows"])
def test_invalid_reference_or_component_tables_are_rejected_before_scoring(defect):
    """实测和组件边界都校验唯一、完整及有限数值，防止覆盖或错误精度。"""
    observed, predicted = example_tables()
    if defect == "duplicate_reference":
        observed["rows"].append(deepcopy(observed["rows"][0]))
    elif defect == "duplicate_column":
        predicted["columns"].append(deepcopy(predicted["columns"][0]))
        predicted["rows"] = []
    elif defect == "malformed_rows":
        predicted["rows"] = "not-a-table"
    else:
        value = predicted["rows"][0]["values"]
        if defect == "missing_value":
            value.clear()
        else:
            value["mass"] = float("nan") if defect == "nonfinite" else True
    with pytest.raises(ValueError):
        evaluate({"prediction": predicted}, observed, {})


def test_frozen_evaluation_end_applies_to_training_but_not_future_model_predictions(tmp_path):
    """真实算法经正式准备和执行边界评分三天；保存状态后仍能评价更晚的新数据。"""
    example = json.loads((Path(__file__).parents[1] / "modarchitect/web/designer/system-study.json").read_text(encoding="utf-8"))
    definition = example["definition"]
    definition["evaluation"]["numeric_gate"] = {
        "target_code": "lai", "metric": "rmse", "maximum_error": 1.0, "minimum_rows": 3,
        "minimum_independent_units": 1, "minimum_coverage": 1.0,
        "holdout_start": "2026-05-11", "holdout_end": "2026-05-13"}
    registered = json.loads(profiles_file(tmp_path / "profiles.json").read_text(encoding="utf-8"))
    prepared = prepare_observations(definition, "train", ObservationTable.model_validate(example["observations"]),
                                    "synthetic", "simulated-owner", lambda _: registered)
    trained = execute(prepared.payload, ScientificRunner())
    assert all(metric["rows"] == metric["expected_rows"] == 3 for metric in trained["metrics"])
    assert all(metric["excluded_prediction_rows"] == 17 for metric in trained["metrics"])
    future = deepcopy(example["observations"])
    future["rows"] = future["rows"][-2:]
    prediction = execute({"kind": "predict", "pipeline": trained["pipeline"],
                          "observations": ObservationTable.model_validate(future).sealed(),
                          "data_kind": "synthetic"}, ScientificRunner())
    assert prediction["metrics"] and all(metric["rows"] > 0 for metric in prediction["metrics"])


@pytest.mark.parametrize("defect", ["estimated", "predicted", "wrong_unit"])
def test_training_labels_keep_their_measured_nature_and_scientific_unit(tmp_path, defect):
    """估计值、预测值或改为单株鲜重单位的列不能充当面积干物质实测。"""
    example = json.loads((Path(__file__).parents[1] / "modarchitect/web/designer/system-study.json").read_text(encoding="utf-8"))
    target = next(column for column in example["observations"]["columns"] if column["code"] == "agb_kg_ha")
    target.update({"unit": "g_plant"} if defect == "wrong_unit" else {"value_kind": defect})
    registered = json.loads(profiles_file(tmp_path / "profiles.json").read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        prepare_observations(example["definition"], "train", ObservationTable.model_validate(example["observations"]),
                             "synthetic", "simulated-owner", lambda _: registered)


@pytest.mark.parametrize("algorithm", ["multivariate_linear", "random_forest", "xgboost", "gaussian_process"])
def test_holdout_extremes_do_not_change_training_or_preprocessing(algorithm):
    """改变全部留出值后，两个模型对同一新输入的输出仍相同，验证拟合边界。"""
    from components.sample_learning.component import predict, train

    observed, _ = example_tables()
    observed["columns"].append({"code": "height", "name": "株高", "unit": "cm", "value_kind": "observed"})
    observed["rows"] = [{**deepcopy(observed["rows"][0]), "business_date": "2025-04-%02d" % (index + 1),
                         "values": {"mass": float(index * 2 + 1), "height": float(index)}} for index in range(12)]
    parameters = {"features": ["height"], "targets": ["mass"], "training_end": "2025-04-08"}
    first = train({"observations": ObservationTable.model_validate(observed).sealed()}, parameters, algorithm=algorithm)
    for row in observed["rows"][8:]:
        row["values"] = {"height": row["values"]["height"] + 10000, "mass": 100000.0}
    second = train({"observations": ObservationTable.model_validate(observed).sealed()}, parameters, algorithm=algorithm)
    query = {"columns": [observed["columns"][-1]],
             "rows": [{**row, "values": {"height": row["values"]["height"]}} for row in observed["rows"][:2]]}
    table = ObservationTable.model_validate(query).sealed()
    assert predict({"model": first["trained_model"], "observations": table}, {}, algorithm=algorithm) == predict(
        {"model": second["trained_model"], "observations": table}, {}, algorithm=algorithm)
