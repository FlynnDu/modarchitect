# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:24
# @Author  : Codex
# @File    : component.py
"""线性回归第三版：训练内筛除常量，保留全部来源和独立预测状态。"""

from copy import deepcopy
import math

from components.chain_tables import business_date, read_table, split_train_eval
from components.sample_learning.component import train as fit, predict as apply
from modarchitect.contracts.research.feature_selection import select_training_features, background_changes


def train(inputs: dict, parameters: dict) -> dict:
    """复用第二版样本回归数学实现，明确封存常量处理、防泄漏填补、季次切分和验证外推证据。"""
    table = inputs["observations"]
    columns, keyed = read_table(table, sample_aware=True)
    cutoff = business_date(parameters["training_end"])
    training, future = split_train_eval(keyed, cutoff, holdout_objects=parameters.get("holdout_objects"))
    selection = select_training_features(training, parameters["features"])
    if not selection["active_features"]:
        raise ValueError("All selected features are constant in training")
    result = fit(inputs, {**parameters, "features": selection["active_features"]}, algorithm="multivariate_linear")
    result["trained_model"] = {"format": "adaptive_linear_state_v1", "base_model": result["trained_model"],
                               "feature_selection": selection,
                               "selected_columns": [columns[code] for code in selection["selected_features"]],
                               "validation_background_changes": background_changes(future, selection)}
    return result


def predict(inputs: dict, parameters: dict) -> dict:
    """只使用原有效特征；固定背景改变时拒绝未经学习的条件迁移。"""
    bundle = inputs["model"]
    if parameters or bundle.get("format") != "adaptive_linear_state_v1":
        raise ValueError("Invalid adaptive linear state or prediction parameters")
    model, selection = bundle["base_model"], bundle["feature_selection"]
    columns, rows = read_table(inputs["observations"], sample_aware=True)
    selected = bundle["selected_columns"]
    if (selection.get("policy") != "training_constants_v1"
            or len(set(selection["selected_features"])) != len(selection["selected_features"])
            or not selection["active_features"]
            or selection["training_rows"] != model["training_rows"]
            or any(type(value) not in {int, float} or not math.isfinite(value) for value in selection["constants"].values())
            or selection["selected_features"] != [column["code"] for column in selected]
            or selection["active_features"] != [column["code"] for column in model["feature_columns"]]
            or set(selection["active_features"]) & set(selection["constants"])
            or set(selection["selected_features"]) != set(selection["active_features"]) | set(selection["constants"])
            or any(column != next(item for item in selected if item["code"] == column["code"]) for column in model["feature_columns"])
            or any(columns.get(column["code"], {}).get("unit") != column["unit"]
                   or columns[column["code"]]["value_kind"] != column["value_kind"] for column in selected)):
        raise ValueError("Frozen feature selection or input definition differs")
    if background_changes(list(rows.values()), selection):
        raise ValueError("Prediction background differs from constant training conditions; retrain with representative data")
    return apply({"observations": inputs["observations"], "model": deepcopy(model)}, {}, algorithm="multivariate_linear")
