# -*- coding: utf-8 -*-
# @Time    : 2026/12/03 18:48
# @Author  : Codex
# @File    : collection_work_domains.py
"""只读生产工种（work_domain）索引、土壤检测操作规程提示及株高展示消歧。"""

from functools import cache
from importlib.resources import files
import json

from .collection_archives import ARCHIVE_VERSIONS, archive_manifest


@cache
def work_domains() -> dict:
    """加载并核验生产工种只读索引，确保 100% 覆盖 v1/v2/v3 全部采集作业类别。"""
    doc = json.loads(
        files("modarchitect.contracts")
        .joinpath("collection-work-domains-v1.json")
        .read_text(encoding="utf-8")
    )
    domain_codes = {row["code"] for row in doc["domains"]}
    assignments = doc["profile_assignments"]
    if len(domain_codes) != len(doc["domains"]):
        raise ValueError("Collection work domain codes must be unique")
    if set(assignments.values()) - domain_codes:
        raise ValueError("Collection work domain assignment references an unknown domain")
    registered_profiles = {
        profile["code"]
        for version in ARCHIVE_VERSIONS
        for profile in (
            *archive_manifest(version)["profiles"],
            *archive_manifest(version)["automatic_profiles"],
        )
    }
    if registered_profiles - set(assignments):
        raise ValueError("Collection work domains do not cover all archive profiles")
    return doc


def work_domain_for_profile(profile_code: str) -> dict:
    """按准确作业类别返回只读生产工种归属，不改变底层 item_code 或 unit_kind。"""
    doc = work_domains()
    domain_code = doc["profile_assignments"].get(profile_code)
    if domain_code is None:
        raise LookupError("Collection work domain was not found for profile: %s" % profile_code)
    return next(row for row in doc["domains"] if row["code"] == domain_code)


def profile_guidance(profile_code: str) -> dict | None:
    """返回该采集作业关联的农学标准与现场分装/操作提示（只读展示）。"""
    return work_domains()["profile_guidance"].get(profile_code)


def indicator_disambiguation(catalog_key: str) -> dict | None:
    """返回易混淆指标（如点位冠层株高与单株株高）的只读展示消歧说明。"""
    return work_domains()["indicator_display_disambiguation"].get(catalog_key)
