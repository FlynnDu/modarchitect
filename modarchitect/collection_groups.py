# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 21:58
# @Author  : Codex
# @File    : collection_groups.py
"""把同次业务采集的准确测量成员组成表单，复用原子验收而不合并样本记录。"""

from typing import Annotated
from uuid import UUID

from pydantic import Field

from .collection_schedule import planned_growth_stage
from .collection_forms import EntryFormat, RESULT_ENTRY, entry_form
from .collection_tasks import CollectionSubmission, Observation
from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Contract
from .persistence.design_store import DesignConflict


class CollectionGroupSubmission(Contract):
    """显式提交本次完整待填成员；字段合同与对象一律从服务端冻结任务取得。"""

    event_ids: Annotated[tuple[UUID, ...], Field(min_length=1, max_length=100)]
    observations: Annotated[tuple[Observation, ...], Field(min_length=1, max_length=200)]
    entry_format: EntryFormat = RESULT_ENTRY


def collection_group_id(event: dict) -> str:
    """同表单同次同对象归组；独立子样保留自己的采集组，不复制点位值。"""
    rule, request = event["spec"]["rule"], event["spec"]["request"]
    sample = request.get("sample_ref")
    sample_identity = ([rule["unit_kind"], sample] if sample and (sample != request.get("point_ref") or rule["unit_kind"] == "plant")
                       else ["location", request.get("point_ref")])
    return identity_sha256([str(event.get("study_id")),
        *[rule[key] for key in ("item_code", "item_version", "form_code", "form_version")],
        event["business_date"].isoformat(), event["scheduled_at"].isoformat(),
        *([event["spec"]["collection_window"]] if event["spec"].get("collection_window") else []),
        *[request.get(key) for key in ("field_ref", "point_ref", "variety_no", "collector_ref")],
        sample_identity])


def combined_form(events: list[dict], entry_format: EntryFormat = RESULT_ENTRY) -> dict:
    """只联合准确冻结字段；同名合同或派生式不一致时明确拒绝。"""
    fields, calculations, rules, indicators = {}, {}, [], {}
    for event in events:
        rule = event["spec"]["rule"]
        form = entry_form(rule, entry_format)
        for code, field in form["fields"].items():
            if code in fields and (fields[code] != field or calculations.get(code) != form["calculations"].get(code)):
                raise ValueError("Collection group has conflicting frozen field contracts: %s" % code)
            fields[code] = field
        calculations.update(form["calculations"])
        for validation in form["validation_rules"]:
            if validation not in rules:
                rules.append(validation)
        indicators.update({item["key"]: item for item in rule["indicators"]})
    return {"fields": fields, "calculations": calculations, "validation_rules": rules,
            "indicators": list(indicators.values())}


def sampling_occurrence(event: dict) -> str:
    """限定可切换的同次安排；位置、子样和人员各自仍保持原任务身份。"""
    rule, request = event["spec"]["rule"], event["spec"]["request"]
    return identity_sha256([str(event.get("study_id")),
        *[rule[key] for key in ("item_code", "item_version", "form_code", "form_version")],
        event["business_date"].isoformat(), event["scheduled_at"].isoformat(),
        event["spec"].get("collection_window"), request["field_ref"], event["spec"].get("object")])


class CollectionGroups:
    """业务与页面共用的联合表单查询和事务提交，不另存一份任务完成状态。"""

    def __init__(self, loop):
        """使用已有研究授权、日历和人工任务服务。"""
        self.loop = loop

    def _event_views(self, owner, study_id: UUID, rows: list[dict]) -> list[dict]:
        """优先批量加载原回执，兼容仅实现单条投影的隔离测试桩。"""
        batch = getattr(self.loop, "event_views", None)
        if batch is not None:
            return batch(owner, study_id, rows)
        return [self.loop.event_view(owner, row) for row in rows]

    def _day_manual_events(self, owner, study_id: UUID, business_date) -> list[dict]:
        """分页读完同研究同日的全部人工事件，确保跨页不漏成员或采样点。"""
        rows_all, offset = [], 0
        while True:
            rows = self.loop.store.list_events(owner, study_id, business_date, business_date,
                                               kind="manual", offset=offset, limit=500)
            rows_all.extend(rows)
            if len(rows) < 500:
                break
            offset += len(rows)
        return rows_all

    def members(self, owner, study_id: UUID, event_id: UUID) -> tuple[dict, list[dict]]:
        """从同研究同日的冻结日历确定全组，客户端不能自行扩缩任务范围。"""
        study, _ = self.loop.studies.applied(owner, study_id)
        selected = self.loop.store.event(owner, study_id, event_id)
        if selected["kind"] != "manual":
            raise ValueError("Automatic collection cannot accept manual form submissions")
        group = collection_group_id(selected)
        day_rows = self._day_manual_events(owner, study_id, selected["business_date"])
        return study, [row for row in day_rows if collection_group_id(row) == group]

    def _build_detail(self, study: dict, members: list[dict], views: list[dict], entry_format: EntryFormat) -> dict:
        """从已加载的组成员与实时视图组装表单详情。"""
        pending = [row for row, view in zip(members, views, strict=True) if view["status"] not in {"completed", "not_applicable"}]
        first = members[0]
        return {"collection_group_id": collection_group_id(first), "members": views,
                "event_ids": [row["event_id"] for row in pending], "form": combined_form(pending, entry_format), "entry_format": entry_format,
                "planned_growth_stage": planned_growth_stage(study["context_json"], first["spec"]["rule"], first["business_date"]),
                "can_submit": bool(pending) and all(row["task_id"] and row["status"] != "not_applicable" for row in pending)}

    def detail(self, owner, study_id: UUID, event_id: UUID, entry_format: EntryFormat = RESULT_ENTRY) -> dict:
        """只读联合表单，已验收成员保留回执，仅待填成员提供编辑字段。"""
        study, members = self.members(owner, study_id, event_id)
        views = self._event_views(owner, study_id, members)
        return self._build_detail(study, members, views, entry_format)

    @staticmethod
    def _sampling_options(occurrence_rows: list[dict], occurrence_views: list[dict]) -> list[dict]:
        """按准确采样组去重并聚合完成状态，保留不同采样单元和独立子样。"""
        options = {}
        for row, view in zip(occurrence_rows, occurrence_views, strict=True):
            group = collection_group_id(row)
            if group not in options:
                option = {key: view[key] for key in (
                    "event_id", "collection_group_id", "business_date", "collection_window", "field_ref", "point_ref",
                    "sample_ref", "variety_no", "collector_ref", "business_context", "status", "kind") if key in view}
                option["rule"] = {key: view["rule"][key] for key in (
                    "item_code", "item_version", "form_code", "form_version", "display_name")}
                options[group] = option
            elif view["status"] not in {"completed", "not_applicable"}:
                options[group]["status"] = view["status"]
            elif options[group]["status"] == "not_applicable" and view["status"] == "completed":
                options[group]["status"] = "completed"
        return list(options.values())

    def form_detail(self, owner, study_id: UUID, event_id: UUID, entry_format: EntryFormat = RESULT_ENTRY) -> dict:
        """表单入口额外列出同次安排的采样单元；单次扫描并批量加载状态。"""
        custom_detail = "detail" in self.__dict__ or type(self).detail is not CollectionGroups.detail
        if custom_detail:
            detail = self.detail(owner, study_id, event_id, entry_format)
            selected = self.loop.store.event(owner, study_id, event_id)
            occurrence = sampling_occurrence(selected)
            day_rows = self._day_manual_events(owner, study_id, selected["business_date"])
            occ_rows = [row for row in day_rows if sampling_occurrence(row) == occurrence]
            occ_views = self._event_views(owner, study_id, occ_rows)
            return {**detail, "calendar_group_id": occurrence, "sampling_options": self._sampling_options(occ_rows, occ_views)}
        study, _ = self.loop.studies.applied(owner, study_id)
        selected = self.loop.store.event(owner, study_id, event_id)
        if selected["kind"] != "manual":
            raise ValueError("Automatic collection cannot accept manual form submissions")
        group = collection_group_id(selected)
        occurrence = sampling_occurrence(selected)
        day_rows = self._day_manual_events(owner, study_id, selected["business_date"])
        occ_rows = [row for row in day_rows if sampling_occurrence(row) == occurrence]
        occ_views = self._event_views(owner, study_id, occ_rows)
        member_pairs = [(row, view) for row, view in zip(occ_rows, occ_views, strict=True) if collection_group_id(row) == group]
        members = [row for row, _ in member_pairs]
        member_views = [view for _, view in member_pairs]
        detail = self._build_detail(study, members, member_views, entry_format)
        return {**detail, "calendar_group_id": occurrence, "sampling_options": self._sampling_options(occ_rows, occ_views)}

    def submit(self, owner, study_id: UUID, event_id: UUID, key: str, body: CollectionGroupSubmission) -> dict:
        """全组字段校验后复用既有批次事务，缺项或任一成员冲突均不部分落地。"""
        plan, entries, group = self.prepare(owner, study_id, event_id, key, body)
        receipts = self.loop.manual.store.submit_many(owner, plan, entries)
        return {"collection_group_id": group, "status": "completed",
                "receipts": [self.loop.manual.submission_view(entry[0], receipt) for entry, receipt in zip(entries, receipts, strict=True)]}

    def prepare(self, owner, study_id: UUID, event_id: UUID, key: str, body: CollectionGroupSubmission) -> tuple:
        """页面与Excel共用无写入验证，调用方可把多组放入同一原子事务。"""
        self.loop.studies.applied(owner, study_id, for_execution=True)
        _, members = self.members(owner, study_id, event_id)
        applicable = [row for row in members if row["status"] != "not_applicable"]
        chosen = set(body.event_ids)
        if len(chosen) != len(body.event_ids) or not chosen <= {row["event_id"] for row in applicable}:
            raise ValueError("Collection submission contains repeated or foreign group members")
        if any(not row["task_id"] for row in applicable):
            raise ValueError("Collection group has members that are not issued for execution")
        if any(row["event_id"] not in chosen and self.loop.manual.detail(owner, study_id, row["task_id"])["status"] != "completed"
               for row in applicable):
            raise ValueError("Collection submission must include every pending group member")
        selected = [row for row in members if row["event_id"] in chosen]
        form = combined_form(selected, body.entry_format)
        raw = form["fields"].keys() - form["calculations"].keys()
        numeric = {code for code in raw if form["fields"][code]["unit"] is not None}
        for record in body.observations:
            if set(record.measurements) != numeric or set(record.context) != raw - numeric:
                raise ValueError("Collection group requires all fields in its entry contract; missing or unexpected fields")
        plan = self.loop.manual.plan(owner, study_id)
        entries = []
        for event in selected:
            task = self.loop.manual.detail(owner, study_id, event["task_id"])
            own = combined_form([event], body.entry_format)
            expected = own["fields"].keys() - own["calculations"].keys()
            observations = [record.model_copy(update={
                "measurements": {code: value for code, value in record.measurements.items() if code in expected},
                "context": {code: value for code, value in record.context.items() if code in expected},
            }) for record in body.observations]
            payload = CollectionSubmission(object=task["object"], point_ref=task["point_ref"], sample_ref=task.get("sample_ref"),
                                           variety_no=task["variety_no"], observations=tuple(observations), entry_format=body.entry_format)
            stored, records = self.loop.manual.validate_submission(owner, study_id, task["task_id"], payload, plan)
            entries.append((stored, key, records))
        if not entries:
            raise DesignConflict("Collection group has no selected members")
        return plan, entries, collection_group_id(members[0])
