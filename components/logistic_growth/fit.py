# -*- coding: utf-8 -*-
# @Time    : 2026/11/18 14:41
# @Author  : Codex
# @File    : fit.py
"""接入准确逻辑斯蒂 V4 拟合端口，数值计算由冻结 wheel 提供。"""

from collections import defaultdict
from collections.abc import Callable
import math

from components.chain_tables import business_date, number, read_table
from modarchitect.contracts.identifiers import identity_sha256

_REQUEST = {"operation", "x_code", "target_code", "axis_kind", "cutoff"}
_OPTIONAL = {"simulation_only", "allow_extrapolation", "degree_day_definition"}
_FLAG = "logistic_extrapolated"


def fit_component(
    inputs: dict,
    request: dict,
    numeric_fit: Callable[[dict], dict],
    approved_identity: dict,
) -> dict:
    """校验拟合合同并保留原曲线、参数和诊断成果的格式。"""
    if (
        set(inputs) != {"observations"}
        or not _REQUEST <= set(request) <= _REQUEST | _OPTIONAL
    ):
        raise ValueError("Logistic fit ports or request fields differ")
    simulation = request.get("simulation_only", False)
    if (
        request["operation"] != "fit"
        or request.get("allow_extrapolation", False) is not False
    ):
        raise ValueError(
            "Logistic fitting requires the fit operation without extrapolation"
        )
    if type(simulation) is not bool:
        raise ValueError("Logistic simulation flag is invalid")

    table = inputs["observations"]
    columns, rows = read_table(table)
    x_code, target_code = request["x_code"], request["target_code"]
    if (
        len({x_code, target_code, _FLAG}) != 3
        or not {x_code, target_code} <= columns.keys()
    ):
        raise ValueError("Logistic fitting requires distinct driver and target columns")
    driver, target = columns[x_code], columns[target_code]
    if any(column["value_kind"] != "observed" for column in (driver, target)):
        raise ValueError("Logistic fitting requires an observed driver and target")
    axis = request["axis_kind"]
    degree_days = request.get("degree_day_definition")
    if axis == "elapsed_days" and driver["unit"] == "day" and degree_days is None:
        elapsed = True
    elif (
        axis == "growing_degree_days"
        and driver["unit"] == "deg_c_day"
        and isinstance(degree_days, str)
        and 0 < len(degree_days) <= 2000
        and degree_days.strip()
    ):
        elapsed = False
    else:
        raise ValueError(
            "Logistic driver unit or degree-day definition differs from the axis"
        )

    cutoff = business_date(request["cutoff"])
    grouped = defaultdict(list)
    for key, row in sorted(rows.items()):
        if key[3] > cutoff:
            raise ValueError("Logistic observations exceed the fitting cutoff")
        if set(row["object"]) != {"field_ref", "crop_code", "season_ref"}:
            raise ValueError(
                "Logistic V4 requires its exact field, crop and season identity"
            )
        series_key = identity_sha256(
            {"namespace": "research_logistic_series_v1", "object": row["object"]}
        )
        grouped[series_key].append(row)
    if len(grouped) > 32 or any(len(series) > 1000 for series in grouped.values()):
        raise ValueError("Logistic observations exceed the series or row budget")
    series = _fit_inputs(grouped, x_code, target_code, elapsed)
    response = numeric_fit(
        {"operation": "fit", "allow_extrapolation": False, "series": series}
    )
    if response["runtime"] != approved_identity:
        raise ValueError("Logistic result runtime differs from the approved identity")
    by_key = {item["key"]: item for item in response["series"]}
    if set(by_key) != set(grouped) or len(by_key) != len(response["series"]):
        raise ValueError("Logistic numeric result differs from its requested objects")
    return _fit_outputs(
        table, grouped, by_key, request, driver, target, approved_identity
    )


def _fit_inputs(
    grouped: dict, x_code: str, target_code: str, elapsed: bool
) -> list[dict]:
    """要求实际日期与驱动差值一致，不重排、不填造缺测数据。"""
    result = []
    for key, rows in grouped.items():
        x = [number(row["values"][x_code]) for row in rows]
        y = [number(row["values"][target_code]) for row in rows]
        if min(x) < 0 or min(y) < 0 or len(set(x)) < 8:
            raise ValueError(
                "Logistic fitting requires at least 8 distinct nonnegative observations per object"
            )
        dates = [business_date(row["business_date"]) for row in rows]
        if any(
            end < start
            or (
                elapsed
                and not math.isclose(
                    end - start, (end_day - start_day).days, abs_tol=1e-8
                )
            )
            for start, end, start_day, end_day in zip(x, x[1:], dates, dates[1:])
        ):
            raise ValueError("Logistic driver differs from the chronological axis")
        result.append({"key": key, "x": x, "y": y})
    return result


def _fit_outputs(table, grouped, results, request, driver, target, runtime) -> dict:
    """以字节可复核的来源摘要和样本内诊断封存拟合结果。"""
    driver = {"definition_version": "1.0.0", **driver}
    target = {"definition_version": "1.0.0", **target}
    series, curve = [], []
    for key, rows in grouped.items():
        result = results[key]
        if len(result["values"]) != len(rows):
            raise ValueError("Logistic fitted curve differs from its observation count")
        series.append(
            {
                "object": rows[0]["object"],
                "fitted_until": rows[-1]["business_date"],
                "input_rows": len(rows),
                "excluded_missing_rows": 0,
                "parameters": result["parameters"],
                "diagnostics": result["diagnostics"],
            }
        )
        for row, value in zip(rows, result["values"], strict=True):
            curve.append(
                {
                    **row,
                    "values": {
                        driver["code"]: row["values"][driver["code"]],
                        target["code"]: number(value),
                        _FLAG: 0.0,
                    },
                }
            )
    payload = {
        "schema_version": "1.0",
        "model_code": "logistic_three_parameter",
        "qualification": "research_only",
        "simulation_only": request.get("simulation_only", False),
        "driver": driver,
        "target": target,
        "axis_kind": request["axis_kind"],
        "degree_day_definition": request.get("degree_day_definition"),
        "cutoff": request["cutoff"],
        "input_table_sha256": identity_sha256(table),
        "source_sha256": table["source_sha256"],
        "runtime": runtime,
        "series": series,
    }
    payload["result_sha256"] = identity_sha256(payload)
    return {
        "curve": {
            "columns": [
                driver,
                {
                    **target,
                    "name": target["name"] + "（逻辑斯蒂曲线）",
                    "value_kind": "predicted",
                },
                {
                    "code": _FLAG,
                    "name": "超出拟合支撑区间",
                    "unit": "one",
                    "value_kind": "predicted",
                    "definition_version": "1.0.0",
                },
            ],
            "rows": curve,
            "source_sha256": list(
                dict.fromkeys([*table["source_sha256"], payload["result_sha256"]])
            ),
        },
        "fitted": {
            "product": {"code": "logistic_growth_fit", "definition_version": "1.0.0"},
            "payload": payload,
        },
    }
