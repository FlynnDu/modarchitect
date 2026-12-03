# -*- coding: utf-8 -*-
# @Time    : 2026/11/12 21:44
# @Author  : Codex
# @File    : contracts.py
"""定义采集范围、不可变来源快照及与研究数据的准确匹配规则。"""

from datetime import date, datetime, timezone, timedelta
from hashlib import sha256
from importlib.resources import files
from importlib.metadata import version
import json
import sys
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import Field, model_validator, model_serializer

from ..contracts.identifiers import identity_sha256
from ..contracts.model_center.components import Code, Contract
from ..runtime.contracts import ObjectReference, ObservationTable, Column
from ..contracts.research.variables import Finite
from .sentinel_indices import MIN_VALID_PIXELS


class ReferencePoint(Contract):
    """工作区声明的 WGS84 参考位置，不赋予企业地块资格。"""

    latitude: Annotated[float, Field(strict=True, ge=-90, le=90, allow_inf_nan=False)]
    longitude: Annotated[
        float, Field(strict=True, ge=-180, le=180, allow_inf_nan=False)
    ]


class ReferenceWindow(Contract):
    """采用静态资料的明确范围，不表示在这些日期测量过。"""

    start_date: date
    end_date: date

    @model_validator(mode="after")
    def ordered(self):
        """每个范围必须有序且有界。"""
        if not 0 <= (self.end_date - self.start_date).days < 5000:
            raise ValueError("Static reference window must contain between 1 and 5000 days")
        return self


class AcquisitionWindow(Contract):
    """限制准确研究对象、观察日期及采集需求。"""

    object: ObjectReference
    start_date: date
    end_date: date
    requirements: Annotated[tuple[Code, ...], Field(max_length=256)] = ()
    reference_windows: Annotated[tuple[ReferenceWindow, ...], Field(max_length=64)] = ()

    @model_validator(mode="after")
    def valid_window(self):
        """限制一次采集预算，拒绝倒序、重复需求及未来历史查询。"""
        if not 0 <= (self.end_date - self.start_date).days < 366:
            raise ValueError("Acquisition range must contain between 1 and 366 days")
        if len(set(self.requirements)) != len(self.requirements):
            raise ValueError("Acquisition requirements must be unique")
        if self.reference_windows:
            windows = self.reference_windows
            if (self.start_date != self.end_date or self.start_date != windows[0].start_date
                    or any(a.end_date >= b.start_date for a, b in zip(windows, windows[1:]))
                    or sum((w.end_date - w.start_date).days + 1 for w in windows) > 5000):
                raise ValueError("Static reference windows must be ordered, disjoint and bounded")
        return self

    @model_serializer(mode="wrap")
    def preserve_legacy(self, handler):
        """旧请求不增加空字段，保持其封存摘要。"""
        result = handler(self)
        if not self.reference_windows:
            result.pop("reference_windows", None)
        return result


class AcquisitionRequest(AcquisitionWindow):
    """采集适配器接收已冻结的参考位置和生成请求的准确修订。"""

    expected_revision: Annotated[int, Field(strict=True, ge=1)]
    reference_point: ReferencePoint


class StaticRecord(Contract):
    """一个无伪造业务日期的静态源值。"""

    column: Column
    value: Finite


class SourceSnapshot(Contract):
    """固定源绑定、标准记录和可复跑原始证据；只由可信采集回传。"""

    format: Literal["source_snapshot_v1", "static_source_snapshot_v2"] = "source_snapshot_v1"
    binding: dict
    adapter: dict
    request: AcquisitionRequest
    observations: ObservationTable | None = None
    static_record: StaticRecord | None = None
    support: dict
    quality: dict
    acquired_at: datetime
    evidence: Annotated[tuple[dict, ...], Field(min_length=1, max_length=4)]

    @model_validator(mode="after")
    def aware_acquisition(self):
        """获取时间必须带时区，不冒充提供方的历史可用时刻。"""
        if self.acquired_at.utcoffset() is None:
            raise ValueError("Source acquisition time requires a timezone")
        if self.format == "static_source_snapshot_v2":
            if (self.observations is not None or self.static_record is None
                    or not self.request.reference_windows or self.support.get("temporal_support") != "static"):
                raise ValueError("Static snapshot requires one reference record and explicit windows")
        elif self.observations is None or self.static_record is not None or self.request.reference_windows:
            raise ValueError("Legacy snapshots require dated observations without static reference windows")
        return self

    @model_serializer(mode="wrap")
    def preserve_legacy(self, handler):
        """历史快照序列化不增加新字段。"""
        result = handler(self)
        if self.static_record is None:
            result.pop("static_record", None)
        return result


def reference_days(windows: tuple[ReferenceWindow, ...] | list[dict]) -> list[str]:
    """来源投影与计划覆盖共用同一日期展开，受请求窗口预算约束。"""
    result = set()
    for raw in windows:
        window = raw if isinstance(raw, ReferenceWindow) else ReferenceWindow.model_validate(raw)
        result.update((window.start_date + timedelta(days=i)).isoformat()
                      for i in range((window.end_date - window.start_date).days + 1))
    if len(result) > 5000:
        raise ValueError("Static reference projection exceeds 5000 days")
    return sorted(result)


def source_table(snapshot: SourceSnapshot | dict, dates: set[str] | None = None) -> dict:
    """授权后调用的唯一静态投影；来源记录保持不变，窗口外不补值。"""
    snapshot = snapshot if isinstance(snapshot, SourceSnapshot) else SourceSnapshot.model_validate(snapshot)
    if snapshot.observations is not None:
        return snapshot.observations.model_dump(mode="json")
    record = snapshot.static_record
    days = reference_days(snapshot.request.reference_windows)
    if dates is not None:
        days = [day for day in days if day in dates]
    return {"columns": [record.column.model_dump(mode="json")], "rows": [
        {"object": snapshot.request.object.model_dump(mode="json"), "business_date": day,
         "values": {record.column.code: record.value}} for day in days], "source_sha256": []}


class SourceAdapter(Protocol):
    """厂商实现通过同一小接口取得资料，不承担研究训练或数据采用。"""

    def acquire(
        self, entry: dict, binding: dict, request: AcquisitionRequest
    ) -> SourceSnapshot:
        """读取固定来源并返回标准记录及原文，缺失或不相容时明确失败。"""
        ...


class AcquisitionDispatch(Contract):
    """调度仅传准确采集身份与单任务凭据。"""

    acquisition_id: UUID
    dispatch_token: Annotated[str, Field(min_length=32, max_length=128)]


def validate_co_observations(snapshots: list[SourceSnapshot], table: dict) -> None:
    """同一影像产品的波段必须来自相同对象日期的准确场景及网格，跨采集也核验。"""
    selected = {(identity_sha256(row["object"]), row["business_date"]) for row in table["rows"]}
    signatures = {}
    for snapshot in snapshots:
        if snapshot.support.get("temporal_support") != "scene_observation":
            continue
        group = snapshot.binding["source_system"]
        records = {record["business_date"]: record for record in snapshot.support["scene_records"]}
        for row in snapshot.observations.model_dump(mode="json")["rows"]:
            key = identity_sha256(row["object"]), row["business_date"]
            if key not in selected:
                continue
            record = {name: value for name,value in records[row["business_date"]].items() if name != "catalog_candidate"}
            signature = identity_sha256({"point": snapshot.support["requested_point"], "grid": snapshot.support["grid"], "scene": record})
            grouped = (group, *key)
            if grouped in signatures and signatures[grouped] != signature:
                raise ValueError("Co-observed bands require the same actual scene and reference grid")
            signatures[grouped] = signature


def match_snapshot(
    snapshot: SourceSnapshot, requirement: dict, table: dict, code: str
) -> None:
    """逐值核验实际来源，允许准确子集，不允许上传数值冒充或跨对象复用。"""
    if snapshot.binding != requirement["catalog_binding"]:
        raise ValueError("Source snapshot binding differs: %s" % code)
    source = source_table(snapshot, {row["business_date"] for row in table["rows"]})
    columns = {c["code"]: c for c in source["columns"]}
    actual = next(c for c in table["columns"] if c["code"] == code)
    if columns.get(code) != actual:
        raise ValueError("Source snapshot column differs: %s" % code)
    values = {
        (identity_sha256(r["object"]), r["business_date"]): r["values"][code]
        for r in source["rows"]
    }
    for row in table["rows"]:
        key = (identity_sha256(row["object"]), row["business_date"])
        if key not in values or values[key] != row["values"][code]:
            raise ValueError("Source snapshot record or value differs: %s" % code)


def match_snapshots(
    snapshots: list[SourceSnapshot], requirement: dict, table: dict, code: str
) -> None:
    """多个快照按完整对象和日期提供唯一覆盖；重叠、缺口和未使用证据均拒绝。"""
    if not snapshots:
        raise ValueError("Input data channel requires authorized source snapshots: %s" % code)
    actual = next(c for c in table["columns"] if c["code"] == code)
    indexed = {}
    for index, snapshot in enumerate(snapshots):
        if snapshot.binding != requirement["catalog_binding"]:
            raise ValueError("Source snapshot binding differs: %s" % code)
        source = source_table(snapshot, {row["business_date"] for row in table["rows"]})
        column = next((c for c in source["columns"] if c["code"] == code), None)
        if column != actual:
            raise ValueError("Source snapshot column differs: %s" % code)
        for row in source["rows"]:
            key = (identity_sha256(row["object"]), row["business_date"])
            if key in indexed:
                raise ValueError("Source snapshots overlap: %s" % code)
            indexed[key] = (index, row["values"][code])
    used = set()
    for row in table["rows"]:
        key = (identity_sha256(row["object"]), row["business_date"])
        value = indexed.get(key)
        if value is None or value[1] != row["values"][code]:
            raise ValueError("Source snapshot record or value differs: %s" % code)
        used.add(value[0])
    if used != set(range(len(snapshots))):
        raise ValueError("Source snapshots contain unused evidence: %s" % code)


def instant() -> datetime:
    """统一采用 UTC 获取时刻。"""
    return datetime.now(timezone.utc)


def source_registration(binding: dict) -> str | None:
    """只接受登记的准确来源；厂商替换通过追加登记而非研究流程分支。"""
    resource = files("modarchitect.contracts").joinpath("source-adapters-v1.json")
    envelope = json.loads(resource.read_text(encoding="utf-8"))
    if identity_sha256(envelope["payload"]) != envelope["sha256"]:
        raise ValueError("Source adapter registry checksum differs")
    identity = {
        key: binding[key]
        for key in ("kind", "code", "definition_version", "contract_sha256")
    }
    matches = [
        r["adapter"]
        for r in envelope["payload"]["bindings"]
        if r["binding"] == identity
    ]
    if len(matches) > 1:
        raise ValueError("Source adapter registration is ambiguous")
    return matches[0] if matches else None


def adapter_identity(code: str) -> dict:
    """获取与转换的准确实现摘要随任务封存，不接受客户端指定执行代码。"""
    modules = {"openmeteo_archive": "weather.py", "soilgrids_wcs": "soil.py", "sentinelhub_s2_l2a": "sentinel.py"}
    if code not in modules:
        raise ValueError("Source adapter is not installed")
    resources = files("modarchitect.input_sources")
    content = {
        name: sha256(resources.joinpath(name).read_bytes()).hexdigest()
        for name in (modules[code], "contracts.py", "transport.py")
    }
    if code == "sentinelhub_s2_l2a":
        for name in ("sentinel_scene.py", "sentinel_indices.py"):
            content[name] = sha256(resources.joinpath(name).read_bytes()).hexdigest()
    if code == "soilgrids_wcs":
        content["soil_files.py"] = sha256(resources.joinpath("soil_files.py").read_bytes()).hexdigest()
    content["settings.py"] = sha256(resources.joinpath("settings.py").read_bytes()).hexdigest()
    content["provider_settings"] = sha256(files("modarchitect.contracts").joinpath("source-provider-settings-v1.json").read_bytes()).hexdigest()
    dependencies = {
        name: version(name) for name in ("httpx", "pydantic", "pyproj", "rasterio")
    }
    runtime = {
        "python": ".".join(str(v) for v in sys.version_info[:3]),
        "dependencies": dependencies,
    }
    return {
        "code": code,
        "version": "1.2.0" if code == "soilgrids_wcs" else "1.0.0",
        "sha256": identity_sha256({"files": content, "runtime": runtime}),
        "runtime": runtime,
    }


def validate_snapshot(
    snapshot: SourceSnapshot, item: dict, request: AcquisitionRequest
) -> None:
    """在可信回传边界核对来源、对象、日期、质量及原始制品摘要。"""
    entry, binding = item["entry"], item["binding"]
    if (
        snapshot.binding != binding
        or snapshot.adapter != item["adapter"]
        or snapshot.request != request
    ):
        raise ValueError("Source snapshot identity differs from the sealed acquisition")
    expected_support = entry["source"]["definition"]["support"]
    if (
        snapshot.quality.get("complete") is not True
        or any(
            snapshot.support.get(k) != value for k, value in expected_support.items()
        )
        or snapshot.support.get("requested_point")
        != request.reference_point.model_dump()
    ):
        raise ValueError("Source snapshot support or quality is incomplete")
    variable = entry["variable"]
    static = snapshot.format == "static_source_snapshot_v2"
    if static and expected_support.get("temporal_support") != "static":
        raise ValueError("Dynamic sources cannot supply static records")
    columns = (snapshot.static_record.column,) if static else snapshot.observations.columns
    if len(columns) != 1 or columns[0].model_dump() != {
        "code": variable["code"],
        "name": variable["name"],
        "unit": variable["unit"],
        "value_kind": "estimated",
    }:
        raise ValueError("Source snapshot columns differ from the exact source")
    expected = 1 if static else (request.end_date - request.start_date).days + 1
    scene_dates = expected_support.get("temporal_support") == "scene_observation"
    count = 1 if static else len(snapshot.observations.rows)
    if (not scene_dates and count != expected) or (scene_dates and not 1 <= count <= expected):
        raise ValueError("Source snapshot date coverage is incomplete")
    dates = {request.start_date} if static else set()
    for row in (() if static else snapshot.observations.rows):
        if (
            row.object != request.object
            or not request.start_date <= row.business_date <= request.end_date
        ):
            raise ValueError("Source snapshot object or date range differs")
        dates.add(row.business_date)
    if len(dates) != (count if scene_dates else expected):
        raise ValueError("Source snapshot dates are not unique")
    if scene_dates:
        records = snapshot.support.get("scene_records", [])
        if snapshot.quality.get("coverage") != "actual_clear_scene_dates" or {r.get("business_date") for r in records} != {day.isoformat() for day in dates} or len(records) != count:
            raise ValueError("Sentinel sparse dates require exact scene evidence")
        if expected_support.get("spatial_support") == "reference_neighborhood_3x3":
            field = entry["source"]["definition"]["field_code"]
            fractions = snapshot.quality.get("valid_pixel_fraction", {})
            if snapshot.quality.get("spatial_aggregation") != binding["selectors"]["spatial_aggregation"]:
                raise ValueError("Sentinel spatial aggregation differs from the adopted binding")
            for record in records:
                pixels = record.get("valid_pixel_counts", {}).get(field)
                if (type(pixels) is not int or not MIN_VALID_PIXELS <= pixels <= 9 or record.get("total_pixels") != 9
                        or fractions.get(record["business_date"]) != pixels / 9):
                    raise ValueError("Sentinel neighborhood requires verified effective pixel coverage")
    for evidence in snapshot.evidence:
        try:
            from .transport import evidence_body

            evidence_body(evidence)
        except (KeyError, TypeError) as exc:
            raise ValueError("Source evidence is incomplete") from exc


def validate_acquisition_result(
    payload: dict, result: list[dict]
) -> list[SourceSnapshot]:
    """回传必须逐项对应封存需求，禁止多送、漏送或替换准确制品。"""
    request = AcquisitionRequest.model_validate(payload["request"])
    if not isinstance(result, list) or len(result) != len(payload["items"]):
        raise ValueError("Acquisition results differ from the sealed requirements")
    snapshots = [SourceSnapshot.model_validate(raw) for raw in result]
    for snapshot, item in zip(snapshots, payload["items"], strict=True):
        validate_snapshot(snapshot, item, request)
    return snapshots
