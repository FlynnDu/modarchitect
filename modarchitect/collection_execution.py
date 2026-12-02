# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 19:47
# @Author  : Codex
# @File    : collection_execution.py
"""本地工程映射资格只采用准确指纹，不改写正式目录的审核状态。"""

from functools import cache
from importlib.resources import files
import json
import os

from .collection_forms import freeze_form
from .collection_archives import CollectionCatalogRows
from .contracts.identifiers import identity_sha256


@cache
def qualifications() -> dict:
    """读取随包封存的工程验收指纹，不从请求接收资格声明。"""
    return json.loads(files("modarchitect.contracts").joinpath("local-collection-qualification-v1.json").read_bytes())


def execution_rows(rows, context: dict) -> list[dict]:
    """仅显式本地工作区模拟可使用已核验指纹，其他来源沿正式资格。"""
    result = CollectionCatalogRows((dict(row) for row in rows), archive_installed=getattr(rows, "archive_installed", False),
                                   installed_versions=getattr(rows, "installed_versions", ()))
    if not (os.getenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION") == "1"
            and context.get("evidence_kind") == "engineering_simulation" and context.get("business_binding")):
        return result
    certificate = qualifications()
    allowed = {entry["row_sha256"]: entry for entry in certificate["mappings"]}
    for row in result:
        if row["eligible_for_new_plan"]:
            continue
        entry = allowed.get(identity_sha256(row))
        if entry is None:
            continue
        frozen = freeze_form(row["form_code"], row["form_version"], row["unit_kind"], [row], row["validation_rules"])
        if frozen["sha256"] != entry["form_sha256"]:
            raise ValueError("Local collection form qualification has changed")
        row["eligible_for_new_plan"] = True
        row["execution_evidence"] = {"kind": "engineering_simulation", "qualification_sha256": identity_sha256(certificate),
                                     "catalog_state": row["state"]}
    return result
