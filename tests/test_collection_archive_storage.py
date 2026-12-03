# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:26
# @Author  : Codex
# @File    : test_collection_archive_storage.py
"""以真实低权限PostgreSQL核验类型列、原始业务身份、原子回执和强制隔离。"""

from copy import deepcopy
import base64
from datetime import date, datetime, timedelta, timezone
import os
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, insert, select, text
from sqlalchemy.exc import DBAPIError

from modarchitect.collection_archives import archive_manifest, archive_profile
from modarchitect.contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.collection_archive_store import archive_tables, persist_manual_archive, read_manual_archive
from modarchitect.persistence.collection_task_store import CollectionTaskStore, plans, tasks, submissions
from modarchitect.persistence.design_store import DesignConflict, DesignStore
from modarchitect.persistence.schema import studies, versions
from modarchitect.persistence.source_store import SourceStore, acquisitions, snapshots, dispatch
from modarchitect.input_sources.contracts import AcquisitionRequest, SourceSnapshot, adapter_identity, source_registration
from modarchitect.system_inputs import configure_input, resolve_input
from modarchitect.collection_tasks import CollectionSubmission, _validate_records


def test_archive_metadata_has_real_values_and_all_original_business_columns():
    """五业务字段是实际非空列，所有测量字段保持可选，56类共享同一元数据。"""
    manifest = archive_manifest()
    tables = archive_tables()
    assert len(archive_tables("2026-12-02.1")) == 56
    assert len(archive_tables("2026-12-02.2")) == 32
    assert len(archive_tables("2026-12-03.1")) == 30
    assert len(tables) == 67
    for profile in (*manifest["profiles"], *manifest["automatic_profiles"]):
        table = tables[profile["code"]]
        assert table.name == profile["storage_table"]
        assert all(not table.c[field].nullable for field in ("company_id", "entity_id", "entity_info_id", "site_id", "crop_variety_no"))
        assert all(table.c[field["code"]].nullable for field in profile["columns"])


def test_unknown_marked_manual_archive_never_falls_back_to_legacy_json():
    """带准确新归档标记却缺失版本时，读写都不能静默采用旧JSON路径。"""
    item = archive_manifest()["items"][0]
    rule = {"item_code": item["item_code"], "item_version": "unknown-future-version", "archive": {"contract_sha256": "a" * 64}}
    with pytest.raises(DesignConflict, match="contract is unavailable"):
        read_manual_archive(None, rule, {}, {"records": []})
    with pytest.raises(DesignConflict, match="contract is unavailable"):
        persist_manual_archive(None, rule, {}, {"records": []})
    rule.pop("archive")
    assert read_manual_archive(None, rule, {}, {"records": []}) == []


@pytest.fixture
def archive_case():
    """专用真实库使用低权限应用连接，准备不冒称农业实测的准确冻结任务。"""
    url = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated archive PostgreSQL database")
    engine = create_engine(url, hide_parameters=True)
    store = DesignStore(engine)
    store.verify_runtime_role()
    stamp = datetime.now(timezone.utc)
    owner = VerifiedPrincipal(CompanyIdentity("archive-test", 9007199254740993), "archive:" + str(uuid4()),
        "modarchitect_business_ui", "engineering_test", stamp, stamp + timedelta(hours=1))
    item = next(item for item in archive_manifest()["items"] if item["crop_code"] == "potato" and any(
        row["catalog_key"] == "sampling_indicator:lai@1.1.0" for row in item["mappings"]))
    mapping = next(row for row in item["mappings"] if row["catalog_key"] == "sampling_indicator:lai@1.1.0")
    profile = archive_profile(item["profile_code"])
    field = next(row for row in profile["columns"] if row["code"] == mapping["field_code"])
    configured = configure_input(mapping["catalog_key"], {})
    business = {"name": "明确合成工程归档", "provider_name": owner.company.source, "company_id": owner.company.company_id,
        "entity_id": 9223372036854775807, "entity_info_id": 9007199254740995, "site_id": 0}
    context = {"business_context": business, "crop_variety_no": "0001-A", "evidence_kind": "engineering_simulation"}
    rule = {**{key: item[key] for key in ("item_code", "item_version", "form_code", "form_version")},
        "rule_code": "manual_archive_test", "unit_kind": "point", "entry_protocol": "date_results_v1",
        "window_start": "2026-11-10", "window_end": "2026-11-12", "interval_days": 3,
        "completion_window": {"duration_days": 3},
        "archive": {"contract_sha256": identity_sha256({"item": item, "profile": profile})},
        "indicators": [{"field_code": field["code"], "unit": field["unit"], "name": field["name"],
            "validation_schema": field["schema"], "variable": configured["variable"], "requirement": configured["requirement"]}]}
    with store.transaction(owner) as tx:
        design_id, _ = tx.create_design(str(uuid4()))
        version_id, study_id = uuid4(), uuid4()
        tx.connection.execute(insert(versions).values(design_id=design_id, design_version_id=version_id,
            revision=1, contract_json={"test": "explicit engineering"}, contract_sha256="a" * 64, version_name="archive-test"))
        tx.connection.execute(insert(studies).values(study_id=study_id, design_id=design_id, design_version_id=version_id,
            request_key=str(uuid4()), context_json=context, observation_start=date(2026, 11, 10), observation_end=date(2026, 11, 12)))
        plan = dict(tx.connection.execute(insert(plans).values(study_id=study_id, design_id=design_id,
            design_version_id=version_id, rules=[rule]).returning(plans)).mappings().one())
        task_rows = []
        for index in range(2):
            scope = {"business_context": business, "object": {"field_ref": "field-original", "season_ref": "season-original", "crop_code": "potato"},
                "point_ref": "P%s" % index, "variety_no": "0001-A", "collector_ref": "collector-1"}
            identity = identity_sha256([rule["rule_code"], scope["object"], scope["point_ref"], "2026-11-10"])
            task_rows.append(dict(tx.connection.execute(insert(tasks).values(task_id=uuid4(), study_id=study_id,
                rule_code=rule["rule_code"], window_sha256=identity, business_date=date(2026, 11, 10), scope=scope).returning(tasks)).mappings().one()))
    record = {"record_ref": "original-record", "observed_on": "2026-11-11", "entry_format": "indicator_results_v1",
        "entry_contract_sha256": "b" * 64, "measurements": {field["code"]: {"value": 2.5, "unit": field["unit"]}}}
    yield {"engine": engine, "design_store": store, "store": CollectionTaskStore(store), "owner": owner,
        "plan": plan, "rule": rule, "tasks": task_rows, "record": record, "table": archive_tables()[item["profile_code"]], "field": field}
    engine.dispose()


def _count(case, relation) -> int:
    """用独立低权限事务读取真实持久化行数，不复用写入结果缓存。"""
    with case["design_store"].transaction(case["owner"]) as tx:
        return len(tx.connection.execute(select(relation).where(relation.c.study_id == case["plan"]["study_id"])).all())


@pytest.mark.parametrize("number", [0, 0.0, -0.0, 1, 1.0, 2.5])
def test_manual_archive_preserves_bigint_values_and_reconstructs_receipt(archive_case, number):
    """成功值确实进入类型列，高位原ID、零值site和文本品种原样回读。"""
    case = archive_case
    case["record"]["measurements"][case["field"]["code"]]["value"] = number
    # 该存储interface接收领域验收后的记录；准备仍调用真实共享校验，不复制规范化规则。
    raw = {key: value for key, value in case["record"].items() if key not in {"entry_format", "entry_contract_sha256"}}
    scope = case["tasks"][0]["scope"]
    body = CollectionSubmission.model_validate({"object": scope["object"], "point_ref": scope["point_ref"],
        "variety_no": scope["variety_no"], "entry_format": "indicator_results_v1", "observations": [raw]})
    case["record"] = _validate_records(case["rule"], case["tasks"][0]["business_date"], body)[0]
    receipt = case["store"].submit(case["owner"], case["plan"], case["tasks"][0], "same-key", [case["record"]])
    with case["design_store"].transaction(case["owner"]) as tx:
        row = tx.connection.execute(select(case["table"]).where(case["table"].c.submission_id == receipt["submission_id"])).mappings().one()
        assert row["company_id"] == 9007199254740993 and row["entity_id"] == 9223372036854775807
        assert row["entity_info_id"] == 9007199254740995 and row["site_id"] == 0
        assert row["crop_variety_no"] == "0001-A"
        assert row[case["field"]["code"]] == number
        assert row["planned_date"] == date(2026, 11, 10) and row["observed_on"] == date(2026, 11, 11)
    original = deepcopy(receipt)
    assert case["store"].submit(case["owner"], case["plan"], case["tasks"][0], "same-key", [case["record"]]) == original
    assert _count(case, case["table"]) == 1
    reread = case["store"].submission(case["owner"], case["plan"]["study_id"], receipt["submission_id"])
    assert reread["records"] == [case["record"]] and reread["sha256"] == identity_sha256([case["record"]])
    changed = deepcopy(case["record"])
    changed["measurements"][case["field"]["code"]]["value"] = 3.0
    with pytest.raises(DesignConflict):
        case["store"].submit(case["owner"], case["plan"], case["tasks"][0], "same-key", [changed])
    assert _count(case, case["table"]) == 1


def test_preview_and_real_database_failure_never_partially_archive(archive_case):
    """预检无写入，第二成员的真实数据库拒绝回滚第一成员回执及类型行。"""
    case = archive_case
    entries = [(task, "batch-key", [case["record"]]) for task in case["tasks"]]
    assert case["store"].submit_many(case["owner"], case["plan"], entries, preview=True) == []
    assert _count(case, submissions) == _count(case, case["table"]) == 0
    bad = deepcopy(case["record"])
    bad["measurements"][case["field"]["code"]]["unit"] = "incorrect-unit"
    with pytest.raises(DBAPIError, match="unit differs"):
        case["store"].submit_many(case["owner"], case["plan"], [entries[0], (case["tasks"][1], "batch-key", [bad])])
    assert _count(case, submissions) == _count(case, case["table"]) == 0
    assert len(case["store"].submit_many(case["owner"], case["plan"], entries)) == 2
    assert _count(case, submissions) == _count(case, case["table"]) == 2


@pytest.mark.parametrize("field", ["company_id", "entity_id", "entity_info_id", "site_id", "crop_variety_no", "value", "observed_on"])
def test_database_rejects_forged_typed_context_or_value(archive_case, field):
    """同租户直接SQL也不能替换冻结业务身份、真实日期或已验收测量值。"""
    case = archive_case
    receipt = case["store"].submit(case["owner"], case["plan"], case["tasks"][0], "original", [case["record"]])
    with case["design_store"].transaction(case["owner"]) as tx:
        row = dict(tx.connection.execute(select(case["table"]).where(case["table"].c.submission_id == receipt["submission_id"])).mappings().one())
    row["archive_id"] = uuid4()
    if field == "value":
        row[case["field"]["code"]] = 99
    else:
        row[field] = date(2026, 11, 12) if field == "observed_on" else "wrong-variety" if field == "crop_variety_no" else 17
    with pytest.raises(DBAPIError, match="archive"):
        with case["design_store"].transaction(case["owner"]) as tx:
            tx.connection.execute(insert(case["table"]).values(**row))
    assert _count(case, case["table"]) == 1


def test_archive_tables_enforce_rls_and_no_mutation_privileges(archive_case):
    """真实应用身份无UPDATE/DELETE，另一主体无行，所有56表强制RLS。"""
    case = archive_case
    case["store"].submit(case["owner"], case["plan"], case["tasks"][0], "original", [case["record"]])
    with case["design_store"].transaction(case["owner"]) as tx:
        for table in archive_tables().values():
            flags = tx.connection.execute(text("SELECT relrowsecurity,relforcerowsecurity FROM pg_class WHERE oid=CAST(:name AS regclass)"), {"name": table.name}).one()
            assert flags == (True, True)
            privileges = tx.connection.execute(text("SELECT has_table_privilege(current_user,:name,'UPDATE'),has_table_privilege(current_user,:name,'DELETE')"), {"name": table.name}).one()
            assert privileges == (False, False)
    other = deepcopy(case["owner"])
    object.__setattr__(other, "subject", "other-archive-owner")
    with case["design_store"].transaction(other) as tx:
        assert tx.connection.execute(select(case["table"])).all() == []
    with case["design_store"].transaction(case["owner"]) as tx:
        original = dict(tx.connection.execute(select(case["table"]).where(case["table"].c.study_id == case["plan"]["study_id"])).mappings().one())
    with pytest.raises(DBAPIError):
        with case["design_store"].transaction(other) as tx:
            tx.connection.execute(insert(case["table"]).values(**original))
    with case["engine"].connect() as connection:
        assert connection.execute(select(case["table"])).all() == []


def _source_case(case, kind, *, bound=True, source_value=None):
    """只构造明确工程源资料，执行真实完成验收与数据库归档，不替换持久化。"""
    codes = {"weather": "temperature_mean_daily", "soil": "soil_clay", "satellite": "sentinel2_ndvi_neighborhood"}
    selectors = {"soil": {"depth": "0-5cm", "statistic": "mean"}, "satellite": {"spatial_aggregation": "mean"}}.get(kind, {})
    configured = configure_input("variable_source:%s@1.0.0" % codes[kind], selectors)
    binding = configured["requirement"]["catalog_binding"]
    entry = resolve_input(binding)
    adapter = adapter_identity(source_registration(binding))
    obj = {"field_ref": "field-original", "season_ref": "season-original", "crop_code": "potato"}
    request = {"expected_revision": 1, "object": obj, "start_date": "2026-11-10", "end_date": "2026-11-12",
        "reference_point": {"latitude": 39.0, "longitude": 116.0}}
    if kind == "soil":
        request.update(end_date="2026-11-10", reference_windows=[{"start_date": "2026-11-10", "end_date": "2026-11-12"}])
    request = AcquisitionRequest.model_validate(request).model_dump(mode="json")
    payload = {"format": "input_acquisition_v1", "request": request, "items": [{"entry": entry, "binding": binding, "adapter": adapter}]}
    column = {"code": codes[kind], "name": entry["variable"]["name"], "unit": entry["variable"]["unit"], "value_kind": "estimated"}
    support = {**deepcopy(entry["source"]["definition"]["support"]), "requested_point": request["reference_point"]}
    quality = {"complete": True}
    days = ["2026-11-10", "2026-11-12"] if kind == "satellite" else ["2026-11-10", "2026-11-11", "2026-11-12"]
    if kind == "satellite":
        source_field = entry["source"]["definition"]["field_code"]
        support["scene_records"] = [{"business_date": day, "valid_pixel_counts": {source_field: 9}, "total_pixels": 9} for day in days]
        quality.update(coverage="actual_clear_scene_dates", spatial_aggregation="mean", valid_pixel_fraction={day: 1.0 for day in days})
    body = b'explicit engineering source fixture'
    raw = {"format": "static_source_snapshot_v2" if kind == "soil" else "source_snapshot_v1", "binding": binding,
        "adapter": adapter, "request": request, "support": support, "quality": quality,
        "acquired_at": "2026-12-02T00:00:00+00:00", "evidence": [{"body_base64": base64.b64encode(body).decode(), "sha256": sha256(body).hexdigest()}]}
    value = (20.0 if kind in {"weather", "soil"} else 0.5) if source_value is None else source_value
    if kind == "soil":
        raw.update(observations=None, static_record={"column": column, "value": value})
    else:
        raw["observations"] = {"columns": [column], "rows": [{"object": obj, "business_date": day, "values": {codes[kind]: value}} for day in days], "source_sha256": []}
    raw = SourceSnapshot.model_validate(raw).model_dump(mode="json")
    identity, attempt = uuid4(), uuid4()
    now = datetime.now(timezone.utc)
    with case["design_store"].transaction(case["owner"]) as tx:
        tx.connection.execute(insert(acquisitions).values(acquisition_id=identity, design_id=case["plan"]["design_id"],
            study_id=case["plan"]["study_id"] if bound else None, request_key=str(uuid4()), request_sha256=identity_sha256(request),
            input_json=payload, input_sha256=identity_sha256(payload), status="running", attempt_id=attempt,
            lease_until=now + timedelta(minutes=5), created_at=now, updated_at=now))
        tx.connection.execute(insert(dispatch).values(acquisition_id=identity, owner_json={"source": case["owner"].company.source,
            "company_id": case["owner"].company.company_id, "subject": case["owner"].subject}, dispatch_token="engineering-token-" * 4, status="submitted"))
    return SourceStore(case["design_store"]), identity, attempt, {"snapshots": [raw]}, value, days


@pytest.mark.parametrize("kind", ["weather", "soil", "satellite"])
def test_source_complete_archives_exact_dated_static_and_scene_values(archive_case, kind):
    """三类真实事务归档；静态一次无伪造日值，卫星只存稀疏场景日期。"""
    case = archive_case
    source, identity, attempt, result, value, days = _source_case(case, kind)
    completed = source.complete(identity, attempt, result, None)
    assert completed["status"] == "succeeded"
    assert source.complete(identity, attempt, result, None) == completed
    evidence = source.read_snapshot(case["owner"], completed["snapshot_ids"][0])
    assert evidence["sha256"] == identity_sha256(evidence["snapshot"])
    assert source.resolve(case["owner"], [UUID(completed["snapshot_ids"][0])], study_id=case["plan"]["study_id"])[0] == evidence
    table = archive_tables()[kind]
    with case["design_store"].transaction(case["owner"]) as tx:
        actual = tx.connection.execute(select(table).where(table.c.acquisition_id == identity).order_by(table.c.record_index)).mappings().all()
        assert len(actual) == (1 if kind == "soil" else len(days))
        assert all(row["company_id"] == 9007199254740993 and row["site_id"] == 0 and row["crop_variety_no"] == "0001-A" for row in actual)
        assert all(row["task_id"] is None and row["submission_id"] is None for row in actual)
        if kind == "soil":
            assert actual[0]["observed_on"] is None and len(actual[0]["reference_windows"]) == 1
            assert actual[0]["soil_clay"] == value
        else:
            assert [row["observed_on"].isoformat() for row in actual] == days
            assert all(row["temperature_mean_daily" if kind == "weather" else "sentinel2_ndvi_neighborhood"] == value for row in actual)


def test_unbound_source_preserves_original_snapshot_without_guessing_business_ids(archive_case):
    """旧未绑定来源继续保存原快照，不从主体公司或对象哈希猜五字段。"""
    case = archive_case
    source, identity, attempt, result, _, _ = _source_case(case, "weather", bound=False)
    assert source.complete(identity, attempt, result, None)["status"] == "succeeded"
    with case["design_store"].transaction(case["owner"]) as tx:
        assert tx.connection.execute(select(snapshots.c.snapshot_id).where(snapshots.c.acquisition_id == identity)).scalar_one()
        assert tx.connection.execute(select(archive_tables()["weather"]).where(archive_tables()["weather"].c.acquisition_id == identity)).all() == []


def test_legacy_bound_snapshot_without_archive_marker_keeps_exact_original_identity(archive_case):
    """历史即使已有完整业务上下文，NULL归档标记仍明确保持原快照协议。"""
    case = archive_case
    source, identity, _, result, _, _ = _source_case(case, "weather")
    raw = result["snapshots"][0]
    snapshot_id = uuid4()
    with case["design_store"].transaction(case["owner"]) as tx:
        tx.connection.execute(insert(snapshots).values(snapshot_id=snapshot_id, acquisition_id=identity,
            variable_code="temperature_mean_daily", snapshot_json=raw, snapshot_sha256=identity_sha256(raw), archive_contract_sha256=None))
        tx.connection.execute(acquisitions.update().where(acquisitions.c.acquisition_id == identity).values(
            status="succeeded", result_sha256=identity_sha256(result)))
        tx.connection.execute(dispatch.update().where(dispatch.c.acquisition_id == identity).values(status="succeeded"))
    assert source.read_snapshot(case["owner"], snapshot_id)["snapshot"] == raw
    assert source.resolve(case["owner"], [snapshot_id], study_id=case["plan"]["study_id"])[0]["sha256"] == identity_sha256(raw)
    with case["design_store"].transaction(case["owner"]) as tx:
        assert tx.connection.execute(select(archive_tables()["weather"]).where(archive_tables()["weather"].c.snapshot_id == snapshot_id)).all() == []


def _admin_store():
    """独立隔离库管理连接仅用于真实约束故障与读取验收，不注入业务应用。"""
    url = os.getenv("MODARCHITECT_TEST_ARCHIVE_ADMIN_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated archive PostgreSQL administrator connection")
    return DesignStore(create_engine(url, hide_parameters=True))


@pytest.mark.parametrize("damage", ["missing", "value"])
def test_typed_source_damage_cannot_fall_back_to_snapshot_json(archive_case, damage):
    """管理连接制造真实类型表缺行或错值，单读与构表批读均拒绝回退。"""
    case = archive_case
    source, identity, attempt, result, _, _ = _source_case(case, "weather")
    response = source.complete(identity, attempt, result, None)
    snapshot_id = UUID(response["snapshot_ids"][0])
    table = archive_tables()["weather"]
    with case["design_store"].transaction(case["owner"]) as tx:
        original = dict(tx.connection.execute(select(table).where(table.c.snapshot_id == snapshot_id, table.c.record_index == 0)).mappings().one())
    admin = _admin_store()
    try:
        with admin.transaction(case["owner"]) as tx:
            tx.connection.execute(text("ALTER TABLE public.research_obs_weather DISABLE TRIGGER immutable_research"))
            if damage == "missing":
                tx.connection.execute(table.delete().where(table.c.archive_id == original["archive_id"]))
            else:
                tx.connection.execute(table.update().where(table.c.archive_id == original["archive_id"]).values(temperature_mean_daily=22))
            tx.connection.execute(text("ALTER TABLE public.research_obs_weather ENABLE TRIGGER immutable_research"))
        with pytest.raises(DesignConflict, match="Structured source"):
            source.read_snapshot(case["owner"], snapshot_id)
        with pytest.raises(DesignConflict, match="Structured source"):
            source.resolve(case["owner"], [snapshot_id], study_id=case["plan"]["study_id"])
    finally:
        with admin.transaction(case["owner"]) as tx:
            if damage == "missing":
                tx.connection.execute(insert(table).values(**original))
            else:
                tx.connection.execute(text("ALTER TABLE public.research_obs_weather DISABLE TRIGGER immutable_research"))
                tx.connection.execute(table.update().where(table.c.archive_id == original["archive_id"]).values(temperature_mean_daily=original["temperature_mean_daily"]))
                tx.connection.execute(text("ALTER TABLE public.research_obs_weather ENABLE TRIGGER immutable_research"))
        admin.engine.dispose()
    assert source.read_snapshot(case["owner"], snapshot_id)["snapshot"] == result["snapshots"][0]


def test_source_database_failure_rolls_back_snapshots_values_and_success_status(archive_case):
    """第二源值触发真实PG错误后，首值、快照及成功状态必须全部回滚。"""
    case = archive_case
    source, identity, attempt, result, _, _ = _source_case(case, "weather")
    admin = _admin_store()
    try:
        with admin.engine.begin() as connection:
            connection.execute(text("CREATE FUNCTION public.archive_test_reject_second() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.record_index=1 THEN RAISE EXCEPTION 'Engineering archive second row rejection'; END IF; RETURN NEW; END $$"))
            connection.execute(text("CREATE TRIGGER archive_test_reject_second BEFORE INSERT ON public.research_obs_weather FOR EACH ROW EXECUTE FUNCTION public.archive_test_reject_second()"))
        with pytest.raises(DBAPIError, match="second row rejection"):
            source.complete(identity, attempt, result, None)
        assert source.read(case["owner"], identity)["status"] == "running"
        with case["design_store"].transaction(case["owner"]) as tx:
            assert tx.connection.execute(select(snapshots.c.snapshot_id).where(snapshots.c.acquisition_id == identity)).all() == []
            assert tx.connection.execute(select(archive_tables()["weather"]).where(archive_tables()["weather"].c.acquisition_id == identity)).all() == []
    finally:
        with admin.engine.begin() as connection:
            connection.execute(text("DROP TRIGGER IF EXISTS archive_test_reject_second ON public.research_obs_weather"))
            connection.execute(text("DROP FUNCTION IF EXISTS public.archive_test_reject_second()"))
        admin.engine.dispose()
    assert source.complete(identity, attempt, result, None)["status"] == "succeeded"


def test_source_signed_zero_preserves_original_json_snapshot_identity(archive_case):
    """自动源JSON保留原负零表示，NUMERIC实际列语义核对后不改原快照摘要。"""
    import math

    case = archive_case
    source, identity, attempt, result, _, _ = _source_case(case, "weather", source_value=-0.0)
    completed = source.complete(identity, attempt, result, None)
    snapshot = source.read_snapshot(case["owner"], UUID(completed["snapshot_ids"][0]))
    value = snapshot["snapshot"]["observations"]["rows"][0]["values"]["temperature_mean_daily"]
    assert math.copysign(1.0, value) == -1.0
    assert snapshot["sha256"] == identity_sha256(result["snapshots"][0])


def test_runtime_role_verification_rejects_missing_forced_archive_rls(archive_case):
    """低权限启动检查真实数据库RLS状态，不能只验证原有12张表。"""
    case = archive_case
    admin = _admin_store()
    try:
        with admin.engine.begin() as connection:
            connection.execute(text("ALTER TABLE public.research_obs_weather NO FORCE ROW LEVEL SECURITY"))
        with pytest.raises(RuntimeError, match="archive migration or runtime row security"):
            case["design_store"].verify_runtime_role()
    finally:
        with admin.engine.begin() as connection:
            connection.execute(text("ALTER TABLE public.research_obs_weather FORCE ROW LEVEL SECURITY"))
        admin.engine.dispose()
    case["design_store"].verify_runtime_role()


def test_runtime_role_verification_rejects_missing_archive_registry(archive_case):
    """真实登记表缺失时启动拒绝，恢复原名后仍按原最小权限通过。"""
    case = archive_case
    admin = _admin_store()
    temporary = "research_collection_archive_registry_unavailable"
    try:
        with admin.engine.begin() as connection:
            connection.execute(text("ALTER TABLE public.research_collection_archive_registrations RENAME TO " + temporary))
        with pytest.raises(RuntimeError, match="archive migration or runtime row security"):
            case["design_store"].verify_runtime_role()
    finally:
        with admin.engine.begin() as connection:
            connection.execute(text("ALTER TABLE public." + temporary + " RENAME TO research_collection_archive_registrations"))
        admin.engine.dispose()
    case["design_store"].verify_runtime_role()


@pytest.mark.parametrize(("relation", "privilege"), [
    ("research_collection_archive_registrations", privilege) for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")
] + [("research_obs_weather", "TRUNCATE")])
def test_runtime_role_verification_rejects_unsafe_archive_grants(archive_case, relation, privilege):
    """真实应用身份缺登记读权或多出修改、整表清空权限时启动必须拒绝。"""
    case = archive_case
    admin = _admin_store()
    with case["engine"].connect() as connection:
        app_role = connection.scalar(text("SELECT current_user"))
    quoted_role = admin.engine.dialect.identifier_preparer.quote(app_role)
    quoted_relation = "public." + admin.engine.dialect.identifier_preparer.quote(relation)
    change, restore = ("REVOKE", "GRANT") if privilege == "SELECT" else ("GRANT", "REVOKE")

    def statement(operation):
        """权限名来自固定参数，角色名由驱动方言准确转义。"""
        direction = "FROM" if operation == "REVOKE" else "TO"
        return text(f"{operation} {privilege} ON {quoted_relation} {direction} {quoted_role}")

    try:
        with admin.engine.begin() as connection:
            connection.execute(statement(change))
        with pytest.raises(RuntimeError, match="archive migration or runtime row security"):
            case["design_store"].verify_runtime_role()
    finally:
        with admin.engine.begin() as connection:
            connection.execute(statement(restore))
        admin.engine.dispose()
    case["design_store"].verify_runtime_role()
