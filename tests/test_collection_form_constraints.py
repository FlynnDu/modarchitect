# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 22:33
# @Author  : Codex
# @File    : test_collection_form_constraints.py
"""在隔离业务表草案验证数据库不变量，全部原始记录在结束时回滚。"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import MetaData, Table, create_engine, insert, select, text
from sqlalchemy.exc import IntegrityError


def test_manual_forms_reject_invalid_values_context_and_unpaired_samples():
    """任务必填由服务端控制，物理表仍拒绝非法值、错尺度和鲜干重错误。"""
    url = os.getenv("MODARCHITECT_TEST_FORM_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated collection form PostgreSQL database")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                metadata = MetaData()
                maize = Table("manual_obs_maize", metadata, schema="business_collection_draft", autoload_with=connection)
                beet = Table("manual_obs_sugarbeet", metadata, schema="business_collection_draft", autoload_with=connection)
                base = {"resource_scope_id": uuid4(), "record_id": uuid4(), "task_id": uuid4(),
                        "field_ref": "field-a", "season_ref": "season-a", "sample_kind": "field_season",
                        "sample_ref": "season-a", "variety_no": "verified-variety",
                        "observed_at": "2025-04-01T09:30:00+08:00", "procedure_code": "measured-protocol",
                        "procedure_version": "1.0.0", "observed_by_ref": "field-worker"}
                valid = {**base, "lai": 2.1}
                stored = connection.execute(insert(maize).values(valid).returning(maize)).mappings().one()
                assert stored["agb_kg_ha"] is None and stored["quality_status"] == "pending"
                assert str(stored["business_date"]) == "2025-04-01" and stored["crop_code"] == "maize"
                invalid = [
                    {"lai": -1}, {"lai": "NaN"}, {"lai": "Infinity"}, {"canopy_cover": 1.1},
                    {"point_ref": "point-a"}, {"sample_ref": "another-season"}, {"variety_no": " "},
                    {"field_ref": ""}, {"observed_at": None}, {"revision": 2},
                    {"sample_kind": "point", "point_ref": None},
                    {"sample_kind": "point", "point_ref": "point-a", "sample_ref": "point-b"},
                ]
                for changed in invalid:
                    with pytest.raises(IntegrityError), connection.begin_nested():
                        connection.execute(insert(maize).values({**valid, "record_id": uuid4(), **changed}))
                sample = {**base, "record_id": uuid4(), "sample_kind": "quadrat", "point_ref": "point-a",
                          "sample_ref": "quadrat-a", "root_sample_ref": "root-sample-a",
                          "root_sample_fresh_mass_g": 100, "root_sample_dry_mass_g": 25, "sampled_area_m2": 1}
                connection.execute(insert(beet).values(sample))
                ratio = connection.execute(select(beet.c.root_sample_dry_matter_fraction).where(
                    beet.c.record_id == sample["record_id"],
                )).scalar_one()
                assert float(ratio) == 0.25
                for changed in ({"root_sample_fresh_mass_g": None}, {"root_sample_ref": None},
                                {"root_sample_dry_mass_g": 110}, {"sampled_area_m2": 0}, {"point_ref": None}):
                    with pytest.raises(IntegrityError), connection.begin_nested():
                        connection.execute(insert(beet).values({**sample, "record_id": uuid4(), **changed}))
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_application_role_cannot_bypass_collection_catalog_or_receipts():
    """低权限应用不能改表单目录、业务原始表或覆盖已验收回执。"""
    url = os.getenv("MODARCHITECT_TEST_COLLECTION_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated low-privilege collection database")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            privileges = connection.execute(text("""
                SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user
            """)).one()
            assert privileges == (False, False)
            tables = connection.execute(text("""
                SELECT form_code FROM business_collection_draft.collection_item_versions
                WHERE collection_kind = 'manual' ORDER BY form_code
            """)).scalars().all()
            assert len(set(tables)) == 29
            for table in (*set(tables), "collection_item_versions"):
                flags = connection.execute(text("""
                    SELECT has_table_privilege(current_user, :table, 'INSERT'),
                           has_table_privilege(current_user, :table, 'UPDATE'),
                           has_table_privilege(current_user, :table, 'DELETE')
                """), {"table": "business_collection_draft." + table}).one()
                assert flags == (False, False, False), table
            flags = connection.execute(text("""
                SELECT has_table_privilege(current_user, 'research_collection_submissions', 'UPDATE'),
                       has_table_privilege(current_user, 'research_collection_submissions', 'DELETE')
            """)).one()
            assert flags == (False, False)
    finally:
        engine.dispose()


def test_every_crop_form_preserves_required_context_and_its_own_crop_identity():
    """逐张核对 29 个实际业务表的必要上下文与不可伪造作物代码。"""
    url = os.getenv("MODARCHITECT_TEST_FORM_DATABASE_URL")
    if not url:
        pytest.skip("Requires the dedicated collection form PostgreSQL database")
    engine = create_engine(url, hide_parameters=True)
    required = {"resource_scope_id", "record_id", "revision", "task_id", "field_ref", "season_ref", "sample_kind",
                "sample_ref", "variety_no", "observed_at", "business_date", "procedure_code", "procedure_version",
                "observed_by_ref", "quality_status", "recorded_at", "crop_code"}
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("""
                SELECT i.form_code, i.crop_code, a.attname, a.attnotnull, a.attgenerated,
                       pg_get_expr(d.adbin, d.adrelid) AS expression
                FROM business_collection_draft.collection_item_versions i
                JOIN pg_namespace n ON n.nspname = 'business_collection_draft'
                JOIN pg_class t ON t.relnamespace = n.oid AND t.relname = i.form_code
                JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum > 0 AND NOT a.attisdropped
                LEFT JOIN pg_attrdef d ON d.adrelid = t.oid AND d.adnum = a.attnum
                WHERE i.collection_kind = 'manual'
            """)).mappings().all()
            forms = {}
            for row in rows:
                forms.setdefault(row["form_code"], {})[row["attname"]] = row
            assert len(forms) == 29
            for form, columns in forms.items():
                assert required <= columns.keys(), form
                assert all(columns[field]["attnotnull"] for field in required), form
                assert not columns["point_ref"]["attnotnull"], form
                crop = columns["crop_code"]
                assert crop["attgenerated"] == "s" and "'%s'" % crop["crop_code"] in crop["expression"], form
                assert columns["business_date"]["attgenerated"] == "s", form
    finally:
        engine.dispose()
