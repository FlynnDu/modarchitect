# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 12:00
# @Author  : Codex
# @File    : test_crop_growth_stages.py
"""验证可配置的作物阶段上游、来源边界及旧阶段协议兼容。"""

from copy import deepcopy

import httpx
import pytest

from modarchitect.crop_growth_stages import read_crop_growth_stages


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
