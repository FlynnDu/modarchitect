# -*- coding: utf-8 -*-
# @Time    : 2026/12/09 22:31
# @Author  : Codex
# @File    : collection_diagnostics_openapi.py
"""在开放的诊断响应中标注业务扩展字段，保留原有 JSON 序列化。"""

_FREQUENCY = {
    "type": "object",
    "description": "固定周期估计或绑定日历的同日覆盖及对齐建议。",
    "properties": {
        "status": {"type": "string", "enum": ["aligned", "mismatched"]},
        "basis": {"type": "string", "enum": ["draft_intervals", "bound_calendar"]},
        "cadence_estimate": {
            "type": "object",
            "properties": {
                "overlap_cycle_days": {"type": "integer"},
                "expected_overlaps_per_30_days": {"type": "number"},
                "estimated_target_overlap_rate": {"type": "number"},
            },
        },
        "coverage": {"type": "object"},
        "warning": {"type": "string"},
        "suggestions": {"type": "array", "items": {"type": "object"}},
    },
}
_WARNINGS = {
    "type": "array",
    "description": "非破坏性样本日期后缀与实际已有待办冲突时返回的只读提示。",
    "items": {
        "type": "object",
        "properties": {
            "code": {"type": "string", "enum": ["non_destructive_dated_sample_ref"]},
            "message": {"type": "string"},
            "business_date": {"type": "string", "format": "date"},
            "rule_code": {"type": "string"},
            "point_ref": {"type": "string"},
            "sample_ref": {"type": "string"},
            "recommended_sample_ref": {"type": "string"},
            "existing_job_id": {"type": "string", "format": "uuid"},
        },
    },
}
FREQUENCY_SCHEMA = {
    "type": "object",
    "properties": {"frequency_alignment": _FREQUENCY},
}
_PREVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "frequency_alignment": _FREQUENCY,
        "deduplication_warnings": _WARNINGS,
    },
}
FREQUENCY_RESPONSE = {
    200: {"content": {"application/json": {"schema": FREQUENCY_SCHEMA}}}
}
COLLECTION_PREVIEW_RESPONSE = {
    200: {"content": {"application/json": {"schema": _PREVIEW_SCHEMA}}}
}
BATCH_PREVIEW_RESPONSE = {
    200: {
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "properties": {
                        "entries": {"type": "array", "items": _PREVIEW_SCHEMA}
                    },
                }
            }
        }
    },
}
