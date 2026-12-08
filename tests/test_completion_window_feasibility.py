# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:04
# @Author  : Codex
# @File    : test_completion_window_feasibility.py
"""按农业实际可择日采集验证预览，窗口开始日不等于实际测量日。"""

from uuid import uuid4

import pytest

from batch_shared_fixtures import (
    research_client as research_client,
    plan_case,
    publish,
    binding,
    application_payload,
    post,
)


@pytest.mark.parametrize("soil_end,can_activate", [(2, True), (1, False)])
def test_actual_common_day_controls_implementation_qualification(
    research_client, soil_end, can_activate
):
    """土壤1—2日与冠层2—3日可同在2日测；没有交集时仍须拒绝实施。"""
    client = research_client
    definition = plan_case()
    definition.pop("observation_windows")
    definition.pop("collection_timing")
    for item in definition["collection_plan"]:
        soil = "soil_testing" in item["item_code"]
        item.update(
            interval_days=5,
            completion_window={"duration_days": 2},
            execution_window={
                "start_date": "2025-04-01" if soil else "2025-04-02",
                "end_date": f"2025-04-{soil_end:02d}" if soil else "2025-04-03",
            },
        )
    saved, version = publish(client, definition)
    study = binding(saved, version, site=1000 + uuid4().int % 1000000)
    payload = application_payload(client, study)
    response = post(client, "/studies/collection-preview", payload)
    assert response.status_code == 200, response.text
    coverage = response.json()["model_data_coverage"]
    assert coverage["can_activate"] is can_activate, coverage
    if can_activate:
        assert coverage["complete_rows"] == 1
        assert coverage["basis"] == "completion_window_feasibility"
        assert coverage["days"][0]["business_date"] == "2025-04-02"
    result = post(client, "/studies/implement", payload)
    assert result.status_code == (201 if can_activate else 422), result.text
