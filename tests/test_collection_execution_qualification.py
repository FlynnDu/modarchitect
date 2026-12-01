# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 16:00
# @Author  : Codex
# @File    : test_collection_execution_qualification.py
"""逐条使用正式资格清单验收真实目录、任务冻结和最终值录入，不模拟批准。"""

from copy import deepcopy
from datetime import date
from itertools import product
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from psycopg.types.json import Jsonb
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

from modarchitect.collection_catalog import CollectionResolutionRequest, crop_types, resolve_collection_items
from modarchitect.collection_forms import RESULT_ENTRY, entry_form
from modarchitect.collection_tasks import CollectionSubmission, _freeze_rules, _validate_records
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.persistence.qualify_collection import qualify_collection, qualification_manifest
from modarchitect.study_calendar import automatic_rules
from modarchitect.system_inputs import input_catalog, configure_input
from test_collection_form_matrix import _value
from test_collection_tasks_api import _create_study, _actual_values, _order, maize as maize
from test_design_api import AUTH, live_design_api as live_design_api

ENTRIES = qualification_manifest()["mappings"]
INPUTS = {entry["key"]: entry for entry in input_catalog()["items"]}


@pytest.fixture(scope="module")
def qualified_catalog():
    """只在专用隔离库执行与生产相同的登记，结束恢复原有审核状态。"""
    url = os.getenv("MODARCHITECT_TEST_FORM_DATABASE_URL")
    if not url:
        pytest.skip("An isolated catalog database is required")
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as connection:
        bindings = list(connection.execute(text("SELECT binding_id,binding_state,review_note FROM business_collection_draft.collection_item_indicators")).mappings())
        items = list(connection.execute(text("SELECT item_code,item_version,state,published_at FROM business_collection_draft.collection_item_versions")).mappings())
    try:
        assert qualify_collection(engine)["qualified"] == 379
        assert qualify_collection(engine)["promoted"] == 0
        rows = [dict(row) for row in CollectionCatalogStore(engine).read()]
        assert sum(row["eligible_for_new_plan"] for row in rows) == 379
        identity = ("item_code", "catalog_key", "field_code", "unit_kind")
        current = [row for row in rows if INPUTS[row["catalog_key"]]["selectable"] and INPUTS[row["catalog_key"]]["execution"]["available"]]
        assert {tuple(row[key] for key in identity) for row in current} == {tuple(entry[key] for key in identity) for entry in ENTRIES}
        assert {row["catalog_key"] for row in current} == {key for key, entry in INPUTS.items() if entry["selectable"] and entry["execution"]["available"]}
        assert {row["crop_code"] for row in current if row["collection_kind"] == "manual"} == {crop["crop_code"] for crop in crop_types()["items"]}
        yield engine, rows
    finally:
        with engine.begin() as connection:
            connection.execute(text("UPDATE business_collection_draft.collection_item_indicators SET binding_state=:binding_state,review_note=:review_note WHERE binding_id=:binding_id"), [dict(row) for row in bindings])
            connection.execute(text("UPDATE business_collection_draft.collection_item_versions SET state=:state,published_at=:published_at WHERE item_code=:item_code AND item_version=:item_version"), [dict(row) for row in items])
        engine.dispose()


def case(row: dict, selectors: dict) -> tuple[dict, dict]:
    """用真实输入合同构造最小冻结边界，地块/点位绑定另由完整实施测试覆盖。"""
    configured = configure_input(row["catalog_key"], selectors)
    settings = {"item_code": row["item_code"], "item_version": row["item_version"], "interval_days": 1, "local_time": "09:00"}
    if row["crop_code"] == "potato" and row["catalog_key"] == "sampling_indicator:tuber_dm_kg_ha@1.1.0":
        settings["growth_stages"] = {"mode": "selected", "template_sha256": "a" * 64, "stage_codes": ["tuber_formation"]}
    plan = {"crop_code": row["crop_code"] or "potato", "variables": [configured["variable"]],
            "collection_requirements": [configured["requirement"]], "collection_plan": [settings],
            "collection_timing": {"version": "1.0", "manual_interval_days": 3}}
    study = {"context_json": {"objects": [{"object": {"crop_code": plan["crop_code"]}}],
                              "business_binding": {"sowing_date": "2025-04-01", "harvest_date": "2025-04-20"}},
             "observation_start": date(2025, 4, 1), "observation_end": date(2025, 4, 20)}
    return study, plan


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda entry: entry["item_code"] + ":" + entry["catalog_key"])
def test_every_qualified_relation_freezes_and_enforces_its_contract(qualified_catalog, entry):
    """每条准确关系及全部属性组合可生成规则，人工仅填目标字段并拒绝污染值。"""
    engine, rows = qualified_catalog
    [row] = [row for row in rows if all(row[key] == entry[key] for key in ("item_code", "catalog_key", "field_code", "unit_kind"))]
    source = INPUTS[row["catalog_key"]]
    assert source["selectable"] and source["execution"]["available"]
    properties = source["source"]["selection_schema"]["properties"]
    keys = source["source"]["selection_schema"]["required"]
    selections = [dict(zip(keys, values, strict=True)) for values in product(*(properties[key]["enum"] for key in keys))]
    for selectors in selections:
        study, plan = case(row, selectors)
        catalog = CollectionCatalogStore(engine)
        request = CollectionResolutionRequest.model_validate({"crop_code": plan["crop_code"], "indicators": [{"key": row["catalog_key"], "selectors": selectors}]})
        resolution = resolve_collection_items(rows, request)
        assert not resolution.unresolved
        [item] = [item for category in resolution.categories for item in category.items]
        assert item.indicators[0].planning_status == "selectable"
        assert item.requires_sampling_points == source["requires_sampling_points"]
        changed = {**row, "source_sha256": "0" * 64}
        assert resolve_collection_items([changed], request).unresolved[0].reason == "no_exact_mapping"
        if row["collection_kind"] != "manual":
            [rule] = automatic_rules(catalog, study, plan)
            from modarchitect.study_calendar import rule_dates

            static = source["source"]["definition"]["support"]["temporal_support"] == "static"
            assert rule["local_time"] == "02:00" and rule["interval_days"] == (None if static else 1)
            assert len(rule_dates(rule)) == (1 if static else 20)
            assert bool(rule.get("acquisition_mode") == "static_reference_v2") == static
            assert rule["requirements"] == [plan["collection_requirements"][0]["code"]]
            continue
        [rule] = _freeze_rules(catalog, study, plan)
        assert rule["form_contract"]["sha256"] == entry["form_sha256"]
        assert set(entry_form(rule)["fields"]) == {row["field_code"]}
        field = row["field_code"]
        measurement = {"value": _value(row["validation_schema"]), "unit": row["unit_code"]}
        payload = {"object": {"field_ref": "isolated-field", "season_ref": "isolated-season", "crop_code": plan["crop_code"]},
                   "point_ref": "P1" if item.requires_sampling_points else None, "variety_no": "simulated-variety",
                   "entry_format": RESULT_ENTRY, "observations": [{"record_ref": "simulated-final-value", "observed_at": "2025-04-01T09:00:00+08:00", "measurements": {field: measurement}}]}
        accepted = _validate_records(rule, date(2025, 4, 1), CollectionSubmission.model_validate(payload))
        assert accepted[0]["measurements"] == {field: measurement}
        assert "support_measurements" not in accepted[0]
        invalid_values = [None, True, "3", float("nan"), float("inf")]
        schema = row["validation_schema"]
        if "minimum" in schema:
            invalid_values.append(schema["minimum"] - 1)
        if "maximum" in schema:
            invalid_values.append(schema["maximum"] + 1)
        if "exclusiveMinimum" in schema:
            invalid_values.append(schema["exclusiveMinimum"])
        if schema["type"] == "integer":
            invalid_values.append(measurement["value"] + 0.5)
        for value in invalid_values:
            invalid = deepcopy(payload)
            invalid["observations"][0]["measurements"][field]["value"] = value
            with pytest.raises(ValueError):
                _validate_records(rule, date(2025, 4, 1), CollectionSubmission.model_validate(invalid))
        for values in ({}, {field: {**measurement, "unit": "wrong_unit"}}, {field: measurement, "unexpected": measurement}):
            invalid = deepcopy(payload)
            invalid["observations"][0]["measurements"] = values
            with pytest.raises(ValueError):
                _validate_records(rule, date(2025, 4, 1), CollectionSubmission.model_validate(invalid))


def test_automatic_unapproved_mapping_cannot_generate_tasks(qualified_catalog):
    """自动与人工沿同一审核边界；未批关系不能生成日历或下发调度。"""
    _, rows = qualified_catalog
    row = next(row for row in rows if row["catalog_key"] == "variable_source:temperature_mean_daily@1.0.0")
    study, plan = case(row, {})
    catalog = SimpleNamespace(read=lambda keys: [{**row, "eligible_for_new_plan": False, "binding_state": "source_matched"}])
    with pytest.raises(ValueError, match="not approved"):
        automatic_rules(catalog, study, plan)


@pytest.mark.parametrize("policy", ["1.0", "2.0"])
def test_static_soil_and_daily_weather_keep_distinct_tasks_and_coverage(qualified_catalog, policy):
    """真实审核目录：123天双地块仅2个静态任务，天气仍246次逐日采集。"""
    from modarchitect.study_calendar import expand_calendar, ActivateCollection

    engine, rows = qualified_catalog
    selected = [next(row for row in rows if row["catalog_key"] == "variable_source:" + code + "@1.0.0") for code in ("soil_clay", "soil_soc", "temperature_mean_daily")]
    studies_plans = [case(row, {"depth": "0-5cm", "statistic": "mean"} if index < 2 else {}) for index, row in enumerate(selected)]
    study, plan = studies_plans[0]
    plan["observation_windows"] = [{"start_month_day": "04-01", "end_month_day": "08-01"}]
    if policy == "2.0":
        plan["collection_timing"] = {"version": "2.0"}
    plan["variables"] = [data[1]["variables"][0] for data in studies_plans]
    plan["collection_requirements"] = [data[1]["collection_requirements"][0] for data in studies_plans]
    plan["collection_plan"] = list({data[1]["collection_plan"][0]["item_code"]: data[1]["collection_plan"][0] for data in studies_plans}.values())
    study["observation_end"] = date(2025, 8, 1)
    study["context_json"].update(business_context={}, geometry={})
    study["context_json"]["business_binding"]["harvest_date"] = "2025-08-01"
    study["context_json"]["objects"] = [{"object": {"field_ref": field, "crop_code": "potato", "season_ref": "isolated"}} for field in ("A", "B")]
    rules = automatic_rules(CollectionCatalogStore(engine), study, plan)
    assert all(rule["local_time"] == "02:00" for rule in rules)
    assert all(rule["interval_days"] == (None if rule.get("acquisition_mode") == "static_reference_v2" else 1) for rule in rules)
    events = expand_calendar(study, [], rules, ActivateCollection(bindings=()))
    static = [row for row in events if row["spec"]["rule"].get("acquisition_mode") == "static_reference_v2"]
    assert len(static) == 2 and len(events) - len(static) == 246
    assert all(len(row["spec"]["rule"]["requirements"]) == 2 for row in static)


def test_qualified_two_indicator_task_validates_atomically_and_freezes_dataset(qualified_catalog, maize):  # noqa: F811
    """真实审核后的双指标任务经正式API落库；漏填拒绝，补齐幂等进入封存数据集。"""
    study = _create_study(maize, ["canopy_cover"], ["lai"], points=["field-a-point", "field-b-point"],
                          indicator_versions={"canopy_cover": "1.1.0", "lai": "1.1.0"}, component_revision=2)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    [rule] = plan["rules"]
    assert set(rule["form_contract"]["fields"]) == {"canopy_cover_point", "lai_point"}
    tasks = study + "/collection-tasks"
    task = maize.post(tasks, headers=AUTH, json=_order(rule, point_ref="field-a-point")).raise_for_status().json()
    path = tasks + "/" + task["task_id"] + "/submission"
    body = {**_actual_values(canopy_cover_point=(0.6, "fraction"), lai_point=(2.4, "m2_m2")),
            "point_ref": "field-a-point", "entry_format": RESULT_ENTRY}
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    missing = deepcopy(body)
    missing["observations"][0]["measurements"].pop("lai_point")
    assert maize.post(path, headers=headers, json=missing).status_code == 422
    assert maize.get(tasks + "/" + task["task_id"], headers=AUTH).json()["status"] == "pending"
    assert maize.get(study + "/collection-data", headers=AUTH).json()["daily"] == []
    receipt = maize.post(path, headers=headers, json=body).raise_for_status().json()
    assert maize.post(path, headers=headers, json=body).json() == receipt
    data = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    assert len(data["daily"]) == 2 and all(row["submission_ids"] == [receipt["submission_id"]] for row in data["daily"])
    snapshot = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()
    maize.get(study + "/datasets/" + snapshot["dataset_snapshot_id"], headers=AUTH).raise_for_status()


def test_application_role_cannot_approve_catalog_relationships(qualified_catalog):
    """业务读写身份不能自行审批目录，拒绝后已审核合同和数量均不变。"""
    engine, _ = qualified_catalog
    app = create_engine(os.environ["MODARCHITECT_TEST_COLLECTION_DATABASE_URL"], hide_parameters=True)
    before = [dict(row) for row in CollectionCatalogStore(engine).read()]
    try:
        with pytest.raises(ProgrammingError) as rejected:
            qualify_collection(app)
        assert rejected.value.orig.sqlstate == "42501"
        assert [dict(row) for row in CollectionCatalogStore(engine).read()] == before
    finally:
        app.dispose()


@pytest.mark.parametrize("defect", ["source", "unit", "schema"])
def test_qualification_contract_drift_rolls_back_the_entire_batch(qualified_catalog, defect):
    """篡改来源时整批拒绝，不能先批准其他行再以部分成功返回。"""
    engine, _ = qualified_catalog
    predicate = "item_code='manual_obs_potato' AND catalog_key='sampling_indicator:lai@1.1.0'"
    field_predicate = "item_code='manual_obs_potato' AND field_code='lai_point'"
    with engine.connect() as connection:
        original = connection.execute(text("SELECT source_sha256 FROM business_collection_draft.collection_item_indicators WHERE " + predicate)).scalar_one()
        field = dict(connection.execute(text("SELECT unit_code,validation_schema FROM business_collection_draft.collection_item_fields WHERE " + field_predicate)).mappings().one())
    try:
        with engine.begin() as connection:
            connection.execute(text("UPDATE business_collection_draft.collection_item_indicators SET binding_state='source_matched' WHERE item_code=:item_code AND catalog_key=:catalog_key"), ENTRIES[0])
            if defect == "source":
                connection.execute(text("UPDATE business_collection_draft.collection_item_indicators SET source_sha256=:digest WHERE " + predicate), {"digest": "0" * 64})
            elif defect == "unit":
                connection.execute(text("UPDATE business_collection_draft.collection_item_fields SET unit_code='cm' WHERE " + field_predicate))
            else:
                connection.execute(text("UPDATE business_collection_draft.collection_item_fields SET validation_schema=jsonb_set(validation_schema,'{maximum}','16') WHERE " + field_predicate))
        before = [dict(row) for row in CollectionCatalogStore(engine).read()]
        with pytest.raises(ValueError, match="contract changed"):
            qualify_collection(engine)
        assert [dict(row) for row in CollectionCatalogStore(engine).read()] == before
    finally:
        with engine.begin() as connection:
            connection.execute(text("UPDATE business_collection_draft.collection_item_indicators SET source_sha256=:digest WHERE " + predicate), {"digest": original})
            connection.connection.driver_connection.execute("UPDATE business_collection_draft.collection_item_fields SET unit_code=%s,validation_schema=%s WHERE " + field_predicate,
                                                          (field["unit_code"], Jsonb(field["validation_schema"])))
        qualify_collection(engine)
