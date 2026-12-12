# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 23:52
# @Author  : Codex
# @File    : test_collection_frequency_alignment.py
"""用明确模拟资料验收错频采集、业务日期覆盖和训练前的安全拒绝。"""

from copy import deepcopy
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from modarchitect.collection_schedule import collection_dates
from modarchitect.datasets import ResearchDatasets, SourceCoverageMissing, assemble_tables
from modarchitect.collection_coverage import planned_model_coverage
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.input_sources.contracts import SourceSnapshot, match_snapshots
from modarchitect.sample_datasets import sample_model_table
from modarchitect.study_loop import StudyCollectionLoop
from modarchitect.study_templates import template


OBJECT = {"field_ref": "simulated-field", "crop_code": "potato", "season_ref": "simulated-season"}


def scheduled_days(interval, start="2025-04-01"):
    """复用实际排期函数，固定短窗口便于人工核对每个业务日。"""
    return [day.isoformat() for day in collection_dates({
        "interval_days": interval, "window_start": start, "window_end": "2025-04-16"})]


def tables(weather_days):
    """采用现行模板的准确列与尺度，数值和原始验收回执均明确为模拟。"""
    definition = deepcopy(template("canopy-weather-tuber-dry-matter")["definition"])
    products = {"issues": [], "daily": []}
    for day in scheduled_days(5):
        for code, kind, value in (("canopy_cover", "point", 0.5), ("tuber_dm_kg_ha", "quadrat", 500)):
            products["daily"].append({"object": OBJECT, "business_date": day,
                                      "variety_no": "simulated-variety", "point_ref": "simulated-unit",
                                      "sample_ref": "simulated-unit", "variable_code": code,
                                      "unit_kind": kind, "value": value, "submission_ids": ["simulated-" + day]})
    manual, _ = sample_model_table(definition, products)
    codes = {row["variable_code"] for row in definition["collection_requirements"] if row["source"] == "third_party"}
    columns = [{**{key: v[key] for key in ("code", "name", "unit")}, "value_kind": "estimated"}
               for v in definition["variables"] if v["code"] in codes]
    weather = {"columns": columns, "rows": [{"object": OBJECT, "business_date": day,
                                              "values": {code: 2.0 for code in codes}} for day in weather_days]}
    return definition, manual.sealed(), weather


@pytest.mark.parametrize(("interval", "start", "missing"), [
    (2, "2025-04-01", {"2025-04-06", "2025-04-16"}),
    (5, "2025-04-02", set(scheduled_days(5))),
])
def test_missing_target_dates_reject_even_when_some_dates_match(interval, start, missing):
    """错频或相同频率错起点均拒绝；不会静默丢掉缺列的目标日期。"""
    dates = scheduled_days(interval, start)
    assert set(scheduled_days(5)) - set(dates) == missing
    _, manual, weather = tables(dates)
    with pytest.raises(SourceCoverageMissing):
        assemble_tables([weather], base=manual)


@pytest.mark.parametrize("dates", [scheduled_days(1), sorted(set(scheduled_days(2)) | set(scheduled_days(5)))])
def test_daily_or_exact_backfill_coverage_preserves_only_target_dates(dates):
    """每日覆盖或精确补缺均能配表，多余气象日不复制标签、增加样本。"""
    _, manual, weather = tables(dates)
    paired = assemble_tables([weather], base=manual)
    assert [row["business_date"] for row in paired["rows"]] == scheduled_days(5)
    assert all(len(row["values"]) == 5 for row in paired["rows"])
    assert all(row["sample"]["point_ref"] == "simulated-unit" for row in paired["rows"])


@pytest.mark.parametrize("identity", ["field_ref", "season_ref"])
def test_same_dates_from_another_object_cannot_fill_gaps(identity):
    """不同地块或种植季即使业务日期相同，也不能补齐本研究输入。"""
    _, manual, weather = tables(scheduled_days(1))
    for row in weather["rows"]:
        row["object"] = {**row["object"], identity: "another-simulated-object"}
    with pytest.raises(SourceCoverageMissing):
        assemble_tables([weather], base=manual)


def test_automatic_event_fetches_one_business_date_not_interval_coverage():
    """每两天触发一次仍只请求该事件业务日，不会自动补取前一日。"""
    boundary = SimpleNamespace(studies=Mock())
    event = {"status": "planned", "business_date": date(2025, 4, 3), "spec": {"object": OBJECT,
             "rule": {"interval_days": 2, "requirements": ["temperature_mean_daily"]}}}
    owner, study_id = object(), uuid4()
    StudyCollectionLoop.acquire_event(boundary, owner, study_id, event, "simulated-event-key")
    args = boundary.studies.acquire.call_args.args
    assert args[:2] == (owner, study_id)
    assert args[2].start_date == args[2].end_date == date(2025, 4, 3)
    assert args[2].requirements == ("temperature_mean_daily",)


def test_completed_tasks_with_missing_date_coverage_wait_for_data():
    """模拟任务全部完成，实际来源装配失败仍不能取得可训练数据集。"""
    definition, manual, weather = tables(scheduled_days(2))
    boundary = StudyCollectionLoop(Mock())
    boundary.store, boundary.scopes = Mock(), Mock()
    boundary.binding_issue = lambda *_: None
    study_id = uuid4()
    boundary.scopes.read.return_value = None
    boundary.studies.applied.return_value = (
        {"study_id": study_id, "context_json": {}, "observation_start": date(2025, 4, 1), "observation_end": date(2025, 4, 16)},
        {"definition": {"research_plan": definition}})
    boundary.store.progress.return_value = [
        {"kind": "manual", "spec": {"rule": {}}, "submission_id": "simulated-receipt", "source_status": None},
        {"kind": "automatic", "spec": {"rule": {}}, "submission_id": None,
         "source_status": "succeeded", "snapshot_ids": []}]

    def prepare(*args, **kwargs):
        """模拟持久化边界，表格连接仍调用实际生产逻辑。"""
        return {}, {"observations": assemble_tables([weather], base=manual)}

    boundary.studies.dataset_content.side_effect = prepare
    evidence, dataset = boundary.readiness(SimpleNamespace(subject="simulated-subject"), study_id)
    assert evidence["status"] == "waiting_data" and dataset is None
    assert "cover every object, date and column" in evidence["reason"]


def test_daily_individual_snapshots_need_selection_before_provenance_sealing():
    """记录现有额外快照阻断：表能配对不代表自动闭环可封存全部每日快照。"""
    definition, manual, weather = tables(scheduled_days(1))
    table = assemble_tables([weather], base=manual)
    requirement = next(row for row in definition["collection_requirements"] if row["source"] == "third_party")
    code = requirement["variable_code"]
    column = next(row for row in weather["columns"] if row["code"] == code)
    snapshots = [SourceSnapshot.model_validate({
        "binding": requirement["catalog_binding"], "adapter": {"code": "simulated-only"},
        "request": {"object": OBJECT, "start_date": row["business_date"], "end_date": row["business_date"],
                    "expected_revision": 1, "reference_point": {"latitude": 1.0, "longitude": 1.0}},
        "observations": {"columns": [column], "rows": [{**row, "values": {code: row["values"][code]}}]},
        "support": {}, "quality": {}, "acquired_at": datetime(2025, 5, 1, tzinfo=timezone.utc),
        "evidence": [{"kind": "synthetic-test-fixture"}],
    }) for row in weather["rows"]]
    with pytest.raises(ValueError, match="unused evidence"):
        match_snapshots(snapshots, requirement, table, code)
    selected = [snapshot for snapshot in snapshots if snapshot.request.start_date.isoformat() in scheduled_days(5)]
    match_snapshots(selected, requirement, table, code)


def occurrences(weather_days):
    """模拟已展开任务的冻结身份，不提供观测值或伪造已完成状态。"""
    definition, _, _ = tables(weather_days)
    rows = []
    for day in scheduled_days(5):
        for code in ("canopy_cover", "tuber_dm_kg_ha"):
            rows.append({"kind": "manual", "business_date": date.fromisoformat(day), "spec": {
                "request": {"field_ref": OBJECT["field_ref"], "variety_no": "simulated-variety",
                            "point_ref": "unit-a", "sample_ref": "unit-a"},
                "rule": {"indicators": [{"variable": {"code": code}}]}}})
    codes = [row["code"] for row in definition["collection_requirements"] if row["source"] == "third_party"]
    rows.extend({"kind": "automatic", "business_date": date.fromisoformat(day),
                 "spec": {"object": OBJECT, "rule": {"requirements": codes}}} for day in weather_days)
    return definition, {"objects": [{"object": OBJECT}]}, rows


@pytest.mark.parametrize(("interval", "start", "complete"), [(1, "2025-04-01", 4), (2, "2025-04-01", 2), (5, "2025-04-02", 0)])
def test_preview_counts_complete_rows_and_exact_missing_business_dates(interval, start, complete):
    """计划可配对数量与实际构表的日期语义一致，任务数不冒充观测行数。"""
    definition, context, events = occurrences(scheduled_days(interval, start))
    result = planned_model_coverage(definition, context, events)
    assert result["planned_rows"] == 4 and result["complete_rows"] == complete
    assert result["incomplete_rows"] == 4 - complete
    missing = {row["business_date"] for row in result["days"] if row["incomplete_rows"]}
    assert missing == set(scheduled_days(5)) - set(scheduled_days(interval, start))
    assert all(len(row["missing"]) == 3 for row in result["days"] if row["incomplete_rows"])


def test_preview_keeps_multiple_units_and_does_not_broadcast_other_point_inputs():
    """两个采样区域仅一个安排冠层，保留八条目标候选且四条明确缺输入。"""
    definition, context, events = occurrences(scheduled_days(1))
    extra = deepcopy([row for row in events if row["kind"] == "manual" and
                      row["spec"]["rule"]["indicators"][0]["variable"]["code"] == "tuber_dm_kg_ha"])
    for event in extra:
        event["spec"]["request"].update(point_ref="unit-b", sample_ref="unit-b")
    result = planned_model_coverage(definition, context, events + extra)
    assert (result["planned_rows"], result["complete_rows"], result["incomplete_rows"]) == (8, 4, 4)
    assert all(row["missing"] == [{"variable_code": "canopy_cover", "rows": 1}] for row in result["days"])


def test_preview_excludes_report_only_events_and_counts_two_targets_as_one_row():
    """报告任务不增加训练行或缺项；同一单元双目标只计算一行。"""
    definition, context, events = occurrences(scheduled_days(1))
    definition["evaluation"]["target_codes"].append("canopy_cover")
    events.append({"kind": "manual", "business_date": date(2025, 4, 2), "spec": {
        "request": {"field_ref": OBJECT["field_ref"]}, "rule": {"indicators": [{"variable": {"code": "report_only"}}]}}})
    result = planned_model_coverage(definition, context, events)
    assert result["planned_rows"] == result["complete_rows"] == 4


def source_records(definition, weather):
    """按实际快照协议模拟逐日各指标来源，校验仍执行真实摘要和数值匹配。"""
    result = []
    requirements = {row["variable_code"]: row for row in definition["collection_requirements"]}
    for column in weather["columns"]:
        code = column["code"]
        for row in weather["rows"]:
            snapshot = SourceSnapshot.model_validate({
                "binding": requirements[code]["catalog_binding"], "adapter": {"code": "simulated-only"},
                "request": {"object": row["object"], "start_date": row["business_date"], "end_date": row["business_date"],
                            "expected_revision": 1, "reference_point": {"latitude": 1.0, "longitude": 1.0}},
                "observations": {"columns": [column], "rows": [{**row, "values": {code: row["values"][code]}}]},
                "support": {}, "quality": {}, "acquired_at": datetime(2025, 5, 1, tzinfo=timezone.utc),
                "evidence": [{"kind": "synthetic-test-fixture"}],
            }).model_dump(mode="json")
            result.append({"snapshot_id": str(uuid4()), "snapshot": snapshot, "sha256": identity_sha256(snapshot)})
    return result


def test_task_dataset_selects_only_used_snapshots_without_changing_raw_sources():
    """实际封存链筛选同日证据，原始每日快照保留，直接指定模式继续严格拒绝冗余。"""
    from modarchitect.runtime.contracts import ObservationTable

    definition, manual, weather = tables(scheduled_days(1))
    records = source_records(definition, weather)
    source_store = Mock()
    source_store.resolve.return_value = records
    datasets = ResearchDatasets(None, None, source_store)
    owner, study_id = SimpleNamespace(subject="simulated-subject"), uuid4()
    ids = tuple(row["snapshot_id"] for row in records)
    table = ObservationTable.model_validate(manual)
    with pytest.raises(ValueError, match="unused evidence"):
        datasets.prepare(owner, definition, ids, table, "user_supplied", study_id=study_id)
    content = datasets.prepare(owner, definition, ids, table, "user_supplied", study_id=study_id, select_observation_sources=True)
    assert len(content["observations"]["rows"]) == 4 and len(content["source_snapshot_ids"]) == 12
    assert len(records) == 48
    assert all(record["sha256"] == identity_sha256(record["snapshot"]) for record in records)
    source_store.resolve.assert_called_with(owner, ids, study_id=study_id, allow_prior_unbound=False)
    records[0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="checksum differs"):
        datasets.prepare(owner, definition, ids, table, "user_supplied", study_id=study_id, select_observation_sources=True)


@pytest.mark.parametrize("failure", ["other_date", "other_field", "unauthorized"])
def test_snapshot_selection_cannot_hide_missing_sources_or_bypass_access(failure):
    """无同日来源仍拒绝，授权错误发生在筛选之前，不能用忽略来源绕过。"""
    from modarchitect.runtime.contracts import ObservationTable

    definition, manual, weather = tables(["2025-04-02"] if failure == "other_date" else scheduled_days(5))
    if failure == "other_field":
        for row in weather["rows"]:
            row["object"] = {**row["object"], "field_ref": "another-field"}
    source_store = Mock()
    source_store.resolve.return_value = source_records(definition, weather)
    expected = SourceCoverageMissing
    if failure == "unauthorized":
        source_store.resolve.side_effect = LookupError("Unauthorized source")
        expected = LookupError
    datasets = ResearchDatasets(None, None, source_store)
    with pytest.raises(expected):
        datasets.prepare(SimpleNamespace(subject="simulated-subject"), definition, (), ObservationTable.model_validate(manual),
                         "user_supplied", study_id=uuid4(), select_observation_sources=True)
