# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:34
# @Author  : Codex
# @File    : component.py
"""表格方法共用的冻结、标准化、训练和独立预测生命周期。"""

from hashlib import sha256
from importlib.metadata import version
import json

import numpy as np

from components.chain_tables import business_date, read_table
from components.multivariate_regression.component import numeric_values, selected_codes
from . import estimators
from .specs import SEEDED, SPECS, row_limit


def _kind(row: dict) -> str:
    """缺省只代表历史地块种植季，不生成虚构采集点。"""
    return row["sample"]["kind"] if row.get("sample") else "field_season"


def _bounded(value: dict) -> bytes:
    """同一 JSON 预算同时约束训练输出和独立应用的外部状态。"""
    content = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    if len(content) > 3_800_000:
        raise ValueError("Reusable model exceeds its byte budget")
    return content


def _validate(model: dict, algorithm: str) -> None:
    """模型不能改变算法、列、作物尺度、时间和预处理维度。"""
    _bounded(model)
    keys = {"format", "algorithm", "feature_columns", "target_columns", "training_end", "training_rows",
            "crop_code", "sampling_kind", "feature_mean", "feature_scale", "target_mean", "target_scale",
            "states", "source_sha256", "seed", "settings", "engine_versions"}
    if (set(model) != keys or model["format"] != "extended_tabular_state_v1" or model["algorithm"] != algorithm
            or model["settings"] != SPECS[algorithm][2] or type(model["seed"]) is not int
            or not 0 <= model["seed"] <= 2147483647 or type(model["training_rows"]) is not int
            or not 8 <= model["training_rows"] <= row_limit(algorithm)
            or model["sampling_kind"] not in {"field_season", "point", "plant", "quadrat"}
            or not isinstance(model["crop_code"], str) or not model["crop_code"].strip()):
        raise ValueError("Model identity or fixed contract differs")
    features, targets = model["feature_columns"], model["target_columns"]
    for columns in (features, targets):
        selected_codes([column["code"] for column in columns])
        if any(set(c) != {"code", "name", "unit", "value_kind"}
               or any(not isinstance(v, str) or not v.strip() for v in c.values()) for c in columns):
            raise ValueError("Invalid model column metadata")
    if (not 1 <= len(features) <= 64 or not 1 <= len(targets) <= 8
            or {c["code"] for c in features} & {c["code"] for c in targets}
            or any(c["value_kind"] != "predicted" for c in targets) or len(model["states"]) != len(targets)):
        raise ValueError("Invalid model column roles or dimensions")
    business_date(model["training_end"])
    sources = model["source_sha256"]
    if not isinstance(sources, list) or not sources or len(set(sources)) != len(sources) or any(
        not isinstance(s, str) or len(s) != 64 or any(c not in "0123456789abcdef" for c in s) for s in sources
    ):
        raise ValueError("Invalid frozen source identities")
    for stem, size in (("feature", len(features)), ("target", len(targets))):
        estimators._array(model[stem + "_mean"], (size,))
        if np.any(estimators._array(model[stem + "_scale"], (size,)) <= 0):
            raise ValueError("Model scaling must be positive")


def _apply(model: dict, table: dict, rows: list[dict]) -> dict:
    """只读冻结数值状态，完整保留对象、采样身份和来源。"""
    columns = {c["code"]: c for c in table["columns"]}
    if any(columns.get(c["code"], {}).get("unit") != c["unit"]
           or columns[c["code"]]["value_kind"] != c["value_kind"] for c in model["feature_columns"]):
        raise ValueError("Prediction feature unit or value nature differs")
    cutoff = business_date(model["training_end"])
    if any(row["object"]["crop_code"] != model["crop_code"] or _kind(row) != model["sampling_kind"]
           or business_date(row["business_date"]) <= cutoff for row in rows):
        raise ValueError("Prediction crop, sampling scale or cutoff differs")
    features = [c["code"] for c in model["feature_columns"]]
    if len(rows) > 10000 or len(rows) * len(features) > 500000:
        raise ValueError("Prediction exceeds its resource budget")
    values = [{} for _ in rows]
    if rows:
        x = (np.asarray([numeric_values(row, features) for row in rows]) - model["feature_mean"]) / model["feature_scale"]
        for index, (target, state) in enumerate(zip(model["target_columns"], model["states"], strict=True)):
            result = estimators.predict(model["algorithm"], state, x) * model["target_scale"][index] + model["target_mean"][index]
            if result.shape != (len(rows),) or not np.isfinite(result).all():
                raise ValueError("Prediction output is not finite or has a wrong shape")
            for output, value in zip(values, result.tolist(), strict=True):
                output[target["code"]] = value
    sources = list(dict.fromkeys([*model["source_sha256"], *table["source_sha256"], sha256(_bounded(model)).hexdigest()]))
    return {"columns": model["target_columns"], "rows": [{**r, "values": v} for r, v in zip(rows, values, strict=True)],
            "source_sha256": sources}


def train(inputs: dict, parameters: dict, *, algorithm: str) -> dict:
    """只在训练成员拟合预处理和估计器，多目标逐一保存准确数值状态。"""
    required = {"features", "targets", "training_end"}
    if (algorithm not in SPECS or set(inputs) != {"observations"} or not required <= parameters.keys()
            or parameters.keys() - required - ({"seed"} if algorithm in SEEDED else set())):
        raise ValueError("Invalid tabular algorithm, ports or parameters")
    features, targets = selected_codes(parameters["features"]), selected_codes(parameters["targets"])
    seed = parameters.get("seed", 17)
    if type(seed) is not int or not 0 <= seed <= 2147483647 or not 1 <= len(features) <= 64 or not 1 <= len(targets) <= 8:
        raise ValueError("Invalid seed or feature/target budget")
    table = inputs["observations"]
    columns, keyed = read_table(table, sample_aware=True)
    if (set(features) & set(targets) or not set(features + targets) <= columns.keys()
            or any(columns[c]["value_kind"] != "observed" for c in targets)):
        raise ValueError("Training requires distinct factors and observed targets")
    if len(keyed) > 10000 or len(keyed) * len(features) > 500000:
        raise ValueError("Dataset exceeds its resource budget")
    kinds, crops = {_kind(row) for row in keyed.values()}, {row["object"]["crop_code"] for row in keyed.values()}
    if len(kinds) != 1 or len(crops) != 1:
        raise ValueError("One model requires a consistent crop and target sampling scale")
    cutoff = business_date(parameters["training_end"])
    training = [row for key, row in sorted(keyed.items()) if key[3] <= cutoff]
    future = [row for key, row in sorted(keyed.items()) if key[3] > cutoff]
    if not 8 <= len(training) <= row_limit(algorithm):
        raise ValueError("Training row count is outside the algorithm budget")
    x = np.asarray([numeric_values(row, features) for row in training])
    y = np.asarray([numeric_values(row, targets) for row in training])
    mean, scale, center, spread = x.mean(axis=0), x.std(axis=0), y.mean(axis=0), y.std(axis=0)
    scale[scale == 0], spread[spread == 0] = 1.0, 1.0
    z = (x - mean) / scale
    model = {"format": "extended_tabular_state_v1", "algorithm": algorithm,
             "feature_columns": [{k: columns[c][k] for k in ("code", "name", "unit", "value_kind")} for c in features],
             "target_columns": [{**{k: columns[c][k] for k in ("code", "name", "unit")}, "value_kind": "predicted"} for c in targets],
             "training_end": cutoff.isoformat(), "training_rows": len(training), "crop_code": next(iter(crops)),
             "sampling_kind": next(iter(kinds)), "feature_mean": mean.tolist(), "feature_scale": scale.tolist(),
             "target_mean": center.tolist(), "target_scale": spread.tolist(), "seed": seed,
             "settings": SPECS[algorithm][2], "source_sha256": table["source_sha256"],
             "engine_versions": {name: version(name) for name in ("numpy", "scipy", "scikit-learn")},
             "states": [estimators.fit(algorithm, z, (y[:, i] - center[i]) / spread[i], seed) for i in range(len(targets))]}
    if algorithm in {"catboost", "lightgbm"}:
        model["engine_versions"][algorithm] = version(algorithm)
    _validate(model, algorithm)
    return {"trained_model": model, "predictions": _apply(model, table, future)}


def predict(inputs: dict, parameters: dict, *, algorithm: str) -> dict:
    """独立应用只消费准确冻结状态和因素，拒绝额外拟合参数。"""
    if algorithm not in SPECS or parameters or set(inputs) != {"observations", "model"}:
        raise ValueError("Invalid prediction algorithm, ports or parameters")
    model = inputs["model"]
    _validate(model, algorithm)
    _, rows = read_table(inputs["observations"], sample_aware=True)
    return {"predictions": _apply(model, inputs["observations"], list(rows.values()))}
