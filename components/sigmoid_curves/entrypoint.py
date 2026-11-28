# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 19:06
# @Author  : Codex
# @File    : entrypoint.py
"""由固定构建身份选择曲线，沿统一摘要绑定文件协议执行。"""

from functools import partial
import os

from components.template.file_protocol import main
from .component import predict, train


def run() -> int:
    """算法由镜像确定，调用输入不能指定模块或覆盖公式身份。"""
    code = os.environ["COMPONENT_CODE"]
    algorithm, action = code.removesuffix("_curve_training").removesuffix("_curve_predict"), code.rsplit("_", 1)[-1]
    if algorithm not in {"gompertz", "richards"} or code != algorithm + "_curve_" + action or action not in {"training", "predict"}:
        raise ValueError("Unknown curve component identity")
    ports = ("observations",) if action == "training" else ("observations", "model")
    return main(code, 1, ports, partial(train if action == "training" else predict, algorithm=algorithm))


if __name__ == "__main__":
    raise SystemExit(run())
