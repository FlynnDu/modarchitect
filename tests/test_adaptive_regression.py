# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:22
# @Author  : Codex
# @File    : test_adaptive_regression.py
"""常量处理仅学习训练成员，独立预测复用状态且不掩盖缺失或外推。"""

from copy import deepcopy
from datetime import date, timedelta
import json

import pytest

from components.adaptive_regression.component import train, predict
from components.sample_learning.component import train as legacy_train


def inputs(*, varying_soil=False):
    """构造13训练4留出；源列完整保留，两个因素可独立辨识。"""
    rows = [{"object": {"field_ref": "A" if i % 2 else "B", "crop_code": "potato", "season_ref": "2026"},
             "business_date": (date(2026, 10, 11) + timedelta(days=i * 3)).isoformat(),
             "sample": {"kind": "point", "point_ref": "P01", "sample_ref": "P01", "variety_no": "potato-1"},
             "values": {"soil": 23.3 + (i % 2 if varying_soil else 0), "x": float(i),
                        "y": 2 + i * 0.1 + (i % 2 * 0.3 if varying_soil else 0)}} for i in range(17)]
    return {"observations": {"columns": [{"code": c, "name": c, "unit": "1", "value_kind": "observed" if c == "y" else "estimated"}
                                         for c in ("soil", "x", "y")], "rows": rows, "source_sha256": ["a" * 64]}}


PARAMETERS = {"features": ["soil", "x"], "targets": ["y"], "training_end": "2026-11-16"}


def test_constants_retained_and_new_training_can_enable_them():
    """旧v2拒绝，新v3仅排除训练常量；新资料重新训练能启用土壤。"""
    data = inputs()
    original = deepcopy(data)
    with pytest.raises(ValueError, match="not identifiable"):
        legacy_train(data, PARAMETERS, algorithm="multivariate_linear")
    result = train(data, PARAMETERS)
    state = json.loads(json.dumps(result["trained_model"]))
    assert state["feature_selection"]["active_features"] == ["x"]
    assert state["feature_selection"]["constants"] == {"soil": 23.3}
    assert len(result["predictions"]["rows"]) == 4 and data == original
    changed = train(inputs(varying_soil=True), PARAMETERS)["trained_model"]
    assert changed["feature_selection"]["active_features"] == ["soil", "x"]
    assert state["feature_selection"]["active_features"] == ["x"]
    # 多地块模型用于同一地块时，预测批次恒定的土壤仍然参与计算。
    future = deepcopy(data["observations"])
    future["rows"] = future["rows"][-2:]
    for row in future["rows"]:
        row["object"]["field_ref"] = "C"
        row["values"]["soil"] = 24.3
    predicted = predict({"observations": future, "model": changed}, {})
    assert len(predicted["predictions"]["rows"]) == 2


def test_holdout_does_not_enable_features_and_prediction_rejects_unlearned_change():
    """验证集差异仅作为适用性证据，不参与筛选；独立预测阻止未学习的变化。"""
    data = inputs()
    data["observations"]["rows"][-1]["values"]["soil"] = 99.0
    state = train(data, PARAMETERS)["trained_model"]
    assert state["feature_selection"]["active_features"] == ["x"]
    assert state["validation_background_changes"]["soil"] == 1
    with pytest.raises(ValueError, match="background"):
        predict({"observations": data["observations"], "model": state}, {})


@pytest.mark.parametrize("case", ["all_constant", "collinear", "missing", "nan", "boolean"])
def test_invalid_training_is_not_disguised_as_background(case):
    """全常量、剩余共线、缺失和非法数值都不能通过自动筛除绕过。"""
    data = inputs()
    for row in data["observations"]["rows"]:
        if case == "all_constant":
            row["values"]["x"] = 1.0
        elif case == "collinear":
            row["values"]["soil"] = row["values"]["x"] * 2
    if case == "missing":
        data["observations"]["rows"][0]["values"].pop("soil")
    elif case in {"nan", "boolean"}:
        data["observations"]["rows"][0]["values"]["soil"] = float("nan") if case == "nan" else True
    with pytest.raises((ValueError, KeyError)):
        train(data, PARAMETERS)


@pytest.mark.parametrize("case", ["unit", "missing_background", "state_count", "state_duplicate", "state_nonfinite"])
def test_prediction_rejects_incompatible_input_and_state(case):
    """模型复用核验单位、固定背景完整性和封存状态，不根据预测批次重筛。"""
    data = inputs()
    state = train(data, PARAMETERS)["trained_model"]
    future = deepcopy(data["observations"])
    future["rows"] = future["rows"][-4:]
    if case == "unit":
        future["columns"][0]["unit"] = "percent"
    elif case == "missing_background":
        future["rows"][0]["values"].pop("soil")
    elif case == "state_count":
        state["feature_selection"]["training_rows"] += 1
    elif case == "state_duplicate":
        state["feature_selection"]["selected_features"].append("soil")
    else:
        state["feature_selection"]["constants"]["soil"] = float("nan")
    with pytest.raises(ValueError):
        predict({"model": state, "observations": future}, {})


def test_each_training_partition_learns_its_own_constants():
    """分别拟合不同训练成员，前折常量不会从后折或留出差异获知变化。"""
    from modarchitect.contracts.research.feature_selection import select_training_features

    rows = inputs()["observations"]["rows"]
    rows[-1]["values"]["soil"] = 24.3
    early = select_training_features(rows[:13], ["soil", "x"])
    later = select_training_features(rows[-4:], ["soil", "x"])
    assert early["active_features"] == ["x"]
    assert later["active_features"] == ["soil", "x"]


def test_current_templates_with_sample_linear_method_offer_exact_adaptive_revision():
    """逐当前模板对照准确摘要，不能遗漏番茄等来自独立扩展目录的模板。"""
    from modarchitect.study_templates import templates
    from modarchitect.persistence.study_template_method_store import bundled_template_methods

    scopes = bundled_template_methods()
    checked = []
    for row in templates():
        methods = scopes[(row["id"], row["sha256"])]
        if ("multivariate_linear_training", 2) in methods:
            assert ("multivariate_linear_training", 3) in methods, row["id"]
            checked.append(row["id"])
    assert "tomato-morphology-fresh-mass" in checked and "soil-weather-lai" in checked
