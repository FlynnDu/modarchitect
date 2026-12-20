# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:20
# @Author  : Codex
# @File    : training_readiness.py
"""首轮自动训练的保守数据门槛，数量就绪不代替组件拟合与独立验证。"""

import numpy as np

from ..execution_contracts import execution_capability
from ..catalog import catalog
from ..contracts.research.feature_selection import select_training_features
from .executor import configuration
from .growth_projection import execution_inputs
from ..sampling_requirements import sampling_readiness

MINIMUM_HOLDOUT_ROWS = 2


def minimum_training_rows(code: str, features: list) -> int:
    """同一保守操作门槛供真实就绪检查与无资料诊断使用，不是统计功效承诺。"""
    return max(8, len(features) + 2) if code == "multivariate_linear_training" else 8


def training_thresholds(plan: dict) -> dict:
    """尚无可划分日期时从准确组件配置报告门槛，不伪造观测或截止日。"""
    minimums = []
    for node in plan["composition"]["nodes"]:
        capability = execution_capability(node["component"])
        if capability is None or "train" not in capability.operations or capability.state_output is None:
            continue
        recipes = [plan["input_recipes"][binding["source"]["port"]] for binding in node["bindings"]
                   if binding["source"].get("node") is None]
        recipe = next((value for value in recipes if value["kind"] == "configuration"), None)
        if recipe:
            minimums.append(minimum_training_rows(node["component"]["code"], recipe.get("value", {}).get("features", [])))
    return {"minimum_required_training_rows": max(minimums) if minimums else None,
            "minimum_required_dev_validation_rows": MINIMUM_HOLDOUT_ROWS if minimums else None}


def training_readiness(payload: dict) -> dict:
    """按实际划分和节点参数检查数量、留出成员及线性可辨识性。"""
    table, plan = payload["observations"], payload["plan"]
    sampling = payload.get("sampling_requirements") or sampling_readiness(plan, table,
        scientific_contexts=payload.get("scientific_contexts", ()), alignment_evidence=payload.get("observation_alignment"))
    plan, table = execution_inputs(payload, plan)
    results = []
    for node in plan["composition"]["nodes"]:
        capability = execution_capability(node["component"])
        if capability is None or "train" not in capability.operations or capability.state_output is None:
            continue
        recipes = [plan["input_recipes"][binding["source"]["port"]] for binding in node["bindings"]
                   if binding["source"].get("node") is None]
        recipe = next((row for row in recipes if row["kind"] == "configuration"), None)
        if recipe is None:
            results.append({"node": node["code"], "ready": False, "reason": "training_configuration_unavailable"})
            continue
        parameters = configuration(
            recipe, plan, table,
            training_cutoff=payload.get("training_cutoff"),
            holdout_objects=payload.get("holdout_objects"),
        )
        cutoff = parameters.get("training_end") or parameters.get("fit_through")
        if not cutoff:
            results.append({"node": node["code"], "ready": False, "reason": "training_cutoff_unavailable"})
            continue
        holdout_objects = payload.get("holdout_objects")
        if holdout_objects is not None:
            holdout_set = {(obj["field_ref"], obj["crop_code"], obj["season_ref"]) for obj in holdout_objects}
            history = [
                row for row in table["rows"]
                if (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) not in holdout_set
            ]
            holdout = [
                row for row in table["rows"]
                if (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) in holdout_set
            ]
        else:
            history = [row for row in table["rows"] if row["business_date"] <= cutoff]
            last = (plan["evaluation"].get("numeric_gate") or {}).get("holdout_end", "9999-12-31")
            holdout = [row for row in table["rows"] if cutoff < row["business_date"] <= last]
        features = parameters.get("features", [])
        code = node["component"]["code"]
        entry = catalog()[code, node["component"]["revision"]]
        selection = None
        selection_error = None
        if entry.definition.configuration.get("constant_features") == "training_constants_v1" and history:
            try:
                selection = select_training_features(history, features)
                features = selection["active_features"]
                if not features:
                    selection_error = "all_features_constant"
            except ValueError:
                selection_error = "invalid_feature_values"
        # 8 是首轮应用的保守操作门槛，不是统计功效或田间精度的承诺。
        minimum = minimum_training_rows(code, features)
        reason = None
        if len(history) < minimum or len(holdout) < MINIMUM_HOLDOUT_ROWS:
            reason = "insufficient_data"
        if history and features and all(set(features) <= row["values"].keys() for row in history):
            if any(all(row["values"][feature] is None for row in history) for feature in features):
                reason = "all_missing_feature"
        if reason is None and code == "multivariate_linear_training" and history and features and all(set(features) <= row["values"].keys() for row in history):
            imputed = []
            for feature in features:
                vals = [row["values"][feature] for row in history]
                finite = [float(v) for v in vals if v is not None]
                med = float(np.median(finite)) if finite else 0.0
                imputed.append([med if v is None else float(v) for v in vals])
            matrix = np.column_stack([np.ones(len(history)), *imputed])
            if len(history) >= minimum and np.linalg.matrix_rank(matrix) != len(features) + 1:
                reason = "unidentifiable_features"
        if code in {"gompertz_curve_training", "richards_curve_training"} and features:
            if not all(features[0] in row["values"] for row in history):
                reason = "upstream_driver_requires_execution"
            elif len({row["values"][features[0]] for row in history if row["values"][features[0]] is not None}) < 8:
                reason = "insufficient_distinct_driver_values"
        if selection_error:
            reason = selection_error
        results.append({"node": node["code"], "component": node["component"], "ready": reason is None,
                        **({"feature_selection": selection} if selection is not None else {}),
                        "reason": reason, "minimum_training_rows": minimum, "minimum_holdout_rows": MINIMUM_HOLDOUT_ROWS,
                        "training_rows": len(history), "holdout_rows": len(holdout), "training_cutoff": cutoff,
                        "training_dates": sorted({row["business_date"] for row in history}),
                        "holdout_dates": sorted({row["business_date"] for row in holdout})})
    ready = sampling["ready"] and bool(results) and all(row["ready"] for row in results)
    return {"status": "ready" if ready else "insufficient_data", "rows": len(table["rows"]), "nodes": results,
            "sampling_requirements": sampling,
            "message": "数据已达到首轮训练门槛，拟合资格仍由准确组件校验。" if ready else "数据不足或因素不可辨识，尚未开始训练。"}
