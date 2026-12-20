# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:24
# @Author  : Codex
# @File    : feature_selection.py
"""预检和独立组件共用的训练常量合同，不依赖API、数据库或估计器。"""

import math


def select_training_features(rows: list[dict], features: list[str]) -> dict:
    """只接收已划分训练成员；逐项核对有限值（忽略特征缺失 None，但拒绝整列全缺或非法类型）后识别准确常量。"""
    if not rows or not features or len(features) != len(set(features)):
        raise ValueError("Feature selection requires training rows and unique features")
    active, constants = [], {}
    for code in features:
        if any(code not in row["values"] for row in rows):
            raise ValueError("Feature selection requires complete feature keys")
        raw_values = [row["values"][code] for row in rows]
        if any(value is not None and (type(value) not in {int, float} or not math.isfinite(value)) for value in raw_values):
            raise ValueError("Feature selection requires complete finite numeric inputs")
        finite = [value for value in raw_values if value is not None]
        if not finite:
            raise ValueError("Feature selection requires at least one finite observation per feature")
        if all(value == finite[0] for value in finite):
            constants[code] = finite[0]
        else:
            active.append(code)
    return {"policy": "training_constants_v1", "selected_features": list(features),
            "active_features": active, "constants": constants,
            "reason": "constant_in_training", "training_rows": len(rows)}


def background_changes(rows: list[dict], selection: dict) -> dict[str, int]:
    """验证和预测只比较已封存背景，不重新决定特征；缺失 None 将按训练常量填补不视为背景漂移。"""
    changes = {}
    for code, value in selection["constants"].items():
        if any(code not in row["values"] for row in rows):
            raise ValueError("Background inputs must retain all constant feature keys")
        raw_values = [row["values"][code] for row in rows]
        if any(v is not None and (type(v) not in {int, float} or not math.isfinite(v)) for v in raw_values):
            raise ValueError("Background inputs must remain complete finite numeric values")
        count = sum(actual is not None and actual != value for actual in raw_values)
        if count:
            changes[code] = count
    return changes
