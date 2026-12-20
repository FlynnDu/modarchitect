# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:39
# @Author  : Codex
# @File    : training_diagnostics.py
"""独立训练诊断制品的冻结和评价，拟合与留出证据分别记录。"""

from copy import deepcopy

from ..catalog import catalog
from ..contracts.identifiers import identity_sha256
from ..execution_contracts import execution_capability
from .containers import Artifact
from .evaluation_ops import evaluate
from .profiles import profiles

REFERENCE = {"code": "research_training_diagnostics", "revision": 1}
KEY = "research_training_diagnostics@1"


def enable_training_diagnostics(payload: dict) -> None:
    """准确制品未登记时不入队一个无法产出拟合证据的首轮训练。"""
    registered = profiles()
    revision = 2 if any(node["component"] == {"code": "multivariate_linear_training", "revision": 3} for node in payload["plan"]["composition"]["nodes"]) else 1
    reference = {"code": REFERENCE["code"], "revision": revision}
    key = "%s@%s" % (REFERENCE["code"], revision)
    entry = catalog()[reference["code"], revision]
    if payload["kind"] != "train" or key not in registered or registered[key].get("outputs") != ["fitted_values"]:
        raise ValueError("Training diagnostic execution artifact is unavailable")
    supported = entry.definition.configuration["supported_training_components"]
    for node in payload["plan"]["composition"]["nodes"]:
        capability = execution_capability(node["component"])
        if capability and capability.state_output and "train" in capability.operations and node["component"] not in supported:
            raise ValueError("Exact training component has no diagnostic adapter")
    payload["profiles"][key] = registered[key]
    payload["training_diagnostics"] = {"component": reference, "contract_sha256": entry.contract_sha256}


def diagnose_node(payload: dict, runner, component: dict, inputs: dict, state: Artifact,
                  predictions: dict, cutoff: str, metrics: list[str] | None) -> tuple[dict, dict]:
    """实际容器求拟合值；评价沿同一节点表、成员和指标计算，不反推模型参数。"""
    reference = payload["training_diagnostics"]["component"]
    key = "%s@%s" % (reference["code"], reference["revision"])
    if reference["code"] != REFERENCE["code"] or reference["revision"] not in {1, 2}:
        raise ValueError("Unsupported training diagnostic identity")
    entry = catalog()[reference["code"], reference["revision"]]
    if payload["training_diagnostics"] != {"component": reference, "contract_sha256": entry.contract_sha256}:
        raise ValueError("Frozen training diagnostic contract differs")
    if "observations" not in inputs:
        raise ValueError("Training diagnostic observation port is unavailable")
    artifacts = {"observations": inputs["observations"], "model": state}
    result = runner.call(reference, payload["profiles"][key], {"training_component": component}, artifacts)
    if set(result) != {"fitted_values"}:
        raise ValueError("Training diagnostic output contract differs")
    fitted = result["fitted_values"].value
    observed = inputs["observations"].value
    holdout_objects = payload.get("holdout_objects")
    if holdout_objects is not None:
        holdout_set = {(obj["field_ref"], obj["crop_code"], obj["season_ref"]) for obj in holdout_objects}
        train_rows = [
            row for row in observed["rows"]
            if (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) not in holdout_set
        ]
    else:
        train_rows = [row for row in observed["rows"] if row["business_date"] <= cutoff]
    training = {**observed, "rows": train_rows}
    training_metrics = evaluate({"fitted_values": fitted}, training, {"fitted_values": None}, metrics)
    holdout_end = (payload["plan"]["evaluation"].get("numeric_gate") or {}).get("holdout_end")
    holdout_metrics = evaluate(
        predictions, observed, {key: cutoff for key in predictions}, metrics,
        holdout_end=holdout_end, holdout_objects=holdout_objects,
    )
    baselines = deepcopy(predictions)
    for table in baselines.values():
        if not isinstance(table, dict) or not isinstance(table.get("columns"), list) or not isinstance(table.get("rows"), list):
            continue
        codes = [column["code"] for column in table["columns"] if column.get("value_kind") == "predicted"]
        means = {code: sum(row["values"][code] for row in training["rows"]) / len(training["rows"]) for code in codes}
        for row in table["rows"]:
            row["values"] = means.copy()
    baseline_metrics = evaluate(
        baselines, observed, {key: cutoff for key in baselines}, metrics,
        holdout_end=holdout_end, holdout_objects=holdout_objects,
    )
    tables = [table for table in predictions.values() if isinstance(table, dict) and isinstance(table.get("rows"), list)
              and isinstance(table.get("columns"), list)]
    if len(tables) != 1:
        raise ValueError("Training diagnostics requires an unambiguous node prediction table")
    if holdout_objects is not None:
        held = {
            **tables[0],
            "rows": [
                row for row in tables[0]["rows"]
                if (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) in holdout_set
            ],
        }
    else:
        held = {**tables[0], "rows": [row for row in tables[0]["rows"] if row["business_date"] > cutoff
                                       and (holdout_end is None or row["business_date"] <= holdout_end)]}
    evidence = {"fitted_values": fitted, "training_metrics": training_metrics, "holdout_metrics": holdout_metrics,
                "holdout_values": held,
                "baseline": {"method": "training_target_mean", "metrics": baseline_metrics},
                "training_cutoff": cutoff, "overfitting_assessment": "requires_independent_validation",
                "interpretation": "对照训练拟合、留出误差和训练均值基线；单次日期留出不能单独证明或排除过拟合。"}
    if state.value.get("format") == "adaptive_linear_state_v1":
        evidence.update(feature_selection=state.value["feature_selection"], validation_background_changes=state.value["validation_background_changes"])
    receipt = {"component": reference, "contract_sha256": entry.contract_sha256, "image": payload["profiles"][key]["image"],
               "inputs": {key: value.digest for key, value in artifacts.items()},
               "outputs": {key: value.digest for key, value in result.items()}, "evidence_sha256": identity_sha256(evidence)}
    return evidence, receipt
