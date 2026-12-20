# -*- coding: utf-8 -*-
# @Time    : 2026/12/15 19:12
# @Author  : Codex
# @File    : test_published_overview.py
"""用无日历合成绑定核对受权摘要读取，外部授权与后台发布仅模拟合同。"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from modarchitect.contracts.enterprise.identity import CompanyIdentity, EnterpriseAccessError, VerifiedPrincipal
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.dataset_partitions import PartitionViolation, validate_partition_originals
from modarchitect.published_overview import OverviewVersion, PublishedOverview, read_published_overview


NOW = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)
COMPANY = CompanyIdentity("contract-test", 1)
OWNER = VerifiedPrincipal(COMPANY, "business_api", "modarchitect_api", "api_key_v1",
                          NOW - timedelta(minutes=2), NOW + timedelta(minutes=2))
MEMBERS = [
    {"study_id": "00000000-0000-4000-8000-000000000011", "binding_id": "8101", "binding_revision": 1,
     "plot_id": "7001", "season_ref": "demo-season-a2", "season_revision": 2, "dataset_role": "train", "boundary": "a"},
    {"study_id": "00000000-0000-4000-8000-000000000012", "binding_id": "8102", "binding_revision": 1,
     "plot_id": "7002", "season_ref": "demo-season-b1", "season_revision": 1, "dataset_role": "independent_test", "boundary": "b"},
]
ACCESS = {"workspace": "1001", "design_version_id": "00000000-0000-4000-8000-000000000001",
          "authorization_revision": 3, "members": MEMBERS}
INPUTS = {"business_date": "2026-12-15", "rule": "r1", "dictionary": "d1", "artifact": "a1",
          "observation_revision": 1, "adoption": 1, "product": 1, "run_attempt": 1, "score": 1}
CURRENT = OverviewVersion(COMPANY, identity_sha256(ACCESS), identity_sha256(INPUTS), 7)
VIEWS = {
    "readiness": {"status": "ready", "training_rows": 8, "dev_validation_rows": 2, "independent_test_rows": 10},
    "growth": {"summary": {"snapshot_code": "D01"}, "dataset_card": {"snapshot_code": "D01"},
               "training_card": {"attempt": 1}, "independent_validation_card": {"status": "pending"}},
}
PUBLISHED = PublishedOverview(CURRENT, NOW - timedelta(minutes=1), NOW + timedelta(minutes=4),
                              VIEWS, identity_sha256(VIEWS))


@pytest.mark.parametrize("enabled", [set(), {"growth"}, {"readiness"}, {"growth", "readiness"}])
def test_overview_uses_only_one_published_read(enabled):
    """各入口可单独关闭，只有命中才返回本入口副本，服务接口没有任何写能力。"""
    for view, payload in VIEWS.items():
        read = Mock(return_value=PUBLISHED)
        result = read_published_overview(OWNER, CURRENT, view, read, now=NOW, enabled=view in enabled)
        if view not in enabled:
            assert result == {"status": "unavailable"}
            read.assert_not_called()
            continue
        read.assert_called_once_with(OWNER, CURRENT.scope_sha256)
        assert result == {"status": "current", "as_of": PUBLISHED.as_of.isoformat(), "generation": 7, "data": payload}
        result["data"].clear()
        assert identity_sha256(VIEWS) == PUBLISHED.summary_sha256


@pytest.mark.parametrize("view", VIEWS)
def test_no_legacy_fallback_for_missing_expired_corrupt_or_late_overview(view):
    """未命中、旧代次或过期不回读历史，不产生任务或冻结。损坏数据不可见。"""
    for published in (None, replace(PUBLISHED, valid_until=NOW), replace(PUBLISHED, as_of=NOW + timedelta(seconds=1)),
                      replace(PUBLISHED, version=replace(CURRENT, generation=6))):
        read = Mock(return_value=published)
        assert read_published_overview(OWNER, CURRENT, view, read, now=NOW, enabled=True) == {"status": "pending_refresh"}
        read.assert_called_once()
    for key in INPUTS:
        current = replace(CURRENT, input_sha256=identity_sha256({**INPUTS, key: "changed"}))
        result = read_published_overview(OWNER, current, view, Mock(return_value=PUBLISHED), now=NOW, enabled=True)
        assert result == {"status": "pending_refresh"}
    for broken in (replace(PUBLISHED, summary_sha256="0" * 64),
                   replace(PUBLISHED, summary={**VIEWS, "invalid": float("nan")}),
                   replace(PUBLISHED, summary={}, summary_sha256=identity_sha256({}))):
        result = read_published_overview(OWNER, CURRENT, view, Mock(return_value=broken), now=NOW, enabled=True)
        assert result == {"status": "unavailable"}


@pytest.mark.parametrize("view", VIEWS)
def test_revocation_and_changed_bindings_never_serve_old_views(view):
    """未授权不访问资料库，旧成员、角色、季次、边界及企业都不能沿用。"""
    for owner, current in ((None, CURRENT), (OWNER, None), (OWNER, {}), (replace(OWNER, expires_at=NOW), CURRENT),
                           (OWNER, replace(CURRENT, company=None)),
                           (OWNER, replace(CURRENT, scope_sha256=None)),
                           (replace(OWNER, subject="collector"), CURRENT),
                           (OWNER, replace(CURRENT, scope_sha256="missing")),
                           (replace(OWNER, company=CompanyIdentity("contract-test", 2)), CURRENT)):
        read = Mock(return_value=PUBLISHED)
        with pytest.raises(EnterpriseAccessError):
            read_published_overview(owner, current, view, read, now=NOW, enabled=True)
        read.assert_not_called()
    changes = [{"members": MEMBERS[:1]}, {"authorization_revision": 4}, {"workspace": "other"}, {"design_version_id": "new"}]
    for key in ("binding_revision", "dataset_role", "boundary", "season_revision"):
        changes.append({"members": [MEMBERS[0], {**MEMBERS[1], key: "changed"}]})
    for change in changes:
        current = replace(CURRENT, scope_sha256=identity_sha256({**ACCESS, **change}))
        with pytest.raises(EnterpriseAccessError):
            read_published_overview(OWNER, current, view, Mock(return_value=PUBLISHED), now=NOW, enabled=True)


def test_closed_or_incomplete_overview_cannot_supply_training_readiness():
    """未启用、版本不全、入口缺字段时不可用，不读取其他入口。"""
    reader = Mock(return_value=PUBLISHED)
    assert read_published_overview(OWNER, CURRENT, "growth", reader, now=NOW) == {"status": "unavailable"}
    for current in (replace(CURRENT, generation=0), replace(CURRENT, input_sha256=""), replace(CURRENT, input_sha256=None)):
        assert read_published_overview(OWNER, current, "readiness", reader, now=NOW, enabled=True) == {"status": "unavailable"}
    reader.assert_not_called()
    for view in VIEWS:
        summary = {**VIEWS, view: {}}
        reader.return_value = replace(PUBLISHED, summary=summary, summary_sha256=identity_sha256(summary))
        assert read_published_overview(OWNER, CURRENT, view, reader, now=NOW, enabled=True) == {"status": "unavailable"}


def test_invalid_publication_metadata_is_not_current():
    """损坏的版本、时间类型、时区或有效区间均不可用于展示。"""
    current = replace(CURRENT, generation=1)
    valid = replace(PUBLISHED, version=current)
    for invalid in ({}, replace(valid, version=replace(current, generation=True)), replace(valid, version=None),
                    replace(valid, as_of=None), replace(valid, valid_until="invalid"),
                    replace(valid, valid_until=valid.as_of), replace(valid, as_of=valid.valid_until + timedelta(days=1)),
                    replace(valid, valid_until=valid.valid_until.replace(tzinfo=None))):
        result = read_published_overview(OWNER, current, "growth", Mock(return_value=invalid), now=NOW, enabled=True)
        assert result == {"status": "unavailable"}


def test_same_original_in_different_revisions_is_not_independent():
    """以原始观察身份判定隔离，修订号变化不改变原件。"""
    def partition(original, revision):
        """演示 T5 提供原始身份及修订后的逐值血缘。"""
        source = {"source_observation_id": original, "observation_id": revision}
        return {"collection_lineage": {"values": [{"source_observations": [source]}]}}

    training = partition("a", "a-v1")
    validate_partition_originals(training, partition("b", "b-v1"))
    with pytest.raises(PartitionViolation):
        validate_partition_originals(training, partition("a", "a-v2"))
