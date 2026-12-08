# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:28
# @Author  : Codex
# @File    : test_sampling_requirements.py
"""核对采样次数、独立地块下界与显式试验树的正反例。"""

import pytest
from modarchitect.sampling_requirements import sampling_readiness


def case(fields=2):
    """两个有隔离边界的模拟地块，每点两日，要求两个独立单元。"""
    definition = {
        "collection_requirements": [
            dict(
                variable_code="lai",
                unit_kind="point",
                minimum_observations_per_unit=2,
                minimum_independent_units=2,
            )
        ]
    }
    rows = []
    proof = []
    for i in range(fields):
        obj = dict(field_ref="field-" + str(i), season_ref="s", crop_code="maize")
        x = i * 2
        proof.append(
            dict(
                object=obj,
                physical_field_identity=["enterprise", i],
                geometry={
                    "type": "Polygon",
                    "coordinates": [[[x, 0], [x + 1, 0], [x + 1, 1], [x, 1], [x, 0]]],
                },
            )
        )
        for day in ("2025-04-01", "2025-04-02"):
            rows.append(
                dict(
                    object=obj,
                    business_date=day,
                    sample=dict(kind="point", point_ref="P01", sample_ref="P01"),
                    values={"lai": 2.0},
                )
            )
    return definition, dict(columns=[{"code": "lai"}], rows=rows), proof


def test_distinct_fields_with_frozen_boundaries_are_lower_bound():
    definition, table, proof = case()
    result = sampling_readiness(definition, table, field_units=proof)
    assert result["ready"]
    assert (
        result["requirements"][0]["independence_basis"] == "distinct_fields_lower_bound"
    )
    assert result["requirements"][0]["independent_units_lower_bound"] == 2


@pytest.mark.parametrize(
    "case_name",
    [
        "same_field_many_points",
        "no_boundary_proof",
        "overlapping_boundaries",
        "same_physical_field_two_seasons",
        "one_observation_per_point",
    ],
)
def test_points_days_seasons_and_unproven_geometry_do_not_inflate_repeats(case_name):
    definition, table, proof = case()
    if case_name == "same_field_many_points":
        for row in table["rows"][2:]:
            row["object"] = table["rows"][0]["object"]
            row["sample"]["point_ref"] = "P02"
    elif case_name == "no_boundary_proof":
        proof = []
    elif case_name == "overlapping_boundaries":
        proof[1]["geometry"] = proof[0]["geometry"]
    elif case_name == "same_physical_field_two_seasons":
        proof[1]["physical_field_identity"] = proof[0]["physical_field_identity"]
        proof[1]["geometry"] = proof[0]["geometry"]
        proof[1]["object"]["season_ref"] = "next-season"
        for row in table["rows"][2:]:
            row["object"] = proof[1]["object"]
    else:
        table["rows"] = table["rows"][::2]
    assert not sampling_readiness(definition, table, field_units=proof)["ready"]


def test_explicit_scientific_roots_override_field_lower_bound():
    definition, table, proof = case()
    contexts = []
    for entry in proof:
        obj = entry["object"]
        contexts.append(
            dict(
                project_ref="experiment",
                season_start="2025-04-01",
                season_end="2025-09-01",
                units=[
                    dict(
                        **obj,
                        unit_ref="field",
                        kind="field_season",
                        experimental_unit_ref="field",
                    ),
                    dict(
                        **obj,
                        unit_ref="P01",
                        kind="point",
                        parent_ref="field",
                        experimental_unit_ref="field",
                    ),
                ],
            )
        )
    result = sampling_readiness(
        definition, table, field_units=proof, scientific_contexts=contexts
    )
    assert (
        result["ready"]
        and result["requirements"][0]["independence_basis"] == "scientific_unit_roots"
    )


def test_reused_past_input_counts_its_actual_date_once():
    definition, table, proof = case(1)
    definition["collection_requirements"][0]["minimum_independent_units"] = 1
    originals = [
        dict(
            **proof[0],
            business_date="2025-04-01",
            unit_kind="point",
            point_ref="P01",
            sample_ref="P01",
            variable_code="lai",
            value=2.0,
        )
    ]
    result = sampling_readiness(
        definition, table, field_units=proof, sampling_observations=originals
    )
    assert (
        not result["ready"]
        and result["requirements"][0]["minimum_actual_observations"] == 1
    )
