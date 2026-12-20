# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 16:05
# @Author  : Codex
# @File    : dispatch_capacity.py
"""计算与来源共享Worker的持久投递预算，容量不足时留在原队列。"""

import os

from sqlalchemy import Enum, text

WORKER_CAPACITY = 2
_STATES = ("queued", "dispatching", "submitted", "running", "succeeded", "failed", "uncertain")
RUN_STATUS = Enum(*_STATES, name="research_run_status")
ACQUISITION_STATUS = Enum(*_STATES, "cancelled", name="input_acquisition_status")


def worker_capacity() -> int:
    """读取共享Worker的并发投递上限，未配置时沿用保守默认值。"""
    raw = os.getenv("MODARCHITECT_WORKER_CAPACITY")
    if raw is None or not raw.strip():
        return WORKER_CAPACITY
    text_value = raw.strip()
    if not text_value.isascii() or not text_value.isdecimal():
        raise ValueError("MODARCHITECT_WORKER_CAPACITY must be a positive integer")
    value = int(text_value)
    if not 1 <= value <= 64:
        raise ValueError("MODARCHITECT_WORKER_CAPACITY must be between 1 and 64")
    return value


def worker_slot_available(connection) -> bool:
    """同一事务锁内核对两种投递，占位随调用方的queued转dispatching原子提交。"""
    limit = worker_capacity()
    connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('modarchitect-worker-dispatch', 0))"))
    active = connection.execute(text("""
        SELECT (SELECT count(*) FROM research_run_queue
                WHERE status IN ('dispatching','submitted','running','uncertain'))
             + (SELECT count(*) FROM input_acquisition_dispatch
                WHERE status IN ('dispatching','submitted','running','uncertain'))
    """)).scalar_one()
    return active < limit
