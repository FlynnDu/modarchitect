# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:22
# @Author  : Codex
# @File    : collection_scheduler.py
"""核对海豚日采集、维护及兼容时钟，应用进程不承担定时时钟。"""

from datetime import datetime, timedelta
import json
import os

import httpx

from .business import BusinessUnavailable
from .collection_tasks import BUSINESS_ZONE
from .report_tasks.scheduler import _require_shanghai_account, require_driver_parameters
from .runtime.scheduler import DolphinScheduler
from .runtime.store import now


def _configured(purpose: str = "collection") -> tuple[str, int]:
    """要求独立采集驱动的准确工作流与版本。"""
    prefix = "MODARCHITECT_DS_COLLECTION" if purpose == "collection" else "MODARCHITECT_DS_MAINTENANCE"
    workflow = os.getenv(prefix + "_WORKFLOW", "")
    version = os.getenv(prefix + "_VERSION", "")
    if not workflow.isdecimal() or not version.isdecimal() or int(version) < 1:
        raise BusinessUnavailable("Collection calendar scheduler is not configured")
    return workflow, int(version)


def require_collection_schedule(*, purpose: str = "collection") -> dict:
    """核验上海时区日采集及独立维护计划，兼容准确旧分钟计划。"""
    workflow, version = _configured(purpose)
    scheduler = None
    try:
        scheduler = DolphinScheduler()
        _require_shanghai_account(scheduler)
        response = scheduler.client.get("projects/" + scheduler.project + "/schedules", params={
            "workflowDefinitionCode": workflow, "pageNo": 1, "pageSize": 100,
        })
        response.raise_for_status()
        body = response.json()
        rows = body["data"]["totalList"]
        if body["code"] != 0 or len(rows) != 1:
            raise ValueError("Collection schedule is unavailable")
        row = rows[0]
        allowed = {"0 * * * * ?", "0 0 2 * * ?"} if purpose == "collection" else {"0 15 * * * ?"}
        if row["releaseState"] != "ONLINE" or row["timezoneId"] != "Asia/Shanghai" or row["crontab"] not in allowed:
            raise ValueError("Collection schedule contract differs")
        def aware(value):
            """海豚用户时区已经核对，解释其日期序列化。"""
            parsed = datetime.fromisoformat(value)
            return parsed.replace(tzinfo=BUSINESS_ZONE) if parsed.tzinfo is None else parsed
        if not aware(row["startTime"]) <= now() < aware(row["endTime"]):
            raise ValueError("Collection schedule is outside its active period")
        if row["crontab"] == "0 0 2 * * ?":
            if _configured("maintenance")[0] == workflow:
                raise ValueError("Daily collection and maintenance require separate workflows")
            require_collection_schedule(purpose="maintenance")
        return {"status": "online", "workflow_code": workflow, "workflow_version": version,
                "cadence": "hourly_maintenance" if purpose == "maintenance" else "daily_0200" if row["crontab"] == "0 0 2 * * ?" else "legacy_minute",
                "timezone": "Asia/Shanghai", "checked_at": now().isoformat()}
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        raise BusinessUnavailable("Collection calendar scheduler is unavailable") from exc
    finally:
        if scheduler is not None:
            scheduler.close()


def require_collection_instance(identity: str, scheduled_at: datetime | None = None, *, purpose: str = "collection") -> datetime:
    """拒绝手动实例、错误版本、未来逻辑时间及保留参数覆写。"""
    workflow, version = _configured(purpose)
    scheduler = None
    try:
        scheduler = DolphinScheduler()
        account = _require_shanghai_account(scheduler)
        response = scheduler.client.get("projects/" + scheduler.project + "/workflow-instances/" + identity)
        response.raise_for_status()
        body = response.json()
        row = body["data"]
        command = json.loads(row["commandParam"]) if isinstance(row["commandParam"], str) else row["commandParam"]
        if (body["code"] != 0 or str(row["id"]) != identity or str(row["projectCode"]) != scheduler.project
                or str(row["workflowDefinitionCode"]) != workflow or row["workflowDefinitionVersion"] != version
                or row["commandType"] != "SCHEDULER" or command.get("timeZone") != "Asia/Shanghai"
                or command.get("commandType") not in {"SCHEDULER", 6, "6"}):
            raise ValueError("Collection scheduler instance identity differs")
        logical = datetime.fromisoformat(row["scheduleTime"])
        if logical.tzinfo is None:
            logical = logical.replace(tzinfo=BUSINESS_ZONE)
        if logical.second or logical.microsecond or logical > now() + timedelta(seconds=5):
            raise ValueError("Collection tick must use a real elapsed minute")
        if scheduled_at is not None and logical != scheduled_at:
            raise ValueError("Collection logical minute differs from its scheduler instance")
        dag = row["dagData"]
        if len(dag["taskDefinitionList"]) != 1 or dag["taskDefinitionList"][0]["taskType"] != "SHELL":
            raise ValueError("Collection driver must use its registered shell task")
        if command.get("subWorkflowInstance") not in {None, False, "false"}:
            raise ValueError("Collection driver cannot be a subworkflow instance")
        require_driver_parameters(scheduler, row, command)
        if _require_shanghai_account(scheduler) != account:
            raise ValueError("Collection scheduler account changed during verification")
        return logical
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        raise BusinessUnavailable("Collection scheduler instance cannot be verified") from exc
    finally:
        if scheduler is not None:
            scheduler.close()
