# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 17:51
# @Author  : Codex
# @File    : test_crop_varieties.py
"""品种目录归属、失联边界及历史保留的可复跑正反例。"""

from types import SimpleNamespace

import httpx
import pytest

from modarchitect.crop_varieties import check_plan_variety, read_crop_varieties


def reply(monkeypatch, rows, status=200):
    """只模拟MLGrowth HTTP边界，保留实际目录解析与校验。"""
    def get(url, **kwargs):
        """核对准确API和当前作物过滤，不访问真实外部服务。"""
        assert url.endswith("/api/crops/varieties")
        assert kwargs["params"] == {"crop_code": "maize"}
        return httpx.Response(status, json=rows, request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx, "get", get)


def test_variety_catalog_uses_exact_crop_and_retains_available_empty_result(monkeypatch):
    """真实目录空列表是没有品种，不能凭本地开关补造一条。"""
    reply(monkeypatch, [{"variety_no": "TW001", "crop_code": "maize", "variety_name": "Maize", "variety_name_cn": "玉米一号"}])
    result = read_crop_varieties("maize")
    assert result["items"] == [{"variety_no": "TW001", "crop_code": "maize", "name": "玉米一号"}]
    reply(monkeypatch, [])
    assert read_crop_varieties("maize", simulation=True)["items"] == []


@pytest.mark.parametrize("rows", [{"items": []}, [1], [{"variety_no": "TW001", "crop_code": "potato", "variety_name": "错误作物"}], [{"variety_no": "../x", "crop_code": "maize", "variety_name": "错误编号"}], [{"variety_no": "TW001", "crop_code": "maize", "variety_name": "玉米"}] * 2])
def test_invalid_upstream_catalog_never_becomes_real_variety_evidence(monkeypatch, rows):
    """混作物、重复、非法值或错误响应均失去真实目录资格。"""
    reply(monkeypatch, rows)
    assert read_crop_varieties("maize")["status"] == "unavailable"
    simulated = read_crop_varieties("maize", simulation=True)
    assert simulated["evidence_kind"] == "engineering_simulation"
    assert "WOFOST" in simulated["note"]


def test_variety_adoption_checks_new_selection_but_retains_exact_old_selection(monkeypatch):
    """不可将其它作物品种保存，准确旧选择不受上游失联影响。"""
    owner = SimpleNamespace(company=SimpleNamespace(source="business"))
    reply(monkeypatch, [{"variety_no": "TW001", "crop_code": "maize", "variety_name": "玉米"}])
    plan = {"crop_code": "maize", "crop_variety_no": "TW001"}
    check_plan_variety(plan, None, owner)
    with pytest.raises(ValueError, match="does not belong"):
        check_plan_variety({**plan, "crop_variety_no": "wrong"}, None, owner)
    reply(monkeypatch, {}, status=404)
    check_plan_variety(plan, plan, owner)
    assert read_crop_varieties("maize")["items"] == []
