# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:31
# @Author  : Codex
# @File    : test_batch_shared_migration.py
"""从独立空库跑完整版本链与低权角色检查，已安装库的局部修正不能代替此验收。"""

import json
import os
from pathlib import Path
import re
from uuid import uuid4

from alembic import command
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from modarchitect.persistence.design_store import DesignStore
from modarchitect.persistence.migrate import migration_config


def test_fresh_database_replays_all_migrations_and_matches_metadata():
    """只在本任务15457专用实例另建空库，预览库及既有验收事实不动。"""
    address = os.getenv("MODARCHITECT_TEST_MIGRATION_DATABASE_URL")
    if not address:
        pytest.skip("Requires the explicitly isolated migration role")
    admin, application = (
        make_url(address),
        make_url(os.environ["MODARCHITECT_TEST_DATABASE_URL"]),
    )
    assert (
        admin.host == application.host == "127.0.0.1"
        and admin.port == application.port and admin.port in (15457, 15482)
    )
    assert admin.database.startswith("modarchitect_batch_shared_test_")
    assert re.fullmatch(r"[a-z][a-z0-9_]+", application.username)
    name = "modarchitect_batch_shared_test_fresh_" + uuid4().hex[:12]
    parent = create_engine(admin, hide_parameters=True)
    with parent.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql('CREATE DATABASE "' + name + '"')
    parent.dispose()
    migration = create_engine(admin.set(database=name), hide_parameters=True)
    try:
        with migration.connect() as connection:
            config = migration_config()
            config.attributes["connection"] = connection
            command.upgrade(config, "0037")
            command.downgrade(config, "0036")
            command.upgrade(config, "0065_archive_digest")
        grants = (
            Path(__file__).parents[1] / "coding/deployments/examples/app-grants.sql"
        ).read_text(encoding="utf-8")
        with migration.connect() as connection:
            config = migration_config()
            config.attributes["connection"] = connection
            connection.commit()
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0065_archive_digest"
            connection.commit()
            command.downgrade(config, "0043")
            with pytest.raises(RuntimeError, match="forward corrective"):
                command.downgrade(config, "0042")
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0043"
            connection.commit()
            command.upgrade(config, "head")
            connection.execute(text(grants.replace("modarchitect_app", application.username)))
            connection.commit()
            command.check(config)
        runtime = create_engine(application.set(database=name), hide_parameters=True)
        try:
            DesignStore(runtime).verify_runtime_role()
        finally:
            runtime.dispose()
        result = (
            Path(__file__).parents[1]
            / ".scratch/batch-shared/fresh-migration-result.json"
        )
        result.parent.mkdir(parents=True, exist_ok=True)
        result.write_text(
            json.dumps(
                {
                    "database": name,
                    "port": admin.port,
                    "head": "0066_structured",
                    "metadata": "matched",
                    "runtime_role": "verified",
                    "original_data": "retained",
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    finally:
        migration.dispose()


def test_all_27_scientific_profiles_share_identical_columns_types_and_checks():
    """二十七类数值列、精度及有限值、整数和范围约束必须完全同源。"""
    from sqlalchemy import Numeric, CheckConstraint
    from sqlalchemy.dialects.postgresql import dialect
    from modarchitect.persistence.collection_archive_store import archive_tables
    from modarchitect.persistence.shared_collection_tables import RESULT_TABLES
    from modarchitect.collection_archives import archive_manifest

    legacy = archive_tables()
    profiles = archive_manifest("2026-12-03.1")["profiles"]
    assert len(profiles) == len(RESULT_TABLES) == 27

    def science(table):
        columns = {
            col.name: (
                str(col.type.compile(dialect=dialect())),
                col.type.precision,
                col.type.scale,
                col.nullable,
            )
            for col in table.c
            if isinstance(col.type, Numeric)
        }
        checks = {
            str(check.sqltext)
            for check in table.constraints
            if isinstance(check, CheckConstraint)
            and any(code in str(check.sqltext) for code in columns)
        }
        return columns, checks

    for profile in profiles:
        assert science(legacy[profile["code"]]) == science(
            RESULT_TABLES[profile["code"]]
        ), profile["code"]


def test_real_pg_all_27_profiles_have_identical_scientific_columns_and_checks():
    """真实库逐列逐约束核对，元数据相同不能掩盖已安装SQL漂移。"""
    from sqlalchemy import Numeric, inspect
    from modarchitect.collection_archives import archive_manifest
    from modarchitect.persistence.shared_collection_tables import RESULT_TABLES

    address = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not address:
        pytest.skip("Requires the explicitly isolated PostgreSQL acceptance database")
    engine = create_engine(address, hide_parameters=True)
    try:
        inspector = inspect(engine)
        for profile in archive_manifest("2026-12-03.1")["profiles"]:

            def science(name):
                columns = {
                    column["name"]: (str(column["type"]), column["nullable"])
                    for column in inspector.get_columns(name, schema="public")
                    if isinstance(column["type"], Numeric)
                }
                checks = {
                    row["sqltext"]
                    for row in inspector.get_check_constraints(name, schema="public")
                    if any(
                        re.search(r"\b" + re.escape(code) + r"\b", row["sqltext"])
                        for code in columns
                    )
                }
                return columns, checks

            assert science(profile["storage_table"]) == science(
                RESULT_TABLES[profile["code"]].name
            ), profile["code"]
    finally:
        engine.dispose()
