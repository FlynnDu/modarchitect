# -*- coding: utf-8 -*-
# @Time    : 2026/12/10 22:50
# @Author  : Codex
# @File    : bulk_insert.py
"""将有界批次明确合成多VALUES，避免驱动executemany仍逐行发送SQL。"""

from sqlalchemy import insert


def insert_rows(connection, table, rows):
    """每250行一次INSERT，保留数据库逐行约束/触发器与调用方原事务。"""
    for offset in range(0, len(rows), 250):
        connection.execute(insert(table).values(rows[offset:offset + 250]))
