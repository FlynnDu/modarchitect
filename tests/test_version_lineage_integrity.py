# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 23:11
# @Author  : Codex
# @File    : test_version_lineage_integrity.py
"""核验草稿编辑、新版发布及直接写库均不能改写既有实施版本。"""

from copy import deepcopy
from datetime import datetime, timedelta
import os
from uuid import UUID, uuid4

from fastapi.encoders import jsonable_encoder
import pytest
from sqlalchemy import create_engine, delete, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.plans import InputRecipe
from modarchitect.persistence.schema import studies, versions
from modarchitect.runtime.workspace import COOKIE, principal
from modarchitect.studies import ResearchStudies
from test_research_runtime import BASE, WRITE, runtime_clients as runtime_clients


def publish_example(client) -> tuple[dict, dict, dict]:
    """经正式保存发布接口建立合成工程样例，不授予真实采集资格。"""
    example = client.get(BASE + "/examples/multivariable").raise_for_status().json()
    saved = client.post(
        BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
        json={"definition": example["definition"], "version_name": "版本隔离基线", "data_kind": "synthetic"},
    ).raise_for_status().json()
    version = client.post(
        BASE + "/plans/" + saved["design_id"] + "/publish", headers=WRITE,
        json={"expected_revision": saved["revision"]},
    ).raise_for_status().json()
    assert identity_sha256(version["definition"]) == version["contract_sha256"]
    return example, saved, version


def apply_version(client, example: dict, version: dict, field: str) -> dict:
    """显式指定准确发布版本与独立地块，建立新的实施身份。"""
    obj = {**example["observations"]["rows"][0]["object"], "field_ref": field}
    dates = [row["business_date"] for row in example["observations"]["rows"]]
    return client.post(
        BASE + "/studies", headers={**WRITE, "Idempotency-Key": str(uuid4())},
        json={"design_version_id": version["design_version_id"],
              "observation_start": min(dates), "observation_end": max(dates),
              "objects": [{"object": obj, "reference_point": {"latitude": 39, "longitude": 116}}]},
    ).raise_for_status().json()


def assert_applied_version(client, instance: dict, expected: dict) -> None:
    """经实例接口及实际执行前的装配入口回读原版本正文和摘要。"""
    path = BASE + "/studies/" + instance["study_id"]
    assert client.get(path).raise_for_status().json() == instance
    owner = principal(client.cookies.get(COOKIE))
    study, version = ResearchStudies(client.app.state.research_runtime).applied(owner, UUID(instance["study_id"]))
    assert str(study["design_version_id"]) == expected["design_version_id"]
    actual_fields, expected_fields = jsonable_encoder(version), deepcopy(expected)
    assert datetime.fromisoformat(actual_fields.pop("published_at")) == datetime.fromisoformat(expected_fields.pop("published_at"))
    assert actual_fields == expected_fields
    assert identity_sha256(version["definition"]) == expected["contract_sha256"]


def test_unpublished_edits_and_new_publication_preserve_old_field_snapshots(runtime_clients):
    """V01/V02：两地块采用旧版，新草稿和新版均不改旧快照，且旧版仍可再次实施。"""
    client, other = runtime_clients
    example, saved, first = publish_example(client)
    original = deepcopy(first)
    field_a = apply_version(client, example, first, "version-field-a")
    field_b = apply_version(client, example, first, "version-field-b")
    assert field_a["study_id"] != field_b["study_id"]
    assert field_a["objects"] != field_b["objects"]

    opened = client.post(
        BASE + "/design-versions/" + first["design_version_id"] + "/drafts",
        headers={**WRITE, "Idempotency-Key": str(uuid4())},
    ).raise_for_status().json()
    changed = deepcopy(example["definition"])
    changed["name"] = "只在新草稿修改的研究名称"
    settings = next(row["value"] for row in changed["input_recipes"].values() if "features" in row.get("value", {}))
    assert len(settings["features"]) > 1
    settings["features"] = settings["features"][:-1]
    path = BASE + "/plans/" + saved["design_id"]
    edited = client.put(
        path, headers=WRITE,
        json={"definition": changed, "expected_revision": opened["revision"],
              "version_name": "版本隔离调整", "data_kind": "synthetic"},
    ).raise_for_status().json()
    current = client.get(path).raise_for_status().json()
    assert current["draft_state"] == "draft"
    assert current["configuration"]["definition"]["name"] == changed["name"]
    assert current["latest_version"]["design_version_id"] == original["design_version_id"]
    for instance in (field_a, field_b):
        assert_applied_version(client, instance, original)

    second = client.post(path + "/publish", headers=WRITE, json={"expected_revision": edited["revision"]}).raise_for_status().json()
    assert second["design_id"] == original["design_id"]
    assert second["design_version_id"] != original["design_version_id"]
    assert second["contract_sha256"] != original["contract_sha256"]
    assert second["definition"]["research_plan"]["name"] == changed["name"]
    published_recipes = second["definition"]["research_plan"]["input_recipes"]
    # 发布按合同补齐可选字段；按相同序列化形态比较，并独立核对用户修改的因素。
    assert published_recipes == {
        key: InputRecipe.model_validate(recipe).model_dump(mode="json")
        for key, recipe in changed["input_recipes"].items()
    }
    published_settings = next(row["value"] for row in published_recipes.values() if "features" in (row.get("value") or {}))
    assert published_settings["features"] == settings["features"]
    field_c = apply_version(client, example, second, "version-field-c")
    field_d = apply_version(client, example, original, "version-field-d")
    assert len({row["study_id"] for row in (field_a, field_b, field_c, field_d)}) == 4
    for instance in (field_a, field_b, field_d):
        assert_applied_version(client, instance, original)
    assert_applied_version(client, field_c, second)
    for instance in (field_a, field_b, field_c, field_d):
        assert other.get(BASE + "/studies/" + instance["study_id"]).status_code == 404


@pytest.mark.parametrize("entity,operation", [
    pytest.param("version", "update", id="version-update"),
    pytest.param("version", "delete", id="version-delete"),
    pytest.param("study", "update", id="study-update"),
    pytest.param("study", "delete", id="study-delete"),
])
def test_runtime_role_cannot_update_or_delete_frozen_version_or_study(runtime_clients, entity, operation):
    """V06：授权且能读目标行的非所有者角色被写权限拒绝，不能将零行写入当作保护。"""
    client, _ = runtime_clients
    example, _, version = publish_example(client)
    instance = apply_version(client, example, version, "immutable-field")
    owner = principal(client.cookies.get(COOKIE))
    store = client.app.state.design_service.store
    table = versions if entity == "version" else studies
    identity = UUID(version["design_version_id"] if entity == "version" else instance["study_id"])
    condition = table.c.design_version_id == identity if entity == "version" else table.c.study_id == identity
    with store.transaction(owner) as tx:
        privilege = tx.connection.execute(text("""
            SELECT r.rolsuper, r.rolbypassrls, pg_has_role(c.relowner, 'MEMBER') AS owns_relation
            FROM pg_class c JOIN pg_roles r ON r.rolname = current_user
            WHERE c.oid = CAST(:relation AS regclass)
        """), {"relation": "public." + table.name}).one()
        assert tuple(privilege) == (False, False, False)
        before = dict(tx.connection.execute(select(table).where(condition)).mappings().one())
    if operation == "delete":
        statement = delete(table).where(condition)
    elif entity == "version":
        statement = update(table).where(condition).values(version_name="禁止改写的已发布名称")
    else:
        statement = update(table).where(condition).values(observation_end=before["observation_end"] + timedelta(days=1))
    with pytest.raises(DBAPIError) as rejected:
        with store.transaction(owner) as tx:
            tx.connection.execute(statement)
    assert rejected.value.orig.sqlstate == "42501"
    with store.transaction(owner) as tx:
        assert dict(tx.connection.execute(select(table).where(condition)).mappings().one()) == before
    assert_applied_version(client, instance, version)


@pytest.mark.parametrize("entity,operation", [
    pytest.param("version", "update", id="version-update"),
    pytest.param("version", "delete", id="version-delete"),
    pytest.param("study", "update", id="study-update"),
    pytest.param("study", "delete", id="study-delete"),
])
def test_frozen_trigger_rejects_admin_update_or_delete_in_isolated_database(runtime_clients, entity, operation):
    """V06：仅在同一隔离库验证管理员也触发冻结约束，每次尝试均回滚且不改权限。"""
    client, _ = runtime_clients
    address = os.getenv("MODARCHITECT_TEST_FORM_DATABASE_URL")
    if not address:
        pytest.skip("Requires the dedicated test database administrator connection")
    url = make_url(address)
    runtime_url = client.app.state.design_service.store.engine.url
    assert url.host in {"127.0.0.1", "localhost"}
    assert url.database and ("test" in url.database or url.database == "modarchitect_science")
    assert (url.host, url.port, url.database) == (runtime_url.host, runtime_url.port, runtime_url.database)
    example, _, version = publish_example(client)
    instance = apply_version(client, example, version, "frozen-trigger-field")
    table = versions if entity == "version" else studies
    identity = UUID(version["design_version_id"] if entity == "version" else instance["study_id"])
    condition = table.c.design_version_id == identity if entity == "version" else table.c.study_id == identity
    engine = create_engine(address, hide_parameters=True)
    try:
        with engine.connect() as connection:
            before = dict(connection.execute(select(table).where(condition)).mappings().one())
            connection.rollback()
            if operation == "delete":
                statement = delete(table).where(condition)
            elif entity == "version":
                statement = update(table).where(condition).values(version_name="管理员也不能改写的已发布名称")
            else:
                statement = update(table).where(condition).values(observation_end=before["observation_end"] + timedelta(days=1))
            transaction = connection.begin()
            try:
                with pytest.raises(DBAPIError, match="Frozen research evidence cannot be changed") as rejected:
                    connection.execute(statement)
                assert rejected.value.orig.sqlstate == "P0001"
            finally:
                transaction.rollback()
            assert dict(connection.execute(select(table).where(condition)).mappings().one()) == before
    finally:
        engine.dispose()
    assert_applied_version(client, instance, version)
