# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 10:00
# @Author  : Codex
# @File    : test_shared_sampling_cancel.py
"""以模拟玉米观测验证两项业务契约，数据库、构表、队列均走正式路径。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

from modarchitect.contracts.enterprise.identity import EnterpriseAccessError
from modarchitect.contracts.research.business_context import DirectStudyStart, direct_study_context
from modarchitect.shared_sampling import target_scope
from batch_shared_fixtures import binding

from test_collection_tasks_api import _actual_values, _approved_for_test, _order, _study, maize  # noqa: F401
from test_design_api import AUTH, ROOT, live_design_api  # noqa: F401
from test_research_runtime import INTERNAL, WORKER, profiles_file, calculate_next, ScientificRunner


def test_business_team_seasons():
    """两个真实绑定派生不同季次；只允许精确同季映射，不改原样本。"""
    saved = {"design_id": str(uuid4()), "configuration": {"definition": {"collection_plan": [
        {"item_code": "manual_obs_maize", "item_version": "1.0.0"}]}}}
    payload = binding(saved, {"design_version_id": str(uuid4())})
    owner = SimpleNamespace(company=SimpleNamespace(source=payload["provider_name"], company_id=payload["company_id"]))

    def context(team):
        body = DirectStudyStart.model_validate({**payload, "entity_info_id": team})
        return direct_study_context(owner, body, {"crop_code": "maize"})

    source, target = context(21), context(22)
    original = source["objects"][0]["object"]
    scope = {"object": original, "variety_no": "sim-maize", "point_ref": "P01", "sample_ref": "A"}
    mapped = target_scope(source, target, scope, 21, 22)
    assert mapped["object"] == target["objects"][0]["object"]
    assert scope["object"]["season_ref"] != mapped["object"]["season_ref"]
    assert mapped["sample_ref"] == "A"
    with pytest.raises(EnterpriseAccessError):
        target_scope(source, target, scope, 23, 22)
    for key, value in (("sowing_date", "2025-04-02"), ("harvest_date", "2025-08-02"),
                       ("crop_variety_no", "other"), ("site_id", 102), ("entity_id", 999)):
        changed = deepcopy(target)
        changed["business_binding"][key] = value
        with pytest.raises(ValueError):
            target_scope(source, changed, scope, 21, 22)
    target["business_binding"]["sampling_points"][0]["geometry"]["coordinates"][0] += 0.001
    with pytest.raises(ValueError):
        target_scope(source, target, scope, 21, 22)


def collect(client, kind, target, version):
    """两研究各自提交不同日期的任务；同点子样使用独立回执。"""
    records = []
    for team, days in [(21, [1, 3]), (22, [5, 7, 9])]:
        study = _study(client, ["height_cm"], [target], points=["field-a-point", "field-b-point"],
                       indicator_versions={target: version}, component_revision=2,
                       observation_alignment={"version": "1.0", "purpose": "retrospective",
                                              "incomplete_rows": "exclude", "past_inputs": []}
                       if kind == "quadrat" else None)
        rules = client.post(study + "/collection-plan", headers=AUTH).raise_for_status().json()["rules"]
        for day in days:
            date = f"2025-04-{day:02}"
            for rule in rules:
                for index, sample in enumerate(([None, None] if kind == "point" else [None])
                                               if rule["unit_kind"] == "point" else ["A", "B"]):
                    field = "field-b" if kind == "point" and index else "field-a"
                    location = {"point_ref": field + "-point"}
                    if sample:
                        location["sample_ref"] = sample
                    task = client.post(study + "/collection-tasks", headers=AUTH,
                                       json=_order(rule, field_ref=field, business_date=date, **location)).raise_for_status().json()
                    values = {i["field_code"]: (100 + day if i["code"] == "height_cm" else
                              day / 20 if kind == "point" else day * 5 + int(sample == "B"), i["unit"])
                              for i in rule["indicators"]}
                    fields = list(values)
                    if rule["unit_kind"] == "quadrat":
                        values["sampled_area_m2"] = (1, "m2")
                    body = {**_actual_values(**values), **location}
                    body["object"]["field_ref"] = field
                    record = body["observations"][0]
                    record.update(record_ref=f"R{len(records)}", observed_at=date + "T09:30:00+08:00")
                    response = client.post(study + "/collection-tasks/" + task["task_id"] + "/submission",
                                          headers={**AUTH, "Idempotency-Key": str(uuid4())},
                                          json=body)
                    assert response.status_code == 200, response.text
                    receipt = response.json()
                    records.append(dict(study_id=study.split("/")[-1], task_id=task["task_id"],
                                        submission_id=receipt["submission_id"], record_ref=record["record_ref"],
                                        fields=fields, team_id=team, team_name=f"T{team}", table="manual_obs_maize",
                                        record_id=len(records) + 1, **({"share_id": 7} if team == 21 else {})))
    return study, records


@pytest.mark.parametrize("kind,target,version", [
    ("plant", "ear_height_cm", "1.0.0"), ("point", "canopy_cover", "1.1.0"),
    ("quadrat", "agb_kg_ha", "1.1.0"),
])
def test_shared_sampling(maize, monkeypatch, tmp_path, kind, target, version):  # noqa: F811
    """共享资料与自有资料合并后可训练，撤权不改写历史。"""
    _approved_for_test(monkeypatch)
    monkeypatch.setenv("MODARCHITECT_WORKER_KEY", WORKER["X-Research-Worker-Key"])
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    study, records = collect(maize, kind, target, version)
    grant = dict(share_id=7, source_id=21, target_id=22, status="active", valid_until=None)
    auth = dict(actor_id="216", team_id=22, grants=[grant])
    body = dict(use_collection_tasks=True, sharing={**auth, "records": records})
    path = study + "/datasets"
    other = {**AUTH, "X-Enterprise-Delegation": "other-company"}
    assert maize.post(path, headers=other, json=body).status_code == 404
    for change, status in [({"team_id": 23}, 403), ({"task_id": str(uuid4())}, 404),
                           ({"fields": ["unknown"]}, 422)]:
        bad = deepcopy(body)
        bad["sharing"]["records"][0].update(change)
        assert maize.post(path, headers=AUTH, json=bad).status_code == status
    response = maize.post(path, headers=AUTH, json=body)
    assert response.status_code == 200, response.text
    frozen = response.json()
    assert maize.post(path, headers=AUTH, json=body).json() == frozen
    read = path + "/" + frozen["dataset_snapshot_id"]
    snapshot = maize.get(read, headers=AUTH).raise_for_status().json()
    rows = snapshot["observations"]["rows"]
    assert len(rows) == 10
    assert all(row["sample"]["kind"] == kind for row in rows)
    assert {r["readonly"] for r in snapshot["sharing"]["records"]} == {True, False}
    run = {**frozen, "operation": "train"}
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    assert maize.post(study + "/runs", json=run, headers=headers).status_code == 403
    expired = {**auth, "grants": [{**grant, "valid_until": "2020-01-01T00:00:00Z"}]}
    assert maize.post(path, headers=AUTH, json={**body, "sharing": {**expired, "records": records}}).status_code == 403
    assert maize.post(study + "/runs", json={**run, "share_authorization": expired}, headers=headers).status_code == 403
    assert maize.get(read, headers=AUTH).json() == snapshot
    if kind in {"plant", "quadrat"}:
        plan = maize.get(study + "/collection-plan", headers=AUTH).raise_for_status().json()
        rule = next(rule for rule in plan["rules"] if rule["unit_kind"] == "point")
        pending = _order(rule, field_ref="field-b", point_ref="field-b-point")
        assert maize.post(study + "/collection-tasks", headers=AUTH, json=pending).status_code == 201
        retry = maize.post(path, headers=AUTH, json=body)
        if kind == "plant":
            assert retry.status_code == 422 and "must be accepted" in retry.text
        else:
            assert retry.status_code == 200 and retry.json() == frozen
    run["share_authorization"] = auth
    result = maize.post(study + "/runs", json=run, headers=headers)
    assert result.status_code == 202, result.text
    if kind == "plant":
        check_cancel(maize, study, result.json())
        another = maize.post(study + "/runs", json=run, headers={**AUTH, "Idempotency-Key": str(uuid4())})
        cancel = dict(study_id=study.split("/")[-1], run_id=another.json()["run_id"], actor_id="216", reason="停止排队")
        admin = {**AUTH, "X-Research-Admin": "true", "Idempotency-Key": str(uuid4())}
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = [pool.submit(maize.post, ROOT + "/runs/cancel", headers=admin, json=cancel)
                       for _ in range(2)]
        first, second = [reply.result().raise_for_status().json() for reply in replies]
        assert first == second and first["status"] == "cancelled"
        assert maize.post(INTERNAL + "/dispatch/next", headers=WORKER).json()["job"] is None
    else:
        assert calculate_next(maize, ScientificRunner())[0]["status"] == "succeeded"
        cancel = dict(study_id=study.split("/")[-1], run_id=result.json()["run_id"], actor_id="216", reason="已完成")
        assert maize.post(ROOT + "/runs/cancel", headers={**headers, "X-Research-Admin": "true"},
                          json=cancel).status_code == 409


def check_cancel(client, study, queued):
    """已领取时等待清理，重复请求不覆盖原操作者。"""
    path = ROOT + "/runs/cancel"
    cancel = dict(study_id=study.split("/")[-1], run_id=queued["run_id"], actor_id="216", reason="停止训练")
    headers = {**AUTH, "Idempotency-Key": str(uuid4())}
    assert client.post(path, headers=headers, json=cancel).status_code == 403
    headers["X-Research-Admin"] = "true"
    other = {**headers, "X-Enterprise-Delegation": "other-company"}
    assert client.post(path, headers=other, json=cancel).status_code == 404
    assert client.post(path, headers=headers, json={**cancel, "study_id": str(uuid4())}).status_code == 404
    job = client.post(INTERNAL + "/dispatch/next", headers=WORKER).json()["job"]
    assert job["run_id"] == queued["run_id"]
    claim = client.post(INTERNAL + "/claim", headers=WORKER, json={
        "run_id": job["run_id"], "dispatch_token": job["dispatch_token"]}).raise_for_status().json()
    stopping = client.post(path, headers=headers, json=cancel)
    assert stopping.status_code == 202 and stopping.json()["status"] == "cancelling", stopping.text
    second = {**headers, "Idempotency-Key": str(uuid4())}
    again = {**cancel, "actor_id": "217"}
    assert client.post(path, headers=second, json=again).json()["actor_id"] == "216"
    assert client.post(path, headers=second, json=cancel).status_code == 409
    endpoint = INTERNAL + "/runs/" + queued["run_id"]
    attempt = {"attempt_id": claim["attempt_id"]}
    assert client.post(endpoint + "/heartbeat", headers=WORKER, json=attempt).json()["cancel_requested"]
    completion = {**attempt, "error": "stopped"}
    assert client.post(endpoint + "/complete", headers=WORKER, json=completion).status_code == 409
    complete = client.post(endpoint + "/complete", headers=WORKER, json={**completion, "resources_released": True})
    assert complete.json()["status"] == "cancelled"
    stopped = client.post(path, headers=headers, json=cancel)
    assert stopped.status_code == 200 and stopped.json()["status"] == "cancelled"
    assert client.post(path, headers=second, json=again).json() == stopped.json()
    assert client.post(path, headers=second, json=cancel).status_code == 409
    client.post(endpoint + "/dispatch", headers=WORKER, json={"scheduler_id": "late"}).raise_for_status()
    late = client.post(endpoint + "/complete", headers=WORKER, json={**attempt, "result": {"late": True}})
    assert late.json()["status"] == "cancelled" and late.json()["result_json"] is None
    assert client.post(path, headers=headers, json=cancel).json() == stopped.json()
    assert client.post(path, headers=headers, json={**cancel, "actor_id": "217"}).status_code == 409
    assert client.get(study + "/runs/" + queued["run_id"], headers=AUTH).json()["actor_id"] == "216"
