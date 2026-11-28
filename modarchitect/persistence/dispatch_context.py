# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 17:26
# @Author  : Codex
# @File    : dispatch_context.py
"""在队列封存主体的行级事务中提取最小实施显示上下文。"""
from sqlalchemy import select

from .schema import studies, versions


def workflow_scope(connection, study_id, activity: str) -> dict | None:
    """名称来自不可变实施及版本，不读取客户端自报的海豚配置。"""
    if study_id is None:
        return None
    row = connection.execute(select(studies.c.context_json, versions.c.contract_json).join(
        versions, versions.c.design_version_id == studies.c.design_version_id,
    ).where(studies.c.study_id == study_id)).mappings().one()
    name = (row["context_json"].get("business_context") or {}).get("name")
    if not name:
        name = row["contract_json"]["research_plan"]["name"]
    return {"study_id": str(study_id), "name": name, "activity": activity}
