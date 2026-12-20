# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 12:28
# @Author  : Codex
# @File    : test_current_overview.py
"""真实 PostgreSQL、既有人工观测和工程授权下的后台全量发布。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
import os
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from batch_shared_fixtures import HEADERS, SCOPE, post, research_client as research_client
from test_dataset_snapshot_prebuild import ready_client as ready_client, single, stored_counts
from test_independent_test_pipeline import get, implement_fields
from test_shared_collection_datasets import collect_model_inputs
from test_summary_read_models import scored_case as scored_case

from modarchitect.api import create_app
from modarchitect.contracts.enterprise.identity import CompanyIdentity, EnterpriseAccessError, VerifiedPrincipal
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.overview_refresh import OverviewService, OverviewTarget, build_overview
from modarchitect.persistence import overview_store
from modarchitect.persistence.base import now
from modarchitect.persistence.training_scope_store import TrainingScopeStore
from modarchitect.published_overview import OverviewVersion
from modarchitect.study_loop import StudyCollectionLoop


def install(runtime, identity):
    """只在隔离测试模拟绑定和输入事件，训练范围来自真实采用记录。"""
    study_id = UUID(identity)
    instant = now()
    owner = VerifiedPrincipal(CompanyIdentity(SCOPE["provider_name"], SCOPE["company_id"]),
                              "business_api", "modarchitect_api", "api_key_v1", instant, instant + timedelta(minutes=10))
    scope = TrainingScopeStore(runtime.designs.store).read(owner, study_id)
    version = OverviewVersion(owner.company, identity_sha256([identity, scope and scope["scope_sha256"]]),
                              identity_sha256({"adoption": 1, "rules": "fixture-v1"}), 1)
    target = OverviewTarget(study_id, scope and scope["scope_id"], version, owner.expires_at)
    service = OverviewService(runtime, Mock(return_value=target), refresh=True, views={"readiness", "growth"})
    runtime.overviews = service
    return owner, service, target


def test_background_publication_serves_both_views_without_rebuilding(ready_client, monkeypatch):
    """先核原版分区，再证明同代只构建一次，概览读取和缺失时均不构表或写入历史。"""
    client = ready_client
    _, ids, site = implement_fields(client)
    for index in range(3):
        collect_model_inputs(client, site + index)
    anchor = "/studies/" + ids[0]
    post(client, anchor + "/training-scope", {
        "study_ids": ids[:2], "independent_test_study_ids": ids[2:],
    }).raise_for_status()
    original = get(client, anchor + "/training-readiness").raise_for_status().json()
    path = anchor + "/published-overview"
    assert get(client, path, view="readiness").raise_for_status().json() == {"status": "unavailable"}
    runtime = client.app.state.research_runtime
    owner, service, target = install(runtime, ids[0])
    builds = []
    readiness = StudyCollectionLoop.readiness

    def count(loop, *args, **kwargs):
        """记录完整读取和各成员构表。"""
        builds.append(args[1])
        return readiness(loop, *args, **kwargs)

    monkeypatch.setattr(StudyCollectionLoop, "readiness", count)
    assert get(client, path, view="growth").json() == {"status": "pending_refresh"}
    assert service.run_next(owner, target.study_id) == "idle"
    with runtime.designs.store.transaction(owner) as tx:
        assert service.request(tx, target.study_id)
        assert not service.request(tx, target.study_id)
    assert get(client, path, view="readiness").json() == {"status": "pending_refresh"}
    assert builds == []
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(service.run_next, [owner, owner], [target.study_id] * 2)) == ["idle", "published"]
    ready = get(client, path, view="readiness").raise_for_status().json()
    growth = get(client, path, view="growth").raise_for_status().json()
    assert ready["generation"] == growth["generation"] == 1
    assert ready["as_of"] == growth["as_of"]
    assert ready["data"]["dataset_summary"] == original["dataset_summary"]
    assert ready["data"]["dataset_sha256"] == original["dataset_sha256"]
    assert "training_submission" not in ready["data"]
    assert "dataset_snapshots" not in growth["data"]
    card = growth["data"]["dataset_card"]
    assert [card[k] for k in ("training_rows", "dev_validation_rows", "independent_test_rows")] == [18, 6, 12]
    assert sorted(builds) == sorted(UUID(i) for i in [ids[0], *ids])
    assert service.run_next(owner, target.study_id) == "idle"
    assert stored_counts(client, anchor) == (0, 0, 0)


@pytest.fixture
def pending(ready_client):
    """没有已采用观测的真实研究，登记一次刷新。"""
    anchor, _ = single(ready_client, collect=False)
    owner, service, target = install(ready_client.app.state.research_runtime, anchor.split("/")[-1])
    with service.store.transaction(owner) as tx:
        assert service.request(tx, target.study_id)
    return owner, service, target


def test_new_generation_supersedes_inflight_build(pending, monkeypatch):
    """计算期间原件修订，旧结果即使先完成也不能发布。"""
    from modarchitect import overview_refresh

    owner, service, target = pending
    build = overview_refresh.build_overview
    revised = replace(target, version=replace(target.version, generation=2, input_sha256=identity_sha256({"revision": 2})))

    def during_build(*args):
        """计算已结束，在写入前提交下一代事件。"""
        result = build(*args)
        service.resolve.return_value = revised
        with service.store.transaction(owner) as tx:
            assert service.request(tx, revised.study_id)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(overview_refresh, "build_overview", during_build)
        assert service.run_next(owner, target.study_id) == "superseded"
    assert service.read(owner, target.study_id, "growth") == {"status": "pending_refresh"}
    assert service.run_next(owner, target.study_id) == "published"
    result = service.read(owner, target.study_id, "readiness")
    assert result["generation"] == 2 and result["data"]["status"] != "ready"
    with service.store.transaction(owner) as tx:
        assert not service.request(tx, target.study_id)
    service.resolve.return_value = target
    assert service.read(owner, target.study_id, "readiness") == {"status": "pending_refresh"}


def test_expired_lease_cannot_publish_even_for_same_generation(pending):
    """同代任务中断后可再领。原租约迟到的成功回执不能抢先发布或覆盖。"""
    owner, service, target = pending
    table = overview_store.current
    content, summary = build_overview(service.runtime, owner, target)
    with service.store.transaction(owner) as tx:
        job = overview_store.claim(tx, service.lease, target.study_id)
        tx.connection.execute(update(table).where(table.c.study_id == target.study_id).values(
            lease_until=now() - timedelta(seconds=1)))
        assert not overview_store.publish(tx, job, now(), None, {})
        replacement = overview_store.claim(tx, service.lease, target.study_id)
        assert replacement["lease_id"] != job["lease_id"]
        assert not overview_store.publish(tx, job, now(), None, {})
        assert overview_store.publish(tx, replacement, now(), content, summary)
        assert not overview_store.publish(tx, replacement, now(), None, {})
    assert service.read(owner, target.study_id, "readiness")["data"] == summary["readiness"]


def test_revoked_build_and_failure_do_not_publish(pending, monkeypatch):
    """发布前撤权、计算异常都不留下半份摘要或隐式重试。"""
    owner, service, target = pending
    table = overview_store.current
    with monkeypatch.context() as patch:
        patch.setattr("modarchitect.overview_refresh.build_overview", Mock(side_effect=RuntimeError("fixture")))
        with pytest.raises(RuntimeError, match="fixture"):
            service.run_next(owner, target.study_id)
    assert service.run_next(owner, target.study_id) == "idle"
    with service.store.transaction(owner) as tx:
        tx.connection.execute(update(table).where(table.c.study_id == target.study_id).values(
            lease_until=now() - timedelta(seconds=1)))
    service.resolve.side_effect = [target, None]
    with pytest.raises(EnterpriseAccessError):
        service.run_next(owner, target.study_id)
    service.resolve.side_effect = None
    assert service.read(owner, target.study_id, "growth") == {"status": "pending_refresh"}
    service.resolve.return_value = None
    with pytest.raises(EnterpriseAccessError):
        service.read(owner, target.study_id, "growth")
    service.resolve.return_value = replace(target, version=replace(target.version, generation=2))
    with service.store.transaction(owner) as tx:
        assert service.request(tx, target.study_id)
    assert service.run_next(owner, target.study_id) == "published"


def test_database_scope_integrity_and_switches(pending, ready_client):
    """跨企业行不可见。单端停用不影响另一端，摘要损坏时不回退。"""
    owner, service, target = pending
    table = overview_store.current
    assert service.run_next(owner, target.study_id) == "published"
    with service.store.transaction(replace(owner, company=CompanyIdentity(owner.company.source, 2))) as tx:
        assert tx.connection.scalar(select(table.c.study_id).where(table.c.study_id == target.study_id)) is None
    service.refresh = False
    service.views = {"growth"}
    assert service.run_next(owner, target.study_id) == "disabled"
    assert service.read(owner, target.study_id, "readiness") == {"status": "unavailable"}
    assert service.read(owner, target.study_id, "growth")["status"] == "current"
    service.resolve.return_value = replace(target, scope_id=uuid4())
    assert service.read(owner, target.study_id, "growth") == {"status": "pending_refresh"}
    for invalid in (replace(target, study_id=uuid4()), replace(target, valid_until=None)):
        service.resolve.return_value = invalid
        with pytest.raises(EnterpriseAccessError):
            service.read(owner, target.study_id, "growth")
    service.resolve.return_value = target
    with service.store.transaction(owner) as tx:
        tx.connection.execute(update(table).where(table.c.study_id == target.study_id).values(summary_sha256="0" * 64))
    assert service.read(owner, target.study_id, "growth") == {"status": "unavailable"}
    service.resolve.return_value = None
    path = "/studies/%s/published-overview" % target.study_id
    assert get(ready_client, path, view="growth").status_code == 403


def test_changed_scope_excludes_previous_score_but_keeps_history(scored_case):
    """同一研究缩小范围后，历史 D01 仍可追溯，旧成员的统计和独立评分不属于新范围。"""
    client, anchor, started, _ = scored_case
    old = get(client, anchor + "/training-scope").raise_for_status().json()["scope"]
    identity = anchor.split("/")[-1]
    post(client, anchor + "/training-scope", {
        "expected_scope_id": old["scope_id"], "study_ids": [identity],
    }).raise_for_status()
    owner, service, target = install(client.app.state.research_runtime, identity)
    with service.store.transaction(owner) as tx:
        assert service.request(tx, target.study_id)
    assert service.run_next(owner, target.study_id) == "published"
    data = service.read(owner, target.study_id, "growth")["data"]
    assert data["dataset_card"]["status"] == "draft_preview"
    assert data["dataset_card"]["independent_test_rows"] == 0
    assert data["training_card"]["run_id"] is None
    assert data["independent_validation_card"]["status"] == "not_configured"
    history = get(client, anchor + "/dataset-snapshots").raise_for_status().json()
    assert history["items"][0]["dataset_snapshot_id"] == started["dataset_snapshot_id"]


def test_server_installation_and_paused_refresh(pending, monkeypatch):
    """服务端按配置安装。停刷新仍接收失效，事务回滚不影响已发布的上一代。"""
    owner, service, target = pending
    assert service.run_next(owner, target.study_id) == "published"
    monkeypatch.setenv("MODARCHITECT_READINESS_DIRECT", "1")
    monkeypatch.delenv("MODARCHITECT_GROWTH_DIRECT", raising=False)
    monkeypatch.delenv("MODARCHITECT_READINESS_REFRESH", raising=False)
    app = create_app(database_url=os.environ["MODARCHITECT_TEST_DATABASE_URL"],
                     api_key=HEADERS["X-Modarchitect-Api-Key"], authentication_mode="api_key",
                     overview_resolver=service.resolve)
    path = "/studies/%s/published-overview" % target.study_id
    with TestClient(app) as client:
        paused = app.state.research_runtime.overviews
        assert paused.run_next(owner) == "disabled"
        assert get(client, path, view="growth").json() == {"status": "unavailable"}
        assert get(client, path, view="readiness").json()["status"] == "current"
        service.resolve.return_value = replace(target, version=replace(target.version, generation=2))
        with pytest.raises(RuntimeError, match="rollback"):
            with paused.store.transaction(owner) as tx:
                assert paused.request(tx, target.study_id)
                raise RuntimeError("rollback")
        service.resolve.return_value = target
        assert get(client, path, view="readiness").json()["generation"] == 1
        for generation in (2, 3):
            service.resolve.return_value = replace(target, version=replace(target.version, generation=generation))
            with paused.store.transaction(owner) as tx:
                assert paused.request(tx, target.study_id)
        assert get(client, path, view="readiness").json() == {"status": "pending_refresh"}
    assert service.run_next(owner, target.study_id) == "published"
    assert service.read(owner, target.study_id, "readiness")["generation"] == 3
    assert service.run_next(owner, target.study_id) == "idle"
