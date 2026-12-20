# -*- coding: utf-8 -*-
# @Time    : 2026/12/2 00:58
# @Author  : Codex
# @File    : test_research_lineage_views.py
"""从真实授权 API 验证历史方案、运行与原始来源和采集证据的只读追溯。"""

from copy import deepcopy
from datetime import date
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import event

from modarchitect.api import create_app
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.input_sources.service import execute_acquisition
from modarchitect.runtime.workspace import COOKIE, principal
from modarchitect.studies import ResearchStudies, WorkspaceStudyStart
from test_collection_tasks_api import _approved_for_test, _study, maize as maize  # noqa: F401
from test_design_api import AUTH, ROOT, SELECTION, create_draft, new_draft
from test_design_api import live_design_api as live_design_api  # noqa: F401
from test_input_acquisition import SOURCE_INTERNAL, source_plan, weather_response
from test_research_runtime import BASE, WORKER, WRITE, ScientificRunner, calculate_next
from test_research_runtime import runtime_clients as runtime_clients  # noqa: F401
from test_study_collection_loop import _application, _calendar, _submit_model
from test_version_lineage_integrity import apply_version, publish_example


def test_single_study_lineage_routes_only_extend_read_access():
    """单研究页面仅新增共享 GET，不挂完整研究创建和运行写入口。"""
    paths = create_app().openapi()["paths"]
    prefix = "/api/v1/collection-workspace/studies/{study_id}"
    for suffix in ("/plan", "/runs/{run_id}/plan", "/datasets/{dataset_id}",
                   "/collection-submissions/{submission_id}", "/input-snapshots/{snapshot_id}/evidence"):
        assert set(paths[prefix + suffix]) == {"get"}
    assert prefix + "/runs" not in paths
    assert prefix + "/models" not in paths
    assert prefix + "/predictions" not in paths


def test_frozen_plan_survives_new_draft_and_publication_and_filters_origin(runtime_clients):
    """旧实例回读准确发布版本，来源白名单不泄露采用者身份或分配配置。"""
    client, other = runtime_clients
    example, saved, version = publish_example(client)
    owner = principal(client.cookies[COOKIE])
    body = WorkspaceStudyStart.model_validate({
        "design_version_id": version["design_version_id"], "observation_start": "2025-04-01", "observation_end": "2025-06-30",
        "objects": [{"object": example["observations"]["rows"][0]["object"], "reference_point": {"latitude": 39, "longitude": 116}}],
    })
    origin = {"workspace": "private-origin-owner", "source_design_id": saved["design_id"],
              "source_version_id": version["design_version_id"], "source_sha256": version["contract_sha256"],
              "source_name": "历史研究", "source_version_name": version["version_name"],
              "field_assignments": [{"private": "assignment"}], "request_key": "not-public"}
    study = ResearchStudies(client.app.state.research_runtime).create(owner, body, str(uuid4()), origin=origin)
    path = BASE + "/studies/" + str(study["study_id"]) + "/plan"
    before = client.get(path).raise_for_status().json()
    assert before["version"]["definition"] == version["definition"]
    assert identity_sha256(before["version"]["definition"]) == before["version"]["contract_sha256"]
    assert "plan" not in before
    assert set(before["source_origin"]) == {"source_design_id", "source_version_id", "source_sha256", "source_name", "source_version_name"}
    assert "private-origin-owner" not in str(before) and "not-public" not in str(before)
    assert other.get(path).status_code == 404
    opened = client.post(BASE + "/design-versions/" + version["design_version_id"] + "/drafts",
                         headers={**WRITE, "Idempotency-Key": str(uuid4())}).raise_for_status().json()
    changed = deepcopy(example["definition"])
    changed["name"] = "仅新版本的名称"
    updated = client.put(BASE + "/plans/" + saved["design_id"], headers=WRITE,
                         json={"definition": changed, "expected_revision": opened["revision"],
                               "version_name": "追溯新版本", "data_kind": "synthetic"}).raise_for_status().json()
    assert client.get(path).raise_for_status().json() == before
    client.post(BASE + "/plans/" + saved["design_id"] + "/publish", headers=WRITE,
                json={"expected_revision": updated["revision"]}).raise_for_status()
    assert client.get(path).raise_for_status().json() == before


def test_run_plan_reads_sealed_input_and_rejects_other_study(runtime_clients):
    """运行详情回读准确输入方案和数据集身份，同主体另一实施也不能混用编号。"""
    client, other = runtime_clients
    example, _, version = publish_example(client)
    field = example["observations"]["rows"][0]["object"]["field_ref"]
    study = apply_version(client, example, version, field)
    sibling = apply_version(client, example, version, "unrelated-field")
    path = BASE + "/studies/" + study["study_id"]
    data = client.post(path + "/datasets", headers=WRITE,
                       json={"observations": example["observations"], "data_kind": "synthetic"}).raise_for_status().json()
    run = client.post(path + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                     json={"dataset_snapshot_id": data["dataset_snapshot_id"], "operation": "train"}).raise_for_status().json()
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["run_id"] == run["run_id"]
    suffix = "/runs/" + run["run_id"] + "/plan"
    viewed = client.get(path + suffix).raise_for_status().json()
    assert viewed["plan"] == version["definition"]["research_plan"]
    assert viewed["plan_sha256"] == identity_sha256(viewed["plan"])
    assert viewed["input_sha256"] == run["input_sha256"]
    assert viewed["dataset_snapshot_id"] == data["dataset_snapshot_id"]
    assert viewed["design_version_id"] == version["design_version_id"]
    assert client.get(BASE + "/studies/" + sibling["study_id"] + suffix).status_code == 404
    assert other.get(path + suffix).status_code == 404


def _viewer(client, study, monkeypatch):
    """从正常业务授权签发只读页面票据，不替换页面主体校验。"""
    monkeypatch.setenv("MODARCHITECT_COLLECTION_SESSION_KEY", "lineage-read-test-session-key-1234567890123456789")
    ticket = client.post(study + "/viewer-sessions", headers=AUTH, json={"access": "read"}).raise_for_status().json()
    client.post("/api/v1/collection-workspace/sessions", headers={"X-Collection-Request": "1"},
                json={"ticket": ticket["ticket"]}).raise_for_status()
    return "/api/v1/collection-workspace/studies/" + study.rsplit("/", 1)[1]


def test_original_submission_is_scoped_and_read_only_for_viewer(maize, monkeypatch):
    """准确回执保留原 records 摘要及位置，viewer 只能读取对应研究。"""
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    maize.post(study + "/collection-application", headers=AUTH,
               json={**_application(maize, study), "auto_train": False}).raise_for_status()
    event = next(row for row in _calendar(maize, study) if row["rule"]["use"] == "model")
    saved = _submit_model(maize, study, event).raise_for_status().json()
    suffix = "/collection-submissions/" + saved["submission_id"]
    evidence = maize.get(study + suffix, headers=AUTH).raise_for_status().json()
    assert evidence["sha256"] == identity_sha256(evidence["records"])
    assert evidence["task"]["task_id"] == event["task_id"]
    assert evidence["task"]["object"] == event["object"]
    assert evidence["task"]["business_date"] == event["business_date"]
    assert not {"owner", "owner_json", "request_key", "submitted_by"} & evidence.keys()
    assert maize.get(study + suffix, headers={**AUTH, "X-Enterprise-Delegation": "other-company"}).status_code == 404
    page = _viewer(maize, study, monkeypatch)
    assert maize.get(page + suffix).raise_for_status().json() == evidence
    assert maize.get(page + "/plan").raise_for_status().json()["study"]["study_id"] == study.rsplit("/", 1)[1]
    assert maize.post(page + suffix, headers={"X-Collection-Request": "1"}, json={}).status_code == 405
    sibling = _study(maize, ["lai"], ["agb_kg_ha"], revised=True, end="2025-05-01", component_revision=2)
    assert maize.get(sibling + suffix, headers=AUTH).status_code == 404
    assert maize.get("/api/v1/collection-workspace/studies/" + sibling.rsplit("/", 1)[1] + suffix).status_code in {401, 403}


@pytest.mark.usefixtures("legacy_field_directory")
def test_source_evidence_keeps_exact_snapshot_and_rejects_cross_study(live_design_api, monkeypatch):
    """真实来源采集协议封存快照后，企业与单研究页面只读取原研究证据。"""
    client, _ = live_design_api
    draft = create_draft(client, new_draft(client, source_plan())).raise_for_status().json()
    version = client.post(ROOT + "/design-drafts/" + draft["design_id"] + "/publish", headers=AUTH,
                          json={"expected_revision": draft["revision"]}).raise_for_status().json()
    body = {"design_version_id": version["design_version_id"], "observation_start": "2025-04-01", "observation_end": "2025-04-30",
            "fields": {"selection": SELECTION, "field_refs": ["field-a"]}, "point_refs": ["field-a-point"]}
    study = client.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body).raise_for_status().json()
    sibling = client.post(ROOT + "/studies", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body).raise_for_status().json()
    path = ROOT + "/studies/" + study["study_id"]
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")
    queued = client.post(path + "/input-acquisitions", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                         json={"object": study["objects"][0], "start_date": "2025-04-01", "end_date": "2025-04-30"}).raise_for_status().json()
    job = client.post(SOURCE_INTERNAL + "/dispatch/next", headers=WORKER).raise_for_status().json()["job"]
    assert job["acquisition_id"] == queued["acquisition_id"]
    claim = client.post(SOURCE_INTERNAL + "/claim", headers=WORKER,
                        json={key: job[key] for key in ("acquisition_id", "dispatch_token")}).raise_for_status().json()

    def provider(request):
        """重放提供方协议，不将工程天气当成真实田间观测。"""
        return httpx.Response(200, json=weather_response(date(2025, 4, 1), date(2025, 4, 30)))

    snapshots = execute_acquisition(claim["input"], lambda: None, transport=httpx.MockTransport(provider))
    done = client.post(SOURCE_INTERNAL + "/" + job["acquisition_id"] + "/complete", headers=WORKER,
                       json={"attempt_id": claim["attempt_id"], "result": {"snapshots": snapshots}}).raise_for_status().json()
    suffix = "/input-snapshots/" + done["snapshot_ids"][0] + "/evidence"
    reads = []
    engine = client.app.state.research_runtime.designs.store.engine

    def count(_conn, _cursor, sql, _params, _ctx, _many):
        """按真实带成员条件的原件查询计数，不留存 SQL 或身份。"""
        if "FROM input_source_snapshots JOIN" in sql:
            reads.append(1)

    event.listen(engine, "before_cursor_execute", count)
    try:
        evidence = client.get(path + suffix, headers=AUTH).raise_for_status().json()
        assert len(reads) == 1
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert evidence["snapshot"] == snapshots[0]
    assert evidence["sha256"] == identity_sha256(snapshots[0])
    assert set(evidence) == {"snapshot_id", "snapshot", "sha256"}
    assert client.get(ROOT + "/studies/" + sibling["study_id"] + suffix, headers=AUTH).status_code == 404
    assert client.get(path + suffix, headers={**AUTH, "X-Enterprise-Delegation": "other-company"}).status_code == 404
    page = _viewer(client, path, monkeypatch)
    assert client.get(page + suffix).raise_for_status().json() == evidence
