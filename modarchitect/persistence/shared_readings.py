# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 15:02
# @Author  : Codex
# @File    : shared_readings.py
"""同一作业、点位、实测日的仪器读数。仅原始数值入正式类型列。"""

from uuid import UUID

from sqlalchemy import text

from ..point_readings import CODES
from .base import DesignConflict


def insert_readings(tx, series, row, capture_id):
    """一次参数化写入，保留行级授权、数值检查、外键和提交事务。"""
    tx.connection.execute(text(f"""
        INSERT INTO public.research_shared_micro_environment
          (result_id,observation_id,capture_id,reading_no,{','.join(CODES)})
        SELECT :result,:observation,:capture,n,{','.join(f"split_part(line,',',{i})::numeric" for i in range(1, len(CODES)+1))}
        FROM string_to_table(:data, chr(10)) WITH ORDINALITY AS input(line,n)
    """), dict(result=row["result_id"], observation=row["observation_id"], capture=capture_id, data=series.readings))


def read_results(tx, keys):
    """逐原件按主键顺序聚合。三列同时限定归属，防止跨观测或回执拼接。"""
    result_ids, observation_ids, capture_ids = zip(*keys)
    sums = ",".join(f"sum({key}) AS {key}" for key in CODES)
    query = text(f"""
        SELECT r.result_id, r.observation_id, r.capture_id, cap.manifest_json->'series' AS series,
               item.n, item.lo, item.hi, item.digest, {','.join(CODES)}
        FROM unnest(CAST(:results AS uuid[]), CAST(:observations AS uuid[]), CAST(:captures AS uuid[]))
          AS r(result_id, observation_id, capture_id)
        JOIN public.research_collection_captures cap ON cap.capture_id=r.capture_id
        CROSS JOIN LATERAL (
            SELECT count(*) AS n,min(reading_no) AS lo,max(reading_no) AS hi,{sums},
                   encode(sha256(convert_to(string_agg(concat_ws(',',{','.join(CODES)}),
                        chr(10) ORDER BY reading_no),'UTF8')),'hex') AS digest
            FROM public.research_shared_micro_environment v
            WHERE v.result_id=r.result_id AND v.observation_id=r.observation_id AND v.capture_id=r.capture_id
        ) item
    """)
    params = dict(results=list(result_ids), observations=list(observation_ids), captures=list(capture_ids))
    for result in tx.connection.execute(query, params).mappings():
        row = dict(result)
        series = row["series"]
        n = row["n"]
        if series is None:
            if n != 1 or row["hi"] != 0:
                raise DesignConflict("Single observation lost its original reading")
        else:
            if (row["lo"] != 1 or row["hi"] != n or series.get("count") != n
                    or series.get("sha256") != row["digest"] or UUID(series["result_id"]) != row["result_id"]):
                raise DesignConflict("Instrument reading series failed verification")
            for key in CODES:
                row[key] /= n
        yield row
