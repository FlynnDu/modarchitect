# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:26
# @Author  : Codex
# @File    : shared_observation_reader.py
"""从唯一profile数值列读取授权采用，缺类型行或摘要漂移均拒绝。"""

from copy import deepcopy
from uuid import UUID

from sqlalchemy import select

from ..collection_archives import archive_profile
from ..contracts.identifiers import identity_sha256
from ..point_readings import PROFILE
from .base import DesignConflict
from .shared_readings import read_results
from .shared_collection_tables import (
    RESULT_TABLES,
    adoptions,
    field_refs,
    observations,
    reuse_grants,
)


def _verified_values(observation_id, fields, typed):
    """核对类型列、数字表示和摘要，保留逐项来源。"""
    values, lineage = {}, {}
    for row in fields:
        profile = row["profile_code"]
        table = RESULT_TABLES.get(profile)
        if table is None:
            raise DesignConflict("Shared observation profile is unavailable")
        key = (profile, row["result_id"], observation_id, row["capture_id"])
        result = typed.get(key)
        field = row["field_code"]
        if result is None or field not in table.c or result[field] is None:
            raise DesignConflict("Shared observation lost its exact typed result")
        raw = result[field]
        number = int(raw) if row["number_kind"] == "int" else float(raw)
        unit = next(
            column["unit"]
            for column in archive_profile(profile)["columns"]
            if column["code"] == field
        )
        measurement = {"value": number, "unit": unit}
        if identity_sha256(measurement) != row["value_sha256"]:
            raise DesignConflict("Shared observation numeric checksum differs")
        values[field] = measurement
        lineage[field] = {
            "result_id": str(row["result_id"]),
            "capture_id": str(row["capture_id"]),
            "profile_code": profile,
            "field_code": field,
            "value_sha256": row["value_sha256"],
            **({"series": result["series"]} if result.get("series") else {}),
        }
    return values, lineage


def observation_values_batch(tx, observation_ids):
    """同一授权事务按profile一次读类型表；每值仍执行单条读取的精确归属与摘要核验。"""
    identities = tuple(dict.fromkeys(observation_ids))
    if not identities:
        return {}
    by_observation, by_profile, typed = {}, {}, {}
    rows = tx.connection.execute(select(field_refs).where(field_refs.c.observation_id.in_(identities))).mappings().all()
    for row in rows:
        by_observation.setdefault(row["observation_id"], []).append(row)
        key = row["result_id"], row["observation_id"], row["capture_id"]
        by_profile.setdefault(row["profile_code"], set()).add(key)
    for profile, keys in by_profile.items():
        table = RESULT_TABLES.get(profile)
        if table is None:
            raise DesignConflict("Shared observation profile is unavailable")
        results = read_results(tx, keys) if profile == PROFILE else tx.connection.execute(
            select(table).where(table.c.result_id.in_([key[0] for key in keys]))).mappings()
        for row in results:
            typed[profile, row["result_id"], row["observation_id"], row["capture_id"]] = row
    return {identity: _verified_values(identity, by_observation.get(identity, []), typed) for identity in identities}


def job_observations_batch(tx, job_ids, *, include_reuse=True):
    """按批读取多条作业的原观测、复用授权与类型化值，消除日历分页的N+1查询同时保留逐值摘要核验。"""
    identities = tuple(dict.fromkeys(job_ids))
    if not identities:
        return {}
    direct_rows = (
        tx.connection.execute(
            select(observations)
            .where(observations.c.job_id.in_(identities))
            .order_by(observations.c.job_id, observations.c.observation_id)
        )
        .mappings()
        .all()
    )
    rows_by_job = {identity: [] for identity in identities}
    for row in direct_rows:
        rows_by_job[row["job_id"]].append(row)

    grants_by_job = {}
    if include_reuse:
        missing = [identity for identity in identities if not rows_by_job[identity]]
        if missing:
            grant_rows = (
                tx.connection.execute(
                    select(reuse_grants).where(reuse_grants.c.target_job_id.in_(missing))
                )
                .mappings()
                .all()
            )
            wanted_obs_ids = []
            for grant in grant_rows:
                grants_by_job[grant["target_job_id"]] = grant
                wanted_obs_ids.extend(
                    UUID(value) for value in grant["manifest_json"]["observation_ids"]
                )
            if wanted_obs_ids:
                source_obs = {
                    (row["job_id"], row["observation_id"]): row
                    for row in tx.connection.execute(
                        select(observations)
                        .where(observations.c.observation_id.in_(tuple(dict.fromkeys(wanted_obs_ids))))
                        .order_by(observations.c.observation_id)
                    )
                    .mappings()
                    .all()
                }
                for target_job_id, grant in grants_by_job.items():
                    ids = [UUID(value) for value in grant["manifest_json"]["observation_ids"]]
                    matched = [
                        source_obs[(grant["source_job_id"], obs_id)]
                        for obs_id in ids
                        if (grant["source_job_id"], obs_id) in source_obs
                    ]
                    if len(matched) != len(ids):
                        raise DesignConflict(
                            "Existing-data grant lost its canonical original observations"
                        )
                    matched.sort(key=lambda item: item["observation_id"])
                    rows_by_job[target_job_id] = matched

    all_obs_ids = [
        row["observation_id"]
        for identity in identities
        for row in rows_by_job[identity]
    ]
    originals = observation_values_batch(tx, all_obs_ids)

    out = {}
    for identity in identities:
        grant = grants_by_job.get(identity)
        items = []
        for row in rows_by_job[identity]:
            values, lineage = originals[row["observation_id"]]
            if grant is not None:
                wanted = set(grant["manifest_json"]["fields"])
                if not wanted <= values.keys():
                    raise DesignConflict(
                        "Existing-data grant lost its exact original fields"
                    )
                values, lineage = (
                    {code: values[code] for code in sorted(wanted)},
                    {code: lineage[code] for code in sorted(wanted)},
                )
            items.append(
                {
                    **dict(row),
                    "measurements": values,
                    "source_fields": lineage,
                    **(
                        {"reused": True, "reuse_grant_id": grant["grant_id"]}
                        if grant
                        else {}
                    ),
                }
            )
        out[identity] = items
    return out


def job_observations(tx, job_id, *, include_reuse=True):
    """稳定观测ID保持实际日期和记录引用，部分字段追加不会改变原字段来源。"""
    return job_observations_batch(tx, (job_id,), include_reuse=include_reuse)[job_id]


def _verified_records(adoption, originals):
    """研究只读取自己采用的字段及原观测，不能借一个回执扫描其他研究。"""
    records = []
    for member in adoption["manifest_json"]["records"]:
        observation_id = UUID(member["observation_id"])
        if observation_id not in originals:
            raise DesignConflict("Adoption observation is unavailable")
        values, lineage = originals[observation_id]
        wanted = set(member["fields"])
        if not wanted <= values.keys():
            raise DesignConflict("Adoption original fields are unavailable")
        records.append(
            {
                **deepcopy(member["header"]),
                "measurements": {code: deepcopy(values[code]) for code in sorted(wanted)},
                "source_observation_id": str(observation_id),
                "source_fields": {code: deepcopy(lineage[code]) for code in sorted(wanted)},
            }
        )
    if identity_sha256(records) != adoption["request_sha256"]:
        raise DesignConflict(
            "Adoption checksum differs from original typed observations"
        )
    return records


def adoption_records_batch(tx, adopted):
    """同一事务复用已授权的采用清单，原值仍按每条采用的字段和摘要核对。"""
    observation_ids = {UUID(member["observation_id"]) for adoption in adopted for member in adoption["manifest_json"]["records"]}
    originals = {}
    if observation_ids:
        visible = tx.connection.scalars(select(observations.c.observation_id).where(
            observations.c.observation_id.in_(observation_ids)))
        originals = observation_values_batch(tx, visible)
    return {row["task_id"]: _verified_records(row, originals) for row in adopted}


def adoption_records(tx, adoption):
    """单回执沿用批量读取的授权和来源核验。"""
    return adoption_records_batch(tx, [adoption])[adoption["task_id"]]


def adopted_tasks(tx, task_ids):
    """批量读取当前主体可见采用；返回按task_id索引的原单条回执，缺采用不补造。"""
    identities = tuple(dict.fromkeys(task_ids))
    if not identities:
        return {}
    adopted = tx.connection.execute(select(adoptions).where(adoptions.c.task_id.in_(identities))).mappings().all()
    records = adoption_records_batch(tx, adopted)
    return {row["task_id"]: {**dict(row), "records": records[row["task_id"]],
        "submitted_at": row["created_at"]} for row in adopted}


def adopted_task(tx, task_id):
    """旧任务视图仍用回执表示完成，新回执来自本任务不可变采用关系。"""
    return next(iter(adopted_tasks(tx, [task_id]).values()), None)
