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

from .contracts.enterprise.identity import VerifiedPrincipal

_reads = ContextVar("research_request_reads", default=None)


@contextmanager
def read_context():
    """请求结束或失败时释放全部对象，不向下一请求传播缓存。"""
    token = _reads.set({})
    try:
        yield
    finally:
        _reads.reset(token)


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
                value.validate(audience=value.audience, now=datetime.now(timezone.utc))
                value = (value, getattr(value, "collector_ref", None), getattr(value, "collection_study_id", None))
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
