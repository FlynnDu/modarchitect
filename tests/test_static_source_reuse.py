# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:12
# @Author  : Codex
# @File    : test_static_source_reuse.py
"""静态参考只保存一个源值，在明确范围投影，动态来源继续严格逐日。"""

from copy import deepcopy

import pytest

from modarchitect.input_sources.contracts import SourceSnapshot, source_table, match_snapshots


def static_snapshot():
    """构造无伪造观测日期的静态来源，跨年且含非连续采用窗口。"""
    return {
        "format": "static_source_snapshot_v2", "binding": {"source": "test"}, "adapter": {},
        "request": {"expected_revision": 1, "object": {"field_ref": "A", "crop_code": "potato", "season_ref": "2026"},
                    "reference_point": {"latitude": 50.0, "longitude": 119.0},
                    "start_date": "2026-12-01", "end_date": "2026-12-01",
                    "reference_windows": [{"start_date": "2026-12-01", "end_date": "2027-02-28"},
                                          {"start_date": "2028-02-28", "end_date": "2028-03-01"}]},
        "observations": None,
        "static_record": {"column": {"code": "soil_clay", "name": "黏粒", "unit": "percent", "value_kind": "estimated"}, "value": 23.3},
        "support": {"temporal_support": "static"}, "quality": {"information_time": "unknown"},
        "acquired_at": "2026-11-29T10:00:00+00:00", "evidence": [{"test": True}],
    }


def test_static_projection_keeps_one_record_and_only_adopted_dates():
    """多窗口、跨年、闰日和超过366天不会生成伪造源观测。"""
    snapshot = SourceSnapshot.model_validate(static_snapshot())
    dates = {"2026-11-30", "2026-12-01", "2027-01-07", "2027-03-01", "2028-02-29"}
    table = source_table(snapshot, dates)
    assert [row["business_date"] for row in table["rows"]] == ["2026-12-01", "2027-01-07", "2028-02-29"]
    assert all(row["values"] == {"soil_clay": 23.3} for row in table["rows"])
    assert snapshot.observations is None and snapshot.acquired_at.isoformat().startswith("2026-11-29")
    match_snapshots([snapshot], {"catalog_binding": snapshot.binding}, table, "soil_clay")
    with pytest.raises(ValueError, match="overlap"):
        match_snapshots([snapshot, snapshot], {"catalog_binding": snapshot.binding}, table, "soil_clay")
    wrong = deepcopy(table)
    wrong["rows"][0]["object"]["field_ref"] = "B"
    with pytest.raises(ValueError, match="record or value"):
        match_snapshots([snapshot], {"catalog_binding": snapshot.binding}, wrong, "soil_clay")


@pytest.mark.parametrize("change", ["dynamic", "no_windows", "duplicate_windows", "observations", "nan"])
def test_static_protocol_rejects_ambiguous_or_invalid_records(change):
    """静态协议不能用于动态来源、无范围、重叠范围或同时提交两套值。"""
    raw = static_snapshot()
    if change == "dynamic":
        raw["support"]["temporal_support"] = "daily"
    elif change == "no_windows":
        raw["request"].pop("reference_windows")
    elif change == "duplicate_windows":
        raw["request"]["reference_windows"].append(raw["request"]["reference_windows"][0])
    elif change == "nan":
        raw["static_record"]["value"] = float("nan")
    else:
        raw["observations"] = source_table(SourceSnapshot.model_validate(raw))
    with pytest.raises(ValueError):
        SourceSnapshot.model_validate(raw)


def test_static_adapter_returns_one_record_and_legacy_dated_contract_remains(monkeypatch):
    """仅替换网络像元边界，真实适配、单位换算与请求封存不变。"""
    from modarchitect.system_inputs import configure_input, resolve_input
    from modarchitect.input_sources.contracts import AcquisitionRequest
    from modarchitect.input_sources.soil import SoilGridsSource

    configured = configure_input("variable_source:soil_clay@1.0.0", {"depth": "0-5cm", "statistic": "mean"})
    binding = configured["requirement"]["catalog_binding"]
    adapter = object.__new__(SoilGridsSource)
    adapter.adapter = {"code": "simulated-network"}
    calls = []
    def pixel(name, depth, point):
        """常量原始土壤像元，仍通过同像元容重门禁。"""
        calls.append(name)
        return (233 if name == "clay" else 130), (1000, 2000), ({"url": "https://example.invalid/simulated"},)
    monkeypatch.setattr(adapter, "_pixel", pixel)
    raw = static_snapshot()["request"]
    request = AcquisitionRequest.model_validate(raw)
    result = adapter.acquire(resolve_input(binding), binding, request)
    assert result.static_record.value == 23.3 and result.observations is None
    assert calls == ["clay", "bdod"]
    assert result.quality["information_time"] == "unknown"
    legacy = {**raw, "end_date": "2026-12-03"}
    legacy.pop("reference_windows")
    old = adapter.acquire(resolve_input(binding), binding, AcquisitionRequest.model_validate(legacy))
    assert old.format == "source_snapshot_v1" and len(old.observations.rows) == 3
    assert "static_record" not in old.model_dump(mode="json")


def test_static_calendar_transition_preserves_completed_and_separates_fields():
    """显式采用只合并尚未下达日期，已采日留洞，跨地块和动态来源不混用。"""
    from datetime import date, datetime, timezone
    from uuid import uuid4
    from modarchitect.system_inputs import configure_input
    from modarchitect.static_source_transition import static_transitions

    inputs = [configure_input("variable_source:" + code + "@1.0.0", {"depth": "0-5cm", "statistic": "mean"} if code == "soil_clay" else {}) for code in ("soil_clay", "temperature_mean_daily")]
    definition = {"collection_requirements": [item["requirement"] for item in inputs]}
    study_id = uuid4()
    rows = []
    for field in ("A", "B"):
        for source in inputs:
            for day in range(1, 5):
                rows.append({"event_id": uuid4(), "study_id": study_id, "kind": "automatic", "status": "planned",
                    "identity_sha256": "a" * 64, "acquisition_id": uuid4() if day == 2 else None, "business_date": date(2026, 12, day),
                    "spec": {"object": {"field_ref": field}, "rule": {"requirements": [source["requirement"]["code"]]}}})
    original = deepcopy(rows)
    changes = static_transitions(rows, definition, datetime(2026, 11, 29, tzinfo=timezone.utc))
    assert len(changes) == 2 and rows == original
    for change in changes:
        assert change["spec"]["rule"]["execution_windows"] == [{"start_date": "2026-12-01", "end_date": "2026-12-01"}, {"start_date": "2026-12-03", "end_date": "2026-12-04"}]
        assert len(change["spec"]["static_adoption"]["replaced_events"]) == 3
    for row in rows:
        if any(str(row["event_id"]) == old["event_id"] for change in changes for old in change["spec"]["static_adoption"]["replaced_events"]):
            row["status"] = "superseded"
    assert static_transitions(rows + changes, definition, datetime(2026, 11, 29, tzinfo=timezone.utc)) == []
