# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 18:10
# @Author  : Codex
# @File    : test_collection_spreadsheets.py
"""真实任务Excel往返、整批原子性、授权和不可信文件的正反例。"""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from openpyxl import load_workbook
import pytest

from modarchitect.collection_spreadsheets import MEDIA_TYPE, _open
from test_direct_business_application import (
    direct as direct, portal as portal, maize as maize, live_design_api as live_design_api,
    preview_and_bind, open_calendar, organ_case, submission,
)

HEADERS = {"X-Collection-Request": "1", "Content-Type": MEDIA_TYPE}


def save(book) -> bytes:
    """仅在隔离测试中保存人工填写或故意破坏的工作簿。"""
    output = BytesIO()
    book.save(output)
    return output.getvalue()


@pytest.fixture
def workbook_case(direct):
    """真实API生成已下达任务模板，模拟缺失的田间原始测量。"""
    client, saved, _, body = direct
    _, payload = preview_and_bind(client, saved, body)
    _, prefix, rows = open_calendar(client, saved, payload)
    # 同日不同任务的UUID顺序不代表表单类型；缺一项测试需要至少两项必填数值。
    rule = next(row["rule"]["rule_code"] for row in rows if len(row["rule"]["indicators"]) >= 2)
    path = prefix + "/collection-import"
    response = client.get(path + "/template", params={"rule_code": rule, "start_date": "2025-04-01", "end_date": "2025-04-03"}).raise_for_status()
    assert response.headers["content-type"].startswith(MEDIA_TYPE)
    book = load_workbook(BytesIO(response.content))
    sheet = book["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    for row in sheet.iter_rows(min_row=3):
        task = client.get(prefix + "/collection-tasks/" + row[0].value).raise_for_status().json()
        actual = deepcopy(organ_case("maize")[1]["rows"][0])
        actual.update(object=task["object"], business_date=task["business_date"])
        actual["sample"].update(point_ref=task["point_ref"], sample_ref=task.get("sample_ref") or task["point_ref"], variety_no=task["variety_no"])
        observation = submission(actual, task["rule"])["observations"][0]
        values = {**observation, "observed_on": task["business_date"],
                  **{"value:" + key: value["value"] for key, value in observation["measurements"].items()},
                  **{"value:" + key: value for key, value in observation["context"].items()}}
        for key, cell in zip(keys, row):
            if key in values:
                cell.value = values[key]
    return client, prefix, path, rule, book


def upload(case, *, preview=True):
    """沿实际二进制HTTP协议调用，不绕过授权或表单验证。"""
    client, _, path, rule, book = case
    return client.post(path, params={"rule_code": rule, "preview": str(preview).lower()}, headers=HEADERS, content=save(book))


def assert_pending(case):
    """逐个任务回读，证明确认前或任何失败没有部分入库。"""
    client, prefix, _, rule, _ = case
    rows = client.get(prefix + "/collection-calendar", params={
        "start_date": "2025-04-01", "end_date": "2025-04-03", "limit": 200}).raise_for_status().json()["items"]
    selected = [row for row in rows if row["rule"]["rule_code"] == rule]
    assert len(selected) == 3
    assert all(row["status"] == "pending" for row in selected)


def test_preview_commit_and_replay_are_atomic(workbook_case):
    """三日真实任务预检零写入、确认全写入、重复上传同一回执。"""
    result = upload(workbook_case).raise_for_status().json()
    assert result["tasks"] == 3 and result["records"] == 3 and result["receipts"] == []
    assert_pending(workbook_case)
    first = upload(workbook_case, preview=False).raise_for_status().json()
    second = upload(workbook_case, preview=False).raise_for_status().json()
    assert len(first["receipts"]) == 3 and first == second
    client, _, path, rule, _ = workbook_case
    assert client.get(path + "/template", params={"rule_code": rule, "start_date": "2025-04-01", "end_date": "2025-04-03"}).status_code == 422


@pytest.mark.parametrize("failure", ["missing", "text_number", "negative", "date", "future", "point", "crop", "variety", "collector", "unknown_task", "numeric_task", "blank_task", "header", "contract", "formula", "record", "duplicate"])
def test_bad_excel_rejects_whole_batch(workbook_case, failure):
    """一行错误拒绝所有行，包括身份、数据类型、日期和原始证据。"""
    sheet = workbook_case[-1]["采集填报"]
    keys = [cell.value for cell in sheet[1]]
    cells = dict(zip(keys, sheet[4]))
    measurement = next(key for key in keys if key.startswith("value:") and isinstance(cells[key].value, (int, float)))
    if failure == "missing":
        cells[measurement].value = None
    elif failure == "text_number":
        cells[measurement].value = "12"
    elif failure == "negative":
        cells[measurement].value = -100
    elif failure == "date":
        cells["observed_on"].value = "2025-04-01"
    elif failure == "future":
        cells["observed_on"].value = "2099-04-02"
    elif failure in {"point", "crop", "variety", "collector"}:
        cells[{"point": "point_ref", "crop": "crop_code", "variety": "variety_no", "collector": "collector_ref"}[failure]].value = "wrong"
    elif failure == "unknown_task":
        cells["task_id"].value = str(uuid4())
    elif failure in {"numeric_task", "blank_task"}:
        cells["task_id"].value = 123 if failure == "numeric_task" else None
    elif failure == "header":
        sheet.cell(2, keys.index(measurement) + 1, "wrong unit")
    elif failure == "contract":
        workbook_case[-1]["_合同"].cell(4, 1, "a" * 64)
    elif failure == "formula":
        cells[measurement].value = "=1+1"
    elif failure == "record":
        cells["record_ref"].value = None
    elif failure == "duplicate":
        sheet.append([cell.value for cell in sheet[4]])
    result = upload(workbook_case, preview=False)
    assert result.status_code == 422, result.text
    assert_pending(workbook_case)


def test_blank_measurements_skip_and_conflicting_receipt_rolls_back(workbook_case):
    """空白任务保持待补，旧回执冲突不导致其他任务部分成功。"""
    book = workbook_case[-1]
    sheet = book["采集填报"]
    saved = [cell.value for cell in sheet[4]]
    keys = [cell.value for cell in sheet[1]]
    for key, cell in zip(keys, sheet[4]):
        if key.startswith("value:"):
            cell.value = None
    assert upload(workbook_case).json()["blank_rows"] == 1
    # 先只验收首行，随后整本补录必须因旧首行内容冲突而失败。
    last = [cell.value for cell in sheet[5]]
    for key, cell in zip(keys, sheet[5]):
        if key.startswith("value:"):
            cell.value = None
    assert upload(workbook_case, preview=False).raise_for_status().json()["tasks"] == 1
    for row, values in [(sheet[4], saved), (sheet[5], last)]:
        for cell, value in zip(row, values):
            cell.value = value
    sheet.cell(3, 10, "different-record")
    assert upload(workbook_case, preview=False).status_code == 409
    client, prefix, _, _, _ = workbook_case
    assert all(client.get(prefix + "/collection-tasks/" + sheet.cell(row, 1).value).json()["status"] == "pending" for row in (4, 5))


def test_scope_and_no_matching_tasks_are_rejected(workbook_case):
    """无匹配任务、未来范围、伪造规则、缺页面防伪及跨会话均拒绝。"""
    client, _, path, rule, book = workbook_case
    for changed in ({"rule_code": "unknown"}, {"end_date": "2099-04-03"}, {"start_date": "2025-03-01"}):
        response = client.get(path + "/template", params={"rule_code": rule, "start_date": "2025-04-01", "end_date": "2025-04-03", **changed})
        assert response.status_code in {404, 422}
    assert client.post(path, params={"rule_code": rule}, headers={"Content-Type": MEDIA_TYPE}, content=save(book)).status_code == 403
    client.cookies.clear()
    assert upload(workbook_case, preview=False).status_code == 401


def test_concurrent_confirmation_reuses_exact_receipts(workbook_case):
    """两个页面同时确认同一本文件，只产生一套任务回执。"""
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: upload(workbook_case, preview=False).raise_for_status().json(), range(2)))
    assert results[0] == results[1] and len(results[0]["receipts"]) == 3


@pytest.mark.parametrize("failure", ["invalid", "macro", "external", "entity", "oversized", "coordinate", "xml_depth", "xml_elements"])
def test_untrusted_excel_is_bounded(workbook_case, failure):
    """压缩包、XML主动内容及稀疏超大坐标在解析表格前拒绝。"""
    content = save(workbook_case[-1])
    if failure == "invalid":
        content = b"not an excel"
    elif failure == "oversized":
        content = b"0" * 4_000_001
    else:
        output = BytesIO()
        with ZipFile(BytesIO(content)) as original, ZipFile(output, "w", ZIP_DEFLATED) as archive:
            for item in original.infolist():
                data = original.read(item)
                if failure == "coordinate" and item.filename == "xl/worksheets/sheet1.xml":
                    data = data.replace(b'r="A1"', b'r="XFD1048576"')
                archive.writestr(item.filename, data)
            if failure == "macro":
                archive.writestr("xl/vbaProject.bin", b"macro")
            elif failure == "external":
                archive.writestr("test.rels", b'<Relationships><Relationship TargetMode="External" Target="https://invalid/"/></Relationships>')
            elif failure == "entity":
                archive.writestr("test.xml", b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///private">]><x>&e;</x>')
            elif failure == "xml_depth":
                archive.writestr("test.xml", b"<x>" * 65 + b"</x>" * 65)
            elif failure == "xml_elements":
                archive.writestr("test.xml", b"<x>" + b"<v/>" * 200001 + b"</x>")
        content = output.getvalue()
    with pytest.raises(ValueError):
        _open(content)
