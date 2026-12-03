# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 18:59
# @Author  : Codex
# @File    : dispatch_capacity.py
"""计算与来源共享Worker的持久投递预算，容量不足时留在原队列。"""

from ..persistence.dispatch_capacity import WORKER_CAPACITY, worker_capacity, worker_slot_available

__all__ = ["WORKER_CAPACITY", "worker_capacity", "worker_slot_available"]
