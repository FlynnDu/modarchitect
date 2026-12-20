# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 12:00
# @Author  : Codex
# @File    : test_crop_growth_stages.py
"""验证可配置的作物阶段上游、来源边界及旧阶段协议兼容。"""

from copy import deepcopy
from datetime import date
import json
from pathlib import Path

import httpx
import pytest

from modarchitect.crop_growth_stages import read_crop_growth_stages
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.crop_varieties import PlanSeason, derive_harvest_date, read_plan_stage_schedules, read_variety_stage_schedule


def test_local_catalog_projection_and_legacy_compatibility(monkeypatch):
    """从部署地址读取第一步同作物，不把品种天数或 DVS 当成可选阶段。"""
    template = {
        "crop_code": "rice",
        "template_version": "2026-11-26.1",
        "template_sha256": "a" * 64,
        "stages": {
            "crop_observation_stages_status": "approved",
            "crop_observation_stages": [
                {
                    "code": "sowing",
                    "name": "播种期",
                    "kind": "reference_phase",
                    "source_ref": "bbch2001",
                },
                {
                    "code": "heading",
                    "name": "抽穗期",
                    "bbch_code": "51",
                    "source_ref": "bbch2001",
                },
            ],
            "crop_observation_stages_note": "阶段实际发生日期需有观测依据。",
            "crop_observation_stage_sources": [
                {
                    "code": "bbch2001",
                    "title": "BBCH 2001",
                    "url": "https://example.org/bbch.pdf",
                    "scope": "阶段定义依据",
                }
            ],
            "model_reference_points": [{"code": "maturity", "value": 2}],
        },
    }
    monkeypatch.setenv("MODARCHITECT_MLGROWTH_URL", "http://127.0.0.1:1122/")

    def upstream(url, **kwargs):
        """只替代 HTTP 传输，明确检查调用地址和作物绑定。"""
        assert url == "http://127.0.0.1:1122/api/crops/rice/variety-template"
        return httpx.Response(200, request=httpx.Request("GET", url), json=template)

    monkeypatch.setattr("modarchitect.crop_growth_stages.httpx.get", upstream)
    result = read_crop_growth_stages("rice").model_dump(mode="json")
    assert result["status"] == "approved"
    assert [item["code"] for item in result["items"]] == ["sowing", "heading"]
    assert result["sources"][0]["code"] == "bbch2001" and "观测" in result["note"]
    legacy = deepcopy(template)
    template["stages"] = {
        "crop_observation_stages_status": "approved",
        "crop_observation_stages": [{"code": "heading", "name": "抽穗期"}],
    }
    result = read_crop_growth_stages("rice").model_dump(mode="json")
    assert "note" not in result and "sources" not in result
    assert result["items"] == [{"code": "heading", "name": "抽穗期", "bbch_code": None}]
    template.update(legacy)
    for mutate in (
        lambda data: data.update(crop_code="maize"),
        lambda data: data["stages"]["crop_observation_stages"][0].update(
            source_ref="missing"
        ),
        lambda data: data["stages"]["crop_observation_stage_sources"][0].update(
            url="javascript:alert(1)"
        ),
        lambda data: data["stages"]["crop_observation_stages"][0].update(
            bbch_code="51"
        ),
    ):
        template.clear()
        template.update(deepcopy(legacy))
        mutate(template)
        assert read_crop_growth_stages("rice").status == "unavailable"


@pytest.mark.parametrize(
    "status,expected", [(404, "pending_evidence"), (503, "unavailable")]
)
def test_upstream_failure_does_not_invent_stages(monkeypatch, status, expected):
    """上游未发布或失败时返回真实就绪状态，不能填默认阶段。"""

    def upstream(url, **kwargs):
        """模拟未发布和暂时不可用的协议响应。"""
        return httpx.Response(status, request=httpx.Request("GET", url))

    monkeypatch.setattr("modarchitect.crop_growth_stages.httpx.get", upstream)
    result = read_crop_growth_stages("rice")
    assert result.status == expected and not result.items


@pytest.mark.parametrize("mutation", [None, "digest", "unreviewed", "not_allowed", "profile", "reference_only", "multiple_cycles"])
def test_current_production_profile_keeps_review_boundaries(monkeypatch, mutation):
    """真实公开模板协议支持已审单周期，并拒绝摘要、用途和逐阶段资格冲突。"""
    template = json.loads((Path(__file__).parent / "fixtures/mlgrowth-potato-template-20261128.json").read_text(encoding="utf-8"))
    if mutation == "unreviewed":
        template["stages"]["crop_observation_stages"][1]["review_status"] = "reference_only"
    elif mutation == "not_allowed":
        template["stages"]["crop_observation_stages"][1]["collection_allowed"] = False
    elif mutation == "profile":
        template["profile_code"] = "other"
    elif mutation == "reference_only":
        template["stages"]["crop_observation_stages_status"] = "reference_only"
    elif mutation == "multiple_cycles":
        template["production_profile"]["cycles"].append(deepcopy(template["production_profile"]["cycles"][0]))
    if mutation:
        template.pop("template_sha256")
        template["template_sha256"] = identity_sha256(template)
    if mutation == "digest":
        template["template_sha256"] = "f" * 64
    monkeypatch.setattr(httpx, "get", lambda url, **kwargs: httpx.Response(200, json=template, request=httpx.Request("GET", url)))
    result = read_crop_growth_stages("potato")
    if mutation:
        assert result.status != "approved" and not result.items
    else:
        assert result.status == "approved" and len(result.items) == 7
        assert "tuber_growth" in result.potato_tuber_formation_codes
        assert any(source.code == "local_reference" and source.url is None for source in result.sources)


def test_reviewed_variety_cycles_use_exact_profile_and_duration_digest(monkeypatch):
    """公开新版模板配合合成品种登记验收参考日历，错用途或时长摘要拒绝。"""
    template = json.loads((Path(__file__).parent / "fixtures/mlgrowth-potato-template-20261128.json").read_text(encoding="utf-8"))
    durations = {"planting": 25, "emergence": 5, "leaf_development": 15, "tuber_initiation": 7,
                 "tuber_growth": 60, "tuber_mass_complete": 13, "skin_set": 5}
    cycles = {"production": durations}
    registration = {"crop_code": "potato", "variety_no": "fixture-potato", "profile_code": "market_tuber",
                    "template_version": template["template_version"], "template_sha256": template["template_sha256"],
                    "reference_cycles": cycles, "reference_cycles_sha256": identity_sha256(cycles),
                    "reference_cycle_totals_days": {"production": 130}}

    def upstream(url, **kwargs):
        """只替换运输，模板版本及用途必须由已登记品种决定。"""
        if url.endswith("/variety-template"):
            assert kwargs["params"] == {"template_version": template["template_version"], "profile_code": registration["profile_code"]}
        return httpx.Response(200, json=template if url.endswith("/variety-template") else registration,
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", upstream)
    result = read_variety_stage_schedule("potato", "fixture-potato", date(2026, 11, 27), template["template_sha256"])
    assert result["stages"][4]["end_date"] == "2027-03-18"
    assert result["stages"][-1]["end_date"] == "2027-04-05"
    one = PlanSeason(crop_code="potato", variety_no="fixture-potato", sowing_date=date(2026, 11, 27))
    two = one.model_copy(update={"sowing_date": date(2026, 11, 28)})
    first, second = read_plan_stage_schedules([one, one, two])["items"]
    assert first["stages"] == result["stages"] and second["stages"][-1]["end_date"] == "2027-04-06"
    assert [first["estimated_harvest_date"], second["estimated_harvest_date"]] == ["2027-04-05", "2027-04-06"]
    assert first["potato_tuber_formation_codes"] and "stage_catalog" not in first
    registration["profile_code"] = "other"
    with pytest.raises(ValueError):
        read_variety_stage_schedule("potato", "fixture-potato", date(2026, 11, 27), template["template_sha256"])
    assert "issue" in read_plan_stage_schedules([one])["items"][0]
    registration["profile_code"] = "market_tuber"
    registration["reference_cycles_sha256"] = "f" * 64
    with pytest.raises(ValueError):
        read_variety_stage_schedule("potato", "fixture-potato", date(2026, 11, 27), template["template_sha256"])


def test_model_runtime_limit_does_not_define_a_reference_harvest():
    """仅提供模型单次运行上限时不得据此排期。"""
    registration = {"crop_code": "potato", "variety_no": "fixture-potato", "max_growth_cycle": 130}
    with pytest.raises(ValueError, match="参考种植周期"):
        derive_harvest_date("potato", "fixture-potato", date(2026, 11, 27), registration)
