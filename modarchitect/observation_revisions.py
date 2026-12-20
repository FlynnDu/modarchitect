# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 13:03
# @Author  : Codex
# @File    : observation_revisions.py
"""按既有授权采用追加人工最终值的修订，保留原件与每次作废。"""

from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update

from .collection_forms import RESULT_ENTRY
from .collection_tasks import CollectionSubmission
from .contracts.enterprise.identity import EnterpriseAccessError
from .published_overview import require_overview_owner
from .persistence.base import DesignConflict, now
from .persistence.collection_tables import execution_index, plans, revisions, tasks
from .persistence.shared_collection_tables import adoptions
from .persistence.shared_observation_reader import adoption_records_batch


class ObservationRevision(BaseModel):
    """明确提交新值或显式空值作废，服务端确定可用时刻。"""

    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    study_id: UUID
    scope_id: UUID | None = None
    submission_id: UUID
    observation_id: UUID
    field_code: str = Field(min_length=1, max_length=128)
    revision: int = Field(strict=True, ge=2, le=2147483647)
    value: float | None = Field(strict=True, allow_inf_nan=False)
    reason: str = Field(min_length=1, max_length=500)


def editable_fields(rule, records):
    """列表与写入只承认可定位到单份原件的已批准人工指标。"""
    if len(records) != 1 or not records[0].get("source_observation_id") or "observed_on" not in records[0]:
        return {}
    return {item["field_code"]: item["code"] for item in rule["indicators"]
            if item["code"] in {"soil_nitrate_n_0_20cm", "lai"} and item["field_code"] in records[0].get("source_fields", {})}


def observation_page(loop, owner, anchor, after):
    """在同一授权事务内分页核验采用原件和当前值，作废项保留以便明确更正。"""
    runtime = loop.studies.runtime
    require_overview_owner(owner, now())
    if not runtime.overview_studies:
        raise EnterpriseAccessError("Study is not enabled for observation revision")
    with runtime.designs.store.transaction(owner) as tx:
        scope, members = runtime.overviews.authorized_scope(tx, anchor)
        query = select(adoptions, tasks.c.rule_code).join(tasks, tasks.c.task_id == adoptions.c.task_id).where(
            adoptions.c.study_id.in_(members)).order_by(adoptions.c.submission_id)
        if after:
            query = query.where(adoptions.c.submission_id > after)
        page = tx.connection.execute(query.limit(51)).mappings().all()
        rows = page[:50]
        records = adoption_records_batch(tx, rows)
        rules = {(plan.study_id, rule["rule_code"]): rule for plan in tx.connection.execute(
            select(plans.c.study_id, plans.c.rules).where(plans.c.study_id.in_(members))) for rule in plan.rules}
        changes = {(row["submission_id"], row["observation_id"], row["field_code"]): row
                   for row in loop.manual.store.latest_revisions(tx, [row["submission_id"] for row in rows])}
        items = []
        for row in rows:
            claimed = records[row["task_id"]]
            rule = rules[row["study_id"], row["rule_code"]]
            for field, code in editable_fields(rule, claimed).items():
                record = claimed[0]
                identity = UUID(record["source_observation_id"])
                original = record["measurements"][field]
                change = changes.get((row["submission_id"], identity, field), {})
                items.append({"study_id": row["study_id"], "submission_id": row["submission_id"],
                              "observation_id": identity, "field_code": field, "code": code,
                              "observed_on": record["observed_on"], "unit": original["unit"],
                              "value": change.get("value", original["value"]), "revision": change.get("revision", 1)})
        return {"study_id": anchor, "study_ids": list(members), "scope_id": scope["scope_id"],
                "design_version_id": scope["scope_json"]["design_version_id"], "items": items,
                "next": rows[-1]["submission_id"] if len(page) > len(rows) else None}


def validate_original(manual, owner, body):
    """原件、采样范围和单位由原回执恢复，复用原任务的录入校验。"""
    receipt = manual.store.submission(owner, body.study_id, body.submission_id)
    task = receipt["task"]
    records = receipt["records"]
    plan = manual.store.plan(owner, body.study_id)
    rule = next(rule for rule in plan["rules"] if rule["rule_code"] == task["rule_code"])
    if (body.field_code not in editable_fields(rule, records)
            or records[0]["source_observation_id"] != str(body.observation_id)):
        raise DesignConflict("Unsupported observation field")
    record = records[0]
    if body.value is not None:
        record["measurements"][body.field_code]["value"] = body.value
    header = {key: task[key] for key in ("object", "point_ref", "sample_ref", "variety_no") if key in task}
    row = {key: record[key] for key in ("record_ref", "observed_on", "measurements", "context") if key in record}
    submission = CollectionSubmission.model_validate({**header, "entry_format": RESULT_ENTRY, "observations": [row]})
    manual.validate_submission(owner, body.study_id, task["task_id"], submission, plan)


def revise_observation(loop, owner, anchor, body):
    """在与范围采用和冻结相同的设计锁下追加，重复请求不产生新事件。"""
    runtime = loop.studies.runtime
    require_overview_owner(owner, now())
    if not runtime.overview_studies:
        raise EnterpriseAccessError("Study is not enabled for observation revision")
    study = loop.studies.store.read(owner, anchor)
    with runtime.designs.store.transaction(owner) as tx:
        tx.lock_design(study["design_id"])
        scope, members = runtime.overviews.authorized_scope(tx, anchor)
        if body.scope_id and body.scope_id != scope["scope_id"]:
            raise DesignConflict("Training scope changed before revision")
        if body.study_id not in members:
            raise EnterpriseAccessError("Revision study is not a member")
        validate_original(loop.manual, owner, body)
        c = revisions.c
        rows = tx.connection.execute(select(revisions).where(
            c.submission_id == body.submission_id, c.observation_id == body.observation_id,
            c.field_code == body.field_code, c.revision >= body.revision - 1,
        ).order_by(c.revision.desc())).mappings().all()
        for row in rows:
            if row["revision"] == body.revision:
                if row["value"] != body.value or row["reason"] != body.reason:
                    raise DesignConflict("Revision already exists with different content")
                return dict(row)
        if (rows[0]["revision"] if rows else 1) + 1 != body.revision:
            raise DesignConflict("Observation revision changed")
        saved = tx.connection.execute(insert(revisions).values(**body.model_dump(exclude={"scope_id"}))
                                      .returning(revisions)).mappings().one()
        if anchor != body.study_id:
            tx.connection.execute(update(execution_index).where(execution_index.c.study_id == anchor).values(overview_after=now()))
        return dict(saved)
