# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 13:34
# @Author  : Codex
# @File    : test_daily_training.py
"""每日训练按真实采集质量及截止日运行，重复调度不重复创建训练。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import func, select

from test_collection_tasks_api import _approved_for_test, _study, maize as maize
from test_design_api import AUTH, SELECTION, live_design_api as live_design_api
from test_research_runtime import WORKER, ScientificRunner, calculate_next, profiles_file
from test_study_collection_loop import _application, _submit_model

from modarchitect.collection_tasks import BUSINESS_ZONE
from modarchitect.study_calendar import ActivateCollection
from modarchitect.persistence.study_loop_store import StudyLoopStore, execution_index
from modarchitect.runtime.store import internal_principal, runs


def test_daily_time_requires_auto_training():
    """错误时刻或关闭自动训练的矛盾配置不进入持久层。"""
    for body in ({"auto_train": False, "daily_training_time": "08:00"}, {"daily_training_time": "25:00"}):
        with pytest.raises(ValueError):
            ActivateCollection.model_validate(body)


@pytest.mark.parametrize("new_policy", [False, True])
def test_daily_training_waits_then_freezes_one_concurrent_run(maize, monkeypatch, tmp_path, new_policy):
    """首日缺资料无运行，补录次日训练，并发只生成一个快照/运行及可复用模型。"""
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    _approved_for_test(monkeypatch)
    instant = datetime.now(timezone.utc)
    today = instant.astimezone(BUSINESS_ZONE).date()
    start = today - timedelta(days=20)
    monkeypatch.setitem(SELECTION, "season_start", start.isoformat())
    monkeypatch.setitem(SELECTION, "season_end", today.isoformat())
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, start=start.isoformat(), end=today.isoformat(), component_revision=2,
                   collection_timing={"version": "1.0", "manual_interval_days": 2} if new_policy else None,
                   observation_alignment={"version": "1.0", "purpose": "retrospective", "incomplete_rows": "reject",
                       "past_inputs": [{"variable_code": "lai", "max_age_days": 2, "rationale": "模拟回顾性配对合同验收"}]} if new_policy else None)
    body = {**_application(maize, study), "daily_training_time": "00:00"}
    maize.post(study + "/collection-application", headers=AUTH, json=body).raise_for_status()
    monkeypatch.setattr("modarchitect.study_loop_routes.require_collection_instance", lambda *args: None)
    discovered = {}

    def current_study(store):
        """只限定调度发现范围，避免共享隔离库其他用例占满20项批次。"""
        identity = UUID(study.rsplit("/", 1)[-1])
        with store.store.engine.connect() as connection:
            principal = connection.execute(select(execution_index.c.owner_json).where(
                execution_index.c.study_id == identity)).scalar_one()
        discovered.update(store=store, owner=internal_principal(principal), identity=identity)
        return [(discovered["owner"], identity)]

    monkeypatch.setattr(StudyLoopStore, "due_studies", current_study)

    def tick(logical):
        """只替换海豚核验边界，真实API和日周期事务继续执行。"""
        return maize.post("/internal/v1/collection-calendar/tick", headers=WORKER, json={
            "scheduler_instance_id": "123", "scheduled_at": logical.replace(second=0, microsecond=0).isoformat()}).raise_for_status().json()

    tick(instant)
    first = maize.get(study + "/training", headers=AUTH).raise_for_status().json()
    assert len(first["daily_training"]) == 1
    assert first["training"]["status"] == "waiting_collection"
    assert first["application"]["run_id"] is None
    rows = maize.get(study + "/collection-calendar", headers=AUTH, params={
        "start_date": start.isoformat(), "end_date": today.isoformat(), "limit": 200}).raise_for_status().json()["items"]
    for row in rows:
        if row["rule"]["use"] == "model":
            _submit_model(maize, study, row).raise_for_status()
    if not new_policy:
        tick(instant)
        assert maize.get(study + "/collection-application", headers=AUTH).json()["run_id"] is None
    tomorrow = instant if new_policy else instant + timedelta(days=1)
    monkeypatch.setattr("modarchitect.study_loop.now", lambda: tomorrow)
    monkeypatch.setattr("modarchitect.daily_training.now", lambda: tomorrow)
    with ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(lambda i: tick(tomorrow) if i != 1 else maize.post(
            study + "/initial-training", headers=AUTH).raise_for_status(), range(3)))
    started = maize.get(study + "/collection-application", headers=AUTH).raise_for_status().json()
    assert started["run_id"] and started["dataset_id"]
    tick(tomorrow)
    assert maize.get(study + "/collection-application", headers=AUTH).json()["run_id"] == started["run_id"]
    calculate_next(maize, ScientificRunner())
    tick(tomorrow)
    finished = maize.get(study + "/training", headers=AUTH).raise_for_status().json()
    assert len(finished["daily_training"]) == (1 if new_policy else 2)
    assert finished["application"]["model_id"]
    assert finished["training"]["status"] == "succeeded"
    if not new_policy:
        assert finished["daily_training"][1]["training_json"]["status"] == "waiting_collection"
    assert finished["application"]["dataset_id"] == started["dataset_id"]
    with ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(lambda i: tick(tomorrow) if i == 0 else maize.post(
            study + "/initial-training", headers=AUTH).raise_for_status(), range(3)))
    with discovered["store"].store.transaction(discovered["owner"]) as tx:
        assert tx.connection.execute(select(func.count()).select_from(runs).where(
            runs.c.study_id == discovered["identity"], runs.c.kind == "train")).scalar_one() == 1
    if new_policy:
        dataset = maize.get(study + "/datasets/" + started["dataset_id"], headers=AUTH).raise_for_status().json()
        assert dataset["observation_alignment"]["values"]
        assert all(row["age_days"] == 0 for row in dataset["observation_alignment"]["values"])
        assert finished["training"]["training_input_sha256"]
    assert maize.get(study + "/collection-application", headers={**AUTH, "X-Enterprise-Delegation": "other-company"}).status_code in {403, 404}


@pytest.mark.parametrize("case", ["before_time", "paused", "future", "after_season"])
def test_daily_clock_boundaries(case, monkeypatch):
    """逻辑时刻、暂停及观察期边界不产生无资格周期。"""
    from types import SimpleNamespace
    from unittest.mock import Mock
    from uuid import uuid4
    from modarchitect.daily_training import advance_daily_training

    clock = datetime(2026, 11, 28, 7, 59, tzinfo=BUSINESS_ZONE)
    monkeypatch.setattr("modarchitect.daily_training.now", lambda: clock)
    store = Mock()
    store.read.return_value = {"settings_json": {"daily_training_time": "08:00", "auto_train": True},
                              "status": "paused" if case == "paused" else "active", "created_at": clock - timedelta(days=3)}
    store.daily_cycles.return_value = []
    studies = Mock()
    studies.applied.return_value = ({"observation_end": (clock - timedelta(days=2) if case == "after_season" else clock).date()}, {})
    if case == "after_season":
        store.read.return_value["settings_json"]["daily_training_time"] = "00:00"
    loop = SimpleNamespace(store=store, studies=studies)
    if case == "future":
        with pytest.raises(ValueError, match="future"):
            advance_daily_training(loop, None, uuid4(), clock + timedelta(minutes=1))
    else:
        advance_daily_training(loop, None, uuid4(), clock)
    store.daily_training.assert_not_called()
