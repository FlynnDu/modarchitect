# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 21:13
# @Author  : Codex
# @File    : static_source_transition.py
"""维护窗口内显式采用静态采集：保留旧证据，新事件封存替代关系。"""

from copy import deepcopy
from datetime import timedelta

from .contracts.identifiers import identity_sha256, new_uuid7
from .system_inputs import resolve_input


def static_transitions(rows: list[dict], definition: dict, instant) -> list[dict]:
    """只合并尚未下达的准确静态任务，不触碰成功、失败或在途采集。"""
    requirements = {row["code"]: row for row in definition["collection_requirements"]}
    groups = {}
    for row in rows:
        rule = row["spec"]["rule"]
        if row["kind"] != "automatic" or rule.get("acquisition_mode") == "static_reference_v2" or row["status"] == "superseded":
            continue
        bindings = [requirements[code]["catalog_binding"] for code in rule["requirements"]]
        if not bindings or any(resolve_input(binding)["source"]["definition"]["support"].get("temporal_support") != "static" for binding in bindings):
            continue
        if row["acquisition_id"] is not None:
            continue
        key = identity_sha256(row["spec"])
        groups.setdefault(key, []).append(row)
    result = []
    for group in groups.values():
        group.sort(key=lambda row: row["business_date"])
        windows = []
        for row in group:
            day = row["business_date"]
            if windows and day == windows[-1]["end_date"] + timedelta(days=1):
                windows[-1]["end_date"] = day
            else:
                windows.append({"start_date": day, "end_date": day})
        if len(windows) > 64:
            raise ValueError("Static adoption requires at most 64 disjoint reference windows")
        spec = deepcopy(group[0]["spec"])
        spec["rule"].update(acquisition_mode="static_reference_v2", interval_days=None, local_time="02:00",
            window_start=windows[0]["start_date"].isoformat(), window_end=windows[-1]["end_date"].isoformat(),
            execution_windows=[{key: day.isoformat() for key, day in window.items()} for window in windows])
        spec["static_adoption"] = {"policy": "pending_static_events_v1", "adopted_at": instant.isoformat(),
            "replaced_events": [{"event_id": str(row["event_id"]), "identity_sha256": row["identity_sha256"]} for row in group]}
        result.append({"event_id": new_uuid7(), "study_id": group[0]["study_id"], "kind": "automatic",
            "business_date": windows[0]["start_date"], "scheduled_at": instant, "status": "planned", "spec": spec,
            "identity_sha256": identity_sha256({"study_id": str(group[0]["study_id"]), "spec": spec})})
    return result


def adopt_static_events(loop, owner, study_id, *, dispatch_paused: bool) -> dict:
    """维护入口必须停用调度后执行；一事务封存替代关系并暂停旧未执行事件。"""
    from sqlalchemy import insert, select, update
    from .persistence.study_loop_store import events, execution_index
    from .runtime.store import now

    if not dispatch_paused:
        raise ValueError("Pause collection dispatch before adopting legacy static events")
    study, version = loop.studies.applied(owner, study_id, for_execution=True)
    with loop.store.store.transaction(owner) as tx:
        tx.lock_design(study["design_id"])
        rows = [dict(row) for row in tx.connection.execute(select(events).where(events.c.study_id == study_id).with_for_update()).mappings()]
        changes = static_transitions(rows, version["definition"]["research_plan"], now())
        for change in changes:
            from uuid import UUID

            ids = [UUID(row["event_id"]) for row in change["spec"]["static_adoption"]["replaced_events"]]
            tx.connection.execute(insert(events).values(**change))
            tx.connection.execute(update(events).where(events.c.event_id.in_(ids), events.c.acquisition_id.is_(None)).values(status="superseded", superseded_by=change["event_id"]))
        if changes:
            tx.connection.execute(update(execution_index).where(execution_index.c.study_id == study_id).values(
                initial_collection_until=changes[0]["scheduled_at"], initial_dispatch_after=now()))
    return {"study_id": str(study_id), "new_event_ids": [str(row["event_id"]) for row in changes],
            "replaced_events": sum(len(row["spec"]["static_adoption"]["replaced_events"]) for row in changes)}
