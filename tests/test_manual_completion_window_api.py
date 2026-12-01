# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 17:49
# @Author  : Codex
# @File    : test_manual_completion_window_api.py
"""经真实隔离数据库验收全天窗口、跨月日历与回执归日。"""

from copy import deepcopy
from datetime import date, timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from openpyxl import load_workbook

from modarchitect.runtime.workspace import principal
from modarchitect.studies import ResearchStudies
from modarchitect.collection_tasks import ResearchCollectionTasks
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.drafts import draft_file
from test_collection_tasks_api import maize as maize
from test_design_api import AUTH, ROOT, live_design_api as live_design_api
from test_direct_business_application import direct as direct, preview_and_bind
from test_research_application_portal import BASE, WRITE, authorize, portal as portal
from test_collection_groups import HEADERS, form_payload


@pytest.mark.parametrize("duration", [None, 1, 3])
@pytest.mark.parametrize("channel", ["json", "date", "excel"])
@pytest.mark.parametrize("item_policy", [False, True])
def test_all_day_application_actual_date_calendar_and_replay(direct, duration, channel, item_policy):
    """一次任务多日可见，验收后共用完成状态；切片按实测日，旧配置保持不变。"""
    _all_day_application(direct, duration, channel, item_policy)


def _all_day_application(direct, duration, channel, item_policy, *, restore_current_freezer=None):
    """三种当前入口共用完整流程；专门历史夹具仅在冻结时保留原无标记规则。"""
    client, original, _, body = direct
    plan = deepcopy(original["configuration"]["definition"])
    plan["observation_windows"] = [{"start_month_day": "04-30", "end_month_day": "05-07"}]
    if item_policy:
        plan["collection_timing"] = {"version": "2.0"}
    directory = client.get(BASE + "/plans/" + original["design_id"]).raise_for_status().json()["collection"]["categories"]
    manual = {item["item_code"] for category in directory for item in category["items"] if not item["is_automatic"]}
    for item in plan["collection_plan"]:
        item.pop("execution_window", None)
        if item["item_code"] in manual:
            item.update(local_time=None, interval_days=3, completion_window={"duration_days": duration})
            item.pop("frequency_mode", None)
    saved = client.post("/api/v1/workspace/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={"definition": plan}).raise_for_status().json()
    reopened = client.get("/api/v1/workspace/plans/" + saved["design_id"]).raise_for_status().json()
    if item_policy:
        assert reopened["configuration"]["definition"]["collection_timing"] == {"version": "2.0"}
    assert all("frequency_mode" not in item for item in reopened["configuration"]["definition"]["collection_plan"] if item["item_code"] in manual)
    version = client.post("/api/v1/workspace/plans/" + saved["design_id"] + "/publish", headers=WRITE, json={"expected_revision": saved["revision"]}).raise_for_status().json()
    body = {**body, "design_id": saved["design_id"], "design_version_id": version["design_version_id"]}
    required, payload = preview_and_bind(client, saved, body)
    assert all(rule["completion_window"]["duration_days"] == duration for rule in required["manual_rules"])
    assert all(rule.get("entry_protocol") == (None if channel == "legacy" else "date_results_v1") for rule in required["manual_rules"])
    if item_policy:
        assert all(rule["interval_days"] == 3 for rule in required["manual_rules"])
    assert all("local_time" not in binding for binding in payload["collection"]["bindings"])
    path = BASE + "/plans/" + saved["design_id"]
    preview = client.post(path + "/collection-preview", headers=WRITE, json=payload).raise_for_status().json()
    first = next(row for row in preview["items"] if row["kind"] == "manual")
    actual = (date(2025, 4, 30) + timedelta(days=(duration or 1) - 1)).isoformat()
    assert first["collection_window"] == {"start_date": "2025-04-30", "end_date": actual}
    assert first["scheduled_at"].endswith("T00:00:00+08:00")
    assert len(required["objects"]) == 1, "直接业务预览的地块身份在上下文中固定"
    next_task = next(row for row in preview["items"] if row["business_date"] == "2025-05-03"
                     and all(row[key] == first[key] for key in ("kind", "rule_code", "item_code", "item_version", "point_ref", "sample_ref", "collector_ref")))
    assert first["collection_window"]["end_date"] < next_task["collection_window"]["start_date"]
    assert next_task["collection_window"]["start_date"] == "2025-05-03"
    applied = client.post(path + "/activate", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=payload).raise_for_status().json()
    if restore_current_freezer is not None:
        restore_current_freezer()
    study_id = applied["study"]["study_id"]
    owner = principal(client.cookies.get("modarchitect_workspace"))
    ticket = client.post(BASE + "/studies/" + study_id + "/open", headers=WRITE).raise_for_status().json()["ticket"]
    client.post("/api/v1/collection-workspace/sessions", headers=HEADERS, json={"ticket": ticket}).raise_for_status()
    prefix = "/api/v1/collection-workspace/studies/" + study_id
    events = client.get(prefix + "/collection-calendar?start_date=" + actual + "&end_date=" + actual + "&limit=200").raise_for_status().json()["items"]
    event = next(row for row in events if row["kind"] == "manual" and row["business_date"] == "2025-04-30")
    url = prefix + "/collection-calendar/" + event["event_id"]
    detail = client.get(url + "/form").raise_for_status().json()
    submission = form_payload(detail, actual)
    if channel != "legacy":
        observation = submission["observations"][0]
        observation.pop("observed_at")
        observation.pop("evidence_refs")
        observation["observed_on"] = actual
    headers = {**HEADERS, "Idempotency-Key": str(uuid4())}
    illegal = deepcopy(submission)
    illegal["observations"][0]["observed_at" if channel == "legacy" else "observed_on"] = (
        "2025-05-03T09:00:00+08:00" if channel == "legacy" else "2025-05-03")
    assert client.post(url + "/submission", headers=headers, json=illegal).status_code == 422
    if duration == 3 and channel == "json":
        following = client.get(prefix + "/collection-calendar?start_date=2025-05-03&end_date=2025-05-03&limit=200").raise_for_status().json()["items"]
        assert not any(row["event_id"] == event["event_id"] for row in following), "新任务开始日不能仍出现上一任务窗口"
        later = next(row for row in following if row["kind"] == "manual" and row["business_date"] == "2025-05-03"
                     and row["rule"]["rule_code"] == event["rule"]["rule_code"]
                     and all(row[key] == event[key] for key in ("field_ref", "point_ref", "collector_ref")))
        later_url = prefix + "/collection-calendar/" + later["event_id"]
        later_detail = client.get(later_url + "/form").raise_for_status().json()
        later_body = form_payload(later_detail, "2025-05-03")
        later_observation = later_body["observations"][0]
        later_observation.pop("observed_at")
        later_observation.pop("evidence_refs")
        later_observation["observed_on"] = "2025-05-03"
        accepted = client.post(later_url + "/submission", headers={**HEADERS, "Idempotency-Key": str(uuid4())},
                               json=later_body)
        assert accepted.status_code == 200, accepted.text
    if channel in {"json", "date", "legacy"}:
        receipt = client.post(url + "/submission", headers=headers, json=submission).raise_for_status().json()
        assert client.post(url + "/submission", headers=headers, json=submission).json() == receipt
    else:
        workbook = load_workbook(BytesIO(client.get(prefix + "/collection-import/group-template").raise_for_status().content))
        sheet = workbook["采集填报"]
        keys = [cell.value for cell in sheet[1]]
        for number in range(3, sheet.max_row + 1):
            row_id = sheet.cell(number, keys.index("event_id") + 1).value
            own = client.get(prefix + "/collection-calendar/" + row_id + "/form").raise_for_status().json()
            if own["collection_group_id"] != detail["collection_group_id"]:
                continue
            record = form_payload(own, actual)["observations"][0]
            for code, value in record["measurements"].items():
                sheet.cell(number, keys.index("value:" + code) + 1).value = value["value"]
            for code, value in record["context"].items():
                sheet.cell(number, keys.index("value:" + code) + 1).value = value
            sheet.cell(number, keys.index("observed_on") + 1).value = actual
            break
        else:
            pytest.fail("The issued group must be present in its backfill workbook")
        output = BytesIO()
        workbook.save(output)
        content = output.getvalue()
        excel_headers = {**HEADERS, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
        upload = prefix + "/collection-import/groups"
        checked = client.post(upload + "?preview=true", headers=excel_headers, content=content).raise_for_status().json()
        assert checked["tasks"] and client.get(url + "/form").json()["event_ids"]
        receipt = client.post(upload + "?preview=false", headers=excel_headers, content=content).raise_for_status().json()
        assert client.post(upload + "?preview=false", headers=excel_headers, content=content).json() == receipt
    changed = deepcopy(submission)
    changed["observations"][0]["record_ref"] = "conflicting-record"
    assert client.post(url + "/submission", headers=headers, json=changed).status_code == 409
    assert client.get(url + "/form").json()["event_ids"] == []
    studies = ResearchStudies(client.app.state.research_runtime)
    if channel != "legacy":
        accepted = ResearchCollectionTasks(studies).store.accepted(owner, UUID(study_id), date.fromisoformat(actual), date.fromisoformat(actual))
        stored_records = {str(row["task_id"]): row["records"] for row in accepted}
        for member in detail["members"]:
            records = stored_records[member["task_id"]]
            assert records and all(record["observed_on"] == actual for record in records)
            assert all("observed_at" not in record and "evidence_refs" not in record for record in records)
    else:
        service = ResearchCollectionTasks(studies)
        plan_before = deepcopy(service.plan(owner, UUID(study_id)))
        assert all("entry_protocol" not in rule for rule in plan_before["rules"])
        receipt_before = {}
        for member in detail["members"]:
            _, reference = service.store.task(owner, UUID(study_id), UUID(member["task_id"]))
            stored = service.store.submission(owner, UUID(study_id), reference["submission_id"])
            assert stored["sha256"] == identity_sha256(stored["records"])
            assert all(record["observed_at"] == submission["observations"][0]["observed_at"]
                       and record["evidence_refs"] == submission["observations"][0]["evidence_refs"]
                       and "observed_on" not in record for record in stored["records"])
            receipt_before[reference["submission_id"]] = deepcopy(stored)
        assert client.post(url + "/submission", headers=headers, json=submission).raise_for_status().json() == receipt
        assert service.plan(owner, UUID(study_id)) == plan_before
        for submission_id, stored in receipt_before.items():
            assert service.store.submission(owner, UUID(study_id), submission_id) == stored
    data = studies.collection_data(owner, UUID(study_id), date.fromisoformat(actual), date.fromisoformat(actual))
    assert data["daily"] and {row["business_date"] for row in data["daily"]} == {actual}
    if duration and duration > 1:
        assert studies.collection_data(owner, UUID(study_id), date(2025, 4, 30), date(2025, 4, 30))["daily"] == []
    calendar = client.get(prefix + "/collection-calendar?start_date=2025-04-30&end_date=2025-05-02&limit=200").json()["items"]
    assert all(row["status"] == "completed" for row in calendar if row.get("collection_group_id") == event["collection_group_id"])
    assert original["configuration"]["definition"].get("observation_windows") is None


def test_historical_window_without_protocol_keeps_timestamp_receipt_and_hash(direct, monkeypatch):
    """准确构造旧无标记窗口，恢复当前实现后仍按原时刻/证据和摘要回读重放。"""
    import modarchitect.collection_tasks as tasks
    import modarchitect.study_loop as loop

    current = tasks._freeze_rules

    def old_freezer(*args, **kwargs):
        """只在历史创建阶段生成旧格式，不改库内已冻结规则和回执。"""
        rules = current(*args, **kwargs)
        for rule in rules:
            rule.pop("entry_protocol", None)
            schedule = {key: value for key, value in rule.items() if key not in {"rule_code", "indicators", "form_contract"}}
            rule["rule_code"] = "manual_" + identity_sha256(schedule)
        return rules

    with monkeypatch.context() as historical:
        historical.setattr(tasks, "_freeze_rules", old_freezer)
        historical.setattr(loop, "_freeze_rules", old_freezer)
        _all_day_application(direct, 3, "legacy", True, restore_current_freezer=historical.undo)


@pytest.mark.parametrize("channel", ["workspace", "business"])
def test_fixed_interval_save_boundaries_and_invalid_requests_leave_no_records(portal, channel):
    """两条实际保存入口验收省略模式、窗口上限、幂等及非法输入无落地。"""
    client, original, _, grant = portal
    authorize(client, grant)
    directory = client.get(BASE + "/plans/" + original["design_id"]).raise_for_status().json()["collection"]["categories"]
    manual = {item["item_code"] for category in directory for item in category["items"] if not item["is_automatic"]}
    assert manual
    plan = deepcopy(original["configuration"]["definition"])
    plan["observation_windows"] = [{"start_month_day": "04-01", "end_month_day": "04-20"}]
    plan["collection_timing"] = {"version": "2.0"}
    for setting in plan["collection_plan"]:
        setting.pop("execution_window", None)
        if setting["item_code"] in manual:
            setting.pop("frequency_mode", None)
            setting.update(interval_days=3, local_time=None, completion_window={"duration_days": 3})
    endpoint = "/api/v1/workspace/plans" if channel == "workspace" else ROOT + "/design-saves"
    headers = WRITE if channel == "workspace" else AUTH
    listing = "/api/v1/workspace/research-plans?limit=100" if channel == "workspace" else ROOT + "/design-drafts"
    read_prefix = "/api/v1/workspace/plans/" if channel == "workspace" else ROOT + "/design-drafts/"

    def save(definition, key):
        """不绕过HTTP合同，原始值经同一真实持久化入口校验。"""
        payload = {"definition": definition} if channel == "workspace" else {"configuration": draft_file(definition)}
        return client.post(endpoint, headers={**headers, "Idempotency-Key": key}, json=payload)

    for duration in (None, 1, 3):
        valid = deepcopy(plan)
        for setting in valid["collection_plan"]:
            if setting["item_code"] in manual:
                setting["completion_window"]["duration_days"] = duration
        key = str(uuid4())
        response = save(valid, key)
        assert response.status_code in {200, 201}, response.text
        saved = response.json()
        assert save(valid, key).json() == saved
        reopened = client.get(read_prefix + saved["design_id"], headers=headers).raise_for_status().json()
        assert reopened["configuration"]["definition"]["collection_plan"] == valid["collection_plan"]
        if channel == "business":
            assert client.get(endpoint + "/" + key, headers=headers).raise_for_status().json() == saved
    before = {row["design_id"] for row in client.get(listing, headers=headers).raise_for_status().json()["items"]}
    invalid_settings = [
        {"interval_days": 3, "completion_window": {"duration_days": 4}},
        {"interval_days": 1, "completion_window": {"duration_days": 2}},
        {"interval_days": None},
        {"frequency_mode": "event", "interval_days": None},
        {"frequency_mode": "inherit", "interval_days": None},
        *({"interval_days": value} for value in (0, -1, 367, True, 1.5, "3")),
        *({"completion_window": {"duration_days": value}} for value in (0, -1, 367, True, 1.5, "3")),
    ]
    for changed in invalid_settings:
        invalid = deepcopy(plan)
        next(row for row in invalid["collection_plan"] if row["item_code"] in manual).update(changed)
        key = str(uuid4())
        rejected = save(invalid, key)
        assert rejected.status_code == 422, (changed, rejected.text)
        if channel == "business":
            assert client.get(endpoint + "/" + key, headers=headers).status_code == 404
    after = {row["design_id"] for row in client.get(listing, headers=headers).raise_for_status().json()["items"]}
    assert after == before
    old = client.get("/api/v1/workspace/plans/" + original["design_id"]).raise_for_status().json()
    assert old["configuration_sha256"] == original["configuration_sha256"]
