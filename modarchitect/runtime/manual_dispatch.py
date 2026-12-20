# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 23:14
# @Author  : Codex
# @File    : manual_dispatch.py
"""独立HTTP轮询持久手工派发队列，不受海豚或自动来源调用阻塞。"""

from contextlib import contextmanager
import logging
from threading import Event, Thread

import httpx

logger = logging.getLogger(__name__)


def poll_manual(client, stop, queue="manual"):
    """有工作连续推进，空闲或依赖故障最多一秒重查；进度可靠性来自服务端持久租期。"""
    while not stop.is_set():
        try:
            response = client.post("/internal/v1/collection-calendar/%s-dispatch" % queue)
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise ValueError("Dispatch response must be an object")
            # 已认领的失败/停用项也已让出队列，应立即尝试其他研究而非逐项等待。
            if body.get("advanced") or body.get("study_id"):
                continue
        except (httpx.HTTPError, ValueError):
            logger.warning("%s dispatch is waiting for a dependency", queue)
        stop.wait(1)


@contextmanager
def manual_dispatcher(base_url, headers, *, queue="manual", timeout=5):
    """自有客户端和停止信号随进程释放；关停时未完成的服务端租期仍可恢复。"""
    stop = Event()

    def consume():
        """轮询线程独占自己的连接池，不与来源投递器共享HTTP会话。"""
        with httpx.Client(base_url=base_url, headers=headers, timeout=timeout) as client:
            poll_manual(client, stop, queue)

    worker = Thread(target=consume, name="%s-collection-dispatch" % queue, daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=6)
        if worker.is_alive():
            logger.warning("%s poller is closing with a recoverable server lease", queue)
