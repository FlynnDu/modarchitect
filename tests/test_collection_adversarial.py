# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 17:38
# @Author  : Codex
# @File    : test_collection_adversarial.py
"""验收整批原子性、业务日、冻结任务及跨作用域采集的对抗场景。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date
from uuid import uuid4

import pytest

from modarchitect.observation_products import collection_products
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.persistence.collection_task_store import CollectionTaskStore
from test_collection_tasks_api import _actual_values, _approved_for_test, _order, _study
from test_collection_tasks_api import maize  # noqa: F401
from test_design_api import AUTH
from test_design_api import live_design_api  # noqa: F401


def pending_task(client, monkeypatch):
    """只模拟字段审核，通过正式入口创建需同时采集 LAI 和生物量的任务。"""
    _approved_for_test(monkeypatch)
    study = _study(client, ["lai"], ["agb_kg_ha"])
    plan = client.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    rule, = plan["rules"]
    task = client.post(study + "/collection-tasks", headers=AUTH, json=_order(rule)).raise_for_status().json()
    return study, study + "/collection-tasks/" + task["task_id"], rule


def assert_no_accepted_data(client, study, task_path):
    """校验失败后没有完成状态、回执、日值或可构建的数据集。"""
    task = client.get(task_path, headers=AUTH).raise_for_status().json()
    assert task["status"] == "pending" and task["submission"] is None
    products = client.get(study + "/collection-data", headers=AUTH).raise_for_status().json()
    assert products["daily"] == [] and products["report_summaries"] == []
    assert client.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True}).status_code == 422


@pytest.mark.parametrize("defect", ["missing", "null", "boolean", "string", "negative", "unit", "no_evidence", "duplicate_ref", "wrong_date"])
def test_invalid_second_record_rolls_back_the_entire_submission(maize, monkeypatch, defect):  # noqa: F811
    """即使首条合法，末条缺项或非法也不允许部分完成；原幂等键补正后正常验收。"""
    study, path, _ = pending_task(maize, monkeypatch)
    first = _actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha"))
    second = deepcopy(first["observations"][0])
    second["record_ref"] = "simulated-second-record"
    first["observations"].append(second)
    if defect == "missing":
        del second["measurements"]["agb_kg_ha"]
    elif defect in {"null", "boolean", "string", "negative"}:
        second["measurements"]["agb_kg_ha"]["value"] = {"null": None, "boolean": True, "string": "840", "negative": -1}[defect]
    elif defect == "unit":
        second["measurements"]["agb_kg_ha"]["unit"] = "g_plant"
    elif defect == "no_evidence":
        second["evidence_refs"] = []
    elif defect == "duplicate_ref":
        second["record_ref"] = first["observations"][0]["record_ref"]
    else:
        second["observed_at"] = "2025-04-01T16:00:00Z"
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    response = maize.post(path + "/submission", headers=headers, json=first)
    assert response.status_code == 422, response.text
    assert_no_accepted_data(maize, study, path)
    corrected = _actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha"))
    accepted = maize.post(path + "/submission", headers=headers, json=corrected)
    assert accepted.status_code == 200 and accepted.json()["accepted_records"] == 1, accepted.text


@pytest.mark.parametrize(("observed_at", "expected"), [
    ("2025-03-31T15:59:59Z", 422), ("2025-03-31T16:00:00Z", 200),
    ("2025-04-01T15:59:59Z", 200), ("2025-04-01T16:00:00Z", 422),
])
def test_collection_business_day_uses_beijing_midnight(maize, monkeypatch, observed_at, expected):  # noqa: F811
    """以北京时间的闭开日窗判定归属，UTC 日期不同仍可属于同一业务日。"""
    study, path, _ = pending_task(maize, monkeypatch)
    body = _actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha"))
    body["observations"][0]["observed_at"] = observed_at
    response = maize.post(path + "/submission", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body)
    assert response.status_code == expected, response.text
    if expected == 422:
        assert_no_accepted_data(maize, study, path)
    else:
        daily = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()["daily"]
        assert len(daily) == 2 and {row["business_date"] for row in daily} == {"2025-04-01"}


def test_conflicting_concurrent_requests_keep_only_one_immutable_receipt(maize, monkeypatch):  # noqa: F811
    """同一幂等键的两个不同有效载荷并发提交，必须一成一拒且可准确重放获胜者。"""
    study, path, _ = pending_task(maize, monkeypatch)
    bodies = [_actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(value, "kg_ha")) for value in (840.0, 900.0)]
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}

    def send(body):
        """共享同一业务任务和键制造实际数据库竞争。"""
        return maize.post(path + "/submission", headers=headers, json=body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(send, bodies))
    assert sorted(response.status_code for response in responses) == [200, 409]
    winner = next(index for index, response in enumerate(responses) if response.status_code == 200)
    receipt = responses[winner].json()
    assert send(bodies[winner]).json() == receipt
    assert send(bodies[1 - winner]).status_code == 409
    daily = maize.get(study + "/collection-data", headers=AUTH).raise_for_status().json()["daily"]
    assert len(daily) == 2
    biomass = next(row for row in daily if row["variable_code"] == "agb_kg_ha")
    assert biomass["value"] == bodies[winner]["observations"][0]["measurements"]["agb_kg_ha"]["value"]
    assert all(row["submission_ids"] == [receipt["submission_id"]] for row in daily)


def test_collection_task_cannot_be_read_or_submitted_through_another_study(maize, monkeypatch):  # noqa: F811
    """同企业同用户的另一实例也不能借用任务，不能只靠租户隔离防止串单。"""
    first_study, first_task, _ = pending_task(maize, monkeypatch)
    second_study = _study(maize, ["lai"], ["agb_kg_ha"])
    maize.post(second_study + "/collection-plan", headers=AUTH).raise_for_status()
    wrong_path = second_study + "/collection-tasks/" + first_task.rsplit("/", 1)[-1]
    assert maize.get(wrong_path, headers=AUTH).status_code == 404
    response = maize.post(wrong_path + "/submission", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                          json=_actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha")))
    assert response.status_code == 404, response.text
    assert_no_accepted_data(maize, first_study, first_task)
    assert maize.get(second_study + "/collection-data", headers=AUTH).json()["daily"] == []


@pytest.mark.parametrize(("condition", "expected"), [("revoked", 403), ("changed_selection_digest", 503)])
def test_task_submission_rechecks_authority_after_issue(maize, live_design_api, monkeypatch, condition, expected):  # noqa: F811
    """发任务时的授权不能永久放行录入；失效或错误确权证据不得生成回执。"""
    study, path, _ = pending_task(maize, monkeypatch)
    _, state = live_design_api
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    if condition == "revoked":
        headers["X-Enterprise-Delegation"] = "revoked"
    else:
        state["bad_query_digest"] = True
    response = maize.post(path + "/submission", headers=headers,
                          json=_actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha")))
    assert response.status_code == expected, response.text
    state["bad_query_digest"] = False
    assert_no_accepted_data(maize, study, path)


def test_field_task_rejects_an_unexpected_sample_reference(maize, monkeypatch):  # noqa: F811
    """地块任务不能被录入请求擅自改成单株任务，额外样本身份应明确拒绝。"""
    study, path, _ = pending_task(maize, monkeypatch)
    body = _actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha"))
    body["sample_ref"] = "invented-plant"
    response = maize.post(path + "/submission", headers={**AUTH, "Idempotency-Key": str(uuid4())}, json=body)
    assert response.status_code == 422, response.text
    assert_no_accepted_data(maize, study, path)


def test_frozen_collection_rules_survive_later_catalog_changes(maize, monkeypatch):  # noqa: F811
    """计划已封存后按原单位、字段和规则验收，目录后续变化不静默改写历史任务。"""
    study, path, _ = pending_task(maize, monkeypatch)
    frozen = maize.get(study + "/collection-plan", headers=AUTH).raise_for_status().json()

    def unavailable(store, keys=None):
        """替代外部目录读取，确保历史计划不再依赖新目录内容。"""
        raise AssertionError("Frozen plan unexpectedly consulted current catalog")

    monkeypatch.setattr(CollectionCatalogStore, "read", unavailable)
    assert maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json() == frozen
    result = maize.post(path + "/submission", headers={**AUTH, "Idempotency-Key": str(uuid4())},
                        json=_actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha")))
    assert result.status_code == 200, result.text
    assert maize.get(path, headers=AUTH).json()["rule"] == frozen["rules"][0]


@pytest.mark.parametrize("pending_use", ["model", "report"])
@pytest.mark.parametrize("rule_format", ["current", "legacy"])
def test_dataset_does_not_silently_drop_an_issued_model_task(maize, monkeypatch, pending_use, rule_format):  # noqa: F811
    """新旧计划都不能排除未验收模型任务，也不能因缺失用途标记阻断仅报告任务。"""
    _approved_for_test(monkeypatch)
    study = _study(maize, ["lai"], ["agb_kg_ha"], revised=True)
    plan = maize.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()
    rules = {rule["use"]: rule for rule in plan["rules"]}
    if rule_format == "legacy":
        read_plan = CollectionTaskStore.plan

        def legacy_plan(store, owner, study_id):
            """模拟旧封存规则省略用途标记，保留其他准确合同及数据库行为。"""
            frozen = deepcopy(read_plan(store, owner, study_id))
            if frozen is not None:
                for rule in frozen["rules"]:
                    rule.pop("use", None)
            return frozen

        monkeypatch.setattr(CollectionTaskStore, "plan", legacy_plan)
    path = study + "/collection-tasks"
    completed = maize.post(path, headers=AUTH, json=_order(rules["model"])).raise_for_status().json()
    target_field = "field-b" if pending_use == "model" else "field-a"
    pending = maize.post(path, headers=AUTH,
                         json=_order(rules[pending_use], field_ref=target_field)).raise_for_status().json()
    body = _actual_values(lai=(2.0, "m2_m2"), agb_kg_ha=(840.0, "kg_ha"))
    maize.post(path + "/" + completed["task_id"] + "/submission", json=body,
               headers={**AUTH, "Idempotency-Key": str(uuid4())}).raise_for_status()
    response = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True})
    if pending_use == "report":
        assert response.status_code == 200, response.text
        frozen = maize.get(study + "/datasets/" + response.json()["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
        assert frozen["collection_report"]["missing_report_indicators"] == ["canopy_cover"]
    else:
        assert response.status_code == 422, response.text
        assert maize.get(path + "/" + pending["task_id"], headers=AUTH).json()["status"] == "pending"
        body["object"]["field_ref"] = target_field
        maize.post(path + "/" + pending["task_id"] + "/submission", json=body,
                   headers={**AUTH, "Idempotency-Key": str(uuid4())}).raise_for_status()
        frozen = maize.post(study + "/datasets", headers=AUTH, json={"use_collection_tasks": True}).raise_for_status().json()
        data = maize.get(study + "/datasets/" + frozen["dataset_snapshot_id"], headers=AUTH).raise_for_status().json()
        assert {row["object"]["field_ref"] for row in data["observations"]["rows"]} == {"field-a", "field-b"}


@pytest.mark.parametrize("kind", ["plant", "quadrat"])
def test_report_only_summaries_retain_each_sample_identity(kind):
    """同点两个样株或样方的报告周汇总仍可区分身份，不进入模型日值。"""
    definition = {"report": {"summaries": [{"variable_code": "sample_mass", "operation": "mean", "period": "week"}]}}
    plan = {"rules": [{"rule_code": "sample-report", "unit_kind": kind, "indicators": [
        {"field_code": "sample_mass", "code": "sample_mass", "unit": "g", "requirement": {"daily_aggregation": "mean"}},
    ]}]}
    accepted = []
    for sample, values in (("sample-a", (100.0, 120.0)), ("sample-b", (200.0, 240.0))):
        for index, value in enumerate(values):
            accepted.append({"rule_code": "sample-report", "business_date": date(2025, 4, 1 + index),
                             "submission_id": "%s-%s" % (sample, index),
                             "scope": {"object": {"field_ref": "field-a", "crop_code": "maize", "season_ref": "season"},
                                       "point_ref": "point-a", "sample_ref": sample, "variety_no": "variety-a"},
                             "records": [{"record_ref": "record-%s-%s" % (sample, index),
                                          "measurements": {"sample_mass": {"value": value, "unit": "g"}}}]})
    products = collection_products(definition, plan, accepted)
    assert products["daily"] == [] and products["missing_report_indicators"] == []
    reports = products["report_summaries"]
    assert len(reports) == 2 and {row.get("unit_kind") for row in reports} == {kind}
    assert {row.get("sample_ref"): row["value"] for row in reports} == {"sample-a": 110.0, "sample-b": 220.0}
    assert all(row["observed_days"] == 2 and len(row["submission_ids"]) == 2 for row in reports)
