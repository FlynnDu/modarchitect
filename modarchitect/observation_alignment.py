# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 12:11
# @Author  : Codex
# @File    : observation_alignment.py
"""计划覆盖与实际构表共用的受限过去值匹配，不改变任何原观测日期。"""

from datetime import date
from bisect import bisect_left

from .contracts.identifiers import identity_sha256
from .contracts.research.observation_alignment import validate_alignment

__all__ = [
    "validate_alignment",
    "stage_identity",
    "build_pairing_index",
    "paired_key",
    "past_input_max_ages",
    "past_input_age",
    "excludes_incomplete",
    "same_day_exclusion",
    "default_alignment_settings",
    "applied_collection_alignment",
    "finalize_evidence",
]


def stage_identity(row: dict) -> tuple:
    """使用同一封存阶段版本；没有阶段依据时不开放跨日复用。"""
    stage = row.get("planned_growth_stage") or {}
    return (stage.get("template_sha256"), tuple(sorted(value["code"] for value in stage.get("stages", ())))) if stage.get("stages") else ()


def build_pairing_index(indexed, stages: dict) -> dict:
    """一次建立对象及阶段内的有序日期索引，避免逐样本扫描全部观测。"""
    groups = {}
    for key in indexed:
        phase = stages.get(key)
        if phase:
            groups.setdefault((key[0], *key[2:], phase), []).append(key[1])
    return {group: sorted(days) for group, days in groups.items()}


def past_input_max_ages(definition: dict) -> dict[str, int]:
    """读取已保存配置，目标始终只按实测当日匹配。"""
    policy = definition.get("observation_alignment") or {}
    targets = set(definition["evaluation"]["target_codes"])
    return {row["variable_code"]: row["max_age_days"] for row in policy.get("past_inputs", ())
            if row["variable_code"] not in targets}


def past_input_age(source: date, target: date, max_age: int, source_stage: tuple, target_stage: tuple) -> int | None:
    """不同日期须严格向过去、有明确日龄且引用同一封存阶段集合。"""
    age = (target - source).days
    return age if 0 < age <= max_age and target_stage and source_stage == target_stage else None


def paired_key(indexed, lookup: tuple, code: str, *, max_age: int, past_index: dict, anchor_stage: tuple) -> tuple | None:
    """同日优先，否则在准确对象、样本、指标与阶段内选最近合法过去日期。"""
    direct = (*lookup, code)
    if direct in indexed:
        return direct
    if not max_age or not anchor_stage:
        return None
    days = past_index.get((lookup[0], *lookup[2:], code, anchor_stage), ())
    position = bisect_left(days, lookup[1]) - 1
    if position < 0:
        return None
    source_day = days[position]
    if past_input_age(date.fromisoformat(source_day), date.fromisoformat(lookup[1]), max_age, anchor_stage, anchor_stage) is None:
        return None
    return (lookup[0], source_day, *lookup[2:], code)


def excludes_incomplete(definition: dict) -> bool:
    """读取当前用于构表的实际缺行策略。"""
    return (definition.get("observation_alignment") or {}).get("incomplete_rows") == "exclude"


def same_day_exclusion(definition: dict) -> dict:
    """临时应用同日缺行规则，原方案、请求摘要与历史快照维持原样。"""
    return {**definition, "observation_alignment": {
        "version": "1.0", "purpose": "retrospective", "incomplete_rows": "exclude", "past_inputs": [],
    }}


def default_alignment_settings(coverage: dict) -> dict:
    """只封存通过预检的服务端默认资格，客户端无法在绑定请求声明。"""
    return {"default_same_day_alignment": True} if coverage.get("incomplete_policy_source") == "default_same_day" else {}


def applied_collection_alignment(definition: dict, settings: dict) -> dict:
    """显式规则优先，未获得默认资格的老实施沿自身冻结状态。"""
    if definition.get("observation_alignment") is None and settings.get("default_same_day_alignment") is True:
        return same_day_exclusion(definition)
    return definition


def finalize_evidence(evidence: dict, table: dict) -> tuple[dict, list[str]]:
    """自动来源缺行筛选之后，区分最终纳入的人工回执与候选配对证据。"""
    keys = set()
    for row in table["rows"]:
        sample = row.get("sample") or {}
        keys.add((identity_sha256(row["object"]), row["business_date"], sample.get("point_ref"), sample.get("sample_ref")))
    included, excluded, refs = [], [], set()
    for value in evidence["values"]:
        obj, day, _, point, sample = value["target_identity"]
        if (obj, day, point, sample) in keys:
            included.append(value)
            refs.update(value["submission_ids"])
        else:
            excluded.append(value)
    return {**evidence, "values": included, "excluded_source_values": excluded}, sorted(refs)
