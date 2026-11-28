# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:35
# @Author  : Codex
# @File    : test_extended_tabular.py
"""新表格方法与原库数值对照，以及冻结、泄漏、身份和状态反例。"""

from copy import deepcopy
from datetime import date, timedelta
import json

import numpy as np
import pytest

from components.extended_tabular import estimators
from components.extended_tabular.component import predict, train
from components.extended_tabular.specs import SEEDED, SPECS


def example() -> tuple[dict, dict]:
    """两点多日期两目标的明确合成资料，验证样本身份而非农业精度。"""
    rng = np.random.default_rng(20261126)
    rows = []
    for i, (a, b) in enumerate(rng.uniform(0.1, 2, (80, 2))):
        point = "p%s" % (i % 2)
        rows.append({"object": {"field_ref": "field", "crop_code": "maize", "season_ref": "season"},
                     "business_date": (date(2026, 4, 1) + timedelta(days=i // 2)).isoformat(),
                     "sample": {"kind": "point", "point_ref": point, "sample_ref": point, "variety_no": "simulated"},
                     "values": {"a": float(a), "b": float(b), "y": float(10 + 3 * a + b * b), "z": float(2 + a * b)}})
    table = {"columns": [{"code": code, "name": code, "unit": "1", "value_kind": "observed"} for code in ("a", "b", "y", "z")],
             "rows": rows, "source_sha256": ["a" * 64]}
    return table, {"features": ["a", "b"], "targets": ["y", "z"], "training_end": "2026-04-30", "seed": 17}


def future(table: dict) -> dict:
    """独立应用只提供因素，不携带训练标签。"""
    return {**table, "columns": table["columns"][:2], "rows": [
        {**row, "values": {k: row["values"][k] for k in ("a", "b")}} for row in table["rows"][60:]]}


@pytest.mark.parametrize("algorithm", SPECS)
def test_all_methods_match_native_library_on_unseen_rows(algorithm):
    """导出后的独立预测与原库在未见数据上逐值一致，状态可纯 JSON 往返。"""
    rng = np.random.default_rng(19)
    x = rng.normal(size=(80, 3))
    y = x[:, 0] * 0.5 + np.sin(x[:, 1]) - x[:, 2] ** 2 * 0.2
    model = estimators.estimator(algorithm, 3, len(x), 17).fit(x, y)
    state = json.loads(json.dumps(estimators.fit(algorithm, x, y, 17), allow_nan=False))
    query = rng.normal(size=(21, 3))
    np.testing.assert_allclose(estimators.predict(algorithm, state, query), np.asarray(model.predict(query)).ravel(), rtol=1e-7, atol=1e-8)


@pytest.mark.parametrize("algorithm", SPECS)
def test_multitarget_saved_model_retains_samples_and_excludes_holdout(algorithm, monkeypatch):
    """所有新方法保存两目标，修改未来标签不能影响预处理或模型状态。"""
    table, parameters = example()
    if algorithm not in SEEDED:
        parameters.pop("seed")
    trained = train({"observations": table}, parameters, algorithm=algorithm)
    modified = deepcopy(table)
    for row in modified["rows"][60:]:
        row["values"]["y"], row["values"]["z"] = 999999.0, -999999.0
    repeated = train({"observations": modified}, parameters, algorithm=algorithm)
    assert trained["trained_model"] == repeated["trained_model"]
    model = json.loads(json.dumps(trained["trained_model"], allow_nan=False))

    def forbidden(*args, **kwargs):
        """任何独立应用阶段的拟合调用都属于回归失败。"""
        raise AssertionError("Prediction attempted to train")

    monkeypatch.setattr(estimators, "fit", forbidden)
    result = predict({"observations": future(table), "model": model}, {}, algorithm=algorithm)
    assert result["predictions"] == trained["predictions"]
    assert all(r["sample"] == original["sample"] and set(r["values"]) == {"y", "z"}
               for r, original in zip(result["predictions"]["rows"], table["rows"][60:], strict=True))


@pytest.mark.parametrize("algorithm", SPECS)
def test_each_method_rejects_changed_roles_units_scales_and_state(algorithm):
    """不兼容输入不得借用数值形状绕过原作物、尺度、来源和模型身份。"""
    table, parameters = example()
    if algorithm not in SEEDED:
        parameters.pop("seed")
    model = train({"observations": table}, parameters, algorithm=algorithm)["trained_model"]
    query = future(table)
    for kind in ("unit", "nature", "point", "crop", "cutoff", "missing", "boolean"):
        bad = deepcopy(query)
        if kind == "unit":
            bad["columns"][0]["unit"] = "cm"
        if kind == "nature":
            bad["columns"][0]["value_kind"] = "predicted"
        if kind == "point":
            bad["rows"][0]["sample"]["kind"] = "plant"
        if kind == "crop":
            bad["rows"][0]["object"]["crop_code"] = "potato"
        if kind == "cutoff":
            bad["rows"][0]["business_date"] = parameters["training_end"]
        if kind == "missing":
            del bad["rows"][0]["values"]["a"]
        if kind == "boolean":
            bad["rows"][0]["values"]["a"] = True
        with pytest.raises(ValueError):
            predict({"observations": bad, "model": model}, {}, algorithm=algorithm)
    for change in ({"algorithm": "unknown"}, {"feature_scale": [0, 1]}, {"states": []}, {"source_sha256": ["bad"]}):
        with pytest.raises(ValueError):
            predict({"observations": query, "model": {**model, **change}}, {}, algorithm=algorithm)
    invalid = deepcopy(table)
    invalid["columns"][2]["value_kind"] = "estimated"
    with pytest.raises(ValueError, match="observed targets"):
        train({"observations": invalid}, parameters, algorithm=algorithm)


def test_numeric_state_rejects_cycles_hidden_code_and_invalid_dimensions():
    """所有数值状态族拒绝额外执行字段、循环树和非法权重形状。"""
    x = np.ones((2, 2))
    cases = [("ridge", {"coefficients": [1, 1], "intercept": 0, "module": "os"}),
             ("ridge", {"coefficients": [True, 1], "intercept": 0}),
             ("svr", {"reference": [[1, 1]], "dual": [1], "gamma": -1, "intercept": 0}),
             ("extra_trees", {"trees": [[[0, 1, 0, 1, 0], [-1, 0, -1, -1, 1]]], "bias": 0, "weight": 1, "float32": True}),
             ("mlp", {"weights": [[[1]], [[1]]], "biases": [[0], [0]]}),
             ("additive_spline", {"splines": [], "coefficients": [], "intercept": 0}),
             ("knn", {"reference": [[1, 1]], "targets": [1], "k": 5})]
    for algorithm, state in cases:
        with pytest.raises(ValueError):
            estimators.predict(algorithm, state, x)


@pytest.mark.parametrize("case", ("too_few", "too_many", "kernel_budget", "features", "targets"))
def test_resource_budgets_reject_before_fitting(case, monkeypatch):
    """样本不足、资源超限和列数超限必须在原生估计器执行前被拒绝。"""
    table, parameters = example()
    parameters.pop("seed")
    algorithm = "svr" if case == "kernel_budget" else "ridge"
    if case == "too_few":
        table["rows"] = table["rows"][:7]
    if case in {"too_many", "kernel_budget"}:
        count = 10001 if case == "too_many" else 1001
        original = table["rows"][0]
        table["rows"] = [{**original, "sample": {**original["sample"], "point_ref": "p%s" % i, "sample_ref": "p%s" % i}}
                         for i in range(count)]
    if case == "features":
        parameters["features"] = ["x%s" % i for i in range(65)]
    if case == "targets":
        parameters["targets"] = ["y%s" % i for i in range(9)]

    def forbidden(*args, **kwargs):
        """超预算输入不能占用拟合资源。"""
        raise AssertionError("An invalid dataset reached the estimator")

    monkeypatch.setattr(estimators, "fit", forbidden)
    with pytest.raises(ValueError, match="budget"):
        train({"observations": table}, parameters, algorithm=algorithm)


def test_oversized_saved_state_is_rejected_before_numeric_execution(monkeypatch):
    """已保存状态同样有字节上限，不能用额外内容绕过执行预算。"""
    table, parameters = example()
    parameters.pop("seed")
    model = train({"observations": table}, parameters, algorithm="ridge")["trained_model"]
    model["unexpected"] = "x" * 3_800_000

    def forbidden(*args, **kwargs):
        """超限状态不得进入数值解释器。"""
        raise AssertionError("An oversized state reached numeric execution")

    monkeypatch.setattr(estimators, "predict", forbidden)
    with pytest.raises(ValueError, match="byte budget"):
        predict({"observations": future(table), "model": model}, {}, algorithm="ridge")
