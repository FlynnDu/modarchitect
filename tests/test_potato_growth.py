# -*- coding: utf-8 -*-
# @Time    : 2026/12/12 22:43
# @Author  : Codex
# @File    : test_potato_growth.py
"""马铃薯双目标探索的单实施纯构表回归，模拟观测不授予真实执行资格。"""

from copy import deepcopy
from datetime import date, timedelta

import pytest

from modarchitect.collection_schedule import planned_growth_stage
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.plans import ResearchPlan
from modarchitect.datasets import assemble_tables
from modarchitect.potato_growth import (
    FEATURES, PROFILE, TARGETS, build_growth, checked_growth_plan, growth_columns, growth_definition,
)
from modarchitect.sample_datasets import sample_model_table
from modarchitect.study_templates import template


def _weather(day, field, variable, binding, value):
    """构造单日单指标已授权快照的模拟返回，保留两种天气不同的来源编号。"""
    code = variable["code"]
    column = {k: variable[k] for k in ("code", "unit", "name")}
    snapshot = {
        "format": "source_snapshot_v1", "binding": binding, "adapter": {"code": "simulated"},
        "request": {**field, "start_date": day, "end_date": day, "expected_revision": 1},
        "quality": {"complete": True, "hourly_count_per_day": 24},
        "support": {"timezone": "Asia/Shanghai"}, "evidence": [{"simulated": True}],
        "acquired_at": "2024-03-08T12:00:00+08:00",
        "observations": {"columns": [{**column, "value_kind": "estimated"}],
                         "rows": [{"object": field["object"], "business_date": day, "values": {code: value}}]},
    }
    return {"snapshot_id": "%s-%s" % (day, code), "sha256": identity_sha256(snapshot), "snapshot": snapshot}


def growth_case():
    """模拟闰日窗口、两天前土检与同日土检，通过正式样本装配生成来源证据。"""
    definition = growth_definition(template("potato-soil-npk-tuber-yield")["definition"])
    obj = {"field_ref": "test-east", "season_ref": "test-2024", "crop_code": "potato"}
    field = {"object": obj, "reference_point": {"longitude": 111.0, "latitude": 41.0}}
    stage = {"code": "tuber_growth", "duration_days": 31, "start_date": "2024-02-10", "end_date": "2024-03-11"}
    context = {"objects": [field], "sampling_points": [{"object": obj, "point_ref": "P1"}],
               "variety_stage_schedule": {"sowing_date": "2024-01-01", "variety_no": "V1", "stages": [stage],
                                          "template_sha256": "a" * 64, "durations_sha256": "b" * 64}}
    study = {"study_id": "sim-east", "context_json": context,
             "observation_start": date(2024, 1, 1), "observation_end": date(2024, 3, 11)}
    products = {"issues": [], "daily": []}
    variables = {v["code"]: v for v in definition["variables"]}
    for day, harvest in (("2024-03-01", False), ("2024-03-03", True),
                         ("2024-03-07", False), ("2024-03-07", True)):
        kind = "quadrat" if harvest else "point"
        ref = "%s-%s" % (kind, day)
        for index, code in enumerate(TARGETS if harvest else FEATURES[3:]):
            field_code = "tuber_dm_kg_ha_quadrat" if code == TARGETS[0] else code
            reading = {"unit": variables[code]["unit"], "value": index + 1 if index == 0 else index + 1.25}
            original = {"observed_on": day, "observation_id": ref, "revision": 1,
                        "field": {"field_code": field_code, "capture_id": ref, "result_id": ref,
                                  "value_sha256": identity_sha256(reading),
                                  "profile_code": "tuber_harvest" if harvest else "soil_testing"}}
            products["daily"].append({
                "object": obj, "business_date": day, "variety_no": "V1", "point_ref": "P1",
                "sample_ref": ref if harvest else "P1", "unit_kind": kind, "variable_code": code,
                "planned_growth_stage": planned_growth_stage(context, {}, date.fromisoformat(day)),
                "submission_ids": ["adopt-" + ref], "source_observations": [original], **reading,
            })
    base, refs = sample_model_table(definition, products)
    for item in products["collection_lineage"]["values"]:
        item["adoption_paths"][0]["study_id"] = study["study_id"]
    requirements = {r["variable_code"]: r["catalog_binding"] for r in definition["collection_requirements"]}
    sources = []
    for offset in range(12):
        day = (date(2024, 2, 25) + timedelta(days=offset)).isoformat()
        for code, value in (("temperature_mean_daily", offset), ("precipitation_daily", 90 if offset == 7 else 0)):
            sources.append(_weather(day, field, variables[code], requirements[code], value))
    actual = [s for s in sources if s["snapshot"]["request"]["start_date"] in {"2024-03-03", "2024-03-07"}]
    content = {
        "observations": assemble_tables([s["snapshot"]["observations"] for s in actual], base=base.sealed()),
        "collection_submission_ids": refs, "source_snapshot_ids": [s["snapshot_id"] for s in actual],
        "observation_alignment": products["alignment_evidence"], "collection_lineage": products["collection_lineage"],
    }
    return definition, study, content, sources


def test_growth_definition_only_changes_explicit_pairing_in_copy():
    """只有指定来源、双目标、计算组件和无显式对齐的原方案可以采用。"""
    original = template("potato-soil-npk-tuber-yield")["definition"]
    effective = growth_definition(original)
    assert original == {k: v for k, v in effective.items() if k != "observation_alignment"}
    policy = effective["observation_alignment"]
    assert {r["variable_code"]: r["max_age_days"] for r in policy["past_inputs"]} == dict.fromkeys(FEATURES[3:], 2)
    with pytest.raises(ValueError, match="已指定"):
        growth_definition(effective)
    effective["variables"][0]["unit"] = "wrong"
    assert original["variables"][0]["unit"] == "mg_kg"
    for field, bad in (("crop_code", "tomato"), ("objective", "association")):
        with pytest.raises(ValueError):
            growth_definition({**original, field: bad})
    original["composition"]["nodes"][0]["component"]["revision"] = 2
    with pytest.raises(ValueError):
        growth_definition(original)


@pytest.mark.parametrize("change", [
    "numeric_gate", "training_percent", "metrics", "evaluation_purpose", "features", "extra_method", "cutoff",
])
def test_reject_different_evaluation_and_methods_at_selection_and_replay(change):
    """通用合同允许配置的评价、模型和特征，固定探索规则不能隐式接管。"""
    original = template("potato-soil-npk-tuber-yield")["definition"]
    policy = growth_definition(original)["observation_alignment"]
    evaluation = original["evaluation"]
    recipe = original["input_recipes"]["regression_config"]
    if change == "numeric_gate":
        evaluation["numeric_gate"] = {
            "target_code": TARGETS[0], "metric": "rmse", "maximum_error": 1.0, "minimum_rows": 3,
            "minimum_independent_units": 1, "holdout_start": "2026-08-01", "holdout_end": "2026-08-31",
        }
    elif change == "training_percent":
        evaluation["training_percent"] = 75
    elif change == "metrics":
        evaluation["metrics"] = ["mae"]
    elif change == "evaluation_purpose":
        evaluation["purpose"] = "independent_prediction"
    elif change == "features":
        recipe["value"]["features"].pop()
    elif change == "extra_method":
        nodes = original["composition"]["nodes"]
        nodes.append({**deepcopy(nodes[0]), "code": "second_fit"})
    else:
        recipe["runtime_fields"] = {}
        recipe["value"]["training_end"] = "2026-08-01"
    ResearchPlan.model_validate(original)
    with pytest.raises(ValueError, match="准确合同"):
        growth_definition(original)
    with pytest.raises(ValueError, match="准确合同"):
        checked_growth_plan({**original, "observation_alignment": policy})


def test_prior_seven_days_leap_zero_and_replay():
    """首个采收日的降水 90 毫米仅进入下一窗口，闰日和全零周均保留。"""
    definition, study, content, sources = growth_case()
    original = deepcopy((definition, study, content, sources))
    result = build_growth(definition, study, content, sources)
    assert original == (definition, study, content, sources)
    assert result["profile"] == PROFILE
    assert result["table"]["columns"][:3] == growth_columns()
    assert [c["code"] for c in result["table"]["columns"]] == FEATURES + TARGETS
    one, two = result["table"]["rows"]
    assert [one["values"][c] for c in FEATURES + TARGETS] == [62, 3, 0, 1, 2.25, 3.25, 1, 2.25]
    assert [two["values"][c] for c in FEATURES[:3]] == [66, 7, 90]
    assert len(result["source_snapshot_ids"]) == 22
    assert [row["soil_date"] for row in result["rows"]] == ["2024-03-01", "2024-03-07"]
    assert [day["business_date"] for day in result["rows"][0]["weather"]][4] == "2024-02-29"
    referenced = set(result["source_snapshot_ids"]) | set(content["source_snapshot_ids"])
    assert result == build_growth(definition, study, content, [s for s in reversed(sources) if s["snapshot_id"] in referenced])


@pytest.mark.parametrize("case", ["missing", "duplicate", "negative", "unit", "object", "origin", "nature", "target"])
def test_reject_invalid_weather(case):
    """覆盖缺日、重复、来源和对象错误、负降水、估计值被替换与采收日原表不一致。"""
    definition, study, content, sources = deepcopy(growth_case())
    snap = deepcopy(sources[1]["snapshot"])
    sources[1]["snapshot"] = snap
    if case == "missing":
        del sources[1]
    elif case == "duplicate":
        sources.append({**sources[1], "snapshot_id": "extra"})
    elif case == "negative":
        snap["observations"]["rows"][0]["values"]["precipitation_daily"] = -1
    elif case == "unit":
        snap["observations"]["columns"][0]["unit"] = "m"
    elif case == "object":
        snap["request"]["object"]["field_ref"] = "west"
    elif case == "origin":
        snap["binding"]["contract_sha256"] = "b" * 64
    elif case == "nature":
        snap["observations"]["columns"][0]["value_kind"] = "observed"
    else:
        content["observations"]["rows"][0]["values"]["precipitation_daily"] = 0
    with pytest.raises(ValueError):
        build_growth(definition, study, content, sources)


@pytest.mark.parametrize("case", [
    "soil", "harvest", "future", "expired", "phase", "wrong_study", "reused", "missing", "changed", "receipt", "point",
])
def test_reject_mixed_or_unverified_sources(case):
    """拆批、跨阶段、过期、未来值、跨实施或复用破坏性样方均不能生成新投影。"""
    definition, study, content, sources = growth_case()
    pairs = content["observation_alignment"]["values"]
    if case in {"soil", "harvest"}:
        code = TARGETS[0] if case == "harvest" else FEATURES[3]
        pair = next(p for p in pairs if p["variable_code"] == code)
        pair["source_observations"][0]["observation_id"] = "other"
    elif case in {"future", "expired"}:
        day, age = ("2024-03-04", -1) if case == "future" else ("2024-02-29", 3)
        for pair in pairs:
            if pair["source_date"] == "2024-03-01":
                pair.update(source_date=day, age_days=age)
                pair["source_observations"][0]["observed_on"] = day
    elif case == "phase":
        stages = study["context_json"]["variety_stage_schedule"]["stages"]
        stages[0]["start_date"] = "2024-03-02"
        stages.append({"start_date": "2024-02-01", "end_date": "2024-03-01", "code": "early", "duration_days": 30})
    elif case == "wrong_study":
        content["collection_lineage"]["values"][0]["adoption_paths"][0]["study_id"] = "other"
    elif case == "reused":
        first, second = content["observations"]["rows"]
        second["sample"] = first["sample"]
    elif case == "changed":
        content["observations"]["rows"][0]["values"][FEATURES[3]] += 1
    elif case == "receipt":
        content["collection_submission_ids"].pop()
    elif case == "point":
        study["context_json"]["sampling_points"][0]["point_ref"] = "other"
    else:
        del content["collection_lineage"]
    with pytest.raises(ValueError):
        build_growth(definition, study, content, sources)
