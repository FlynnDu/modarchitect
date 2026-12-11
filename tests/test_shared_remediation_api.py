# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:25
# @Author  : Codex
# @File    : test_shared_remediation_api.py
"""跨主体企业作业、研究隔离及延迟物化的真实PG验收。"""

from datetime import datetime, timedelta, timezone
import pytest
from uuid import uuid4
from fastapi import Request

from modarchitect.routes import principal
from modarchitect.contracts.enterprise.identity import (
    VerifiedPrincipal,
    CompanyIdentity,
)
from modarchitect.study_loop import StudyCollectionLoop
from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    post,
)
from test_shared_collection_jobs import implement, jobs, submit_job


def subjects(client):
    """仅替换已核验身份提供方，生产请求不能自行指定主体。"""
    current = {
        "subject": "researcher-A",
        "source": SCOPE["provider_name"],
        "company": 1,
    }

    def identity(request: Request):
        now = datetime.now(timezone.utc)
        return VerifiedPrincipal(
            CompanyIdentity(current["source"], current["company"]),
            current["subject"],
            "modarchitect_api",
            "acceptance_identity",
            now,
            now + timedelta(hours=1),
        )

    client.app.dependency_overrides[principal] = identity
    return current


def test_enterprise_same_collector_cross_subject_one_job_and_private_research(
    research_client, monkeypatch
):
    """企业一次观测双采用，研究与回执隔离，跨企业返回404。"""
    monkeypatch.setenv(
        "MODARCHITECT_COLLECTION_SESSION_KEY",
        "isolated-collector-session-key-1234567890",
    )
    client = research_client
    actor = subjects(client)
    site = 1000 + uuid4().int % 1000000
    first = implement(client, site=site, collector="W01")
    actor["subject"] = "researcher-B"
    second = implement(client, site=site, collector="W01")
    actor["subject"] = "researcher-A"
    shared = jobs(client, "W01", site=site)
    assert len(shared) == 24 and all(
        {m["study_id"] for m in row["members"]} == {first, second} for row in shared
    )
    allowed = {
        "study_id",
        "design_id",
        "design_version_id",
        "required_fields",
        "member_id",
        "task_id",
        "rule_code",
        "research_name",
        "status",
    }
    assert all(set(m) == allowed for row in shared for m in row["members"])
    assert (
        client.get(
            BASE + "/studies/" + second, params=SCOPE, headers=HEADERS
        ).status_code
        == 404
    )
    response, _ = submit_job(client, shared[0], collector="W01")
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert {a["study_id"] for a in receipt["adoptions"]} == {first, second}
    foreign = next(a for a in receipt["adoptions"] if a["study_id"] == second)
    assert (
        client.get(
            BASE
            + "/studies/"
            + second
            + "/collection-submissions/"
            + foreign["submission_id"],
            params=SCOPE,
            headers=HEADERS,
        ).status_code
        == 404
    )
    # 使用真实B数据集检验隔离，随机不存在ID的404不能替代此证据。
    for other in shared:
        if other["job_id"] != shared[0]["job_id"]:
            completed, _ = submit_job(client, other, collector="W01")
            assert completed.status_code == 200, completed.text
    actor["subject"] = "researcher-B"
    snapshot = post(
        client, "/studies/" + second + "/datasets", {"use_collection_tasks": True}
    )
    assert snapshot.status_code == 200, snapshot.text
    snapshot_id = snapshot.json()["dataset_snapshot_id"]
    actor["subject"] = "researcher-A"
    assert (
        client.get(
            BASE + "/studies/" + second + "/datasets/" + snapshot_id,
            params=SCOPE,
            headers=HEADERS,
        ).status_code
        == 404
    )
    ticket = (
        post(client, "/collector-access", {"collector_ref": "W01", "access": "manage"})
        .raise_for_status()
        .json()["ticket"]
    )
    client.post(
        "/api/v1/collector-workspace/sessions",
        json={"ticket": ticket},
        headers={"X-Collection-Request": "1"},
    ).raise_for_status()
    calendar = (
        client.get(
            "/api/v1/collector-workspace/jobs",
            params={
                "start_date": "2025-04-01",
                "end_date": "2025-04-12",
                "site_id": site,
            },
        )
        .raise_for_status()
        .json()
    )
    assert len(calendar["items"]) == 24 and len(calendar["items"][0]["members"]) == 2
    actor["company"] = 2
    assert (
        client.get(
            BASE + "/collection-jobs/" + shared[0]["job_id"],
            params={**SCOPE, "company_id": 2, "collector_ref": "W01"},
            headers=HEADERS,
        ).status_code
        == 404
    )


def test_private_workspace_subjects_do_not_merge(research_client):
    """个人工作区直接核验底层RLS，业务直接实施入口拒绝私有主体。"""
    import os
    from sqlalchemy import create_engine, insert, select
    from modarchitect.persistence.design_store import DesignStore
    from modarchitect.persistence.shared_collection_tables import jobs as job_table
    from modarchitect.contracts.identifiers import identity_sha256
    from modarchitect.shared_collection_rules import physical_bucket
    from modarchitect.persistence.shared_collection_registration import work_subject

    engine = create_engine(
        os.environ["MODARCHITECT_TEST_DATABASE_URL"], hide_parameters=True
    )
    store = DesignStore(engine)
    now = datetime.now(timezone.utc)
    owners = [
        VerifiedPrincipal(
            CompanyIdentity("modarchitect_workspace", 1),
            "private-" + str(uuid4()),
            "modarchitect_workspace_ui",
            "test",
            now,
            now + timedelta(hours=1),
        )
        for _ in range(2)
    ]
    identity = dict(
        provider_name="simulated",
        company_id=1,
        entity_id=2,
        entity_info_id=3,
        site_id=4,
    )
    signature = {"business_context": identity, "crop_variety_no": "sim-maize"}
    ids = []
    try:
        for owner in owners:
            job_id = uuid4()
            ids.append(job_id)
            with store.transaction(owner) as tx:
                tx.connection.execute(
                    insert(job_table).values(
                        job_id=job_id,
                        resource_scope_id=tx._scope_id(),
                        subject=owner.subject,
                        collector_ref="W01",
                        bucket_sha256=identity_sha256(signature),
                        physical_sha256=physical_bucket(signature),
                        signature_json=signature,
                        crop_variety_no="sim-maize",
                        **identity,
                    )
                )
        for owner, own_id, foreign in (
            (owners[0], ids[0], ids[1]),
            (owners[1], ids[1], ids[0]),
        ):
            with store.transaction(owner) as tx:
                visible = set(
                    tx.connection.execute(
                        select(job_table.c.job_id).where(job_table.c.job_id.in_(ids))
                    ).scalars()
                )
                assert visible == {own_id} and foreign not in visible
        assert work_subject(owners[0]) != work_subject(owners[1])
    finally:
        engine.dispose()


def test_late_materialization_adopts_existing_originals_in_same_transaction(
    research_client, monkeypatch
):
    """A先采而B未物化时保持部分完成，B物化后同源采用且重试幂等。"""
    client = research_client
    subjects(client)
    site = 1000 + uuid4().int % 1000000
    first = implement(client, site=site)
    original = StudyCollectionLoop.materialize
    captured = {}

    def defer(self, owner, study_id, **kwargs):
        captured.update(service=self, owner=owner, study_id=study_id)
        return 0

    monkeypatch.setattr(StudyCollectionLoop, "materialize", defer)
    second = implement(client, site=site)
    selected = jobs(client, site=site)[0]
    assert {m["study_id"] for m in selected["members"]} == {first, second}
    assert (
        next(m for m in selected["members"] if m["study_id"] == second)["task_id"]
        is None
    )
    response, _ = submit_job(client, selected)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "partial"
    monkeypatch.setattr(StudyCollectionLoop, "materialize", original)
    assert (
        original(
            captured["service"], captured["owner"], captured["study_id"], limit=500
        )
        == 24
    )
    refreshed = next(
        row for row in jobs(client, site=site) if row["job_id"] == selected["job_id"]
    )
    assert refreshed["status"] == "completed" and all(
        m["status"] == "completed" for m in refreshed["members"]
    )
    assert (
        refreshed["observations"][0]["observation_id"]
        == response.json()["observation_ids"][0]
    )
    assert (
        original(
            captured["service"], captured["owner"], captured["study_id"], limit=500
        )
        == 0
    )


@pytest.mark.parametrize("actual,expected", [("2025-04-03", 2), ("2025-04-08", 1)])
def test_full_cycle_and_selected_stage_share_job_but_adopt_independently(
    research_client, monkeypatch, actual, expected
):
    """旧显式十二日完成窗跨参考阶段，实际日仅供符合各自条件的研究采用。"""
    from copy import deepcopy
    from batch_shared_fixtures import plan_case
    from modarchitect.crop_growth_stages import CropGrowthStages, CropObservationStage

    catalog = CropGrowthStages(
        crop_code="maize",
        status="approved",
        template_sha256="a" * 64,
        items=(
            CropObservationStage(code="early", name="参考阶段"),
            CropObservationStage(code="late", name="参考阶段"),
        ),
    )
    monkeypatch.setattr(
        "modarchitect.collection_catalog.read_crop_growth_stages", lambda crop: catalog
    )
    monkeypatch.setattr(
        "modarchitect.crop_growth_stages.read_crop_growth_stages", lambda crop: catalog
    )
    snapshot = dict(
        template_sha256="a" * 64,
        variety_no="sim-maize",
        sowing_date="2025-04-01",
        durations_sha256="b" * 64,
        stages=[
            dict(
                code="early",
                name="参考阶段",
                start_date="2025-04-01",
                end_date="2025-04-05",
                duration_days=5,
            ),
            dict(
                code="late",
                name="参考阶段",
                start_date="2025-04-06",
                end_date="2025-08-01",
                duration_days=118,
            ),
        ],
    )
    snapshot["stage_catalog"] = catalog.model_dump(mode="json")
    monkeypatch.setattr(
        "modarchitect.crop_varieties.read_variety_stage_schedule",
        lambda *args, **kwargs: deepcopy(snapshot),
    )
    definition = plan_case()
    definition.pop("observation_windows")
    definition.pop("collection_timing")
    definition["observation_alignment"] = dict(
        version="1.0",
        purpose="retrospective",
        incomplete_rows="reject",
        past_inputs=[
            dict(
                variable_code="soil_nitrate_n_0_20cm",
                max_age_days=1,
                rationale="旧明确跨日合同的阶段边界验收",
            )
        ],
    )
    for item in definition["collection_plan"]:
        item.update(
            interval_days=12,
            completion_window={"duration_days": 12},
            execution_window={"start_date": "2025-04-01", "end_date": "2025-04-12"},
        )
    selected = deepcopy(definition)
    for item in selected["collection_plan"]:
        item["growth_stages"] = dict(
            mode="selected", template_sha256="a" * 64, stage_codes=["early"]
        )
    site = 1000 + uuid4().int % 1000000
    first = implement(research_client, site=site, definition=definition)
    second = implement(research_client, site=site, definition=selected)
    shared = jobs(research_client, site=site)
    assert len(shared) == 2 and all(len(row["members"]) == 2 for row in shared)
    job = shared[0]
    body = dict(
        revision_sha256=job["revision_sha256"],
        observations=[
            dict(
                record_ref="SIMULATED-STAGE-OBS",
                observed_on=actual,
                measurements={
                    code: dict(value=2.0, unit=field["unit"])
                    for code, field in job["form"]["fields"].items()
                },
            )
        ],
    )
    result = post(
        research_client,
        "/collection-jobs/" + job["job_id"] + "/submission",
        body,
        query={"collector_ref": "C1"},
    )
    assert result.status_code == 200, result.text
    assert len(result.json()["adoptions"]) == expected
    adopted = {row["study_id"] for row in result.json()["adoptions"]}
    assert first in adopted and (second in adopted) == (expected == 2)
    assert result.json()["status"] == ("completed" if expected == 2 else "partial")


def test_late_member_missing_fields_stays_partial_until_same_observation_is_completed(
    research_client, monkeypatch
):
    """缺少LAI不会因物化被编造，补同次字段后原观测ID不变。"""
    from test_shared_collection_jobs import height_definition

    client = research_client
    site = 1000 + uuid4().int % 1000000
    first = implement(
        client, site=site, definition=height_definition(include_lai=False)
    )
    original = StudyCollectionLoop.materialize
    captured = {}

    def defer(self, owner, study_id, **kwargs):
        captured.update(service=self, owner=owner, study_id=study_id)
        return 0

    monkeypatch.setattr(StudyCollectionLoop, "materialize", defer)
    second = implement(
        client, site=site, definition=height_definition(include_lai=True)
    )
    job = next(
        row
        for row in jobs(client, site=site)
        if {m["study_id"] for m in row["members"]} == {first, second}
        and set(row["form"]["fields"]) == {"height_cm", "lai_point"}
    )
    height = "height_cm"
    accepted, _ = submit_job(client, job, fields=[height])
    assert accepted.status_code == 200, accepted.text
    original(captured["service"], captured["owner"], captured["study_id"], limit=500)
    partial = next(
        row for row in jobs(client, site=site) if row["job_id"] == job["job_id"]
    )
    assert (
        partial["status"] == "partial"
        and next(m for m in partial["members"] if m["study_id"] == second)["status"]
        == "pending"
    )
    completed, _ = submit_job(client, partial, fields=["lai_point"])
    assert completed.status_code == 200, completed.text
    assert (
        completed.json()["status"] == "completed"
        and completed.json()["observation_ids"] == accepted.json()["observation_ids"]
    )


def test_late_materialization_also_adopts_granted_originals(
    research_client, monkeypatch
):
    """历史授权先满足已物化成员，晚物化成员沿同一授权补采用。"""
    client = research_client
    from historical_collection_fixtures import legacy_separate_study

    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    source = jobs(client, site=site)[0]
    accepted, _ = submit_job(client, source)
    assert accepted.status_code == 200
    second = legacy_separate_study(client, site, source)
    legacy_target = next(row for row in jobs(client, site=site)
        if row["scope"] == source["scope"] and row["window"] == source["window"]
        and {m["study_id"] for m in row["members"]} == {second})
    original = StudyCollectionLoop.materialize
    captured = {}

    def defer(self, owner, study_id, **kwargs):
        captured.update(service=self, owner=owner, study_id=study_id)
        return 0

    monkeypatch.setattr(StudyCollectionLoop, "materialize", defer)
    from uuid import UUID

    third = legacy_separate_study(client, site, source, target_job_id=UUID(legacy_target["job_id"]))
    target = next(
        row
        for row in jobs(client, site=site)
        if row["scope"] == source["scope"]
        and row["window"] == source["window"]
        and {m["study_id"] for m in row["members"]} == {second, third}
    )
    source = next(
        row for row in jobs(client, site=site) if row["job_id"] == source["job_id"]
    )
    body = dict(
        source_job_id=source["job_id"],
        revision_sha256=target["revision_sha256"],
        source_revision_sha256=source["revision_sha256"],
    )
    reused = post(
        client,
        "/collection-jobs/" + target["job_id"] + "/adoption",
        body,
        query={"collector_ref": "C1"},
    )
    assert reused.status_code == 200, reused.text
    assert reused.json()["status"] == "partial"
    original(captured["service"], captured["owner"], captured["study_id"], limit=500)
    target = next(
        row for row in jobs(client, site=site) if row["job_id"] == target["job_id"]
    )
    assert target["status"] == "adopted" and all(
        m["status"] == "completed" for m in target["members"]
    )
    assert [row["observation_id"] for row in target["observations"]] == accepted.json()[
        "observation_ids"
    ]
