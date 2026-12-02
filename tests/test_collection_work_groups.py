# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 17:04
# @Author  : Codex
# @File    : test_collection_work_groups.py
"""从公开目录入口验收实际土壤作业与准确历史分类，不以展示折叠代替归组。"""

from copy import deepcopy
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from modarchitect.api import create_app

PATH = "/api/v1/model-center/collection-items"
SOIL = ["soil_exchangeable_k_0_20cm", "soil_nitrate_n_0_20cm", "soil_olsen_p_0_20cm"]
ROOT = Path(__file__).resolve().parents[1]


def directory_rows():
    """装配随包已封存父目录与当前/历史子目录，替换的仅是目录读取边界。"""
    baseline = json.loads((ROOT / "coding/collection-activity-classification-20261202.json").read_bytes())["baseline_catalog"]["rows"]
    rows = deepcopy(baseline)
    for name in ("collection-activity-archives-v1.json", "collection-activity-archives-v2.json"):
        path = ROOT / "modarchitect/contracts" / name
        if not path.exists():
            continue
        manifest = json.loads(path.read_bytes())
        for item in manifest["items"]:
            for mapping in item["mappings"]:
                parent = next(row for row in baseline if row["item_code"] == item["parent_item_code"]
                              and row["item_version"] == item["parent_item_version"]
                              and row["catalog_key"] == mapping["catalog_key"] and row["unit_kind"] == mapping["unit_kind"])
                child = {**parent, **{key: item[key] for key in ("item_code", "item_version", "display_name", "form_code", "form_version")}}
                if child not in rows:
                    rows.append(child)
    return rows


class CapturedDirectory:
    """公开准确合同夹具不代表生产执行资格，业务验收另用真实PG。"""

    def read(self, keys=None):
        """返回包含当前与历史项的一致目录，验证默认选择不会出现歧义。"""
        return directory_rows()


def test_three_soil_indicators_are_one_default_work_item():
    """三种化验在同一土壤检测中配置，所选字段裁剪不产生多份作业。"""
    with TestClient(create_app()) as client:
        client.app.state.collection_catalog = CapturedDirectory()
        for codes in (SOIL, SOIL[:2], SOIL[:1]):
            result = client.post(PATH + "/resolve", json={"crop_code": "potato", "indicators": [
                {"key": "sampling_indicator:" + code + "@1.0.0"} for code in codes]}).raise_for_status().json()
            assert result["unresolved"] == []
            items = [item for category in result["categories"] for item in category["items"]]
            assert len(items) == 1
            assert items[0]["display_name"] == "马铃薯 · 土壤检测"
            assert {indicator["code"] for indicator in items[0]["indicators"]} == set(codes)


def test_old_soil_item_refs_still_return_three_exact_items():
    """已发布旧版不因当前作业合并而丢失准确项或改写字段。"""
    refs = [{"item_code": "manual_potato_" + code, "item_version": "2026-12-02.1"}
            for code in ("soil_exchangeable_k", "soil_nitrate", "soil_olsen_p")]
    with TestClient(create_app()) as client:
        client.app.state.collection_catalog = CapturedDirectory()
        result = client.post(PATH + "/resolve", json={"crop_code": "potato", "item_refs": refs,
            "indicators": [{"key": "sampling_indicator:" + code + "@1.0.0"} for code in SOIL]}).raise_for_status().json()
        assert result["unresolved"] == []
        assert len(result["categories"][0]["items"]) == 3


@pytest.mark.parametrize("different", [False, True])
def test_regroup_preserves_equal_rules_and_reports_conflicts(different):
    """显式归组沿公共入口复用相同安排，冲突时原方案不会被默选规则覆盖。"""
    rules = [{"item_code": "manual_potato_" + code, "item_version": "2026-12-02.1", "interval_days": 7,
              "assignment": "specified_collector", "collector_ref": "worker-1", "completion_window": {"duration_days": 2}}
             for code in ("soil_exchangeable_k", "soil_nitrate", "soil_olsen_p")]
    if different:
        rules[1]["interval_days"] = 9
    body = {"crop_code": "potato", "indicators": [{"key": "sampling_indicator:" + code + "@1.0.0"} for code in SOIL],
            "previous_rules": rules}
    before = deepcopy(body)
    with TestClient(create_app()) as client:
        client.app.state.collection_catalog = CapturedDirectory()
        result = client.post(PATH + "/regroup", json=body).raise_for_status().json()
        assert body == before
        if different:
            assert result["collection_plan"] is None
            [conflict] = result["conflicts"]
            assert "interval_days" in conflict["fields"]
            assert len(conflict["choices"]) == 3
            body["choices"] = [{"item_code": conflict["item_code"], "item_version": conflict["item_version"], "rule": rules[1]}]
            result = client.post(PATH + "/regroup", json=body).raise_for_status().json()
        assert result["conflicts"] == []
        [rule] = result["collection_plan"]
        assert rule["item_code"] == "manual_potato_soil_testing"
        assert rule["interval_days"] == (9 if different else 7)
        assert rule["collector_ref"] == "worker-1"


def test_unsaved_group_can_split_before_person_or_interval_is_filled():
    """新建首次打开即可选择独立安排，不要求先填写或保存共同规则。"""
    with TestClient(create_app()) as client:
        client.app.state.collection_catalog = CapturedDirectory()
        result = client.post(PATH + "/regroup", json={"crop_code": "potato", "indicators": [
            {"key": "sampling_indicator:" + code + "@1.0.0"} for code in SOIL],
            "previous_rules": [{"item_code": "manual_potato_soil_testing", "item_version": "2026-12-02.2",
                                "assignment": "specified_collector", "collector_ref": None, "interval_days": None}],
            "keep_separate": [{"item_code": "manual_potato_soil_testing", "item_version": "2026-12-02.2"}]}).raise_for_status().json()
        assert result["conflicts"] == []
        assert len(result["collection_plan"]) == 3
        assert all(rule["interval_days"] is None and rule["collector_ref"] is None for rule in result["collection_plan"])


def test_research_dimensions_do_not_change_exact_lai_source_or_duplicate_catalog_entry():
    """LAI可跨研究内容检索，但准确来源与指标身份始终只有一份。"""
    from modarchitect.system_inputs import input_catalog

    entries = [entry for entry in input_catalog()["items"] if entry["key"] == "sampling_indicator:lai@1.1.0"]
    assert len(entries) == 1
    assert set(entries[0]["research_topics"]) == {"canopy", "plant_growth"}
    assert entries[0]["source"]["binding"]["contract_sha256"] == "94f99b1e335308d23ccc5671696ec2a419c5576b7c33bd4281f0b6dff73f33dd"
