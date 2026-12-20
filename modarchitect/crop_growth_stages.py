# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 21:37
# @Author  : Codex
# @File    : crop_growth_stages.py
"""从 MLGrowth 读取经审核的作物田间阶段和准确模板版本。"""

from typing import Annotated, Literal
import os

import httpx
from pydantic import Field, computed_field, model_serializer, model_validator, HttpUrl

from .contracts.model_center.components import Code, Contract, Text
from .contracts.research.collection_settings import StageDigest
from .contracts.identifiers import identity_sha256


def is_tuber_formation(bbch_code: str | None) -> bool:
    """马铃薯 BBCH 40–49 是目录中已确认的块茎形成阶段。"""
    return (bbch_code or "").startswith("4")


class CropObservationStage(Contract):
    """一个带稳定代码的作物田间阶段。"""

    code: Code
    name: Text
    bbch_code: Annotated[str, Field(pattern=r"^[0-9]{2}$")] | None = None
    bbch_end_code: Annotated[str, Field(pattern=r"^[0-9]{2}$")] | None = None
    description: Text | None = None
    applicability: Text | None = None
    kind: Literal["phenological", "reference_phase", "management_event"] | None = None
    basis: Literal["specific", "general"] | None = None
    source_ref: Text | None = None

    @model_serializer(mode="wrap")
    def keep_existing_stage_format(self, handler) -> dict:
        """没有新规程元数据的旧阶段维持原响应格式。"""
        return {
            key: value
            for key, value in handler(self).items()
            if value is not None or key == "bbch_code"
        }

    @model_validator(mode="after")
    def scientific_stage(self):
        """拒绝倒置分期及把管理事件伪装为形态观察代码。"""
        if self.bbch_end_code and (
            not self.bbch_code or self.bbch_end_code < self.bbch_code
        ):
            raise ValueError("Invalid BBCH stage range")
        if self.kind in {"management_event", "reference_phase"} and self.bbch_code:
            raise ValueError(
                "Reference phases and events do not declare BBCH morphology codes"
            )
        return self


class GrowthStageSource(Contract):
    """向页面公开标准目录出处及采用范围。"""

    code: Code
    title: Text
    url: HttpUrl | None
    scope: Text


class CropGrowthStages(Contract):
    """始终区分阶段目录已审核、待补证据和上游暂不可用。"""

    crop_code: Code
    status: Literal["approved", "pending_evidence", "unavailable"]
    template_version: Text | None = None
    template_sha256: StageDigest | None = None
    items: tuple[CropObservationStage, ...] = ()
    note: Text | None = None
    sources: tuple[GrowthStageSource, ...] = ()

    @model_validator(mode="after")
    def check_source_references(self):
        """带规程出处的新阶段必须引用本次目录交付的来源。"""
        codes = {source.code for source in self.sources}
        if len(codes) != len(self.sources) or any(
            item.source_ref and item.source_ref not in codes for item in self.items
        ):
            raise ValueError("Invalid growth-stage source reference")
        return self

    @model_serializer(mode="wrap")
    def keep_existing_catalog_format(self, handler) -> dict:
        """旧上游未提供来源说明时不改变原协议响应。"""
        result = handler(self)
        if self.note is None:
            result.pop("note", None)
        if not self.sources:
            result.pop("sources", None)
        return result

    @computed_field
    @property
    def potato_tuber_formation_codes(self) -> tuple[str, ...]:
        """BBCH 马铃薯 40–49 明确观察新生块茎，其他尺度阶段需另核规程。"""
        if self.crop_code != "potato":
            return ()
        return tuple(
            stage.code
            for stage in self.items
            if is_tuber_formation(stage.bbch_code)
        )


def growth_stages_from_template(template: dict, crop_code: str) -> CropGrowthStages:
    """按准确上游合同投影；新版须逐用途与阶段核验采集资格。"""
    if template["crop_code"] != crop_code:
        raise ValueError("MLGrowth returned a different crop")
    stages = template["stages"]
    status = stages["crop_observation_stages_status"]
    rows = stages["crop_observation_stages"]
    sources = stages.get("crop_observation_stage_sources", ())
    approved = status == "approved"
    if "domain_catalog_version" in template:
        content = {key: value for key, value in template.items() if key != "template_sha256"}
        if identity_sha256(content) != template["template_sha256"]:
            raise ValueError("MLGrowth template checksum differs")
        profile = template["production_profile"]
        approved = (
            status == profile["stage_review_status"] == "reviewed_specific"
            and profile["collection_eligible"] is True
            and profile["code"] == template["profile_code"]
            and len(profile["cycles"]) == 1
            and bool(rows)
            and all(row.get("collection_allowed") is True and (
                row.get("review_status") == "reviewed"
                or (row.get("review_status") == "reference_only"
                    and row.get("kind") in {"reference_phase", "management_event"})
            ) for row in rows)
        )
        if approved:
            refs = {row["source_ref"] for row in rows}
            sources = [{"code": code, "title": template["domain_sources"][code]["title"],
                        "url": template["domain_sources"][code].get("url"),
                        "scope": template["domain_sources"][code].get("scope", "作物阶段定义来源")}
                       for code in sorted(refs)]
            rows = [{key: value for key, value in row.items() if key in CropObservationStage.model_fields}
                    for row in rows]
    items = tuple(CropObservationStage.model_validate(row) for row in rows) if approved else ()
    if len({item.code for item in items}) != len(items):
        raise ValueError("MLGrowth returned duplicate stage codes")
    return CropGrowthStages(
        crop_code=crop_code, status="approved" if items else "pending_evidence",
        template_version=template["template_version"], template_sha256=template["template_sha256"],
        items=items, note=stages.get("crop_observation_stages_note"),
        sources=tuple(GrowthStageSource.model_validate(item) for item in sources),
    )


def read_crop_growth_stages(crop_code: str) -> CropGrowthStages:
    """读取同作物品种模板，严格区分观测阶段与 DVS 参考点。"""
    base = os.getenv(
        "MODARCHITECT_MLGROWTH_URL", "https://api.sumfen.com/mlgrowth"
    ).rstrip("/")
    url = base + "/api/crops/%s/variety-template" % crop_code
    try:
        response = httpx.get(url, timeout=5)
        if response.status_code == 404:
            return CropGrowthStages(crop_code=crop_code, status="pending_evidence")
        response.raise_for_status()
        return growth_stages_from_template(response.json(), crop_code)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return CropGrowthStages(crop_code=crop_code, status="unavailable")
