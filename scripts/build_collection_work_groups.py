# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 17:06
# @Author  : Codex
# @File    : build_collection_work_groups.py
"""从准确旧合同与已审生产作业分组合成新版本，旧合同文件不改写。"""

import argparse
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modarchitect.contracts.identifiers import identity_sha256  # noqa: E402

VERSION = "2026-12-02.2"
INPUT = ROOT / "coding/collection-work-groups-20261202.json"
OUTPUT = ROOT / "modarchitect/contracts/collection-activity-archives-v2.json"


def build_groups(review: dict, original: dict) -> dict:
    """逐53旧类与349映射核对覆盖，仅对已审合并组生成新的准确项。"""
    profiles = {row["code"]: row for row in original["profiles"]}
    assigned = [code for group in review["groups"] for code in group["members"]]
    if len(assigned) != len(set(assigned)) or set(assigned) != set(profiles):
        raise ValueError("Work group review must cover each original activity exactly once")
    current_items, current_profiles = [], []
    for group in review["groups"]:
        if group["decision"] == "retain":
            if group["members"] != [group["code"]] or not group["reason"]:
                raise ValueError("Retained work group must preserve its exact profile")
            current_profiles.append(deepcopy(profiles[group["code"]]))
            current_items.extend(deepcopy(row) for row in original["items"] if row["profile_code"] == group["code"])
            continue
        if group["code"] in profiles or not group["reason"]:
            raise ValueError("New work group must have a new immutable profile identity")
        columns = {}
        for code in group["members"]:
            for column in profiles[code]["columns"]:
                if column["code"] in columns and columns[column["code"]] != column:
                    raise ValueError("Work group fields have incompatible physical contracts")
                columns[column["code"]] = deepcopy(column)
        current_profiles.append({"code": group["code"], "name": group["name"], "process": group["process"],
            "sampling_impact": group["sampling_impact"], "storage_table": "research_obs_" + group["code"],
            "columns": [columns[key] for key in sorted(columns)]})
        by_crop = defaultdict(list)
        for item in original["items"]:
            if item["profile_code"] in group["members"]:
                by_crop[item["crop_code"]].append(item)
        for crop, members in sorted(by_crop.items()):
            parent_forms = {(row["parent_item_code"], row["parent_item_version"], row["form_code"], row["form_version"]) for row in members}
            if len(parent_forms) != 1:
                raise ValueError("A work group spans incompatible exact parent forms")
            first = members[0]
            mappings = [deepcopy(mapping) for item in members for mapping in item["mappings"]]
            current_items.append({**{key: first[key] for key in ("crop_code", "parent_item_code", "parent_item_version", "form_code", "form_version")},
                "item_code": "manual_" + crop + "_" + group["code"], "item_version": VERSION,
                "display_name": first["display_name"].split(" · ")[0] + " · " + group["name"],
                "profile_code": group["code"], "mappings": sorted(mappings, key=lambda row: (row["catalog_key"], row["field_code"], row["unit_kind"])),
                "replaces": [{"item_code": item["item_code"], "item_version": item["item_version"]} for item in members]})
    before = sorted((item["crop_code"], identity_sha256(mapping)) for item in original["items"] for mapping in item["mappings"])
    after = sorted((item["crop_code"], identity_sha256(mapping)) for item in current_items for mapping in item["mappings"])
    if before != after:
        raise ValueError("Regrouping changed an exact scientific mapping")
    return {"version": VERSION, "profiles": sorted(current_profiles, key=lambda row: row["code"]),
            "items": sorted(current_items, key=lambda row: row["item_code"]),
            "automatic_items": deepcopy(original["automatic_items"]), "automatic_profiles": deepcopy(original["automatic_profiles"])}


def main():
    """生成准确新合同和逐类审查表，check模式不写文件。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    review = json.loads(INPUT.read_bytes())
    original = json.loads((ROOT / "modarchitect/contracts/collection-activity-archives-v1.json").read_bytes())
    manifest = build_groups(review, original)
    lines = ["# 现有53类采集作业逐项复核", "", "依据：用户确认的生产作业粒度与准确旧合同，方法不同不单独构成拆项理由。", "",
             "| 原作业类别 | 采用工作 | 决定 | 生产安排、样本及过程依据 |", "| --- | --- | --- | --- |"]
    for group in review["groups"]:
        for member in group["members"]:
            lines.append("| %s | %s | %s | %s |" % (member, group["name"], group["decision"], group["reason"]))
    lines.extend(["", "## 各作物实际项数", "", "| 作物 | 原项数 | 当前项数 |", "| --- | --- | --- |"])
    for crop in sorted({item["crop_code"] for item in manifest["items"]}):
        lines.append("| %s | %s | %s |" % (crop, sum(row["crop_code"] == crop for row in original["items"]), sum(row["crop_code"] == crop for row in manifest["items"])))
    outputs = {OUTPUT: json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
               ROOT / "coding/collection-work-groups-review-20261202.md": "\n".join(lines) + "\n"}
    from build_collection_archives import render_dictionary, render_schema

    dictionary = render_dictionary(manifest).replace("collection-activity-schema.sql", "collection-work-groups-schema.sql").replace("Alembic 0033", "Alembic 0033及0034")
    schema = render_schema(manifest)
    outputs[ROOT / "docs/collection-work-groups-dictionary.md"] = dictionary
    outputs[ROOT / "docs/collection-work-groups-schema.sql"] = schema
    for path, value in outputs.items():
        if args.check:
            if path.read_bytes() != value.encode("utf-8"):
                raise ValueError("Generated work group artifact differs: " + path.name)
        else:
            path.write_bytes(value.encode("utf-8"))
    print(json.dumps({"profiles": len(manifest["profiles"]), "items": len(manifest["items"]),
                      "mappings": sum(len(row["mappings"]) for row in manifest["items"]), "checked": args.check}))


if __name__ == "__main__":
    main()
