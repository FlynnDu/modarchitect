# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 19:19
# @Author  : Codex
# @File    : test_shared_remediation_rules.py
"""研究阶段不参与物理身份，破坏性合同不混同。"""

from datetime import date
from modarchitect.shared_collection_rules import physical_signature, compatible


def test_research_stages_do_not_split_physical_assignment(monkeypatch):
    """同一位置与方法只有研究阶段不同，应为同一物理候选。"""
    monkeypatch.setattr(
        "modarchitect.shared_collection_rules.archive_item",
        lambda *args: {"profile_code": "test"},
    )
    context = {
        "business_context": dict(
            provider_name="enterprise",
            company_id=1,
            entity_id=2,
            entity_info_id=3,
            site_id=4,
        )
    }
    scope = dict(
        collector_ref="W01",
        object={"field_ref": "f", "season_ref": "s", "crop_code": "maize"},
        variety_no="v",
        point_ref="P01",
    )
    rule = dict(
        item_code="item",
        item_version="1",
        form_code="form",
        form_version="1",
        unit_kind="point",
        entry_protocol="date_results_v1",
    )
    assert physical_signature(context, rule, scope) == physical_signature(
        context,
        {**rule, "growth_stages": {"mode": "selected"}},
        {
            **scope,
            "growth_stage": {"code": "flower"},
            "planned_growth_stage": {"stages": []},
        },
    )


def test_destructive_and_non_destructive_members_cannot_merge(monkeypatch):
    """不能把挖取和无损测量排为同一次作业。"""
    monkeypatch.setattr(
        "modarchitect.shared_collection_rules.requires_unique_sample_per_date",
        lambda r: r["destructive"],
    )
    base = dict(
        start_date=date(2025, 4, 1), end_date=date(2025, 4, 2), rule_code="measure"
    )
    assert not compatible(
        [
            {
                **base,
                "study_id": "A",
                "rule_json": {"indicators": [], "destructive": True},
            }
        ],
        {
            **base,
            "study_id": "B",
            "rule_json": {"indicators": [], "destructive": False},
        },
    )
