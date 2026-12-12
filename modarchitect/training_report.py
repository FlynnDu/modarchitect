# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 23:10
# @Author  : Codex
# @File    : training_report.py
"""从封存训练配置与成果提取只读摘要，不反序列化模型或重新训练。"""

from .catalog import component


def training_configuration(plan: dict, result: dict | None) -> list[dict]:
    """返回准确节点配置和可直接解释的线性系数，复杂状态不进入页面。"""
    pipeline = (result or {}).get("pipeline", {})
    diagnostics = (result or {}).get("training_diagnostics", {})
    records = []
    for entry in plan["composition"]["nodes"]:
        reference = entry["component"]
        definition = component(reference["code"], reference["revision"]).definition
        configurations = []
        for binding in entry["bindings"]:
            source = binding["source"]
            recipe = plan.get("input_recipes", {}).get(source["port"], {}) if source["node"] is None else {}
            if recipe.get("kind") == "configuration":
                values = recipe.get("value") or {}
                if pipeline.get("exploration") and "features" in values:
                    values = {**values, "features": pipeline["exploration"]["features"]}
                configurations.append({"port": binding["port"], "values": values,
                                       "runtime_fields": recipe.get("runtime_fields") or {}})
        diagnostic = diagnostics.get(entry["code"], {})
        state = pipeline.get("states", {}).get(entry["code"], {})
        state = state.get("base_model", state)
        coefficients = []
        if state.get("algorithm") == "multivariate_linear":
            features = state.get("feature_columns", [])
            for target, learned in zip(state.get("target_columns", []), state.get("states", []), strict=True):
                values = learned.get("coefficients", [])
                if len(values) == len(features) + 1:
                    coefficients.append({"target": target, "intercept": values[0],
                                         "terms": [{"feature": column, "coefficient": value}
                                                   for column, value in zip(features, values[1:], strict=True)]})
        records.append({"node": entry["code"], "component": reference, "name": definition.name,
                        **({"exploration": pipeline["exploration"]} if pipeline.get("exploration") else {}),
                        "configurations": configurations, "training_cutoff": diagnostic.get("training_cutoff"),
                        "learned_coefficients": coefficients})
    return records


def training_record(run: dict, model_id) -> dict:
    """运行列表只展示身份与评价证据，不传递完整pipeline或调度输入。"""
    diagnostics = (run.get("result_json") or {}).get("training_diagnostics", {})
    exploration = (run.get("result_json") or {}).get("pipeline", {}).get("exploration")
    return {**{key: run[key] for key in ("run_id", "dataset_snapshot_id", "status", "scheduler_id", "created_at", "updated_at")},
            **({"exploration": exploration} if exploration else {}),
            "model_id": model_id, "evaluation": [{"node": code, "metrics": entry.get("holdout_metrics", [])}
                                                     for code, entry in diagnostics.items()]}
