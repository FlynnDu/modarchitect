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
from .base import DesignConflict
from .shared_collection_tables import (
    RESULT_TABLES,
    adoptions,
    field_refs,
    observations,
    reuse_grants,
)


def observation_values(tx, observation_id, *, _field_rows=None, _typed_results=None):
    """只从准确列取数；摘要和数字表示用于核验，不保存第二份JSON数值。"""
    rows = _field_rows if _field_rows is not None else (
        tx.connection.execute(
            select(field_refs).where(field_refs.c.observation_id == observation_id)
        )
        .mappings()
        .all()
    )
    values, lineage, cache = {}, {}, {}
    for row in rows:
        profile = row["profile_code"]
        table = RESULT_TABLES.get(profile)
        if table is None:
            raise DesignConflict("Shared observation profile is unavailable")
        key = (profile, row["result_id"], observation_id, row["capture_id"])
        if key not in cache:
            cache[key] = _typed_results.get((profile, row["result_id"], observation_id, row["capture_id"])) if _typed_results is not None else (
                tx.connection.execute(
                    select(table).where(
                        table.c.result_id == row["result_id"],
                        table.c.observation_id == observation_id,
                        table.c.capture_id == row["capture_id"],
                    )
                )
                .mappings()
                .one_or_none()
            )
        result = cache[key]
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
        by_profile.setdefault(row["profile_code"], set()).add(row["observation_id"])
    for profile, ids in by_profile.items():
        table = RESULT_TABLES.get(profile)
        if table is None:
            raise DesignConflict("Shared observation profile is unavailable")
        for row in tx.connection.execute(select(table).where(table.c.observation_id.in_(ids))).mappings():
            typed[profile, row["result_id"], row["observation_id"], row["capture_id"]] = row
    return {identity: observation_values(tx, identity, _field_rows=by_observation.get(identity, []),
        _typed_results=typed) for identity in identities}


def job_observations(tx, job_id, *, include_reuse=True):
    """稳定观测ID保持实际日期和记录引用，部分字段追加不会改变原字段来源。"""
    rows = (
        tx.connection.execute(
            select(observations)
            .where(observations.c.job_id == job_id)
            .order_by(observations.c.observation_id)
        )
        .mappings()
        .all()
    )
    grant = None
    if not rows and include_reuse:
        grant = (
            tx.connection.execute(
                select(reuse_grants).where(reuse_grants.c.target_job_id == job_id)
            )
            .mappings()
            .one_or_none()
        )
        if grant is not None:
            ids = [UUID(value) for value in grant["manifest_json"]["observation_ids"]]
            rows = (
                tx.connection.execute(
                    select(observations)
                    .where(
                        observations.c.observation_id.in_(ids),
                        observations.c.job_id == grant["source_job_id"],
                    )
                    .order_by(observations.c.observation_id)
                )
                .mappings()
                .all()
            )
            if len(rows) != len(ids):
                raise DesignConflict(
                    "Existing-data grant lost its canonical original observations"
                )
    result = []
    for row in rows:
        values, lineage = observation_values(tx, row["observation_id"])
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
        result.append(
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
    return result


def adoption_records(tx, adoption, *, _originals=None):
    """研究只读取自己采用的字段及原观测，不能借一个回执扫描其他研究。"""
    records = []
    for member in adoption["manifest_json"]["records"]:
        observation_id = UUID(member["observation_id"])
        row = _originals.get(observation_id, (None,))[0] if _originals is not None else (
            tx.connection.execute(
                select(observations).where(
                    observations.c.observation_id == observation_id
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise DesignConflict("Adoption observation is unavailable")
        values, lineage = _originals[observation_id][1:] if _originals is not None else observation_values(tx, observation_id)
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


def adopted_tasks(tx, task_ids):
    """批量读取当前主体可见采用；返回按task_id索引的原单条回执，缺采用不补造。"""
    identities = tuple(dict.fromkeys(task_ids))
    if not identities:
        return {}
    adopted = tx.connection.execute(select(adoptions).where(adoptions.c.task_id.in_(identities))).mappings().all()
    observation_ids = {UUID(member["observation_id"]) for adoption in adopted for member in adoption["manifest_json"]["records"]}
    originals = {}
    if observation_ids:
        rows = tx.connection.execute(select(observations).where(observations.c.observation_id.in_(observation_ids))).mappings().all()
        values = observation_values_batch(tx, [row["observation_id"] for row in rows])
        originals = {row["observation_id"]: (row, *values[row["observation_id"]]) for row in rows}
    return {row["task_id"]: {**dict(row), "records": adoption_records(tx, row, _originals=originals),
        "submitted_at": row["created_at"]} for row in adopted}


def adopted_task(tx, task_id):
    """旧任务视图仍用回执表示完成，新回执来自本任务不可变采用关系。"""
    row = (
        tx.connection.execute(select(adoptions).where(adoptions.c.task_id == task_id))
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return {
        **dict(row),
        "records": adoption_records(tx, row),
        "submitted_at": row["created_at"],
    }
