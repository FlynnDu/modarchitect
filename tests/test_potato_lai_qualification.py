# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 15:52
# @Author  : Codex
# @File    : test_potato_lai_qualification.py
"""马铃薯LAI准确资格SQL、真实目录冻结及最终值质量的回归。"""

from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path

import pytest
from psycopg.errors import ForeignKeyViolation
from sqlalchemy import create_engine, text

from modarchitect.collection_forms import entry_form, validate_form_record
from modarchitect.collection_tasks import _freeze_rules
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.persistence.classifications import SCALE
from modarchitect.study_templates import template

ROOT = Path(__file__).parents[1]
PREDICATE = "item_code=41000276 AND item_version=1 AND catalog_key='sampling_indicator:lai@1.1.0'"


def test_exact_potato_lai_qualification_unlocks_rules_without_weakening_validation():
    """真实待审行先拒绝，精确SQL通过后可冻结；漂移、非法值及重放均有证据。"""
    url = os.getenv("MODARCHITECT_TEST_FORM_DATABASE_URL")
    if not url:
        pytest.skip("An isolated catalog database is required")
    engine = create_engine(url, hide_parameters=True)
    catalog = CollectionCatalogStore(engine)
    script = (ROOT / "coding/potato-lai-qualification-20261129.sql").read_text(encoding="utf-8")
    plan = deepcopy(template("soil-weather-lai")["definition"])
    plan.update(crop_code="potato", collection_timing={"version": "1.0", "manual_interval_days": 3},
                observation_windows=[{"start_month_day": "01-01", "end_month_day": "12-31"}],
                collection_plan=[{"item_code": "manual_obs_potato", "item_version": "2026-11-24.draft.1", "local_time": "09:00"}])
    study = {"context_json": {"objects": [{"object": {"crop_code": "potato"}}],
                              "business_binding": {"sowing_date": "2025-04-01", "harvest_date": "2025-04-20"}},
             "observation_start": date(2025, 4, 1), "observation_end": date(2025, 4, 20)}
    with engine.connect() as connection:
        original = dict(connection.execute(text("SELECT * FROM collection_catalog.collection_item_indicators WHERE " + PREDICATE)).mappings().one())
        state = dict(connection.execute(text("SELECT state,published_at FROM collection_catalog.collection_item_versions WHERE item_code=41000276")).mappings().one())
    try:
        # 重建生产已经发布采集项、但LAI关系未审核的状态，不替换目录查询或放开全部映射。
        with engine.begin() as connection:
            connection.execute(text("UPDATE collection_catalog.collection_item_versions SET state='published',published_at=now() WHERE item_code=41000276"))
        before = [dict(row) for row in catalog.read()]
        with pytest.raises(ValueError, match="not approved.*sampling_indicator:lai@1.1.0"):
            _freeze_rules(catalog, study, plan)
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.connection.driver_connection.execute(script)
        [rule] = _freeze_rules(catalog, study, plan)
        assert rule["interval_days"] == 3 and rule["unit_kind"] == "point"
        assert [(item["key"], item["field_code"]) for item in rule["indicators"]] == [("sampling_indicator:lai@1.1.0", "lai_point")]
        form = entry_form(rule)
        assert set(form["fields"]) == {"lai_point"} and not form["calculations"]
        for value in (0, 3.2, 15):
            assert validate_form_record(form, {"lai_point": {"value": value, "unit": "m2_m2"}}, {})[0] == {"lai_point": value}
        for value in (None, True, "3", -0.1, 15.1, float("nan"), float("inf")):
            with pytest.raises(ValueError):
                validate_form_record(form, {"lai_point": {"value": value, "unit": "m2_m2"}}, {})
        for invalid in ({}, {"lai_point": {"value": 3, "unit": "cm"}},
                        {"lai_point": {"value": 3, "unit": "m2_m2"}, "unknown": {"value": 1, "unit": "g"}}):
            with pytest.raises(ValueError):
                validate_form_record(form, invalid, {})
        after = [dict(row) for row in catalog.read()]
        assert sum(a != b for a, b in zip(before, after, strict=True)) == 1
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.connection.driver_connection.execute(script)
        assert [dict(row) for row in catalog.read()] == after
        for column, value in (("source_sha256", "0" * 64), ("unit_kind", SCALE.codes["field_season"])):
            with engine.connect() as connection:
                driver = connection.connection.driver_connection
                try:
                    change = "UPDATE collection_catalog.collection_item_indicators SET " + column + "=%s WHERE " + PREDICATE
                    if column == "source_sha256":
                        with pytest.raises(ForeignKeyViolation):
                            driver.execute(change, (value,))
                    else:
                        driver.execute(change, (value,))
                        with pytest.raises(Exception, match="Exact potato LAI mapping changed"):
                            driver.execute(script)
                finally:
                    driver.rollback()
            assert [dict(row) for row in catalog.read()] == after
        certificate = json.loads((ROOT / "coding/potato-lai-qualification-20261129.json").read_text(encoding="utf-8"))
        assert rule["form_contract"]["sha256"] == certificate["mappings"][0]["form_sha256"]
    finally:
        with engine.begin() as connection:
            connection.execute(text("UPDATE collection_catalog.collection_item_indicators SET binding_state=:state, review_note=:note WHERE " + PREDICATE),
                               {"state": original["binding_state"], "note": original["review_note"]})
            connection.execute(text("UPDATE collection_catalog.collection_item_versions SET state=:state,published_at=:published_at WHERE item_code=41000276"), state)
        engine.dispose()
