# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:43
# @Author  : Codex
# @File    : test_collection_archive_projection_matrix.py
"""逐准确人工映射执行真实低权限类型列投影，不冒充完整科研或田间验收。"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert, select

from modarchitect.collection_archives import archive_manifest, archive_profile
from modarchitect.collection_forms import RESULT_ENTRY, entry_form, freeze_form, validate_form_record
from modarchitect.collection_tasks import DateTaskObservation
from modarchitect.contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.collection_archive_store import archive_tables
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.persistence.collection_task_store import CollectionTaskStore, plans, tasks
from modarchitect.persistence.design_store import DesignStore
from modarchitect.persistence.schema import studies, versions
from modarchitect.system_inputs import input_catalog


CASES = [pytest.param(item, mapping, id=item["crop_code"] + "__" + item["profile_code"] + "__" + mapping["catalog_key"])
         for item in archive_manifest()["items"] for mapping in item["mappings"]]


@pytest.fixture(scope="module")
def projection_database():
    """专用低权限真实库保留逐项合成证据，生命周期由验收执行器统一管理。"""
    url = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated archive projection PostgreSQL test database")
    engine = create_engine(url, hide_parameters=True)
    store = DesignStore(engine)
    store.verify_runtime_role()
    now = datetime.now(timezone.utc)
    owner = VerifiedPrincipal(CompanyIdentity("archive-projection-test", 9007199254740993), "projection:" + str(uuid4()),
        "modarchitect_business_ui", "explicit_engineering_projection", now, now + timedelta(hours=2))
    rows = CollectionCatalogStore(engine).read()
    indexed = {(row["item_code"], row["item_version"], row["catalog_key"], row["field_code"], row["unit_kind"]): row for row in rows}
    entries = {row["key"]: row for row in input_catalog()["items"]}
    try:
        yield engine, store, owner, indexed, entries
    finally:
        engine.dispose()


def _synthetic_value(schema: dict) -> float:
    """按准确值域取明确工程测试值，不声称是推荐农艺值或真实采样。"""
    value = 1.0
    if "minimum" in schema:
        value = max(value, float(schema["minimum"]))
    if "exclusiveMinimum" in schema:
        value = max(value, float(schema["exclusiveMinimum"]) + 1.0)
    if "maximum" in schema:
        value = min(value, float(schema["maximum"]))
    if "exclusiveMaximum" in schema:
        value = min(value, float(schema["exclusiveMaximum"]) - 1.0)
    if schema.get("type") == "integer":
        value = float(int(value))
    return value


@pytest.mark.parametrize(("item", "mapping"), CASES)
def test_each_exact_manual_mapping_writes_real_typed_values_and_replays_receipt(projection_database, item, mapping, request):
    """经公共持久化接口验证每条映射、五业务列、原始回执重建及重试唯一性。"""
    engine, designs, owner, rows, inputs = projection_database
    profile = archive_profile(item["profile_code"])
    table = archive_tables()[item["profile_code"]]
    parent = rows[(item["parent_item_code"], item["parent_item_version"], mapping["catalog_key"], mapping["field_code"], mapping["unit_kind"])]
    source = inputs[mapping["catalog_key"]]
    business = {"name": "明确合成类型列投影验收", "provider_name": owner.company.source, "company_id": owner.company.company_id,
                "entity_id": 9223372036854775807, "entity_info_id": 9007199254740995, "site_id": 0}
    context = {"business_context": business, "crop_variety_no": "0001-PROJECTION", "evidence_kind": "engineering_simulation"}
    obj = {"field_ref": "projection-field", "season_ref": "projection-season", "crop_code": item["crop_code"]}
    indicator = {"key": mapping["catalog_key"], "field_code": mapping["field_code"], "name": source["variable"]["name"],
                 "unit": source["variable"]["unit"], "unit_kind": mapping["unit_kind"], "source_binding": source["source"]["binding"],
                 "validation_schema": parent["validation_schema"], "requirement": {"method": source["source"]["method"]}}
    rule = {**{key: item[key] for key in ("item_code", "item_version", "form_code", "form_version")},
            "rule_code": "projection_" + identity_sha256([item["item_code"], mapping["catalog_key"]])[:40],
            "unit_kind": mapping["unit_kind"], "entry_protocol": "date_results_v1", "indicators": [indicator],
            "archive": {"contract_sha256": identity_sha256({"item": item, "profile": profile})},
            "completion_window": {"duration_days": 3}, "window_start": "2026-11-10", "window_end": "2026-11-12",
            "interval_days": 3, "form_contract": freeze_form(item["form_code"], item["form_version"], mapping["unit_kind"], [parent], parent["validation_rules"])}
    form = entry_form(rule, RESULT_ENTRY)
    value = _synthetic_value(form["fields"][mapping["field_code"]]["schema"])
    measurements = {mapping["field_code"]: {"value": value, "unit": source["variable"]["unit"]}}
    validate_form_record(form, measurements, {})
    record = DateTaskObservation.model_validate({"record_ref": "explicit-engineering-record", "observed_on": "2026-11-11",
        "measurements": measurements}).model_dump(mode="json")
    record.update(entry_format=RESULT_ENTRY, entry_contract_sha256=form["sha256"])
    with designs.transaction(owner) as tx:
        design_id, _ = tx.create_design(str(uuid4()))
        version_id, study_id = uuid4(), uuid4()
        minimal = {"evidence_kind": "engineering_projection_fixture", "item": item["item_code"], "catalog_key": mapping["catalog_key"]}
        tx.connection.execute(insert(versions).values(design_id=design_id, design_version_id=version_id, revision=1,
            contract_json=minimal, contract_sha256=identity_sha256(minimal), version_name="projection-only"))
        tx.connection.execute(insert(studies).values(study_id=study_id, design_id=design_id, design_version_id=version_id,
            request_key=str(uuid4()), context_json=context, observation_start=date(2026, 11, 10), observation_end=date(2026, 11, 12)))
        plan = dict(tx.connection.execute(insert(plans).values(study_id=study_id, design_id=design_id,
            design_version_id=version_id, rules=[rule]).returning(plans)).mappings().one())
        scope = {"business_context": business, "object": obj,
                 "point_ref": None if mapping["unit_kind"] == "field_season" else "P01",
                 "variety_no": "0001-PROJECTION", "collector_ref": "projection-collector"}
        if mapping["unit_kind"] in {"plant", "quadrat"}:
            scope["sample_ref"] = "independent-sample-001"
        identity = [rule["rule_code"], obj, scope["point_ref"], "2026-11-10"]
        if "sample_ref" in scope:
            identity.append(scope["sample_ref"])
        task = dict(tx.connection.execute(insert(tasks).values(task_id=uuid4(), study_id=study_id, rule_code=rule["rule_code"],
            window_sha256=identity_sha256(identity), business_date=date(2026, 11, 10), scope=scope).returning(tasks)).mappings().one())
    store = CollectionTaskStore(designs)
    receipt = store.submit(owner, plan, task, "exact-projection", [record])
    assert store.submit(owner, plan, task, "exact-projection", [record]) == receipt
    with designs.transaction(owner) as tx:
        stored = tx.connection.execute(select(table).where(table.c.submission_id == receipt["submission_id"])).mappings().all()
        assert len(stored) == 1
        row = stored[0]
        assert row["company_id"] == 9007199254740993 and row["entity_id"] == 9223372036854775807
        assert row["entity_info_id"] == 9007199254740995 and row["site_id"] == 0 and row["crop_variety_no"] == "0001-PROJECTION"
        assert row["crop_code"] == item["crop_code"] and row["unit_kind"] == mapping["unit_kind"]
        assert row[mapping["field_code"]] == Decimal(str(value))
        assert row["point_ref"] == scope["point_ref"] and row["sample_ref"] == scope.get("sample_ref")
        assert row["observed_on"] == date(2026, 11, 11) and row["planned_date"] == date(2026, 11, 10)
        assert all(row[column["code"]] is None for column in profile["columns"] if column["code"] != mapping["field_code"])
    reread = store.submission(owner, study_id, receipt["submission_id"])
    assert reread["records"] == [record] and reread["sha256"] == identity_sha256([record])
    destination = os.getenv("MODARCHITECT_ARCHIVE_PROJECTION_EVIDENCE_DIR")
    if destination:
        identity = {**{key: item[key] for key in ("item_code", "item_version")},
                    **{key: mapping[key] for key in ("catalog_key", "field_code", "unit_kind")}}
        result = {"status": "passed", "evidence_kind": "synthetic_engineering_storage_projection", "pytest_nodeid": request.node.nodeid,
                  "mapping": identity, "storage_table": table.name, "archive_contract_sha256": rule["archive"]["contract_sha256"],
                  "submission_id": str(receipt["submission_id"]), "records_sha256": reread["sha256"],
                  "unit": source["variable"]["unit"], "typed_value": str(row[mapping["field_code"]]),
                  "checks": ["real_numeric_column", "all_five_business_columns", "exact_scale_and_sample", "actual_sampling_day",
                             "receipt_reconstruction", "idempotent_single_row", "only_selected_columns"]}
        root = Path(destination)
        root.mkdir(parents=True, exist_ok=True)
        (root / (identity_sha256(identity) + ".json")).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
