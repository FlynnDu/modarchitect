# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 00:23
# @Author  : Codex
# @File    : test_collection_form_matrix.py
"""逐项展开真实人工目录的执行合同，以模拟原始值验收缺项和范围拒绝。"""

from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from modarchitect.collection_forms import freeze_form, validate_form_record
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore


def _value(schema: dict):
    """构造明确标注的模拟值，只使用已登记枚举及范围。"""
    if "enum" in schema:
        return schema["enum"][0]
    if schema["type"] == "string":
        return "2025-04-01" if schema.get("format") == "date" else "simulated-sample"
    low = schema.get("minimum", schema.get("exclusiveMinimum", 0))
    high = schema.get("maximum", low + 2)
    return int(low + 1) if schema["type"] == "integer" else (low + high) / 2


def test_every_manual_mapping_freezes_and_validates_raw_evidence():
    """381条人工映射逐字段验收；已停用旧地块块茎映射必须明确拒绝。"""
    url = os.getenv("MODARCHITECT_TEST_COLLECTION_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated collection catalog PostgreSQL database")
    engine = create_engine(url, hide_parameters=True)
    try:
        rows = CollectionCatalogStore(engine).read()
    finally:
        engine.dispose()
    results = []
    for row in rows:
        if not row["catalog_key"] or row["collection_kind"] != "manual":
            continue
        record = {key: row[key] for key in ("crop_code", "catalog_key", "form_code", "field_code", "unit_kind")}
        if row["form_code"] == "manual_obs_potato" and row["field_code"] == "tuber_dm_kg_ha":
            with pytest.raises(ValueError, match="sampling scale"):
                freeze_form(row["form_code"], row["form_version"], row["unit_kind"],
                            [{"field_code": row["field_code"]}], row["validation_rules"])
            results.append({**record, "status": "blocked_legacy_field_scale"})
            continue
        form = freeze_form(row["form_code"], row["form_version"], row["unit_kind"],
                           [{"field_code": row["field_code"]}], row["validation_rules"])
        raw, context = {}, {}
        for code, field in form["fields"].items():
            if code in form["calculations"]:
                continue
            value = _value(field["schema"])
            if field["unit"] is None:
                context[code] = value
            else:
                raw[code] = {"value": value, "unit": field["unit"]}
        for rule in form["validation_rules"]:
            if rule.get("rule") == "lte":
                raw[rule["left"]]["value"] = min(raw[rule["left"]]["value"], raw[rule["right"]]["value"])
        values, _ = validate_form_record(form, raw, context)
        assert row["field_code"] in values
        rejection_cases = 0
        for code in (*raw, *context):
            incomplete, metadata = deepcopy(raw), deepcopy(context)
            (incomplete if code in raw else metadata).pop(code)
            with pytest.raises(ValueError):
                validate_form_record(form, incomplete, metadata)
            rejection_cases += 1
        for code, measurement in raw.items():
            invalid = deepcopy(raw)
            invalid[code] = {**measurement, "unit": "wrong_unit"}
            with pytest.raises(ValueError):
                validate_form_record(form, invalid, context)
            rejection_cases += 1
            schema = form["fields"][code]["schema"]
            invalid_values = [None, True, "1.0", float("nan"), float("inf"), -float("inf")]
            if schema["type"] == "integer":
                invalid_values.append(measurement["value"] + 0.5)
            if "maximum" in schema:
                invalid_values.append(schema["maximum"] + 1)
            if "exclusiveMinimum" in schema:
                invalid_values.append(schema["exclusiveMinimum"])
            for value in invalid_values:
                invalid = deepcopy(raw)
                invalid[code]["value"] = value
                with pytest.raises(ValueError):
                    validate_form_record(form, invalid, context)
                rejection_cases += 1
            if "minimum" in form["fields"][code]["schema"] or "exclusiveMinimum" in form["fields"][code]["schema"]:
                invalid[code] = {**measurement, "value": -1e30}
                with pytest.raises(ValueError):
                    validate_form_record(form, invalid, context)
                rejection_cases += 1
        for code in context:
            for value in (None, "", "   ", 123):
                with pytest.raises(ValueError):
                    validate_form_record(form, raw, {**context, code: value})
                rejection_cases += 1
        for code in form["calculations"]:
            with pytest.raises(ValueError):
                validate_form_record(form, {**raw, code: {"value": values[code], "unit": form["fields"][code]["unit"]}}, context)
            rejection_cases += 1
        with pytest.raises(ValueError):
            validate_form_record(form, {**raw, "undeclared_measurement": {"value": 1.0, "unit": "mm"}}, context)
        with pytest.raises(ValueError):
            validate_form_record(form, raw, {**context, "undeclared_context": "simulated"})
        rejection_cases += 2
        results.append({**record, "status": "passed_simulated_raw_evidence",
                        "required_raw_fields": [*raw, *context], "rejected_invalid_cases": rejection_cases})
    assert len(results) == 381 and sum(row["status"].startswith("passed") for row in results) == 380
    output = os.getenv("MODARCHITECT_ACCEPTANCE_REPORT_DIR")
    if output:
        Path(output, "closure-form-quality-20261126.json").write_text(json.dumps({
            "evidence_kind": "simulated_data_with_real_form_contracts", "results": results,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
