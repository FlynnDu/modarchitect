# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:37
# @Author  : Codex
# @File    : shared_collection_adoption.py
"""读取受权执行投影，同事务从已有事实生成满足各自冻结合同的研究采用。"""

from copy import deepcopy
from datetime import date
from uuid import UUID

from sqlalchemy import select, insert, text
from ..collection_task_contracts import (
    CollectionSubmission,
    DateTaskObservation,
    _validate_records,
)
from ..collection_forms import RESULT_ENTRY
from ..collection_schedule import planned_growth_stage
from ..contracts.identifiers import identity_sha256, new_uuid7
from .shared_collection_tables import jobs, members, adoptions
from .shared_collection_locks import lock_descriptors
from ..point_readings import accepts_series
from .shared_observation_reader import job_observations


def _read_in(tx, job_id, person):
    """可信主体及稳定采集人同时限定作业；单研究票据不能扩大到人员日历。"""
    if getattr(tx.principal, "collector_ref", person) != person:
        raise LookupError("Collection job is outside this collector session")
    row = (
        tx.connection.execute(
            select(jobs).where(jobs.c.job_id == job_id, jobs.c.collector_ref == person)
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LookupError("Collection job was not found for this assignee")
    member_rows = []
    for projected in tx.connection.execute(
        text("SELECT payload FROM public.shared_job_execution_members(:job, :person)"),
        {"job": job_id, "person": person},
    ).scalars():
        member = dict(projected)
        for key in (
            "member_id",
            "study_id",
            "design_id",
            "design_version_id",
            "event_id",
            "task_id",
            "adoption_id",
        ):
            if member.get(key):
                member[key] = UUID(member[key])
        for key in ("start_date", "end_date", "business_date"):
            if member.get(key):
                member[key] = date.fromisoformat(member[key])
        member_rows.append(member)
    study_limit = getattr(tx.principal, "collection_study_id", None)
    if study_limit is not None and any(
        member["study_id"] != study_limit for member in member_rows
    ):
        raise LookupError(
            "A single-study session cannot manage a shared-person collection job"
        )
    return {
        **dict(row),
        "members": [
            {
                **dict(member),
                "eligible": member["event_status"]
                not in {"not_applicable", "superseded"}
                and member["application_status"] in {None, "active"},
            }
            for member in member_rows
        ],
    }


def _active_job(job):
    """不适用需求保留历史关系，不占用其他研究的实际待办窗口和履约。"""
    return {
        **job,
        "members": [member for member in job["members"] if member["eligible"]],
    }


def _prepare_adoptions(tx, job, originals):
    """观测有效与各研究需求满足分别验证；未到齐字段的研究继续待办。"""
    result = []
    has_series = any("series" in f for row in originals for f in row["source_fields"].values())
    for member in job["members"]:
        if member["task_id"] is None or member.get("adoption_id"):
            continue
        rule = member["rule_json"]
        if has_series and not accepts_series(rule):
            raise DesignConflict("Instrument series cannot be adopted under different aggregation rules")
        wanted = {item["field_code"] for item in rule["indicators"]}
        if any(not wanted <= row["measurements"].keys() for row in originals):
            continue
        task = {
            "task_id": member["task_id"],
            "study_id": member["study_id"],
            "scope": member["task_scope"],
            "business_date": member["business_date"],
        }
        context = member["stage_context"]
        records = [
            {
                **deepcopy(row["header_json"]),
                "measurements": {
                    code: row["measurements"][code] for code in sorted(wanted)
                },
            }
            for row in originals
        ]
        scope = task["scope"]
        body = CollectionSubmission(
            object=scope["object"],
            point_ref=scope["point_ref"],
            sample_ref=scope.get("sample_ref"),
            variety_no=scope["variety_no"],
            entry_format=RESULT_ENTRY,
            observations=tuple(
                DateTaskObservation.model_validate(row) for row in records
            ),
        )
        # 日期或阶段不适用只影响本研究采用，不回滚其他研究的有效事实。
        try:
            records = _validate_records(rule, task["business_date"], body)
        except ValueError:
            continue
        staged = [
            planned_growth_stage(
                context, rule, date.fromisoformat(record["observed_on"])
            )
            for record in records
        ]
        observed = task["scope"].get("growth_stage")
        if rule.get("growth_stages") and any(
            stage is None
            and not (
                date.fromisoformat(record["observed_on"]) == task["business_date"]
                and observed
                and observed.get("evidence_ref")
                and observed["code"] in rule["growth_stages"]["stage_codes"]
            )
            for record, stage in zip(records, staged)
        ):
            continue
        for record, original in zip(records, originals):
            actual = date.fromisoformat(record["observed_on"])
            stage = planned_growth_stage(context, rule, actual)
            if stage:
                record["planned_growth_stage"] = stage
            record.update(
                source_observation_id=str(original["observation_id"]),
                source_fields={
                    code: original["source_fields"][code] for code in sorted(wanted)
                },
            )
        result.append(
            {
                "task_id": task["task_id"],
                "study_id": member["study_id"],
                "member_id": member["member_id"],
                "submission_id": new_uuid7(),
                "request_sha256": identity_sha256(records),
                "manifest_json": {
                    "format": "shared_adoption_v1",
                    "records": [
                        {
                            "observation_id": str(row["observation_id"]),
                            "fields": sorted(wanted),
                            "header": {
                                key: value
                                for key, value in record.items()
                                if key
                                not in {
                                    "measurements",
                                    "source_observation_id",
                                    "source_fields",
                                }
                            },
                        }
                        for row, record in zip(originals, records)
                    ],
                },
            }
        )
    return result


def adopt_materialized_member(tx, member_id):
    """物化后回读准确来源并补采用，沿用同一验证器及唯一约束。"""
    row = (
        tx.connection.execute(
            select(jobs).join(members).where(members.c.member_id == member_id)
        )
        .mappings()
        .one()
    )
    lock_descriptors(
        tx,
        [
            (row["signature_json"], member["rule_json"], row["collector_ref"])
            for member in _read_in(tx, row["job_id"], row["collector_ref"])["members"]
        ],
    )
    job = _active_job(_read_in(tx, row["job_id"], row["collector_ref"]))
    originals = job_observations(tx, row["job_id"])
    if not originals:
        return
    rows = _prepare_adoptions(tx, job, originals)
    for adoption in rows:
        if originals[0].get("reuse_grant_id"):
            adoption["reuse_grant_id"] = originals[0]["reuse_grant_id"]
    if rows:
        tx.connection.execute(insert(adoptions), rows)
        from .manual_dispatch_store import sync_progress_summary_in

        sync_progress_summary_in(tx, [row["study_id"] for row in rows])
