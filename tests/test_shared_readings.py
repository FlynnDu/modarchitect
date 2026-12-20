# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 15:04
# @Author  : Codex
# @File    : test_shared_readings.py
"""真实番茄研究下验证逐行正式入库、回执幂等和日均读回。"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from modarchitect.collection_archives import ARCHIVE_VERSIONS, archive_manifest, current_manual_routes
from modarchitect.collection_catalog import _archive_view
from modarchitect.persistence.base import DesignConflict, internal_principal
from modarchitect.persistence.shared_readings import read_results
from batch_shared_fixtures import BASE, HEADERS, SCOPE, post, publish
from manual_dispatch_fixtures import materialize_study
from test_cross_frequency_alignment import MICRO, TARGET, _preview, _tomato_application, _tomato_plan
from test_cross_frequency_alignment import tomato_client as tomato_client, mlgrowth_stub_url as mlgrowth_stub_url


def prepare_study(client, days=25):
    """正式模板实施单季次和固定样株，两项同日匹配。"""
    plan = _tomato_plan(client)
    plan["observation_windows"][0]["end_month_day"] = f"05-{days:02}"
    for item in plan["collection_plan"]:
        item["interval_days"] = 1
    for req in plan["collection_requirements"]:
        if req["variable_code"] in MICRO:
            req["daily_aggregation"] = "mean"
    saved, version = publish(client, plan)
    site = 10000 + uuid4().int % 900000
    body = _tomato_application(client, saved, version, site=site)
    review = _preview(client, body)
    assert review["model_data_coverage"]["complete_rows"] == days
    result = post(client, "/studies/implement", {**body, "preview_sha256": review["preview_sha256"]})
    study = result.raise_for_status().json()["study"]["study_id"]
    materialize_study(client, study)
    return study, site


def daily_jobs(client, site, days=25):
    """从实际人员入口取作业和冻结单位。"""
    jobs = client.get(BASE + "/collection-jobs", headers=HEADERS, params={
        **SCOPE, "collector_ref": "C1", "site_id": site, "limit": 50,
        "start_date": "2025-05-01", "end_date": f"2025-05-{days:02}",
    }).raise_for_status().json()["items"]
    assert len(jobs) == days * 2
    return sorted(jobs, key=lambda j: j["window"]["start_date"])


def instrument(job, readings):
    """以采集表单的真实单位构造完整命令。"""
    day = job["window"]["start_date"]
    return dict(format="point_readings_v1", revision_sha256=job["revision_sha256"],
                observed_on=day, record_ref="P01-" + day, columns=list(MICRO),
                units={k: job["form"]["fields"][k]["unit"] for k in MICRO}, readings=readings)


def test_shared_point_readings(tomato_client):
    """越界和单位错误均不得落库，重复采用只保留一份明细。"""
    client = tomato_client
    _, site = prepare_study(client, 3)
    job = next(row for row in daily_jobs(client, site, 3) if TARGET not in row["form"]["fields"])
    path = "/collection-jobs/" + job["job_id"]
    body = instrument(job, "500,410,22,0.30\n502,412,24,0.40")

    def submit(data, person="C1"):
        """固定请求身份验证回滚与幂等。"""
        return post(client, path + "/submission", data, query={"collector_ref": person}, key="series-acceptance")

    assert submit(body, "another").status_code in (403, 404)
    for change in (dict(columns=list(reversed(body["columns"]))),
                   dict(readings="500,410,22,0.30"),
                   dict(readings="500,410,22,0.30\n502,412,24,-0.00"),
                   dict(readings="500,410,22,0.30\n502,412,24,1.1"),
                   dict(readings="500,410,22,0.30\n502,412,24,NaN"),
                   dict(units={**body["units"], "canopy_air_co2_ppm": "celsius"}),
                   dict(observed_on="2025-05-31")):
        assert submit({**body, **change}).status_code == 422
    first = submit(body).raise_for_status().json()
    assert len(first["adoptions"]) == 1 and first == submit(body).raise_for_status().json()
    assert submit({**body, "readings": body["readings"].replace("500", "505")}).status_code == 409
    detail = client.get(BASE + path, params={**SCOPE, "collector_ref": "C1"}, headers=HEADERS)
    row, = detail.raise_for_status().json()["observations"]
    assert row["measurements"]["canopy_ppfd_observed"]["value"] == 501
    assert row["measurements"]["substrate_water_content_observed"]["value"] == 0.35
    source = row["source_fields"]["canopy_air_co2_ppm"]
    assert source["series"]["count"] == 2
    # 即便能读取这一回执，错配观测也不能从相同 result_id 借到读数。
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": 1, "subject": "business_api"})
    store = client.app.state.research_runtime.designs.store
    result, capture = UUID(source["result_id"]), UUID(source["capture_id"])
    with store.transaction(owner) as tx:
        with pytest.raises(DesignConflict, match="failed verification"):
            list(read_results(tx, [(result, uuid4(), capture)]))
        assert not list(read_results(tx, [(result, UUID(row["observation_id"]), uuid4())]))


def test_exact_manual_storage_routes(tomato_client):
    """数据库、目录和 27 类正式表一致，历史项不被同名新版本替换。"""
    from modarchitect.persistence.shared_collection_tables import RESULT_TABLES
    from modarchitect.persistence.platform_codes import COLLECTION_TYPES

    routes = current_manual_routes()
    assert len(routes) == 190 and set(routes.values()) == {t.name for t in RESULT_TABLES.values()}
    engine = tomato_client.app.state.research_runtime.designs.store.engine
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT item_code,item_version,storage_relation::text
              FROM collection_catalog.collection_item_versions
             WHERE collection_kind=(SELECT code FROM platform_classifications
                                    WHERE family='COLLECTION_CHANNEL' AND symbol='MANUAL')
        """).columns(**{k: COLLECTION_TYPES[k] for k in ("item_code", "item_version")})).all()
    assert {(code, v): table for code, v, table in rows if table.startswith("research_shared_")} == routes
    for version in ARCHIVE_VERSIONS:
        for item in archive_manifest(version)["items"]:
            ref = item["item_code"], item["item_version"]
            assert _archive_view(item).storage_table == routes.get(ref, "research_obs_" + item["profile_code"])
