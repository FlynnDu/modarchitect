# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:05
# @Author  : Codex
# @File    : profiles.py
"""读取部署提供的执行制品注册表与准确组件引用键。"""

import json
import os
from pathlib import Path


def profiles() -> dict[str, dict]:
    """读取部署提供的制品注册表，镜像地址不接受客户端覆盖。"""
    filename = os.getenv("MODARCHITECT_RUNTIME_PROFILES")
    if not filename:
        raise ValueError("Research execution profiles are not configured")
    value = json.loads(Path(filename).read_text(encoding="utf-8"))
    if not isinstance(value, dict) or any(
        not isinstance(item, dict) or not item.get("image", "").startswith("sha256:")
        for item in value.values()
    ):
        raise ValueError("Research execution profile registry is invalid")
    return value


def profile_key(component: dict) -> str:
    """准确组件身份作为注册及运行引用。"""
    return "%s@%s" % (component["code"], component["revision"])
