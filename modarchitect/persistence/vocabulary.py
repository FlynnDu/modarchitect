# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 19:01
# @Author  : Codex
# @File    : vocabulary.py
"""内部审批、运行状态与历史迁移所需的原枚举。"""

from sqlalchemy.dialects.postgresql import ENUM

from .classifications import TYPES


LABELS = {}


def _enum(name, *values):
    LABELS[name] = list(values)
    return ENUM(*values, name=name, validate_strings=True)


ITEM_STATE = _enum("collection_item_state", "draft", "published", "retired")
BINDING = _enum("indicator_binding", "in_review", "source_matched", "field_missing", "approved")
REGISTRATION = _enum("archive_registration_state", "staged", "approved")
APPLICATION = _enum("collection_application_state", "active", "paused")
REPORT_TASK = _enum("report_task_state", "active", "paused", "completed")
REPORT_BATCH = _enum("report_batch_state", "waiting_data", "collecting", "queued", "running", "succeeded", "failed")
REPORT_WORK = _enum("report_work_state", "queued", "claimed", "paused", "done")


def _legacy(name):
    """仅供 0064 以前的 DDL 和回退使用。共享分类只在编号清单中维护。"""
    return ENUM(*TYPES[name].codes, name=name, validate_strings=True)


CHANNEL = _legacy("collection_channel")
SCALE = _legacy("observation_scale")
ARCHIVE_SOURCE = _legacy("archive_source")
EVIDENCE = _legacy("observation_evidence")
INPUT_SOURCE = _legacy("input_source_kind")
FIELD_ROLE = _legacy("collection_field_role")
MAPPING = _legacy("indicator_mapping")
QUALITY = _legacy("observation_quality")
SOIL_STATISTIC = _legacy("soil_statistic")
NUMBER = _legacy("observation_number")
DATA_ORIGIN = _legacy("design_data_origin")
OPERATION = _legacy("research_run_kind")
OUTPUT_VIEW = _legacy("model_output_view")
PORT_SEMANTIC = _legacy("model_port_semantic")
CAPABILITY = _legacy("model_capability")
