# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 14:39
# @Author  : Codex
# @File    : test_study_loop_migration.py
"""在专用空库真实验证0028迁移、无证据回退及重新升级。"""

import os

from alembic import command
import pytest
from sqlalchemy import create_engine, text

from modarchitect.persistence.migrate import migration_config


def test_empty_collection_loop_upgrade_downgrade_and_reupgrade():
    """准确目录回退保留冻结触发器，强制RLS随重新升级恢复。"""
    url = os.getenv("MODARCHITECT_TEST_MIGRATION_DATABASE_URL")
    if not url:
        pytest.skip("A dedicated empty migration database is required")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT to_regclass('public.research_designs')")).scalar_one() is None
            connection.rollback()
            config = migration_config()
            config.attributes["connection"] = connection
            command.upgrade(config, "0028")
            command.downgrade(config, "0027")
            assert connection.execute(text("SELECT to_regclass('public.research_collection_calendar')")).scalar_one() is None
            assert connection.execute(text("SELECT count(*) FROM model_component_definitions WHERE code='research_training_diagnostics'")).scalar_one() == 0
            assert connection.execute(text("SELECT tgenabled FROM pg_trigger WHERE tgrelid='model_component_definitions'::regclass AND tgname='immutable_research'")).scalar_one() == "O"
            connection.commit()
            command.upgrade(config, "0028")
            assert connection.execute(text("SELECT count(*) FROM pg_class WHERE relname IN ('research_collection_applications','research_collection_calendar','research_collection_source_retries') AND relrowsecurity AND relforcerowsecurity")).scalar_one() == 3
    finally:
        engine.dispose()
