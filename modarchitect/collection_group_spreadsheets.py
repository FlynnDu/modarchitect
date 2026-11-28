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
DERIVED = "由原始测量自动换算（勿填）"


class WorkbookMember(Contract):
    """不信任客户端隐藏表；结构有界解析后仍逐项回查服务端冻结任务。"""

    event_id: UUID
    event_ids: Annotated[tuple[UUID, ...], Field(min_length=1, max_length=100)]
    fixed: Annotated[tuple[str, ...], Field(min_length=6, max_length=6)]
    form_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def fixed_values(event: dict, detail: dict) -> list[str]:
    """身份与阶段从授权日历回读，模板中的显示内容不授予改写权。"""
    request = event["spec"]["request"]
    stages = (detail.get("planned_growth_stage") or {}).get("stages", ())
    return [str(event["event_id"]), event["business_date"].isoformat(), event["spec"]["rule"]["display_name"],
            request.get("point_ref") or "整地块", request.get("collector_ref") or "", "、".join(s["name"] for s in stages)]


def headers(form: dict, entry_format: EntryFormat = RESULT_ENTRY) -> tuple[list[str], list[str]]:
    """结果指标优先排成列，原始依赖在其后；非本行字段保持灰色空白。"""
    codes = list(dict.fromkeys([*(i["field_code"] for i in form["indicators"]), *form["fields"]]))
    record = {**RECORD, "evidence_refs": "测量记录引用（选填）"} if entry_format == RESULT_ENTRY else RECORD
    return ([*FIXED, *record, *("value:" + code for code in codes)], [*FIXED.values(), *record.values(), *(
        form["fields"][code]["name"] + (" · " + form["fields"][code]["unit"] if form["fields"][code]["unit"] else "")
        + ("（自动换算）" if code in form["calculations"] else "（黄色单元格必填）") for code in codes)])


class CollectionGroupSpreadsheets:
    """工作簿覆盖截至今天实际已下达的待补人工任务，不让用户推断日期或表单。"""

    def __init__(self, loop):
        """联合录入服务与Excel仅有一种字段及事务验收逻辑。"""
        self.loop = loop
        self.groups = CollectionGroups(loop)

    def template(self, owner, study_id: UUID) -> bytes:
        """自动枚举历史待办并导出，一次业务采集对应一行，不导出未来日期。"""
        study, _ = self.loop.studies.applied(owner, study_id)
        end = min(study["observation_end"], datetime.now(BUSINESS_ZONE).date())
        entries, seen, selected, offset = [], set(), [], 0
        while study["observation_start"] <= end:
            rows = self.loop.store.list_events(owner, study_id, study["observation_start"], end, kind="manual", offset=offset, limit=500)
            for event in rows:
                group = collection_group_id(event)
                if group in seen:
                    continue
                seen.add(group)
                detail = self.groups.detail(owner, study_id, event["event_id"])
                if not detail["event_ids"]:
                    continue
                if not detail["can_submit"]:
                    raise ValueError("历史人工任务尚未下达，请先刷新采集状态并核对品种阶段依据。")
                _, members = self.groups.members(owner, study_id, event["event_id"])
                selected.extend(row for row in members if row["event_id"] in detail["event_ids"])
                entries.append((event, detail))
                if len(entries) > 500:
                    raise ValueError("待补任务超过500次，请先完成部分采集后重新下载。")
            if len(rows) < 500:
                break
            offset += len(rows)
        if not entries:
            raise ValueError("截至今天没有待补的人工采集任务。未来任务不列入历史补录。")
        return self.workbook(study_id, entries, combined_form(selected))

    @staticmethod
    def workbook(study_id: UUID, entries: list, form: dict, entry_format: EntryFormat = RESULT_ENTRY) -> bytes:
        """生成冻结身份、目标指标、黄色原始字段与可读规则说明。"""
        keys, labels = headers(form, entry_format)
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
        sheet.freeze_panes = "I3"
        manifest = []
        for number, (event, detail) in enumerate(entries, 3):
            own = detail["form"]
            raw = own["fields"].keys() - own["calculations"].keys()
            fixed = fixed_values(event, detail)
            values = {**dict(zip(FIXED, fixed)), "observed_at": event["scheduled_at"].astimezone(BUSINESS_ZONE).strftime("%Y-%m-%d %H:%M:%S")}
            values.update({"value:" + code: DERIVED for code in own["calculations"]})
            sheet.append([values.get(key) for key in keys])
            manifest.append({"event_id": str(event["event_id"]), "event_ids": [str(value) for value in detail["event_ids"]],
                             "fixed": fixed, "form_sha256": identity_sha256(own)})
            for column, key in enumerate(keys, 1):
                cell = sheet.cell(number, column)
                editable = key in RECORD or key.removeprefix("value:") in raw
                cell.protection = Protection(locked=not editable)
                cell.fill = PatternFill("solid", fgColor="FFF6D9" if editable else "EDF2EF")
                code = key.removeprefix("value:")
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
                    ["范围", "按本研究截至今天实际待补任务自动生成。同日同采集项同位置只填一行；不会从播种日起补造任务。"],
                    ["填写", "黄色单元格填写真实资料；灰色身份和自动换算列不可修改。完全未填测量的一行保留待补，填写任一指标后该行必须完整。"],
                    ["阶段", "阶段由封存播种日期及品种阶段时长推算，无需填写，不代表实际物候观测。"],
                    ["测量", "直接填写指标最终值，单位按表头。测定及核算由采集人员负责，平台校验必填、范围和任务归属；记录引用选填。" if entry_format == RESULT_ENTRY else "自动换算列不接受直接填值；按旧合同填写原始重量、面积与证据。"],
                    ["时刻", "预填计划时刻，请改为实际采集时刻（北京时间），必须属于该日期且不得晚于当前时刻。"],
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
        version = "manual-group-excel-v2" if entry_format == RESULT_ENTRY else "manual-group-excel-v1"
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
            if not 5 <= len(meta) <= 504 or meta[0] not in {"manual-group-excel-v1", "manual-group-excel-v2"} or meta[1] != str(study_id):
                raise ValueError("Excel research or grouped collection format differs")
            entry_format = RESULT_ENTRY if meta[0] == "manual-group-excel-v2" else LEGACY_ENTRY
            keys, labels = [json.loads(value) for value in meta[2:4]]
            manifest = [WorkbookMember.model_validate_json(value).model_dump(mode="json") for value in meta[4:]]
            if not isinstance(manifest, list) or not 1 <= len(manifest) <= 500:
                raise ValueError("Excel contains an invalid collection manifest")
            contracts, events, group_ids = {}, [], set()
            for item in manifest:
                event_id = UUID(item["event_id"])
                _, members = self.groups.members(owner, study_id, event_id)
                selected = [row for row in members if str(row["event_id"]) in item["event_ids"]]
                detail = self.groups.detail(owner, study_id, event_id)
                if detail["collection_group_id"] in group_ids:
                    raise ValueError("Excel contains repeated collection groups")
                group_ids.add(detail["collection_group_id"])
                own = combined_form(selected, entry_format)
                event = next(row for row in members if row["event_id"] == event_id)
                if event["business_date"] > datetime.now(BUSINESS_ZONE).date() or fixed_values(event, detail) != item["fixed"] or identity_sha256(own) != item["form_sha256"]:
                    raise ValueError("Excel frozen identity, date or form differs")
                if item["event_id"] in contracts:
                    raise ValueError("Excel contains repeated collection groups")
                contracts[item["event_id"]] = (item, own)
                events.extend(selected)
            if (keys, labels) != headers(combined_form(events, entry_format), entry_format):
                raise ValueError("Excel columns or units differ from frozen collection contracts")
            rows = iter(workbook["采集填报"].iter_rows(values_only=True))
            if list(next(rows, ())) != keys or list(next(rows, ())) != labels:
                raise ValueError("Excel headers differ from frozen collection contracts")
            entries, skipped, seen = [], 0, set()
            plan = self.loop.manual.plan(owner, study_id)
            for number, values in enumerate(rows, 3):
                row = dict(zip(keys, values))
                try:
                    identity = row["event_id"]
                    item, own = contracts[identity]
                    if identity in seen or [_text(row.get(key)) for key in FIXED] != item["fixed"]:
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
                    observation = parse_observation(row, raw)
                    payload = CollectionGroupSubmission.model_validate({"event_ids": item["event_ids"], "observations": [observation], "entry_format": entry_format})
                    key = "excel:" + identity_sha256(payload.model_dump(mode="json", exclude={"entry_format"} if entry_format == LEGACY_ENTRY else set()))
                    _, prepared, _ = self.groups.prepare(owner, study_id, UUID(identity), key, payload)
                    entries.extend(prepared)
                except (KeyError, TypeError, ValueError, LookupError) as exc:
                    raise ValueError("Excel row %s: %s" % (number, exc)) from exc
            if not entries:
                raise ValueError("Excel contains no completed observations")
            receipts = self.loop.manual.store.submit_many(owner, plan, entries, preview=preview)
            return {"preview": preview, "tasks": len(seen) - skipped, "records": len(entries), "blank_rows": skipped,
                    "receipts": [self.loop.manual.submission_view(entry[0], receipt) for entry, receipt in zip(entries, receipts)]}
        finally:
            workbook.close()
