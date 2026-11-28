# -*- coding: utf-8 -*-
# @Time    : 2026/11/18 14:44
# @Author  : Codex
# @File    : fit_entrypoint.py
"""按冻结合同核验数值环境后，运行逻辑斯蒂 V4 拟合的文件入口。"""

from importlib.resources import files
import json

from components.logistic_growth.fit import fit_component
from components.template.file_protocol import main


def calculate_fit(inputs: dict, parameters: dict) -> dict:
    """数值环境由批准镜像提供，调用方不提供 wheel 或运行身份。"""
    try:
        from mlgrowth_logistic_growth.protocol import calculate, runtime_identity
    except ImportError as exc:
        raise ValueError(
            "The approved logistic V4 numeric environment is unavailable"
        ) from exc

    contract_file = files("modarchitect.contracts").joinpath(
        "logistic-growth-contracts-v1.json"
    )
    contract = next(
        item
        for item in json.loads(contract_file.read_text(encoding="utf-8"))
        if item["code"] == "logistic_growth_curve" and item["revision"] == 4
    )
    expected = contract["configuration"]["numeric_runtime"]["identity"]
    if runtime_identity() != expected:
        raise ValueError("Logistic wheel or dependency identity differs from V4")
    return fit_component(inputs, parameters, calculate, expected)


if __name__ == "__main__":
    raise SystemExit(main("logistic_growth_curve", 4, ("observations",), calculate_fit))
