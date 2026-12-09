# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:27
# @Author  : Codex
# @File    : existing_observations.py
"""同人历史观测的明确采用，满足新需求时不复制事实或冒充新采集。"""

from typing import Annotated
from uuid import UUID

from pydantic import Field
from sqlalchemy import insert, select

from .contracts.identifiers import identity_sha256, new_uuid7
from .contracts.model_center.components import Contract
from .persistence.base import DesignConflict
from .persistence.shared_collection_registration import lock_descriptors
from .persistence.shared_collection_tables import (
    adoptions,
    captures,
    jobs,
    observations,
    reuse_grants,
)
from .persistence.shared_observation_reader import job_observations
from .shared_collection import (
    _active_job,
    _prepare_adoptions,
    _read_in,
    _view_in,
    validate_job_research,
)
from .shared_collection_rules import common_window, field_contracts


class ExistingObservationAdoption(Contract):
    """准确确认两个表单修订；原字段及成员由服务端全量核对，不由客户端跳选。"""

    source_job_id: UUID
    revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    source_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def prepare_reuse(tx, target, source):
    """只采用同次准确事实，首次不支持链式、跨人员、部分混合或新旧样本拼接。"""
    if (
        target["job_id"] == source["job_id"]
        or target["physical_sha256"] != source["physical_sha256"]
        or target["collector_ref"] != source["collector_ref"]
    ):
        raise ValueError(
            "Existing observations require the same assignee and exact physical/method scope"
        )
    if (
        job_observations(tx, target["job_id"])
        or tx.connection.execute(
            select(captures.c.capture_id)
            .where(captures.c.job_id == target["job_id"])
            .limit(1)
        ).first()
        is not None
    ):
        raise ValueError(
            "Existing-data adoption cannot mix with a started target collection occurrence"
        )
    target = _active_job(target)
    if not target["members"] or not any(
        member["task_id"] is not None for member in target["members"]
    ):
        raise ValueError(
            "Every applicable target requirement must be qualified and issued before existing-data adoption"
        )
    source_fields = {}
    for member in source["members"]:
        source_fields.update(field_contracts(member["rule_json"]))
    for member in target["members"]:
        if any(
            source_fields.get(code) != digest
            for code, digest in field_contracts(member["rule_json"]).items()
        ):
            raise ValueError(
                "Existing observation fields use a different exact scientific contract"
            )
    originals = job_observations(tx, source["job_id"], include_reuse=False)
    wanted = {
        item["field_code"]
        for member in target["members"]
        for item in member["rule_json"]["indicators"]
    }
    if not originals or any(
        not wanted <= row["measurements"].keys() for row in originals
    ):
        raise ValueError(
            "Existing observations do not fully cover the target measurement requirements"
        )
    rows = _prepare_adoptions(tx, target, originals)
    if len(rows) != sum(member["task_id"] is not None for member in target["members"]):
        raise ValueError(
            "Existing observations cannot satisfy every applicable target requirement"
        )
    return originals, rows, wanted


class ExistingObservations:
    """企业与人员授权内追加准确来源采用，私有工作区保留主体隔离。"""

    def __init__(self, shared):
        """沿已有共享服务装配，无另一套目录或实际采集执行器。"""
        self.shared = shared
        self.store = shared.store

    def candidates(self, owner, person, job_id):
        """仅列有直接原观测且能完整满足新需求的候选，候选并非自动授权采用。"""
        with self.store.transaction(owner) as tx:
            target = _read_in(tx, job_id, person)
            active = _active_job(target)
            if not active["members"]:
                return {"items": [], "has_more_candidates": False}
            window = common_window(active["members"])
            found = (
                tx.connection.execute(
                    select(jobs.c.job_id)
                    .where(
                        jobs.c.physical_sha256 == target["physical_sha256"],
                        jobs.c.collector_ref == person,
                        jobs.c.job_id != job_id,
                        jobs.c.job_id.in_(
                            select(observations.c.job_id).where(
                                observations.c.observed_on.between(
                                    window["start_date"], window["end_date"]
                                )
                            )
                        ),
                    )
                    .order_by(jobs.c.job_id.desc())
                    .limit(21)
                )
                .scalars()
                .all()
            )
            result = []
            for identity in found[:20]:
                source = _read_in(tx, identity, person)
                try:
                    originals, _, wanted = prepare_reuse(tx, target, source)
                except DesignConflict:
                    raise
                except ValueError:
                    continue
                view = _view_in(tx, source)
                result.append(
                    {
                        "job_id": identity,
                        "revision_sha256": view["revision_sha256"],
                        "observation_ids": [row["observation_id"] for row in originals],
                        "observed_dates": sorted(
                            {row["observed_on"].isoformat() for row in originals}
                        ),
                        "fields": sorted(wanted),
                    }
                )
        return {"items": result, "has_more_candidates": len(found) > 20}

    def adopt(self, owner, person, job_id, key, body):
        """当前需求与原事实均重新核权，同一事务授权、采用及回执；不新增数值行。"""
        digest = identity_sha256(body.model_dump(mode="json"))
        with self.store.transaction(owner) as tx:
            target, source = (
                _read_in(tx, job_id, person),
                _read_in(tx, body.source_job_id, person),
            )
        for job in (target, source):
            validate_job_research(self.shared.studies, owner, job)
        with self.store.transaction(owner) as tx:
            lock_descriptors(
                tx,
                [(target["signature_json"], target["members"][0]["rule_json"], person)],
            )
            previous = (
                tx.connection.execute(
                    select(reuse_grants).where(reuse_grants.c.target_job_id == job_id)
                )
                .mappings()
                .one_or_none()
            )
            if previous is not None:
                if (
                    previous["request_key"] != key
                    or previous["request_sha256"] != digest
                ):
                    raise DesignConflict(
                        "Existing-data request differs from its frozen adoption grant"
                    )
                job_observations(tx, job_id)
                for row in previous["manifest_json"]["receipt"]["adoptions"]:
                    if not any(
                        str(member["task_id"]) == row["task_id"]
                        and member.get("adoption_id")
                        for member in _read_in(tx, job_id, person)["members"]
                    ):
                        raise DesignConflict(
                            "Existing-data grant lost its research adoption"
                        )
                return previous["manifest_json"]["receipt"]
            target, source = (
                _read_in(tx, job_id, person),
                _read_in(tx, body.source_job_id, person),
            )
            if (
                _view_in(tx, target)["revision_sha256"] != body.revision_sha256
                or _view_in(tx, source)["revision_sha256"]
                != body.source_revision_sha256
            ):
                raise DesignConflict(
                    "Existing observations or target requirements changed; reload both exact revisions"
                )
            originals, rows, wanted = prepare_reuse(tx, target, source)
            grant_id = new_uuid7()
            receipt = {
                "grant_id": str(grant_id),
                "job_id": str(job_id),
                "source_job_id": str(body.source_job_id),
                "performed_new_collection": False,
                "status": "adopted"
                if len(rows) == len(_active_job(target)["members"])
                else "partial",
                "observation_ids": [str(row["observation_id"]) for row in originals],
                "adoptions": [
                    {
                        key: str(row[key])
                        for key in ("study_id", "task_id", "submission_id")
                    }
                    for row in rows
                ],
            }
            tx.connection.execute(
                insert(reuse_grants).values(
                    grant_id=grant_id,
                    target_job_id=job_id,
                    source_job_id=body.source_job_id,
                    request_key=key,
                    request_sha256=digest,
                    manifest_json={
                        "format": "shared_reuse_grant_v1",
                        "receipt": receipt,
                        "observation_ids": receipt["observation_ids"],
                        "fields": sorted(wanted),
                        "target_revision_sha256": body.revision_sha256,
                        "source_revision_sha256": body.source_revision_sha256,
                    },
                )
            )
            for row in rows:
                row["reuse_grant_id"] = grant_id
                row["manifest_json"]["adoption_kind"] = "existing_observation"
            tx.connection.execute(insert(adoptions), rows)
            return receipt
