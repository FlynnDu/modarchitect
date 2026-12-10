# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:33
# @Author  : Codex
# @File    : test_shared_collection_database.py
"""以真实低权角色测试数据库不变量，并在可回滚隔离事务验证类型行缺失拒绝。"""

import os
import re
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, func, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from modarchitect.collector_workspace import CollectorPrincipal
from modarchitect.persistence.base import DesignConflict, internal_principal
from modarchitect.persistence.design_store import DesignTransaction
from modarchitect.persistence.batch_implementation_store import (
    batches,
    members as batch_members,
)
from modarchitect.persistence.shared_collection_tables import (
    RESULT_TABLES,
    adoptions,
    captures,
    jobs as job_table,
    members,
)
from modarchitect.persistence.shared_observation_reader import adopted_task, adopted_tasks

from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
)
from test_shared_collection_jobs import implement, jobs, submit_job


def backend_owner():
    """与正式可信业务入口使用同一公司与持久化主体。"""
    return internal_principal(
        {"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"}
    )


def test_database_rls_itself_limits_collector_to_own_jobs(research_client):
    """直接SQL也不能用C1人员事务读C2作业，而不只是HTTP查询过滤。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site, collector="C1")
    implement(client, site=site, collector="C2")
    other = jobs(client, "C2", site=site)[0]
    base = backend_owner()
    owner = CollectorPrincipal(
        base.company,
        base.subject,
        "modarchitect_collector_ui",
        "test_scoped_person_v1",
        base.verified_at,
        base.expires_at,
        "C1",
    )
    with client.app.state.research_runtime.designs.store.transaction(owner) as tx:
        assert (
            tx.connection.execute(
                select(job_table).where(job_table.c.job_id == UUID(other["job_id"]))
            ).first()
            is None
        )
        assert (
            tx.connection.execute(
                select(members).where(members.c.job_id == UUID(other["job_id"]))
            ).first()
            is None
        )


@pytest.mark.parametrize("operation", ["update", "delete", "truncate"])
def test_runtime_role_cannot_overwrite_or_delete_shared_evidence(
    research_client, operation
):
    """只追加权限是真实PG权限限制，不能依赖界面隐藏按钮。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    job = jobs(client, site=site)[0]
    statements = {
        "update": "UPDATE research_collection_jobs SET collector_ref='C2' WHERE job_id=:id",
        "delete": "DELETE FROM research_collection_jobs WHERE job_id=:id",
        "truncate": "TRUNCATE research_collection_jobs",
    }
    with pytest.raises(DBAPIError) as caught:
        with client.app.state.research_runtime.designs.store.transaction(
            backend_owner()
        ) as tx:
            tx.connection.execute(
                text(statements[operation]), {"id": UUID(job["job_id"])}
            )
    assert caught.value.orig.sqlstate == "42501"


def test_database_rejects_capture_without_atomic_original_fields(research_client):
    """只插采集成功回执却没有原观测与类型字段，延迟约束必须在提交时拒绝。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    job = jobs(client, site=site)[0]
    capture_id, original_id = uuid4(), uuid4()
    manifest = {
        "format": "shared_capture_v1",
        "records": [
            {"observation_id": str(original_id), "fields": list(job["form"]["fields"])}
        ],
        "receipt": {
            "capture_id": str(capture_id),
            "job_id": job["job_id"],
            "observation_ids": [str(original_id)],
            "adoptions": [],
        },
    }
    with pytest.raises(DBAPIError) as caught:
        with client.app.state.research_runtime.designs.store.transaction(
            backend_owner()
        ) as tx:
            tx.connection.execute(
                insert(captures).values(
                    capture_id=capture_id,
                    job_id=UUID(job["job_id"]),
                    request_key=str(uuid4()),
                    request_sha256="a" * 64,
                    manifest_json=manifest,
                )
            )
    assert caught.value.orig.sqlstate == "P0001"
    with client.app.state.research_runtime.designs.store.transaction(
        backend_owner()
    ) as tx:
        assert (
            tx.connection.scalar(
                select(func.count())
                .select_from(captures)
                .where(captures.c.capture_id == capture_id)
            )
            == 0
        )


def test_database_rejects_batch_receipt_with_missing_member(research_client):
    """应用即使错误插入两成员成功回执，数据库也不接受只有一个实际成员的批次。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    study_id = implement(client, site=site)
    study = (
        client.get(BASE + "/studies/" + study_id, params=SCOPE, headers=HEADERS)
        .raise_for_status()
        .json()
    )
    batch_id = uuid4()
    entry = {
        "client_item_id": "actual",
        "study_id": study_id,
        "observation_start": study["observation_start"],
        "observation_end": study["observation_end"],
    }
    receipt = {
        "batch_id": str(batch_id),
        "design_id": study["design_id"],
        "design_version_id": study["design_version_id"],
        "status": "implemented",
        "entries": [
            entry,
            {**entry, "client_item_id": "phantom", "study_id": str(uuid4())},
        ],
    }
    store = client.app.state.research_runtime.designs.store
    with pytest.raises(DBAPIError) as caught:
        with store.transaction(backend_owner()) as tx:
            tx.connection.execute(
                insert(batches).values(
                    batch_id=batch_id,
                    resource_scope_id=tx._scope_id(),
                    subject="business_api",
                    request_key=str(uuid4()),
                    request_sha256="a" * 64,
                    design_id=UUID(study["design_id"]),
                    design_version_id=UUID(study["design_version_id"]),
                    entry_count=2,
                    receipt_json=receipt,
                )
            )
            tx.connection.execute(
                insert(batch_members).values(
                    batch_id=batch_id, client_item_id="actual", study_id=UUID(study_id)
                )
            )
    assert caught.value.orig.sqlstate == "P0001"
    with store.transaction(backend_owner()) as tx:
        assert (
            tx.connection.scalar(
                select(func.count())
                .select_from(batches)
                .where(batches.c.batch_id == batch_id)
            )
            == 0
        )


def test_database_cannot_adopt_another_person_original_to_complete_task(
    research_client,
):
    """真实另一个人采得的原观测，即使数值相同，也不能直接插采用记录完成C1。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first = implement(client, site=site, collector="C1")
    implement(client, site=site, collector="C2")
    first_job = jobs(client, "C1", site=site)[0]
    other_job = next(
        row
        for row in jobs(client, "C2", site=site)
        if row["scope"]["profile_code"] == first_job["scope"]["profile_code"]
        and row["window"] == first_job["window"]
    )
    response, _ = submit_job(client, other_job, collector="C2")
    assert response.status_code == 200, response.text
    member = first_job["members"][0]
    store = client.app.state.research_runtime.designs.store
    with store.transaction(backend_owner()) as tx:
        original = dict(
            tx.connection.execute(
                select(adoptions).where(
                    adoptions.c.submission_id
                    == UUID(response.json()["adoptions"][0]["submission_id"])
                )
            )
            .mappings()
            .one()
        )
    original.update(
        task_id=UUID(member["task_id"]),
        study_id=UUID(first),
        member_id=UUID(member["member_id"]),
        submission_id=uuid4(),
    )
    with pytest.raises(DBAPIError) as caught:
        with store.transaction(backend_owner()) as tx:
            tx.connection.execute(insert(adoptions).values(**original))
    assert caught.value.orig.sqlstate == "P0001"
    assert (
        client.get(
            BASE + "/collection-jobs/" + first_job["job_id"],
            params={**SCOPE, "collector_ref": "C1"},
            headers=HEADERS,
        ).json()["status"]
        == "pending"
    )


@pytest.mark.parametrize("batch_reader", [False, True])
def test_missing_typed_result_never_falls_back_to_receipt_json(research_client, batch_reader):
    """仅本任务隔离库、仅本事务暂时模拟类型行损坏，低权读取拒绝后完整回滚。"""
    address = os.getenv("MODARCHITECT_TEST_MIGRATION_DATABASE_URL")
    if not address:
        pytest.skip(
            "Requires isolated migration role for a rollback-only corruption scenario"
        )
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    job = jobs(client, site=site)[0]
    response, _ = submit_job(client, job)
    assert response.status_code == 200, response.text
    current = client.get(
        BASE + "/collection-jobs/" + job["job_id"],
        params={**SCOPE, "collector_ref": "C1"},
        headers=HEADERS,
    ).json()
    source = next(iter(current["observations"][0]["source_fields"].values()))
    table = RESULT_TABLES[source["profile_code"]]
    admin, application = (
        make_url(address),
        make_url(os.environ["MODARCHITECT_TEST_DATABASE_URL"]),
    )
    assert (
        admin.host == "127.0.0.1"
        and admin.port == 15457
        and admin.database.startswith("modarchitect_batch_shared_test_")
    )
    assert re.fullmatch(r"[a-z][a-z0-9_]+", application.username)
    engine = create_engine(admin, hide_parameters=True)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    text(
                        f"ALTER TABLE public.{table.name} DISABLE TRIGGER preserve_shared_evidence"
                    )
                )
                connection.execute(
                    table.delete().where(table.c.result_id == UUID(source["result_id"]))
                )
                connection.execute(
                    text('SET LOCAL ROLE "' + application.username + '"')
                )
                connection.execute(
                    text(
                        "SELECT set_config('modarchitect.company_source',:source,true),set_config('modarchitect.company_id','1',true),set_config('modarchitect.subject','business_api',true),set_config('modarchitect.collector_ref','',true)"
                    ),
                    {"source": SCOPE["provider_name"]},
                )
                with pytest.raises(DesignConflict, match="typed result"):
                    tx = DesignTransaction(connection, backend_owner())
                    task_id = UUID(job["members"][0]["task_id"])
                    adopted_tasks(tx, [task_id]) if batch_reader else adopted_task(tx, task_id)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
    restored = client.get(
        BASE + "/collection-jobs/" + job["job_id"],
        params={**SCOPE, "collector_ref": "C1"},
        headers=HEADERS,
    )
    assert (
        restored.status_code == 200
        and restored.json()["observations"] == current["observations"]
    )
