# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 16:08
# @Author  : Codex
# @File    : qualified_collection_fixtures.py
"""旧业务场景夹具补上已正式验收的自动来源资格，不放开未知合同。"""

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.qualify_collection import IDENTITY, LIFECYCLE, qualification_manifest

QUALIFIED = {tuple(entry[key] for key in IDENTITY): entry for entry in qualification_manifest()["mappings"]}


def published_automatic(row: dict) -> dict:
    """只投影清单中准确匹配的自动映射；全量真实登记由独立数据库测试验收。"""
    if row["collection_kind"] == "manual":
        return row
    entry = QUALIFIED.get(tuple(row[key] for key in IDENTITY))
    if entry is None or identity_sha256({key: value for key, value in row.items() if key not in LIFECYCLE}) != entry["contract_sha256"]:
        return row
    return {**row, "state": "published", "binding_state": "approved", "eligible_for_new_plan": True}
