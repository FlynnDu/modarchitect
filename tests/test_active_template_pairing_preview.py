# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:50
# @Author  : Codex
# @File    : test_active_template_pairing_preview.py
"""全部24现行模板按真实合同执行构表与覆盖预览，数据仅为明确的工程模拟。"""

from datetime import date
import pytest

from modarchitect.study_templates import templates
from modarchitect.contracts.research.plans import ResearchPlan
from modarchitect.contracts.research.observation_alignment import validate_alignment
from modarchitect.sample_datasets import validate_sampling_pairing
from modarchitect.observation_products import daily_model_table
from modarchitect.collection_coverage import planned_model_coverage


ACTIVE = templates()
assert len(ACTIVE) == 24


@pytest.mark.parametrize("template", ACTIVE, ids=lambda row: row["id"])
def test_active_template_builds_and_previews_without_implicit_scale_conversion(
    template,
):
    """父级背景保留原尺度，点位与子样不混淆，T3只沿显式算子聚合。"""
    definition = template["definition"]
    ResearchPlan.model_validate(definition)
    validate_alignment(definition)
    kind = validate_sampling_pairing(definition)
    obj = {
        "field_ref": "SIMULATED-FIELD",
        "season_ref": "SIMULATED-SEASON",
        "crop_code": definition.get("crop_code") or "maize",
    }
    day = "2025-06-15"
    needed = {
        code
        for recipe in definition["input_recipes"].values()
        if recipe["kind"] == "observations"
        for code in recipe.get("variable_codes", ())
    }
    products = {"issues": [], "daily": []}
    occurrences = []
    for requirement in definition["collection_requirements"]:
        code = requirement["variable_code"]
        if code not in needed:
            continue
        rule = {
            "requirements": [requirement["code"]],
            "window_start": day,
            "window_end": day,
        }
        if requirement["source"] != "manual":
            occurrences.append(
                {
                    "kind": "automatic",
                    "business_date": date.fromisoformat(day),
                    "spec": {"object": obj, "rule": rule},
                }
            )
            continue
        scale = requirement["unit_kind"]
        point = None if scale == "field_season" else "P01"
        sample = (
            "P01-plant-1" if scale == "plant" else "P01" if scale == "quadrat" else None
        )
        row = {
            "object": obj,
            "business_date": day,
            "point_ref": point,
            "sample_ref": sample,
            "variety_no": "SIMULATED-VARIETY",
            "unit_kind": scale,
            "variable_code": code,
            "value": 2.0,
            "submission_ids": ["SIMULATED-RECEIPT-" + code],
        }
        products["daily"].append(row)
        occurrences.append(
            {
                "kind": "manual",
                "business_date": date.fromisoformat(day),
                "spec": {
                    "request": {
                        "field_ref": obj["field_ref"],
                        "point_ref": point,
                        "sample_ref": sample,
                        "variety_no": row["variety_no"],
                    },
                    "rule": {"indicators": [{"variable": {"code": code}}]},
                },
            }
        )
    table, refs = daily_model_table(definition, products)
    assert table is not None and len(table.rows) == 1 and refs
    if kind != "field_season":
        assert table.rows[0].sample.kind == kind
    preview = planned_model_coverage(
        definition, {"objects": [{"object": obj}]}, occurrences
    )
    assert preview["status"] == "covered" and preview["can_activate"], preview
    assert preview["complete_rows"] == len(table.rows)
