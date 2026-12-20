# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:23
# @Author  : Codex
# @File    : shared_collection_registration.py
"""在原实施/任务事务内登记共享作业，空候选也锁定稳定物理命名空间。"""

import json
import os
from zoneinfo import ZoneInfo

from sqlalchemy import insert, select, text

from ..contracts.identifiers import identity_sha256, new_uuid7
from ..collection_conflicts import PhysicalSampleConflict
from ..shared_collection_rules import (
    compatible,
    field_contracts,
    member_window,
    physical_bucket,
    physical_signature,
    specimen_key,
)
from .shared_collection_adoption import _active_job, _read_in
from .shared_observation_reader import job_observations
from .shared_collection_locks import (
    lock_identity as lock_identity,
    lock_descriptors as lock_descriptors,
    work_subject as work_subject,
)
from .base import DesignConflict, now
from .bulk_insert import insert_rows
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
    """仅筛出尚无观测、采用或历史授权的作业，供未开始作业提示使用。"""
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


def recorded_job_accepts(tx, job, previous, incoming):
    """已开始作业只接纳原合同内需求，实际观测日须满足新窗口，原数值不变。"""
    contracts = {}
    for member in previous:
        contracts.update(field_contracts(member["rule_json"]))
    if any(contracts.get(code) != digest
           for code, digest in field_contracts(incoming["rule_json"]).items()):
        return False
    originals = job_observations(tx, job["job_id"])
    return bool(originals) and all(incoming["start_date"] <= row["observed_on"] <= incoming["end_date"]
                                   for row in originals)


def specimen_conflict(tx, previous, scope, day):
    """仅在真实冲突分支补读原采集人，正常登记不增加查询。"""
    job_id = previous["job_id"] if previous else None
    person = tx.connection.scalar(select(jobs.c.collector_ref).where(jobs.c.job_id == job_id)) if job_id else None
    return PhysicalSampleConflict(scope, day, existing_job_id=job_id, existing_collector_ref=person)


def tuber_receipt_key(specimen):
    """实际采收记录的互斥键与原预约分开，同一实体不因人员或研究而变化。"""
    return identity_sha256(["tuber_harvest_receipt_v1", specimen])


def claim_tuber_receipt(tx, job, specimen, *, preview):
    """在原样本事务锁内只允许同一作业补齐块茎原值，人员会话不可借冲突读取他人记录。"""
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    scope_id = job["resource_scope_id"]
    key = tuber_receipt_key(specimen)
    current = tx.connection.scalar(select(specimens.c.job_id).where(
        specimens.c.resource_scope_id == scope_id, specimens.c.specimen_sha256 == key))
    if current == job["job_id"]:
        return
    if current is None:
        if preview:
            return
        # 人员行权限可能隐藏另一人的归属，数据库主键在此仍保护全企业的一份事实。
        inserted = tx.connection.scalar(pg_insert(specimens).values(
            resource_scope_id=scope_id, specimen_sha256=key, job_id=job["job_id"]
        ).on_conflict_do_nothing().returning(specimens.c.job_id))
        if inserted is not None:
            return
    scope = {**job["signature_json"], "collector_ref": job["collector_ref"]}
    raise PhysicalSampleConflict(scope, job["members"][0]["start_date"], recorded=True)


def _reservation_rows(tx, scope_id, study_id, requests):
    """锁内批量核对原预约，仅允许其他研究对已过期的同一次块茎采收补录。"""
    if not requests:
        return []
    receipts = {key: tuber_receipt_key(key) for key, (_, _, _, rule, _) in requests.items()
                if rule["item_code"] == "manual_potato_tuber_harvest"}
    stored = {row["specimen_sha256"]: row for row in tx.connection.execute(
        select(specimens).where(specimens.c.resource_scope_id == scope_id,
                                specimens.c.specimen_sha256.in_([*requests, *receipts.values()]))).mappings()}
    conflicts = {key: stored[key]["job_id"] for key, (job_id, *_) in requests.items()
                 if key in stored and stored[key]["job_id"] != job_id}
    prior = {}
    if conflicts:
        # 仅冲突时读取，旧单任务、不同人已录入、无准确窗口或未下发的安排一律不放行。
        query = unstarted_jobs().with_only_columns(
            jobs.c.job_id, jobs.c.collector_ref, jobs.c.physical_sha256, members.c.study_id,
            members.c.rule_json, members.c.start_date, members.c.end_date, task_links.c.task_id
        ).select_from(jobs.join(members).outerjoin(task_links, members.c.member_id == task_links.c.member_id)
        ).where(jobs.c.job_id.in_(list(conflicts.values())))
        for row in tx.connection.execute(query).mappings():
            prior.setdefault(row["job_id"], []).append(row)
    today = now().astimezone(ZoneInfo("Asia/Shanghai")).date()
    result = []
    for key, (job_id, scope, day, rule, digest) in requests.items():
        recorded = stored.get(receipts.get(key))
        if recorded and recorded["job_id"] != job_id:
            raise PhysicalSampleConflict(scope, day, recorded=True)
        if key not in stored:
            result.append({"resource_scope_id": scope_id, "specimen_sha256": key, "job_id": job_id})
        elif key in conflicts:
            rows = prior.get(conflicts[key])
            if not (key in receipts and rows and rule.get("completion_window") is not None
                    and member_window(rule, day)["end_date"] < today and all(
                        row["task_id"] and row["study_id"] != study_id
                        and row["collector_ref"] != scope["collector_ref"]
                        and row["physical_sha256"] == digest and row["start_date"] == day
                        and row["rule_json"].get("item_code") == rule["item_code"]
                        and row["end_date"] < today and row["rule_json"].get("completion_window") is not None
                        and field_contracts(row["rule_json"]) == field_contracts(rule) for row in rows)):
                raise specimen_conflict(tx, stored[key], scope, day)
    return result


def require_legacy_dispatch(context):
    """已交由工作计划独占的地块禁止旧端再发人工许可，历史读取不走此检查。"""
    sites = os.getenv("MODARCHITECT_WORK_PLAN_ONLY_SITES")
    if not sites:
        return
    business = context.get("business_context")
    if not business:
        return
    site = "/".join(str(business.get(key, "")) for key in (
        "provider_name", "company_id", "entity_id", "entity_info_id", "site_id"
    ))
    if site in sites.split(","):
        raise DesignConflict("Manual work for this site is assigned in Work Plans")


def register(tx, study, rule, scope, day, *, event_id=None, scope_id=None):
    """同人同次相容需求复用原作业；已有事实经新研究合同核验后追加采用。"""
    require_legacy_dispatch(study["context_json"])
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
            select(jobs, (
                select(captures.c.capture_id).where(captures.c.job_id == jobs.c.job_id).exists()
                | select(reuse_grants.c.grant_id).where(reuse_grants.c.target_job_id == jobs.c.job_id).exists()
            ).label("has_originals"))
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
        if previous and compatible(previous, incoming) and (
                not row["has_originals"] or recorded_job_accepts(tx, row, previous, incoming)):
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
        reservations = _reservation_rows(tx, scope_id, study["study_id"],
                                         {specimen: (selected, scope, day, rule, digest)})
        if reservations:
            tx.connection.execute(insert(specimens), reservations)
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
            require_legacy_dispatch(study["context_json"])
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
    if _register_fresh_events(tx, study, prepared, scope_id):
        return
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


def _register_fresh_events(tx, study, prepared, scope_id):
    """新物理桶且窗口不相交时批量登记；需要共享决策的情况仍走原权威登记。"""
    if not prepared:
        return True
    grouped = {}
    data = []
    for digest, event, scope, signature in sorted(prepared,
            key=lambda row: (row[0], row[1]["business_date"], str(row[1]["event_id"]))):
        rule = event["spec"]["rule"]
        window = member_window(rule, event["business_date"])
        bucket = (digest, scope["collector_ref"])
        previous = grouped.setdefault(bucket, [])
        if any(row["start_date"] <= window["end_date"] and row["end_date"] >= window["start_date"] for row in previous):
            return False
        previous.append(window)
        data.append((event, scope, signature, digest, rule, window))
    # 一个绑定参数传入准确桶/人员/窗口，避免不相交旧日历触发逐条登记或大批参数超限。
    windows = [{"physical_sha256": digest, "collector_ref": person,
        "start_date": window["start_date"].isoformat(), "end_date": window["end_date"].isoformat()}
        for (digest, person), ranges in grouped.items() for window in ranges]
    existing = tx.connection.execute(text("""
        SELECT 1 FROM jsonb_to_recordset(CAST(:windows AS jsonb))
            AS requested(physical_sha256 text, collector_ref text, start_date date, end_date date)
        JOIN research_collection_jobs job ON job.resource_scope_id=:scope
            AND job.physical_sha256=requested.physical_sha256
            AND job.collector_ref=requested.collector_ref
        WHERE EXISTS (SELECT 1 FROM research_collection_job_members member
            WHERE member.job_id=job.job_id AND member.start_date<=requested.end_date
                AND member.end_date>=requested.start_date)
        LIMIT 1
    """), {"windows": json.dumps(windows, separators=(",", ":")), "scope": scope_id}).first()
    if existing:
        return False
    job_rows, member_rows, requests = [], [], {}
    for event, scope, signature, digest, rule, window in data:
        job_id = new_uuid7()
        job_rows.append({"job_id": job_id, "resource_scope_id": scope_id, "subject": tx.principal.subject,
            "collector_ref": scope["collector_ref"], "bucket_sha256": identity_sha256(signature),
            "physical_sha256": digest, "signature_json": signature, "crop_variety_no": scope["variety_no"],
            **signature["business_context"]})
        member_rows.append({"member_id": new_uuid7(), "job_id": job_id, "study_id": study["study_id"],
            "event_id": event["event_id"], "rule_code": rule["rule_code"], "rule_json": rule, **window})
        specimen = specimen_key(signature, rule, tx.principal)
        if specimen:
            if specimen in requests:
                raise specimen_conflict(tx, None, scope, event["business_date"])
            requests[specimen] = (job_id, scope, event["business_date"], rule, digest)
    specimen_rows = _reservation_rows(tx, scope_id, study["study_id"], requests)
    insert_rows(tx.connection, jobs, job_rows)
    insert_rows(tx.connection, members, member_rows)
    if specimen_rows:
        insert_rows(tx.connection, specimens, specimen_rows)
    return True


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
    require_legacy_dispatch(context)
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
        raise specimen_conflict(tx, previous, task["scope"], task["business_date"])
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


def link_tasks(tx, plan, tasks_and_events):
    """批量关联已登记成员；只有确有采集事实的作业才进入原采用验证器。"""
    ids = [event_id for _, event_id in tasks_and_events if event_id]
    registered = {row["event_id"]: dict(row) for row in tx.connection.execute(
        select(members.c.event_id, members.c.member_id, members.c.rule_json, jobs.c.job_id,
               jobs.c.signature_json, jobs.c.collector_ref).join(jobs, jobs.c.job_id == members.c.job_id)
        .where(members.c.study_id == plan["study_id"], members.c.event_id.in_(ids))).mappings()}
    lock_descriptors(tx, [(row["signature_json"], row["rule_json"], row["collector_ref"]) for row in registered.values()])
    existing = set(tx.connection.execute(select(task_links.c.task_id).where(
        task_links.c.task_id.in_([task["task_id"] for task, _ in tasks_and_events]))).scalars())
    links, linked = [], []
    for task, event_id in tasks_and_events:
        member = registered.get(event_id)
        if member is None:
            # 无具名共享合同的历史任务保持原登记和破坏性样本预留路径。
            link_task(tx, plan, task, event_id)
            rule = next(row for row in plan["rules"] if row["rule_code"] == task["rule_code"])
            from ..collection_archives import requires_unique_sample_per_date

            if requires_unique_sample_per_date(rule) and tx.connection.execute(select(task_links.c.task_id).where(
                    task_links.c.task_id == task["task_id"])).first() is None:
                reserve_legacy_specimen(tx, plan, task)
            continue
        linked.append(member)
        if task["task_id"] not in existing:
            links.append({"task_id": task["task_id"], "member_id": member["member_id"], "study_id": plan["study_id"]})
    if links:
        insert_rows(tx.connection, task_links, links)
    job_ids = {row["job_id"] for row in linked}
    observed = set(tx.connection.execute(select(captures.c.job_id).where(captures.c.job_id.in_(job_ids))
        .union(select(reuse_grants.c.target_job_id).where(reuse_grants.c.target_job_id.in_(job_ids)))).scalars()) if job_ids else set()
    handled = set()
    for member in linked:
        if member["job_id"] in observed and member["job_id"] not in handled:
            _adopt_existing_for_link(tx, member["member_id"])
            handled.add(member["job_id"])
