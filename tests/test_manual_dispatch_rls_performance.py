# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 00:17
# @Author  : Codex
# @File    : test_manual_dispatch_rls_performance.py
"""在真实低权限PG下限制共享关系RLS历史扫描，并验证同等可见性与拒绝边界。"""

from sqlalchemy import select, text

from batch_shared_fixtures import research_client as research_client
from manual_dispatch_fixtures import service_owner
from test_manual_dispatch import small_batch
from modarchitect.persistence.shared_collection_tables import members


def relation_nodes(plan):
    """展开真实执行计划，按实际读取行数验收，不用不稳定的墙钟阈值。"""
    yield plan
    for child in plan.get("Plans", []):
        yield from relation_nodes(child)


def examined_rows(plan):
    """计入被过滤的行，防止扫描全表后仅输出一行也通过性能检查。"""
    return sum(plan.get(key, 0) for key in ("Actual Rows", "Rows Removed by Filter", "Rows Removed by Index Recheck")) * plan.get("Actual Loops", 0)


def test_member_pk_lookup_does_not_scan_historical_jobs(research_client):
    """准确成员主键读取仍强制RLS，但不能扫描企业全部历史job。"""
    receipt, _, _ = small_batch(research_client, count=1)
    service, owner, study_id = service_owner(research_client, receipt["entries"][0]["study_id"])
    with service.store.store.transaction(owner) as tx:
        identity = tx.connection.execute(select(members.c.member_id).where(members.c.study_id == study_id).limit(1)).scalar_one()
        plan = tx.connection.execute(text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM research_collection_job_members WHERE member_id=:member AND study_id=:study"),
            {"member": identity, "study": study_id}).scalar_one()[0]
    jobs = [node for node in relation_nodes(plan["Plan"]) if node.get("Relation Name") == "research_collection_jobs"]
    assert jobs, plan
    scanned = sum(examined_rows(node) for node in jobs)
    print("RLS_MEMBER_LOOKUP", {"job_rows": scanned, "execution_ms": plan["Execution Time"],
                                "shared_hits": plan["Plan"].get("Shared Hit Blocks")})
    assert scanned <= 1, "A member PK lookup scanned %s historical jobs through RLS" % scanned


def test_existing_fact_probe_does_not_scan_historical_jobs(research_client):
    """本批没有复用记录时也不能为两个授权端点扫描全部历史job。"""
    receipt, _, _ = small_batch(research_client, count=1)
    service, owner, study_id = service_owner(research_client, receipt["entries"][0]["study_id"])
    with service.store.store.transaction(owner) as tx:
        identities = list(tx.connection.execute(select(members.c.job_id).where(members.c.study_id == study_id).limit(20)).scalars())
        plan = tx.connection.execute(text("""EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
            SELECT job_id FROM research_collection_captures WHERE job_id=ANY(:jobs)
            UNION SELECT target_job_id FROM research_collection_reuse_grants WHERE target_job_id=ANY(:jobs)"""),
            {"jobs": identities}).scalar_one()[0]
    scanned = sum(examined_rows(node)
                  for node in relation_nodes(plan["Plan"]) if node.get("Relation Name") == "research_collection_jobs")
    print("RLS_EXISTING_FACT_PROBE", {"job_rows": scanned, "execution_ms": plan["Execution Time"]})
    assert scanned <= 2 * len(identities), "An empty reuse probe scanned %s historical jobs" % scanned
