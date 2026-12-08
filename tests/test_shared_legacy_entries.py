# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:47
# @Author  : Codex
# @File    : test_shared_legacy_entries.py
"""采集组JSON及两类Excel旧入口均落同一原事实，并供两研究独立采用。"""

from io import BytesIO
from uuid import UUID, uuid4

from openpyxl import load_workbook
import pytest
from sqlalchemy import func, select

from modarchitect.collection_spreadsheets import MEDIA_TYPE
from modarchitect.persistence.base import internal_principal
from modarchitect.persistence.collection_tables import submissions
from batch_shared_fixtures import (
    research_client as research_client,
    BASE,
    HEADERS,
    SCOPE,
    post,
)
from test_shared_collection_jobs import implement, jobs


@pytest.mark.parametrize("entry", ["group_json", "task_excel", "group_excel"])
def test_legacy_entry_protocols_create_one_original_and_two_adoptions(
    research_client, entry
):
    """既有协议完整执行预览、确认和回读，不要求调用方迁移新观测接口。"""
    client = research_client
    site = 1000 + uuid4().int % 1000000
    first, second = implement(client, site=site), implement(client, site=site)
    job = jobs(client, site=site)[0]
    member = next(row for row in job["members"] if row["study_id"] == first)
    prefix = "/studies/" + first
    day = job["window"]["start_date"]
    if entry == "group_json":
        calendar = (
            client.get(
                BASE + prefix + "/collection-calendar",
                params={**SCOPE, "start_date": day, "end_date": day},
                headers=HEADERS,
            )
            .raise_for_status()
            .json()["items"]
        )
        event = next(row for row in calendar if row["task_id"] == member["task_id"])
        form = (
            client.get(
                BASE + prefix + "/collection-calendar/" + event["event_id"] + "/form",
                params=SCOPE,
                headers=HEADERS,
            )
            .raise_for_status()
            .json()
        )
        body = {
            "event_ids": form["event_ids"],
            "entry_format": "indicator_results_v1",
            "observations": [
                {
                    "record_ref": "SIMULATED-OLD-GROUP",
                    "observed_on": day,
                    "measurements": {
                        code: {"value": 2.0, "unit": field["unit"]}
                        for code, field in form["form"]["fields"].items()
                    },
                }
            ],
        }
        response = post(
            client,
            prefix + "/collection-calendar/" + event["event_id"] + "/submission",
            body,
        )
        assert response.status_code == 200, response.text
    else:
        if entry == "task_excel":
            path = prefix + "/collection-import"
            params = {
                **SCOPE,
                "rule_code": member["rule_code"],
                "start_date": day,
                "end_date": day,
            }
            download = client.get(
                BASE + path + "/template", params=params, headers=HEADERS
            ).raise_for_status()
        else:
            path = prefix + "/collection-import/groups"
            item = job["scope"]
            params = {
                **SCOPE,
                **{
                    key: item[key]
                    for key in (
                        "item_code",
                        "item_version",
                        "form_code",
                        "form_version",
                    )
                },
            }
            download = client.get(
                BASE + prefix + "/collection-import/group-template",
                params=params,
                headers=HEADERS,
            ).raise_for_status()
        book = load_workbook(BytesIO(download.content))
        sheet = book["采集填报"]
        keys = [cell.value for cell in sheet[1]]
        for row in sheet.iter_rows(min_row=3):
            fixed = dict(zip(keys, [cell.value for cell in row]))
            for code, cell in zip(keys, row):
                if code == "observed_on":
                    cell.value = fixed["business_date"]
                elif code == "record_ref":
                    cell.value = "SIMULATED-OLD-EXCEL-" + str(row[0].row)
                elif code.startswith("value:"):
                    cell.value = 2.0
        output = BytesIO()
        book.save(output)
        headers = {**HEADERS, "Content-Type": MEDIA_TYPE}
        preview = client.post(
            BASE + path,
            params={**params, "preview": "true"},
            headers=headers,
            content=output.getvalue(),
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["receipts"] == []
        response = client.post(
            BASE + path,
            params={**params, "preview": "false"},
            headers=headers,
            content=output.getvalue(),
        )
        assert response.status_code == 200, response.text
    detail = (
        client.get(
            BASE + "/collection-jobs/" + job["job_id"],
            params={**SCOPE, "collector_ref": "C1"},
            headers=HEADERS,
        )
        .raise_for_status()
        .json()
    )
    assert detail["status"] == "completed" and len(detail["observations"]) == 1
    assert {m["study_id"] for m in detail["members"]} == {first, second}
    assert all(m["status"] == "completed" for m in detail["members"])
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
