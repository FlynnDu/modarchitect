# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:14
# @Author  : Codex
# @File    : test_collection_archive_catalog.py
"""从公开目录接口验证新作业分类、准确历史选择和撤销后不回落。"""

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from importlib.resources import files
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from modarchitect.api import create_app
from modarchitect.collection_catalog import CollectionResolutionRequest, check_plan_items, plan_selection
from modarchitect.system_inputs import configure_input, input_catalog


PATH = "/api/v1/model-center/collection-items"
KEYS = ("sampling_indicator:lai@1.1.0", "sampling_indicator:irrigation_depth_daily@1.0.0",
        "sampling_indicator:soil_olsen_p_0_20cm@1.0.0")
EXPECTED = {"manual_potato_leaf_area_index", "manual_potato_irrigation_daily", "manual_potato_soil_olsen_p"}
OLD = {"item_code": "manual_obs_potato", "item_version": "2026-11-24.draft.1"}


class CapturedCatalog:
    """明确替换目录读取边界，不赋予模拟映射生产执行资格。"""

    def __init__(self, rows):
        """保留每次用例自身的目录行。"""
        self.rows = rows

    def read(self, keys=None):
        """兼容真实目录返回未匹配项的空字段哨兵语义。"""
        return deepcopy(self.rows)


@pytest.fixture
def grouped_catalog():
    """以准确输入合同提供旧聚合项与三个待验收的新作业项。"""
    manifest = json.loads(files("modarchitect.contracts").joinpath("collection-activity-archives-v1.json").read_bytes())
    entries = {row["key"]: row for row in input_catalog()["items"]}
    rows = []
    for key in KEYS:
        entry = entries[key]
        item = next(row for row in manifest["items"] if row["crop_code"] == "potato"
                    and any(mapping["catalog_key"] == key for mapping in row["mappings"]))
        mapping = next(row for row in item["mappings"] if row["catalog_key"] == key)
        common = {**mapping, "collection_kind": "manual", "crop_code": "potato", "form_code": item["form_code"],
                  "form_version": item["form_version"], "state": "published", "validation_rules": [],
                  "proposed_field_code": None, "binding_state": "approved", "eligible_for_new_plan": True,
                  "field_label": entry["variable"]["name"], "observation_scales": [entry["unit_kind"]],
                  "read_only": False, "unit_code": entry["variable"]["unit"], "unit_label": entry["variable"]["unit"],
                  "validation_schema": {"type": "number", "minimum": 0}}
        rows.append({**common, **OLD, "display_name": "马铃薯植株与块茎干物质"})
        rows.append({**common, "item_code": item["item_code"], "item_version": item["item_version"],
                     "display_name": item["display_name"]})
    with TestClient(create_app()) as client:
        client.app.state.collection_catalog = CapturedCatalog(rows)
        yield client, rows


def resolve(client, **changes):
    """公开协议载荷只选择准确键及可选历史项引用。"""
    return client.post(PATH + "/resolve", json={"crop_code": "potato", "indicators": [{"key": key} for key in KEYS], **changes})


def test_current_directory_splits_actual_work_without_ambiguous_parent(grouped_catalog):
    """同一作物三种实际工作分别出现，旧聚合行存在也不造成歧义。"""
    client, _ = grouped_catalog
    response = resolve(client)
    assert response.status_code == 200
    result = response.json()
    assert result["unresolved"] == []
    items = result["categories"][0]["items"]
    assert {row["item_code"] for row in items} == EXPECTED
    assert sorted(len(row["indicators"]) for row in items) == [1, 1, 1]
    listing = client.get(PATH, params={"crop_code": "potato"}).raise_for_status().json()
    assert {row["item_code"] for row in listing["items"]} == EXPECTED


def test_explicit_historical_refs_keep_original_group(grouped_catalog):
    """打开旧方案按准确引用展示一项，不受当前三个新项影响。"""
    client, _ = grouped_catalog
    result = resolve(client, item_refs=[OLD]).raise_for_status().json()
    assert result["unresolved"] == []
    [item] = result["categories"][0]["items"]
    assert item["item_code"] == OLD["item_code"] and len(item["indicators"]) == 3


@pytest.mark.parametrize("change", ["retired", "unapproved", "missing"])
def test_revocation_or_missing_child_never_falls_back_to_old_aggregate(grouped_catalog, change):
    """已登记归档后，撤销或缺项不能偷偷采用仍然approved的父项。"""
    client, rows = grouped_catalog
    for row in rows:
        if row["item_code"] == "manual_potato_soil_olsen_p":
            if change == "retired":
                row["state"] = "retired"
            row["eligible_for_new_plan"] = False
    if change == "missing":
        rows[:] = [row for row in rows if row["item_code"] != "manual_potato_soil_olsen_p"]
    result = resolve(client).raise_for_status().json()
    assert all(item["item_code"] != OLD["item_code"] for category in result["categories"] for item in category["items"])
    if change == "unapproved":
        soil = next(item for category in result["categories"] for item in category["items"] if item["item_code"] == "manual_potato_soil_olsen_p")
        assert soil["indicators"][0]["planning_status"] == "pending_review"
    else:
        assert {row["key"] for row in result["unresolved"]} == {KEYS[2]}


def test_catalog_not_installed_keeps_legacy_behavior(grouped_catalog):
    """仅安装软件而未登记新目录时，现有目录和解析保持可用。"""
    client, rows = grouped_catalog
    rows[:] = [row for row in rows if row["item_code"] == OLD["item_code"]]
    result = resolve(client).raise_for_status().json()
    assert result["unresolved"] == []
    assert [row["item_code"] for row in result["categories"][0]["items"]] == [OLD["item_code"]]


def test_exact_refs_reject_duplicates_and_do_not_fallback_unknown(grouped_catalog):
    """准确引用不能重复，未知版本不得改用当前映射。"""
    client, _ = grouped_catalog
    assert resolve(client, item_refs=[OLD, OLD]).status_code == 422
    result = resolve(client, item_refs=[{**OLD, "item_version": "unknown"}]).raise_for_status().json()
    assert result["categories"] == [] and len(result["unresolved"]) == 3


def test_plan_selection_supplies_refs_without_mutating_definition():
    """公共方案选择将冻结项传到解析协议，原定义及摘要输入不变。"""
    from modarchitect.system_inputs import resolve_input

    entries = {row["key"]: row for row in input_catalog()["items"]}
    entry = entries[KEYS[0]]
    plan = {"crop_code": "potato", "collection_plan": [{**OLD, "interval_days": 3}],
            "collection_requirements": [{"source": "manual", "catalog_binding": entry["source"]["binding"],
                                         "method": entry["source"]["method"], "variable_code": "lai"}]}
    original = deepcopy(plan)
    assert resolve_input(entry["source"]["binding"], entry["source"]["method"])["key"] == KEYS[0]
    assert plan_selection(plan).model_dump(mode="json")["item_refs"] == [OLD]
    assert plan == original


def test_obsolete_configured_item_keeps_plan_confirmation_error(grouped_catalog):
    """过期采集项是计划引用问题，不能误说准确LAI不适用于该作物。"""
    _, rows = grouped_catalog
    selection = CollectionResolutionRequest(crop_code="potato", indicators=[{"key": KEYS[0]}])
    with pytest.raises(ValueError, match="confirm it again"):
        check_plan_items(rows, selection, [{**OLD, "item_version": "obsolete", "interval_days": 3}])


def test_real_source_binding_error_is_not_hidden_by_plan_reference_check(grouped_catalog):
    """准确项存在时仍保留来源指纹错误诊断，不统一改成重新确认提示。"""
    _, rows = grouped_catalog
    entries = {row["key"]: row for row in input_catalog()["items"]}
    binding = {**entries[KEYS[0]]["source"]["binding"], "contract_sha256": "0" * 64}
    selection = CollectionResolutionRequest(crop_code="potato", indicators=[{"key": KEYS[0], "source_binding": binding}])
    with pytest.raises(ValueError, match="source_binding_changed"):
        check_plan_items(rows, selection, [{**OLD, "interval_days": 3}])


def _automatic_rule_case(old_kind: str, added_kind: str):
    """准确目录读取明确替身，其他来源解析、上下文生成和日历规则执行真实代码。"""
    from modarchitect.collection_archives import archive_manifest, archive_profile
    from modarchitect.contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
    from modarchitect.contracts.research.business_context import DirectStudyStart, direct_study_context

    sources = {"soil": ("variable_source:soil_clay@1.0.0", {"depth": "0-5cm", "statistic": "mean"}),
               "weather": ("variable_source:temperature_mean_daily@1.0.0", {}),
               "satellite": ("variable_source:sentinel2_ndvi_neighborhood@1.0.0", {"spatial_aggregation": "mean"})}
    inputs = {row["key"]: row for row in input_catalog()["items"]}
    configurations, items, rows = {}, {}, []
    for kind in (old_kind, added_kind):
        key, selectors = sources[kind]
        configured = configure_input(key, selectors)
        configurations[kind] = configured
        item = next(row for row in archive_manifest()["automatic_items"] if row["profile_code"] == kind)
        items[kind] = item
        mapping = next(row for row in item["mappings"] if row["catalog_key"] == key)
        entry = inputs[key]
        column = next(row for row in archive_profile(kind)["columns"] if row["code"] == mapping["field_code"])
        rows.append({**mapping, **{key: item[key] for key in ("item_code", "item_version", "display_name", "form_code", "form_version")},
            "collection_kind": kind, "crop_code": None, "state": "published", "validation_rules": [],
            "proposed_field_code": None, "binding_state": "approved", "eligible_for_new_plan": True,
            "field_label": entry["variable"]["name"], "observation_scales": [entry["unit_kind"]],
            "read_only": True, "unit_code": entry["variable"]["unit"], "unit_label": entry["variable"]["unit"],
            "validation_schema": column["schema"]})
    period = {"start_date": "2026-11-10", "end_date": "2026-11-16"}
    old = {**{key: items[old_kind][key] for key in ("item_code", "item_version")}, "enabled": True,
           "assignment": "field_manager", "interval_days": 3, "local_time": "09:00", "execution_window": period}
    added = {**{key: items[added_kind][key] for key in ("item_code", "item_version")}, "enabled": True,
             "assignment": "field_manager", "interval_days": 1, "local_time": "02:00", "execution_window": period}
    definition = {"crop_code": "potato", "variables": [configurations[old_kind]["variable"]],
                  "collection_requirements": [configurations[old_kind]["requirement"]], "collection_plan": [deepcopy(old)]}
    now = datetime.now(timezone.utc)
    owner = VerifiedPrincipal(CompanyIdentity("automatic-rule-engineering", 11), "explicit-rule-test",
        "modarchitect_business_ui", "engineering_test", now, now + timedelta(hours=1))
    body = DirectStudyStart.model_validate({"name": "明确工程规则验收", "provider_name": owner.company.source,
        "company_id": 11, "entity_id": 201, "entity_info_id": 301, "site_id": 0,
        "design_id": str(uuid4()), "design_version_id": str(uuid4()), "crop_variety_no": "SIM-POTATO",
        "sowing_date": "2026-10-01", "harvest_date": "2026-12-31",
        "geometry": {"type": "Polygon", "coordinates": [[[116, 39], [116.01, 39], [116.01, 39.01], [116, 39.01], [116, 39]]]},
        "sampling_points": [], "collection_locations": [{**{key: old[key] for key in ("item_code", "item_version")}, "point_refs": []}]})
    context = direct_study_context(owner, body, definition)
    context["evidence_kind"] = "engineering_simulation"
    study = {"study_id": uuid4(), "observation_start": date(2026, 11, 10), "observation_end": date(2026, 11, 16), "context_json": context}
    updated = deepcopy(definition)
    updated["variables"].append(configurations[added_kind]["variable"])
    updated["collection_requirements"].append(configurations[added_kind]["requirement"])
    updated["collection_plan"].append(deepcopy(added))
    changed_body = DirectStudyStart.model_validate({**body.model_dump(mode="json"), "collection_locations": [
        *body.model_dump(mode="json")["collection_locations"], {**{key: added[key] for key in ("item_code", "item_version")}, "point_refs": []}]})
    updated_context = direct_study_context(owner, changed_body, updated)
    updated_context["evidence_kind"] = "engineering_simulation"
    return CapturedCatalog(rows), study, definition, {**study, "context_json": updated_context}, updated


@pytest.mark.parametrize("added_kind", ["weather", "satellite"])
def test_legacy_soil_without_global_timing_adds_new_automatic_rule_and_expands_calendar(added_kind):
    """旧静态土壤冻结规则与事件不变；新天气/卫星有明确每日取数时刻。"""
    from modarchitect.study_calendar import ActivateCollection, automatic_rules, expand_calendar

    catalog, study, original, updated_study, updated = _automatic_rule_case("soil", added_kind)
    untouched = deepcopy(updated)
    baseline_rules = automatic_rules(catalog, study, original)
    baseline_events = expand_calendar(study, [], baseline_rules, ActivateCollection())
    rules = automatic_rules(catalog, updated_study, updated)
    events = expand_calendar(updated_study, [], rules, ActivateCollection())
    assert "collection_timing" not in original and "collection_timing" not in updated
    assert updated["collection_plan"][0] == original["collection_plan"][0]
    old_rule = next(row for row in rules if row["item_code"] == "third_party_soil")
    assert old_rule == baseline_rules[0]
    assert old_rule["acquisition_mode"] == "static_reference_v2" and old_rule["interval_days"] is None
    # 原静态合同本就一次取数；旧setting的09:00不被误称为真实静态执行时刻。
    old_events = [row for row in events if row["spec"]["rule"]["item_code"] == "third_party_soil"]
    assert old_events == baseline_events and len(old_events) == 1
    new_rule = next(row for row in rules if row["item_code"] == "third_party_" + added_kind)
    assert new_rule["interval_days"] == 1 and new_rule["local_time"] == "02:00"
    new_events = [row for row in events if row["spec"]["rule"]["item_code"] == new_rule["item_code"]]
    assert [row["business_date"] for row in new_events] == [date(2026, 11, 10) + timedelta(days=index) for index in range(7)]
    assert all(row["scheduled_at"].date() == row["business_date"] + timedelta(days=1)
               and (row["scheduled_at"].hour, row["scheduled_at"].minute) == (2, 0) for row in new_events)
    assert updated == untouched
    missing_clock = deepcopy(updated)
    missing_clock["collection_plan"][1].pop("local_time")
    with pytest.raises(ValueError, match="explicit execution time"):
        expand_calendar(updated_study, [], automatic_rules(catalog, updated_study, missing_clock), ActivateCollection())


def test_legacy_weather_custom_schedule_is_not_replaced_when_static_soil_is_added():
    """实际消费的旧每三天09:00安排保持；新增静态土壤不触发全局每日化。"""
    from modarchitect.study_calendar import ActivateCollection, automatic_rules, expand_calendar

    catalog, study, original, updated_study, updated = _automatic_rule_case("weather", "soil")
    baseline_rules = automatic_rules(catalog, study, original)
    baseline_events = expand_calendar(study, [], baseline_rules, ActivateCollection())
    rules = automatic_rules(catalog, updated_study, updated)
    events = expand_calendar(updated_study, [], rules, ActivateCollection())
    weather = next(row for row in rules if row["item_code"] == "third_party_weather")
    assert weather == baseline_rules[0] and weather["interval_days"] == 3 and weather["local_time"] == "09:00"
    weather_events = [row for row in events if row["spec"]["rule"]["item_code"] == "third_party_weather"]
    assert weather_events == baseline_events
    assert [row["business_date"] for row in weather_events] == [date(2026, 11, day) for day in (10, 13, 16)]
    assert all((row["scheduled_at"].hour, row["scheduled_at"].minute) == (9, 0) for row in weather_events)
    assert len([row for row in events if row["spec"]["rule"].get("acquisition_mode") == "static_reference_v2"]) == 1
    assert updated["collection_plan"][0] == original["collection_plan"][0] and "collection_timing" not in updated


def test_observation_design_allows_automatic_and_whole_field_items_and_rejects_superseded_manual_items(grouped_catalog):
    """2.0 无排期观察设计放行第三方自动及整田人工来源，仍拦截已被替代的旧人工采集项。"""
    _, manual_rows = grouped_catalog
    irrigation_row = next(row for row in manual_rows if row["item_code"] == "manual_potato_irrigation_daily")
    irrigation_selection = CollectionResolutionRequest(crop_code="potato", indicators=[{"key": KEYS[1]}])
    check_plan_items(
        manual_rows,
        irrigation_selection,
        [{"item_code": irrigation_row["item_code"], "item_version": irrigation_row["item_version"]}],
        observations=True,
    )

    superseded_row = next(row for row in manual_rows if row["item_code"] == "manual_potato_soil_olsen_p")
    superseded_selection = CollectionResolutionRequest(crop_code="potato", indicators=[{"key": KEYS[2]}])
    with pytest.raises(ValueError, match="current collection items"):
        check_plan_items(
            manual_rows,
            superseded_selection,
            [{"item_code": superseded_row["item_code"], "item_version": superseded_row["item_version"]}],
            observations=True,
        )

    catalog, _, _, _, updated = _automatic_rule_case("soil", "weather")
    auto_selection = plan_selection(updated)
    auto_refs = [{"item_code": row["item_code"], "item_version": row["item_version"]} for row in updated["collection_plan"]]
    check_plan_items(catalog.read([]), auto_selection, auto_refs, observations=True)

