# -*- coding: utf-8 -*-
# @Time    : 2026/12/12 22:42
# @Author  : Codex
# @File    : growth_projection.py
"""在原始观测合同验收后，为准确回归制品投影输入；计划和原日值表保持不变。"""

from ..contracts.identifiers import identity_sha256
from ..contracts.research.feature_selection import select_training_features
from ..potato_growth import FEATURES, PROFILE, TARGETS, checked_growth_plan, growth_columns
from .contracts import ObservationTable
from .evaluation_ops import table_key


def model_projection(exploration: dict) -> dict:
    """将估计器使用的因素及其来源证据身份与候选模型一起封存。"""
    return {"profile": PROFILE, "features": list(FEATURES), "training_projection_sha256": identity_sha256(exploration)}


def validate_projection(plan: dict, original: dict, exploration: dict) -> dict:
    """来源已按实施核验，执行边界再核对派生表与原表逐样方日期、土样和双目标。"""
    if not isinstance(exploration, dict) or exploration.get("profile") != PROFILE or not exploration.get("source_snapshot_ids"):
        raise ValueError("探索性输入缺少准确的配对规则或气象窗口来源。")
    checked_growth_plan(plan)
    table = exploration.get("table")
    sealed = ObservationTable.model_validate(table).sealed()
    if sealed != table:
        raise ValueError("派生观测表与封存摘要不一致。")
    keep = [*FEATURES[3:], *TARGETS]
    columns = {c["code"]: c for c in original["columns"]}
    if (not set(keep) <= columns.keys()
            or table["columns"] != growth_columns() + [columns[code] for code in keep]):
        raise ValueError("派生观测表的因素、目标或单位不一致。")
    by_sample = {table_key(row): row["values"] for row in original["rows"]}
    if len(table["rows"]) != len(by_sample):
        raise ValueError("派生观测表与原样方记录数量不同。")
    for row in table["rows"]:
        source = by_sample.get(table_key(row))
        if not source or any(row["values"][code] != source[code] for code in keep):
            raise ValueError("派生观测表的采收样本、土样或目标值与原记录不符。")
    return table


def execution_inputs(payload: dict, plan: dict) -> tuple[dict, dict | None]:
    """就绪、Worker 与回执复核共用临时端口配方，独立评分时不把实测目标交给模型。"""
    exploration = payload.get("exploration")
    frozen = (payload.get("pipeline") or {}).get("exploration")
    if exploration is None and frozen is None:
        return plan, payload.get("observations")
    prediction = payload["kind"] == "predict"
    if payload.get("data_kind") != "user_supplied" or payload["kind"] not in ("train", "predict"):
        raise ValueError("探索性输入仅用于已验收研究的训练和冻结分区验证。")
    table = validate_projection(plan, payload["observations"], exploration)
    if prediction:
        declaration = payload.get("independent_validation") or {}
        if (not frozen or frozen.get("profile") != PROFILE or frozen.get("features") != list(FEATURES)
                or not frozen.get("training_projection_sha256")
                or declaration.get("training_projection_sha256") != frozen["training_projection_sha256"]
                or declaration.get("projection_sha256") != identity_sha256(exploration)
                or declaration.get("model_sha256") != identity_sha256(payload["pipeline"])
                or declaration.get("model_id") != payload.get("model_id")
                or payload.get("request_sha256") != identity_sha256(declaration)
                or not declaration.get("partition_sha256")):
            raise ValueError("探索模型仅接受同轮冻结的独立地块验证。")
    recipes = {}
    for port, recipe in plan["input_recipes"].items():
        if recipe["kind"] == "observations":
            recipes[port] = {**recipe, "variable_codes": list(FEATURES) if prediction else [*FEATURES, *TARGETS]}
        else:
            recipes[port] = {**recipe, "value": {**recipe["value"], "features": list(FEATURES)}}
    return {**plan, "input_recipes": recipes}, table


def validate_growth_state(result: dict, table: dict, cutoff: str) -> None:
    """登记候选模型前核对制品实际采用的派生列、训练成员与标签，不重新拟合。"""
    model = result["pipeline"]["states"]["regression"]
    base = model["base_model"]
    columns = {column["code"]: column for column in table["columns"]}
    training = [row for row in table["rows"] if row["business_date"] <= cutoff]
    selected = select_training_features(training, FEATURES)
    if (model["format"] != "adaptive_linear_state_v1" or model != result["outputs"]["trained_model"]
            or model["feature_selection"] != selected or model["selected_columns"] != [columns[c] for c in FEATURES]
            or base["training_end"] != cutoff or base["training_rows"] != len(training)
            or base["source_sha256"] != table["source_sha256"]
            or base["feature_columns"] != [columns[c] for c in selected["active_features"]]
            or base["target_columns"] != [{**columns[c], "value_kind": "predicted"} for c in TARGETS]):
        raise ValueError("探索模型的训练依据、输入列或目标与原派生表不一致。")
