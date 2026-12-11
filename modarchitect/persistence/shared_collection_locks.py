# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:37
# @Author  : Codex
# @File    : shared_collection_locks.py
"""企业人员作业及破坏性样本的确定性事务锁。"""

from sqlalchemy import text
from ..contracts.identifiers import identity_sha256
from ..shared_collection_rules import physical_bucket, specimen_key


def work_subject(owner):
    """个人工作区保留主体隔离，真实企业作业不以研究创建者拆分。"""
    return owner.subject if owner.company.source == "modarchitect_workspace" else ""


def lock_identity(tx, value):
    """先锁稳定键再查询，首个并发写入不能绕过空集锁。"""
    key = int(identity_sha256(value)[:16], 16) - 2**63
    tx.connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


def lock_descriptors(tx, descriptors):
    """多个地块/人员/样本统一按实际advisory键排序，避免条目换序造成相反锁序。"""
    scope_id = tx._scope_id()
    values = []
    for signature, rule, person in descriptors:
        specimen = specimen_key(signature, rule, tx.principal)
        values.append(
            [str(scope_id), "specimen", specimen]
            if specimen
            else [
                str(scope_id),
                work_subject(tx.principal),
                person,
                physical_bucket(signature),
            ]
        )
    keys = sorted({int(identity_sha256(value)[:16], 16) - 2**63 for value in values})
    if keys:
        # 有序数组在服务端逐键加锁，锁身份与顺序不变，只合并网络往返。
        tx.connection.execute(text("SELECT pg_advisory_xact_lock(lock_key) FROM "
            "(SELECT unnest(CAST(:keys AS bigint[])) AS lock_key ORDER BY lock_key) ordered_keys"), {"keys": keys})
    return scope_id
