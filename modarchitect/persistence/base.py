# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:05
# @Author  : Codex
# @File    : base.py
"""持久化层共享的冲突异常、时钟及受信内部主体构造。"""

from datetime import datetime, timedelta, timezone

from ..contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal


class DesignConflict(ValueError):
    """请求身份、草稿修订或方案版本与已有状态冲突。"""


class StudyVersionConflict(DesignConflict):
    """本方案曾使用过该版本号。"""


def now() -> datetime:
    """运行与租约统一使用有时区的 UTC 时钟。"""
    return datetime.now(timezone.utc)


def internal_principal(value: dict) -> VerifiedPrincipal:
    """仅从受信调度队列的封存身份恢复内部访问范围。"""
    instant = now()
    return VerifiedPrincipal(
        CompanyIdentity(value["source"], value["company_id"]),
        value["subject"],
        "modarchitect_internal",
        "frozen_run_owner_v1",
        instant,
        instant + timedelta(minutes=10),
    )
