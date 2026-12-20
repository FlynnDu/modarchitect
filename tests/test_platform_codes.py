# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 18:08
# @Author  : Codex
# @File    : test_platform_codes.py
"""应用目录和真实 PostgreSQL 使用同一批平台编号，业务字符串不能冒充版本。"""

import os

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from modarchitect.api import create_app
from modarchitect.catalog import component
from modarchitect.contracts.platform_codes import BLOCK, KEYS, Space, contract_key, directory_key, platform_code
from modarchitect.persistence.platform_codes import item_releases
from modarchitect.study_templates import featured_template_view
from test_collection_catalog_api import collection_api as collection_api


def test_shared_classifications_match_public_contracts():
    """分配号段不可重叠，发布的所有组件修订和表单选项都必须能双向转换。"""
    from typing import get_args
    from modarchitect.catalog import catalog
    from modarchitect.collection_forms import _contracts, _schema
    from modarchitect.contracts.model_center.definitions import OutputView
    from modarchitect.contracts.research.execution import ResearchOperation
    from modarchitect.persistence.classifications import TYPES, CHANNEL, SOURCE, records

    assert CHANNEL.codes == {"manual": 1, "weather": 2, "soil": 3, "satellite": 4}
    with pytest.raises(KeyError):
        CHANNEL.process_result_value(SOURCE.codes["manual"], None)
    with pytest.raises(KeyError):
        CHANNEL.process_bind_param("MANUAL", None)
    blocks = set()
    for kind in TYPES.values():
        block, = {code // 100 for code in kind.labels}
        assert block not in blocks
        blocks.add(block)
        for code, key in kind.labels.items():
            assert kind.process_bind_param(kind.process_result_value(code, None), None) == code
    assert all(row["symbol"].isupper() and row["family"].isupper() for row in records())
    assert set(get_args(ResearchOperation)) == TYPES["research_run_kind"].codes.keys()
    assert set(get_args(OutputView)) == TYPES["model_output_view"].codes.keys()
    for row in catalog().values():
        definition = row.definition
        assert set(definition.related_capabilities) <= TYPES["model_capability"].codes.keys()
        for port in (*definition.inputs, *definition.outputs):
            assert port.data_type.semantic in TYPES["model_port_semantic"].codes
    for form in _contracts()[0]["forms"].values():
        for field in form["fields"]:
            if field["control"] == "select":
                name = {"production_use": "crop_production_use", "moisture_basis": "grain_moisture_basis"}[field["code"]]
                assert set(_schema(field)["enum"]) <= TYPES[name].codes.keys()


def test_platform_numbers_are_stable_and_scoped():
    """号码没有排序依赖。端口、参数同名不能越过各自号段。"""
    for number, name in KEYS.items():
        space = Space(number // BLOCK)
        assert platform_code(space, name) == number
        assert contract_key(space, number) == name
    assert platform_code(Space.PORT, "dataset") != platform_code(Space.PARAMETER, "dataset")
    assert len(item_releases()) == 494
    for candidate in ("30000014", "10000000", "010000039", "１０００００３９"):
        with pytest.raises(LookupError):
            directory_key(Space.COMPONENT, candidate)


def test_component_and_template_use_number_without_changing_contract(monkeypatch):
    """目录中显示编号，版本与完整签名仍可独立复核。"""
    monkeypatch.delenv("MODARCHITECT_DATABASE_URL", raising=False)
    with TestClient(create_app()) as client:
        url = "/api/v1/model-center/components/"
        for revision in (1, 2, 3):
            row = client.get(url + "10000039", params={"revision": revision}).raise_for_status().json()
            assert row["platform_code"] == 10000039
            assert row["definition"]["code"] == "multivariate_linear_predict"
            assert row["definition"]["revision"] == revision
            original = component("multivariate_linear_predict", revision)
            assert row["contract_sha256"] == original.contract_sha256
            assert row["definition"] == original.definition.model_dump(mode="json")
        assert client.get(url + "30000014").status_code == 404
        assert client.get(url + "10000039?revision=9999").status_code == 404
    view = featured_template_view("20000049", None, None)
    assert view["id"] == "soil-weather-biomass" and view["platform_code"] == 20000049


def test_platform_numbers_cover_listed_collection_contracts(collection_api):
    """只核对当前可见项，基础目录及已登记的细分目录共用一组检查。"""
    base = "/api/v1/model-center/"
    items = collection_api.get(base + "collection-items").raise_for_status().json()["items"]
    assert items
    for item in items:
        assert contract_key(Space.ITEM, item["platform_code"]) == item["item_code"]
        assert contract_key(Space.FORM, item["form_platform_code"]) == item["form_code"]
        assert item["platform_revision"] > 0 and item["form_revision"] > 0
        for field in item["indicators"]:
            assert contract_key(Space.FIELD, field["platform_code"]) == item["item_code"] + "/" + field["field_code"]
            assert contract_key(Space.UNIT, field["unit_platform_code"]) == field["unit_code"]
    for row in collection_api.get(base + "research-inputs").raise_for_status().json()["items"]:
        assert contract_key(Space.INDICATOR, row["platform_code"]) == row["key"].split("@")[0]
    crops = collection_api.get(base + "crop-types").raise_for_status().json()["items"]
    assert crops and all(row["crop_code"] and "platform_code" not in row for row in crops)


def test_invalid_version_or_wrong_family_cannot_be_stored():
    """绕开应用校验直接写测试库，须在数据库边界失败。测试事务永不提交。"""
    address = os.environ.get("MODARCHITECT_TEST_ARCHIVE_ADMIN_DATABASE_URL")
    if not address:
        pytest.skip("Requires an isolated test catalog")
    engine = create_engine(address, hide_parameters=True)
    try:
        with engine.connect() as conn:
            assert "test" in conn.scalar(text("select current_database()"))
            assert conn.scalar(text("select count(*) from platform_codes")) == len(KEYS)
            assert conn.scalar(text("""
                SELECT count(*) FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
                WHERE c.relnamespace='collection_catalog'::regnamespace AND c.relkind='r'
                  AND a.attname='collection_kind' AND a.atttypid='smallint'::regtype
            """)) == 33
            prefix = "UPDATE collection_catalog.collection_item_versions SET "
            for statement, state in (
                (prefix + "collection_kind='custom'", "22P02"),
                (prefix + "collection_kind=3 WHERE collection_kind=1", "23514"),
                (prefix + "collection_kind=201 WHERE collection_kind=2", "23514"),
                (prefix + "collection_kind=99 WHERE collection_kind=2", "23503"),
                ("UPDATE collection_catalog.collection_item_fields "
                 "SET observation_scales=ARRAY[101,NULL]::smallint[] "
                 "WHERE item_code=41000276 AND field_code='lai_point'", "23514"),
                ("UPDATE collection_catalog.collection_item_fields SET observation_scales=ARRAY[1]::smallint[] "
                 "WHERE item_code=41000276 AND field_code='lai_point'", "23514"),
            ):
                with pytest.raises(DBAPIError) as failed, conn.begin_nested():
                    conn.execute(text(statement))
                assert failed.value.orig.sqlstate == state
            for expr in ("item_version=0", "item_version=4", "item_version=999",
                         "form_version=999", "form_code=30000014"):
                with pytest.raises(DBAPIError) as failed, conn.begin_nested():
                    conn.execute(text(prefix + expr + " WHERE item_code=41000276"))
                assert failed.value.orig.sqlstate == "23503"
            with pytest.raises(DBAPIError) as failed, conn.begin_nested():
                conn.execute(text("UPDATE collection_catalog.collection_item_fields SET field_code='not_registered' "
                                  "WHERE item_code=41000276 AND field_code='lai_point'"))
            assert failed.value.orig.sqlstate == "P0001"
            assert conn.scalar(text("SELECT unit_code FROM collection_catalog.third_party_metrics "
                                    "WHERE metric_code=52000154")) == 51000002
            for statement in (
                "UPDATE collection_catalog.third_party_metrics SET unit_code=51000003 WHERE metric_code=52000154",
                "UPDATE collection_catalog.collection_item_fields SET unit_code=30000014 WHERE item_code=41000276",
            ):
                with pytest.raises(DBAPIError) as failed, conn.begin_nested():
                    conn.execute(text(statement))
                assert failed.value.orig.sqlstate == "23514"
    finally:
        engine.dispose()


def test_runtime_rejects_catalog_vocabulary_drift(monkeypatch):
    """安装包新增标签而数据库未迁移时，在启动核验阶段拒绝提供服务。"""
    from modarchitect.persistence.platform_codes import verify_codes
    from modarchitect.persistence.schema import platform_codes
    from modarchitect.contracts.classifications import CLASSIFICATIONS

    address = os.getenv("MODARCHITECT_TEST_COLLECTION_DATABASE_URL")
    if not address:
        pytest.skip("Requires the low-privilege PostgreSQL role")
    engine = create_engine(address, hide_parameters=True)
    try:
        with engine.connect() as conn:
            verify_codes(conn, platform_codes)
            monkeypatch.setitem(CLASSIFICATIONS["collection_channel"], 99, ("UNREGISTERED", "未登记"))
            with pytest.raises(RuntimeError, match="classifications"):
                verify_codes(conn, platform_codes)
    finally:
        engine.dispose()
