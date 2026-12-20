# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:05
# @Author  : Codex
# @File    : evaluation_ops.py
"""执行期输入投影、运行槽位绑定及预测留出评价纯函数。"""

from datetime import date, timedelta

from ..contracts.identifiers import identity_sha256
from ..contracts.research.evaluation import PREDICTION_METRICS
from ..contracts.research.plans import TRAINING_CUTOFF
from .containers import Artifact
from .contracts import Column, ObservationTable


def observation_input(table: dict, variables: list[str]) -> Artifact:
    """按配方投影实际存在的列，独立推理允许输入中没有目标列。"""
    columns = [column for column in table["columns"] if column["code"] in variables]
    codes = {column["code"] for column in columns}
    return Artifact.encode(
        {
            **table,
            "columns": columns,
            "rows": [
                {
                    **row,
                    "values": {
                        key: value
                        for key, value in row["values"].items()
                        if key in codes
                    },
                }
                for row in table["rows"]
            ],
        }
    )


def configuration(recipe: dict, plan: dict, table: dict, context: dict | None = None,
                  training_cutoff: str | None = None, holdout_objects: list[dict] | None = None) -> dict:
    """把显式运行槽位绑定到当次封存业务日及对象；按季次切分时传递冻结留出对象集。"""
    result = dict(recipe["value"])
    if not recipe.get("runtime_fields"):
        return result
    cutoff = (context or {}).get("as_of") or max(row["business_date"] for row in table["rows"])
    if any(row["business_date"] > cutoff for row in table["rows"]):
        raise ValueError("Research data follows the sealed execution cutoff")
    gate = plan["evaluation"].get("numeric_gate")
    fit_cutoff = (
        (date.fromisoformat(gate["holdout_start"]) - timedelta(days=1)).isoformat()
        if gate
        else cutoff
    )
    slots = {
        "cutoff_date": cutoff,
        "fit_cutoff_date": fit_cutoff,
        "cutoff_timestamp": cutoff + "T23:59:59+08:00",
        "object": table["rows"][0]["object"],
        "season_start": (context or {}).get("period_start") or min(row["business_date"] for row in table["rows"]),
        "season_end": cutoff,
    }
    uses_training_cutoff = False
    for key, slot in recipe.get("runtime_fields", {}).items():
        if slot == TRAINING_CUTOFF:
            if training_cutoff is None:
                raise ValueError("Training cutoff was not sealed before execution")
            uses_training_cutoff = True
        result[key] = training_cutoff if slot == TRAINING_CUTOFF else slots[slot]
    if uses_training_cutoff and holdout_objects is not None:
        result["holdout_objects"] = holdout_objects
    return result


def table_key(row: dict) -> tuple:
    """使用完整对象和业务日匹配预测与标签。"""
    obj = row["object"]
    return (obj["field_ref"], obj["crop_code"], obj["season_ref"], row["business_date"],
            identity_sha256(row["sample"]) if row.get("sample") else None)


def _reference_digest(actual: dict, keys: set, code: str, unit: str) -> str:
    """参考身份和数值共同确定可比较集合，排序不改变证据摘要。"""
    ordered = sorted(keys, key=lambda key: (*key[:4], key[4] or ""))
    return identity_sha256({"target": code, "unit": unit,
                            "rows": [{"identity": key, "value": actual[key][code]} for key in ordered]})


def evaluate(
    outputs: dict[str, dict], observed: dict, cutoffs: dict[str, str | None],
    metric_codes: list[str] | None = None,
    *, holdout_end: str | None = None, holdout_objects: list[dict] | None = None,
) -> list[dict]:
    """只评价已产生预测且有同期实测的目标，逐目标保留覆盖和误差。"""
    observed = ObservationTable.model_validate(observed).model_dump(mode="json")
    actual = {table_key(row): row["values"] for row in observed["rows"]}
    metadata = {column["code"]: column for column in observed["columns"]}
    calculations = {
        code: compute for code, (_, compute) in PREDICTION_METRICS.items()
        if metric_codes is None or code in metric_codes
    }
    metrics = []
    for output, table in outputs.items():
        if not isinstance(table, dict) or not isinstance(table.get("columns"), list):
            continue
        if not any(isinstance(column, dict) and column.get("value_kind") == "predicted" for column in table["columns"]):
            continue
        if not isinstance(table.get("rows"), list):
            raise ValueError("Prediction evaluation requires table rows")
        if table["rows"]:
            # 准确组件可附带 fit_through 等成果元数据；此处只校验实际评分的数值表。
            table = ObservationTable.model_validate({key: table[key] for key in ("columns", "rows")}).model_dump(mode="json")
        else:
            columns = [Column.model_validate(column) for column in table["columns"]]
            if len({column.code for column in columns}) != len(columns):
                raise ValueError("Evaluation table has duplicate columns")
        for column in table["columns"]:
            if column.get("value_kind") != "predicted":
                continue
            code = column["code"]
            reference = metadata.get(code)
            cutoff = cutoffs.get(output)
            holdout_set = (
                {(obj["field_ref"], obj["crop_code"], obj["season_ref"]) for obj in holdout_objects}
                if holdout_objects is not None else None
            )
            if holdout_set is not None:
                eligible = {key for key in actual if key[:3] in holdout_set}
            else:
                eligible = {key for key in actual if (cutoff is None or key[3] > cutoff)
                            and (holdout_end is None or key[3] <= holdout_end)}
            if reference is None or reference["value_kind"] != "observed":
                metrics.append(
                    {
                        "output": output,
                        "target": code,
                        "unit": column["unit"],
                        "rows": 0,
                        "status": "awaiting_observations",
                    }
                )
                continue
            if reference["unit"] != column["unit"]:
                metrics.append(
                    {
                        "output": output,
                        "target": code,
                        "unit": column["unit"],
                        "rows": 0,
                        "status": "reference_unit_mismatch",
                    }
                )
                continue
            predictions = {table_key(row): row["values"][code] for row in table["rows"]}
            paired = eligible & predictions.keys()
            pairs = [(predictions[key], actual[key][code])
                     for key in sorted(paired, key=lambda key: (*key[:4], key[4] or ""))]
            evidence = {
                "output": output, "target": code, "unit": column["unit"],
                "rows": len(paired), "expected_rows": len(eligible),
                "coverage": len(paired) / len(eligible) if eligible else 0.0,
                "missing_prediction_rows": len(eligible - predictions.keys()),
                "unmatched_prediction_rows": sum(
                    key not in actual for key in predictions
                    if (key[:3] in holdout_set if holdout_set is not None else (
                        (cutoff is None or key[3] > cutoff) and (holdout_end is None or key[3] <= holdout_end)
                    ))
                ),
                "excluded_prediction_rows": sum(
                    (key[:3] not in holdout_set if holdout_set is not None else (
                        (cutoff is not None and key[3] <= cutoff) or (holdout_end is not None and key[3] > holdout_end)
                    ))
                    for key in predictions
                ),
                # 观测对象数不等于已证明的独立试验重复，不能命名为 independent_units。
                "observation_units": len({(*key[:3], key[4]) for key in paired}),
                "reference_sha256": _reference_digest(actual, eligible, code, column["unit"]),
                "paired_reference_sha256": _reference_digest(actual, paired, code, column["unit"]),
            }
            if pairs:
                observed_values = [reference for _, reference in pairs]
                errors = [prediction - reference for prediction, reference in pairs]
                metrics.append(
                    {
                        **evidence,
                        "status": "evaluated",
                        **{key: compute(errors, observed_values) for key, compute in calculations.items()},
                    }
                )
            else:
                metrics.append({**evidence, "status": "no_paired_observations"})
    return metrics


def independent_evaluation(outputs: dict, observed: dict, declaration: dict) -> dict:
    """独立地块全部日期评分，复用同一公式且保留逐目标覆盖与残差。"""
    external = "validation_mode" in declaration
    codes = ["mae", "rmse", "r2", "bias"] if external else ["mae", "rmse", "r2"]
    details = evaluate(outputs, observed, {key: None for key in outputs}, codes)
    complete = bool(details) and all(row["status"] == "evaluated" and row["coverage"] == 1 for row in details)
    if external:
        complete = complete and {row["target"] for row in details} == set(declaration["target_codes"])
    actual = {table_key(row): row for row in observed["rows"]}
    residuals = []
    for metric in details:
        if metric["status"] != "evaluated":
            continue
        code = metric["target"]
        for prediction in outputs[metric["output"]]["rows"]:
            row = actual.get(table_key(prediction))
            if row and code in row["values"]:
                residuals.append({"output": metric["output"], "target": code, "unit": metric["unit"],
                                  "object": row["object"], "business_date": row["business_date"],
                                  **({"sample": row["sample"]} if row.get("sample") else {}),
                                  "observed": row["values"][code], "predicted": prediction["values"][code],
                                  "residual": prediction["values"][code] - row["values"][code]})
    # 不平均不同科学单位的目标；多目标调用方使用 metric_details 逐目标展示。
    primary = details[0] if len(details) == 1 and complete else None
    return {**declaration, "status": "completed" if complete else "failed",
            ("external_rows" if external else "independent_test_rows"): len(observed["rows"]), "metric_details": details,
            "metrics": {key: primary.get(key) for key in codes} if primary else None,
            "predictions": outputs, "residuals": residuals}
