# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 23:57
# @Author  : Codex
# @File    : entrypoint.py
"""由准确镜像构建身份选择样本回归算法，复用版本化文件协议。"""

from functools import partial
import os

from components.template.file_protocol import main
from .component import predict, train


def run() -> int:
    """模型代码和修订由镜像固定，运行参数不能指定代码导入地址。"""
    code = os.environ["COMPONENT_CODE"]
    algorithm, action = code.rsplit("_", 1)
    if algorithm not in {"multivariate_linear", "random_forest", "xgboost", "gaussian_process"} or action not in {"training", "predict"}:
        raise ValueError("Unknown sampling regression component")
    ports = ("observations",) if action == "training" else ("observations", "model")
    return main(code, 2, ports, partial(train if action == "training" else predict, algorithm=algorithm))


if __name__ == "__main__":
    raise SystemExit(run())
