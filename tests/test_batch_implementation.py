# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 16:55
# @Author  : Codex
# @File    : test_batch_implementation.py
"""从正式HTTP验收逐地块最小单元、只读预览、批次原子确认及准确回读。"""

from copy import deepcopy
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from modarchitect.persistence.base import internal_principal
from modarchitect.persistence.schema import studies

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


def assert_no_studies(client, saved):
    """以相同低权主体在真实库核零写入，不依赖列表展示的分页或过滤。"""
    from uuid import UUID

    owner = internal_principal(
        {"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"}
    )
    with client.app.state.research_runtime.designs.store.transaction(owner) as tx:
        count = tx.connection.scalar(
            select(func.count())
            .select_from(studies)
            .where(studies.c.design_id == UUID(saved["design_id"]))
        )
        assert count == 0


def batch_payload(client, saved, version):
    """两个地块均使用局部P01，绑定来自各自正式需求并移除子项重复方案身份。"""
    entries = []
    for label, site in (("field_a", 101), ("field_b", 102)):
        entry = application_payload(client, binding(saved, version, site=site))
        entry["study"].pop("design_id")
        entry["study"].pop("design_version_id")
        entries.append({"client_item_id": label, **entry})
    return {
        "design_id": saved["design_id"],
        "design_version_id": version["design_version_id"],
        "entries": entries,
    }


def test_two_fields_keep_local_point_scope_and_replay_one_frozen_batch(research_client):
    """全量预览与确认一致，两个P01不串对象，同请求成员换序仍回读原批次。"""
    client = research_client
    saved, version = publish(client)
    payload = batch_payload(client, saved, version)
    preview = post(client, "/study-batches/collection-preview", payload)
    assert preview.status_code == 200, preview.text
    checked = preview.json()
    assert checked["creates_records"] is False
    assert checked["can_confirm"] is True
    assert checked["total"] == 48
    assert len(checked["entries"]) == 2
    assert all(
        item["model_data_coverage"]["complete_rows"] == 12
        for item in checked["entries"]
    )
    confirm = {**payload, "preview_sha256": checked["preview_sha256"]}
    key = str(uuid4())
    response = post(client, "/study-batches", confirm, key=key)
    assert response.status_code == 201, response.text
    receipt = response.json()
    assert receipt["design_version_id"] == version["design_version_id"]
    assert len({entry["study_id"] for entry in receipt["entries"]}) == 2
    objects = []
    for entry in receipt["entries"]:
        result = client.get(
            BASE + "/studies/" + entry["study_id"], params=SCOPE, headers=HEADERS
        )
        assert result.status_code == 200
        detail = result.json()
        assert [point["point_ref"] for point in detail["sampling_points"]] == ["P01"]
        objects.append(detail["objects"][0])
    assert objects[0] != objects[1]
    reordered = deepcopy(confirm)
    reordered["entries"].reverse()
    repeated = post(client, "/study-batches", reordered, key=key)
    assert repeated.status_code == 201 and repeated.json() == receipt
    restored = client.get(
        BASE + "/study-batches/" + receipt["batch_id"], params=SCOPE, headers=HEADERS
    )
    assert restored.status_code == 200 and restored.json()["receipt"] == receipt


def test_preview_and_invalid_second_field_create_no_instances(research_client):
    """一个地块缺人员绑定时整批不可确认；预检及失败确认都不得写入任何实例。"""
    client = research_client
    saved, version = publish(client)
    payload = batch_payload(client, saved, version)
    payload["entries"][1]["collection"]["bindings"] = []
    result = post(client, "/study-batches/collection-preview", payload)
    assert result.status_code == 200, result.text
    assert result.json()["can_confirm"] is False
    assert [row["valid"] for row in result.json()["entries"]] == [True, False]
    response = post(client, "/study-batches", {**payload, "preview_sha256": "a" * 64})
    assert response.status_code == 422, response.text
    assert_no_studies(client, saved)


def test_checksum_and_idempotency_bind_every_field(research_client):
    """人员变化必须重新预览；已确认请求键不可被另一批绑定复用。"""
    client = research_client
    saved, version = publish(client)
    payload = batch_payload(client, saved, version)
    digest = (
        post(client, "/study-batches/collection-preview", payload)
        .raise_for_status()
        .json()["preview_sha256"]
    )
    changed = deepcopy(payload)
    for row in changed["entries"][1]["study"]["collection_locations"]:
        row["collectors"][0]["collector_ref"] = "C2"
    for row in changed["entries"][1]["collection"]["bindings"]:
        row["collector_ref"] = "C2"
    response = post(client, "/study-batches", {**changed, "preview_sha256": digest})
    assert response.status_code == 409, response.text
    key = str(uuid4())
    receipt = (
        post(client, "/study-batches", {**payload, "preview_sha256": digest}, key=key)
        .raise_for_status()
        .json()
    )
    new_digest = (
        post(client, "/study-batches/collection-preview", changed)
        .raise_for_status()
        .json()["preview_sha256"]
    )
    response = post(
        client, "/study-batches", {**changed, "preview_sha256": new_digest}, key=key
    )
    assert response.status_code == 409, response.text
    foreign = client.get(
        BASE + "/study-batches/" + receipt["batch_id"],
        params={**SCOPE, "company_id": 2},
        headers=HEADERS,
    )
    assert foreign.status_code == 404, foreign.text


@pytest.mark.parametrize("duplicate", ["client_item_id", "physical_field"])
def test_duplicate_members_are_rejected_before_confirmation(research_client, duplicate):
    """换局部标签或修改显示名称不能把同一业务地块周期重复提交为两个成员。"""
    client = research_client
    saved, version = publish(client)
    payload = batch_payload(client, saved, version)
    if duplicate == "client_item_id":
        payload["entries"][1]["client_item_id"] = payload["entries"][0][
            "client_item_id"
        ]
    else:
        payload["entries"][1]["study"] = deepcopy(payload["entries"][0]["study"])
        payload["entries"][1]["study"]["name"] = "另一个显示名称"
    response = post(client, "/study-batches/collection-preview", payload)
    assert response.status_code == 422, response.text


def test_database_failure_in_second_member_rolls_back_entire_batch(
    research_client, monkeypatch
):
    """真实事务中第二成员持久化失败，计划、日历与第一研究实例必须同时回滚。"""
    from modarchitect.persistence.study_loop_store import StudyLoopStore

    client = research_client
    saved, version = publish(client)
    payload = batch_payload(client, saved, version)
    digest = (
        post(client, "/study-batches/collection-preview", payload)
        .raise_for_status()
        .json()["preview_sha256"]
    )
    original = StudyLoopStore.activate
    calls = []

    def fail_second(self, *args, **kwargs):
        """只注入提交中断，所有第一成员真实写入及事务保持生产路径。"""
        calls.append(1)
        if len(calls) == 2:
            raise ValueError("工程注入：第二块地写入失败")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(StudyLoopStore, "activate", fail_second)
    response = post(client, "/study-batches", {**payload, "preview_sha256": digest})
    assert response.status_code == 422, response.text
    assert len(calls) == 2
    assert_no_studies(client, saved)
