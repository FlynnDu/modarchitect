# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 00:50
# @Author  : Codex
# @File    : test_qualified_collection_date_entry.py
"""真实审核目录经正式接口验收固定间隔、全天完成窗口和纯日期回执。"""

from copy import deepcopy
from datetime import date, datetime, timedelta
import json
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text

from modarchitect.collection_catalog import plan_selection
from modarchitect.collection_tasks import ResearchCollectionTasks
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.studies import ResearchStudies
from modarchitect.system_inputs import configure_input
from test_collection_execution_qualification import qualified_catalog as qualified_catalog
from test_collection_tasks_api import maize as maize
from test_design_api import AUTH, ROOT, SELECTION, live_design_api as live_design_api
from test_study_collection_loop import _application, _calendar


def _qualified_study(client, rows):
    """准确采用两条已审核玉米指标，经保存回读和发布建立两地块研究。"""
    source = Path(__file__).resolve().parents[1] / "modarchitect/web/designer/system-study.json"
    plan = json.loads(source.read_bytes())["definition"]
    plan.update(schema_version="1.5", crop_code="maize", variables=[], collection_requirements=[],
                collection_timing={"version": "2.0"},
                observation_windows=[{"start_month_day": "04-01", "end_month_day": "04-06"}])
    plan["composition"]["nodes"][-1]["component"]["revision"] = 2
    recipe = plan["input_recipes"]["regression_config"]
    recipe["runtime_fields"] = {"training_end": "training_holdout_cutoff_date"}
    recipe["value"].pop("training_end", None)
    recipe["value"].update(features=["canopy_cover"], targets=["lai"])
    plan["input_recipes"]["observations"]["variable_codes"] = ["canopy_cover", "lai"]
    plan["evaluation"]["target_codes"] = ["lai"]
    for code, role in (("canopy_cover", "covariate"), ("lai", "target")):
        configured = configure_input("sampling_indicator:%s@1.1.0" % code, {}, role)
        plan["variables"].append(configured["variable"])
        plan["collection_requirements"].append({**configured["requirement"], "interval_days": 3})
    selection = plan_selection(plan).model_dump(mode="json")
    resolved = client.post("/api/v1/model-center/collection-items/resolve", json=selection).raise_for_status().json()
    assert resolved["unresolved"] == []
    [item] = [item for category in resolved["categories"] for item in category["items"]]
    assert not item["is_automatic"] and item["state"] == "published"
    assert all(indicator["planning_status"] == "selectable" for indicator in item["indicators"])
    identity = ("item_code", "item_version", "form_code", "form_version")
    exact = {tuple(row[key] for key in identity) for row in rows
             if row["crop_code"] == "maize" and row["catalog_key"] in {entry["key"] for entry in selection["indicators"]}}
    assert exact == {tuple(item[key] for key in identity)}
    setting = {"item_code": item["item_code"], "item_version": item["item_version"], "enabled": True,
               "interval_days": 3, "local_time": None, "completion_window": {"duration_days": 3},
               "assignment": "specified_collector", "collector_ref": "collector-01"}
    plan["collection_plan"] = [setting]
    configuration = client.post(ROOT + "/configurations/draft", headers=AUTH, json=plan).raise_for_status().json()
    saved = client.post(ROOT + "/design-saves", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                        json={"configuration": configuration}).raise_for_status().json()
    path = ROOT + "/design-drafts/" + saved["design_id"]
    reopened = client.get(path, headers=AUTH).raise_for_status().json()["configuration"]["definition"]
    assert reopened["collection_timing"] == {"version": "2.0"}
    assert reopened["collection_plan"] == [setting]
    published = client.post(path + "/publish", headers=AUTH,
                            json={"expected_revision": saved["revision"]}).raise_for_status().json()
    assert published["definition"]["research_plan"]["collection_plan"] == [setting]
    study = client.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json={
        "design_version_id": published["design_version_id"], "observation_start": "2025-04-01", "observation_end": "2025-04-06",
        "fields": {"selection": {**SELECTION, "crop_code": "maize"}, "field_refs": ["field-a", "field-b"]},
        "point_refs": ["field-a-point", "field-b-point"],
    }).raise_for_status().json()
    return ROOT + "/studies/" + study["study_id"], item, selection


def test_qualified_date_entry_preserves_actual_day_and_exact_dataset(qualified_catalog, maize):  # noqa: F811
    """正式资格、两地块两轮任务与日期数据闭环；越窗和漏项不得产生部分回执。"""
    _, rows = qualified_catalog
    study, item, _ = _qualified_study(maize, rows)
    application = {**_application(maize, study), "auto_train": False}
    applied = maize.post(study + "/collection-application", headers=AUTH, json=application).raise_for_status().json()
    assert applied["settings_json"]["collection_timing"] == {"version": "2.0"}
    assert applied["settings_json"]["occurrence_count"] == 4
    events = _calendar(maize, study)
    assert len(events) == 4 and {row["business_date"] for row in events} == {"2025-04-01", "2025-04-04"}
    assert len({row["calendar_group_id"] for row in events}) == 4, "不同地块和日期不能合并日历卡片"
    owner = maize.app.state.gateway.identify("owner")
    studies = ResearchStudies(maize.app.state.research_runtime)
    study_id = UUID(study.rsplit("/", 1)[1])
    submission_ids = set()
    for event in events:
        assert event["task_id"] and event["status"] == "pending"
        assert event["collector_ref"] == "collector-01"
        scheduled = datetime.fromisoformat(event["scheduled_at"]).astimezone(ZoneInfo("Asia/Shanghai"))
        assert scheduled.date().isoformat() == event["business_date"]
        assert (scheduled.hour, scheduled.minute, scheduled.second, scheduled.microsecond) == (0, 0, 0, 0)
        assert event["rule"]["interval_days"] == 3
        assert event["rule"]["completion_window"] == {"duration_days": 3}
        assert event["rule"]["entry_protocol"] == "date_results_v1"
        assert all(event["rule"][key] == item[key] for key in ("item_code", "item_version", "form_code", "form_version"))
        actual = (date.fromisoformat(event["business_date"]) + timedelta(days=2)).isoformat()
        assert event["collection_window"] == {"start_date": event["business_date"], "end_date": actual}
        endpoint = study + "/collection-calendar/" + event["event_id"]
        detail = maize.get(endpoint + "/form", headers=AUTH).raise_for_status().json()
        assert set(detail["form"]["fields"]) == {"canopy_cover_point", "lai_point"}
        body = {"entry_format": "indicator_results_v1", "event_ids": detail["event_ids"], "observations": [{
            "record_ref": "qualified-date-" + event["event_id"], "observed_on": actual,
            "measurements": {"canopy_cover_point": {"value": 0.6, "unit": "fraction"},
                             "lai_point": {"value": 2.4, "unit": "m2_m2"}},
        }]}
        headers = {**AUTH, "Idempotency-Key": str(uuid4())}
        before = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
        for failure in ("outside_window", "missing_field", "timestamp_mixed_into_date", "old_result_protocol", "old_raw_protocol"):
            illegal = deepcopy(body)
            record = illegal["observations"][0]
            if failure == "outside_window":
                record["observed_on"] = (date.fromisoformat(actual) + timedelta(days=1)).isoformat()
            elif failure == "missing_field":
                record["measurements"].pop("lai_point")
            elif failure == "timestamp_mixed_into_date":
                record["observed_at"] = actual + "T09:00:00+08:00"
            else:
                record.pop("observed_on")
                record.update(observed_at=actual + "T09:00:00+08:00", evidence_refs=["old-note"])
                if failure == "old_raw_protocol":
                    illegal["entry_format"] = "legacy_raw_v1"
            response = maize.post(endpoint + "/submission", headers=headers, json=illegal)
            assert response.status_code == 422, response.text
            assert maize.get(endpoint + "/form", headers=AUTH).json()["event_ids"] == detail["event_ids"]
            assert maize.get(study + "/collection-data", headers=AUTH).json() == before
        receipt = maize.post(endpoint + "/submission", headers=headers, json=body).raise_for_status().json()
        replay = maize.post(endpoint + "/submission", headers=headers, json=body).raise_for_status().json()
        assert replay == receipt
        submission_ids.update(row["submission_id"] for row in receipt["receipts"])
        assert maize.get(endpoint + "/form", headers=AUTH).json()["event_ids"] == []
    accepted = ResearchCollectionTasks(studies).store.accepted(owner, study_id, date(2025, 4, 1), date(2025, 4, 6))
    assert {str(row["task_id"]) for row in accepted} == {event["task_id"] for event in events}
    assert all(record["observed_on"] in {"2025-04-03", "2025-04-06"} and "observed_at" not in record
               and "evidence_refs" not in record for row in accepted for record in row["records"])
    data = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    assert len(data["daily"]) == 8
    assert {row["business_date"] for row in data["daily"]} == {"2025-04-03", "2025-04-06"}
    assert {row["status"] for row in _calendar(maize, study)} == {"completed"}
    frozen = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()
    snapshot = maize.get(study + "/datasets/" + frozen["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
    observations = snapshot["observations"]["rows"]
    assert len(observations) == 4
    assert {(row["object"]["field_ref"], row["business_date"]) for row in observations} == {
        (field, actual) for field in ("field-a", "field-b") for actual in ("2025-04-03", "2025-04-06")}
    assert all(row["values"] == {"canopy_cover": 0.6, "lai": 2.4} for row in observations)
    assert set(snapshot["collection_submission_ids"]) == submission_ids


def test_unreviewed_date_plan_cannot_freeze_or_issue_tasks(qualified_catalog, maize):  # noqa: F811
    """真实待审关系仍可展示设计，但首次冻结和实施均拒绝且不留下计划或任务。"""
    engine, rows = qualified_catalog
    study, item, selection = _qualified_study(maize, rows)
    application = {**_application(maize, study), "auto_train": False}
    predicate = "item_code=:item_code AND item_version=:item_version AND catalog_key=:catalog_key"
    identity = {"item_code": item["item_code"], "item_version": item["item_version"],
                "catalog_key": "sampling_indicator:lai@1.1.0"}
    with engine.connect() as connection:
        original = dict(connection.execute(text("SELECT binding_state,review_note FROM "
            "business_collection_draft.collection_item_indicators WHERE " + predicate), identity).mappings().one())
    try:
        with engine.begin() as connection:
            connection.execute(text("UPDATE business_collection_draft.collection_item_indicators "
                "SET binding_state='source_matched' WHERE " + predicate), identity)
        [unreviewed] = [row for row in CollectionCatalogStore(engine).read([identity["catalog_key"]])
                       if all(row[key] == identity[key] for key in identity)]
        assert not unreviewed["eligible_for_new_plan"]
        resolved = maize.post("/api/v1/model-center/collection-items/resolve", json=selection).raise_for_status().json()
        assert resolved["unresolved"] == []
        [indicator] = [indicator for category in resolved["categories"] for entry in category["items"]
                       for indicator in entry["indicators"] if indicator["key"] == identity["catalog_key"]]
        assert indicator["planning_status"] == "pending_review"
        for suffix, body in (("/collection-plan", None), ("/collection-application", application)):
            denied = maize.post(study + suffix, headers=AUTH, json=body)
            assert denied.status_code == 422, denied.text
            assert "not approved for execution" in denied.json()["detail"]
        assert maize.get(study + "/collection-plan", headers=AUTH).status_code == 404
        assert maize.get(study + "/collection-application", headers=AUTH).status_code == 404
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM research_collection_tasks WHERE study_id=:study_id"),
                                      {"study_id": UUID(study.rsplit("/", 1)[1])}).scalar_one() == 0
    finally:
        with engine.begin() as connection:
            connection.execute(text("UPDATE business_collection_draft.collection_item_indicators "
                "SET binding_state=:binding_state,review_note=:review_note WHERE " + predicate), {**identity, **original})
    applied = maize.post(study + "/collection-application", headers=AUTH, json=application).raise_for_status().json()
    assert applied["settings_json"]["occurrence_count"] == 4
    assert len(_calendar(maize, study)) == 4
