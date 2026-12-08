# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 16:38
# @Author  : Codex
# @File    : batch_shared_fixtures.py
"""共享采集验收仅替换外部目录批准与品种登记边界，研究持久化使用真实低权PG。"""

from copy import deepcopy
import os
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from modarchitect.api import create_app
from modarchitect.collection_archives import (
    archive_manifest,
    archive_profile,
    CollectionCatalogRows,
)
from modarchitect.contracts.research.drafts import draft_file
from modarchitect.persistence.collection_catalog_store import CollectionCatalogStore
from modarchitect.study_templates import template
from modarchitect.system_inputs import configure_input


HEADERS = {"X-Modarchitect-Api-Key": "isolated-batch-shared-key"}
SCOPE = {"provider_name": "batch_acceptance", "company_id": 1}
BASE = "/api/v1/research"


def exact_catalog_rows():
    """从正式manifest/profile生成明确模拟的已审核外部目录行，不修改任何实际资格。"""
    result = []
    for item in archive_manifest()["items"]:
        profile = archive_profile(item["profile_code"])
        columns = {field["code"]: field for field in profile["columns"]}
        for mapping in item["mappings"]:
            column = columns[mapping["field_code"]]
            result.append(
                {
                    **mapping,
                    **{
                        key: item[key]
                        for key in (
                            "item_code",
                            "item_version",
                            "display_name",
                            "crop_code",
                            "form_code",
                            "form_version",
                        )
                    },
                    "collection_kind": "manual",
                    "state": "published",
                    "validation_rules": [],
                    "proposed_field_code": None,
                    "binding_state": "approved",
                    "eligible_for_new_plan": True,
                    "field_label": column["name"],
                    "observation_scales": [mapping["unit_kind"]],
                    "read_only": False,
                    "unit_code": column["unit"],
                    "unit_label": column["unit"],
                    "validation_schema": column["schema"],
                }
            )
    return result


def plan_case():
    """构造真实固定来源及方法的玉米因素/LAI预测方案；数值样例另行明确模拟。"""
    definition = deepcopy(template("soil-weather-lai")["definition"])
    inputs = [
        configure_input(
            "sampling_indicator:soil_nitrate_n_0_20cm@1.0.0", {}, "covariate"
        ),
        configure_input("sampling_indicator:lai@1.1.0", {}, "target"),
    ]
    definition.update(
        name="隔离验收：土壤硝态氮与玉米LAI",
        crop_code="maize",
        variables=[item["variable"] for item in inputs],
        collection_requirements=[item["requirement"] for item in inputs],
    )
    definition["composition"]["nodes"][0]["component"] = {
        "code": "multivariate_linear_training",
        "revision": 2,
    }
    definition["input_recipes"]["observations"]["variable_codes"] = [
        "soil_nitrate_n_0_20cm",
        "lai",
    ]
    definition["input_recipes"]["regression_config"] = {
        "kind": "configuration",
        "runtime_fields": {},
        "value": {
            "features": ["soil_nitrate_n_0_20cm"],
            "targets": ["lai"],
            "training_end": "2025-04-09",
        },
    }
    definition["evaluation"]["target_codes"] = ["lai"]
    definition["observation_windows"] = [
        {"start_month_day": "04-01", "end_month_day": "04-12"}
    ]
    definition["collection_timing"] = {"version": "2.0"}
    for key in ("layout",):
        definition.pop(key, None)
    items = [
        item
        for item in archive_manifest()["items"]
        if item["crop_code"] == "maize"
        and any(
            row["catalog_key"]
            in {
                "sampling_indicator:soil_nitrate_n_0_20cm@1.0.0",
                "sampling_indicator:lai@1.1.0",
            }
            for row in item["mappings"]
        )
    ]
    definition["collection_plan"] = [
        {
            "item_code": item["item_code"],
            "item_version": item["item_version"],
            "enabled": True,
            "interval_days": 1,
            "completion_window": {"duration_days": 1},
            "growth_stages": {"mode": "all"},
        }
        for item in items
    ]
    return definition


@pytest.fixture
def research_client(monkeypatch, tmp_path):
    """目录批准和上游品种为外部替身，HTTP/鉴权/领域校验及PG读写不替换。"""
    address = os.getenv("MODARCHITECT_TEST_DATABASE_URL")
    if not address:
        pytest.skip("Requires the explicitly isolated PostgreSQL acceptance database")
    rows = exact_catalog_rows()

    def read_catalog(self, keys=None):
        """只提供准确来源行，未知键不伪造；明确标记为工程边界模拟。"""
        wanted = set(keys) if keys is not None else None
        selected = [
            row for row in rows if wanted is None or row["catalog_key"] in wanted
        ]
        return CollectionCatalogRows(
            selected,
            archive_installed=True,
            installed_versions=(archive_manifest()["version"],),
        )

    def registration(crop, number):
        """仅用明确模拟的匹配作物/品种登记，不联系真实业务系统。"""
        if number != "sim-" + crop:
            raise ValueError("Simulated variety does not belong to this crop")
        return {"crop_code": crop, "variety_no": number, "variety_name": "工程模拟品种"}

    monkeypatch.setattr(CollectionCatalogStore, "read", read_catalog)
    monkeypatch.setattr(
        "modarchitect.crop_varieties.read_variety_registration", registration
    )
    monkeypatch.setenv("MODARCHITECT_WORKSPACE_PATH", str(tmp_path / "workspaces"))
    with TestClient(
        create_app(
            database_url=address,
            api_key=HEADERS["X-Modarchitect-Api-Key"],
            authentication_mode="api_key",
        )
    ) as client:
        yield client


def post(client, path, body, *, key=None, company=1, query=None):
    """通过可信业务后端入口发送请求，保留实际企业范围与幂等校验。"""
    return client.post(
        BASE + path,
        params={**SCOPE, "company_id": company, **(query or {})},
        json=body,
        headers={**HEADERS, "Idempotency-Key": key or str(uuid4())},
    )


def publish(client, definition=None):
    """从正式保存及发布协议取得准确版本，不伪造研究/版本行。"""
    definition = definition or plan_case()
    response = post(
        client, "/design-saves", {"configuration": draft_file(definition), **SCOPE}
    )
    assert response.status_code in {200, 201}, response.text
    saved = response.json()
    response = post(
        client,
        "/design-drafts/" + saved["design_id"] + "/publish",
        {"expected_revision": saved["revision"]},
    )
    assert response.status_code in {200, 201}, response.text
    version = response.json()
    return {**saved, "configuration": {"definition": definition}}, version


def binding(saved, version, *, site=101, collector="C1"):
    """每块地拥有自己的对象/周期与局部P01；不同site不共享实际位置身份。"""
    definition = saved["configuration"]["definition"]
    offset = ((site - 101) % 100) * 0.02
    return {
        **SCOPE,
        "design_id": saved["design_id"],
        "design_version_id": version["design_version_id"],
        "name": "模拟地块" + str(site),
        "site_id": site,
        "entity_id": 201,
        "entity_info_id": 301,
        "crop_variety_no": "sim-maize",
        "sowing_date": "2025-04-01",
        "harvest_date": "2025-08-01",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [116 + offset, 39],
                    [116.01 + offset, 39],
                    [116.01 + offset, 39.01],
                    [116 + offset, 39.01],
                    [116 + offset, 39],
                ]
            ],
        },
        "sampling_points": [
            {
                "point_ref": "P01",
                "name": "本地块采样单元",
                "geometry": {
                    "type": "Point",
                    "coordinates": [116.003 + offset, 39.003],
                },
            }
        ],
        "collection_locations": [
            {
                "item_code": item["item_code"],
                "item_version": item["item_version"],
                "point_refs": ["P01"],
                "collectors": [{"point_ref": "P01", "collector_ref": collector}],
            }
            for item in definition["collection_plan"]
        ],
    }


def application_payload(client, study):
    """由真实需求返回的规则和对象生成逐项绑定，不猜测rule_code或内部对象引用。"""
    response = post(client, "/studies/collection-requirements", study)
    assert response.status_code == 200, response.text
    required = response.json()
    field = required["objects"][0]["object"]["field_ref"]
    collectors = {
        (row["item_code"], row["item_version"]): row["collectors"][0]["collector_ref"]
        for row in study["collection_locations"]
    }
    return {
        "study": study,
        "collection": {
            "auto_train": False,
            "bindings": [
                {
                    "rule_code": rule["rule_code"],
                    "field_ref": field,
                    "point_ref": "P01",
                    "variety_no": "sim-maize",
                    "collector_ref": collectors[
                        rule["item_code"], rule["item_version"]
                    ],
                }
                for rule in required["manual_rules"]
            ],
        },
    }
