# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:23
# @Author  : Codex
# @File    : shared_collection_registration.py
"""在原实施/任务事务内登记共享作业，空候选也锁定稳定物理命名空间。"""

from sqlalchemy import insert, select

from ..contracts.identifiers import identity_sha256, new_uuid7
from ..shared_collection_rules import (
    compatible,
    member_window,
    physical_bucket,
    physical_signature,
    specimen_key,
)
from .shared_collection_adoption import _active_job, _read_in
from .shared_collection_locks import (
    lock_identity as lock_identity,
    lock_descriptors as lock_descriptors,
    work_subject as work_subject,
)
from .base import DesignConflict
from .shared_collection_tables import (
    adoptions,
    captures,
    jobs,
    members,
    specimens,
    task_links,
    reuse_grants,
)


def unstarted_jobs():
    """已留观测、采用或复用授权的作业不能再自动添加研究订阅。"""
    return select(jobs).where(
        ~select(captures.c.capture_id)
        .where(captures.c.job_id == jobs.c.job_id)
        .exists(),
        ~select(reuse_grants.c.grant_id)
        .where(reuse_grants.c.target_job_id == jobs.c.job_id)
        .exists(),
        ~select(adoptions.c.task_id)
        .join(members, adoptions.c.member_id == members.c.member_id)
        .where(members.c.job_id == jobs.c.job_id)
        .exists(),
    )


def pending_members(tx, job):
    """跨研究员读取执行投影，仅取仍有效的订阅。"""
    return _active_job(_read_in(tx, job["job_id"], job["collector_ref"]))["members"]


def register(tx, study, rule, scope, day, *, event_id=None, scope_id=None):
    """同人且全体相容才关联已有待办；已有采集事实的作业不自动接纳新研究。"""
    signature = physical_signature(study["context_json"], rule, scope)
    if signature is None:
        return None
    scope_id = scope_id or tx._scope_id()
    digest = physical_bucket(signature)
    person = scope["collector_ref"]
    specimen = specimen_key(signature, rule, tx.principal)
    # 破坏性样本跨人也竞争同一把锁；普通作业只锁自己的人员桶。
    lock_identity(
        tx,
        [str(scope_id), "specimen", specimen]
        if specimen
        else [str(scope_id), work_subject(tx.principal), person, digest],
    )
    incoming = {
        "member_id": new_uuid7(),
        "study_id": study["study_id"],
        "event_id": event_id,
        "rule_code": rule["rule_code"],
        "rule_json": rule,
        **member_window(rule, day),
    }
    candidates = (
        tx.connection.execute(
            unstarted_jobs()
            .where(
                jobs.c.resource_scope_id == scope_id,
                jobs.c.physical_sha256 == digest,
                jobs.c.collector_ref == person,
                select(members.c.member_id)
                .where(
                    members.c.job_id == jobs.c.job_id,
                    members.c.start_date <= incoming["end_date"],
                    members.c.end_date >= incoming["start_date"],
                )
                .exists(),
            )
            .order_by(jobs.c.created_at, jobs.c.job_id)
            .limit(501)
        )
        .mappings()
        .all()
    )
    if len(candidates) > 500:
        raise ValueError(
            "Too many collection candidates; narrow the physical assignment"
        )
    selected = None
    for row in candidates:
        previous = pending_members(tx, row)
        if previous and compatible(previous, incoming):
            selected = row["job_id"]
            break
    if selected is None:
        selected = new_uuid7()
        tx.connection.execute(
            insert(jobs).values(
                job_id=selected,
                resource_scope_id=scope_id,
                subject=tx.principal.subject,
                collector_ref=person,
                bucket_sha256=identity_sha256(signature),
                physical_sha256=digest,
                signature_json=signature,
                crop_variety_no=scope["variety_no"],
                **signature["business_context"],
            )
        )
    if specimen:
        previous = (
            tx.connection.execute(
                select(specimens).where(
                    specimens.c.resource_scope_id == scope_id,
                    specimens.c.specimen_sha256 == specimen,
                )
            )
            .mappings()
            .one_or_none()
        )
        if previous is not None and previous["job_id"] != selected:
            raise DesignConflict(
                "Physical destructive sample already has a different collection occurrence or assignee"
            )
        if previous is None:
            tx.connection.execute(
                insert(specimens).values(
                    resource_scope_id=scope_id,
                    specimen_sha256=specimen,
                    job_id=selected,
                )
            )
    tx.connection.execute(insert(members).values(job_id=selected, **incoming))
    return incoming["member_id"]


def register_events(tx, study, rows):
    """先按稳定桶排序，整批新研究与日历成员同时提交，未来任务也进入统一人员日历。"""
    from ..collection_task_contracts import CollectionTaskRequest, _scope
    from .schema import studies

    if "context_json" not in study:
        study = (
            tx.connection.execute(
                select(studies).where(studies.c.study_id == study["study_id"])
            )
            .mappings()
            .one()
        )

    prepared = []
    for event in rows:
        if event["kind"] == "manual":
            rule = event["spec"]["rule"]
            request = CollectionTaskRequest.model_validate(event["spec"]["request"])
            scope = _scope(study, rule, request, require_stage=False)
            signature = physical_signature(study["context_json"], rule, scope)
            if signature is not None:
                prepared.append((physical_bucket(signature), event, scope, signature))
    scope_id = lock_descriptors(
        tx,
        [
            (
                signature,
                event["spec"]["rule"],
                scope["collector_ref"],
            )
            for _, event, scope, signature in prepared
        ],
    )
    for _, event, scope, _signature in sorted(
        prepared,
        key=lambda row: (row[0], row[1]["business_date"], str(row[1]["event_id"])),
    ):
        register(
            tx,
            study,
            event["spec"]["rule"],
            scope,
            event["business_date"],
            event_id=event["event_id"],
            scope_id=scope_id,
        )


def prelock_batch(tx, prepared):
    """首个成员落库前锁定全批候选，不让client_item_id或地块顺序改变锁序。"""
    from ..collection_task_contracts import CollectionTaskRequest, _scope

    descriptors = []
    for _, item in prepared:
        for event in item.occurrences:
            if event["kind"] != "manual":
                continue
            rule = event["spec"]["rule"]
            scope = _scope(
                {"context_json": item.context},
                rule,
                CollectionTaskRequest.model_validate(event["spec"]["request"]),
                require_stage=False,
            )
            signature = physical_signature(item.context, rule, scope)
            if signature is not None:
                descriptors.append((signature, rule, scope["collector_ref"]))
    lock_descriptors(tx, descriptors)


def reserve_legacy_specimen(tx, plan, task):
    """旧未具名人员的准确破坏性任务仍受同一物理样本唯一约束，不能跨研究重复挖取。"""
    from .schema import studies

    rule = next(row for row in plan["rules"] if row["rule_code"] == task["rule_code"])
    context = tx.connection.execute(
        select(studies.c.context_json).where(studies.c.study_id == task["study_id"])
    ).scalar_one()
    business = context.get("business_context")
    if business is None:
        # 历史引用不足以证明五ID全局身份时，保留原研究内唯一约束，不授予共享资格。
        return
    signature = {
        "business_context": {
            key: business[key]
            for key in (
                "provider_name",
                "company_id",
                "entity_id",
                "entity_info_id",
                "site_id",
            )
        },
        "object": task["scope"]["object"],
        "point_ref": task["scope"].get("point_ref"),
        "sample_ref": task["scope"].get("sample_ref"),
        "crop_variety_no": task["scope"]["variety_no"],
    }
    key = specimen_key(signature, rule, tx.principal)
    if key is None:
        return
    scope_id = tx._scope_id()
    lock_identity(tx, [str(scope_id), "specimen", key])
    previous = (
        tx.connection.execute(
            select(specimens).where(
                specimens.c.resource_scope_id == scope_id,
                specimens.c.specimen_sha256 == key,
            )
        )
        .mappings()
        .one_or_none()
    )
    if previous is not None and previous["task_id"] != task["task_id"]:
        raise DesignConflict(
            "Physical destructive sample already belongs to a different collection assignment"
        )
    if previous is None:
        tx.connection.execute(
            insert(specimens).values(
                resource_scope_id=scope_id, specimen_sha256=key, task_id=task["task_id"]
            )
        )


def link_task(tx, plan, task, event_id=None):
    """物化只把原作业成员与已下达任务关联；手工下达复用同一登记器。"""
    from .schema import studies

    previous = tx.connection.execute(
        select(task_links.c.member_id).where(task_links.c.task_id == task["task_id"])
    ).scalar_one_or_none()
    if previous is not None:
        _adopt_existing_for_link(tx, previous)
        return
    member = (
        tx.connection.execute(
            select(members.c.member_id).where(members.c.event_id == event_id)
        ).scalar_one_or_none()
        if event_id
        else None
    )
    if member is None:
        study = (
            tx.connection.execute(
                select(studies).where(studies.c.study_id == task["study_id"])
            )
            .mappings()
            .one()
        )
        rule = next(
            row for row in plan["rules"] if row["rule_code"] == task["rule_code"]
        )
        member = register(
            tx, study, rule, task["scope"], task["business_date"], event_id=event_id
        )
    if member is not None:
        tx.connection.execute(
            insert(task_links).values(
                task_id=task["task_id"], member_id=member, study_id=task["study_id"]
            )
        )
        _adopt_existing_for_link(tx, member)


def _adopt_existing_for_link(tx, member_id):
    """新物化关联与原事实采用同事务，校验只在权威入口实现。"""
    from .shared_collection_adoption import adopt_materialized_member

    adopt_materialized_member(tx, member_id)
