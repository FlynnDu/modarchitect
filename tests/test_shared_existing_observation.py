# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:23
# @Author  : Codex
# @File    : test_shared_existing_observation.py
"""新研究晚实施时显式采用已有事实，同人复用不冒充又一次实际采集。"""

from uuid import uuid4

from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    post,
)
from test_shared_collection_jobs import implement, jobs, submit_job
from historical_collection_fixtures import legacy_separate_study


def test_new_study_explicitly_adopts_same_person_existing_observation(research_client):
    """已有观测只存一次；新研究授权采用后标示既有数据，原研究/模型依据不改写。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first = implement(client, site=site)
    source = jobs(client, site=site)[0]
    collected, _ = submit_job(client, source)
    assert collected.status_code == 200, collected.text
    original_ids = collected.json()["observation_ids"]
    second = legacy_separate_study(client, site, source)
    target = next(
        row
        for row in jobs(client, site=site)
        if {member["study_id"] for member in row["members"]} == {second}
        and row["scope"]["profile_code"] == source["scope"]["profile_code"]
        and row["window"] == source["window"]
    )
    prefix = "/collection-jobs/" + target["job_id"]
    candidates = client.get(
        BASE + prefix + "/reuse-candidates",
        params={**SCOPE, "collector_ref": "C1"},
        headers=HEADERS,
    )
    assert candidates.status_code == 200, candidates.text
    assert [row["job_id"] for row in candidates.json()["items"]] == [source["job_id"]]
    candidate = candidates.json()["items"][0]
    body = {
        "source_job_id": source["job_id"],
        "revision_sha256": target["revision_sha256"],
        "source_revision_sha256": candidate["revision_sha256"],
    }
    key = str(uuid4())
    response = post(
        client, prefix + "/adoption", body, key=key, query={"collector_ref": "C1"}
    )
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["performed_new_collection"] is False
    assert receipt["observation_ids"] == original_ids
    assert {row["study_id"] for row in receipt["adoptions"]} == {second}
    assert (
        post(
            client, prefix + "/adoption", body, key=key, query={"collector_ref": "C1"}
        ).json()
        == receipt
    )
    detail = (
        client.get(
            BASE + prefix, params={**SCOPE, "collector_ref": "C1"}, headers=HEADERS
        )
        .raise_for_status()
        .json()
    )
    assert detail["status"] == "adopted"
    assert [row["observation_id"] for row in detail["observations"]] == original_ids
    source_after = (
        client.get(
            BASE + "/collection-jobs/" + source["job_id"],
            params={**SCOPE, "collector_ref": "C1"},
            headers=HEADERS,
        )
        .raise_for_status()
        .json()
    )
    assert {member["study_id"] for member in source_after["members"]} == {first}
    assert source_after["observations"][0]["observation_id"] == original_ids[0]
    data = (
        client.get(
            BASE + "/studies/" + second + "/collection-data",
            params=SCOPE,
            headers=HEADERS,
        )
        .raise_for_status()
        .json()
    )
    assert len(data["daily"]) == 1
