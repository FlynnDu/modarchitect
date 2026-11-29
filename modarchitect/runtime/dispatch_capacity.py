# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 18:59
# @Author  : Codex
# @File    : dispatch_capacity.py
"""计算与来源共享Worker的持久投递预算，容量不足时留在原队列。"""

from sqlalchemy import text

WORKER_CAPACITY = 2


def worker_slot_available(connection) -> bool:
    """同一事务锁内核对两种投递，占位随调用方的queued转dispatching原子提交。"""
    connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('modarchitect-worker-dispatch', 0))"))
    active = connection.execute(text("""
        SELECT (SELECT count(*) FROM research_dispatch_queue
                WHERE status IN ('dispatching','submitted','running','uncertain'))
             + (SELECT count(*) FROM input_acquisition_dispatch
                WHERE status IN ('dispatching','submitted','running','uncertain'))
    """)).scalar_one()
    return active < WORKER_CAPACITY
