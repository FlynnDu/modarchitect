# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 17:24
# @Author  : Codex
# @File    : test_scheduler_names.py
"""验收实施命名、执行合同封存和启动未知时不重复提交。"""
from copy import deepcopy
import json
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
import pytest

from modarchitect.runtime.scheduler import DolphinScheduler


def scheduler_fixture(monkeypatch):
    """模拟真实海豚协议，分别保留定义创建和实际启动的副作用。"""
    for key, value in {"PROJECT": "10", "WORKFLOW": "20", "SOURCE_WORKFLOW": "20", "URL": "https://scheduler.invalid/", "TENANT": "test", "TOKEN": "private-test"}.items():
        monkeypatch.setenv("MODARCHITECT_DS_" + key, value)
    task = {"code": 30, "version": 2, "name": "execute", "taskType": "SHELL", "taskParams": {"rawScript": "echo safe"}, "environmentCode": 40, "workerGroup": "default"}
    relation = {"name": "", "preTaskCode": 0, "preTaskVersion": 0, "postTaskCode": 30, "postTaskVersion": 2, "conditionType": "NONE", "conditionParams": {}}
    original = {"workflowDefinition": {"code": 20, "projectCode": 10, "name": "base", "version": 1, "releaseState": "ONLINE", "globalParams": "[]", "locations": "[]", "timeout": 5, "executionType": "PARALLEL"}, "taskDefinitionList": [task], "workflowTaskRelationList": [relation]}
    state = {"definitions": {"20": original}, "starts": [], "creates": [], "codes": 30, "lost_create": False, "lost_start": False}

    def reply(request):
        """创建可丢回执、启动可超时，确保适配器不会靠重投掩盖未知结果。"""
        path = request.url.path
        values = {k: v[0] for k, v in parse_qs(request.content.decode(), keep_blank_values=True).items()}
        if path.endswith("/gen-task-codes"):
            state["codes"] += 1
            result = [state["codes"]]
        elif path.endswith("/workflow-definition") and request.method == "GET":
            rows = [deepcopy(v["workflowDefinition"]) for v in state["definitions"].values() if request.url.params.get("searchVal", "") in v["workflowDefinition"]["name"]]
            result = {"totalList": rows, "total": len(rows)}
        elif path.endswith("/workflow-definition"):
            state["creates"].append(values)
            code = str(100 + len(state["creates"]))
            node = deepcopy(original)
            node["workflowDefinition"].update(code=int(code), name=values["name"], description=values["description"], releaseState="OFFLINE")
            node["taskDefinitionList"] = json.loads(values["taskDefinitionJson"])
            node["workflowTaskRelationList"] = json.loads(values["taskRelationJson"])
            state["definitions"][code] = node
            if state["lost_create"]:
                raise httpx.ReadTimeout("lost create receipt", request=request)
            result = {"code": int(code)}
        elif path.endswith("/release"):
            state["definitions"][path.split("/")[-2]]["workflowDefinition"]["releaseState"] = "ONLINE"
            result = None
        elif "/workflow-definition/" in path:
            result = deepcopy(state["definitions"][path.split("/")[-1]])
        elif path.endswith("/start-workflow-instance"):
            state["starts"].append(values)
            if state["lost_start"]:
                raise httpx.ReadTimeout("lost execution receipt", request=request)
            result = [500 + len(state["starts"])]
        else:
            raise AssertionError(path)
        return httpx.Response(200, json={"code": 0, "data": result})

    scheduler = DolphinScheduler()
    scheduler.client.close()
    scheduler.client = httpx.Client(base_url="https://scheduler.invalid/", transport=httpx.MockTransport(reply))
    scheduler.source_environment_code = "40"
    return scheduler, state


def job(study_id=None, activity="训练"):
    """封存主体提供最小显示上下文，运行UUID和凭据仍独立。"""
    return {"run_id": str(uuid4()), "acquisition_id": str(uuid4()), "dispatch_token": "private-token",
            "workflow_scope": {"study_id": str(study_id or uuid4()), "name": "同名实施", "activity": activity}}


def test_same_name_implementations_have_separate_workflows_and_preserve_base_tasks(monkeypatch):
    """同名不同实施分开、同实施复用，并隔离任务代码且保留执行合同。"""
    scheduler, state = scheduler_fixture(monkeypatch)
    first, second = job(), job()
    try:
        assert scheduler.submit(first) == "501"
        assert scheduler.submit(second) == "502"
        assert scheduler.submit({**first, "run_id": str(uuid4())}) == "503"
        assert len(state["creates"]) == 2
        names = [v["name"] for v in state["creates"]]
        assert names[0] != names[1]
        assert first["workflow_scope"]["study_id"] in names[0] and "同名实施" in names[0] and "训练" in names[0]
        assert state["starts"][0]["workflowDefinitionCode"] == state["starts"][2]["workflowDefinitionCode"]
        assert json.loads(state["starts"][0]["startParams"]) == {"run_id": first["run_id"], "dispatch_token": first["dispatch_token"]}
        assert state["definitions"]["20"]["workflowDefinition"]["name"] == "base"
        base_task = state["definitions"]["20"]["taskDefinitionList"][0]
        copied = [json.loads(row["taskDefinitionJson"])[0] for row in state["creates"]]
        assert len({row["code"] for row in [base_task, *copied]}) == 3
        assert base_task["version"] == 2
        assert all(row["taskParams"] == base_task["taskParams"] and row["version"] == 1 for row in copied)
    finally:
        scheduler.close()


def test_collection_types_and_unbound_history(monkeypatch):
    """同一实施的不同采集来源区分，旧无实施队列仍使用原工作流。"""
    scheduler, state = scheduler_fixture(monkeypatch)
    first = job(activity="天气采集")
    try:
        scheduler.submit_acquisition(first)
        scheduler.submit_acquisition({**first, "workflow_scope": {**first["workflow_scope"], "activity": "土壤采集"}})
        scheduler.submit({"run_id": str(uuid4()), "dispatch_token": "legacy"})
        assert len(state["creates"]) == 2
        assert state["starts"][-1]["workflowDefinitionCode"] == "20"
        assert state["starts"][0]["environmentCode"] == "40"
    finally:
        scheduler.close()


@pytest.mark.parametrize("fault", ["lost_create", "lost_start", "tampered"])
def test_definition_reconciliation_and_no_duplicate_execution(monkeypatch, fault):
    """创建回执丢失只读对账，任务篡改拒绝，启动未知只发送一次。"""
    scheduler, state = scheduler_fixture(monkeypatch)
    first = job()
    try:
        if fault == "tampered":
            scheduler.submit(first)
            state["definitions"]["101"]["taskDefinitionList"][0]["taskParams"]["rawScript"] = "echo wrong"
            with pytest.raises(ValueError):
                scheduler.submit(first)
            assert len(state["starts"]) == 1
        else:
            state[fault] = True
            if fault == "lost_start":
                with pytest.raises(httpx.ReadTimeout):
                    scheduler.submit(first)
            else:
                scheduler.submit(first)
            assert len(state["starts"]) == len(state["creates"]) == 1
    finally:
        scheduler.close()


def test_bounded_safe_display_name_and_full_identity(monkeypatch):
    """控制字符去除、超长中文截断，但完整实施UUID和业务文字保持可识别。"""
    scheduler, state = scheduler_fixture(monkeypatch)
    first = job()
    first["workflow_scope"]["name"] = "\n长名称" * 100
    try:
        scheduler.submit(first)
        name = state["creates"][0]["name"]
        assert len(name) <= 180 and "\n" not in name
        assert first["workflow_scope"]["study_id"] in name
        assert first["dispatch_token"] not in name
        assert len(state["creates"][0]["description"]) <= 255
    finally:
        scheduler.close()


@pytest.mark.parametrize("fault", ["wrong_project", "ambiguous", "wrong_relation", "unsupported_bridge"])
def test_invalid_workflow_is_rejected_before_execution(monkeypatch, fault):
    """跨项目、同名歧义、关系错配及未验收桥接类型不得获得启动资格。"""
    scheduler, state = scheduler_fixture(monkeypatch)
    first = job()
    try:
        if fault in {"wrong_project", "unsupported_bridge"}:
            base = state["definitions"]["20"]
            if fault == "wrong_project":
                base["workflowDefinition"]["projectCode"] = 11
            else:
                base["taskDefinitionList"][0]["taskType"] = "SUB_PROCESS"
        else:
            scheduler.submit(first)
            if fault == "ambiguous":
                duplicate = deepcopy(state["definitions"]["101"])
                duplicate["workflowDefinition"]["code"] = 102
                state["definitions"]["102"] = duplicate
            else:
                state["definitions"]["101"]["workflowTaskRelationList"][0]["postTaskVersion"] += 1
        count = len(state["starts"])
        with pytest.raises(ValueError):
            scheduler.submit(first)
        assert len(state["starts"]) == count
    finally:
        scheduler.close()


def test_updated_base_creates_new_sealed_workflow(monkeypatch):
    """基准升级产生新定义，旧实施执行定义及原有实例保持原样。"""
    scheduler, state = scheduler_fixture(monkeypatch)
    first = job()
    try:
        scheduler.submit(first)
        previous = deepcopy(state["definitions"]["101"])
        base = state["definitions"]["20"]
        base["workflowDefinition"]["version"] += 1
        base["taskDefinitionList"][0]["taskParams"]["rawScript"] = "echo new"
        scheduler.submit(first)
        assert len(state["creates"]) == 2
        assert state["definitions"]["101"] == previous
        assert state["starts"][0]["workflowDefinitionCode"] != state["starts"][1]["workflowDefinitionCode"]
    finally:
        scheduler.close()
