# -*- coding: utf-8 -*-
# @Time    : 2026/12/15 19:17
# @Author  : Codex
# @File    : published_overview.py
"""当前概览的只读合同。授权和当前版本由服务端提供，独立于旧实时检查。"""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime

from .contracts.enterprise.identity import CompanyIdentity, EnterpriseAccessError, VerifiedPrincipal, require_aware
from .contracts.identifiers import identity_sha256, valid_sha256

GROWTH_CARDS = ("summary", "dataset_card", "training_card", "independent_validation_card")


@dataclass(frozen=True, slots=True)
class OverviewVersion:
    """当前受权绑定集及全量构表依赖的准确版本。"""

    company: CompanyIdentity
    scope_sha256: str
    input_sha256: str
    generation: int

    def valid_inputs(self) -> bool:
        """当前依赖和已发布依赖遵循同一校验规则。"""
        return valid_sha256(self.input_sha256) and type(self.generation) is int and self.generation > 0


@dataclass(frozen=True, slots=True)
class PublishedOverview:
    """同一代次发布的就绪和成长摘要，不携带原始明细或执行索引。"""

    version: OverviewVersion
    as_of: datetime
    valid_until: datetime
    summary: dict
    summary_sha256: str


def require_overview_owner(owner: VerifiedPrincipal, now: datetime, *, background=False) -> None:
    """只允许有效业务主体读取或准备当前结果。"""
    if not isinstance(owner, VerifiedPrincipal) or owner.subject != "business_api":
        raise EnterpriseAccessError("Overview authorization required")
    internal = background and owner.policy_revision == "frozen_run_owner_v1"
    owner.validate(audience="modarchitect_internal" if internal else "modarchitect_api", now=now)


def require_scope(owner: VerifiedPrincipal, current: OverviewVersion | None) -> None:
    """概览读写共用同一授权边界。"""
    if (not isinstance(current, OverviewVersion) or not isinstance(current.company, CompanyIdentity)
            or current.company != owner.company or not valid_sha256(current.scope_sha256)):
        raise EnterpriseAccessError("Overview authorization required")


def read_published_overview(
    owner: VerifiedPrincipal,
    current: OverviewVersion | None,
    view: str,
    read: Callable[[VerifiedPrincipal, str], PublishedOverview | None],
    *,
    now: datetime,
    enabled: bool = False,
    background: bool = False,
) -> dict:
    """只按当前授权读取一次。未命中或失效时由后台独立处理。"""
    require_overview_owner(owner, now, background=background)
    require_scope(owner, current)
    if not enabled or view not in ("readiness", "growth", "overview") or not current.valid_inputs():
        return {"status": "unavailable"}

    published = read(owner, current.scope_sha256)
    if published is None:
        return {"status": "pending_refresh"}
    if not isinstance(published, PublishedOverview) or not isinstance(published.version, OverviewVersion):
        return {"status": "unavailable"}
    version = published.version
    if version.company != current.company or version.scope_sha256 != current.scope_sha256:
        raise EnterpriseAccessError("Published overview scope differs")
    if not version.valid_inputs() or not all(isinstance(t, datetime) for t in (published.as_of, published.valid_until)):
        return {"status": "unavailable"}
    try:
        require_aware(published.as_of)
        require_aware(published.valid_until)
    except EnterpriseAccessError:
        return {"status": "unavailable"}
    if published.valid_until <= published.as_of:
        return {"status": "unavailable"}
    if version != current or not published.as_of <= now < published.valid_until:
        return {"status": "pending_refresh"}

    summary = published.summary
    try:
        digest = identity_sha256(summary)
    except (TypeError, ValueError):
        return {"status": "unavailable"}
    if not isinstance(summary, dict) or digest != published.summary_sha256:
        return {"status": "unavailable"}
    views = ("readiness", "growth") if view == "overview" else (view,)
    for name in views:
        section = summary.get(name)
        if not isinstance(section, dict):
            return {"status": "unavailable"}
        if name == "readiness" and (not isinstance(section.get("status"), str) or not section["status"].strip()):
            return {"status": "unavailable"}
        if name == "growth" and not all(isinstance(section.get(key), dict) for key in GROWTH_CARDS):
            return {"status": "unavailable"}
    data = {name: summary[name] for name in views} if view == "overview" else summary[view]
    return {"status": "current", "as_of": published.as_of.isoformat(),
            "generation": current.generation, "data": deepcopy(data)}
