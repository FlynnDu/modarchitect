# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 16:46
# @Author  : Codex
# @File    : test_implementation_release_qualification.py
"""对正式实施所需新增映射逐项核对准确来源、单位、尺度和表单指纹。"""

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from modarchitect.collection_catalog import CollectionResolutionRequest, resolve_collection_items
from modarchitect.collection_forms import freeze_form
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.system_inputs import input_catalog

CERTIFICATE = json.loads((Path(__file__).parents[1] / "coding/implementation-collection-qualification-20261128.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("entry", CERTIFICATE["mappings"], ids=lambda row: row["catalog_key"])
def test_release_mapping_exact_identity_and_source_drift(entry):
    """正式证据只适用准确数据库行；来源漂移不能被批准标识掩盖。"""
    url = os.getenv("MODARCHITECT_TEST_COLLECTION_DATABASE_URL")
    if not url:
        pytest.skip("An isolated collection database is required")
    engine = create_engine(url)
    try:
        rows = [dict(row) for row in CollectionCatalogStore(engine).read([entry["catalog_key"]])]
        [row] = [row for row in rows if row["item_code"] == entry["item_code"]]
        assert identity_sha256(row) == entry["row_sha256"]
        [source] = [item for item in input_catalog()["items"] if item["key"] == entry["catalog_key"]]
        assert row["unit_code"] == source["variable"]["unit"]
        assert row["unit_kind"] == source["unit_kind"]
        if entry["form_sha256"]:
            form = freeze_form(row["form_code"], row["form_version"], row["unit_kind"], [row], row["validation_rules"])
            assert form["sha256"] == entry["form_sha256"]
        request = CollectionResolutionRequest.model_validate({"crop_code": "sugarbeet", "indicators": [{"key": entry["catalog_key"], "selectors": {"depth": "0-5cm", "statistic": "mean"} if row["source_kind"] == "variable_source" else {}}]})
        approved = {**row, "eligible_for_new_plan": True, "state": "published", "binding_state": "approved"}
        result = resolve_collection_items([approved], request)
        assert not result.unresolved
        assert result.categories[0].items[0].requires_sampling_points is (row["source_kind"] == "sampling_indicator")
        changed = {**approved, "source_sha256": "0" * 64}
        assert resolve_collection_items([changed], request).unresolved[0].reason == "no_exact_mapping"
    finally:
        engine.dispose()
