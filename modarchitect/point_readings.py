# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 15:02
# @Author  : Codex
# @File    : point_readings.py
"""同一作业、点位、实测日的仪器读数。仅原始数值入正式类型列。"""

from decimal import Decimal
from hashlib import sha256
import re
from typing import Literal

from pydantic import Field

from .collection_task_contracts import DateTaskObservation
from .contracts.model_center.components import Contract, Text

PROFILE = "micro_environment"
CODES = ("canopy_ppfd_observed", "canopy_air_co2_ppm", "root_zone_temperature_10cm",
         "substrate_water_content_observed")
_NUMBER = r"-?(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,9})?"
_LINE = re.compile(",".join([_NUMBER] * len(CODES)))


class PointReadings(Contract):
    """按 columns 顺序，逗号分列、LF 分行、无表头。每行序号在同一原件内唯一。"""

    format: Literal["point_readings_v1"]
    revision_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    record_ref: Text
    observed_on: str
    columns: tuple[str, ...]
    units: dict[str, str]
    readings: str = Field(min_length=1, max_length=8_000_000)

    def prepare(self, job):
        """只允许完整的连续数值日均合同。上下界和日均都经过作业原有的表单校验。"""
        if (self.columns != CODES or set(self.units) != set(CODES)
                or job["signature_json"]["profile_code"] != PROFILE
                or not all(accepts_series(m["rule_json"]) for m in job["members"])):
            raise ValueError("Instrument readings require a complete daily mean point contract")
        n = self.readings.count("\n") + 1
        if not 2 <= n <= 500_000:
            raise ValueError("Invalid number of instrument readings")
        totals = [Decimal(0)] * len(CODES)
        low = [Decimal("Infinity")] * len(CODES)
        high = [Decimal("-Infinity")] * len(CODES)
        for line in self.readings.split("\n"):
            if not _LINE.fullmatch(line):
                raise ValueError("Expected four plain decimal readings per line")
            for i, token in enumerate(line.split(",")):
                value = Decimal(token)
                if value.is_zero() and value.is_signed():
                    raise ValueError("Negative zero is not a canonical reading")
                totals[i] += value
                if value < low[i]:
                    low[i] = value
                if value > high[i]:
                    high[i] = value
        observations = [
            DateTaskObservation(record_ref=ref, observed_on=self.observed_on, measurements={
                key: {"value": float(value), "unit": self.units[key]} for key, value in zip(CODES, values)
            }) for ref, values in ((self.record_ref, [v / n for v in totals]), ("min", low), ("max", high))
        ]
        return observations, {"count": n, "sha256": sha256(self.readings.encode("ascii")).hexdigest(),
                              "aggregation": "mean", "format": self.format}


def accepts_series(rule):
    """后续采用也必须完全适用原点位日均规则，不以日均值代替另一种统计量。"""
    return (rule["unit_kind"] == "point" and {i["field_code"] for i in rule["indicators"]} == set(CODES)
            and all(i["requirement"].get("daily_aggregation") == "mean" and
                    (i.get("validation_schema") or {}).get("type") == "number" and
                    set(i["validation_schema"]) <= {"type", "minimum", "maximum"}
                    for i in rule["indicators"]))
