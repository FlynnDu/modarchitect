# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:15
# @Author  : Codex
# @File    : collection_archives.py
"""读取版本化采集作业归档合同，统一准确项查找及当前采用集合。"""

from collections.abc import Iterable, Mapping
from functools import cache
from importlib.resources import files
import json
import re

from .contracts.research.business_context import BusinessContext


ARCHIVE_VERSIONS = ("2026-12-02.1", "2026-12-02.2", "2026-12-03.1")
SINGLE_HARVEST_SAMPLE_PROFILES = frozenset({
    "aboveground_dry_biomass",
    "bulb_fresh",
    "plant_fresh_biomass",
    "tuber_harvest",
    "storage_root_harvest",
    "rhizome_harvest",
    "groundnut_harvest",
    "medicinal_harvest",
})


def requires_unique_sample_per_date(rule: Mapping) -> bool:
    """破坏性或整株/地下器官挖取类采收，在多日安排中禁止复用同一物理样本。"""
    archive = rule.get("archive")
    return isinstance(archive, Mapping) and archive.get("profile_code") in SINGLE_HARVEST_SAMPLE_PROFILES


def sample_identity_mode(rule: Mapping) -> str:
    """对外说明真实样株/样方的编号规则，不根据编号猜测物理身份。"""
    if rule["unit_kind"] not in {"plant", "quadrat"}:
        return "location_only"
    if requires_unique_sample_per_date(rule):
        return "unique_per_date"
    return "stable_across_dates"


class CollectionCatalogRows(list):
    """目录关系及其已登记标记共用一个只读快照，系统标记不进入映射摘要。"""

    def __init__(self, rows, *, archive_installed: bool = False, installed_versions=()):
        """标记不依赖新项是否被撤销或删除，不允许回退父目录。"""
        super().__init__(rows)
        self.archive_installed = archive_installed
        self.installed_versions = frozenset(installed_versions)


@cache
def archive_manifest(version: str = "2026-12-03.1") -> dict:
    """读取随包归档定义；字段和表标识必须是有限、无歧义的受控名称。"""
    if version not in ARCHIVE_VERSIONS:
        raise ValueError("Unknown exact collection archive version")
    filename = "collection-activity-archives-v%s.json" % (ARCHIVE_VERSIONS.index(version) + 1)
    manifest = json.loads(files("modarchitect.contracts").joinpath(filename).read_bytes())
    profiles = manifest["profiles"] + manifest["automatic_profiles"]
    items = manifest["items"] + manifest["automatic_items"]
    if len({row["code"] for row in profiles}) != len(profiles):
        raise ValueError("Collection archive profile codes must be unique")
    if len({row["storage_table"] for row in profiles}) != len(profiles):
        raise ValueError("Collection archive tables must be unique")
    by_code = {row["code"]: row for row in profiles}
    for profile in profiles:
        if (not re.fullmatch(r"research_obs_[a-z][a-z0-9_]{0,48}", profile["storage_table"])
                or len({row["code"] for row in profile["columns"]}) != len(profile["columns"])):
            raise ValueError("Collection archive storage contract is invalid")
        if any(not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", row["code"]) for row in profile["columns"]):
            raise ValueError("Collection archive field code is invalid")
    if len({(row["item_code"], row["item_version"]) for row in items}) != len(items):
        raise ValueError("Collection archive item versions must be unique")
    for item in items:
        profile = by_code.get(item["profile_code"])
        if profile is None or not {row["field_code"] for row in item["mappings"]} <= {row["code"] for row in profile["columns"]}:
            raise ValueError("Collection archive item has unsupported profile fields")
    return manifest


@cache
def _items() -> dict:
    """建立准确项索引，不为未知或旧项猜测归档类别。"""
    result = {}
    for version in ARCHIVE_VERSIONS:
        manifest = archive_manifest(version)
        for row in manifest["items"] + manifest["automatic_items"]:
            key = (row["item_code"], row["item_version"])
            if key in result and result[key] != row:
                raise ValueError("An exact historical archive item changed")
            result[key] = row
    return result


def archive_item(item_code: str, item_version: str) -> dict | None:
    """返回随包定义的准确归档项；未声明的旧项返回空。"""
    return _items().get((item_code, item_version))


@cache
def archive_profile(code: str) -> dict:
    """返回受控的结构化记录类别，拒绝未知类别。"""
    profiles = [row for version in ARCHIVE_VERSIONS for row in
                (archive_manifest(version)["profiles"] + archive_manifest(version)["automatic_profiles"]) if row["code"] == code]
    if any(row != profiles[0] for row in profiles):
        raise ValueError("An exact historical archive profile changed")
    profile = profiles[0] if profiles else None
    if profile is None:
        raise ValueError("Collection archive profile was not found")
    return profile


@cache
def shared_result_table(profile_code: str) -> str:
    """目录、计划和作业共用的正式人工结果表名，仅接受当前注册类型。"""
    if profile_code not in {p["code"] for p in archive_manifest()["profiles"]}:
        raise ValueError("Unknown shared collection profile")
    return "research_shared_" + profile_code


@cache
def current_manual_routes() -> dict[tuple[str, str], str]:
    """以完整采集项身份选表，旧版本即便同名也沿用原归档合同。"""
    return {(i["item_code"], i["item_version"]): shared_result_table(i["profile_code"])
            for i in archive_manifest()["items"]}


def select_archive_rows(rows: Iterable[Mapping], item_refs: Iterable[Mapping] | None = None) -> list[Mapping]:
    """优先准确引用；登记新人工目录后仅新项可默认采用，撤销不回退父项。"""
    registered = getattr(rows, "archive_installed", False)
    installed_versions = getattr(rows, "installed_versions", frozenset())
    rows = list(rows)
    if item_refs is not None:
        expected = {(row["item_code"], row["item_version"]) for row in item_refs}
        return [row for row in rows if (row["item_code"], row["item_version"]) in expected and row["state"] != "retired"]
    refs_by_version = {version: {(row["item_code"], row["item_version"]) for row in archive_manifest(version)["items"]}
                       for version in ARCHIVE_VERSIONS}
    # 正式数据库以登记版本为准；目录读取夹具根据新增准确身份推断，不能由保留项误判新版本。
    present = {(row["item_code"], row["item_version"]) for row in rows}
    installed_version = next((version for version in reversed(ARCHIVE_VERSIONS) if version in installed_versions), None)
    if installed_version is None:
        installed_version = next((version for index, version in reversed(list(enumerate(ARCHIVE_VERSIONS)))
            if present & (refs_by_version[version] - set().union(*(refs_by_version[v] for v in ARCHIVE_VERSIONS[:index])))), None)
    current = refs_by_version[installed_version or ARCHIVE_VERSIONS[0]]
    installed = registered or installed_version is not None
    return [row for row in rows if row["state"] != "retired" and (not installed or row["collection_kind"] != "manual"
            or (row["item_code"], row["item_version"]) in current)]


def require_archive_context(context: Mapping, *, variety_no: str | None = None) -> dict:
    """新实体归档只采用冻结的完整原始业务关联，不从内部哈希反推或补零。"""
    business = context.get("business_context")
    if business is None:
        raise ValueError("Structured collection archives require complete frozen business context")
    business = BusinessContext.model_validate(business).model_dump(mode="json")
    frozen = context.get("crop_variety_no") or (context.get("business_binding") or {}).get("crop_variety_no")
    if variety_no is not None and frozen is not None and variety_no != frozen:
        raise ValueError("Collection archive variety differs from the frozen study")
    variety = frozen if frozen is not None else variety_no
    if not isinstance(variety, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", variety):
        raise ValueError("Structured collection archives require the exact frozen crop variety")
    return {**business, "crop_variety_no": variety}
