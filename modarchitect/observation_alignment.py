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
    "excludes_incomplete",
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


def paired_key(indexed, lookup: tuple, code: str, definition: dict, *, target: bool = False, past_index: dict | None = None, anchor_stage: tuple = ()) -> tuple | None:
    """索引为对象/日期/品种/位置/样本/指标；只允许日期向过去移动。"""
    direct = (*lookup, code)
    if direct in indexed:
        return direct
    policy = definition.get("observation_alignment") or {}
    rule = next((row for row in policy.get("past_inputs", ()) if row["variable_code"] == code), None)
    if target or rule is None or not anchor_stage or past_index is None:
        return None
    day = date.fromisoformat(lookup[1])
    days = past_index.get((lookup[0], *lookup[2:], code, anchor_stage), ())
    position = bisect_left(days, lookup[1]) - 1
    if position < 0 or (day - date.fromisoformat(days[position])).days > rule["max_age_days"]:
        return None
    return (lookup[0], days[position], *lookup[2:], code)


def excludes_incomplete(definition: dict) -> bool:
    """只有明确采用缺行排除的版本允许保留完整目标样本。"""
    return (definition.get("observation_alignment") or {}).get("incomplete_rows") == "exclude"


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
