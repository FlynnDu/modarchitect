# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:32
# @Author  : Codex
# @File    : test_collection_archive_registration.py
"""以真实隔离PostgreSQL验证归档登记、准确证据批准和漂移原子拒绝。"""

from contextlib import contextmanager
from copy import deepcopy
import os

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError

from modarchitect.persistence.collection_archive_store import archive_tables
from modarchitect.persistence.platform_codes import item_reference

from modarchitect.collection_archives import archive_manifest
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.register_collection_archives import registrations, register_collection_archives
from modarchitect.persistence.qualify_collection import qualify_collection


class TransactionEngine:
    """使专用登记接口在真实外层测试事务里运行，并在每项测试后完整回滚。"""

    def __init__(self, connection):
        """仅替换事务拥有者，保留全部实际SQL、锁和约束。"""
        self.connection = connection

    @contextmanager
    def begin(self):
        """每次登记使用真实保存点，失败后允许检查外层数据库状态。"""
        with self.connection.begin_nested():
            yield self.connection

    @contextmanager
    def connect(self):
        """目录读取复用同一实际测试快照，退出不关闭外层事务。"""
        yield self.connection


@pytest.fixture
def catalog_registration():
    """只允许名字含test的专用库；不清理用户数据或借用生产连接。"""
    url = os.getenv("MODARCHITECT_TEST_ARCHIVE_ADMIN_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated archive catalog PostgreSQL test database")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            assert "test" in connection.scalar(text("SELECT current_database()"))
            connection.rollback()
            transaction = connection.begin()
            try:
                assert connection.scalar(select(registrations.c.manifest_sha256).limit(1)) is None, "Requires clean catalog test fixture"
                adapter = TransactionEngine(connection)
                qualify_collection(adapter)
                yield adapter, connection
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_registration_requires_both_source_indexes(catalog_registration):
    """目录登记不接受只剩另一种来源的唯一索引。外层事务会恢复索引。"""
    adapter, connection = catalog_registration
    table = archive_tables()["weather"]
    next(index for index in table.indexes if "snapshot_id" in index.columns).drop(connection)
    with pytest.raises(ValueError, match="source indexes differ"):
        register_collection_archives(adapter)


def evidence_for(report):
    """仅测试用工程证书；实际上线必须由逐项真实验收结果产生。"""
    return {"kind": "engineering_acceptance", "manifest_sha256": report["manifest_sha256"],
            "schema_sha256": report["schema_sha256"], "environment_sha256": report["environment_sha256"], "mappings": [
                {**entry, "status": "passed", "evidence_sha256": identity_sha256({"engineering_only_test_certificate": entry})}
                for entry in report["qualification_requirements"]]}


def test_stage_is_idempotent_preserves_parents_and_requires_explicit_evidence(catalog_registration):
    """真实暂存318项349映射，不改父项，不直接复制旧批准资格。"""
    engine, connection = catalog_registration
    old = connection.scalar(text("SELECT md5(string_agg(row_to_json(i)::text,'' ORDER BY i.item_code,i.item_version)) "
        "FROM collection_catalog.collection_item_versions i"))
    first = register_collection_archives(engine)
    assert first["state"] == "staged" and first["inserted_items"] == 190 and first["inserted_mappings"] == 349
    second = register_collection_archives(engine)
    assert second["state"] == "staged" and second["inserted_items"] == 0 and second["inserted_mappings"] == 0
    assert first["qualification_requirements"] == second["qualification_requirements"]
    assert connection.scalar(text("SELECT count(*) FROM collection_catalog.collection_item_indicators WHERE item_version IN (2,3,4) AND binding_state='approved'")) == 0
    current = connection.scalar(text("SELECT md5(string_agg(row_to_json(i)::text,'' ORDER BY i.item_code,i.item_version)) "
        "FROM collection_catalog.collection_item_versions i WHERE item_version NOT IN (2,3,4)"))
    assert old == current


@pytest.mark.parametrize("defect", ["missing_member", "wrong_route", "wrong_schema", "wrong_environment", "duplicate_member", "failed_member"])
def test_incomplete_or_different_evidence_never_promotes_partial_catalog(catalog_registration, defect):
    """成员、路由、真实结构或结果任一错误，整批仍保持待审。"""
    engine, connection = catalog_registration
    staged = register_collection_archives(engine)
    evidence = evidence_for(staged)
    if defect == "missing_member":
        evidence["mappings"].pop()
    elif defect == "wrong_route":
        evidence["mappings"][0]["contract_sha256"] = "0" * 64
    elif defect == "wrong_schema":
        evidence["schema_sha256"] = "0" * 64
    elif defect == "wrong_environment":
        evidence["environment_sha256"] = "0" * 64
    elif defect == "duplicate_member":
        evidence["mappings"][-1] = deepcopy(evidence["mappings"][0])
    else:
        evidence["mappings"][0]["status"] = "failed"
    with pytest.raises(ValueError):
        register_collection_archives(engine, qualification_evidence=evidence)
    assert connection.scalar(select(registrations.c.state)) == "staged"
    assert connection.scalar(text("SELECT count(*) FROM collection_catalog.collection_item_indicators WHERE item_version IN (2,3,4) AND binding_state='approved'")) == 0


def test_registered_marker_survives_missing_children_and_execution_adaptation(catalog_registration):
    """整个新目录丢失后，无准确refs的兼容路径也不能回落到父项。"""
    from modarchitect.collection_catalog import CollectionResolutionRequest, resolve_collection_items
    from modarchitect.collection_execution import execution_rows
    from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore

    engine, connection = catalog_registration
    register_collection_archives(engine)
    for table in ("collection_item_indicators", "collection_item_fields", "collection_item_versions"):
        connection.execute(text("DELETE FROM collection_catalog.%s WHERE item_version IN (2,3,4)" % table))
    rows = execution_rows(CollectionCatalogStore(engine).read(), {})
    assert rows.archive_installed is True
    result = resolve_collection_items(rows, CollectionResolutionRequest(crop_code="potato", indicators=[{"key": "sampling_indicator:lai@1.1.0"}]))
    assert not result.categories and result.unresolved[0].reason == "no_mapping_for_crop"
    assert connection.scalar(text("SELECT count(*) FROM collection_catalog.collection_item_indicators WHERE item_version IN (2,3,4) AND binding_state='approved'")) == 0


def test_successful_exact_engineering_evidence_promotes_once(catalog_registration):
    """临时工程证书显式批准全成员，重试不增加项、不替换审核依据。"""
    engine, connection = catalog_registration
    staged = register_collection_archives(engine)
    evidence = evidence_for(staged)
    promoted = register_collection_archives(engine, qualification_evidence=evidence)
    assert promoted["state"] == "approved"
    assert register_collection_archives(engine, qualification_evidence=evidence)["inserted_mappings"] == 0
    assert connection.scalar(text("SELECT count(*) FROM collection_catalog.collection_item_indicators WHERE item_version IN (2,3,4) AND binding_state='approved'")) == 349
    assert connection.scalar(select(registrations.c.evidence_json))["kind"] == "engineering_acceptance"
    changed = deepcopy(evidence)
    changed["mappings"][0]["evidence_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="cannot be replaced"):
        register_collection_archives(engine, qualification_evidence=changed)


def test_trigger_function_body_change_invalidates_schema_bound_qualification(catalog_registration):
    """触发器名称未变但函数本体被替换时，旧资格证据也必须拒绝。"""
    engine, connection = catalog_registration
    staged = register_collection_archives(engine)
    evidence = evidence_for(staged)
    connection.execute(text("CREATE OR REPLACE FUNCTION public.validate_collection_archive() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN RETURN NEW; END $$"))
    with pytest.raises(ValueError, match="does not match current contracts"):
        register_collection_archives(engine, qualification_evidence=evidence)
    assert connection.scalar(select(registrations.c.state)) == "staged"
    assert connection.scalar(text("SELECT count(*) FROM collection_catalog.collection_item_indicators WHERE item_version IN (2,3,4) AND binding_state='approved'")) == 0


def test_archive_privilege_change_invalidates_schema_bound_qualification(catalog_registration):
    """表授权变化也属于真实安全合同，不能沿用改变前的资格证据。"""
    engine, connection = catalog_registration
    staged = register_collection_archives(engine)
    evidence = evidence_for(staged)
    connection.execute(text("GRANT UPDATE ON public.research_obs_leaf_area_index TO PUBLIC"))
    with pytest.raises(ValueError, match="does not match current contracts"):
        register_collection_archives(engine, qualification_evidence=evidence)
    assert connection.scalar(select(registrations.c.state)) == "staged"


@pytest.mark.parametrize("defect", ["parent_source", "automatic_parent_source", "storage_route", "missing_mapping", "extra_field"])
def test_mapping_drift_is_rejected_without_repairing_history(catalog_registration, defect):
    """不通过再次运行登记工具悄悄修复来源、列路由或缺成员。"""
    engine, connection = catalog_registration
    register_collection_archives(engine)
    entry = archive_manifest()["items"][0]
    target = " WHERE item_code=:item_code AND item_version=:item_version"
    if defect in {"parent_source", "automatic_parent_source", "extra_field"}:
        # 源签名和字段归属在写入数据库时即被拒绝，不能等到重新登记才报错。
        with pytest.raises(DBAPIError) as failed, connection.begin_nested():
            if defect == "extra_field":
                connection.execute(text("UPDATE collection_catalog.collection_item_fields "
                    "SET field_code='unexpected_field'" + target), item_reference(entry))
            else:
                if defect == "automatic_parent_source":
                    entry = archive_manifest()["automatic_items"][0]
                parent = dict(item_code=entry["parent_item_code"], item_version=entry["parent_item_version"])
                connection.execute(text("UPDATE collection_catalog.collection_item_indicators "
                    "SET source_sha256=:sha" + target), {**item_reference(parent), "sha": "0" * 64})
        assert failed.value.orig.sqlstate == ("P0001" if defect == "extra_field" else "23503")
    else:
        action = ("UPDATE collection_catalog.collection_item_fields SET storage_column='invalid_route'"
                  if defect == "storage_route" else "DELETE FROM collection_catalog.collection_item_indicators")
        connection.execute(text(action + target), item_reference(entry))
        with pytest.raises(ValueError):
            register_collection_archives(engine)
    assert connection.scalar(select(registrations.c.state)) == "staged"
