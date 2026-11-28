# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 18:54
# @Author  : Codex
# @File    : test_sigmoid_curves.py
"""通过公开拟合与预测接口验收曲线参数、采样身份和冻结状态。"""

from datetime import date, timedelta
from copy import deepcopy
import math

import pytest


def observations(algorithm: str) -> dict:
    """构造有已知系数的工程样例，双采集点同日不合并。"""
    rows = []
    for day, x in enumerate([index / 20 for index in range(19)] + [1.0, 0.95, 0.2, 0.4, 0.6, 0.8, 0.9]):
        exponent = math.exp(-12 * (x - 0.43))
        y = 7 * (math.exp(-exponent) if algorithm == "gompertz" else (1 + 0.65 * exponent) ** (-1 / 0.65))
        for point in ("p1", "p2"):
            rows.append({"object": {"field_ref": "field1", "crop_code": "maize", "season_ref": "season1"},
                         "sample": {"kind": "point", "point_ref": point, "sample_ref": point, "variety_no": "m1"},
                         "business_date": (date(2026, 5, 1) + timedelta(days=day)).isoformat(),
                         "values": {"canopy_cover": x, "lai": y}})
    return {"columns": [{"code": "canopy_cover", "name": "冠层覆盖度", "unit": "fraction", "value_kind": "observed"},
                        {"code": "lai", "name": "叶面积指数", "unit": "m2_m2", "value_kind": "observed"}],
            "rows": rows, "source_sha256": ["a" * 64]}


def parameters() -> dict:
    """采用用户可见请求字段，截止前资料用于拟合。"""
    return {"features": ["canopy_cover"], "targets": ["lai"], "training_end": "2026-05-21", "allow_extrapolation": False}


def future(table: dict) -> dict:
    """应用只提交 X，不能借助未知实测标签完成预测。"""
    return {**table, "columns": table["columns"][:1], "rows": [
        {**row, "values": {"canopy_cover": row["values"]["canopy_cover"]}}
        for row in table["rows"] if row["business_date"] > "2026-05-21"]}


@pytest.mark.parametrize("algorithm", ["gompertz", "richards"])
def test_exact_curve_can_be_saved_and_applied_without_labels(algorithm):
    """两种真实函数均恢复参数，推理逐记录保留采集点并复用原状态。"""
    from components.sigmoid_curves.component import predict, train

    table = observations(algorithm)
    trained = train({"observations": table}, parameters(), algorithm=algorithm)
    model = trained["trained_model"]
    assert model["parameters"]["asymptote"] == pytest.approx(7, rel=1e-5)
    assert model["parameters"]["rate"] == pytest.approx(12, rel=1e-5)
    assert model["parameters"]["inflection"] == pytest.approx(0.43, abs=1e-5)
    if algorithm == "richards":
        assert model["parameters"]["shape"] == pytest.approx(0.65, rel=1e-4)
    applied = predict({"observations": future(table), "model": model}, {}, algorithm=algorithm)
    assert applied == {key: trained[key] for key in ("predictions", "application_report")}
    expected = [row for row in table["rows"] if row["business_date"] > "2026-05-21"]
    for row, truth in zip(applied["predictions"]["rows"], expected, strict=True):
        assert row["sample"] == truth["sample"]
        assert row["values"]["lai"] == pytest.approx(truth["values"]["lai"], abs=1e-6)
    assert applied["application_report"]["extrapolated_rows"] == 0


@pytest.mark.parametrize("defect", ["multiple_features", "multiple_targets", "predicted_label", "duplicate_sample", "mixed_crop", "mixed_scale", "missing_value", "boolean_value", "nonfinite", "negative_label", "constant_label", "insufficient_x"])
def test_invalid_scientific_inputs_cannot_produce_a_model(defect):
    """按实际关系反例拒绝不完整、混尺度和不具备拟合信息的输入。"""
    from components.sigmoid_curves.component import train

    table, config = observations("gompertz"), parameters()
    if defect.startswith("multiple_"):
        config[defect.removeprefix("multiple_")].append("other")
    elif defect == "predicted_label":
        table["columns"][1]["value_kind"] = "estimated"
    elif defect == "duplicate_sample":
        table["rows"].append(deepcopy(table["rows"][0]))
    elif defect == "mixed_crop":
        table["rows"][0]["object"]["crop_code"] = "potato"
    elif defect == "mixed_scale":
        table["rows"][0]["sample"]["kind"] = "plant"
    elif defect == "missing_value":
        table["rows"][0]["values"].pop("lai")
    elif defect in {"boolean_value", "nonfinite", "negative_label"}:
        table["rows"][0]["values"]["lai"] = {"boolean_value": True, "nonfinite": float("nan"), "negative_label": -1}[defect]
    else:
        for row in table["rows"]:
            row["values"]["lai" if defect == "constant_label" else "canopy_cover"] = 1.0
    with pytest.raises(ValueError):
        train({"observations": table}, config, algorithm="gompertz")


@pytest.mark.parametrize("algorithm", ["gompertz", "richards"])
def test_holdout_labels_do_not_change_fit_and_extrapolation_requires_frozen_permission(algorithm):
    """留出标签不参与拟合，默认域外拒绝，显式许可后逐条报告外推。"""
    from components.sigmoid_curves.component import predict, train

    table = observations(algorithm)
    original = train({"observations": table}, parameters(), algorithm=algorithm)
    changed = deepcopy(table)
    for row in changed["rows"]:
        if row["business_date"] > "2026-05-21":
            row["values"]["lai"] += 10000
    assert train({"observations": changed}, parameters(), algorithm=algorithm) == original
    later = future(table)
    later["rows"][0]["values"]["canopy_cover"] = 1.05
    with pytest.raises(ValueError, match="extrapolate"):
        predict({"observations": later, "model": original["trained_model"]}, {}, algorithm=algorithm)
    allowed = train({"observations": table}, {**parameters(), "allow_extrapolation": True}, algorithm=algorithm)
    applied = predict({"observations": later, "model": allowed["trained_model"]}, {}, algorithm=algorithm)
    assert applied["application_report"]["extrapolated_rows"] == 1
    assert applied["application_report"]["rows"][0]["extrapolated"] is True


@pytest.mark.parametrize("defect", ["unit", "value_nature", "crop", "scale", "past_date", "algorithm", "parameter", "extra_state", "policy", "source"])
def test_prediction_rejects_incompatible_data_or_tampered_state(defect):
    """独立应用不把任意 JSON 当成可执行或科学有效模型。"""
    from components.sigmoid_curves.component import predict, train

    table = observations("gompertz")
    model = train({"observations": table}, parameters(), algorithm="gompertz")["trained_model"]
    later = future(table)
    if defect == "unit":
        later["columns"][0]["unit"] = "percent"
    elif defect == "value_nature":
        later["columns"][0]["value_kind"] = "predicted"
    elif defect == "crop":
        later["rows"][0]["object"]["crop_code"] = "potato"
    elif defect == "scale":
        later["rows"][0]["sample"]["kind"] = "plant"
    elif defect == "past_date":
        later["rows"][0]["business_date"] = "2026-05-21"
    elif defect == "algorithm":
        model["algorithm"] = "richards"
    elif defect == "parameter":
        model["parameters"]["rate"] = -1
    elif defect == "extra_state":
        model["python_module"] = "untrusted"
    elif defect == "policy":
        model["allow_extrapolation"] = "true"
    else:
        model["source_sha256"] = ["not-a-digest"]
    with pytest.raises(ValueError):
        predict({"observations": later, "model": model}, {}, algorithm="gompertz")


@pytest.mark.parametrize("algorithm", ["gompertz", "richards"])
def test_noisy_curve_and_narrow_support_have_different_acceptance(algorithm):
    """噪声样例检查参数稳定性，狭窄阶段资料不能伪装可辨识完整曲线。"""
    from components.sigmoid_curves.component import train

    table = observations(algorithm)
    for index, row in enumerate(table["rows"]):
        row["values"]["lai"] *= 1 + 0.01 * math.sin(index)
    model = train({"observations": table}, parameters(), algorithm=algorithm)["trained_model"]
    assert model["parameters"]["asymptote"] == pytest.approx(7, rel=0.03)
    narrow = observations(algorithm)
    narrow["rows"] = [row for row in narrow["rows"] if row["values"]["canopy_cover"] <= 0.35]
    with pytest.raises(ValueError):
        train({"observations": narrow}, parameters(), algorithm=algorithm)
