# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 22:29
# @Author  : Codex
# @File    : collection_quality.py
"""采集验收与观测产品共用的逐样本字段完整性规则。"""

from collections.abc import Mapping


def validate_record_fields(indicators: Mapping, record_ref: str, measurements: Mapping) -> None:
    """每条样本只允许且必须具有冻结任务要求的全部字段。"""
    if missing := indicators.keys() - measurements.keys():
        raise ValueError("Collection record %s is missing required measurements: %s" % (
            record_ref, ", ".join(sorted(missing)),
        ))
    if extra := measurements.keys() - indicators.keys():
        raise ValueError("Fields %s are not allowed for this collection task" % ", ".join(sorted(extra)))
