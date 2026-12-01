# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 17:56
# @Author  : Codex
# @File    : collection_spreadsheets.py
"""将冻结人工任务映射为有界Excel，所有实际入库仍使用采集权威校验。"""
from datetime import date, datetime
from io import BytesIO
import json
import re
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from defusedxml.ElementTree import iterparse
from defusedxml.common import DefusedXmlException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Protection
from openpyxl.utils import column_index_from_string, get_column_letter
from xml.etree.ElementTree import ParseError

from .collection_tasks import BUSINESS_ZONE, CollectionSubmission, _rule, _task_view
from .collection_forms import EntryFormat, LEGACY_ENTRY, RESULT_ENTRY, entry_form
from .contracts.identifiers import identity_sha256

MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FIXED = {"task_id": "任务UUID（勿改）", "business_date": "观测业务日（勿改）", "crop_code": "作物（勿改）",
         "field_ref": "地块（勿改）", "season_ref": "种植季（勿改）", "point_ref": "采样单元（勿改）",
         "sample_ref": "子样（勿改）", "variety_no": "品种编号（勿改）", "collector_ref": "采集人员（勿改）"}
RECORD = {"record_ref": "实际记录编号（必填）", "observed_at": "实际观测时刻（北京时间，必填）", "evidence_refs": "测量证据引用（多项用换行分隔）"}
DATE_RECORD = {"record_ref": "实际记录编号（必填）", "observed_on": "实际采集日期（北京时间，必填）"}


def _fields(rule: dict, entry_format: EntryFormat = RESULT_ENTRY) -> dict:
    """默认只填写任务最终指标；旧工作簿按显式版本采用原始字段。"""
    form = entry_form(rule, entry_format)
    return {key: value for key, value in form["fields"].items() if key not in form["calculations"]}


def _fixed(task: dict) -> list[str]:
    """业务身份只从授权任务读取，空点位不能自动推断或补造。"""
    values = {**task, **task["object"]}
    return [str(values[key]) if values.get(key) is not None else "" for key in FIXED]


def _headers(rule: dict, entry_format: EntryFormat = RESULT_ENTRY, *, date_only: bool = False) -> tuple[list[str], list[str]]:
    """机器字段与中文单位分两行，上传时同时验证，避免移列或改单位。"""
    fields = _fields(rule, entry_format)
    record = {**RECORD, "evidence_refs": "测量记录引用（选填）"} if entry_format == RESULT_ENTRY else RECORD
    if date_only:
        record = DATE_RECORD
    return ([*FIXED, *record, *("value:" + key for key in fields)],
            [*FIXED.values(), *record.values(), *(value["name"] + (" · " + value["unit"] if value["unit"] else "") + "（必填）" for value in fields.values())])


def _metadata(study_id: UUID, rule: dict, entry_format: EntryFormat = RESULT_ENTRY, *, date_only: bool = False) -> list[str]:
    """格式版本和准确规则摘要可核对，但不作为客户端授权凭证。"""
    version = "manual-task-excel-v3" if date_only else "manual-task-excel-v2" if entry_format == RESULT_ENTRY else "manual-task-excel-v1"
    return [version, str(study_id), rule["rule_code"], identity_sha256(rule)]


def template_bytes(study_id: UUID, rule: dict, tasks: list[dict], entry_format: EntryFormat = RESULT_ENTRY, *, date_only: bool | None = None) -> bytes:
    """默认导出日期协议；今天不在任务允许窗口时不代填历史日期。"""
    date_only = entry_format == RESULT_ENTRY if date_only is None else date_only
    if date_only and entry_format != RESULT_ENTRY:
        raise ValueError("Date-only observations require indicator_results_v1")
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "采集填报"
    keys, labels = _headers(rule, entry_format, date_only=date_only)
    sheet.append(keys)
    sheet.append(labels)
    sheet.freeze_panes = "L3" if date_only else "M3"
    today = datetime.now(BUSINESS_ZONE).date().isoformat()
    for task in tasks:
        sheet.append([*_fixed(task), *([None] * (len(keys) - len(FIXED)))])
        if date_only:
            window = task.get("collection_window") or {"start_date": str(task["business_date"]), "end_date": str(task["business_date"])}
            if window["start_date"] <= today <= window["end_date"]:
                sheet.cell(sheet.max_row, keys.index("observed_on") + 1, today)
    for row in sheet:
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # 业务名称即使以等号开头也不能成为公式。
            cell.protection = Protection(locked=cell.row <= 2 or cell.column <= len(FIXED))
            if cell.row <= 2:
                cell.fill = PatternFill("solid", fgColor="207A59")
                cell.font = Font(color="FFFFFF", bold=True)
            elif cell.column > len(FIXED):
                cell.fill = PatternFill("solid", fgColor="FFF8DC")
    for index, key in enumerate(keys, 1):
        sheet.column_dimensions[get_column_letter(index)].width = 39 if key == "task_id" else 26
    sheet.auto_filter.ref = "A2:%s%s" % (get_column_letter(len(keys)), sheet.max_row)
    notes = workbook.create_sheet("填写说明")
    notes.append(["说明", "内容"])
    for row in [
        ["采集项", rule["display_name"]], ["范围", "仅已下达的人工任务；不得补造没有任务、错误对象或未来日期的观测。"],
        ["填写", "黄色列填真实资料；完全空白的测量行保留待补，填写任一测量后该行所有必填项都要齐全。"],
        ["日期", "YYYY-MM-DD，按北京时间解释；必须在任务允许窗口内且不晚于今天。今天不在窗口内时留空，请填写真实采集日期。"] if date_only else
        ["时刻", "YYYY-MM-DD HH:MM:SS，按北京时间解释；必须属于固定业务日且不能在未来。"],
        ["多记录", "同一天同一任务多条真实观测可复制该任务行，每条记录编号必须不同；不可改任务身份。"],
        ["上传", "先预检再确认。任何错误整批不入库，成功回执不可覆盖；相同内容重传复用回执。"],
        ["测量", ("填写已测定/核算的最终指标。平台不复算外部测量过程。" if date_only else "填写已测定/核算的最终指标，记录引用选填。平台不复算外部测量过程。") if entry_format == RESULT_ENTRY else "旧原始协议要求的测量证据须保留可回查引用。"],
        ["训练", "导入成功不代表训练成功，仍须满足配对、完整性、训练/留出数量和可辨识性要求。"],
    ]:
        notes.append(row)
    for code, field in _fields(rule, entry_format).items():
        notes.append([code, field["name"], field["unit"] or "文本", json.dumps(field["schema"], ensure_ascii=False)])
        if field.get("guidance"):
            notes.append([field["name"] + " · 测量与换算参考", field["guidance"]])
    notes.append(["跨字段规则", json.dumps(entry_form(rule, entry_format)["validation_rules"], ensure_ascii=False)])
    for row in notes:
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    notes.column_dimensions["A"].width = 30
    notes.column_dimensions["B"].width = 100
    meta = workbook.create_sheet("_合同")
    for value in _metadata(study_id, rule, entry_format, date_only=date_only):
        meta.append([value])
    meta.sheet_state = "hidden"
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def _open(content: bytes):
    """先限制展开量并拒绝主动内容，再以只读方式解析，不访问外部资源。"""
    if not 0 < len(content) <= 4_000_000:
        raise ValueError("Excel file must be between 1 byte and 4 MB")
    workbook = None
    try:
        with ZipFile(BytesIO(content)) as archive:
            members = archive.infolist()
            if (len(members) > 200 or len({item.filename for item in members}) != len(members)
                    or sum(item.file_size for item in members) > 20_000_000):
                raise ValueError("Excel archive exceeds its expanded byte or member budget")
            for item in members:
                name = item.filename.lower()
                if (item.flag_bits & 1 or name.startswith(("/", "\\")) or ".." in name.split("/")
                        or any(part in name for part in ("vba", "externallinks", "embeddings", "activex"))):
                    raise ValueError("Excel active or external content is not accepted")
                if name.endswith((".xml", ".rels")):
                    count, depth = 0, 0
                    for event, node in iterparse(BytesIO(archive.read(item)), events=("start", "end")):
                        if event == "end":
                            node.clear()
                            depth -= 1
                            continue
                        count, depth = count + 1, depth + 1
                        if count > 200000 or depth > 64:
                            raise ValueError("Excel XML exceeds its element or nesting budget")
                        if node.attrib.get("TargetMode") == "External" or "macroenabled" in node.attrib.get("ContentType", "").lower():
                            raise ValueError("Excel macros and external links are not accepted")
                        if name.startswith("xl/worksheets/"):
                            if node.tag.endswith("}row") and not 1 <= int(node.attrib.get("r", 0)) <= 2002:
                                raise ValueError("Excel exceeds its row budget")
                            if node.tag.endswith("}c"):
                                match = re.fullmatch(r"([A-Z]{1,3})([0-9]{1,4})", node.attrib.get("r", ""))
                                if not match or column_index_from_string(match[1]) > 120 or not 1 <= int(match[2]) <= 2002:
                                    raise ValueError("Excel exceeds its cell coordinate budget")
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        if workbook.sheetnames != ["采集填报", "填写说明", "_合同"]:
            workbook.close()
            raise ValueError("Excel sheets differ from the downloaded template")
        for sheet in workbook:
            sheet.reset_dimensions()
            for number, row in enumerate(sheet.iter_rows(), 1):
                if number > 2002 or len(row) > 120:
                    raise ValueError("Excel exceeds its row or column budget")
                if any(cell.data_type in {"f", "e"} for cell in row):
                    raise ValueError("Excel formulas and error cells are not accepted")
        return workbook
    except (BadZipFile, KeyError, OSError, ParseError, DefusedXmlException) as exc:
        if workbook:
            workbook.close()
        raise ValueError("Invalid or unsafe Excel workbook") from exc
    except ValueError:
        if workbook:
            workbook.close()
        raise


def _text(value) -> str:
    """日期和身份按明确表格约定比较，不将空单元格变成字符串None。"""
    return "" if value is None else str(value)


def parse_observation(row: dict, fields: dict, *, date_only: bool = False) -> dict:
    """v3只解析真实日期，旧单任务和联合表单保留原时刻及证据解释。"""
    if date_only:
        day = row["observed_on"]
        if isinstance(day, datetime):
            if day.tzinfo is not None or any((day.hour, day.minute, day.second, day.microsecond)):
                raise ValueError("Actual collection date must not contain a timestamp")
            day = day.date()  # Excel日期单元格由openpyxl回读为午夜datetime。
        if isinstance(day, str):
            parsed = date.fromisoformat(day)
            if parsed.isoformat() != day:
                raise ValueError("Actual collection date must use YYYY-MM-DD")
            day = parsed
        if type(day) is not date:
            raise ValueError("Actual collection date is required")
        timing = {"observed_on": day.isoformat()}
    else:
        moment = row["observed_at"]
        if isinstance(moment, str):
            moment = datetime.fromisoformat(moment)
        if not isinstance(moment, datetime):
            raise ValueError("Actual observation timestamp is required")
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=BUSINESS_ZONE)
        timing = {"observed_at": moment.isoformat(), "evidence_refs": [value.strip() for value in _text(row["evidence_refs"]).splitlines() if value.strip()]}
    measurements, context = {}, {}
    for code, field in fields.items():
        value = row.get("value:" + code)
        if field["unit"] is not None:
            if type(value) not in (int, float):
                raise ValueError("Numeric field requires a number: %s" % code)
            measurements[code] = {"value": value, "unit": field["unit"]}
        else:
            if isinstance(value, (datetime, date)) and field["schema"].get("format") == "date":
                value = value.date().isoformat() if isinstance(value, datetime) else value.isoformat()
            if not isinstance(value, str):
                raise ValueError("Text field requires a value: %s" % code)
            context[code] = value
    return {"record_ref": row["record_ref"], **timing, "measurements": measurements, "context": context}


def parse_rows(content: bytes, study_id: UUID, rule: dict) -> tuple[dict[UUID, list[tuple[int, dict, list[str]]]], int, EntryFormat]:
    """解析填写行，保留Excel行号；任务归属及科学质量由调用方验证。"""
    workbook = _open(content)
    try:
        meta = [row[0] for row in workbook["_合同"].iter_rows(values_only=True)]
        date_only = bool(meta and meta[0] == "manual-task-excel-v3")
        entry_format = RESULT_ENTRY if meta and meta[0] in {"manual-task-excel-v2", "manual-task-excel-v3"} else LEGACY_ENTRY
        if meta != _metadata(study_id, rule, entry_format, date_only=date_only):
            raise ValueError("Excel study, collection rule or frozen contract differs")
        rows = iter(workbook["采集填报"].iter_rows(values_only=True))
        keys, labels = _headers(rule, entry_format, date_only=date_only)
        if list(next(rows, ())) != keys or list(next(rows, ())) != labels:
            raise ValueError("Excel columns or units differ from the frozen template")
        grouped, skipped = {}, 0
        fields = _fields(rule, entry_format)
        for number, raw in enumerate(rows, 3):
            row = dict(zip(keys, raw))
            if not any(row.get("value:" + field) is not None for field in fields):
                skipped += 1
                continue
            try:
                identity = UUID(_text(row["task_id"]))
                observation = parse_observation(row, fields, date_only=date_only)
                grouped.setdefault(identity, []).append((number, observation, [_text(row[key]) for key in FIXED]))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Excel row %s: %s" % (number, exc)) from exc
        if not grouped or len(grouped) > 500:
            raise ValueError("Excel must contain filled observations for 1 to 500 issued tasks")
        return grouped, skipped, entry_format
    finally:
        workbook.close()


class CollectionSpreadsheets:
    """编排授权任务导出、无写入预检和整批验收，复用原任务服务。"""

    def __init__(self, manual):
        """注入已有采集服务，不建立独立业务存储。"""
        self.manual = manual

    def template(self, owner, study_id: UUID, rule_code: str, start: date, end: date) -> bytes:
        """下载仅覆盖本研究已下达且未完成的历史/当日人工任务。"""
        study, _ = self.manual.studies.applied(owner, study_id)
        if not study["observation_start"] <= start <= end <= min(study["observation_end"], datetime.now(BUSINESS_ZONE).date()):
            raise ValueError("Template dates must be inside the study and no later than today")
        plan = self.manual.plan(owner, study_id)
        rule = _rule(plan, rule_code)
        rows = self.manual.store.pending_tasks(owner, study_id, rule_code, start, end)
        if not rows:
            raise ValueError("No issued pending manual collection tasks match this rule and period")
        return template_bytes(study_id, rule, [_task_view(task, rule, None) for task in rows])

    def upload(self, owner, study_id: UUID, rule_code: str, content: bytes, *, preview: bool) -> dict:
        """预检和提交都重查归属与质量；只有全批通过才写不可变回执。"""
        self.manual.studies.applied(owner, study_id, for_execution=True)
        plan = self.manual.plan(owner, study_id)
        rule = _rule(plan, rule_code)
        grouped, skipped, entry_format = parse_rows(content, study_id, rule)
        entries = []
        for identity, rows in grouped.items():
            try:
                detail = self.manual.detail(owner, study_id, identity)
                if detail["rule"]["rule_code"] != rule_code or any(fixed != _fixed(detail) for _, _, fixed in rows):
                    raise ValueError("Task, date, crop, variety, location, sample or personnel differs from the frozen task")
                body = CollectionSubmission.model_validate({key: detail.get(key) for key in ("object", "point_ref", "sample_ref", "variety_no")} | {
                    "observations": [observation for _, observation, _ in rows], "entry_format": entry_format})
                task, records = self.manual.validate_submission(owner, study_id, identity, body, plan)
                key = "excel:" + identity_sha256([str(identity), records])
                entries.append((task, key, records))
            except (LookupError, ValueError) as exc:
                raise ValueError("Excel rows %s: %s" % (", ".join(str(number) for number, _, _ in rows), exc)) from exc
        receipts = self.manual.store.submit_many(owner, plan, entries, preview=preview)
        return {"preview": preview, "tasks": len(entries), "records": sum(len(rows) for rows in grouped.values()),
                "blank_rows": skipped, "receipts": [self.manual.submission_view(task, receipt) for (task, _, _), receipt in zip(entries, receipts)]}
