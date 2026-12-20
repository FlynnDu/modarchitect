# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 19:01
# @Author  : Codex
# @File    : component.py
"""将单因素曲线接入同一观测、采样身份、冻结状态与独立应用协议。"""

from hashlib import sha256
import json

from components.chain_tables import (
    apply_feature_matrix,
    business_date,
    code,
    fit_feature_matrix,
    number,
    parse_holdout_objects,
    read_table,
    split_train_eval,
)
from .numerics import evaluate, fit, validate_parameters


def _kind(row: dict) -> str:
    """没有样本标识的旧表仅代表地块种植季。"""
    return row["sample"]["kind"] if row.get("sample") else "field_season"


def _column(value: dict) -> dict:
    """冻结应用必需的列语义，不接受缺单位或空身份。"""
    if not isinstance(value, dict) or any(not isinstance(value.get(key), str) or not value[key].strip()
                                         for key in ("code", "name", "unit", "value_kind")):
        raise ValueError("Curve column metadata is incomplete")
    code(value["code"])
    return {key: value[key] for key in ("code", "name", "unit", "value_kind")}


def _validate_model(model: dict, algorithm: str) -> None:
    """保存状态必须与准确公式、参数版本和科学应用范围一致。"""
    fields = {"format", "algorithm", "x_column", "target_column", "parameters", "diagnostics", "training_end",
              "crop_code", "sampling_kind", "allow_extrapolation", "source_sha256"}
    optional = {"x_median", "split_unit", "holdout_objects"}
    if (not isinstance(model, dict) or not fields <= set(model) or (set(model) - fields - optional)
            or model["format"] != "sigmoid_curve_state_v1"
            or model["algorithm"] != algorithm or type(model["allow_extrapolation"]) is not bool
            or model["sampling_kind"] not in {"field_season", "point", "plant", "quadrat"}
            or not isinstance(model["crop_code"], str) or not model["crop_code"].strip()):
        raise ValueError("Curve state identity or application contract differs")
    if "x_median" in model:
        number(model["x_median"])
    if "split_unit" in model and model["split_unit"] != "field_season":
        raise ValueError("Unsupported curve split_unit")
    if "holdout_objects" in model:
        parse_holdout_objects(model["holdout_objects"])
    x, target = _column(model["x_column"]), _column(model["target_column"])
    if x["code"] == target["code"] or x["value_kind"] != "observed" or target["value_kind"] != "predicted":
        raise ValueError("Curve state column roles differ")
    business_date(model["training_end"])
    validate_parameters(model["parameters"], algorithm=algorithm)
    sources = model["source_sha256"]
    if not isinstance(sources, list) or not sources or any(not isinstance(item, str) or len(item) != 64
            or any(char not in "0123456789abcdef" for char in item) for item in sources):
        raise ValueError("Curve training source checksums differ")
    if not isinstance(model["diagnostics"], dict):
        raise ValueError("Curve fitting diagnostics are missing")


def _apply(model: dict, table: dict, rows: list[dict]) -> dict:
    """预测使用原参数，保留每条对象日身份并另报外推记录。"""
    x_column = model["x_column"]
    columns = {column["code"]: column for column in table["columns"]}
    current = columns.get(x_column["code"])
    if current is None or current["unit"] != x_column["unit"] or current["value_kind"] != x_column["value_kind"]:
        raise ValueError("Curve prediction driver is missing or its unit/value nature differs")
    cutoff = business_date(model["training_end"])
    check_cutoff = model.get("split_unit") != "field_season"
    if any(row["object"]["crop_code"] != model["crop_code"] or _kind(row) != model["sampling_kind"]
           or (check_cutoff and business_date(row["business_date"]) <= cutoff) for row in rows):
        raise ValueError("Curve prediction crop, sampling scale or time differs")
    fill = [model["x_median"]] if "x_median" in model else None
    values = apply_feature_matrix(rows, [x_column["code"]], fill)[:, 0].tolist() if rows else []
    applied = evaluate(model["parameters"], values, algorithm=model["algorithm"], allow_extrapolation=model["allow_extrapolation"]) if rows else {"values": [], "extrapolated": []}
    state_digest = sha256(json.dumps(model, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()
    sources = list(dict.fromkeys([*model["source_sha256"], *table["source_sha256"], state_digest]))
    records = [{"object": row["object"], "business_date": row["business_date"],
                **({"sample": row["sample"]} if row.get("sample") else {}), "extrapolated": outside}
               for row, outside in zip(rows, applied["extrapolated"], strict=True)]
    return {"predictions": {"columns": [model["target_column"]], "rows": [
        {**row, "values": {model["target_column"]["code"]: value}} for row, value in zip(rows, applied["values"], strict=True)],
        "source_sha256": sources}, "application_report": {"formula": model["algorithm"], "state_sha256": state_digest,
        "extrapolated_rows": sum(applied["extrapolated"]), "rows": records}}


def train(inputs: dict, parameters: dict, *, algorithm: str) -> dict:
    """冻结一个作物/采样尺度的单因素关系，只用训练集实测拟合（支持缺失驱动中位数填补与按季次切分）。"""
    required = {"features", "targets", "training_end"}
    optional = {"allow_extrapolation", "holdout_objects"}
    if set(inputs) != {"observations"} or not isinstance(parameters, dict) or not required <= parameters.keys() or parameters.keys() - required - optional:
        raise ValueError("Invalid curve training ports or parameters")
    for field in ("features", "targets"):
        if not isinstance(parameters[field], list) or len(parameters[field]) != 1:
            raise ValueError("Curve fitting requires exactly one driver and one target")
    x, target = code(parameters["features"][0]), code(parameters["targets"][0])
    policy = parameters.get("allow_extrapolation", False)
    if type(policy) is not bool:
        raise ValueError("Curve extrapolation policy must be boolean")
    table = inputs["observations"]
    columns, keyed = read_table(table, sample_aware=True)
    if x == target or not {x, target} <= columns.keys() or any(columns[item]["value_kind"] != "observed" for item in (x, target)):
        raise ValueError("Curve fitting requires distinct observed driver and target columns")
    if len(keyed) > 1000:
        raise ValueError("Curve dataset exceeds its 1000-row budget")
    kinds = {_kind(row) for row in keyed.values()}
    crops = {row["object"]["crop_code"] for row in keyed.values()}
    if len(kinds) != 1 or len(crops) != 1:
        raise ValueError("One curve dataset must use a single crop and sampling scale")
    cutoff = business_date(parameters["training_end"])
    holdout_objects = parameters.get("holdout_objects")
    history, future = split_train_eval(keyed, cutoff, holdout_objects=holdout_objects)
    x_mat, medians, has_missing = fit_feature_matrix(history, [x])
    fitted = fit(x_mat[:, 0].tolist(), [number(row["values"][target]) for row in history], algorithm=algorithm)
    future_missing = any(row["values"][x] is None for row in future)
    model = {"format": "sigmoid_curve_state_v1", "algorithm": algorithm, "x_column": _column(columns[x]),
             "target_column": {**_column(columns[target]), "value_kind": "predicted"}, **fitted,
             "training_end": cutoff.isoformat(), "crop_code": next(iter(crops)), "sampling_kind": next(iter(kinds)),
             "allow_extrapolation": policy, "source_sha256": table["source_sha256"]}
    if has_missing or future_missing:
        model["x_median"] = medians[0]
    if holdout_objects is not None:
        model["split_unit"] = "field_season"
        model["holdout_objects"] = holdout_objects
    _validate_model(model, algorithm)
    return {"trained_model": model, **_apply(model, table, future)}


def predict(inputs: dict, parameters: dict, *, algorithm: str) -> dict:
    """独立推理不接受拟合配置，也不读取目标标签。"""
    if parameters or set(inputs) != {"observations", "model"}:
        raise ValueError("Curve prediction ports or parameters differ")
    model, table = inputs["model"], inputs["observations"]
    _validate_model(model, algorithm)
    _, rows = read_table(table, sample_aware=True)
    return _apply(model, table, list(rows.values()))
