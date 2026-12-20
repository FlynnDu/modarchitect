# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:37
# @Author  : Codex
# @File    : component.py
"""只读冻结模型计算训练拟合值，不重拟合、不修改业务日期。"""

from hashlib import sha256
import json

import numpy as np

from components.chain_tables import apply_feature_matrix, business_date, parse_holdout_objects, read_table
from components.extended_tabular import estimators
from components.extended_tabular.component import _validate as validate_extended
from components.extended_tabular.specs import SPECS
from components.research_runtime.linear import predict as linear_predict
from components.sample_learning.component import _predict as sample_predict
from components.sigmoid_curves.component import _validate_model as validate_curve
from components.sigmoid_curves.numerics import evaluate as evaluate_curve
from components.tabular_learning.component import _estimates as tabular_predict


def _training_rows(table: dict, model: dict, cutoff: str) -> list[dict]:
    """按日期截点或冻结的 field_season 留出集合准确取回训练成员。"""
    if model.get("split_unit") == "field_season" and model.get("holdout_objects"):
        holdout = parse_holdout_objects(model["holdout_objects"])
        return [
            row for row in table["rows"]
            if (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) not in holdout
        ]
    return [row for row in table["rows"] if row["business_date"] <= cutoff]


def diagnose(inputs: dict, parameters: dict) -> dict:
    """按准确状态格式复用数值求值器，输出仅包含原输入的训练成员。"""
    if set(inputs) != {"observations", "model"} or set(parameters) != {"training_component"}:
        raise ValueError("Diagnostics requires exact observations, model and component")
    reference = parameters["training_component"]
    if not isinstance(reference, dict) or set(reference) != {"code", "revision"}:
        raise ValueError("Invalid training component identity")
    code, revision = reference["code"], reference["revision"]
    model, table = inputs["model"], inputs["observations"]
    read_table(table, sample_aware=True)
    format_code = model.get("format")
    cutoff = model.get("training_end") or model.get("fit_through") or model.get("state", {}).get("training_end")
    business_date(cutoff)
    sources = model.get("source_sha256", model.get("state", {}).get("source_sha256"))
    if sources != table["source_sha256"]:
        raise ValueError("Diagnostic input differs from the frozen training input")
    rows = _training_rows(table, model, cutoff)
    if not rows:
        raise ValueError("Diagnostics has no training members")
    training = {**table, "rows": rows}
    algorithm = code.removesuffix("_training") if isinstance(code, str) else ""
    if revision == 2 and algorithm in {"multivariate_linear", "random_forest", "xgboost", "gaussian_process"} and format_code == "sampling_regression_state_v1":
        if model["algorithm"] != algorithm:
            raise ValueError("Diagnostic algorithm and state differ")
        result = sample_predict(model, training, rows)
    elif revision == 1 and algorithm in {"random_forest", "xgboost", "gaussian_process"} and format_code == "tabular_regression_state_v1":
        if model["algorithm"] != algorithm:
            raise ValueError("Diagnostic algorithm and state differ")
        result = tabular_predict(algorithm, model, training, rows)
    elif code == "multivariate_linear_training" and revision == 1 and format_code == "linear_state_v1":
        result = linear_predict({"model": model, "observations": training}, {})["predictions"]
    elif algorithm in SPECS and revision == 1 and format_code == "extended_tabular_state_v1":
        validate_extended(model, algorithm)
        features = [column["code"] for column in model["feature_columns"]]
        fill = model.get("feature_medians", model["feature_mean"])
        z = (apply_feature_matrix(rows, features, fill) - model["feature_mean"]) / model["feature_scale"]
        values = [{} for _ in rows]
        for index, (target, state) in enumerate(zip(model["target_columns"], model["states"], strict=True)):
            fitted = estimators.predict(algorithm, state, z) * model["target_scale"][index] + model["target_mean"][index]
            if fitted.shape != (len(rows),) or not np.isfinite(fitted).all():
                raise ValueError("Fitted values are not finite or have a wrong shape")
            for value, number in zip(values, fitted.tolist(), strict=True):
                value[target["code"]] = number
        result = {"columns": model["target_columns"], "rows": [{**row, "values": value} for row, value in zip(rows, values, strict=True)], "source_sha256": sources}
    elif code in {"gompertz_curve_training", "richards_curve_training"} and revision == 1 and format_code == "sigmoid_curve_state_v1":
        algorithm = code.removesuffix("_curve_training")
        validate_curve(model, algorithm)
        target = model["target_column"]
        fill = [model["x_median"]] if "x_median" in model else None
        x_vals = apply_feature_matrix(rows, [model["x_column"]["code"]], fill)[:, 0].tolist()
        values = evaluate_curve(model["parameters"], x_vals,
                                algorithm=algorithm, allow_extrapolation=False)["values"]
        result = {"columns": [target], "rows": [{**row, "values": {target["code"]: value}} for row, value in zip(rows, values, strict=True)], "source_sha256": sources}
    elif code == "historical_logistic_training" and revision == 1 and format_code == "logistic_state_v1":
        from mlgrowth_logistic_growth.core import evaluate_curve as logistic_values

        states = {tuple(item["object"]): item["parameters"] for item in model["states"]}
        target, x = model["target_column"], model["x_column"]["code"]
        records = []
        for row in rows:
            obj = row["object"]
            value = logistic_values(states[obj["field_ref"], obj["crop_code"], obj["season_ref"]], [row["values"][x]], allow_extrapolation=False)["values"][0]
            records.append({**row, "values": {target["code"]: value}})
        result = {"columns": [{**target, "value_kind": "predicted"}], "rows": records, "source_sha256": sources}
    else:
        raise ValueError("Exact model state has no registered diagnostic adapter")
    digest = sha256(json.dumps(model, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()
    result["source_sha256"] = list(dict.fromkeys([*result["source_sha256"], digest]))
    return {"fitted_values": result}
