# -*- coding: utf-8 -*-
# @Time    : 2026/11/30 15:53
# @Author  : Codex
# @File    : test_source_batch_resolution.py
"""验证来源批量读取的查询次数、引用顺序、范围隔离和完整性拒绝。"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event, update
from sqlalchemy.exc import ProgrammingError

from modarchitect.persistence.design_store import DesignConflict
from modarchitect.persistence.source_store import snapshots
from modarchitect.runtime.workspace import COOKIE, principal
from test_input_acquisition import collect_test_snapshot, source_plan, source_request
from test_research_runtime import BASE, WRITE, runtime_clients as runtime_clients


@pytest.mark.usefixtures("legacy_field_directory")
def test_batch_resolution_is_one_query_and_preserves_scope_and_integrity(runtime_clients, monkeypatch):
    """真实RLS库核验有序取数、研究归属、主体隔离及摘要篡改。"""
    import os

    client, other = runtime_clients
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": source_plan()}).raise_for_status().json()
    first, _ = collect_test_snapshot(client, saved["design_id"], monkeypatch)
    second, _ = collect_test_snapshot(client, saved["design_id"], monkeypatch,
                                      {**source_request(), "start_date": "2025-05-01", "end_date": "2025-05-05"})
    refs = (UUID(second), UUID(first))
    owner, foreign = principal(client.cookies.get(COOKIE)), principal(other.cookies.get(COOKIE))
    store = client.app.state.input_acquisition.store
    expected = [store.read_snapshot(owner, identity, study_ids=(None,)) for identity in refs]
    queries = []

    def count_query(conn, cursor, statement, parameters, context, executemany):
        """只统计快照SELECT，不输出业务参数。"""
        if statement.lstrip().startswith("SELECT") and "input_source_snapshots" in statement:
            queries.append(statement)

    event.listen(store.store.engine, "before_cursor_execute", count_query)
    try:
        actual = store.resolve(owner, refs)
    finally:
        event.remove(store.store.engine, "before_cursor_execute", count_query)
    assert actual == expected
    assert len(queries) == 1
    assert store.resolve(owner, ()) == []
    with pytest.raises(LookupError):
        store.resolve(foreign, refs)
    with pytest.raises(LookupError):
        store.resolve(owner, refs, study_id=uuid4())
    assert store.resolve(owner, refs, study_id=uuid4(), allow_prior_unbound=True) == expected
    with pytest.raises(LookupError):
        store.resolve(owner, (*refs, uuid4()))
    with pytest.raises(ValueError, match="unique and bounded"):
        store.resolve(owner, (refs[0], refs[0]))
    with pytest.raises(ValueError, match="unique and bounded"):
        store.resolve(owner, tuple(uuid4() for _ in range(1801)))
    admin = create_engine(os.environ["MODARCHITECT_TEST_FORM_DATABASE_URL"], hide_parameters=True)
    try:
        with pytest.raises(ProgrammingError, match="Frozen research evidence cannot be changed"):
            with admin.begin() as connection:
                connection.execute(update(snapshots).where(snapshots.c.snapshot_id == refs[1]).values(snapshot_sha256="0" * 64))
        validate = store._snapshot_evidence

        def corrupted_read(row):
            """仅模拟存储读取边界损坏，继续执行正式摘要校验，不关闭冻结约束。"""
            if row["snapshot_id"] == refs[1]:
                row = {**row, "snapshot_sha256": "0" * 64}
            return validate(row)

        monkeypatch.setattr(store, "_snapshot_evidence", corrupted_read)
        with pytest.raises(DesignConflict, match="checksum differs"):
            store.resolve(owner, refs)
    finally:
        admin.dispose()
