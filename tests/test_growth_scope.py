# -*- coding: utf-8 -*-
# @Time    : 2026/12/12 22:49
# @Author  : Codex
# @File    : test_growth_scope.py
"""采用前完整分区预检、旧请求及训练输入身份回归。"""

from copy import deepcopy
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.dataset_partitions import PartitionViolation
from modarchitect.datasets import training_input_digest
from modarchitect.potato_growth import PROFILE
from modarchitect.training_scope import TrainingScopeRequest, adopt_scope, scope_readiness
from test_growth_projection import _case


def test_exploration_contract_keeps_legacy_serialization():
    """旧请求与显式空值无新摘要字段，不能自选任一阈值。"""
    east, west = uuid4(), uuid4()
    original = TrainingScopeRequest(study_ids=[east]).model_dump(mode="json")
    assert original == {"study_ids": [str(east)], "expected_scope_id": None, "method": None}
    normal = {"study_ids": [east], "independent_test_study_ids": [west]}
    assert "exploration" not in TrainingScopeRequest(**normal, exploration=None).model_dump(mode="json")
    for override in ({"exploration": "custom"}, {"study_ids": [east, uuid4()]},
                     {"independent_test_study_ids": []}, {"method": {"code": "multivariate_linear_training", "revision": 3}},
                     {"soil_max_age_days": 9}, {"independent_test_study_ids": [east]}):
        with pytest.raises(ValueError):
            TrainingScopeRequest.model_validate({**normal, "exploration": PROFILE, **override})


@pytest.fixture
def participants(monkeypatch):
    """只替代数据库读取，采用仍使用准确计划、真实来源校验、训练准备和时间划分。"""
    registry = Path(__file__).parents[1] / "components" / "adaptive_regression" / "runtime-profiles.json"
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(registry))
    design_id, version_id = uuid4(), uuid4()
    east, west = uuid4(), uuid4()
    members, datasets, snapshots = {}, {}, {}
    for sid, field, x, role in [(east, "east", 0, "train"), (west, "west", 2, "independent_test")]:
        plan, table, sources, projection = _case(field)
        obj = table.sealed()["rows"][0]["object"]
        polygon = {"type": "Polygon", "coordinates": [[[x, 0], [x + 1, 0], [x, 1], [x, 0]]]}
        members[sid] = {"study_id": sid, "design_id": design_id, "design_version_id": version_id,
                        "observation_start": date(2026, 7, 1), "observation_end": date(2026, 8, 6),
                        "context_json": {"dataset_role": role, "objects": [{"object": obj}],
                                         "field_units": [{"object": obj, "geometry": polygon}]}}
        projection.update(study_id=str(sid), rows=[
            {"business_date": r["business_date"], "soil_observation_id": str(uuid4())} for r in table.sealed()["rows"]])
        snapshots[sid] = sources
        datasets[sid] = {"data_kind": "user_supplied", "observations": table.sealed(),
                         "source_snapshot_ids": [r["snapshot_id"] for r in sources],
                         "observation_alignment": {"policy": plan["observation_alignment"], "values": [],
                                                   "excluded_rows": [{"identity": {"sample": field}}]},
                         "exploration": projection}
    original = deepcopy(plan)
    original.pop("observation_alignment")
    version = {"definition": {"research_plan": original}}

    def read(owner, sid, **kw):
        """模拟已逐成员授权的构表，并传出本次已读取的日快照。"""
        assert kw["_member_only"]
        kw["_growth_sources"].extend(snapshots[sid])
        return {"status": "ready"}, {"content_json": datasets[sid]}

    scope = SimpleNamespace(read=Mock(return_value=None), save=Mock(side_effect=lambda o, m, c, e: {
        "scope_id": uuid4(), "scope_json": c, "scope_sha256": identity_sha256(c)}))
    studies = SimpleNamespace(runtime=SimpleNamespace(overview_studies=frozenset()), applied=lambda o, sid, **kw: (members[sid], version))
    loop = SimpleNamespace(studies=studies, scopes=scope, store=Mock(), readiness=read)
    request = TrainingScopeRequest(study_ids=[east], independent_test_study_ids=[west], exploration=PROFILE)
    return loop, SimpleNamespace(subject="synthetic-test"), request, members, datasets, original


def test_preflight_and_combination_keep_raw_observations_and_cutoff(participants):
    """只有东侧拟合，西侧不影响训练身份，未配对的两个采收都须计数。"""
    loop, owner, request, members, datasets, original = participants
    east, west = members
    scope = adopt_scope(loop, owner, east, request)
    assert "observation_alignment" not in original and scope["scope_json"]["exploration"] == PROFILE
    evidence, dataset = scope_readiness(loop, owner, east, scope)
    assert evidence["status"] == "ready"
    frozen = dataset["content_json"]
    summary = frozen["dataset_summary"]
    assert [summary[k] for k in ("total_rows", "training_rows", "dev_validation_rows",
                                "independent_test_rows", "unmatched_count")] == [20, 8, 2, 10, 2]
    assert frozen["exploration"] == datasets[east]["exploration"]
    assert frozen["independent_test"]["exploration"] == datasets[west]["exploration"]
    digest = training_input_digest(frozen)
    frozen["independent_test"]["exploration"]["source_snapshot_ids"].append(str(uuid4()))
    assert training_input_digest(frozen) == digest
    frozen["exploration"]["source_snapshot_ids"].append(str(uuid4()))
    assert training_input_digest(frozen) != digest


@pytest.mark.parametrize("case", ["roles", "weather", "soil", "missing", "overlap"])
def test_no_scope_saved_on_failed_preflight(participants, case):
    """出错时不改变已实施方案或激活自动训练。"""
    loop, owner, request, members, datasets, original = participants
    east, west = members
    if case == "roles":
        members[west]["context_json"]["dataset_role"] = "train"
    if case == "weather":
        datasets[west]["exploration"]["source_snapshot_ids"].append(datasets[east]["source_snapshot_ids"][0])
    if case == "soil":
        rows = datasets[east]["exploration"]["rows"]
        rows[-1]["soil_observation_id"] = rows[0]["soil_observation_id"]
    if case == "missing":
        loop.readiness = Mock(return_value=({"status": "waiting_data"}, None))
    if case == "overlap":
        members[west]["context_json"]["field_units"][0]["geometry"] = members[east]["context_json"]["field_units"][0]["geometry"]
    with pytest.raises(PartitionViolation if case in {"weather", "overlap"} else ValueError):
        adopt_scope(loop, owner, east, request)
    loop.scopes.save.assert_not_called()
    assert "observation_alignment" not in original
