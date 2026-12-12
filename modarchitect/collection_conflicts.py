# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 22:20
# @Author  : Codex
# @File    : collection_conflicts.py
"""携带准确样本冲突身份，API负责中文展示，内部异常保留英文。"""

from .persistence.base import DesignConflict


class PhysicalSampleConflict(DesignConflict):
    """同一真实破坏性样本的人员分配或采集发生不相容。"""

    def __init__(self, scope, day, *, existing_job_id=None, existing_collector_ref=None, recorded=False):
        """只携带当前企业受权对象，不扩展读取其他研究的权限。"""
        super().__init__("Physical destructive sample already has a different collection occurrence or assignee")
        person = scope.get("collector_ref")
        self.code = "physical_sample_assignment_conflict" if (
            existing_collector_ref is not None and person is not None and existing_collector_ref != person
        ) else "physical_sample_occurrence_conflict"
        if recorded:
            self.code = "physical_sample_already_recorded"
        self.conflict = {"sample_ref": scope.get("sample_ref"), "point_ref": scope.get("point_ref"),
            "business_date": day.isoformat(), "requested_collector_ref": person,
            "existing_collector_ref": existing_collector_ref,
            "existing_job_id": str(existing_job_id) if existing_job_id else None}
