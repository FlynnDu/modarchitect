# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 23:01
# @Author  : Codex
# @File    : test_manual_dispatch_migration.py
"""在本地独立克隆库验证0043存量升级、恢复意图和精确列授权。"""

import os
from uuid import uuid4

from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from modarchitect.persistence.design_store import DesignStore
from modarchitect.persistence.migrate import migration_config


def test_existing_0043_data_upgrades_without_losing_work_or_auto_cutoff():
    """复制本任务测试库后回到0043模式再升级；原库和预览库均不变。"""
    app = make_url(os.environ["MODARCHITECT_TEST_DATABASE_URL"])
    admin = make_url(os.environ["MODARCHITECT_TEST_MIGRATION_DATABASE_URL"])
    assert app.host == admin.host == "127.0.0.1" and app.port == admin.port == 15457
    assert app.database.startswith("modarchitect_batch_shared_test_dispatch_")
    name = "modarchitect_batch_shared_test_0044_" + uuid4().hex[:12]
    parent = create_engine(admin.set(database="postgres"), hide_parameters=True)
    with parent.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql('CREATE DATABASE "' + name + '" TEMPLATE "' + app.database + '"')
    parent.dispose()
    engine = create_engine(admin.set(database=name), hide_parameters=True)
    tables = ("research_collection_tasks", "research_shared_observations", "research_collection_adoptions")
    with engine.begin() as connection:
        config = migration_config()
        config.attributes["connection"] = connection
        # 仅清除这份可清理克隆库的新信号，形成旧0043没有该列的真实模式。
        connection.execute(text("UPDATE research_collection_execution_index SET manual_dispatch_after=NULL"))
        command.downgrade(config, "0043")
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0043"
        counts = {table: connection.scalar(text("SELECT count(*) FROM " + table)) for table in tables}
        cutoffs = list(connection.execute(text("SELECT study_id,initial_collection_until,initial_dispatch_after FROM research_collection_execution_index ORDER BY study_id")))
        pending = connection.scalar(text("""SELECT count(*) FROM research_collection_execution_index x
            JOIN research_collection_applications a USING(study_id) WHERE a.status='active' AND EXISTS(
            SELECT 1 FROM research_collection_calendar e WHERE e.study_id=x.study_id AND e.kind='manual'
            AND e.task_id IS NULL AND e.status NOT IN ('superseded','not_applicable'))"""))
        assert pending > 0, "The migration fixture must include actual pending manual work"
        command.upgrade(config, "0044")
        assert connection.scalar(text("SELECT count(*) FROM research_collection_execution_index WHERE manual_dispatch_after IS NOT NULL")) == pending
        assert list(connection.execute(text("SELECT study_id,initial_collection_until,initial_dispatch_after FROM research_collection_execution_index ORDER BY study_id"))) == cutoffs
        assert {table: connection.scalar(text("SELECT count(*) FROM " + table)) for table in tables} == counts
        # 保留0043→0044恢复信号的独立断言，再升到当前head执行元数据检查。
        command.upgrade(config, "head")
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0045"
        assert {table: connection.scalar(text("SELECT count(*) FROM " + table)) for table in tables} == counts
        command.check(config)
        print("MANUAL_MIGRATION", {"pending_recovered": pending, "historical_counts": counts, "signal_recovery_revision": "0044", "head": "0045"})
    runtime = create_engine(app.set(database=name), hide_parameters=True)
    try:
        DesignStore(runtime).verify_runtime_role()
    finally:
        runtime.dispose()
        engine.dispose()
