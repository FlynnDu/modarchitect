# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 18:23
# @Author  : Codex
# @File    : read_context.py
"""仅在单次GET内复用受权读取，禁止跨请求或写事务保留业务状态。"""

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import datetime, timezone
from functools import wraps
from inspect import signature
import os
from uuid import UUID

from .contracts.enterprise.identity import VerifiedPrincipal
from .contracts.identifiers import valid_sha256

_reads = ContextVar("research_request_reads", default=None)
_source_scope = ContextVar("research_source_scope", default=None)


def source_reuse_enabled() -> bool:
    """只在明确的 GET 上下文内复用，允许独立停用。"""
    return _reads.get() is not None and os.getenv("MODARCHITECT_DISABLE_SOURCE_READ_REUSE") != "1"


@contextmanager
def read_context():
    """请求结束或失败时释放全部对象，不向下一请求传播缓存。"""
    token = _reads.set({})
    try:
        yield
    finally:
        _reads.reset(token)


def _principal_key(owner: VerifiedPrincipal) -> tuple:
    """命中副本前仍需验证有效期，并区分采集委托。"""
    owner.validate(audience=owner.audience, now=datetime.now(timezone.utc))
    return owner, getattr(owner, "collector_ref", None), getattr(owner, "collection_study_id", None)


@contextmanager
def source_scope(scope: dict, *, remember: bool = False):
    """只有已核验的冻结范围能提供副本，当前范围只消费同一 GET 的交集。"""
    reads = _reads.get()
    active = None
    try:
        scope_id = UUID(str(scope.get("scope_id")))
    except ValueError:
        scope_id = None
    digest = scope.get("scope_sha256")
    if source_reuse_enabled() and scope_id and scope_id.int and valid_sha256(digest):
        key = (source_scope, scope_id, digest)
        evidence = reads.setdefault(key, {}) if remember else reads.get(key)
        if evidence is not None:
            active = reads, evidence, remember
    token = _source_scope.set(active)
    try:
        yield
    finally:
        _source_scope.reset(token)


def member_evidence(store, owner: VerifiedPrincipal, study_id, allow_prior_unbound: bool) -> tuple[dict, bool]:
    """仅共享同一存储和成员下的准确成功读取，未绑定来源不共享。"""
    active = _source_scope.get()
    if (active is None or active[0] is not _reads.get() or allow_prior_unbound
            or not isinstance(owner, VerifiedPrincipal) or not isinstance(study_id, UUID) or not study_id.int):
        return {}, False
    _, evidence, remember = active
    key = (store, _principal_key(owner), study_id)
    return evidence.setdefault(key, {}), remember


def request_read(function):
    """以完整参数和可信主体复用成功读取；共享写事务始终执行原逻辑。"""
    parameters = signature(function)

    @wraps(function)
    def cached(*args, **kwargs):
        """保留过期检查与返回值隔离，不缓存错误或有活动事务的读取。"""
        cache = _reads.get()
        if cache is None:
            return function(*args, **kwargs)
        bound = parameters.bind(*args, **kwargs)
        bound.apply_defaults()
        if bound.arguments.get("transaction") is not None:
            return function(*args, **kwargs)
        values = []
        for value in bound.arguments.values():
            if isinstance(value, VerifiedPrincipal):
                value = _principal_key(value)
            values.append(value)
        key = (function, *values)
        try:
            hash(key)
        except TypeError:
            return function(*args, **kwargs)
        if key not in cache:
            result = function(*args, **kwargs)
            cache[key] = deepcopy(result)
            return result
        return deepcopy(cache[key])

    return cached
