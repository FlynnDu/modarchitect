# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:13
# @Author  : Codex
# @File    : test_shared_collection_concurrency.py
"""真实PG并发验收：空候选登记、批次重放和同一原观测竞争不得产生重复事实。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from modarchitect.persistence.base import internal_principal
from modarchitect.persistence.shared_collection_tables import captures, observations

from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    publish,
    binding,
    application_payload,
    post,
)
from test_batch_implementation import batch_payload
from test_shared_collection_jobs import implement, jobs


def concurrent(actions):
    """仅对两个真实HTTP请求同步起跑，不替换事务、数据库锁或规则。"""
    gate = Barrier(len(actions))

    def run(action):
        """等待对方后调用真实入口。"""
        gate.wait(timeout=10)
        return action()

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(run, actions))


def test_concurrent_first_implementations_share_empty_candidate_bucket(research_client):
    """不同设计锁不能防空集竞争；相同物理桶并发应只有每项每天一个人员作业。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    payloads = []
    for _ in range(2):
        saved, version = publish(client)
        payloads.append(application_payload(client, binding(saved, version, site=site)))
    responses = concurrent(
        [
            lambda value=value: post(client, "/studies/implement", value)
            for value in payloads
        ]
    )
    assert all(response.status_code == 201 for response in responses), [
        response.text for response in responses
    ]
    identities = {response.json()["study"]["study_id"] for response in responses}
    current = jobs(client, site=site)
    assert len(current) == 24
    assert all(
        {member["study_id"] for member in row["members"]} == identities
        for row in current
    )


def test_concurrent_batch_confirmation_replays_one_fixed_receipt(research_client):
    """同键同时确认不会出现两批、四个研究或两种部分回执。"""
    client = research_client
    saved, version = publish(client)
    payload = batch_payload(client, saved, version)
    digest = (
        post(client, "/study-batches/collection-preview", payload)
        .raise_for_status()
        .json()["preview_sha256"]
    )
    body, key = {**payload, "preview_sha256": digest}, str(uuid4())
    responses = concurrent([lambda: post(client, "/study-batches", body, key=key)] * 2)
    assert all(response.status_code == 201 for response in responses), [
        response.text for response in responses
    ]
    assert responses[0].json() == responses[1].json()


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_collection_commands_preserve_one_original(
    research_client, same_key
):
    """同键同体重放成功；不同命令竞争同一待办只有一份事实，另一请求409。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    job = jobs(client, site=site)[0]
    body = {
        "revision_sha256": job["revision_sha256"],
        "observations": [
            {
                "record_ref": "SIMULATED-CONCURRENT",
                "observed_on": job["window"]["start_date"],
                "measurements": {
                    code: {"value": 2.0, "unit": spec["unit"]}
                    for code, spec in job["form"]["fields"].items()
                },
            }
        ],
    }
    first_key = str(uuid4())
    keys = [first_key, first_key if same_key else str(uuid4())]
    responses = concurrent(
        [
            lambda key=key: post(
                client,
                "/collection-jobs/" + job["job_id"] + "/submission",
                body,
                key=key,
                query={"collector_ref": "C1"},
            )
            for key in keys
        ]
    )
    assert sorted(response.status_code for response in responses) == (
        [200, 200] if same_key else [200, 409]
    )
    if same_key:
        assert responses[0].json() == responses[1].json()
    owner = internal_principal(
        {"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"}
    )
    with client.app.state.research_runtime.designs.store.transaction(owner) as tx:
        for table in (observations, captures):
            assert (
                tx.connection.scalar(
                    select(func.count())
                    .select_from(table)
                    .where(table.c.job_id == UUID(job["job_id"]))
                )
                == 1
            )


def test_legacy_single_task_entry_uses_same_canonical_observation(research_client):
    """旧JSON入口同样一次录入两研究采用，不给每研究复制旧submission数值JSON。"""
    from modarchitect.persistence.collection_tables import submissions

    client = research_client
    site = 1000 + uuid4().int % 1000000
    first, second = implement(client, site=site), implement(client, site=site)
    job = jobs(client, site=site)[0]
    member = next(row for row in job["members"] if row["study_id"] == first)
    path = "/studies/" + first + "/collection-tasks/" + member["task_id"]
    task = (
        client.get(BASE + path, params=SCOPE, headers=HEADERS).raise_for_status().json()
    )
    body = {
        "object": task["object"],
        "point_ref": task["point_ref"],
        "variety_no": task["variety_no"],
        "entry_format": "indicator_results_v1",
        "observations": [
            {
                "record_ref": "SIMULATED-LEGACY-JSON",
                "observed_on": job["window"]["start_date"],
                "measurements": {
                    code: {"value": 2.0, "unit": spec["unit"]}
                    for code, spec in job["form"]["fields"].items()
                },
            }
        ],
    }
    key = str(uuid4())
    response = post(client, path + "/submission", body, key=key)
    assert response.status_code == 200, response.text
    repeated = post(client, path + "/submission", body, key=key)
    assert repeated.status_code == 200 and repeated.json() == response.json()
    other_member = next(row for row in job["members"] if row["study_id"] == second)
    other = client.get(
        BASE + "/studies/" + second + "/collection-tasks/" + other_member["task_id"],
        params=SCOPE,
        headers=HEADERS,
    )
    assert other.status_code == 200 and other.json()["status"] == "completed"
    owner = internal_principal(
        {"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"}
    )
    with client.app.state.research_runtime.designs.store.transaction(owner) as tx:
        assert (
            tx.connection.scalar(
                select(func.count())
                .select_from(submissions)
                .where(submissions.c.study_id.in_([UUID(first), UUID(second)]))
            )
            == 0
        )
        assert (
            tx.connection.scalar(
                select(func.count())
                .select_from(observations)
                .where(observations.c.job_id == UUID(job["job_id"]))
            )
            == 1
        )
