# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:20
# @Author  : Antigravity
# @File    : asset_observations.py
"""接收线上业务侧 Outbox 推送的多源农学观测资产并幂等入库。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .api_auth import require_key
from .contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from .contracts.identifiers import identity_sha256
from .persistence.asset_sync_store import AssetSyncConflict, upsert_asset_observation

router = APIRouter(prefix="/api/v1/research", tags=["research-asset-sync"])


class AssetObservationItem(BaseModel):
    """单条多源农学观测资产入湖契约。"""

    model_config = ConfigDict(extra="forbid")

    company_source: str = Field(min_length=1, max_length=128)
    company_id: int = Field(gt=0)
    entity_id: int = Field(default=0, ge=0)
    entity_info_id: int = Field(default=0, ge=0)
    dept_id: int = Field(default=0, ge=0)
    site_id: int = Field(gt=0)
    season_ref: str = Field(default="", max_length=64)
    crop_code: str = Field(min_length=1, max_length=96)
    crop_variety_no: str = Field(default="", max_length=128)
    unit_kind: str = Field(min_length=1, max_length=32)
    point_ref: str = Field(default="", max_length=128)
    sample_ref: str = Field(default="", max_length=128)
    item_code: str = Field(min_length=1, max_length=128)
    item_version: str = Field(default="", max_length=64)
    form_code: str = Field(default="", max_length=128)
    form_version: str = Field(default="", max_length=64)
    observed_on: date
    observed_at: datetime | None = None
    available_at: datetime | None = None
    sampler_id: str = Field(default="", max_length=128)
    operator_id: int = Field(default=0, ge=0)
    source_channel: Literal["manual", "weather", "soil", "satellite", "iot", "third_party"] = "manual"
    source_system: str = Field(default="service-agentp", min_length=1, max_length=64)
    source_record_id: str = Field(min_length=1, max_length=128)
    revision: int = Field(default=1, ge=1)
    void_reason: str = Field(default="", max_length=128)
    measurements: dict[str, Any] = Field(default_factory=dict)
    source_record_sha256: str | None = Field(default=None, min_length=64, max_length=64)

    @field_validator("measurements")
    @classmethod
    def _non_empty_measurements(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("measurements must contain at least one field")
        return value


class AssetObservationBatchRequest(BaseModel):
    """批量入湖请求（1~100 条），按企业事务绑定 RLS 落库。"""

    model_config = ConfigDict(extra="forbid")

    records: list[AssetObservationItem] = Field(min_length=1, max_length=100)


def _record_digest(item: AssetObservationItem) -> str:
    """计算或校验稳定观测摘要，确保重放一致性。"""
    if item.source_record_sha256:
        return item.source_record_sha256.lower()
    canonical = {
        "company_source": item.company_source,
        "company_id": item.company_id,
        "entity_info_id": item.entity_info_id,
        "site_id": item.site_id,
        "crop_code": item.crop_code,
        "unit_kind": item.unit_kind,
        "point_ref": item.point_ref,
        "sample_ref": item.sample_ref,
        "item_code": item.item_code,
        "item_version": item.item_version,
        "observed_on": item.observed_on.isoformat(),
        "source_channel": item.source_channel,
        "source_system": item.source_system,
        "source_record_id": item.source_record_id,
        "revision": item.revision,
        "void_reason": item.void_reason,
        "measurements": item.measurements,
    }
    return identity_sha256(canonical)


def _principal_for(company_source: str, company_id: int) -> VerifiedPrincipal:
    """为受 API Key 校验的同步入湖请求构造短生命期企业主体。"""
    now = datetime.now(timezone.utc)
    return VerifiedPrincipal(
        company=CompanyIdentity(source=company_source, company_id=company_id),
        subject="sync:service-agentp",
        audience="modarchitect:asset-sync",
        policy_revision="asset-sync-v1",
        verified_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
    )


@router.post("/asset-observations", dependencies=[Depends(require_key)])
def ingest_asset_observations(
    body: AssetObservationBatchRequest,
    request: Request,
) -> dict[str, Any]:
    """幂等接收多源观测资产批次，支持同企业事务原子写入与摘要冲突检测。"""
    design_service = request.app.state.design_service
    if design_service is None:
        raise HTTPException(503, "Research storage is not configured")
    store = design_service.store

    grouped: dict[tuple[str, int], list[tuple[int, AssetObservationItem]]] = {}
    for idx, item in enumerate(body.records):
        grouped.setdefault((item.company_source, item.company_id), []).append((idx, item))

    results: list[dict[str, Any] | None] = [None] * len(body.records)
    for (company_source, company_id), items in grouped.items():
        principal = _principal_for(company_source, company_id)
        with store.transaction(principal) as tx:
            for idx, item in items:
                digest = _record_digest(item)
                obs_id, outcome = upsert_asset_observation(
                    tx.connection,
                    {
                        "company_source": item.company_source,
                        "company_id": item.company_id,
                        "entity_id": item.entity_id,
                        "entity_info_id": item.entity_info_id,
                        "dept_id": item.dept_id,
                        "site_id": item.site_id,
                        "season_ref": item.season_ref,
                        "crop_code": item.crop_code,
                        "crop_variety_no": item.crop_variety_no,
                        "unit_kind": item.unit_kind,
                        "point_ref": item.point_ref,
                        "sample_ref": item.sample_ref,
                        "item_code": item.item_code,
                        "item_version": item.item_version,
                        "form_code": item.form_code,
                        "form_version": item.form_version,
                        "observed_on": item.observed_on,
                        "observed_at": item.observed_at,
                        "available_at": item.available_at,
                        "sampler_id": item.sampler_id,
                        "operator_id": item.operator_id,
                        "source_channel": item.source_channel,
                        "source_system": item.source_system,
                        "source_record_id": item.source_record_id,
                        "revision": item.revision,
                        "void_reason": item.void_reason,
                        "measurements_json": item.measurements,
                        "source_record_sha256": digest,
                    },
                )
                results[idx] = {
                    "observation_id": str(obs_id),
                    "source_record_id": item.source_record_id,
                    "revision": item.revision,
                    "status": outcome,
                    "source_record_sha256": digest,
                }
    return {
        "accepted": len(results),
        "results": results,
    }
