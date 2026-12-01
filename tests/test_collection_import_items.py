# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 22:07
# @Author  : Codex
# @File    : test_collection_import_items.py
"""用冻结事件边界核对按项模板、多规则完整性及不同表单不得混列。"""

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
from uuid import uuid4

from openpyxl import load_workbook
import pytest

from modarchitect.collection_group_spreadsheets import CollectionGroupSpreadsheets, ITEM_KEYS
from modarchitect.collection_tasks import BUSINESS_ZONE


def event(item="manual_a", form="form_a", *, day=date(2025, 4, 1), issued=True, field="height", unit="cm", version="1"):
    """明确模拟的冻结事件；只验证表格编排，不宣称目录或执行资格已批准。"""
    indicator = {"key": "indicator:" + field, "field_code": field, "name": field, "unit": unit,
                 "validation_schema": {"type": "number", "minimum": 0}}
    return {"event_id": uuid4(), "study_id": "study", "task_id": uuid4() if issued else None,
            "kind": "manual", "status": "pending" if issued else "planned", "business_date": day,
            "scheduled_at": datetime.combine(day, datetime.min.time(), timezone.utc),
            "spec": {"rule": {"item_code": item, "item_version": "1", "form_code": form, "form_version": version,
                              "display_name": item, "unit_kind": "point", "indicators": [indicator]},
                     "request": {"field_ref": "field-1", "point_ref": "P01", "sample_ref": None,
                                 "variety_no": "variety-1", "collector_ref": "collector-1"}}}


class FrozenEvents:
    """仅替换持久化读取和外部实施上下文，保留真实归组、字段合并和工作簿代码。"""

    def __init__(self, rows):
        """每个测试独立持有事件，不连接数据库。"""
        self.rows = rows
        self.store = self.studies = self

    def applied(self, owner, study_id):
        """返回覆盖测试事件的研究观察窗口。"""
        return {"observation_start": min(row["business_date"] for row in self.rows),
                "observation_end": max(row["business_date"] for row in self.rows), "context_json": {}}, None

    def list_events(self, owner, study_id, start, end, *, kind, offset, limit):
        """实现真实分页和日期过滤，防止测试掩盖跨页或未来事件混入。"""
        rows = [row for row in self.rows if start <= row["business_date"] <= end]
        return rows[offset:offset + limit]

    def event(self, owner, study_id, event_id):
        """按准确事件身份读取。"""
        return next(row for row in self.rows if row["event_id"] == event_id)

    def event_view(self, owner, row):
        """回读测试边界给出的实际状态，不构建或授权任务。"""
        return row


@pytest.fixture
def service_factory(monkeypatch):
    """排除与工作簿编排无关的品种阶段外部边界。"""
    monkeypatch.setattr("modarchitect.collection_groups.planned_growth_stage", lambda *args: None)

    def create(rows):
        """装配真实联合表格服务。"""
        return CollectionGroupSpreadsheets(FrozenEvents(rows))

    return create


def selection(row):
    """界面只能采用服务端准确四元组。"""
    return {key: row["spec"]["rule"][key] for key in ITEM_KEYS}


def test_item_selection_isolates_conflicting_forms_and_unissued_tasks(service_factory):
    """外项同字段异单位且未下达，仍可下载本项；无选择不能跨表单混列。"""
    first = event()
    second = event("manual_b", "form_b", issued=False, unit="m")
    service = service_factory([first, second])
    items = service.items(None, uuid4())["items"]
    assert [(row["item_code"], row["pending_groups"], row["ready_groups"]) for row in items] == [("manual_a", 1, 1), ("manual_b", 1, 0)]
    with pytest.raises(ValueError, match="Multiple collection items"):
        service.template(None, uuid4())
    with pytest.raises(ValueError, match="complete collection item"):
        service.template(None, uuid4(), item_code="manual_a")
    workbook = load_workbook(BytesIO(service.template(None, uuid4(), **selection(first))))
    assert workbook.sheetnames == ["采集填报", "填写说明", "_合同"]
    keys = [cell.value for cell in workbook["采集填报"][1]]
    assert workbook["采集填报"].max_row == 3
    assert workbook["采集填报"].cell(2, keys.index("value:height") + 1).value == "height · cm（黄色单元格必填）"
    assert workbook["_合同"].cell(1, 1).value == "manual-group-excel-v3"
    workbook.close()


def test_item_template_keeps_all_ready_rule_members_and_skips_unissued_groups(service_factory):
    """同项两规则仍联合一行；另日未下达和未来任务不阻断或伪造日期。"""
    first, other_rule = event(), event(field="cover", unit="fraction")
    not_issued = event(day=date(2025, 4, 2), issued=False)
    future = event(day=datetime.now(BUSINESS_ZONE).date() + timedelta(days=2))
    service = service_factory([first, other_rule, not_issued, future])
    items = service.items(None, uuid4())["items"]
    assert len(items) == 1 and items[0]["pending_groups"] == 2 and items[0]["ready_groups"] == 1
    workbook = load_workbook(BytesIO(service.template(None, uuid4())))
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    assert sheet.max_row == 3
    assert {key for key in keys if key.startswith("value:")} == {"value:height", "value:cover"}
    assert "observed_on" in keys and "observed_at" not in keys and "evidence_refs" not in keys
    assert sheet.cell(3, keys.index("observed_on") + 1).value is None
    manifest = json.loads(workbook["_合同"].cell(5, 1).value)
    assert set(manifest["event_ids"]) == {str(first["event_id"]), str(other_rule["event_id"])}
    assert len(manifest["fixed"]) == 15
    workbook.close()


def test_exact_form_revision_separates_choices_and_today_is_only_a_window_default(service_factory):
    """同一采集项的不同表单修订独立选择，日期仅在允许窗口内默认今天。"""
    today = datetime.now(BUSINESS_ZONE).date()
    first = event(day=today - timedelta(days=1))
    first["spec"]["collection_window"] = {"start_date": first["business_date"].isoformat(), "end_date": today.isoformat()}
    second = deepcopy(first)
    second.update(event_id=uuid4(), task_id=uuid4())
    second["spec"]["rule"]["form_version"] = "2"
    service = service_factory([first, second])
    assert {row["form_version"] for row in service.items(None, uuid4())["items"]} == {"1", "2"}
    workbook = load_workbook(BytesIO(service.template(None, uuid4(), **selection(first))))
    sheet = workbook["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    assert sheet.cell(3, keys.index("form_version") + 1).value == "1"
    assert sheet.cell(3, keys.index("observed_on") + 1).value == today.isoformat()
    workbook.close()
