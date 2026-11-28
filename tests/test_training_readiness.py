# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 14:34
# @Author  : Codex
# @File    : test_training_readiness.py
"""首轮训练数量、留出及可辨识性的临界情况，不能用总行数替代。"""

from datetime import date, timedelta

import pytest

from modarchitect.runtime.training_readiness import training_readiness


@pytest.mark.parametrize("history,future,constant,ready,reason", [
    (7, 3, False, False, "insufficient_data"),
    (8, 1, False, False, "insufficient_data"),
    (8, 2, True, False, "unidentifiable_features"),
    (8, 2, False, True, None),
])
def test_initial_training_requires_both_fitting_and_holdout_evidence(history, future, constant, ready, reason):
    """足够总行数不能掩盖训练不足、留出不足或退化因素。"""
    rows = [{"business_date": (date(2025, 4, 1) + timedelta(days=index)).isoformat(),
             "values": {"x": 1 if constant else index, "y": index + 1}} for index in range(history + future)]
    payload = {"observations": {"rows": rows}, "plan": {"evaluation": {}, "input_recipes": {
        "fit": {"kind": "configuration", "value": {"features": ["x"], "targets": ["y"], "training_end": rows[history - 1]["business_date"]}}},
        "composition": {"nodes": [{"code": "fit", "component": {"code": "multivariate_linear_training", "revision": 2},
                                    "bindings": [{"source": {"port": "fit"}}]}]}}}
    result = training_readiness(payload)
    [node] = result["nodes"]
    assert node["ready"] is ready and node["reason"] == reason
    assert node["training_rows"] == history and node["holdout_rows"] == future
    assert set(node["training_dates"]).isdisjoint(node["holdout_dates"])
