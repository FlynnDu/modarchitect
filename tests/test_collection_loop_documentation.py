# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 14:15
# @Author  : Codex
# @File    : test_collection_loop_documentation.py
"""交付包协议与字节摘要检查，防止文档落后于实际接口。"""

import hashlib
import json
from pathlib import Path
import re
import zipfile

from jsonschema import Draft202012Validator

ROOT = Path(__file__).parents[1]
DIRECTORY = ROOT / "docs/collection-integration"


def test_loop_documentation_matches_current_requests_and_complete_archive():
    """实际协议请求通过当前规范，独立压缩包与落盘文档字节完全相同。"""
    from modarchitect.api import app

    current = app.openapi()
    published = json.loads((DIRECTORY / "loop/openapi.json").read_bytes())
    assert published["components"]["schemas"] == current["components"]["schemas"]
    exchanges = json.loads((DIRECTORY / "loop/exchanges.json").read_bytes())
    for exchange in exchanges:
        route = next(path for path in sorted(published["paths"], key=lambda path: path.count("{"))
                     if exchange["method"].lower() in published["paths"][path]
                     and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", path), exchange["path"]))
        operation = published["paths"][route][exchange["method"].lower()]
        assert str(exchange["status"]) in operation["responses"]
        if exchange["request"] is not None:
            schema = operation["requestBody"]["content"]["application/json"]["schema"]
            Draft202012Validator({**schema, "components": published["components"]}).validate(exchange["request"])
    manifest = json.loads((DIRECTORY / "manifest.json").read_bytes())
    with zipfile.ZipFile(ROOT / "coding/collection-business-integration-20261127.zip") as archive:
        for name, digest in manifest["files"].items():
            assert hashlib.sha256((DIRECTORY / name).read_bytes()).hexdigest() == digest
            assert archive.read(name) == (DIRECTORY / name).read_bytes()
