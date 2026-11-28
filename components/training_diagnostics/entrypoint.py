# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:37
# @Author  : Codex
# @File    : entrypoint.py
"""训练诊断采用相同的隔离文件协议。"""

from components.template.file_protocol import main
from .component import diagnose


if __name__ == "__main__":
    raise SystemExit(main("research_training_diagnostics", 1, ("observations", "model"), diagnose))
