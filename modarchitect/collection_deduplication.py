# -*- coding: utf-8 -*-
# @Time    : 2026/12/09 20:27
# @Author  : Codex
# @File    : collection_deduplication.py
"""在只读预览提示已存在的稳定样本作业，保留业务提交的真实样本身份。"""

from collections import defaultdict

from sqlalchemy import and_

from .collection_archives import sample_identity_mode
from .collection_task_contracts import CollectionTaskRequest, _scope
from .persistence.shared_collection_registration import pending_members, unstarted_jobs
from .persistence.shared_collection_tables import jobs, members
from .shared_collection_rules import (
    compatible,
    member_window,
    physical_bucket,
    physical_signature,
)


def _potential_suffixes(context, occurrences):
    """只识别业务日期对应的后缀，仍需到作业中心核对物理和合同关系。"""
    candidates = defaultdict(list)
    for event in occurrences:
        if event["kind"] != "manual":
            continue
        rule, raw = event["spec"]["rule"], event["spec"]["request"]
        if sample_identity_mode(rule) != "stable_across_dates" or not raw.get(
            "sample_ref"
        ):
            continue
        day = event["business_date"]
        suffix = day.strftime("-%Y%m%d")
        sample = raw["sample_ref"]
        stable = sample.removesuffix(suffix)
        if stable == sample or not stable:
            continue
        request = CollectionTaskRequest.model_validate(raw)
        scope = _scope({"context_json": context}, rule, request, require_stage=False)
        signature = physical_signature(context, rule, {**scope, "sample_ref": stable})
        if signature is None:
            continue
        candidates[physical_bucket(signature), scope["collector_ref"]].append(
            (
                day,
                sample,
                stable,
                scope["point_ref"],
                {
                    "study_id": None,
                    "rule_code": rule["rule_code"],
                    "rule_json": rule,
                    **member_window(rule, day),
                },
            )
        )
    return candidates


def deduplication_warnings(store, principal, context, occurrences):
    """仅在已有同人、同地、同窗且科学合同相容的未开始作业时提示。"""
    pending = _potential_suffixes(context, occurrences)
    if not pending:
        return []
    entries = [item for rows in pending.values() for item in rows]
    start = min(item[4]["start_date"] for item in entries)
    end = max(item[4]["end_date"] for item in entries)
    warnings = {}
    with store.transaction(principal) as tx:
        rows = tx.connection.execute(
            unstarted_jobs()
            .join(
                members,
                and_(
                    members.c.job_id == jobs.c.job_id,
                    members.c.start_date <= end,
                    members.c.end_date >= start,
                ),
            )
            .where(
                jobs.c.physical_sha256.in_(sorted({digest for digest, _ in pending})),
                jobs.c.collector_ref.in_(sorted({person for _, person in pending})),
            )
            .distinct()
            .order_by(jobs.c.job_id)
        ).mappings()
        for job in rows:
            candidates = pending.get((job["physical_sha256"], job["collector_ref"]))
            if not candidates:
                continue
            previous = pending_members(tx, job)
            if not previous:
                continue
            for day, sample, stable, point, incoming in candidates:
                if compatible(previous, incoming):
                    key = (day.isoformat(), incoming["rule_code"], point, sample)
                    warnings.setdefault(
                        key,
                        {
                            "code": "non_destructive_dated_sample_ref",
                            "message": "此非破坏性调查的样本编号含日期后缀，与同期已有作业的编号不同。请核对是否是同一个实际样本，确认后复用稳定编号。",
                            "business_date": day.isoformat(),
                            "rule_code": incoming["rule_code"],
                            "point_ref": point,
                            "sample_ref": sample,
                            "recommended_sample_ref": stable,
                            "existing_job_id": job["job_id"],
                        },
                    )
    return [warnings[key] for key in sorted(warnings)]
