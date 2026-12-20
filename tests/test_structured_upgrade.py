# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 12:58
# @Author  : Codex
# @File    : test_structured_upgrade.py
"""隔离库验证带历史冻结矩阵的 0066 升级、缺测持久化及权限保护。"""

from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
from uuid import uuid4

from alembic import command
import pytest
from sqlalchemy import MetaData, Table, create_engine, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from modarchitect.contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence import wide_table
from modarchitect.persistence.design_store import DesignStore
from modarchitect.persistence.migrate import migration_config
from modarchitect.persistence.schema import studies, versions


@pytest.fixture
def isolate_unfinished_source_requests():
    """本模块自建隔离库，不扫描调用方原测试库的任务队列。"""
    yield


def test_historical_snapshot_upgrade_and_missing_values():
    """历史内容和摘要保持不变，新的 NULL 往返且越权与非法浮点被拒绝。"""
    address = os.getenv("MODARCHITECT_TEST_MIGRATION_DATABASE_URL")
    runtime = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not address or not runtime:
        pytest.skip("Requires isolated migration and application connections")
    admin, app = make_url(address), make_url(runtime)
    assert admin.host == app.host == "127.0.0.1" and admin.port == app.port
    assert admin.port in (15457, 15482) and admin.database.startswith("modarchitect_batch_shared_test_")
    name = "modarchitect_batch_shared_test_repair_" + uuid4().hex[:10]
    parent = create_engine(admin.set(database="postgres"), hide_parameters=True)
    with parent.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql('CREATE DATABASE "' + name + '"')
    migration = create_engine(admin.set(database=name), hide_parameters=True)
    engine = create_engine(app.set(database=name), hide_parameters=True)
    try:
        with migration.connect() as conn:
            config = migration_config()
            config.attributes["connection"] = conn
            command.upgrade(config, "0065_archive_digest")
            grants = (Path(__file__).parents[1] / "coding/deployments/examples/app-grants.sql").read_text(encoding="utf-8")
            baseline_grants = grants.replace(", dataset.wide_evidence", "").replace(", research_training_scope_members", "")
            conn.execute(text(baseline_grants.replace("modarchitect_app", app.username)))
            conn.commit()
            legacy = Table("research_dataset_snapshots", MetaData(), schema="dataset", autoload_with=conn)
        store = DesignStore(engine)
        stamp = datetime.now(timezone.utc)
        owner = VerifiedPrincipal(CompanyIdentity("upgrade-test", 9007199254740993), "upgrade:" + str(uuid4()),
                                  "modarchitect_business_ui", "engineering_test", stamp, stamp + timedelta(hours=1))
        content = {"observations": {"columns": [dict(code="lai", name="叶面积指数", unit="1", value_kind="observed")],
                                   "rows": [dict(object=dict(crop_code="potato", field_ref="F", season_ref="S"),
                                                 business_date="2026-12-01", values={"lai": 2.5})]}}
        digest = identity_sha256(content)
        with store.transaction(owner) as tx:
            design, _ = tx.create_design(str(uuid4()))
            version, study, snapshot = uuid4(), uuid4(), uuid4()
            tx.connection.execute(insert(versions).values(design_id=design, design_version_id=version, revision=1,
                                  contract_json={"test": "engineering"}, contract_sha256="a" * 64, version_name="upgrade"))
            tx.connection.execute(insert(studies).values(study_id=study, design_id=design, design_version_id=version,
                                  request_key=str(uuid4()), context_json={}, observation_start=date(2026, 12, 1), observation_end=date(2026, 12, 2)))
            material, document = wide_table.store_matrix(tx.connection, study, content)
            tx.connection.execute(legacy.insert().values(dataset_id=snapshot, design_id=design, study_id=study,
                                  material_id=material, content_json=document, content_sha256=digest, created_at=stamp))
        with migration.connect() as conn:
            config = migration_config()
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
            command.upgrade(config, "head")
            guard = conn.scalar(text("SELECT pg_get_functiondef('public.validate_collection_archive()'::regprocedure)"))
            assert "NEW.record_context" not in guard and "NEW.reference_windows" not in guard
        store.verify_runtime_role()
        with store.transaction(owner) as tx:
            row = dict(tx.connection.execute(select(legacy).where(legacy.c.dataset_id == snapshot)).mappings().one())
            assert row["content_json"] == document and row["content_sha256"] == digest
            restored, = wide_table.restore_matrices(tx.connection, [row])
            assert restored["content_json"] == content
            for query in ("UPDATE dataset.research_dataset_snapshots SET content_sha256='" + "b" * 64 + "'",
                          "UPDATE dataset.wide_rows SET readings=ARRAY[0.0]"):
                with pytest.raises(DBAPIError), tx.connection.begin_nested():
                    tx.connection.exec_driver_sql(query)
            missing = deepcopy(content)
            missing["observations"]["rows"][0]["values"]["lai"] = None
            link = wide_table.persist_content(tx.connection, study, missing)
            restored, = wide_table.restore_matrices(tx.connection, [link])
            assert restored["content_json"] == missing
            for value in (float("nan"), float("inf"), -float("inf")):
                broken = deepcopy(content)
                broken["observations"]["rows"][0]["values"]["lai"] = value
                with pytest.raises((DBAPIError, ValueError)), tx.connection.begin_nested():
                    wide_table.store_matrix(tx.connection, study, broken)
        other = replace(owner, company=CompanyIdentity("upgrade-other", 9007199254740994))
        with store.transaction(other) as tx:
            assert not tx.connection.execute(select(legacy).where(legacy.c.dataset_id == snapshot)).first()
    finally:
        engine.dispose()
        migration.dispose()
        parent.dispose()
