# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 23:52
# @Author  : Codex
# @File    : component.py
"""按实际采样对象训练和独立预测，沿用已验收的数值算法与显式状态。"""

import json

import numpy as np

from components.chain_tables import (
    apply_feature_matrix,
    business_date,
    fit_feature_matrix,
    read_table,
    split_train_eval,
)
from components.multivariate_regression.component import numeric_values, selected_codes
from components.tabular_learning import estimators


def _kind(row: dict) -> str:
    """缺省对象只表示历史地块种植季，不能猜测采样点。"""
    return row["sample"]["kind"] if row.get("sample") else "field_season"


def _predict(model: dict, table: dict, rows: list[dict]) -> dict:
    """每条输出保留原采样身份，禁止跨训练尺度调用保存模型。"""
    columns = {column["code"]: column for column in table["columns"]}
    if any(columns.get(field["code"], {}).get("unit") != field["unit"] for field in model["feature_columns"]):
        raise ValueError("Prediction feature is missing or its unit differs")
    if any(_kind(row) not in model["sampling_kinds"] for row in rows):
        raise ValueError("Prediction sampling scale differs from the trained model")
    features = [field["code"] for field in model["feature_columns"]]
    x = apply_feature_matrix(rows, features, model.get("feature_medians"))
    values = [{} for _ in rows]
    if rows:
        for field, state in zip(model["target_columns"], model["states"], strict=True):
            if model["algorithm"] == "multivariate_linear":
                estimates = np.column_stack((np.ones(len(x)), x)) @ np.asarray(state["coefficients"], dtype=float)
            else:
                estimates = estimators.predict(model["algorithm"], state, x)
            if estimates.shape != (len(rows),) or not np.isfinite(estimates).all():
                raise ValueError("Predictions must be finite and match actual sampling rows")
            for record, value in zip(values, estimates.tolist(), strict=True):
                record[field["code"]] = value
    return {"columns": model["target_columns"], "rows": [{**row, "values": value}
            for row, value in zip(rows, values, strict=True)], "source_sha256": table["source_sha256"]}


def train(inputs: dict, parameters: dict, *, algorithm: str) -> dict:
    """按日期截点或独立地块季次留出，仅在训练集拟合中位数填补与估计器，按准确模型字段保存状态。"""
    required = {"features", "targets", "training_end"}
    optional = {"holdout_objects"} if algorithm == "multivariate_linear" else {"seed", "holdout_objects"}
    if not required <= parameters.keys() or parameters.keys() - required - optional:
        raise ValueError("Invalid sampling regression parameters")
    features, targets = selected_codes(parameters["features"]), selected_codes(parameters["targets"])
    seed = parameters.get("seed", 17)
    if type(seed) is not int or not 0 <= seed <= 2147483647:
        raise ValueError("Invalid random seed")
    table = inputs["observations"]
    columns, keyed = read_table(table, sample_aware=True)
    if (set(features) & set(targets) or not set(features + targets) <= columns.keys()
            or any(columns[code]["value_kind"] != "observed" for code in targets)):
        raise ValueError("Training requires distinct factors and observed targets")
    cutoff = business_date(parameters["training_end"])
    holdout_objects = parameters.get("holdout_objects")
    training, future = split_train_eval(keyed, cutoff, holdout_objects=holdout_objects)
    limit = 1000 if algorithm == "gaussian_process" else 10000
    if not 8 <= len(training) <= limit or len(keyed) * len(features) > 500000:
        raise ValueError("Sampling regression exceeds its resource budget or has fewer than eight training rows")
    kinds = sorted({_kind(row) for row in training})
    if len(kinds) != 1 or any(_kind(row) not in kinds for row in future):
        raise ValueError("One regression dataset must use a consistent target sampling scale")
    x, medians, has_missing = fit_feature_matrix(training, features)
    y = np.asarray([numeric_values(row, targets) for row in training], dtype=float)
    states = []
    for index in range(len(targets)):
        if algorithm == "multivariate_linear":
            matrix = np.column_stack((np.ones(len(x)), x))
            coefficients, _, rank, _ = np.linalg.lstsq(matrix, y[:, index], rcond=None)
            if rank != matrix.shape[1] or not np.isfinite(coefficients).all():
                raise ValueError("Training predictors are not identifiable")
            states.append({"coefficients": coefficients.tolist()})
        else:
            states.append(estimators.fit(algorithm, x, y[:, index], seed))
    future_missing = any(row["values"][code] is None for row in future for code in features)
    model = {"format": "sampling_regression_state_v1", "algorithm": algorithm,
             "feature_columns": [columns[field] for field in features],
             "target_columns": [{**columns[field], "value_kind": "predicted"} for field in targets],
             "training_end": cutoff.isoformat(), "training_rows": len(training), "sampling_kinds": kinds,
             "training_objects": sorted({json.dumps({"object": row["object"], "sample": row.get("sample")},
                                                   sort_keys=True, separators=(",", ":")) for row in training}),
             "source_sha256": table["source_sha256"], "states": states}
    if has_missing or future_missing:
        model["feature_medians"] = medians
    if holdout_objects is not None:
        model["split_unit"] = "field_season"
        model["holdout_objects"] = holdout_objects
    if len(json.dumps(model, allow_nan=False, separators=(",", ":")).encode()) > 3_800_000:
        raise ValueError("Trained model exceeds the reusable state byte budget")
    return {"trained_model": model, "predictions": _predict(model, table, future)}


def predict(inputs: dict, parameters: dict, *, algorithm: str) -> dict:
    """只解析准确数值状态；预测不读取目标标签，也不重新训练。"""
    model = inputs["model"]
    if parameters or model.get("format") != "sampling_regression_state_v1" or model["algorithm"] != algorithm:
        raise ValueError("Sampling model format, algorithm or prediction parameters differ")
    table = inputs["observations"]
    _, rows = read_table(table, sample_aware=True)
    return {"predictions": _predict(model, table, list(rows.values()))}
