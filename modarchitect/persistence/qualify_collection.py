# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 15:59
# @Author  : Codex
# @File    : qualify_collection.py
"""按随包验收清单登记准确采集映射资格，不修改研究和已封存资料。"""

from importlib.resources import files
import json
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ..collection_forms import freeze_form
from ..contracts.identifiers import identity_sha256
from .collection_catalog_store import _READ
from .classifications import SCALE
from .platform_codes import item_reference

LIFECYCLE = {"state", "binding_state", "eligible_for_new_plan"}
IDENTITY = ("item_code", "item_version", "catalog_key", "field_code", "unit_kind")


def qualification_manifest() -> dict:
    """只采用安装包中的审核清单，不从请求接受资格或待执行SQL。"""
    return json.loads(files("modarchitect.contracts").joinpath("collection-execution-qualification-v1.json").read_bytes())


def qualify_collection(engine: Engine) -> dict:
    """全部合同匹配后原子登记；任何漂移拒绝整批，重复登记保持原审核记录。"""
    manifest = qualification_manifest()
    with engine.begin() as connection:
        connection.execute(text("SET LOCAL lock_timeout='5s'"))
        connection.execute(text("LOCK TABLE collection_catalog.collection_item_versions, "
                                "collection_catalog.collection_item_fields, "
                                "collection_catalog.collection_item_indicators IN SHARE ROW EXCLUSIVE MODE"))
        rows = list(connection.execute(_READ, {"list_details": True, "keys": []}).mappings())
        by_identity = {}
        for row in rows:
            by_identity.setdefault(tuple(row[key] for key in IDENTITY), []).append(dict(row))
        selected = []
        for entry in manifest["mappings"]:
            matches = by_identity.get(tuple(entry[key] for key in IDENTITY), [])
            if len(matches) != 1:
                raise ValueError("Qualified collection mapping is missing or ambiguous: %s / %s" % (entry["item_code"], entry["catalog_key"]))
            [row] = matches
            contract = {key: value for key, value in row.items() if key not in LIFECYCLE}
            if identity_sha256(contract) != entry["contract_sha256"]:
                raise ValueError("Qualified collection mapping contract changed: %s / %s" % (entry["item_code"], entry["catalog_key"]))
            if entry["form_sha256"]:
                form = freeze_form(row["form_code"], row["form_version"], row["unit_kind"], [row], row["validation_rules"])
                if form["sha256"] != entry["form_sha256"]:
                    raise ValueError("Qualified executable form contract changed: %s" % entry["item_code"])
            selected.append(row)
        promoted = 0
        for row in selected:
            result = connection.execute(text("UPDATE collection_catalog.collection_item_indicators "
                "SET binding_state='approved', review_note=:note WHERE item_code=:item_code AND item_version=:item_version "
                "AND catalog_key=:catalog_key AND field_code=:field_code AND unit_kind=:unit_kind AND binding_state<>'approved'"),
                {**row, **item_reference(row), "unit_kind": SCALE.codes[row["unit_kind"]],
                 "note": "Exact relationship qualification %s / %s" % (manifest["version"], identity_sha256(manifest))})
            promoted += result.rowcount
        for item_code, item_version in sorted({(row["item_code"], row["item_version"]) for row in selected}):
            connection.execute(text("UPDATE collection_catalog.collection_item_versions "
                "SET state='published', published_at=now() WHERE item_code=:item_code AND item_version=:item_version AND state='draft'"),
                item_reference(dict(item_code=item_code, item_version=item_version)))
    return {"version": manifest["version"], "qualified": len(selected), "promoted": promoted,
            "manifest_sha256": identity_sha256(manifest)}


def main() -> None:
    """使用专用迁移连接显式登记资格，普通服务启动不自动批准目录。"""
    engine = create_engine(os.environ["MODARCHITECT_MIGRATION_DATABASE_URL"], hide_parameters=True)
    try:
        print(json.dumps(qualify_collection(engine)))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
