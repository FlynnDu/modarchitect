# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 17:06
# @Author  : Codex
# @File    : test_dataset_relations.py
"""组件准确合同、窄授权及不可变清洗矩阵在真实 PostgreSQL 中的约束。"""

from copy import deepcopy
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence import wide_table
from modarchitect.persistence.base import DesignConflict
from modarchitect.persistence.component_catalog_v1 import verified_components
from modarchitect.persistence.schema import component_tables, components
from modarchitect.study_overviews import _check_automatic_contract
from modarchitect.study_templates import template
from test_collection_archive_storage import archive_case as archive_case


def test_registered_components_preserve_exact_hash_and_port_direction(archive_case):
    """端口同名不同方向应同时保留，省略字段也不能污染历史签名。"""
    with archive_case["engine"].connect() as conn:
        rows = verified_components(conn, component_tables, select(components))
        assert len(rows) >= 78
        assert "contract_json" not in components.c
        assert all(identity_sha256(row["contract"]) == row["contract_sha256"] for row in rows)
        assert any(all("fitted" in {p["code"] for p in r["contract"][k]} for k in ("inputs", "outputs"))
                   for r in rows)
        for table in component_tables:
            assert not conn.exec_driver_sql(
                f"SELECT has_table_privilege(current_user,'{table.name}','INSERT,UPDATE,DELETE,TRUNCATE')"
            ).scalar_one()


def test_mixed_contract_requires_exact_opt_in(monkeypatch):
    """仅有模板名不足以开启自动来源。"""
    entry = template("soil-weather-biomass")
    plan = deepcopy(entry["definition"])
    plan["crop_code"] = "maize"
    plan["layout"]["study_template"] = {"id": entry["id"], "sha256": entry["sha256"]}
    key = "MODARCHITECT_OVERVIEW_BIOMASS_SHA256"
    monkeypatch.delenv(key, raising=False)
    with pytest.raises(DesignConflict):
        _check_automatic_contract(plan)
    monkeypatch.setenv(key, entry["sha256"])
    _check_automatic_contract(plan)
    for changed in (dict(plan, crop_code="potato"), dict(plan, variables=[]), dict(plan, collection_requirements=[])):
        with pytest.raises(DesignConflict):
            _check_automatic_contract(changed)


def test_matrix_reuse_order_and_partition_isolation(archive_case):
    """重复冻结复用，独立测试即使同日同地也不可穿透，非法数值在底层拒绝。"""
    sample = dict(object=dict(crop_code="potato", field_ref="F1", season_ref="S1"),
                  business_date="2026-11-11", values={"lai": 2.5})
    content = {"observations": {"columns": [dict(code="lai", name="叶面积指数", unit="1", value_kind="observed")],
                                "rows": [sample], "source_sha256": []}}
    content["independent_test"] = deepcopy(content)
    content["independent_test"]["observations"]["rows"][0]["values"]["lai"] = 0.0
    with archive_case["design_store"].transaction(archive_case["owner"]) as tx:
        conn = tx.connection
        args = (conn, archive_case["plan"]["study_id"], content)
        key, metadata = wide_table.store_matrix(*args)
        assert wide_table.store_matrix(*args) == (key, metadata)
        assert "rows" not in metadata["observations"]
        restored, = wide_table.restore_matrices(conn, [dict(content_json=metadata, material_id=key)])
        assert restored["content_json"] == content
        row = dict(conn.execute(select(wide_table.samples).where(
            wide_table.samples.c.material_id == key)).mappings().first())
        for change in ({"material_id": uuid4()}, {"readings": [float("nan")]}, {"point_ref": "P1"}):
            with pytest.raises(DBAPIError), conn.begin_nested():
                conn.execute(wide_table.samples.insert().values({**row, "position": 1, **change}))
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.exec_driver_sql("SELECT 'unrecognized'::research_run_status")
