# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 17:10
# @Author  : Codex
# @File    : collection_regroup.py
"""显式重新归组时保留相同规则，冲突要求选择，所有调用方共用同一决定。"""

from typing import Annotated

from pydantic import Field, model_validator

from .collection_catalog import CollectionItemReference, CollectionResolutionRequest, resolve_collection_items
from .collection_archives import archive_item
from .contracts.research.collection_settings import PlannedCollectionItem
from .contracts.identifiers import identity_sha256

PlannedCollectionItem.model_rebuild()


class RegroupChoice(CollectionItemReference):
    """用户为一个新作业明确采用的旧规则或重新填写的合法规则。"""

    rule: PlannedCollectionItem


class CollectionRuleDraft(PlannedCollectionItem):
    """只读归组可接收尚未指定人员的草稿，正式保存仍沿完整安排合同。"""

    @model_validator(mode="after")
    def valid_assignment(self):
        """仅容许未填写人员，其余类型、频率与时刻规则复用正式合同核验。"""
        payload = self.model_dump(mode="json")
        if payload["assignment"] == "specified_collector" and payload["collector_ref"] is None:
            payload["assignment"] = "field_manager"
        PlannedCollectionItem.model_validate(payload)
        return self


class CollectionRegroupRequest(CollectionResolutionRequest):
    """复用现有准确指标解析，只允许显式操作携带原规则及冲突选择。"""

    previous_rules: Annotated[tuple[CollectionRuleDraft, ...], Field(max_length=500)]
    choices: Annotated[tuple[RegroupChoice, ...], Field(max_length=500)] = ()
    keep_separate: Annotated[tuple[CollectionItemReference, ...], Field(max_length=500)] = ()


def _settings(rule: dict) -> dict:
    """规范化缺省字段以比较真实安排，旧item身份不参与值比较。"""
    value = CollectionRuleDraft.model_validate(rule).model_dump(mode="json")
    value.pop("item_code")
    value.pop("item_version")
    # 空完成天数与缺省均为当天，比较后仍从原规则复用其准确表达。
    window = value.get("completion_window")
    value["completion_window"] = {"duration_days": (window or {}).get("duration_days") or 1}
    return value


def regroup_collection_items(rows, body: CollectionRegroupRequest) -> dict:
    """真实解析新旧成员交集；不猜测跨项规则，不修改传入原方案。"""
    if body.item_refs is not None:
        raise ValueError("Regrouping must resolve the current directory without item_refs")
    refs = [(row.item_code, row.item_version) for row in body.previous_rules]
    choices = {(row.item_code, row.item_version): row.rule for row in body.choices}
    separate = {(row.item_code, row.item_version) for row in body.keep_separate}
    if len(set(refs)) != len(refs) or len(choices) != len(body.choices) or len(separate) != len(body.keep_separate):
        raise ValueError("Regrouping references or choices are duplicated")
    current = resolve_collection_items(rows, CollectionResolutionRequest(crop_code=body.crop_code, indicators=body.indicators))
    items = [item for category in current.categories for item in category.items]
    if set(choices) - {(item.item_code, item.item_version) for item in items}:
        raise ValueError("Regrouping choice does not belong to a current item")
    if separate - {(item.item_code, item.item_version) for item in items} or separate & set(choices):
        raise ValueError("Independent arrangement does not belong to a distinct current item")
    previous = {}
    for rule in body.previous_rules:
        old = resolve_collection_items(rows, CollectionResolutionRequest(crop_code=body.crop_code, indicators=body.indicators,
            item_refs=(CollectionItemReference(item_code=rule.item_code, item_version=rule.item_version),)))
        previous[rule.item_code, rule.item_version] = {indicator.key for category in old.categories for item in category.items for indicator in item.indicators}
    plan, conflicts = [], []
    for item in items:
        pair = (item.item_code, item.item_version)
        keys = {indicator.key for indicator in item.indicators}
        candidates = [rule.model_dump(mode="json") for rule in body.previous_rules
                      if (archive_item(rule.item_code, rule.item_version) is not None or (rule.item_code, rule.item_version) == pair)
                      and keys & previous[rule.item_code, rule.item_version]]
        if pair in separate:
            source = archive_item(*pair)
            refs = (source or {}).get("replaces", [])
            if not refs:
                raise ValueError("This work item has no supported independent member arrangements")
            old = resolve_collection_items(rows, CollectionResolutionRequest(crop_code=body.crop_code, indicators=body.indicators,
                item_refs=tuple(CollectionItemReference(**ref) for ref in refs)))
            old_items = [entry for category in old.categories for entry in category.items if keys & {indicator.key for indicator in entry.indicators}]
            if {indicator.key for entry in old_items for indicator in entry.indicators} & keys != keys:
                raise ValueError("Independent member arrangements are no longer fully available")
            for entry in old_items:
                existing = next((rule.model_dump(mode="json") for rule in body.previous_rules
                                 if (rule.item_code, rule.item_version) == (entry.item_code, entry.item_version)), None)
                # 首次拆分只保留当前已确认作业的安排，随后用户可逐项调整。
                parent = next((rule.model_dump(mode="json") for rule in body.previous_rules
                               if (rule.item_code, rule.item_version) == pair), None)
                rule = existing or parent or {"enabled": True, "assignment": "specified_collector", "collector_ref": None,
                                             "interval_days": None, "completion_window": {"duration_days": None}}
                plan.append({**rule, "item_code": entry.item_code, "item_version": entry.item_version})
            continue
        distinct = {identity_sha256(_settings(rule)) for rule in candidates}
        chosen = choices.get(pair)
        if chosen is not None:
            selected = chosen.model_dump(mode="json")
            if selected["enabled"] and not item.is_automatic:
                chosen.validate_fixed_schedule()
        elif len(distinct) == 1 and candidates:
            selected = candidates[0]
        elif len(distinct) > 1:
            settings = [_settings(rule) for rule in candidates]
            fields = sorted(key for key in set().union(*(value.keys() for value in settings))
                            if len({identity_sha256(value.get(key)) for value in settings}) > 1)
            conflicts.append({"item_code": item.item_code, "item_version": item.item_version,
                "display_name": item.display_name, "fields": fields, "choices": candidates})
            continue
        else:
            # 新成员未安排时沿现有草稿规则等待填写，不制造默认人员/频率。
            selected = {"enabled": True, "assignment": "specified_collector", "collector_ref": None,
                        "interval_days": None, "completion_window": {"duration_days": None}}
            if item.is_automatic:
                selected = {"enabled": True, "assignment": "field_manager", "interval_days": 1, "local_time": "02:00"}
        plan.append({**selected, "item_code": item.item_code, "item_version": item.item_version})
    if separate and not conflicts and not current.unresolved:
        current = resolve_collection_items(rows, CollectionResolutionRequest(crop_code=body.crop_code, indicators=body.indicators,
            item_refs=tuple(CollectionItemReference(item_code=rule["item_code"], item_version=rule["item_version"]) for rule in plan)))
    return {"resolution": current.model_dump(mode="json"), "collection_plan": None if conflicts or current.unresolved else plan,
            "conflicts": conflicts}
