# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:24
# @Author  : Codex
# @File    : feature_selection.py
"""预检和独立组件共用的训练常量合同，不依赖API、数据库或估计器。"""

import math


def select_training_features(rows: list[dict], features: list[str]) -> dict:
    """只接收已划分训练成员；逐项核对完整有限值后识别准确常量。"""
    if not rows or not features or len(features) != len(set(features)):
        raise ValueError("Feature selection requires training rows and unique features")
    active, constants = [], {}
    for code in features:
        values = [row["values"].get(code) for row in rows]
        if any(type(value) not in {int, float} or not math.isfinite(value) for value in values):
            raise ValueError("Feature selection requires complete finite numeric inputs")
        if all(value == values[0] for value in values):
            constants[code] = values[0]
        else:
            active.append(code)
    return {"policy": "training_constants_v1", "selected_features": list(features),
            "active_features": active, "constants": constants,
            "reason": "constant_in_training", "training_rows": len(rows)}


def background_changes(rows: list[dict], selection: dict) -> dict[str, int]:
    """验证和预测只比较已封存背景，不重新决定特征。"""
    changes = {}
    for code, value in selection["constants"].items():
        values = [row["values"].get(code) for row in rows]
        if any(type(v) not in {int, float} or not math.isfinite(v) for v in values):
            raise ValueError("Background inputs must remain complete finite numeric values")
        count = sum(actual != value for actual in values)
        if count:
            changes[code] = count
    return changes
