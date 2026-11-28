# -*- coding: utf-8 -*-
# @Time    : 2026/11/18 14:46
# @Author  : Codex
# @File    : business_points.py
"""校验业务采集数据，按已授权点位封存互不混合的日尺度观测。"""

from dataclasses import dataclass
from datetime import date
from typing import Annotated

from pydantic import Field, field_validator

from ..contracts.identifiers import identity_sha256
from ..contracts.model_center.components import Code, Contract, Text
from ..contracts.research.field_selection import FieldSelectionCandidate
from ..contracts.research.plans import CollectionRequirement
from ..contracts.research.variables import Finite, Variable
from ..runtime.contracts import Column, ObjectReference, Observation, ObservationTable
from ..system_inputs import indicator_name_matches, resolve_input


class PointReading(Contract):
    """业务采集任务已经归一的单条样点实测，日期按业务时区确定。"""

    record_id: Text
    point_ref: Text
    business_date: date
    value: Finite

    @field_validator("business_date", mode="before")
    @classmethod
    def exact_business_date(cls, value: object) -> date:
        """要求采集适配器先确定业务日，拒绝时间戳的隐式时区换算。"""
        if type(value) is date:
            return value
        if isinstance(value, str):
            day = date.fromisoformat(value)
            if day.isoformat() == value:
                return day
        raise ValueError("Collection observation requires an ISO business date")


class BusinessPointCollection(Contract):
    """受信业务采集适配器读回的一个任务和指标，允许任务暂无记录。"""

    task_ref: Text
    variable_code: Code
    unit: Text
    records: Annotated[tuple[PointReading, ...], Field(max_length=5000)] = ()


@dataclass(frozen=True)
class PointFitInput:
    """一个点位的外层证据及其独立 V4 输入，尚无数据时保留证据。"""

    evidence: dict
    observations: dict | None


def prepare_point_inputs(
    collection: BusinessPointCollection,
    *,
    task_ref: str,
    variable: Variable,
    requirement: CollectionRequirement,
    fields: tuple[FieldSelectionCandidate, ...],
    selected_points: tuple[str, ...],
    start: date,
    cutoff: date,
) -> dict[str, PointFitInput]:
    """采用调用方已核权的地块与任务身份，接收真实稀疏日期并逐点封存。"""
    binding = requirement.catalog_binding
    if (
        requirement.source != "manual"
        or requirement.unit_kind != "point"
        or variable.value_type != "number"
        or not binding
        or binding.value_nature != "observed"
        or collection.variable_code != requirement.variable_code
        or collection.variable_code != variable.code
        or collection.unit != variable.unit
        or collection.task_ref != task_ref
    ):
        raise ValueError(
            "Collection does not match the exact manual point input or task"
        )
    source = resolve_input(
        binding.model_dump(mode="json"), requirement.method.model_dump(mode="json")
    )
    source_variable = source["variable"]
    if not indicator_name_matches(source, variable.name) or any(
        source_variable[key] != getattr(variable, key)
        for key in (
            "code",
            "definition_version",
            "unit",
            "value_type",
            "minimum",
            "maximum",
        )
    ):
        raise ValueError("Collection variable differs from the system input")

    scopes = _authorized_points(fields, selected_points, start, cutoff)
    readings: dict[str, list[PointReading]] = {point: [] for point in selected_points}
    record_ids, dates = set(), set()
    for item in collection.records:
        if item.point_ref not in scopes or not start <= item.business_date <= cutoff:
            raise ValueError(
                "Collection observation is outside its approved point or date window"
            )
        key = (item.point_ref, item.business_date)
        if item.record_id in record_ids or key in dates:
            raise ValueError("Collection record or point-day is duplicated")
        variable.validate_value(item.value)
        record_ids.add(item.record_id)
        dates.add(key)
        readings[item.point_ref].append(item)

    column = Column(code=variable.code, name=variable.name, unit=variable.unit)
    outputs = {}
    for point in selected_points:
        field, unit = scopes[point]
        obj = ObjectReference(
            field_ref=unit.field_ref,
            crop_code=unit.crop_code,
            season_ref=unit.season_ref,
        )
        records = sorted(readings[point], key=lambda item: item.business_date)
        evidence = {
            "task_ref": task_ref,
            "point_ref": point,
            "object": obj.model_dump(mode="json"),
            "project_ref": field.context.project_ref,
            "boundary_ref": field.boundary_ref,
            "geometry_sha256": identity_sha256(field.geometry),
            "start_date": start.isoformat(),
            "cutoff": cutoff.isoformat(),
            "catalog_binding": binding.model_dump(mode="json"),
            "records": [item.model_dump(mode="json") for item in records],
        }
        observations = None
        if records:
            table = ObservationTable(
                columns=(column,),
                rows=tuple(
                    Observation(
                        object=obj,
                        business_date=item.business_date,
                        values={column.code: item.value},
                    )
                    for item in records
                ),
                source_sha256=(identity_sha256(evidence),),
            )
            observations = table.model_dump(mode="json")
        outputs[point] = PointFitInput(evidence, observations)
    return outputs


def _authorized_points(
    fields: tuple[FieldSelectionCandidate, ...],
    selected_points: tuple[str, ...],
    start: date,
    cutoff: date,
) -> dict:
    """只能使用可信选地结果中显式选择的点位和同一项目内的种植日期。"""
    if (
        not selected_points
        or len(set(selected_points)) != len(selected_points)
        or not 0 <= (cutoff - start).days <= 730
        or len({field.context.project_ref for field in fields}) != 1
    ):
        raise ValueError(
            "Collection requires unique authorized points, a project and a valid date window"
        )
    selected = set(selected_points)
    scopes = {}
    for field in fields:
        for point in field.context.units[1:]:
            if point.unit_ref not in selected:
                continue
            if (
                point.unit_ref in scopes
                or not field.context.season_start
                <= start
                <= cutoff
                <= field.context.season_end
            ):
                raise ValueError(
                    "Collection point is ambiguous or outside its authorized growing season"
                )
            scopes[point.unit_ref] = (field, point)
    if selected != scopes.keys():
        raise ValueError("Collection point was not authorized by the business system")
    return scopes
