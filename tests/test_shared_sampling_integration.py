# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:31
# @Author  : Codex
# @File    : test_shared_sampling_integration.py
"""批量预览前置科学缺口，明确采用两块有隔离边界的地块用于联合训练。"""

from uuid import uuid4
from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    plan_case,
    publish,
    binding,
    application_payload,
    post,
)
from test_shared_collection_datasets import collect_model_inputs
from test_research_runtime import profiles_file


def test_batch_preview_warns_single_field_and_joint_training_closes_independent_units(
    research_client, monkeypatch, tmp_path
):
    """需要两个独立单元时单地可采，明确选入两地后就绪且下界为二。"""
    client = research_client
    monkeypatch.setenv(
        "MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json"))
    )
    definition = plan_case()
    for requirement in definition["collection_requirements"]:
        requirement["minimum_independent_units"] = 2
    saved, version = publish(client, definition)
    base = 20000 + (uuid4().int % 1000) * 100
    entries = []
    for label, site in (("A", base + 101), ("B", base + 102)):
        entry = application_payload(client, binding(saved, version, site=site))
        entry["study"].pop("design_id")
        entry["study"].pop("design_version_id")
        entries.append(dict(client_item_id=label, **entry))
    payload = dict(
        design_id=saved["design_id"],
        design_version_id=version["design_version_id"],
        entries=entries,
    )
    preview = (
        post(client, "/study-batches/collection-preview", payload)
        .raise_for_status()
        .json()
    )
    assert preview["can_confirm"]
    for entry in preview["entries"]:
        assert all(
            row["planned_independent_units"] == 1
            and row["independent_unit_gap"] == 1
            and not row["met_by_this_study"]
            and "联合训练" in row["guidance"]
            for row in entry["model_data_coverage"]["threshold_summary"]
        )
    receipt = (
        post(
            client,
            "/study-batches",
            {**payload, "preview_sha256": preview["preview_sha256"]},
        )
        .raise_for_status()
        .json()
    )
    ids = [entry["study_id"] for entry in receipt["entries"]]
    for site in (base + 101, base + 102):
        collect_model_inputs(client, site)
    first = BASE + "/studies/" + ids[0]
    single = (
        client.get(first + "/training-readiness", params=SCOPE, headers=HEADERS)
        .raise_for_status()
        .json()
    )
    assert single["status"] != "ready"
    chosen = post(
        client,
        "/studies/" + ids[0] + "/training-scope",
        {
            "study_ids": ids,
            "method": {"code": "multivariate_linear_training", "revision": 3},
        },
    )
    assert chosen.status_code in {200, 201}, chosen.text
    combined = (
        client.get(first + "/training-readiness", params=SCOPE, headers=HEADERS)
        .raise_for_status()
        .json()
    )
    assert combined["status"] == "ready", combined
    assert combined["rows"] == 24
    assert all(
        row["independence_basis"] == "distinct_fields_lower_bound"
        and row["independent_units_lower_bound"] == 2
        for row in combined["sampling_requirements"]["requirements"]
    )
