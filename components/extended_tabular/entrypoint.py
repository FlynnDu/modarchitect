# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:34
# @Author  : Codex
# @File    : entrypoint.py
"""由镜像固定准确算法及操作，沿用统一摘要绑定文件协议。"""

from functools import partial
import os

from components.template.file_protocol import main
from .component import predict, train
from .specs import SPECS


def run() -> int:
    """运行请求不能指定导入路径、替换算法或改变组件版本。"""
    code = os.environ["COMPONENT_CODE"]
    algorithm, action = code.rsplit("_", 1)
    if algorithm not in SPECS or action not in {"training", "predict"}:
        raise ValueError("Unknown extended regression component")
    ports = ("observations",) if action == "training" else ("observations", "model")
    return main(code, 1, ports, partial(train if action == "training" else predict, algorithm=algorithm))


if __name__ == "__main__":
    raise SystemExit(run())
