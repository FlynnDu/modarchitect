# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:55
# @Author  : Codex
# @File    : test_shared_observed_stage.py
"""田间实测物候可作为当日采用证据，不能被参考日程取代或向其他日期外推。"""

from copy import deepcopy
from uuid import uuid4
import pytest

from modarchitect.crop_growth_stages import CropGrowthStages, CropObservationStage
from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    plan_case,
    post,
)
from test_shared_collection_jobs import implement, jobs


@pytest.mark.parametrize(
    "actual_date,expected_status",
    [("2025-04-01", "completed"), ("2025-04-02", "partial")],
)
def test_late_observed_stage_adopts_only_measurements_on_its_actual_date(
    research_client, monkeypatch, actual_date, expected_status
):
    """先采A，B待田间物候确认；确认仅为当日观测补采用，原事实及其他日仍不变。"""
    catalog = CropGrowthStages(
        crop_code="maize",
        status="approved",
        template_sha256="a" * 64,
        items=(CropObservationStage(code="early", name="前期"),),
    )
    monkeypatch.setattr(
        "modarchitect.collection_catalog.read_crop_growth_stages", lambda crop: catalog
    )
    monkeypatch.setattr(
        "modarchitect.crop_growth_stages.read_crop_growth_stages", lambda crop: catalog
    )
    definition = plan_case()
    definition.pop("observation_windows")
    definition.pop("collection_timing")
    for item in definition["collection_plan"]:
        item.update(
            interval_days=12,
            completion_window={"duration_days": 2},
            execution_window={"start_date": "2025-04-01", "end_date": "2025-04-12"},
        )
    selected = deepcopy(definition)
    for item in selected["collection_plan"]:
        item["growth_stages"] = {
            "mode": "selected",
            "template_sha256": "a" * 64,
            "stage_codes": ["early"],
        }
    site = 1000 + uuid4().int % 1000000
    first = implement(research_client, site=site, definition=definition)
    second = implement(research_client, site=site, definition=selected)
    job = jobs(research_client, site=site)[0]
    assert {m["study_id"] for m in job["members"]} == {first, second}
    assert next(m for m in job["members"] if m["study_id"] == second)["task_id"] is None
    submitted = post(
        research_client,
        "/collection-jobs/" + job["job_id"] + "/submission",
        {
            "revision_sha256": job["revision_sha256"],
            "observations": [
                {
                    "record_ref": "SIMULATED-PHENOLOGY-OBS",
                    "observed_on": actual_date,
                    "measurements": {
                        code: {"value": 2.0, "unit": field["unit"]}
                        for code, field in job["form"]["fields"].items()
                    },
                }
            ],
        },
        query={"collector_ref": "C1"},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "partial"
    events = (
        research_client.get(
            BASE + "/studies/" + second + "/collection-calendar",
            params={**SCOPE, "start_date": "2025-04-01", "end_date": "2025-04-01"},
            headers=HEADERS,
        )
        .raise_for_status()
        .json()["items"]
    )
    confirmed = post(
        research_client,
        "/studies/"
        + second
        + "/collection-calendar/"
        + events[0]["event_id"]
        + "/observed-stage",
        {"code": "early", "evidence_ref": "SIMULATED-FIELD-PHENOLOGY-20250401"},
    )
    assert confirmed.status_code == 200, confirmed.text
    # 物候确认只提交持久派发信号；沿正式后台边界物化后再验收采用结果。
    from manual_dispatch_fixtures import materialize_study

    materialize_study(research_client, second)
    refreshed = next(
        row
        for row in jobs(research_client, site=site)
        if row["job_id"] == job["job_id"]
    )
    assert refreshed["status"] == expected_status, refreshed
    assert [
        row["observation_id"] for row in refreshed["observations"]
    ] == submitted.json()["observation_ids"]
