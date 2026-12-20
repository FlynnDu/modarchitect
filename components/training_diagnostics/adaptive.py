# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:28
# @Author  : Codex
# @File    : adaptive.py
"""诊断第二版扩展新线性状态，旧组件仍委托准确第一版求值器。"""

from hashlib import sha256
import json

from components.adaptive_regression.component import predict
from components.chain_tables import parse_holdout_objects
from .component import diagnose as legacy_diagnose


def diagnose(inputs: dict, parameters: dict) -> dict:
    """新模型只求训练成员拟合值，不拟合筛选规则或改变日期。"""
    reference = parameters.get("training_component")
    if reference != {"code": "multivariate_linear_training", "revision": 3}:
        return legacy_diagnose(inputs, parameters)
    if set(parameters) != {"training_component"} or set(inputs) != {"observations", "model"}:
        raise ValueError("Diagnostics requires exact observations, model and component")
    model, table = inputs["model"], inputs["observations"]
    base = model["base_model"]
    if base["source_sha256"] != table["source_sha256"]:
        raise ValueError("Diagnostic source differs from the frozen training input")
    if base.get("split_unit") == "field_season" and base.get("holdout_objects"):
        holdout = parse_holdout_objects(base["holdout_objects"])
        train_rows = [
            row for row in table["rows"]
            if (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) not in holdout
        ]
    else:
        train_rows = [row for row in table["rows"] if row["business_date"] <= base["training_end"]]
    training = {**table, "rows": train_rows}
    result = predict({"model": model, "observations": training}, {})["predictions"]
    digest = sha256(json.dumps(model, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()
    result["source_sha256"] = list(dict.fromkeys([*result["source_sha256"], digest]))
    return {"fitted_values": result}
