# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 21:24
# @Author  : Codex
# @File    : test_static_transition_store.py
"""真实低权限事务验证历史静态事件替代及重复维护，不覆盖旧身份。"""

from copy import deepcopy
from datetime import date
from uuid import UUID

import pytest
from sqlalchemy import insert, select

from modarchitect.persistence.study_loop_store import events
from modarchitect.static_source_transition import adopt_static_events
from modarchitect.studies import ResearchStudies
from modarchitect.study_loop_routes import collection_loop
from modarchitect.system_inputs import configure_input
from modarchitect.contracts.identifiers import identity_sha256, new_uuid7
from test_collection_tasks_api import _approved_for_test, _study, maize as maize
from test_design_api import AUTH, live_design_api as live_design_api
from test_study_collection_loop import _application


def test_legacy_static_adoption_is_atomic_explicit_and_idempotent(maize, monkeypatch):
    """历史日历夹具保留数据库授权/不变量；仅替换其旧来源合同为真实静态定义。"""
    _approved_for_test(monkeypatch)
    path = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, weather_report=True)
    maize.post(path + "/collection-application", headers=AUTH,
               json={**_application(maize, path), "auto_train": False}).raise_for_status()
    identity = UUID(path.rsplit("/", 1)[1])
    service = collection_loop(ResearchStudies(maize.app.state.research_runtime))
    owner = maize.app.state.gateway.identify("owner")
    study, version = service.studies.applied(owner, identity, for_execution=True)
    replacement = deepcopy(version)
    soil = configure_input("variable_source:soil_clay@1.0.0", {"depth": "0-5cm", "statistic": "mean"})
    replacement["definition"]["research_plan"]["collection_requirements"].append(soil["requirement"])
    with service.store.store.transaction(owner) as tx:
        old = [dict(row) for row in tx.connection.execute(select(events).where(events.c.study_id == identity,
            events.c.kind == "automatic")).mappings()]
        for row in old:
            row["spec"] = deepcopy(row["spec"])
            row["spec"]["rule"]["requirements"] = [soil["requirement"]["code"]]
            row["event_id"] = new_uuid7()
            row["identity_sha256"] = identity_sha256({"spec": row["spec"], "day": row["business_date"].isoformat()})
            tx.connection.execute(insert(events).values(**row))
    monkeypatch.setattr(service.studies, "applied", lambda *args, **kwargs: (study, replacement))
    with pytest.raises(ValueError, match="Pause"):
        adopt_static_events(service, owner, identity, dispatch_paused=False)
    first = adopt_static_events(service, owner, identity, dispatch_paused=True)
    assert first["replaced_events"] == len(old) > 2
    assert len(first["new_event_ids"]) == 2
    assert adopt_static_events(service, owner, identity, dispatch_paused=True)["replaced_events"] == 0
    rows = service.store.list_events(owner, identity, date(2025, 4, 1), date(2025, 4, 9), limit=200, kind="automatic")
    original = {row["event_id"]: row for row in old}
    for row in rows:
        if row["event_id"] in original:
            assert row["status"] == "superseded" and row["acquisition_id"] is None
            assert str(row["superseded_by"]) in first["new_event_ids"]
            assert row["identity_sha256"] == original[row["event_id"]]["identity_sha256"]
        elif str(row["event_id"]) in first["new_event_ids"]:
            assert row["spec"]["rule"]["acquisition_mode"] == "static_reference_v2"
            assert len(row["spec"]["static_adoption"]["replaced_events"]) == len(old) // 2
