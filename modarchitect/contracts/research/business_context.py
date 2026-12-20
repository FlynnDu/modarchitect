# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 16:32
# @Author  : Codex
# @File    : business_context.py
"""直接业务关联、地块几何和种植事实合同，不把业务声明当作授权。"""

from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator, model_serializer, model_validator
from shapely.geometry import shape

from ..identifiers import identity_sha256
from ..model_center.definitions import Contract
from ..sampling_geometry import normalize_sampling_geometry

BusinessId = Annotated[int, Field(strict=True, ge=0, lt=2**63)]
BusinessName = Annotated[str, Field(strict=True, min_length=1, max_length=128, pattern=r"\S")]


class BusinessContext(Contract):
    """与MLGrowth监测请求同名的完整业务关联，不推测各ID语义。"""

    name: BusinessName
    provider_name: BusinessName
    company_id: Annotated[int, Field(strict=True, gt=0, lt=2**63)]
    site_id: BusinessId
    entity_id: BusinessId
    entity_info_id: BusinessId


class BusinessContextFields(Contract):
    """方案保存兼容旧企业范围参数，新增关联项必须完整提交。"""

    name: BusinessName | None = None
    provider_name: BusinessName | None = None
    company_id: Annotated[int, Field(strict=True, gt=0, lt=2**63)] | None = None
    site_id: BusinessId | None = None
    entity_id: BusinessId | None = None
    entity_info_id: BusinessId | None = None

    def supplied_business_context(self) -> dict | None:
        """提供了对象关联时要求六项齐全；仅旧企业范围参数保持原行为。"""
        if all(getattr(self, key) is None for key in ("name", "site_id", "entity_id", "entity_info_id")):
            return None
        return BusinessContext.model_validate({key: getattr(self, key) for key in BusinessContext.model_fields}).model_dump(mode="json")

    @model_validator(mode="after")
    def complete_business_context(self):
        """在保存边界拒绝不完整业务声明。"""
        self.supplied_business_context()
        return self


def field_geometry(value: dict) -> dict:
    """复用现有坐标规则，校验有界且拓扑有效的Polygon/MultiPolygon。"""
    if not isinstance(value, dict) or set(value) != {"type", "coordinates"}:
        raise ValueError("Field geometry requires a GeoJSON Geometry")
    if value["type"] == "Polygon":
        result = normalize_sampling_geometry(value)
    elif value["type"] == "MultiPolygon" and isinstance(value["coordinates"], (tuple, list)) and 1 <= len(value["coordinates"]) <= 100:
        result = {"type": "MultiPolygon", "coordinates": [normalize_sampling_geometry({"type": "Polygon", "coordinates": polygon})["coordinates"] for polygon in value["coordinates"]]}
    else:
        raise ValueError("Field geometry requires Polygon or MultiPolygon")
    if len(str(result)) > 200000:
        raise ValueError("Field geometry exceeds the coordinate budget")
    geometry = shape(result)
    if geometry.is_empty or not geometry.is_valid or geometry.area <= 0 or geometry.bounds[2] - geometry.bounds[0] >= 180:
        raise ValueError("Field geometry is invalid or crosses the antimeridian")
    return result


def validate_non_overlapping_geometries(geometries):
    """直接绑定与业务网关共用位置拓扑约束，几何不替代实际子样或有效采收面积。"""
    shapes = [shape(value) for value in geometries]
    for index, current in enumerate(shapes):
        for other in shapes[index + 1:]:
            if current.equals(other):
                raise ValueError("Distinct sampling locations cannot share identical geometry")
            if current.geom_type == "Polygon" and other.geom_type == "Polygon" and current.intersection(other).area > 1e-12:
                raise ValueError("Sampling polygons cannot overlap in area")


class SamplingLocation(Contract):
    """明确选择的地块内位置；点或区域都不替代真实样株/样方身份。"""

    point_ref: Annotated[str, Field(strict=True, min_length=1, max_length=128, pattern=r"\S")]
    name: BusinessName
    geometry: dict

    @field_validator("geometry", mode="before")
    @classmethod
    def valid_geometry(cls, value):
        """采样位置接受Point/Polygon，不修复无效拓扑。"""
        result = normalize_sampling_geometry(value)
        if result["type"] not in {"Point", "Polygon"} or len(str(result)) > 20000 or not shape(result).is_valid:
            raise ValueError("Sampling location requires a valid Point or Polygon")
        return result


class CollectionCollector(Contract):
    """一项人工采集在一个业务位置上的实际人员。"""

    point_ref: BusinessName | None = None
    collector_ref: BusinessName
    repeat_ref: BusinessName | None = None

    @model_serializer(mode="wrap")
    def original_fields(self, handler) -> dict:
        """独立复测意图须显式编号；旧未声明请求不新增空字段改变摘要。"""
        result = handler(self)
        if self.repeat_ref is None:
            result.pop("repeat_ref", None)
        return result


class CollectionLocationSelection(Contract):
    """准确采集项本次明确关联的实际位置引用，整地块项用空列表。"""

    item_code: BusinessName
    item_version: BusinessName
    point_refs: Annotated[tuple[BusinessName, ...], Field(max_length=100)]
    collectors: Annotated[tuple[CollectionCollector, ...], Field(max_length=100)] = ()

    @model_serializer(mode="wrap")
    def original_fields(self, handler) -> dict:
        """未携带逐点人员的历史请求保留原格式。"""
        result = handler(self)
        if not self.collectors:
            result.pop("collectors", None)
        return result


class DirectStudyBinding(BusinessContext):
    """单地块与批次共用真实周期、几何、逐项位置和人员合同。"""
    crop_variety_no: Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
    sowing_date: date
    harvest_date: date | None = None
    geometry: dict
    sampling_points: Annotated[tuple[SamplingLocation, ...], Field(max_length=100)] = ()
    collection_locations: Annotated[tuple[CollectionLocationSelection, ...], Field(max_length=100)]
    dataset_role: Literal["train", "independent_test"] | None = None

    @model_serializer(mode="wrap")
    def original_fields(self, handler) -> dict:
        """未显式指定数据用途时不改变已有实施请求及摘要。"""
        result = handler(self)
        if self.dataset_role is None:
            result.pop("dataset_role", None)
        return result

    @field_validator("geometry", mode="before")
    @classmethod
    def valid_geometry(cls, value):
        """地块采用与监测接口一致的GeoJSON几何类型。"""
        return field_geometry(value)

    @model_validator(mode="after")
    def valid_scope(self):
        """种植事实有序、位置唯一，点和区域全部由地块完整覆盖。"""
        if self.harvest_date is not None and not 0 < (self.harvest_date - self.sowing_date).days <= 730:
            raise ValueError("Harvest date must follow sowing date within the supported planting period")
        if len({point.point_ref for point in self.sampling_points}) != len(self.sampling_points):
            raise ValueError("Sampling location references must be unique")
        locations = {(row.item_code, row.item_version) for row in self.collection_locations}
        if len(locations) != len(self.collection_locations):
            raise ValueError("Collection item location assignments must be unique")
        references = {point.point_ref for point in self.sampling_points}
        assigned = {ref for row in self.collection_locations for ref in row.point_refs}
        if assigned != references or any(len(set(row.point_refs)) != len(row.point_refs) for row in self.collection_locations):
            raise ValueError("Collection assignments must reference every submitted location without duplicates or unknown references")
        for row in self.collection_locations:
            if row.collectors:
                points = [person.point_ref for person in row.collectors]
                if len(set(points)) != len(points) or set(points) != (set(row.point_refs) or {None}):
                    raise ValueError("Collection personnel must identify each selected location exactly once")
        boundary = shape(self.geometry)
        shapes = [shape(point.geometry) for point in self.sampling_points]
        if any(not boundary.covers(geom) for geom in shapes):
            raise ValueError("Sampling geometry is outside the field boundary")
        validate_non_overlapping_geometries(point.geometry for point in self.sampling_points)
        return self


class DirectStudyStart(DirectStudyBinding):
    """直接接收业务方单地块请求；执行安排只从准确方案读取。"""

    design_id: UUID
    design_version_id: UUID | None = None


class ObservationBinding(Contract):
    """单地块绑定只确定研究对象和用途，不带作业、派工或自动训练参数。"""

    mode: Literal["observations"]
    workspace_id: Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]
    study: DirectStudyStart

    @model_validator(mode="after")
    def explicit_scope(self):
        """不把旧实施中可省略的角色或方案版本推断为已确认。"""
        if not self.study.design_version_id or not self.study.dataset_role:
            raise ValueError("Explicit research version and dataset role required")
        if any(row.collectors for row in self.study.collection_locations):
            raise ValueError("Observation bindings cannot assign collectors")
        return self


def bind_business_context(definition: dict, value: dict | None, owner) -> dict:
    """原保存和直接实施共用归属检查，工作区声明只作模拟元数据。"""
    selected = value if value is not None else definition.get("business_context")
    if selected is None:
        return definition
    selected = BusinessContext.model_validate(selected).model_dump(mode="json")
    if owner.company.source != "modarchitect_workspace" and (owner.company.source, owner.company.company_id) != (selected["provider_name"], selected["company_id"]):
        raise ValueError("Business context differs from the authenticated company")
    return {**definition, "business_context": selected}


def plan_execution_period(definition: dict, context: dict | None = None) -> tuple[date, date]:
    """只读全部启用采集项的计划窗口，不允许在实施时另传执行日期。"""
    if definition.get("observation_windows") is not None:
        from .collection_settings import annual_windows

        if context is None:
            raise ValueError("Annual observation windows require an actual planting period")
        windows = annual_windows(definition["observation_windows"], *collection_season(context))
        if not windows:
            raise ValueError("观察周期与本次种植周期没有交集。")
        return windows[0][0], windows[-1][1]
    settings = [row for row in definition.get("collection_plan") or () if row.get("enabled", True)]
    if not settings or any(not row.get("execution_window") for row in settings):
        raise ValueError("Confirm an execution window for every enabled collection item before applying")
    return min(date.fromisoformat(row["execution_window"]["start_date"]) for row in settings), max(date.fromisoformat(row["execution_window"]["end_date"]) for row in settings)


def direct_study_context(owner, body: DirectStudyStart, definition: dict) -> dict:
    """封存业务请求与几何，保留独立内部对象引用和真实种植期。"""
    if body.harvest_date is None:
        raise ValueError("Harvest date must be resolved before building study context")
    if not 0 < (body.harvest_date - body.sowing_date).days <= 730:
        raise ValueError("Harvest date must follow sowing date within the supported planting period")
    business = bind_business_context({}, {key: getattr(body, key) for key in BusinessContext.model_fields}, owner)["business_context"]
    variety = body.crop_variety_no
    if definition.get("crop_variety_no") is not None and definition["crop_variety_no"] != variety:
        raise ValueError("Field-season variety differs from the explicit historical research scope")
    payload = body.model_dump(mode="json")
    field_ref = "field_" + identity_sha256([body.provider_name, body.company_id, body.site_id])[:32]
    season_ref = "season_" + identity_sha256([field_ref, body.entity_id, body.entity_info_id, body.crop_variety_no, str(body.sowing_date), str(body.harvest_date)])[:32]
    obj = {"field_ref": field_ref, "season_ref": season_ref, "crop_code": definition["crop_code"]}
    point = shape(body.geometry).representative_point()
    return {**({"dataset_role": body.dataset_role} if body.dataset_role is not None else {}),
            "request_sha256": identity_sha256(payload), "business_context": business, "business_binding": payload,
            "business_binding_sha256": identity_sha256(payload), "geometry": body.geometry,
            "evidence_kind": "user_supplied" if owner.company.source == "modarchitect_workspace" else "business",
            "objects": [{"object": obj, "reference_point": {"latitude": point.y, "longitude": point.x}}],
            "sampling_points": [{**row.model_dump(mode="json"), "object": obj} for row in body.sampling_points],
            "crop_variety_no": variety, "collection_locations": [row.model_dump(mode="json") for row in body.collection_locations]}


def collection_points(context: dict, rule: dict, obj: dict) -> list[dict]:
    """预检、任务、日历共用逐采集项映射，历史快照不补造新关系。"""
    points = [row for row in context.get("sampling_points", ()) if row["object"] == obj]
    if "collection_locations" not in context:
        return points
    assigned = next((row for row in context["collection_locations"] if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"])), None)
    if assigned is None:
        raise ValueError("Collection item has no frozen location assignment")
    return [row for row in points if row["point_ref"] in assigned["point_refs"]]


def collection_collector(context: dict, rule: dict, point_ref: str | None) -> str | None:
    """按准确采集项与业务位置读取本次封存人员，不混入全局几何身份。"""
    item = next((row for row in context.get("collection_locations", ())
                 if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"])), None)
    if not item or not item.get("collectors"):
        return None
    person = next((row for row in item["collectors"] if row["point_ref"] == point_ref), None)
    if person is None:
        raise ValueError("Collection location has no frozen collector")
    return person["collector_ref"]


def collection_repeat(context: dict, rule: dict, point_ref: str | None) -> str | None:
    """复测意图来自已封存分派，录入端不能临时改成独立重复增加统计样本。"""
    item = next((row for row in context.get("collection_locations", ())
        if (row["item_code"], row["item_version"]) == (rule["item_code"], rule["item_version"])), None)
    if item is None:
        return None
    person = next((row for row in item.get("collectors", ()) if row["point_ref"] == point_ref), None)
    return person.get("repeat_ref") if person else None


def has_collection_scope(context: dict) -> bool:
    """直接业务快照与历史在线网关绑定均沿原采集/构表安全规则执行。"""
    return bool(context.get("business_selection") or context.get("business_binding"))


def collection_season(context: dict) -> tuple[date, date]:
    """日历和任务共用实际种植期锚点，不把执行窗口伪装成播种日期。"""
    if context.get("business_binding"):
        binding = context["business_binding"]
        return date.fromisoformat(binding["sowing_date"]), date.fromisoformat(binding["harvest_date"])
    selection = context["business_selection"]["selection"]
    return date.fromisoformat(selection["season_start"]), date.fromisoformat(selection["season_end"])


def aligned_collection_start(context: dict, first: date, start: date, interval: int, plan_start: date | None) -> date:
    """直接实施按已确认窗口起日重复，实际播种日期不能重设计划频率相位。"""
    anchor = plan_start if context.get("business_binding") and plan_start is not None else first
    return start + timedelta(days=(anchor - start).days % interval)
