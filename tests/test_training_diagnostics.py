# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 13:01
# @Author  : Codex
# @File    : test_training_diagnostics.py
"""逐方法验证训练拟合只读状态、真实成员和来源拒绝。"""

from copy import deepcopy
import json
from pathlib import Path

import pytest
import math
from datetime import date, timedelta

from components.extended_tabular.component import train as extended_train
from components.extended_tabular.specs import SEEDED, SPECS
from components.sample_learning.component import train as sample_train
from components.sigmoid_curves.component import train as curve_train
from components.training_diagnostics.component import diagnose

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize("algorithm", list(SPECS) + ["multivariate_linear", "random_forest", "xgboost", "gaussian_process", "gompertz", "richards"])
def test_every_current_method_produces_fitted_values_without_refitting(algorithm, monkeypatch):
    """训练后的诊断不调用任何拟合器，保留原采样身份及真实训练日期。"""
    if algorithm in SPECS:
        example = json.loads((ROOT / "components/extended_tabular/examples/observations.json").read_bytes())
        table, parameters = example["observations"], example["parameters"]
        parameters = {key: value for key, value in parameters.items() if key != "seed" or algorithm in SEEDED}
        result = extended_train({"observations": table}, parameters, algorithm=algorithm)
        component = {"code": algorithm + "_training", "revision": 1}
    elif algorithm in {"gompertz", "richards"}:
        example = json.loads((ROOT / ("components/sigmoid_curves/examples/" + algorithm + ".json")).read_bytes())
        table = example["observations"]
        result = curve_train({"observations": table}, example["parameters"], algorithm=algorithm)
        component = {"code": algorithm + "_curve_training", "revision": 1}
    else:
        folder = ROOT / "components/sample_learning/examples"
        table = json.loads((folder / "observations.json").read_bytes())
        parameters = json.loads((folder / "parameters.json").read_bytes())
        result = sample_train({"observations": table}, parameters, algorithm=algorithm)
        component = {"code": algorithm + "_training", "revision": 2}
    state = deepcopy(result["trained_model"])

    def no_refit(*args, **kwargs):
        """任何诊断中的再次拟合均视为失败。"""
        raise AssertionError("Diagnostic attempted to refit a model")

    monkeypatch.setattr("components.extended_tabular.estimators.fit", no_refit)
    monkeypatch.setattr("components.tabular_learning.estimators.fit", no_refit)
    monkeypatch.setattr("components.sigmoid_curves.component.fit", no_refit)
    fitted = diagnose({"observations": table, "model": state}, {"training_component": component})["fitted_values"]
    cutoff = state["training_end"]
    expected = [row for row in table["rows"] if row["business_date"] <= cutoff]
    assert len(fitted["rows"]) == len(expected)
    assert [row.get("sample") for row in fitted["rows"]] == [row.get("sample") for row in expected]
    assert {row["business_date"] for row in fitted["rows"]} == {row["business_date"] for row in expected}
    assert state == result["trained_model"]
    wrong = deepcopy(table)
    wrong["source_sha256"] = ["0" * 64]
    with pytest.raises(ValueError, match="frozen training input"):
        diagnose({"observations": wrong, "model": state}, {"training_component": component})
    with pytest.raises(ValueError, match="no registered"):
        diagnose({"observations": table, "model": state}, {"training_component": {**component, "revision": 99}})


@pytest.mark.parametrize("algorithm", ["multivariate_linear", "random_forest", "xgboost", "gaussian_process", "historical_logistic"])
def test_legacy_state_adapters_preserve_frozen_dates_and_objects(algorithm, monkeypatch):
    """历史准确模型可读可诊断，不因新采样身份合同被静默改版。"""
    monkeypatch.syspath_prepend(str(ROOT / "components/logistic_growth/src"))
    from components.research_runtime import growth, linear
    from components.tabular_learning.component import train

    table = {"source_sha256": ["a" * 64], "columns": [
        {"code": "x", "name": "日序", "unit": "day", "value_kind": "observed"},
        {"code": "y", "name": "观测", "unit": "cm", "value_kind": "observed"}], "rows": [
        {"object": {"field_ref": "A", "crop_code": "maize", "season_ref": "2025"},
         "business_date": (date(2025, 4, 1) + timedelta(days=i)).isoformat(),
         "values": {"x": i + 1, "y": 10 / (1 + math.exp(-.4 * (i - 8)))}} for i in range(20)]}
    parameters = {"features": ["x"], "targets": ["y"], "training_end": "2025-04-16"}
    if algorithm == "historical_logistic":
        trained = growth.forecast({"observations": table}, {"x_code": "x", "target_code": "y", "fit_through": "2025-04-16"})
    elif algorithm == "multivariate_linear":
        trained = linear.train({"observations": table}, parameters)
    else:
        trained = train({"observations": table}, parameters, algorithm=algorithm)
    model = deepcopy(trained["trained_model"])

    def no_refit(*args, **kwargs):
        """诊断不能再次拟合历史状态。"""
        raise AssertionError("Legacy model was refitted")

    monkeypatch.setattr(growth, "fit_curve", no_refit)
    monkeypatch.setattr("components.tabular_learning.estimators.fit", no_refit)
    result = diagnose({"observations": table, "model": model}, {"training_component": {"code": algorithm + "_training", "revision": 1}})
    rows = result["fitted_values"]["rows"]
    assert [row["business_date"] for row in rows] == [row["business_date"] for row in table["rows"][:16]]
    assert all(row["object"] == table["rows"][0]["object"] for row in rows)
    assert model == trained["trained_model"]
