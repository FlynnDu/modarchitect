# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 18:59
# @Author  : Codex
# @File    : numerics.py
"""实现准确的递增 Gompertz/Richards 方程、有界拟合及可辨识性检查。"""

import math

import numpy as np
from scipy.optimize import least_squares


def _vector(values: list) -> np.ndarray:
    """外部数值不作字符串或布尔隐式转换，并限制计算预算。"""
    if (not isinstance(values, list) or not 1 <= len(values) <= 1000
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in values)):
        raise ValueError("Curve vectors require 1 to 1000 finite numeric values")
    return np.asarray(values, dtype=float)


def _fraction(z: np.ndarray, algorithm: str, shape: float = 1.0) -> np.ndarray:
    """稳定求值避免饱和端指数溢出；公式身份仅在算法实现内解释。"""
    if algorithm == "gompertz":
        return np.exp(-np.exp(np.clip(-z, -745, 700)))
    if algorithm == "richards":
        return np.exp(-np.logaddexp(0, math.log(shape) - z) / shape)
    raise ValueError("Unknown sigmoid curve formula")


def fit(x_values: list, y_values: list, *, algorithm: str) -> dict:
    """只用传入拟合成员估计参数，拒绝不足、边界和不可辨识解。"""
    x, y = _vector(x_values), _vector(y_values)
    if len(x) != len(y) or len(np.unique(x)) < 8 or np.any(y < 0):
        raise ValueError("Curve fitting requires eight distinct drivers and nonnegative targets")
    origin, span, scale = float(x.min()), float(np.ptp(x)), float(y.max())
    if not math.isfinite(span) or span <= 0 or scale <= 0 or float(np.ptp(y)) <= 0:
        raise ValueError("Curve fitting requires finite nonconstant support")
    if algorithm not in {"gompertz", "richards"}:
        raise ValueError("Unknown sigmoid curve formula")
    u, v = (x - origin) / span, y / scale

    def residual(theta: np.ndarray) -> np.ndarray:
        """归一化使求解精度和条件数不依赖量纲。"""
        return theta[0] * _fraction(theta[1] * (u - theta[2]), algorithm, theta[3] if len(theta) == 4 else 1.0) - v

    lower, upper = [1e-8, 1e-6, -10.0], [1000.0, 1000.0, 10.0]
    shapes = (0.5, 2.0) if algorithm == "richards" else (None,)
    if algorithm == "richards":
        lower.append(0.01)
        upper.append(20.0)
    candidates = []
    for rate in (4.0, 12.0):
        for midpoint in (0.3, 0.7):
            for shape in shapes:
                initial = [1.1, rate, midpoint] + ([] if shape is None else [shape])
                result = least_squares(residual, initial, bounds=(lower, upper), jac="3-point", method="trf",
                                       max_nfev=1000, ftol=1e-10, xtol=1e-10, gtol=1e-10, x_scale=1.0)
                if result.success and np.isfinite(result.x).all():
                    candidates.append(result)
    if not candidates:
        raise ValueError("Curve optimizer did not converge within its budget")
    best = min(candidates, key=lambda result: result.cost)
    norms = np.linalg.norm(best.jac, axis=0)
    if np.any(norms == 0) or np.any(best.active_mask):
        raise ValueError("Curve parameters are unidentifiable or hit solver bounds")
    singular = np.linalg.svd(best.jac / norms, compute_uv=False)
    condition = float(singular[0] / singular[-1]) if singular[-1] > 0 else math.inf
    if not math.isfinite(condition) or condition > 1e8:
        raise ValueError("Curve parameters are ill-conditioned")
    amplitude, rate, midpoint = best.x[:3]
    fraction = _fraction(rate * (u - midpoint), algorithm, best.x[3] if len(best.x) == 4 else 1.0)
    if float(fraction.min()) > 0.2 or float(fraction.max()) < 0.8:
        raise ValueError("Curve observations have insufficient saturation coverage")
    parameters = {"asymptote": float(amplitude * scale), "rate": float(rate / span),
                  "inflection": float(origin + midpoint * span), "x_min": float(x.min()), "x_max": float(x.max())}
    if algorithm == "richards":
        parameters["shape"] = float(best.x[3])
    validate_parameters(parameters, algorithm=algorithm)
    return {"parameters": parameters, "diagnostics": {
        "training_rows": len(x), "distinct_x": len(np.unique(x)), "starts": 4 * len(shapes),
        "converged_starts": len(candidates), "jacobian_condition": condition,
        "rmse_in_sample": float(np.linalg.norm(best.fun) / math.sqrt(len(x)) * scale),
        "minimum_saturation_fraction": float(fraction.min()), "maximum_saturation_fraction": float(fraction.max()),
        "solver": "scipy.least_squares.trf", "max_nfev_per_start": 1000}}


def validate_parameters(parameters: dict, *, algorithm: str) -> None:
    """独立推理校验数值状态，不信任类型正确但内容篡改的 JSON。"""
    required = {"asymptote", "rate", "inflection", "x_min", "x_max"}
    if algorithm == "richards":
        required.add("shape")
    elif algorithm != "gompertz":
        raise ValueError("Unknown sigmoid curve formula")
    if (not isinstance(parameters, dict) or set(parameters) != required
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in parameters.values())
            or parameters["asymptote"] <= 0 or parameters["rate"] <= 0 or parameters["x_min"] >= parameters["x_max"]
            or algorithm == "richards" and not 0.01 < parameters["shape"] < 20):
        raise ValueError("Curve parameter fields, numeric values or bounds differ")


def evaluate(parameters: dict, x_values: list, *, algorithm: str, allow_extrapolation: bool) -> dict:
    """用冻结系数求值，域外值必须明确允许并逐点标识。"""
    validate_parameters(parameters, algorithm=algorithm)
    x = _vector(x_values)
    outside = (x < parameters["x_min"]) | (x > parameters["x_max"])
    if type(allow_extrapolation) is not bool or outside.any() and not allow_extrapolation:
        raise ValueError("Curve application would extrapolate beyond fitted support")
    with np.errstate(over="ignore"):
        z = parameters["rate"] * (x - parameters["inflection"])
    values = parameters["asymptote"] * _fraction(z, algorithm, parameters.get("shape", 1.0))
    if not np.isfinite(values).all():
        raise ValueError("Curve predictions must be finite")
    return {"values": values.tolist(), "extrapolated": outside.tolist()}
