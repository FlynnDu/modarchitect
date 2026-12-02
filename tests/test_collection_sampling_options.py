# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 22:00
# @Author  : Codex
# @File    : test_collection_sampling_options.py
"""采样单元选择保持真实任务边界，跨分页不漏点，同点独立子样不合并。"""

from copy import deepcopy
from datetime import date, datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from modarchitect.collection_groups import CollectionGroups, collection_group_id


def event(study_id, point="P01", **request):
    """构造相同采集安排下的冻结事件，样本与人员保持独立。"""
    return {"event_id": uuid4(), "study_id": study_id, "kind": "manual", "business_date": date(2025, 11, 10),
            "scheduled_at": datetime(2025, 11, 9, 16, tzinfo=timezone.utc), "status": "pending", "task_id": uuid4(),
            "spec": {"collection_window": {"start_date": "2025-11-10", "end_date": "2025-11-12"},
                     "rule": {"item_code": "potato", "item_version": "1", "form_code": "form", "form_version": "2",
                              "unit_kind": "point", "display_name": "马铃薯采集"},
                     "request": {"field_ref": "F01", "point_ref": point, "sample_ref": point,
                                 "variety_no": "V1", "collector_ref": "428", **request}}}


def test_sampling_options_keep_independent_samples_and_read_all_pages(monkeypatch):
    """表单候选跨页列出真实点和子样，排除其他项、地块、窗口和日期。"""
    study_id, owner = uuid4(), object()
    selected = event(study_id)
    duplicate = deepcopy(selected)
    duplicate.update(event_id=uuid4(), status="completed")
    sub1 = event(study_id, sample_ref="plant-1")
    sub2 = event(study_id, sample_ref="plant-2", collector_ref="429")
    changed = []
    for key, value in [("item_code", "other"), ("form_version", "3")]:
        other = event(study_id)
        other["spec"]["rule"][key] = value
        changed.append(other)
    changed.append(event(study_id, field_ref="F02"))
    other = event(study_id)
    other["spec"]["collection_window"]["end_date"] = "2025-11-11"
    changed.append(other)
    other = event(study_id)
    other["business_date"] = date(2025, 11, 11)
    changed.append(other)
    rows = [selected, duplicate, sub1, sub2, *changed, *[event(study_id, "P%03d" % i) for i in range(2, 503)]]
    offsets = []

    def list_events(actual_owner, actual_study, start, end, **query):
        """验证全部分页始终在相同授权研究下查询。"""
        assert actual_owner is owner and actual_study == study_id
        assert start == end == selected["business_date"] and query["kind"] == "manual"
        offsets.append(query["offset"])
        return rows[query["offset"]:query["offset"] + query["limit"]]

    def event_view(actual_owner, row):
        """使用实时状态投影，模拟完成回执对同组多个成员的影响。"""
        assert actual_owner is owner
        return {**row, **row["spec"]["request"], "rule": row["spec"]["rule"],
                "collection_window": row["spec"]["collection_window"], "collection_group_id": collection_group_id(row)}

    store = SimpleNamespace(event=lambda *args: selected, list_events=list_events)
    groups = CollectionGroups(SimpleNamespace(store=store, event_view=event_view))
    monkeypatch.setattr(groups, "detail", lambda *args: {"can_submit": True, "event_ids": [selected["event_id"]]})
    result = groups.form_detail(owner, study_id, selected["event_id"])
    options = result["sampling_options"]
    assert offsets == [0, 500]
    assert len(options) == 504
    assert {str(item["event_id"]) for item in options}.isdisjoint(str(item["event_id"]) for item in changed)
    assert len({item["collection_group_id"] for item in options}) == 504
    assert [item["status"] for item in options if item["event_id"] == selected["event_id"]] == ["pending"]
    assert {item["sample_ref"] for item in options if item["point_ref"] == "P01"} == {"P01", "plant-1", "plant-2"}
    assert result["event_ids"] == [selected["event_id"]]


def test_group_form_api_returns_sampling_options(grouped):
    """真实API在同次联合表单中只列一次采样单元，不把其他日期列为候选。"""
    client, prefix, events = grouped
    detail = client.get(prefix + "/collection-calendar/" + events[0]["event_id"] + "/form").raise_for_status().json()
    assert len(detail["sampling_options"]) == 1
    option = detail["sampling_options"][0]
    assert option["collection_group_id"] == detail["collection_group_id"]
    assert option["point_ref"] == "P01" and option["status"] == "pending"


def test_two_points_switch_real_groups_and_submit_without_cross_writes(direct):
    """从正常实施入口下达两个点，切换后各自验收，外点成员不能代填。"""
    from test_collection_groups import HEADERS, form_payload
    from test_direct_business_application import open_calendar, preview_and_bind

    client, saved, _, body = direct
    body = deepcopy(body)
    second = deepcopy(body["sampling_points"][0])
    second.update(point_ref="P02", name="采样区域二", geometry={"type": "Point", "coordinates": [116.006, 39.006]})
    body["sampling_points"].append(second)
    for location in body["collection_locations"]:
        if location["point_refs"]:
            location["point_refs"].append("P02")
    _, payload = preview_and_bind(client, saved, body)
    for binding in payload["collection"]["bindings"]:
        if binding.get("sample_refs"):
            binding["sample_refs"] = [binding["point_ref"] + "-Q1"]
    _, prefix, events = open_calendar(client, saved, payload)
    first = next(row for row in events if row["kind"] == "manual" and row["point_ref"] == "P01")
    second = next(row for row in events if row["kind"] == "manual" and row["point_ref"] == "P02"
                  and row["business_date"] == first["business_date"] and row["rule"]["rule_code"] == first["rule"]["rule_code"])
    first_url = prefix + "/collection-calendar/" + first["event_id"]
    second_url = prefix + "/collection-calendar/" + second["event_id"]
    first_form = client.get(first_url + "/form").raise_for_status().json()
    second_form = client.get(second_url + "/form").raise_for_status().json()
    assert second["collection_group_id"] in {option["collection_group_id"] for option in first_form["sampling_options"]}
    assert first["calendar_group_id"] == second["calendar_group_id"] == first_form["calendar_group_id"] == second_form["calendar_group_id"]
    assert first["collection_group_id"] != second["collection_group_id"]
    assert all(row["calendar_group_id"] != first["calendar_group_id"] for row in events
               if row["kind"] == "manual" and row["business_date"] != first["business_date"])
    assert set(first_form["event_ids"]).isdisjoint(second_form["event_ids"])
    first_body = form_payload(first_form, first["business_date"])
    observation = first_body["observations"][0]
    observation.pop("observed_at")
    observation.pop("evidence_refs")
    observation["observed_on"] = first["business_date"]
    rejected = client.post(second_url + "/submission", headers={**HEADERS, "Idempotency-Key": str(uuid4())}, json=first_body)
    assert rejected.status_code == 422, rejected.text
    headers = {**HEADERS, "Idempotency-Key": str(uuid4())}
    client.post(first_url + "/submission", headers=headers, json=first_body).raise_for_status()
    assert client.get(first_url + "/form").json()["event_ids"] == []
    still_pending = client.get(second_url + "/form").raise_for_status().json()
    assert still_pending["event_ids"] == second_form["event_ids"] and still_pending["can_submit"]
    assert next(option for option in still_pending["sampling_options"]
                if option["collection_group_id"] == first["collection_group_id"])["status"] == "completed"
    second_body = form_payload(still_pending, second["business_date"])
    second_observation = second_body["observations"][0]
    second_observation.pop("observed_at")
    second_observation.pop("evidence_refs")
    second_observation["observed_on"] = second["business_date"]
    client.post(second_url + "/submission", headers={**HEADERS, "Idempotency-Key": str(uuid4())}, json=second_body).raise_for_status()
    assert client.get(second_url + "/form").json()["event_ids"] == []


from test_collection_groups import grouped as grouped  # noqa: E402
from test_collection_tasks_api import maize as maize  # noqa: E402
from test_design_api import live_design_api as live_design_api  # noqa: E402
from test_direct_business_application import direct as direct  # noqa: E402
from test_research_application_portal import portal as portal  # noqa: E402
