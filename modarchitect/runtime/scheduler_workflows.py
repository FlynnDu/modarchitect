# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 17:26
# @Author  : Codex
# @File    : scheduler_workflows.py
"""按实施身份建立命名工作流，封存基准执行合同而不修改共享定义。"""
import json
import unicodedata
from uuid import UUID

import httpx

from ..contracts.identifiers import identity_sha256

TASK_FIELDS = ("code", "version", "name", "description", "taskType", "taskParams", "flag", "taskPriority",
               "workerGroup", "environmentCode", "failRetryTimes", "failRetryInterval", "timeoutFlag",
               "timeoutNotifyStrategy", "timeout", "delayTime", "taskGroupId", "taskGroupPriority",
               "cpuQuota", "memoryMax", "taskExecuteType")
RELATION_FIELDS = ("name", "preTaskCode", "preTaskVersion", "postTaskCode", "postTaskVersion", "conditionType", "conditionParams")


def _json(value):
    """统一海豚列表和详情对JSON字段的两种序列化方式。"""
    return json.loads(value) if isinstance(value, str) else value


def _contract(detail: dict) -> dict:
    """核对已支持的单节点Worker桥接合同，排除独立副本的任务身份。"""
    workflow = detail["workflowDefinition"]
    tasks = [{key: row[key] for key in TASK_FIELDS if key in row} for row in detail["taskDefinitionList"]]
    relations = [{key: row[key] for key in RELATION_FIELDS if key in row} for row in detail["workflowTaskRelationList"]]
    if (len(tasks) != 1 or len(relations) != 1 or tasks[0]["taskType"] != "SHELL"
            or relations[0]["preTaskCode"] != 0 or relations[0]["preTaskVersion"] != 0
            or relations[0]["postTaskCode"] != tasks[0]["code"]
            or relations[0]["postTaskVersion"] != tasks[0]["version"]):
        raise ValueError("Scheduler study naming requires the validated single-task worker bridge")
    task, relation = tasks[0], relations[0]
    task.pop("code")
    task.pop("version")
    relation.pop("postTaskCode")
    relation.pop("postTaskVersion")
    task["taskParams"] = _json(task["taskParams"])
    relation["conditionParams"] = _json(relation["conditionParams"])
    return {"globalParams": _json(workflow["globalParams"]), "timeout": workflow["timeout"],
            "executionType": workflow["executionType"], "tasks": tasks, "relations": relations}


def _label(value: str, limit: int) -> str:
    """显示文本有界且无控制字符，名称永远不进入Shell脚本。"""
    return " ".join("".join(c for c in value if not unicodedata.category(c).startswith("C")).split())[:limit]


def scoped_workflow(client: httpx.Client, project: str, base_code: str, scope: dict | None) -> str:
    """创建或复用准确实施定义；定义创建可对账，绝不在此启动或重试运行。"""
    if scope is None:
        return base_code
    study_id = str(UUID(scope["study_id"]))
    path = "projects/" + project + "/workflow-definition"

    def call(endpoint: str, *, params=None, data=None):
        """调用受支持API，失败信息不包含参数、脚本或凭据。"""
        response = client.get(endpoint, params=params) if data is None else client.post(endpoint, data=data)
        body = response.raise_for_status().json()
        if body.get("code") != 0:
            raise ValueError("Scheduler workflow operation failed")
        return body["data"]

    original = call(path + "/" + base_code)
    workflow = original["workflowDefinition"]
    if str(workflow["projectCode"]) != project or workflow["releaseState"] != "ONLINE":
        raise ValueError("Scheduler base workflow is not online in the configured project")
    expected = _contract(original)
    marker = {"kind": "ma-study-v1", "study_id": study_id,
              "base_code": base_code, "base_version": workflow["version"],
              "sha256": identity_sha256({"execution": expected, "activity": scope["activity"],
                  "base_task": {key: original["taskDefinitionList"][0][key] for key in ("code", "version")}})}
    name = "%s·%s·%s·%s" % (_label(scope["name"], 36), _label(scope["activity"], 24), study_id, identity_sha256(marker)[:12])

    def find():
        """模糊查询后以完整名称精确匹配，歧义时拒绝采用。"""
        found = call(path, params={"searchVal": name, "pageNo": 1, "pageSize": 100})
        matches = [row for row in found["totalList"] if row["name"] == name]
        if found["total"] > 100 or len(matches) > 1:
            raise ValueError("Scheduler study workflow identity is ambiguous")
        return str(matches[0]["code"]) if matches else None

    code = find()
    if code is None:
        # 使用新任务编号；即使海豚重新序列化参数，也不能更新共享任务版本。
        task_code = call("projects/" + project + "/task-definition/gen-task-codes", params={"genNum": 1})[0]
        task = {**expected["tasks"][0], "code": task_code, "version": 1}
        relation = {**expected["relations"][0], "postTaskCode": task_code, "postTaskVersion": 1}
        values = {"name": name, "description": json.dumps(marker, ensure_ascii=False, separators=(",", ":")),
                  "globalParams": json.dumps(expected["globalParams"]), "locations": "[]",
                  "timeout": expected["timeout"], "executionType": expected["executionType"],
                  "taskDefinitionJson": json.dumps([task], ensure_ascii=False),
                  "taskRelationJson": json.dumps([relation], ensure_ascii=False)}
        try:
            code = str(call(path, data=values)["code"])
        except (httpx.HTTPError, ValueError):
            # 只读确认已创建的定义；不重发创建，更不会重复启动业务任务。
            code = find()
            if code is None:
                raise
    detail = call(path + "/" + code)
    selected = detail["workflowDefinition"]
    if (str(selected["projectCode"]) != project or selected["name"] != name
            or _json(selected.get("description") or "{}") != marker or _contract(detail) != expected):
        raise ValueError("Scheduler study workflow differs from its sealed execution contract")
    if selected["releaseState"] != "ONLINE":
        call(path + "/" + code + "/release", data={"releaseState": "ONLINE"})
        if call(path + "/" + code)["workflowDefinition"]["releaseState"] != "ONLINE":
            raise ValueError("Scheduler study workflow was not released")
    return code
