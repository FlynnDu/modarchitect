# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:29
# @Author  : Codex
# @File    : entrypoint.py
"""准确第三版镜像的独立文件执行入口。"""

import os

from components.template.file_protocol import main
from .component import train, predict


def run() -> int:
    """镜像构建时固定操作，客户端不可选择任意模块。"""
    code = os.environ["COMPONENT_CODE"]
    if code == "multivariate_linear_training":
        return main(code, 3, ("observations",), train)
    if code == "multivariate_linear_predict":
        return main(code, 3, ("observations", "model"), predict)
    raise ValueError("Unknown adaptive regression component")


if __name__ == "__main__":
    raise SystemExit(run())
