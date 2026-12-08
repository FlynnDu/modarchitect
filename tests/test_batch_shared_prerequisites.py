# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 16:33
# @Author  : Codex
# @File    : test_batch_shared_prerequisites.py
"""通过真实HTTP验证批量与共享采集前置的准确归档响应和历史兼容。"""

from batch_shared_fixtures import (
    research_client as research_client,
    HEADERS,
    SCOPE,
    BASE,
    publish,
    binding,
    application_payload,
    post,
)


def test_qualified_archive_plan_can_be_read_through_public_response_contract(
    research_client,
):
    """实施采用的新归档计划应能公开回读，不能成功写入后因archive元数据报500。"""
    client = research_client
    saved, version = publish(client)
    payload = application_payload(client, binding(saved, version))
    result = post(client, "/studies/implement", payload).raise_for_status().json()
    path = BASE + "/studies/" + result["study"]["study_id"] + "/collection-plan"
    response = client.get(path, params=SCOPE, headers=HEADERS)
    assert response.status_code == 200, response.text
    assert response.json()["rules"]
    assert all(
        rule.get("archive", {}).get("contract_sha256")
        for rule in response.json()["rules"]
    )
