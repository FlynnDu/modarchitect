# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:29
# @Author  : Codex
# @File    : entrypoint_v2.py
"""训练诊断第二版固定文件协议入口。"""

from components.template.file_protocol import main
from .adaptive import diagnose


if __name__ == "__main__":
    raise SystemExit(main("research_training_diagnostics", 2, ("observations", "model"), diagnose))
