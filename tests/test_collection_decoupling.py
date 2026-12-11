# -*- coding: utf-8 -*-
# @Time    : 2026/12/09 20:31
# @Author  : Codex
# @File    : test_collection_decoupling.py
"""在隔离真库用实际番茄模板与业务 API 验证独立作业、共用观测及旧入口。"""

from copy import deepcopy
from uuid import UUID, uuid4

from sqlalchemy import select

from modarchitect.persistence.base import internal_principal
from modarchitect.persistence.shared_collection_tables import adoptions, members

from modarchitect.collection_catalog import plan_selection
from modarchitect.contracts.research.drafts import draft_file
from modarchitect.shared_collection_rules import geometry_identity
from modarchitect.study_templates import template
from batch_shared_fixtures import BASE, HEADERS, post
from test_cross_frequency_alignment import tomato_client as tomato_client
from test_curated_10_templates_production_e2e import (
    mlgrowth_stub_url as mlgrowth_stub_url,
)

POINT = "agri-quadrat-553"
DAY = "2026-10-02"
GROWTH = "manual_tomato_plant_growth_survey"
FRESH = "manual_tomato_plant_fresh_biomass"
STEM_PLAN = "tomato-rootzone-irrigation-stem-growth"
FRESH_PLAN = "tomato-morphology-fresh-mass"
YIELD_PLAN = "tomato-soil-fertility-fruit-yield"


def _publish(client, name, company):
    """只修改观测日期与排程，三个研究保留版本化模板的作物、来源、端口及单位。"""
    record = template(name)
    plan = deepcopy(record["definition"])
    plan["layout"]["study_template"] = {"id": name, "sha256": record["sha256"]}
    plan["observation_windows"] = [
        {"start_month_day": "10-02", "end_month_day": "10-02"}
    ]
    plan["collection_timing"] = {"version": "2.0"}
    plan.pop("collection_plan", None)
    resolved = (
        client.post(
            "/api/v1/model-center/collection-items/resolve",
            json=plan_selection(plan).model_dump(mode="json"),
        )
        .raise_for_status()
        .json()
    )
    assert not resolved["unresolved"]
    items = [item for cat in resolved["categories"] for item in cat["items"]]
    plan["collection_plan"] = [
        {
            "item_code": item["item_code"],
            "item_version": item["item_version"],
            "interval_days": 1,
            **(
                {"local_time": "02:00"}
                if item["is_automatic"]
                else {"completion_window": {"duration_days": 1}}
            ),
        }
        for item in items
    ]
    saved = (
        post(
            client,
            "/design-saves",
            {"configuration": draft_file(plan)},
            company=company,
        )
        .raise_for_status()
        .json()
    )
    design_id = saved["design_id"]
    version = (
        post(
            client,
            f"/design-drafts/{design_id}/publish",
            {"expected_revision": saved["revision"]},
            company=company,
        )
        .raise_for_status()
        .json()
    )
    return version, items


def _request(
    client,
    version,
    items,
    company,
    *,
    collector="12590",
    tail=0.0,
    dated=False,
    site_id=418,
):
    """地块 418、FQ-01、真实业务日期与人员，坐标和登记品种使用隔离资料。"""
    study = {
        "design_id": version["design_id"],
        "design_version_id": version["design_version_id"],
        "name": "番茄（试验）",
        "provider_name": "batch_acceptance",
        "company_id": company,
        "site_id": site_id,
        "entity_id": 1,
        "entity_info_id": 553,
        "crop_variety_no": "sim-tomato",
        "sowing_date": "2026-08-01",
        "harvest_date": "2026-10-22",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [[116, 39], [116.01, 39], [116.01, 39.01], [116, 39.01], [116, 39]]
            ],
        },
        "sampling_points": [
            {
                "point_ref": POINT,
                "name": "FQ-01",
                "geometry": {"type": "Point", "coordinates": [116.003 + tail, 39.003]},
            }
        ],
        "collection_locations": [],
    }
    for item in items:
        point = POINT if item["requires_sampling_points"] else None
        study["collection_locations"].append(
            {
                "item_code": item["item_code"],
                "item_version": item["item_version"],
                "point_refs": [point] if point else [],
                **(
                    {}
                    if item["is_automatic"]
                    else {
                        "collectors": [{"point_ref": point, "collector_ref": collector}]
                    }
                ),
            }
        )
    required = (
        post(client, "/studies/collection-requirements", study, company=company)
        .raise_for_status()
        .json()
    )
    rows = []
    for rule in required["manual_rules"]:
        unit = rule["unit_kind"]
        binding = {
            "rule_code": rule["rule_code"],
            "field_ref": required["objects"][0]["object"]["field_ref"],
            "point_ref": None if unit == "field_season" else POINT,
            "variety_no": "sim-tomato",
            "collector_ref": collector,
        }
        if unit in {"plant", "quadrat"}:
            if dated and unit == "plant":
                binding["samples_by_date"] = {DAY: [POINT + "-20261002"]}
            else:
                # 这里同一株只采收一次；跨日期不得复用破坏性样株。
                binding["sample_refs"] = [POINT]
            assert rule["sample_identity_mode"] == (
                "unique_per_date"
                if rule["requires_unique_sample_per_date"]
                else "stable_across_dates"
            )
        rows.append(binding)
    return {"study": study, "collection": {"bindings": rows, "auto_train": False}}


def _jobs(client, company, **filters):
    """省略人员时按地块找全部工作，同企业之外看不到作业。"""
    return (
        client.get(
            BASE + "/collection-jobs",
            headers=HEADERS,
            params={
                "provider_name": "batch_acceptance",
                "company_id": company,
                "start_date": DAY,
                "end_date": DAY,
                **filters,
            },
        )
        .raise_for_status()
        .json()
    )


def _implement(client, body, company):
    """确认实施并返回真实应用研究成员身份。"""
    response = post(client, "/studies/implement", body, company=company)
    assert response.status_code == 201, response.text
    from manual_dispatch_fixtures import materialize_study

    materialize_study(client, response.json()["study"]["study_id"])
    return response.json()["study"]["study_id"]


def test_plot_418_three_tomato_templates_share_growth_survey_and_preserve_harvest(
    tomato_client,
):
    """同日同株同人仅一次调查，两个研究的采用保留来源；鲜重、土壤和商品果任务独立。"""
    client = tomato_client
    company = 1000 + uuid4().int % 1000000000
    stem, stem_items = _publish(client, STEM_PLAN, company)
    fresh, fresh_items = _publish(client, FRESH_PLAN, company)
    harvest, harvest_items = _publish(client, YIELD_PLAN, company)

    dated = _request(client, fresh, fresh_items, company, dated=True, tail=1e-12)
    initial = (
        post(client, "/studies/collection-preview", dated, company=company)
        .raise_for_status()
        .json()
    )
    assert initial["deduplication_warnings"] == []
    stem_id = _implement(client, _request(client, stem, stem_items, company), company)

    warning = (
        post(
            client,
            "/studies/collection-preview",
            dated,
            company=company,
            query={"offset": 0, "limit": 1},
        )
        .raise_for_status()
        .json()
    )
    assert warning["preview_sha256"] == initial["preview_sha256"]
    assert len(warning["deduplication_warnings"]) == 1, warning[
        "deduplication_warnings"
    ]
    hint = warning["deduplication_warnings"][0]
    assert (hint["sample_ref"], hint["recommended_sample_ref"]) == (
        POINT + "-20261002",
        POINT,
    )
    assert (
        hint["code"] == "non_destructive_dated_sample_ref"
        and hint["business_date"] == DAY
    )
    batch_study = {
        key: value
        for key, value in dated["study"].items()
        if key not in {"design_id", "design_version_id"}
    }
    batch = {
        "design_id": fresh["design_id"],
        "design_version_id": fresh["design_version_id"],
        "entries": [
            {
                "client_item_id": "plot-418",
                "study": batch_study,
                "collection": dated["collection"],
            }
        ],
    }
    batch_response = post(
        client, "/study-batches/collection-preview", batch, company=company
    )
    assert batch_response.status_code == 200, batch_response.text
    batch_preview = batch_response.json()
    assert batch_preview["entries"][0]["deduplication_warnings"] == [hint]

    fresh_id = _implement(
        client, _request(client, fresh, fresh_items, company, tail=1e-12), company
    )
    yield_id = _implement(
        client, _request(client, harvest, harvest_items, company), company
    )
    jobs = _jobs(client, company, site_id=418)["items"]
    (growth,) = [row for row in jobs if row["scope"]["item_code"] == GROWTH]
    (fresh_job,) = [row for row in jobs if row["scope"]["item_code"] == FRESH]
    assert growth["job_id"] == hint["existing_job_id"] != fresh_job["job_id"]
    assert growth["window"] == {"start_date": DAY, "end_date": DAY}
    assert growth["physical_scope"]["point_name"] == "FQ-01"
    assert growth["physical_scope"]["sample_ref"] == POINT
    assert {m["study_id"] for m in growth["members"]} == {fresh_id, stem_id}
    assert {m["design_id"] for m in growth["members"]} == {
        fresh["design_id"],
        stem["design_id"],
    }
    assert {m["study_id"] for m in fresh_job["members"]} == {fresh_id}
    assert yield_id in {m["study_id"] for row in jobs for m in row["members"]}
    assert set(growth["form"]["fields"]) == {"stem_diameter"}
    assert set(fresh_job["form"]["fields"]) == {"stem_leaf_fresh_mass"}

    # 从旧单任务入口填写一次，仍然应回读到唯一的强类型原观测并得到两个采用。
    member = next(row for row in growth["members"] if row["study_id"] == stem_id)
    legacy_body = {
        "object": growth["scope"]["object"],
        "point_ref": POINT,
        "sample_ref": POINT,
        "variety_no": "sim-tomato",
        "entry_format": "indicator_results_v1",
        "observations": [
            {
                "record_ref": "SYNTHETIC-418-FQ01-STEM",
                "observed_on": DAY,
                "measurements": {"stem_diameter": {"value": 8.2, "unit": "mm"}},
            }
        ],
    }
    response = post(
        client,
        f"/studies/{stem_id}/collection-tasks/{member['task_id']}/submission",
        legacy_body,
        company=company,
    )
    assert response.status_code == 200, response.text
    done = next(
        row
        for row in _jobs(client, company, collector_ref="12590", entity_info_id=553)[
            "items"
        ]
        if row["job_id"] == growth["job_id"]
    )
    assert done["status"] == "completed" and len(done["observations"]) == 1
    assert done["observations"][0]["observed_on"] == DAY
    assignee = internal_principal(
        {"source": "batch_acceptance", "company_id": company, "subject": "business_api"}
    )
    with client.app.state.design_service.store.transaction(assignee) as tx:
        adopted = tx.connection.execute(
            select(adoptions.c.submission_id, adoptions.c.manifest_json)
            .join(members, members.c.member_id == adoptions.c.member_id)
            .where(members.c.job_id == UUID(growth["job_id"]))
        ).all()
    assert len({row.submission_id for row in adopted}) == 2
    assert {row.manifest_json["records"][0]["observation_id"] for row in adopted} == {
        done["observations"][0]["observation_id"]
    }
    assert all(
        m["required_fields"] == ["stem_diameter"] and m["status"] == "completed"
        for m in done["members"]
    )
    assert _jobs(client, company + 1, site_id=418)["items"] == []
    destructive_conflict = post(
        client,
        "/studies/implement",
        _request(client, fresh, fresh_items, company, collector="12591"),
        company=company,
    )
    assert destructive_conflict.status_code == 409, destructive_conflict.text
    assert (
        len(
            [
                row
                for row in _jobs(client, company, site_id=418)["items"]
                if row["scope"]["item_code"] == FRESH
            ]
        )
        == 1
    )

    second_id = _implement(
        client, _request(client, stem, stem_items, company, collector="12591"), company
    )
    distinct = [
        row
        for row in _jobs(client, company, site_id=418)["items"]
        if row["scope"]["item_code"] == GROWTH
    ]
    assert len(distinct) == 2
    assert {row["collector_ref"] for row in distinct} == {"12590", "12591"}
    assert {m["study_id"] for row in distinct for m in row["members"]} == {
        stem_id,
        fresh_id,
        second_id,
    }
    first_page = _jobs(client, company, site_id=418, limit=1)
    assert first_page["has_more"] and first_page["next_offset"] == 1
    assert (
        first_page["items"][0]["job_id"]
        != _jobs(client, company, site_id=418, offset=1, limit=1)["items"][0]["job_id"]
    )


def test_geometry_fingerprint_keeps_movement_and_holes():
    """尾差、顶点起点和方向可归一，真实位置偏移和内环几何为独立证据。"""
    geometry = {
        "type": "Polygon",
        "coordinates": [
            [[116, 39], [116.01, 39], [116.01, 39.01], [116, 39.01], [116, 39]],
            [
                [116.001, 39.001],
                [116.002, 39.001],
                [116.002, 39.002],
                [116.001, 39.001],
            ],
        ],
    }
    outer, hole = geometry["coordinates"]
    reversed_outer = [outer[2], outer[1], outer[0], outer[3], outer[2]]
    reordered = {"coordinates": [reversed_outer, hole[::-1]], "type": "Polygon"}
    assert geometry_identity(geometry) == geometry_identity(reordered)
    assert geometry_identity(geometry) != geometry_identity(
        {"type": "Polygon", "coordinates": [outer]}
    )
    assert geometry_identity(
        {"type": "Point", "coordinates": [116, 39]}
    ) != geometry_identity({"type": "Point", "coordinates": [116.0000001, 39]})


def test_cross_version_sharing_checks_field_contract_and_builds_precise_union(
    tomato_client, monkeypatch
):
    """真实登记、录入与采用；仅在冻结边界注入尚未发布的第二版同规程冻结合同。"""
    from modarchitect import shared_collection_rules
    from modarchitect.study_loop import StudyCollectionLoop

    client = tomato_client
    company = 1000 + uuid4().int % 1000000000
    stem, stem_items = _publish(client, STEM_PLAN, company)
    fruit, fruit_items = _publish(client, "tomato-microclimate-fruit-set", company)
    original_scope = _request(client, stem, stem_items, company)
    original_id = _implement(client, original_scope, company)
    fruit_scope = _request(client, fruit, fruit_items, company)

    read_archive = shared_collection_rules.archive_item
    freeze = StudyCollectionLoop.rules_for
    archive_version = next(
        row["item_version"] for row in stem_items if row["item_code"] == GROWTH
    )
    variant_code, variant_version = GROWTH + "_variant", "2026-12-09.test"
    conflict = False

    def archive(code, version):
        """以真实归档规程为基准提供测试专用的兼容项版本。"""
        if (code, version) == (variant_code, variant_version):
            return read_archive(GROWTH, archive_version)
        return read_archive(code, version)

    def rules_for(self, study, *args, **kwargs):
        """注入新冻结版本或字段科学冲突，实际 SQL 触发器仍核对冻结规则及窗口。"""
        result = freeze(self, study, *args, **kwargs)
        locations = study["context_json"]["collection_locations"]
        location = next(
            row
            for row in locations
            if (row["item_code"], row["item_version"]) == (GROWTH, archive_version)
        )
        locations.append(
            {**location, "item_code": variant_code, "item_version": variant_version}
        )
        for rule in result["manual_rules"]:
            if rule["item_code"] == GROWTH:
                rule.update(
                    item_code=variant_code,
                    item_version=variant_version,
                    form_version="2026-12-09.test",
                )
                if conflict:
                    field = rule["indicators"][0]
                    field["validation_schema"] = {
                        **field["validation_schema"],
                        "maximum": 17,
                    }
        return result

    monkeypatch.setattr(shared_collection_rules, "archive_item", archive)
    monkeypatch.setattr(StudyCollectionLoop, "rules_for", rules_for)
    fruit_id = _implement(client, fruit_scope, company)
    growth = [
        row
        for row in _jobs(client, company, site_id=418)["items"]
        if row["physical_scope"]["profile_code"] == "plant_growth_survey"
    ]
    assert len(growth) == 1
    union = growth[0]
    assert {m["study_id"] for m in union["members"]} == {original_id, fruit_id}
    assert {tuple(m["required_fields"]) for m in union["members"]} == {
        ("stem_diameter",),
        ("fruit_set_count",),
    }
    assert set(union["form"]["fields"]) == {"stem_diameter", "fruit_set_count"}

    conflict = True
    incompatible_id = _implement(client, original_scope, company)
    growth = [
        row
        for row in _jobs(client, company, site_id=418)["items"]
        if row["physical_scope"]["profile_code"] == "plant_growth_survey"
    ]
    assert len(growth) == 2
    incompatible = next(row for row in growth if row["job_id"] != union["job_id"])
    assert [member["study_id"] for member in incompatible["members"]] == [
        incompatible_id
    ]

    response = post(
        client,
        f"/collection-jobs/{union['job_id']}/submission",
        {
            "revision_sha256": union["revision_sha256"],
            "observations": [
                {
                    "record_ref": "SYNTHETIC-CROSS-VERSION",
                    "observed_on": DAY,
                    "measurements": {
                        code: {
                            "value": value,
                            "unit": union["form"]["fields"][code]["unit"],
                        }
                        for code, value in {
                            "stem_diameter": 8.2,
                            "fruit_set_count": 3,
                        }.items()
                    },
                }
            ],
        },
        company=company,
        query={"collector_ref": "12590"},
    )
    assert response.status_code == 200, response.text
    assert len(response.json()["observation_ids"]) == 1
    assert {row["study_id"] for row in response.json()["adoptions"]} == {
        original_id,
        fruit_id,
    }


def test_openapi_publishes_collection_diagnostics_and_plot_filters():
    """发布合同描述实际诊断属性和作业筛选，保留预览中的其他既有字段。"""
    from modarchitect.api import create_app

    routes = create_app().openapi()["paths"]
    preview = routes[BASE + "/studies/collection-preview"]["post"]
    props = preview["responses"]["200"]["content"]["application/json"]["schema"][
        "properties"
    ]
    assert set(props) == {"frequency_alignment", "deduplication_warnings"}
    assert (
        props["deduplication_warnings"]["items"]["properties"]["existing_job_id"][
            "format"
        ]
        == "uuid"
    )
    batch = routes[BASE + "/study-batches/collection-preview"]["post"]
    entries = batch["responses"]["200"]["content"]["application/json"]["schema"][
        "properties"
    ]["entries"]
    assert entries["items"]["properties"] == props
    draft = routes[BASE + "/design-drafts/{design_id}/check"]["post"]
    assert (
        "frequency_alignment"
        in draft["responses"]["200"]["content"]["application/json"]["schema"][
            "properties"
        ]
    )
    params = routes[BASE + "/collection-jobs"]["get"]["parameters"]
    assert {p["name"] for p in params if not p["required"]} >= {
        "collector_ref",
        "site_id",
        "entity_info_id",
    }
