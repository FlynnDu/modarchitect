# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:28
# @Author  : Codex
# @File    : shared_collection.py
"""人员全部研究共用作业与一次观测提交，研究按各自准确合同分别采用。"""

from copy import deepcopy
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field
from sqlalchemy import Date, cast, column, func, insert, select, true
from sqlalchemy.dialects.postgresql import JSONB

from .collection_forms import RESULT_ENTRY, entry_form
from .collection_tasks import (
    CollectionSubmission,
    DateTaskObservation,
    _validate_records,
)
from .contracts.identifiers import identity_sha256, new_uuid7
from .contracts.model_center.components import Contract
from .persistence.base import DesignConflict
from .point_readings import PointReadings
from .persistence.shared_readings import insert_readings
from .persistence.shared_collection_registration import (
    claim_tuber_receipt,
    lock_descriptors,
    lock_identity,
    work_subject,
)
from .persistence.shared_collection_tables import (
    RESULT_TABLES,
    adoptions,
    captures,
    field_refs,
    jobs,
    members,
    observations,
    task_links,
)
from .persistence.shared_observation_reader import (
    adopted_task,
    job_observations,
    job_observations_batch,
)
from .shared_collection_rules import common_window, geometry_identity, specimen_key
from .persistence.shared_collection_adoption import (
    _read_in as _read_in,
    _active_job as _active_job,
    _prepare_adoptions as _prepare_adoptions,
)


class SharedCollectionSubmission(Contract):
    """新版最终值协议允许完整测量字段子集，原始依赖闭包保持旧协议。"""

    format: Literal["shared_indicator_results_v1"] = "shared_indicator_results_v1"
    revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    observations: Annotated[
        tuple[DateTaskObservation, ...], Field(min_length=1, max_length=200)
    ]


def _form(job):
    """表单只显示准确字段并集；不把两个样本或两种规程的同名指标混为一个值。"""
    fields, quality = {}, []
    for member in job["members"]:
        form = entry_form(member["rule_json"], RESULT_ENTRY)
        fields.update(form["fields"])
        for rule in form["validation_rules"]:
            if rule not in quality:
                quality.append(rule)
    value = {
        "entry_format": RESULT_ENTRY,
        "fields": fields,
        "calculations": {},
        "validation_rules": quality,
    }
    return {**value, "sha256": identity_sha256(value)}


def _view_in(tx, job, *, originals=None):
    """从采用与原字段推导真实进度，人员履约不使用另一个可漂移状态字段。"""
    if originals is None:
        originals = job_observations(tx, job["job_id"])
    active = _active_job(job)
    completed = {
        member["member_id"] for member in job["members"] if member.get("adoption_id")
    }
    window = {
        key: day.isoformat()
        for key, day in common_window(active["members"] or job["members"]).items()
    }
    revision = identity_sha256(
        {
            "job_id": str(job["job_id"]),
            "members": [
                {
                    "member_id": str(member["member_id"]),
                    "task_id": str(member["task_id"]) if member["task_id"] else None,
                    "rule": identity_sha256(member["rule_json"]),
                }
                for member in job["members"]
            ],
            "eligibility": [
                [str(member["member_id"]), member["eligible"]]
                for member in job["members"]
            ],
            "originals": [
                [str(row["observation_id"]), sorted(row["measurements"])]
                for row in originals
            ],
        }
    )
    leader = (active["members"] or job["members"])[0]
    signature = job["signature_json"]
    return {
        "job_id": job["job_id"],
        "collector_ref": job["collector_ref"],
        "window": window,
        "field_name": leader["field_name"],
        "scope": signature,
        "physical_scope": {
            **signature["business_context"],
            "object": signature["object"],
            "crop_variety_no": signature["crop_variety_no"],
            "field_name": leader["field_name"],
            "point_ref": signature["point_ref"],
            "point_name": leader["point_name"],
            "sample_ref": signature["sample_ref"],
            "repeat_ref": signature["repeat_ref"],
            "geometry": geometry_identity(signature.get("geometry")),
            "profile_code": signature["profile_code"],
            "unit_kind": signature["unit_kind"],
            "display_name": leader["rule_json"]["display_name"],
        },
        "revision_sha256": revision,
        "form": _form(active if active["members"] else job),
        "status": "not_applicable"
        if not active["members"]
        else ("adopted" if any(row.get("reused") for row in originals) else "completed")
        if all(
            member["task_id"] is not None and member["member_id"] in completed
            for member in active["members"]
        )
        else "partial"
        if originals
        else "pending",
        "members": [
            {
                "study_id": member["study_id"],
                "design_id": member["design_id"],
                "design_version_id": member["design_version_id"],
                "member_id": member["member_id"],
                "task_id": member["task_id"],
                "rule_code": member["rule_code"],
                "research_name": member["research_name"],
                "required_fields": sorted(
                    item["field_code"] for item in member["rule_json"]["indicators"]
                ),
                "status": "completed"
                if member["member_id"] in completed
                else "not_applicable"
                if not member["eligible"]
                else "pending",
            }
            for member in job["members"]
        ],
        "observations": [
            {
                "observation_id": row["observation_id"],
                **row["header_json"],
                "measurements": row["measurements"],
                "source_fields": row["source_fields"],
                "source_job_id": row["job_id"],
            }
            for row in originals
        ],
    }


def _validate_partial(job, records):
    """只在新版最终值协议允许完整字段子集，每条仍走原科学/单位/日期验证器。"""
    supplied = {frozenset(row.measurements) for row in records}
    if len(supplied) != 1:
        raise ValueError(
            "A partial collection command must provide the same complete measurement fields for each record"
        )
    fields = set(next(iter(supplied)))
    union = {
        item["field_code"]: item
        for member in job["members"]
        for item in member["rule_json"]["indicators"]
    }
    if not fields <= union.keys():
        raise ValueError(
            "Collection command contains a field outside the frozen job contract"
        )
    base = deepcopy(job["members"][0]["rule_json"])
    base["indicators"] = [union[code] for code in sorted(fields)]
    form = _form(job)
    base["form_contract"] = {**form, "sha256": form["sha256"]}
    window = common_window(job["members"])
    base.update(
        window_start=window["start_date"].isoformat(),
        window_end=window["end_date"].isoformat(),
        execution_windows=None,
        completion_window={
            "duration_days": (window["end_date"] - window["start_date"]).days + 1
        },
    )
    scope = job["signature_json"]
    submission = CollectionSubmission(
        object=scope["object"],
        point_ref=scope["point_ref"],
        sample_ref=scope["sample_ref"],
        variety_no=scope["crop_variety_no"],
        entry_format=RESULT_ENTRY,
        observations=records,
    )
    return _validate_records(base, window["start_date"], submission)


def _prepare_originals(tx, job, validated):
    """首次明确观测成员集合，后补字段必须引用同一实际记录/日期/状态，不静默拼时点。"""
    existing = {row["record_ref"]: row for row in job_observations(tx, job["job_id"])}
    if existing and set(existing) != {row["record_ref"] for row in validated}:
        raise DesignConflict(
            "Started job has a fixed observation set; an independent repeat needs a separate assignment"
        )
    prepared = []
    for record in validated:
        header = {
            key: deepcopy(value)
            for key, value in record.items()
            if key not in {"measurements", "entry_format", "entry_contract_sha256"}
        }
        old = existing.get(record["record_ref"])
        if old is not None and header != old["header_json"]:
            raise DesignConflict(
                "Additional fields must retain the exact actual observation date and context"
            )
        row = (
            deepcopy(old)
            if old
            else {
                "observation_id": new_uuid7(),
                "job_id": job["job_id"],
                "record_ref": record["record_ref"],
                "observed_on": date.fromisoformat(record["observed_on"]),
                "header_json": header,
                "measurements": {},
                "source_fields": {},
            }
        )
        row["new_observation"] = old is None
        row["new_fields"] = {}
        for code, value in record["measurements"].items():
            if code in row["measurements"] and row["measurements"][code] != value:
                raise DesignConflict(
                    "An accepted original measurement cannot be overwritten"
                )
            if code not in row["measurements"]:
                row["new_fields"][code] = value
                row["measurements"][code] = value
        prepared.append(row)
    return prepared


def persist_submission(tx, job, person, key, body, *, preview=False):
    """整个采集命令、类型化事实、采用和履约一次提交；技术失败全部回滚。"""
    digest = identity_sha256(body.model_dump(mode="json"))
    signature = job["signature_json"]
    specimens = {
        specimen_key(signature, member["rule_json"], tx.principal)
        for member in job["members"]
    }
    if len(specimens) != 1:
        raise DesignConflict(
            "A physical job cannot mix destructive and non-destructive collection"
        )
    specimen = specimens.pop()
    lock_identity(
        tx,
        [str(job["resource_scope_id"]), "specimen", specimen]
        if specimen
        else [
            str(job["resource_scope_id"]),
            work_subject(tx.principal),
            person,
            job["physical_sha256"],
        ],
    )
    previous = (
        tx.connection.execute(
            select(captures).where(
                captures.c.job_id == job["job_id"], captures.c.request_key == key
            )
        )
        .mappings()
        .one_or_none()
    )
    if previous is not None:
        if previous["request_sha256"] != digest:
            raise DesignConflict(
                "Collection command key already refers to different original inputs"
            )
        # 重放也核类型列及采用完整性，不用JSON假成功掩盖丢失原数据。
        job_observations(tx, job["job_id"])
        for entry in previous["manifest_json"]["receipt"]["adoptions"]:
            if not any(
                str(member["task_id"]) == entry["task_id"] and member.get("adoption_id")
                for member in _read_in(tx, job["job_id"], person)["members"]
            ):
                raise DesignConflict("Collection command lost its adoption evidence")
        return previous["manifest_json"]["receipt"]
    job = _read_in(tx, job["job_id"], person)
    view = _view_in(tx, job)
    if view["revision_sha256"] != body.revision_sha256:
        raise DesignConflict("Collection job changed; reload the current assignee form")
    if view["status"] in {"completed", "adopted"}:
        raise DesignConflict("Collection job is already completed")
    job = _active_job(job)
    if not job["members"]:
        raise ValueError(
            "Collection job currently has no applicable research requirement"
        )
    if not any(member["task_id"] for member in job["members"]):
        raise ValueError("Collection job has no qualified issued task yet")
    series = None
    if isinstance(body, PointReadings):
        if view["status"] != "pending":
            raise DesignConflict("Instrument readings require an unstarted job")
        samples, series = body.prepare(job)
        # 保留日均观测，最小和最大值只经过同一表单的单位、范围和日期校验。
        validated, *_ = [_validate_partial(job, (sample,)) for sample in samples]
    else:
        validated = _validate_partial(job, body.observations)
    originals = _prepare_originals(tx, job, validated)
    if specimen and signature.get("item_code") == "manual_potato_tuber_harvest":
        claim_tuber_receipt(tx, job, specimen, preview=preview)
    capture_id = new_uuid7()
    profile = signature["profile_code"]
    for row in originals:
        row["result_id"] = new_uuid7() if row["new_fields"] else None
        if series:
            series["result_id"] = str(row["result_id"])
        for code, value in row["new_fields"].items():
            row["source_fields"][code] = {
                "result_id": str(row["result_id"]),
                "capture_id": str(capture_id),
                "profile_code": profile,
                "field_code": code,
                "value_sha256": identity_sha256(value),
                **({"series": series} if series else {}),
            }
    adoption_rows = _prepare_adoptions(tx, job, originals)
    receipt = {
        "capture_id": str(capture_id),
        "job_id": str(job["job_id"]),
        "observation_ids": [str(row["observation_id"]) for row in originals],
        "status": "completed"
        if len(adoption_rows)
        + sum(
            member["status"] == "completed"
            and member["member_id"]
            in {active["member_id"] for active in job["members"]}
            for member in view["members"]
        )
        == len(job["members"])
        else "partial",
        "adoptions": [
            {key: str(row[key]) for key in ("study_id", "task_id", "submission_id")}
            for row in adoption_rows
        ],
    }
    if preview:
        return {"creates_records": False, "can_submit": True}
    tx.connection.execute(
        insert(captures).values(
            capture_id=capture_id,
            job_id=job["job_id"],
            request_key=key,
            request_sha256=digest,
            manifest_json={
                "format": "shared_capture_v1",
                **({"series": series} if series else {}),
                "receipt": receipt,
                "revision_sha256": body.revision_sha256,
                "records": [
                    {
                        "observation_id": str(row["observation_id"]),
                        "fields": sorted(row["new_fields"]),
                    }
                    for row in originals
                ],
            },
        )
    )
    for row in originals:
        if row["new_observation"]:
            tx.connection.execute(
                insert(observations).values(
                    **{
                        field: row[field]
                        for field in (
                            "observation_id",
                            "job_id",
                            "record_ref",
                            "observed_on",
                            "header_json",
                        )
                    }
                )
            )
        if series:
            insert_readings(tx, body, row, capture_id)
        elif row["new_fields"]:
            tx.connection.execute(
                insert(RESULT_TABLES[profile]).values(
                    result_id=row["result_id"],
                    observation_id=row["observation_id"],
                    capture_id=capture_id,
                    **{
                        code: Decimal(str(value["value"]))
                        for code, value in row["new_fields"].items()
                    },
                )
            )
        if row["new_fields"]:
            tx.connection.execute(
                insert(field_refs),
                [
                    {
                        "observation_id": row["observation_id"],
                        "field_code": code,
                        "result_id": row["result_id"],
                        "capture_id": capture_id,
                        "profile_code": profile,
                        "value_sha256": identity_sha256(value),
                        "number_kind": "int"
                        if isinstance(value["value"], int)
                        else "float",
                    }
                    for code, value in row["new_fields"].items()
                ],
            )
    if adoption_rows:
        tx.connection.execute(insert(adoptions), adoption_rows)
        from .persistence.manual_dispatch_store import sync_progress_summary_in

        sync_progress_summary_in(tx, [row["study_id"] for row in adoption_rows])
    return receipt


def submit_task_entries(manual, owner, plan, entries, *, preview=False):
    """单任务、研究组、两类Excel统一调度；所有条目及跨研究采用同一事务。"""
    store = manual.store.store
    grouped, legacy = {}, []
    with store.transaction(owner) as tx:
        for task, key, records in entries:
            job_id = tx.connection.execute(
                select(members.c.job_id)
                .join(task_links, members.c.member_id == task_links.c.member_id)
                .where(task_links.c.task_id == task["task_id"])
            ).scalar_one_or_none()
            if job_id is None:
                legacy.append((task, key, records))
            else:
                grouped.setdefault(job_id, []).append((task, key, records))
        prepared = []
        for job_id, own_entries in grouped.items():
            person = own_entries[0][0]["scope"]["collector_ref"]
            job = _read_in(tx, job_id, person)
            prepared.append((job, own_entries))
    for job, _ in prepared:
        validate_job_research(manual.studies, owner, job)
    with store.transaction(owner) as tx:
        tx.lock_design(plan["design_id"])
        # 先锁所有候选桶，再落地任一事实；Excel多组与并发提交遵守相同排序。
        lock_descriptors(
            tx,
            [
                (
                    job["signature_json"],
                    job["members"][0]["rule_json"],
                    job["collector_ref"],
                )
                for job, _ in prepared
            ],
        )
        results = {}
        for job, own_entries in prepared:
            record_map = {}
            for task, _, records in own_entries:
                for record in records:
                    if "observed_on" not in record:
                        raise ValueError(
                            "Shared structured collection requires actual date final-value entry"
                        )
                    value = {
                        key: deepcopy(record[key])
                        for key in ("record_ref", "observed_on", "context")
                        if key in record
                    }
                    previous = record_map.setdefault(
                        record["record_ref"], {**value, "measurements": {}}
                    )
                    if value != {key: previous[key] for key in value}:
                        raise ValueError(
                            "A shared record cannot combine different actual dates or contexts"
                        )
                    for field, measurement in record["measurements"].items():
                        if (
                            previous["measurements"].setdefault(field, measurement)
                            != measurement
                        ):
                            raise ValueError(
                                "Shared task entries contain conflicting measurements"
                            )
            command_key = "task-entry:" + identity_sha256(
                sorted(
                    [
                        [str(task["task_id"]), key, identity_sha256(records)]
                        for task, key, records in own_entries
                    ]
                )
            )
            previous = (
                tx.connection.execute(
                    select(captures).where(
                        captures.c.job_id == job["job_id"],
                        captures.c.request_key == command_key,
                    )
                )
                .mappings()
                .one_or_none()
            )
            current = _view_in(tx, _read_in(tx, job["job_id"], job["collector_ref"]))
            revision = (
                previous["manifest_json"]["revision_sha256"]
                if previous
                else current["revision_sha256"]
            )
            body = SharedCollectionSubmission(
                revision_sha256=revision,
                observations=tuple(
                    DateTaskObservation.model_validate(record_map[ref])
                    for ref in sorted(record_map)
                ),
            )
            persist_submission(
                tx, job, job["collector_ref"], command_key, body, preview=preview
            )
            if not preview:
                for task, _, _ in own_entries:
                    receipt = adopted_task(tx, task["task_id"])
                    if receipt is None:
                        raise ValueError(
                            "Complete legacy task entry did not satisfy its frozen adoption contract"
                        )
                    results[task["task_id"]] = receipt
        if legacy:
            receipts = manual.store.submit_many(
                owner, plan, legacy, preview=preview, transaction=tx
            )
            results.update(
                {
                    task["task_id"]: receipt
                    for (task, _, _), receipt in zip(legacy, receipts)
                }
            )
        return [] if preview else [results[task["task_id"]] for task, _, _ in entries]


class SharedCollection:
    """业务端与人员会话共用一个授权日历/表单/录入入口。"""

    def __init__(self, studies):
        """复用实际研究资格与受权持久化，避免另起采集执行器。"""
        self.studies = studies
        self.store = studies.runtime.designs.store

    def list(
        self,
        owner,
        person,
        start,
        end,
        *,
        offset=0,
        limit=100,
        site_id=None,
        entity_info_id=None,
    ):
        """按人员或地块查询同一份作业；人员会话不能读取其他人的安排。"""
        if person is None and site_id is None and entity_info_id is None:
            raise ValueError("Specify collector_ref, site_id or entity_info_id")
        if getattr(owner, "collector_ref", person) != person:
            raise LookupError("Collection calendar is outside this collector session")
        if end < start or (end - start).days > 730:
            raise ValueError(
                "Collection calendar requires an ordered window of at most 731 days"
            )
        if hasattr(owner, "collection_study_id"):
            raise LookupError(
                "A single-study ticket does not authorize a person calendar"
            )
        with self.store.transaction(owner) as tx:
            query = select(jobs.c.job_id, jobs.c.collector_ref).where(
                select(members.c.member_id)
                .where(
                    members.c.job_id == jobs.c.job_id,
                    members.c.start_date <= end,
                    members.c.end_date >= start,
                )
                .exists()
            )
            if person is not None:
                query = query.where(jobs.c.collector_ref == person)
            if site_id is not None:
                query = query.where(jobs.c.site_id == site_id)
            if entity_info_id is not None:
                query = query.where(jobs.c.entity_info_id == entity_info_id)
            execution = (
                func.public.shared_job_execution_members(
                    jobs.c.job_id, jobs.c.collector_ref
                )
                .table_valued(column("payload", JSONB))
                .lateral()
            )
            payload = execution.c.payload
            eligible = ~func.coalesce(payload["event_status"].astext, "").in_(
                ("not_applicable", "superseded")
            ) & (
                func.coalesce(payload["application_status"].astext, "active")
                == "active"
            )
            starts = cast(payload["start_date"].astext, Date)
            ends = cast(payload["end_date"].astext, Date)
            first = func.coalesce(func.max(starts).filter(eligible), func.max(starts))
            last = func.coalesce(func.min(ends).filter(eligible), func.min(ends))
            rows = tx.connection.execute(
                query.join(execution, true())
                .group_by(jobs.c.job_id, jobs.c.collector_ref)
                .having(first <= end, last >= start, first <= last)
                .order_by(first, jobs.c.job_id)
                .offset(offset)
                .limit(limit + 1)
            ).all()
            page = rows[:limit]
            observations_by_job = job_observations_batch(
                tx, [job_id for job_id, _ in page]
            )
            items = [
                _view_in(
                    tx,
                    _read_in(tx, job_id, assignee),
                    originals=observations_by_job[job_id],
                )
                for job_id, assignee in page
            ]
        return {
            "items": items,
            "offset": offset,
            "has_more": len(rows) > limit,
            "next_offset": offset + len(items),
        }

    def detail(self, owner, person, job_id):
        """准确读取人员作业合同及原字段进度。"""
        with self.store.transaction(owner) as tx:
            return _view_in(tx, _read_in(tx, job_id, person))

    def submit(self, owner, person, job_id, key, body, *, preview=False):
        """授权范围源自可信后端或人员会话，客户端不能覆盖人员和实际对象。"""
        with self.store.transaction(owner) as tx:
            job = _read_in(tx, job_id, person)
        validate_job_research(self.studies, owner, job)
        with self.store.transaction(owner) as tx:
            return persist_submission(tx, job, person, key, body, preview=preview)


def validate_job_research(studies, owner, job):
    """仅由受权作业关系派生原研究执行资格检查，不向调用方返回私有研究数据。"""
    from .contracts.enterprise.identity import VerifiedPrincipal

    for member in job["members"]:
        principal = VerifiedPrincipal(
            owner.company,
            member["owner_subject"],
            owner.audience,
            owner.policy_revision,
            owner.verified_at,
            owner.expires_at,
        )
        studies.applied(principal, member["study_id"], for_execution=True)
