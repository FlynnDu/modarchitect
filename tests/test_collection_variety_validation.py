# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 18:15
# @Author  : Codex
# @File    : test_collection_variety_validation.py
"""全周期品种校验和历史错误实施的只读兼容、执行阻断。"""
from copy import deepcopy
from uuid import uuid4

import httpx
import pytest

from modarchitect.crop_varieties import read_variety_registration, variety_identity, require_study_variety
from modarchitect.persistence.study_store import StudyStore
from modarchitect.study_calendar import ActivateCollection, expand_calendar
from test_direct_business_application import (
    direct as direct, portal as portal, maize as maize, live_design_api as live_design_api,
    BASE, WRITE, preview_and_bind, open_calendar,
)


@pytest.mark.parametrize("failure,status", [("wrong_crop", 422), ("wrong_number", 422), ("missing", 422), ("unavailable", 503)])
def test_full_cycle_rejects_bad_variety_before_any_write(direct, monkeypatch, failure, status):
    """预览与正式实施均核验身份，不允许全周期绕过或只依靠前端选项。"""
    client, saved, _, body = direct
    _, payload = preview_and_bind(client, saved, body)
    original = httpx.get

    def get(url, **kwargs):
        """模拟上游错误登记或不可用，不改领域校验。"""
        if str(url).endswith("/api/crops/varieties/sim-maize"):
            code = 404 if failure == "missing" else 503 if failure == "unavailable" else 200
            return httpx.Response(code, request=httpx.Request("GET", url), json={
                "variety_no": "wrong" if failure == "wrong_number" else "sim-maize",
                "crop_code": "potato" if failure == "wrong_crop" else "maize"})
        return original(url, **kwargs)

    monkeypatch.setattr(httpx, "get", get)
    for action, content in [("preview", body), ("activate", payload)]:
        response = client.post(BASE + "/plans/" + saved["design_id"] + "/" + action,
                               headers={**WRITE, "Idempotency-Key": str(uuid4())}, json=content)
        assert response.status_code == status, response.text
    assert client.get(BASE).json()["items"] == []


@pytest.mark.parametrize("crop", ["potato", "sugarbeet", "maize", "tomato"])
def test_four_crop_identity_is_frozen_without_duration_or_live_dependency(monkeypatch, crop):
    """全周期不强要阶段时长，准确身份封存后不随上游故障丢失。"""
    monkeypatch.setattr(httpx, "get", lambda url, **kw: httpx.Response(200, json={"variety_no": "sample", "crop_code": crop}, request=httpx.Request("GET", url)))
    registration = read_variety_registration(crop, "sample")
    context = {"business_binding": {"crop_variety_no": "sample"}, "variety_identity": variety_identity(registration)}

    def offline(*args, **kwargs):
        """封存身份执行不得再次请求上游。"""
        raise AssertionError("Frozen identity must remain reproducible")

    monkeypatch.setattr(httpx, "get", offline)
    require_study_variety(context, crop)
    with pytest.raises(ValueError):
        require_study_variety(context, "wrong")


def test_legacy_authorized_scope_does_not_require_new_direct_binding_fields():
    """历史委托范围保留原对象合同；直接实施缺作物仍必须拒绝。"""
    require_study_variety({"business_selection": {}}, None)
    with pytest.raises(ValueError, match="缺少研究作物"):
        require_study_variety({"business_binding": {"crop_variety_no": "sample"}}, None)


def test_empty_calendar_never_becomes_an_active_application():
    """没有任何命中任务时明确拒绝，不能保存空的成功实施。"""
    context = {"objects": [{"object": {"field_ref": "field", "crop_code": "maize", "season_ref": "season"}}]}
    with pytest.raises(ValueError, match="no enabled collection occurrences"):
        expand_calendar({"context_json": context}, [], [], ActivateCollection(bindings=[], auto_train=False))


def test_legacy_wrong_variety_can_be_read_but_never_advanced(direct, monkeypatch):
    """旧实例仅缺核验证据时在线复查，错误品种拒绝后续下达和数据入口。"""
    client, saved, _, body = direct
    _, payload = preview_and_bind(client, saved, body)
    _, prefix, rows = open_calendar(client, saved, payload)
    original_read = StudyStore.read

    def legacy(store, *args):
        """模拟本次修复前存量结构，不修改真实生产或掩盖授权。"""
        result = deepcopy(original_read(store, *args))
        result["context_json"].pop("variety_identity", None)
        return result

    original_get = httpx.get

    def wrong(url, **kwargs):
        """原品种登记的真实作物不符合方案。"""
        if str(url).endswith("/api/crops/varieties/sim-maize"):
            return httpx.Response(200, request=httpx.Request("GET", url), json={"variety_no": "sim-maize", "crop_code": "potato"})
        return original_get(url, **kwargs)

    monkeypatch.setattr(StudyStore, "read", legacy)
    monkeypatch.setattr(httpx, "get", wrong)
    for path in ("/collection-summary", "/training"):
        result = client.get(prefix + path).raise_for_status().json()
        assert result["training"]["status"] == "waiting_binding"
        assert "potato" in result["binding_issue"]["reason"]
    assert client.get(prefix + "/collection-application/requirements").status_code == 200
    assert client.get(prefix + "/collection-tasks/" + rows[0]["task_id"]).status_code == 200
    headers = {"X-Collection-Request": "1"}
    result = client.post(prefix + "/collection-application/advance", headers=headers).raise_for_status().json()
    assert result["training_json"]["status"] == "waiting_binding" and result["run_id"] is None
    response = client.post(prefix + "/collection-application", headers=headers, json=payload["collection"])
    assert response.status_code == 422 and "不一致" in response.json()["detail"]
    response = client.post(prefix + "/collection-import?rule_code=" + rows[0]["rule"]["rule_code"],
                           headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}, content=b"bad")
    assert response.status_code == 422 and "不一致" in response.json()["detail"]
