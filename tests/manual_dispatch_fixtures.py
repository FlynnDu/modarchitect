# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 22:54
# @Author  : Codex
# @File    : manual_dispatch_fixtures.py
"""验收调用方显式推进后台物化，避免让GET或实施HTTP重新承担同步下发。"""

from uuid import UUID

from sqlalchemy import select

from modarchitect.persistence.base import internal_principal
from modarchitect.persistence.collection_tables import execution_index
from modarchitect.studies import ResearchStudies
from modarchitect.study_loop_routes import collection_loop


def service_owner(client, study_id):
    """按真实持久索引恢复本测试创建的执行主体，与dispatcher采用相同身份来源。"""
    study_id = UUID(str(study_id))
    store = client.app.state.research_runtime.designs.store
    with store.engine.connect() as connection:
        owner = connection.execute(select(execution_index.c.owner_json).where(execution_index.c.study_id == study_id)).scalar_one()
    return collection_loop(ResearchStudies(client.app.state.research_runtime)), internal_principal(owner), study_id


def materialize_study(client, study_id):
    """显式完成本研究的后台步骤；每次生产物化内部仍按20条短事务执行。"""
    service, owner, study_id = service_owner(client, study_id)
    while service.materialize(owner, study_id, limit=500) == 500:
        pass
