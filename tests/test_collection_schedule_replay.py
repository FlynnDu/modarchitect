# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 19:58
# @Author  : Codex
# @File    : test_collection_schedule_replay.py
"""新人工间隔门禁不阻断准确历史请求回读，也不扩大新写入或资料权限。"""

from copy import deepcopy
from uuid import uuid4

import pytest

from modarchitect.contracts.research.collection_settings import PlannedCollectionItem
from modarchitect.contracts.research.drafts import draft_file
from test_collection_tasks_api import maize as maize
from test_design_api import AUTH, CATALOG, ROOT, live_design_api as live_design_api
from test_four_crop_acceptance import organ_case
from test_research_application_portal import WRITE, portal as portal


def legacy_definition(original: dict, mode: str) -> dict:
    """仅在既有合格玉米人工来源上构造旧事件计划或旧重叠窗口。"""
    definition = deepcopy(original["configuration"]["definition"])
    for item in definition["collection_plan"]:
        if mode == "event":
            item.update(frequency_mode="event", interval_days=None)
            item.pop("completion_window", None)
        else:
            item.update(frequency_mode="interval", interval_days=3, local_time=None,
                        completion_window={"duration_days": 4})
    return definition


def historical_schedule(self) -> None:
    """仅建立新门禁发布前的历史配置，来源、主体和持久化校验保持真实执行。"""


@pytest.mark.parametrize("mode", ["event", "overlap"])
def test_historical_draft_replay_preserves_initial_identity_and_owner(portal, monkeypatch, mode):
    """旧准确创建只回读；改内容、改名称、新键和另一主体都不能借旧回执写入。"""
    client, original, _, _ = portal
    definition = legacy_definition(original, mode)
    configuration = draft_file(definition)
    path = ROOT + "/design-drafts"
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    params = {"version_name": "legacy-schedule"}
    with monkeypatch.context() as historical:
        historical.setattr(PlannedCollectionItem, "validate_fixed_schedule", historical_schedule)
        created = client.post(path, headers=headers, params=params, json=configuration)
        assert created.status_code == 201, created.text
    saved = created.json()
    before_read = client.get(path + "/" + saved["design_id"], headers=AUTH).raise_for_status().json()
    assert before_read["configuration"] == configuration
    for identity in ("design_id", "draft_id", "revision", "configuration_sha256", "version_name"):
        assert before_read[identity] == saved[identity]
    replay = client.post(path, headers=headers, params=params, json=configuration)
    assert replay.status_code == 200, replay.text
    assert replay.json() == saved
    changed = deepcopy(definition)
    changed["name"] += " changed"
    assert client.post(path, headers=headers, params=params, json=draft_file(changed)).status_code == 409
    assert client.post(path, headers=headers, params={"version_name": "another-name"}, json=configuration).status_code == 409
    rejected = client.post(path, headers={**AUTH, "Idempotency-Key": str(uuid4())}, params=params, json=configuration)
    assert rejected.status_code == 422, rejected.text
    for token in ("colleague", "other-company"):
        other = {**headers, "X-Enterprise-Delegation": token}
        assert client.get(path + "/" + saved["design_id"], headers=other).status_code == 404
        rejected = client.post(path, headers=other, params=params, json=configuration)
        assert rejected.status_code == 422, rejected.text
    assert client.get(path + "/" + saved["design_id"], headers=AUTH).raise_for_status().json() == before_read


@pytest.mark.parametrize("mode", ["event", "overlap"])
def test_historical_direct_publication_replay_requires_exact_revision_and_payload(portal, monkeypatch, mode):
    """准确历史发布可回读；同修订改载荷冲突，新修订及新主体仍执行新写门禁。"""
    client, original, _, _ = portal
    definition = legacy_definition(original, mode)
    body = {"name": definition["name"], "revision": 1, "composition": definition["composition"],
            "research_plan": definition}
    path = CATALOG + "/designs"
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    with monkeypatch.context() as historical:
        historical.setattr(PlannedCollectionItem, "validate_fixed_schedule", historical_schedule)
        created = client.post(path, headers=headers, json=body)
        assert created.status_code == 201, created.text
    saved = created.json()
    version_path = path + "/" + saved["design_id"] + "/versions"
    for replay_path in (path, version_path):
        replay = client.post(replay_path, headers=headers, json=body)
        assert replay.status_code == 200, replay.text
        assert replay.json() == saved
        assert client.post(replay_path, headers=headers, json={**body, "description": "changed"}).status_code == 409
    assert client.post(path, headers=headers, json={**body, "revision": 2}).status_code == 409
    rejected = client.post(version_path, headers=AUTH, json={**body, "revision": 2})
    assert rejected.status_code == 422, rejected.text
    rejected = client.post(path, headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body)
    assert rejected.status_code == 422, rejected.text
    for token in ("colleague", "other-company"):
        other = {**headers, "X-Enterprise-Delegation": token}
        assert client.get(path + "/" + saved["design_id"], headers=other).status_code == 404
        rejected = client.post(path, headers=other, json=body)
        assert rejected.status_code == 422, rejected.text
    assert client.get(path + "/" + saved["design_id"], headers=AUTH).json()["design_version_id"] == saved["design_version_id"]


@pytest.mark.parametrize("mode", ["event", "overlap"])
def test_historical_workspace_replay_without_data_is_read_only(portal, monkeypatch, mode):
    """工作区仅无资料的准确初始请求回读，资料或内容变化不能借同键绕过写入验证。"""
    client, original, _, _ = portal
    body = {"definition": legacy_definition(original, mode), "version_name": "legacy-schedule"}
    path = "/api/v1/workspace/plans"
    headers = {**WRITE, "Idempotency-Key": str(uuid4())}
    with monkeypatch.context() as historical:
        historical.setattr(PlannedCollectionItem, "validate_fixed_schedule", historical_schedule)
        created = client.post(path, headers=headers, json=body).raise_for_status()
    saved = created.json()
    replay = client.post(path, headers=headers, json=body)
    assert replay.status_code == 200, replay.text
    assert replay.json() == saved
    changed = deepcopy(body)
    changed["definition"]["name"] += " changed"
    assert client.post(path, headers=headers, json=changed).status_code == 409
    assert client.post(path, headers=headers, json={**body, "version_name": "another-name"}).status_code == 409
    rejected = client.post(path, headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=body)
    assert rejected.status_code == 422, rejected.text
    _, observations = organ_case("maize")
    rejected = client.post(path, headers=headers, json={**body, "observations": observations, "data_kind": "synthetic"})
    assert rejected.status_code == 422, rejected.text
    reopened = client.get(path + "/" + saved["design_id"]).raise_for_status().json()
    assert reopened["configuration"] == saved["configuration"]
    assert reopened["revision"] == saved["revision"]
    assert reopened.get("observations") is None


@pytest.mark.parametrize("mode", ["event", "overlap"])
def test_historical_workspace_with_stored_data_has_no_replay_exception(portal, monkeypatch, mode):
    """没有原始资料回执时保守拒绝旧带资料重放，不将当前资料误当首次请求证据。"""
    client, original, _, _ = portal
    _, observations = organ_case("maize")
    body = {"definition": legacy_definition(original, mode), "version_name": "legacy-schedule",
            "observations": observations, "data_kind": "synthetic"}
    path = "/api/v1/workspace/plans"
    headers = {**WRITE, "Idempotency-Key": str(uuid4())}
    with monkeypatch.context() as historical:
        historical.setattr(PlannedCollectionItem, "validate_fixed_schedule", historical_schedule)
        created = client.post(path, headers=headers, json=body).raise_for_status()
    saved = created.json()
    before = client.get(path + "/" + saved["design_id"]).raise_for_status().json()
    assert before["observations"] is not None
    for replay in (body, {"definition": body["definition"], "version_name": body["version_name"]}):
        rejected = client.post(path, headers=headers, json=replay)
        assert rejected.status_code == 422, rejected.text
    assert client.get(path + "/" + saved["design_id"]).raise_for_status().json() == before
