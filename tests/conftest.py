# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 22:38
# @Author  : Codex
# @File    : conftest.py
"""显式区分旧地块目录的历史回归与现行固定采样单元的采用验收。"""

import pytest

from historical_input_fixtures import historical_input_adoption


@pytest.fixture
def legacy_field_directory():
    """仅供显式标记的旧地块样例回归；不修改来源、授权、录入或执行校验。"""
    with historical_input_adoption():
        yield


@pytest.fixture(autouse=True)
def isolate_unfinished_source_requests():
    """取消本例遗留来源请求，避免下一用例领取旧任务或耗尽真实共享容量。"""
    import os
    from sqlalchemy import create_engine, select
    from sqlalchemy.engine import make_url
    from modarchitect.persistence.design_store import DesignStore
    from modarchitect.persistence.source_store import SourceStore, dispatch
    from modarchitect.runtime.store import internal_principal

    address = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not address:
        yield
        return
    url = make_url(address)
    if url.host not in {"127.0.0.1", "localhost"} or not ("test" in url.database or url.database == "modarchitect_science"):
        raise RuntimeError("Queue isolation requires an explicit local test database")
    engine = create_engine(address, hide_parameters=True)
    with engine.connect() as connection:
        before = set(connection.execute(select(dispatch.c.acquisition_id)).scalars())
    # 用例执行期间不占用空闲连接；隔离迁移可安全克隆该测试库，清理时再连接。
    engine.dispose()
    try:
        yield
    finally:
        with engine.connect() as connection:
            pending = connection.execute(select(dispatch).where(dispatch.c.status.in_(
                ["queued", "dispatching", "submitted", "running", "uncertain"]))).mappings().all()
        source = SourceStore(DesignStore(engine))
        for row in pending:
            if row["acquisition_id"] not in before:
                source.cancel(internal_principal(row["owner_json"]), row["acquisition_id"])
        engine.dispose()
