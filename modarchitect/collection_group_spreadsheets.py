# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 22:04
# @Author  : Codex
# @File    : collection_group_spreadsheets.py
"""从真实待补采集组自动生成Excel；组间和组内均复用同一原子验收。"""

from datetime import datetime
from io import BytesIO
import json
from uuid import UUID
from typing import Annotated

from pydantic import Field

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .collection_groups import CollectionGroups, CollectionGroupSubmission, collection_group_id, combined_form
from .collection_spreadsheets import _open, _text, parse_observation
from .collection_tasks import BUSINESS_ZONE
from .collection_forms import EntryFormat, LEGACY_ENTRY, RESULT_ENTRY
from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Contract

FIXED = {"event_id": "采集任务（勿改）", "business_date": "采集日期", "item_name": "采集项",
         "point_ref": "采样位置", "collector_ref": "采集人员", "planned_stage": "生长阶段（品种时长推算）"}
RECORD = {"observed_at": "实际采集时刻（请核对）", "evidence_refs": "测量证据引用（必填时不可空）"}
ITEM_KEYS = ("item_code", "item_version", "form_code", "form_version")
DATE_FIXED = {**FIXED, "business_date": "计划开始日期（勿改）", "field_ref": "地块（勿改）",
              "sample_ref": "独立子样（勿改）", "variety_no": "品种编号（勿改）",
              "form_code": "表单编码（勿改）", "form_version": "表单版本（勿改）",
              "item_code": "采集项编码（勿改）", "item_version": "采集项版本（勿改）",
              "window_start": "允许采样开始日（勿改）", "window_end": "允许采样结束日（勿改）"}
DATE_RECORD = {"observed_on": "实际采集日期（必填）"}
DERIVED = "由原始测量自动换算（勿填）"


class CollectionImportItem(Contract):
    """下载选择与上传识别都使用服务端冻结的准确采集项及表单。"""

    item_code: str
    item_version: str
    form_code: str
    form_version: str
    display_name: str


class PendingImportItem(CollectionImportItem):
    """待补组数包含未下达组，可导出数仅统计全部成员已下达的组。"""

    pending_groups: Annotated[int, Field(ge=0)]
    ready_groups: Annotated[int, Field(ge=0)]


class CollectionImportItems(Contract):
    """当前研究截至今天的待补采集项目录。"""

    items: tuple[PendingImportItem, ...]


def item_identity(rule: dict) -> tuple[str, ...]:
    """同名项或表单修订不能代替准确四元组。"""
    return tuple(rule[key] for key in ITEM_KEYS)


def item_view(rule: dict) -> dict:
    """只投影可公开的准确版本和业务名称。"""
    return {key: rule[key] for key in (*ITEM_KEYS, "display_name")}


class WorkbookMember(Contract):
    """不信任客户端隐藏表；结构有界解析后仍逐项回查服务端冻结任务。"""

    event_id: UUID
    event_ids: Annotated[tuple[UUID, ...], Field(min_length=1, max_length=100)]
    fixed: Annotated[tuple[str, ...], Field(min_length=6, max_length=6)]
    form_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class DateWorkbookMember(WorkbookMember):
    """日期版显示更多对象信息，旧六列清单保持原合同。"""

    fixed: Annotated[tuple[str, ...], Field(min_length=15, max_length=15)]


def fixed_values(event: dict, detail: dict, *, date_only: bool = False) -> list[str]:
    """身份与阶段从授权日历回读，模板中的显示内容不授予改写权。"""
    request = event["spec"]["request"]
    stages = (detail.get("planned_growth_stage") or {}).get("stages", ())
    rule = event["spec"]["rule"]
    values = [str(event["event_id"]), event["business_date"].isoformat(), rule["display_name"],
              request.get("point_ref") or "整地块", request.get("collector_ref") or "", "、".join(s["name"] for s in stages)]
    if date_only:
        window = event["spec"].get("collection_window") or {"start_date": values[1], "end_date": values[1]}
        values.extend([request["field_ref"], request.get("sample_ref") or "", request["variety_no"],
                       rule["form_code"], rule["form_version"], rule["item_code"], rule["item_version"],
                       window["start_date"], window["end_date"]])
    return values


def headers(form: dict, entry_format: EntryFormat = RESULT_ENTRY, *, date_only: bool = False) -> tuple[list[str], list[str]]:
    """结果指标优先排成列，原始依赖在其后；非本行字段保持灰色空白。"""
    codes = list(dict.fromkeys([*(i["field_code"] for i in form["indicators"]), *form["fields"]]))
    record = {**RECORD, "evidence_refs": "测量记录引用（选填）"} if entry_format == RESULT_ENTRY else RECORD
    fixed = DATE_FIXED if date_only else FIXED
    record = DATE_RECORD if date_only else record
    return ([*fixed, *record, *("value:" + code for code in codes)], [*fixed.values(), *record.values(), *(
        form["fields"][code]["name"] + (" · " + form["fields"][code]["unit"] if form["fields"][code]["unit"] else "")
        + ("（自动换算）" if code in form["calculations"] else "（黄色单元格必填）") for code in codes)])


class CollectionGroupSpreadsheets:
    """工作簿覆盖截至今天实际已下达的待补人工任务，不让用户推断日期或表单。"""

    def __init__(self, loop):
        """联合录入服务与Excel仅有一种字段及事务验收逻辑。"""
        self.loop = loop
        self.groups = CollectionGroups(loop)

    def _events(self, owner, study_id: UUID, selection: tuple | None = None):
        """分页读取历史人工事件，先按准确项筛选，不构建其他项的联合表单。"""
        study, _ = self.loop.studies.applied(owner, study_id)
        end = min(study["observation_end"], datetime.now(BUSINESS_ZONE).date())
        offset = 0
        while study["observation_start"] <= end:
            rows = self.loop.store.list_events(owner, study_id, study["observation_start"], end, kind="manual", offset=offset, limit=500)
            for event in rows:
                if selection is None or item_identity(event["spec"]["rule"]) == selection:
                    yield event
            if len(rows) < 500:
                break
            offset += len(rows)

    def items(self, owner, study_id: UUID) -> dict:
        """列出待补准确项，不合并不同表单字段，也不因未下达组阻断其他项。"""
        groups, items = {}, {}
        for event in self._events(owner, study_id):
            view = self.loop.event_view(owner, event)
            if view["status"] in {"completed", "not_applicable"}:
                continue
            rule = event["spec"]["rule"]
            identity = item_identity(rule)
            group = collection_group_id(event)
            previous = groups.get(group, (identity, True))
            groups[group] = (identity, previous[1] and bool(event["task_id"]))
            items.setdefault(identity, {**item_view(rule), "pending_groups": 0, "ready_groups": 0})
        for identity, ready in groups.values():
            items[identity]["pending_groups"] += 1
            items[identity]["ready_groups"] += int(ready)
        return {"items": [items[key] for key in sorted(items)]}

    def template(self, owner, study_id: UUID, *, item_code: str | None = None, item_version: str | None = None,
                 form_code: str | None = None, form_version: str | None = None) -> bytes:
        """只导出一项准确表单；单项可自动选，多项明确要求选择后再下载。"""
        selection = (item_code, item_version, form_code, form_version)
        if any(value is not None for value in selection) and not all(selection):
            raise ValueError("Select the complete collection item and form versions")
        if not any(selection):
            choices = self.items(owner, study_id)["items"]
            if len(choices) > 1:
                raise ValueError("Multiple collection items need backfill; select one exact item and form version")
            if not choices:
                raise ValueError("截至今天没有待补的人工采集任务。未来任务不列入历史补录。")
            selection = item_identity(choices[0])
        entries, seen, selected = [], set(), []
        for event in self._events(owner, study_id, selection):
            group = collection_group_id(event)
            if group in seen:
                continue
            seen.add(group)
            detail = self.groups.detail(owner, study_id, event["event_id"])
            if not detail["event_ids"]:
                continue
            if not detail["can_submit"]:
                continue
            _, members = self.groups.members(owner, study_id, event["event_id"])
            selected.extend(row for row in members if row["event_id"] in detail["event_ids"])
            entries.append((event, detail))
            if len(entries) > 500:
                raise ValueError("待补任务超过500次，请先完成部分采集后重新下载。")
        if not entries:
            raise ValueError("该采集项没有已下达的待补人工任务。请刷新采集状态；未来或未下达任务不列入模板。")
        return self.workbook(study_id, entries, combined_form(selected))

    @staticmethod
    def workbook(study_id: UUID, entries: list, form: dict, entry_format: EntryFormat = RESULT_ENTRY, *, date_only: bool = True) -> bytes:
        """生成冻结身份、目标指标、黄色原始字段与可读规则说明。"""
        date_only = date_only and entry_format == RESULT_ENTRY
        keys, labels = headers(form, entry_format, date_only=date_only)
        fixed_fields = DATE_FIXED if date_only else FIXED
        record_fields = DATE_RECORD if date_only else RECORD
        if len(keys) > 120:
            raise ValueError("联合表单超过120列，请通过日历逐项填写。")
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "采集填报"
        sheet.append(keys)
        sheet.append(labels)
        sheet.row_dimensions[1].hidden = True
        sheet.row_dimensions[2].height = 48
        sheet.column_dimensions["A"].hidden = True
        sheet.freeze_panes = "D3" if date_only else "I3"
        manifest = []
        for number, (event, detail) in enumerate(entries, 3):
            own = detail["form"]
            raw = own["fields"].keys() - own["calculations"].keys()
            fixed = fixed_values(event, detail, date_only=date_only)
            values = dict(zip(fixed_fields, fixed))
            if date_only:
                today = datetime.now(BUSINESS_ZONE).date().isoformat()
                values["observed_on"] = today if values["window_start"] <= today <= values["window_end"] else None
            else:
                values["observed_at"] = event["scheduled_at"].astimezone(BUSINESS_ZONE).strftime("%Y-%m-%d %H:%M:%S")
            values.update({"value:" + code: DERIVED for code in own["calculations"]})
            sheet.append([values.get(key) for key in keys])
            manifest.append({"event_id": str(event["event_id"]), "event_ids": [str(value) for value in detail["event_ids"]],
                             "fixed": fixed, "form_sha256": identity_sha256(own)})
            for column, key in enumerate(keys, 1):
                cell = sheet.cell(number, column)
                editable = key in record_fields or key.startswith("value:") and key[6:] in raw
                cell.protection = Protection(locked=not editable)
                cell.fill = PatternFill("solid", fgColor="FFF6D9" if editable else "EDF2EF")
                code = key[6:] if key.startswith("value:") else None
                if code in raw:
                    field = own["fields"][code]
                    cell.comment = Comment("必填；" + field["name"] + "\n" + json.dumps(field["schema"], ensure_ascii=False), "SONO")
                    schema = field["schema"]
                    lower, upper = schema.get("minimum"), schema.get("maximum")
                    if field["unit"] and (lower is not None or upper is not None or "exclusiveMinimum" in schema):
                        exclusive = "exclusiveMinimum" in schema
                        validation = DataValidation(type="whole" if schema["type"] == "integer" else "decimal",
                            operator="between" if lower is not None and upper is not None else "greaterThan" if exclusive else "greaterThanOrEqual" if lower is not None else "lessThanOrEqual",
                            formula1=schema["exclusiveMinimum"] if exclusive else lower if lower is not None else upper,
                            formula2=upper if lower is not None and upper is not None else None, allow_blank=False)
                        validation.showErrorMessage = True
                        validation.errorTitle, validation.error = "超出允许范围", "请按列说明填写；上传后还会验证全部字段和跨字段规则。"
                        sheet.add_data_validation(validation)
                        validation.add(cell)
        for row in sheet:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                if cell.row <= 2:
                    cell.fill = PatternFill("solid", fgColor="237E53")
                    cell.font = Font(name="Microsoft YaHei", color="FFFFFF", bold=True)
                else:
                    cell.font = Font(name="Microsoft YaHei", color="234B38", size=11)
        for index in range(2, len(keys) + 1):
            sheet.column_dimensions[get_column_letter(index)].width = 24
        for row in range(3, sheet.max_row + 1):
            sheet.row_dimensions[row].height = 36
        sheet.auto_filter.ref = "B2:%s%s" % (get_column_letter(len(keys)), sheet.max_row)
        sheet.sheet_view.showGridLines = False
        sheet.protection.sheet = True
        sheet.protection.autoFilter = False
        notes = workbook.create_sheet("填写说明")
        for row in [["SONO · 历史人工采集", "填写与验收规则"],
                    ["范围", "按所选准确采集项已下达的待补任务生成。每行对应一次指定样本采集，同位置下的独立子样不合并。" if date_only else "按本研究截至今天实际待补任务自动生成。同日同采集项同位置只填一行；不会从播种日起补造任务。"],
                    ["填写", "黄色单元格填写真实资料；灰色身份和自动换算列不可修改。完全未填测量的一行保留待补，填写任一指标后该行必须完整。"],
                    ["阶段", "阶段由封存播种日期及品种阶段时长推算，无需填写，不代表实际物候观测。"],
                    ["测量", "直接填写指标最终值，单位按表头。测定及核算由采集人员负责，平台校验必填、范围和任务归属。" if date_only else "直接填写指标最终值，单位按表头；记录引用选填。" if entry_format == RESULT_ENTRY else "自动换算列不接受直接填值；按旧合同填写原始重量、面积与证据。"],
                    ["日期" if date_only else "时刻", "填写真实采样日期，须在允许窗口内且不晚于今天；历史空白日期不得用提交日代填。" if date_only else "预填计划时刻，请改为实际采集时刻（北京时间），必须属于允许采样窗口且不得晚于当前时刻。"],
                    ["提交", "先预检再确认。任一已填行非法整批不入库；相同内容重传复用回执，已验收记录不可覆盖。"]]:
            notes.append(row)
        for code, field in form["fields"].items():
            notes.append([field["name"], (field["unit"] or "文本") + "；" + json.dumps(field["schema"], ensure_ascii=False)])
            if field.get("guidance"):
                notes.append([field["name"] + " · 测量与换算参考", field["guidance"]])
        for rule in form["validation_rules"]:
            if rule.get("rule") == "lte":
                notes.append(["配对检查", form["fields"][rule["left"]]["name"] + "不得大于" + form["fields"][rule["right"]]["name"]])
        notes.column_dimensions["A"].width, notes.column_dimensions["B"].width = 30, 100
        for row in notes:
            for cell in row:
                cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="center")
            notes.row_dimensions[row[0].row].height = 40
        meta = workbook.create_sheet("_合同")
        version = "manual-group-excel-v3" if date_only else "manual-group-excel-v2" if entry_format == RESULT_ENTRY else "manual-group-excel-v1"
        for value in (version, str(study_id), json.dumps(keys), json.dumps(labels), *(json.dumps(item) for item in manifest)):
            meta.append([value])
        meta.sheet_state = "veryHidden"
        output = BytesIO()
        workbook.save(output)
        workbook.close()
        return output.getvalue()

    def upload(self, owner, study_id: UUID, content: bytes, *, preview: bool) -> dict:
        """解析安全工作簿，回查全部组身份、字段及质量后整批一次验收。"""
        self.loop.studies.applied(owner, study_id, for_execution=True)
        workbook = _open(content)
        try:
            meta = [row[0] for row in workbook["_合同"].iter_rows(values_only=True)]
            if (not 5 <= len(meta) <= 504 or not all(isinstance(value, str) for value in meta)
                    or meta[0] not in {"manual-group-excel-v1", "manual-group-excel-v2", "manual-group-excel-v3"} or meta[1] != str(study_id)):
                raise ValueError("Excel research or grouped collection format differs")
            date_only = meta[0] == "manual-group-excel-v3"
            entry_format = LEGACY_ENTRY if meta[0] == "manual-group-excel-v1" else RESULT_ENTRY
            fixed_fields = DATE_FIXED if date_only else FIXED
            keys, labels = [json.loads(value) for value in meta[2:4]]
            member_type = DateWorkbookMember if date_only else WorkbookMember
            manifest = [member_type.model_validate_json(value).model_dump(mode="json") for value in meta[4:]]
            if not isinstance(manifest, list) or not 1 <= len(manifest) <= 500:
                raise ValueError("Excel contains an invalid collection manifest")
            contracts, events, group_ids, identities = {}, [], set(), {}
            for item in manifest:
                event_id = UUID(item["event_id"])
                _, members = self.groups.members(owner, study_id, event_id)
                selected = [row for row in members if str(row["event_id"]) in item["event_ids"]]
                if len(set(item["event_ids"])) != len(item["event_ids"]) or len(selected) != len(item["event_ids"]):
                    raise ValueError("Excel contains repeated or foreign collection members")
                detail = self.groups.detail(owner, study_id, event_id)
                if detail["collection_group_id"] in group_ids:
                    raise ValueError("Excel contains repeated collection groups")
                group_ids.add(detail["collection_group_id"])
                own = combined_form(selected, entry_format)
                event = next(row for row in members if row["event_id"] == event_id)
                if event["business_date"] > datetime.now(BUSINESS_ZONE).date() or fixed_values(event, detail, date_only=date_only) != item["fixed"] or identity_sha256(own) != item["form_sha256"]:
                    raise ValueError("Excel frozen identity, date or form differs")
                if item["event_id"] in contracts:
                    raise ValueError("Excel contains repeated collection groups")
                rule = event["spec"]["rule"]
                identities[item_identity(rule)] = item_view(rule)
                contracts[item["event_id"]] = (item, own, item_identity(rule))
                events.extend(selected)
            if date_only and len(identities) != 1:
                raise ValueError("Date-only Excel must contain one exact collection item and form version")
            if (keys, labels) != headers(combined_form(events, entry_format), entry_format, date_only=date_only):
                raise ValueError("Excel columns or units differ from frozen collection contracts")
            rows = iter(workbook["采集填报"].iter_rows(values_only=True))
            if list(next(rows, ())) != keys or list(next(rows, ())) != labels:
                raise ValueError("Excel headers differ from frozen collection contracts")
            entries, skipped, seen, filled_items = [], 0, set(), set()
            plan = self.loop.manual.plan(owner, study_id)
            for number, values in enumerate(rows, 3):
                row = dict(zip(keys, values))
                try:
                    identity = row["event_id"]
                    item, own, selected_item = contracts[identity]
                    if identity in seen or [_text(row.get(key)) for key in fixed_fields] != item["fixed"]:
                        raise ValueError("Collection identity was edited or repeated")
                    seen.add(identity)
                    raw = {key: field for key, field in own["fields"].items() if key not in own["calculations"]}
                    for key in keys:
                        if key.startswith("value:") and key[6:] not in raw:
                            if row.get(key) != (DERIVED if key[6:] in own["calculations"] else None):
                                raise ValueError("Derived or unrelated collection fields cannot be submitted")
                    if not any(row.get("value:" + code) is not None for code in raw):
                        skipped += 1
                        continue
                    row["record_ref"] = "excel:" + identity
                    observation = parse_observation(row, raw, date_only=date_only)
                    payload = CollectionGroupSubmission.model_validate({"event_ids": item["event_ids"], "observations": [observation], "entry_format": entry_format})
                    key = "excel:" + identity_sha256(payload.model_dump(mode="json", exclude={"entry_format"} if entry_format == LEGACY_ENTRY else set()))
                    _, prepared, _ = self.groups.prepare(owner, study_id, UUID(identity), key, payload)
                    entries.extend(prepared)
                    filled_items.add(selected_item)
                except (KeyError, TypeError, ValueError, LookupError) as exc:
                    raise ValueError("Excel row %s: %s" % (number, exc)) from exc
            if not entries:
                raise ValueError("Excel contains no completed observations")
            receipts = self.loop.manual.store.submit_many(owner, plan, entries, preview=preview)
            return {"preview": preview, "tasks": len(seen) - skipped, "records": len(entries), "blank_rows": skipped,
                    "items": [identities[identity] for identity in sorted(filled_items)],
                    "receipts": [self.loop.manual.submission_view(entry[0], receipt) for entry, receipt in zip(entries, receipts)]}
        finally:
            workbook.close()
