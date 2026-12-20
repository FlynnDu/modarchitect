# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:20
# @Author  : Codex
# @File    : test_shared_collection_jobs.py
"""从业务HTTP验证跨研究同人一次采集、不同人独立履约及准确原始事实。"""

from uuid import uuid4

import pytest

from modarchitect.system_inputs import configure_input

from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    plan_case,
    publish,
    binding,
    application_payload,
    post,
)


def implement(client, *, site, collector="C1", definition=None):
    """发布独立研究，实际实施到同一业务地块和采样单元。"""
    saved, version = publish(client, definition)
    response = post(
        client,
        "/studies/implement",
        application_payload(
            client, binding(saved, version, site=site, collector=collector)
        ),
    )
    assert response.status_code == 201, response.text
    from manual_dispatch_fixtures import materialize_study

    materialize_study(client, response.json()["study"]["study_id"])
    return response.json()["study"]["study_id"]


def jobs(client, collector="C1", *, site):
    """受信业务后端查询人员全部研究任务，不要求先选择研究列表。"""
    response = client.get(
        BASE + "/collection-jobs",
        params={
            **SCOPE,
            "collector_ref": collector,
            "start_date": "2025-04-01",
            "end_date": "2025-04-12",
            "site_id": site,
        },
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]


def submit_job(
    client,
    job,
    *,
    fields=None,
    key=None,
    record_ref="SIMULATED-FIELD-OBS-01",
    collector="C1",
):
    """仅生成明确模拟值，实际对象、字段单位和表单修订均从正式接口读取。"""
    detail = (
        client.get(
            BASE + "/collection-jobs/" + job["job_id"],
            params={**SCOPE, "collector_ref": collector},
            headers=HEADERS,
        )
        .raise_for_status()
        .json()
    )
    fields = fields or detail["form"]["fields"]
    payload = {
        "revision_sha256": detail["revision_sha256"],
        "observations": [
            {
                "record_ref": record_ref,
                "observed_on": detail["window"]["start_date"],
                "measurements": {
                    code: {"value": 2.0, "unit": detail["form"]["fields"][code]["unit"]}
                    for code in fields
                },
            }
        ],
    }
    return post(
        client,
        "/collection-jobs/" + job["job_id"] + "/submission",
        payload,
        query={"collector_ref": collector},
        key=key,
    ), payload


def test_same_person_collects_once_for_two_independent_studies(research_client):
    """两个方案日历需求保留，一次录入产生一组原观测及两条研究采用。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first, second = implement(client, site=site), implement(client, site=site)
    selected = [
        row
        for row in jobs(client, site=site)
        if {m["study_id"] for m in row["members"]} == {first, second}
    ]
    assert len(selected) == 24
    job = selected[0]
    response = client.get(
        BASE + "/collection-jobs/" + job["job_id"],
        params={**SCOPE, "collector_ref": "C1"},
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text
    detail = response.json()
    measurements = {
        code: {"value": 2.0, "unit": field["unit"]}
        for code, field in detail["form"]["fields"].items()
    }
    payload = {
        "revision_sha256": detail["revision_sha256"],
        "observations": [
            {
                "record_ref": "SIMULATED-FIELD-OBS-01",
                "observed_on": detail["window"]["start_date"],
                "measurements": measurements,
            }
        ],
    }
    receipt = post(
        client,
        "/collection-jobs/" + job["job_id"] + "/submission",
        payload,
        query={"collector_ref": "C1"},
    )
    assert receipt.status_code == 200, receipt.text
    result = receipt.json()
    assert len(result["observation_ids"]) == 1
    assert {row["study_id"] for row in result["adoptions"]} == {first, second}
    refreshed = [
        row for row in jobs(client, site=site) if row["job_id"] == job["job_id"]
    ][0]
    assert refreshed["status"] == "completed"
    for study in (first, second):
        data = client.get(
            BASE + "/studies/" + study + "/collection-data",
            params=SCOPE,
            headers=HEADERS,
        )
        assert data.status_code == 200, data.text
        assert len(data.json()["daily"]) == 1
        adoption = next(row for row in result["adoptions"] if row["study_id"] == study)
        evidence = (
            client.get(
                BASE
                + "/studies/"
                + study
                + "/collection-submissions/"
                + adoption["submission_id"],
                params=SCOPE,
                headers=HEADERS,
            )
            .raise_for_status()
            .json()
        )
        assert (
            evidence["records"][0]["source_observation_id"]
            == result["observation_ids"][0]
        )
    foreign_receipt = next(
        row for row in result["adoptions"] if row["study_id"] == second
    )
    assert (
        client.get(
            BASE
            + "/studies/"
            + first
            + "/collection-submissions/"
            + foreign_receipt["submission_id"],
            params=SCOPE,
            headers=HEADERS,
        ).status_code
        == 404
    )


def test_different_people_have_two_todos_and_no_automatic_cross_completion(
    research_client,
):
    """同一地点指标分给两个人时，各自待办，C1录入不履约C2的任务。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first = implement(client, site=site, collector="C1")
    second = implement(client, site=site, collector="C2")
    first_jobs = [
        row
        for row in jobs(client, "C1", site=site)
        if any(m["study_id"] == first for m in row["members"])
    ]
    second_jobs = [
        row
        for row in jobs(client, "C2", site=site)
        if any(m["study_id"] == second for m in row["members"])
    ]
    assert len(first_jobs) == len(second_jobs) == 24
    assert not {row["job_id"] for row in first_jobs} & {
        row["job_id"] for row in second_jobs
    }
    assert all(row["status"] == "pending" for row in second_jobs)
    submitted, _ = submit_job(client, first_jobs[0])
    assert submitted.status_code == 200, submitted.text
    assert {entry["study_id"] for entry in submitted.json()["adoptions"]} == {first}
    assert all(row["status"] == "pending" for row in jobs(client, "C2", site=site))
    assert (
        client.get(
            BASE + "/studies/" + second + "/collection-data",
            params=SCOPE,
            headers=HEADERS,
        )
        .raise_for_status()
        .json()["daily"]
        == []
    )


def height_definition(*, include_lai):
    """同一冠层作业的株高与LAI仍保持准确点位来源，不用单株指标冒充区域值。"""
    definition = plan_case()
    height = configure_input(
        "sampling_indicator:height_cm@1.0.0",
        {},
        "covariate" if include_lai else "target",
    )
    if include_lai:
        definition["variables"].append(height["variable"])
        definition["collection_requirements"].append(height["requirement"])
        definition["input_recipes"]["observations"]["variable_codes"].append(
            "height_cm"
        )
        definition["input_recipes"]["regression_config"]["value"]["features"].append(
            "height_cm"
        )
    else:
        definition["variables"][-1] = height["variable"]
        definition["collection_requirements"][-1] = height["requirement"]
        definition["input_recipes"]["observations"]["variable_codes"][-1] = "height_cm"
        definition["input_recipes"]["regression_config"]["value"]["targets"] = [
            "height_cm"
        ]
        definition["evaluation"]["target_codes"] = ["height_cm"]
    return definition


def test_partial_measurements_keep_one_original_and_separate_research_progress(
    research_client,
):
    """株高已测可满足A，B缺LAI继续待办；补同次LAI不复制株高或生成第二独立样本。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first = implement(
        client, site=site, definition=height_definition(include_lai=False)
    )
    second = implement(
        client, site=site, definition=height_definition(include_lai=True)
    )
    job = next(
        row
        for row in jobs(client, site=site)
        if set(row["form"]["fields"]) == {"height_cm", "lai_point"}
    )
    response, _ = submit_job(client, job, fields=["height_cm"])
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "partial"
    assert {row["study_id"] for row in response.json()["adoptions"]} == {first}
    original_id = response.json()["observation_ids"][0]
    current = next(
        row for row in jobs(client, site=site) if row["job_id"] == job["job_id"]
    )
    assert current["status"] == "partial"
    assert len(current["observations"]) == 1
    height_source = current["observations"][0]["source_fields"]["height_cm"]
    different, _ = submit_job(
        client, job, fields=["lai_point"], record_ref="ANOTHER-PHYSICAL-OBSERVATION"
    )
    assert different.status_code == 409, different.text
    response, _ = submit_job(client, job, fields=["lai_point"])
    assert response.status_code == 200, response.text
    assert response.json()["observation_ids"] == [original_id]
    assert {row["study_id"] for row in response.json()["adoptions"]} == {second}
    current = next(
        row for row in jobs(client, site=site) if row["job_id"] == job["job_id"]
    )
    assert current["status"] == "completed"
    assert current["observations"][0]["source_fields"]["height_cm"] == height_source


@pytest.mark.parametrize(
    "kind", ["unit", "outside_date", "extra_field", "wrong_person", "stale_revision"]
)
def test_invalid_shared_command_preserves_pending_state(research_client, kind):
    """单位、日期、字段、人员和表单修订的反例都不得产生原始事实或研究履约。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    implement(client, site=site)
    job = jobs(client, site=site)[0]
    field, contract = next(iter(job["form"]["fields"].items()))
    payload = {
        "revision_sha256": job["revision_sha256"],
        "observations": [
            {
                "record_ref": "SIMULATED-INVALID",
                "observed_on": job["window"]["start_date"],
                "measurements": {field: {"value": 2.0, "unit": contract["unit"]}},
            }
        ],
    }
    person = "C1"
    expected = 422
    if kind == "unit":
        payload["observations"][0]["measurements"][field]["unit"] = "unregistered_unit"
    elif kind == "outside_date":
        payload["observations"][0]["observed_on"] = "2025-03-31"
    elif kind == "extra_field":
        payload["observations"][0]["measurements"]["unknown_indicator"] = {
            "value": 2.0,
            "unit": "cm",
        }
    elif kind == "wrong_person":
        person, expected = "C2", 404
    else:
        payload["revision_sha256"], expected = "a" * 64, 409
    response = post(
        client,
        "/collection-jobs/" + job["job_id"] + "/submission",
        payload,
        query={"collector_ref": person},
    )
    assert response.status_code == expected, response.text
    refreshed = next(
        row for row in jobs(client, site=site) if row["job_id"] == job["job_id"]
    )
    assert refreshed["status"] == "pending" and refreshed["observations"] == []


def test_common_window_uses_all_members_without_transitive_merging(research_client):
    """A在1—3日、B在3—5日、C在5—7日，不能因两两部分重叠合成三方作业。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    studies = []
    for start, end in ((1, 3), (3, 5), (5, 7)):
        definition = plan_case()
        definition["observation_windows"] = [
            {"start_month_day": f"04-{start:02d}", "end_month_day": f"04-{end:02d}"}
        ]
        for item in definition["collection_plan"]:
            item.update(interval_days=10, completion_window={"duration_days": 3})
        studies.append(implement(client, site=site, definition=definition))
    result = jobs(client, site=site)
    assert len(result) == 4
    assert all(len(row["members"]) <= 2 for row in result)
    combined = [row for row in result if len(row["members"]) == 2]
    assert len(combined) == 2
    assert all(
        row["window"] == {"start_date": "2025-04-03", "end_date": "2025-04-03"}
        for row in combined
    )

def test_exclusive_work_plan_site(monkeypatch):
    """旧共享和旧预约拒绝独占地块，其他地块及未启用范围仍由原流程处理。"""
    from datetime import date
    from types import SimpleNamespace

    from modarchitect.persistence.base import DesignConflict
    from modarchitect.persistence.shared_collection_registration import (
        register, register_events, require_legacy_dispatch, reserve_legacy_specimen,
    )

    business = dict(SCOPE, entity_id=201, entity_info_id=302, site_id=13)
    context = {"business_context": business}
    study = {"context_json": context}
    monkeypatch.setenv("MODARCHITECT_WORK_PLAN_ONLY_SITES", "batch_acceptance/1/201/302/13")
    require_legacy_dispatch({"business_context": dict(business, entity_info_id=303)})
    require_legacy_dispatch({"business_context": dict(business, site_id=14)})
    with pytest.raises(DesignConflict):
        register(None, study, {}, {}, date(2026, 12, 16))
    with pytest.raises(DesignConflict):
        register_events(None, study, [{"kind": "manual"}])
    tx = SimpleNamespace(connection=SimpleNamespace(
        execute=lambda query: SimpleNamespace(scalar_one=lambda: context)
    ))
    with pytest.raises(DesignConflict):
        reserve_legacy_specimen(tx, {"rules": [{"rule_code": "sample"}]},
                                {"rule_code": "sample", "study_id": uuid4()})
    monkeypatch.delenv("MODARCHITECT_WORK_PLAN_ONLY_SITES")
    require_legacy_dispatch(context)


def test_exclusive_site_blocks_queued_calendar(research_client, monkeypatch):
    """已排队的旧日历在切换后不能再发作业，新申请也必须拒绝。"""
    from manual_dispatch_fixtures import service_owner
    from modarchitect.persistence.base import DesignConflict

    client = research_client
    site = 1000 + uuid4().int % 1000000
    saved, version = publish(client)
    request = application_payload(client, binding(saved, version, site=site))
    response = post(client, "/studies/implement", request)
    assert response.status_code == 201, response.text
    study = response.json()["study"]["study_id"]
    service, owner, study_id = service_owner(client, study)
    monkeypatch.setenv("MODARCHITECT_WORK_PLAN_ONLY_SITES", f"batch_acceptance/1/201/301/{site}")
    with pytest.raises(DesignConflict):
        service.materialize(owner, study_id, limit=1)
    saved, version = publish(client)
    request = application_payload(client, binding(saved, version, site=site))
    assert post(client, "/studies/implement", request).status_code == 409
    monkeypatch.delenv("MODARCHITECT_WORK_PLAN_ONLY_SITES")
    assert service.materialize(owner, study_id, limit=1) == 1
