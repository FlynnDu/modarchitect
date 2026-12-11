# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 00:28
# @Author  : Codex
# @File    : test_manual_dispatch_rls_migration.py
"""以同一批真库事实对照0044/0045授权集合、拒绝结果和不可变数据库合同。"""

import os
from uuid import UUID, uuid4

from alembic import command
from sqlalchemy import create_engine, insert, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from batch_shared_fixtures import research_client as research_client, BASE, HEADERS, SCOPE, post
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.base import internal_principal
from modarchitect.persistence.design_store import DesignStore
from modarchitect.persistence.migrate import migration_config
from modarchitect.persistence.shared_collection_tables import jobs as job_table
from modarchitect.shared_collection_rules import physical_bucket
from test_shared_collection_jobs import implement, jobs, submit_job
from test_shared_remediation_api import subjects


def private_jobs(store):
    """使用真实私有主体建立同位置同人的两条作业，禁止跨subject可见。"""
    owners, identities = [], []
    business = dict(provider_name="simulated", company_id=1, entity_id=2, entity_info_id=3, site_id=4)
    signature = {"business_context": business, "crop_variety_no": "sim-maize"}
    for _ in range(2):
        owner = internal_principal({"source": "modarchitect_workspace", "company_id": 1, "subject": "private-" + uuid4().hex})
        identity = uuid4()
        with store.transaction(owner) as tx:
            tx.connection.execute(insert(job_table).values(job_id=identity, resource_scope_id=tx._scope_id(),
                subject=owner.subject, collector_ref="C1", bucket_sha256=identity_sha256(signature),
                physical_sha256=physical_bucket(signature), signature_json=signature, crop_variety_no="sim-maize", **business))
        owners.append(owner.subject)
        identities.append(identity)
    return owners, identities


def visible_facts(engine, identity, studies, job_ids, foreign_link):
    """只通过应用低权连接及受信GUC读取，拒绝检查在独立SAVEPOINT内回滚。"""
    source, company, subject, collector = identity
    with engine.begin() as connection:
        connection.execute(text("""SELECT set_config('modarchitect.company_source',:source,true),
            set_config('modarchitect.company_id',:company,true),set_config('modarchitect.subject',:subject,true),
            set_config('modarchitect.collector_ref',:collector,true)"""),
            dict(source=source, company=str(company), subject=subject, collector=collector))
        result = {}
        for table, key, predicate, values in (
            ("research_studies", "study_id", "study_id=ANY(:ids)", studies),
            ("research_collection_jobs", "job_id", "job_id=ANY(:ids)", job_ids),
            ("research_collection_job_members", "member_id", "study_id=ANY(:ids)", studies),
            ("research_collection_job_tasks", "task_id", "study_id=ANY(:ids)", studies),
            ("research_collection_adoptions", "task_id", "study_id=ANY(:ids)", studies),
            ("research_collection_captures", "capture_id", "job_id=ANY(:ids)", job_ids),
            ("research_collection_reuse_grants", "grant_id", "target_job_id=ANY(:ids) OR source_job_id=ANY(:ids)", job_ids),
        ):
            result[table] = frozenset(connection.execute(text("SELECT " + key + " FROM " + table + " WHERE " + predicate), {"ids": values}).scalars())
        # 已存在真实B关联仍不可由A/其他企业插入；FK/科学触发器与RLS共同裁决。
        try:
            with connection.begin_nested():
                connection.execute(text("INSERT INTO research_collection_job_tasks(task_id,member_id,study_id) VALUES(:task,:member,:study)"), foreign_link)
        except DBAPIError as error:
            result["rejected_write"] = error.orig.sqlstate
        else:
            raise AssertionError("Foreign or duplicate evidence must never be inserted")
        return result


def database_contract(connection):
    """对比事实摘要、强制RLS、精确授权与全部触发器原文，不比较预期变化的policy表达式。"""
    result = {}
    for table, key in (("research_collection_jobs", "job_id"), ("research_collection_job_members", "member_id"),
            ("research_collection_job_tasks", "task_id"), ("research_collection_captures", "capture_id"),
            ("research_shared_observations", "observation_id"), ("research_collection_adoptions", "task_id"),
            ("research_collection_reuse_grants", "grant_id")):
        result[table] = tuple(connection.execute(text("SELECT count(*),md5(string_agg(md5(to_jsonb(t)::text),'' ORDER BY " + key + ")) FROM public." + table + " t")).one())
    for key, query in {
        "rls": "SELECT relname,relrowsecurity,relforcerowsecurity,relacl FROM pg_class WHERE relnamespace='public'::regnamespace ORDER BY relname",
        "policies": "SELECT tablename,policyname,permissive,roles,cmd FROM pg_policies WHERE schemaname='public' ORDER BY tablename,policyname",
        "root_authorization": "SELECT tablename,policyname,qual,with_check FROM pg_policies WHERE schemaname='public' AND (tablename IN ('research_collection_jobs','resource_scopes','research_studies') OR (tablename='research_collection_adoptions' AND cmd='SELECT')) ORDER BY tablename,policyname",
        "triggers": "SELECT c.relname,t.tgname,t.tgenabled,t.tgdeferrable,t.tginitdeferred,pg_get_triggerdef(t.oid),pg_get_functiondef(t.tgfoid) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid WHERE NOT t.tgisinternal AND c.relnamespace='public'::regnamespace ORDER BY c.relname,t.tgname",
        "column_grants": "SELECT table_name,column_name,grantee,privilege_type FROM information_schema.column_privileges WHERE table_schema='public' ORDER BY table_name,column_name,grantee,privilege_type",
    }.items():
        result[key] = list(connection.execute(text(query)))
    return result


def test_0045_preserves_real_rls_visibility_denials_and_frozen_facts(research_client):
    """同研究跨主体、同人/异人、跨企业、私有subject逐一比较；仅限派发专用验收库。"""
    client = research_client
    actor = subjects(client)
    site = 1000 + uuid4().int % 1000000
    first = implement(client, site=site)
    actor["subject"] = "researcher-B"
    second = implement(client, site=site)
    other = implement(client, site=site, collector="C2")
    source = jobs(client, site=site)[0]
    assert {member["study_id"] for member in source["members"]} == {first, second}
    assert submit_job(client, source)[0].raise_for_status().json()["status"] == "completed"
    target_study = implement(client, site=site)
    target = next(row for row in jobs(client, site=site) if {m["study_id"] for m in row["members"]} == {target_study}
                  and row["scope"]["profile_code"] == source["scope"]["profile_code"] and row["window"] == source["window"])
    candidates = client.get(BASE + "/collection-jobs/" + target["job_id"] + "/reuse-candidates",
        params={**SCOPE, "collector_ref": "C1"}, headers=HEADERS).raise_for_status().json()["items"]
    source_revision = next(row["revision_sha256"] for row in candidates if row["job_id"] == source["job_id"])
    post(client, "/collection-jobs/" + target["job_id"] + "/adoption", {
        "source_job_id": source["job_id"], "revision_sha256": target["revision_sha256"],
        "source_revision_sha256": source_revision}, query={"collector_ref": "C1"}).raise_for_status()
    runtime = client.app.state.research_runtime.designs.store
    private, private_ids = private_jobs(runtime)
    studies = [UUID(value) for value in (first, second, other, target_study)]
    job_ids = [UUID(row["job_id"]) for row in jobs(client, site=site) + jobs(client, "C2", site=site)] + private_ids
    identities = [(SCOPE["provider_name"], 1, "researcher-A", person) for person in ("", "C1", "C2", "unknown")]
    identities += [(SCOPE["provider_name"], 1, "researcher-B", "C1"), (SCOPE["provider_name"], 2, "researcher-A", "C1"),
                   ("unknown", 1, "researcher-A", "C1")]
    identities += [("modarchitect_workspace", 1, subject, "C1") for subject in private]
    link = next(m for m in source["members"] if m["study_id"] == second)
    foreign_link = {"task": UUID(link["task_id"]), "member": UUID(link["member_id"]), "study": UUID(second)}
    admin = make_url(os.environ["MODARCHITECT_TEST_MIGRATION_DATABASE_URL"])
    assert admin.host == "127.0.0.1" and admin.port == 15457 and admin.database.startswith("modarchitect_batch_shared_test_dispatch_")
    engine = create_engine(admin, hide_parameters=True)
    try:
        with engine.begin() as connection:
            config = migration_config()
            config.attributes["connection"] = connection
            command.downgrade(config, "0044")
            before = database_contract(connection)
        old = [visible_facts(runtime.engine, row, studies, job_ids, foreign_link) for row in identities]
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0045")
            assert database_contract(connection) == before
            command.check(config)
        new = [visible_facts(runtime.engine, row, studies, job_ids, foreign_link) for row in identities]
        assert old == new
        assert new[1]["research_studies"] == {UUID(first)}
        assert new[1]["research_collection_adoptions"] and new[1]["research_collection_reuse_grants"]
        assert all(not new[index][key] for index in (3, 5, 6) for key in ("research_collection_jobs", "research_collection_job_members", "research_collection_job_tasks", "research_collection_reuse_grants"))
        assert new[-2]["research_collection_jobs"] == {private_ids[0]}
        assert new[-1]["research_collection_jobs"] == {private_ids[1]}
        DesignStore(runtime.engine).verify_runtime_role()
        print("RLS_EQUIVALENCE", {"identities": len(identities), "relations": 7, "facts_triggers_grants": "unchanged", "head": "0045"})
    finally:
        with engine.begin() as connection:
            config = migration_config()
            config.attributes["connection"] = connection
            command.upgrade(config, "0045")
        engine.dispose()
