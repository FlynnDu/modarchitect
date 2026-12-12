# -*- coding: utf-8 -*-
# @Time    : 2026/12/12 22:41
# @Author  : Codex
# @File    : potato_growth.py
"""从单地块已采用的土检、块茎采收与真实气象快照封存回顾性生长因素。"""

from copy import deepcopy
from datetime import date, timedelta
from math import fsum

from .collection_schedule import planned_growth_stage
from .contracts.identifiers import identity_sha256
from .contracts.research.plans import ResearchPlan
from .input_sources.contracts import source_table
from .observation_alignment import past_input_age, stage_identity
from .runtime.contracts import ObservationTable
from .sample_datasets import sample_identity, validate_sample_scope


PROFILE = "potato_growth_v1"
_SOIL = ["soil_nitrate_n_0_20cm", "soil_olsen_p_0_20cm", "soil_exchangeable_k_0_20cm"]
_WEATHER = ["temperature_mean_daily", "precipitation_daily"]
TARGETS = ["tuber_dm_kg_ha", "tuber_fresh_mass_kg"]
FEATURES = ["days_after_planting", "previous_7d_mean_celsius", "previous_7d_total_mm", *_SOIL]
_MAX_AGE = 2
_WINDOW = 7
# potato-soil-npk-tuber-yield 的准确输入、单位、角色、multivariate_linear_training@3 端口及完整评价规则。
# 冻结规范化合同，复跑不依赖最新目录；名称、显示布局、实施频率和地块由原研究保留。
_CONTRACT = "20de47497e34153c31696b0829b7ebf05172f6c39147e2a86cac307222e06d73"


def growth_columns() -> list[dict]:
    """构表和运行输入核验共用派生列；气象窗口保留网格估计性质。"""
    return [
        {"code": FEATURES[0], "name": "播种后天数", "unit": "day", "value_kind": "estimated"},
        {"code": FEATURES[1], "name": "采收前七日平均气温", "unit": "celsius", "value_kind": "estimated"},
        {"code": FEATURES[2], "name": "采收前七日累计降水量", "unit": "mm", "value_kind": "estimated"},
    ]


def _alignment() -> dict:
    """仅对土检点位输入启用固定的同阶段向前查找。"""
    return {"version": "1.0", "purpose": "retrospective", "incomplete_rows": "exclude",
            "past_inputs": [{"variable_code": code, "max_age_days": _MAX_AGE,
                             "rationale": "仅作马铃薯本季探索，同一预计阶段内借用最多两天前的同次土检，不推定田间有效期。"}
                            for code in _SOIL]}


def checked_growth_plan(effective: dict) -> ResearchPlan:
    """采用和重放均锁定完整科学合同，拒绝额外方法、自选因素、评价指标或留出窗口。"""
    plan = ResearchPlan.model_validate(effective)
    scientific = plan.model_dump(mode="json", include={
        "schema_version", "crop_code", "purpose", "objective", "variables", "collection_requirements",
        "composition", "input_recipes", "evaluation",
    })
    if (identity_sha256(scientific) != _CONTRACT or plan.pending_input_bindings or plan.report
            or effective.get("observation_alignment") != _alignment()):
        raise ValueError("当前方案不符合马铃薯土壤氮磷钾与块茎双目标探索的准确合同。")
    return plan


def growth_definition(definition: dict) -> dict:
    """在原方案副本上声明显式配对，不修改版本、采集计划或既有研究配置。"""
    if definition.get("observation_alignment") is not None:
        raise ValueError("原方案已指定观测配对规则，不能覆盖为马铃薯生长分析。")
    effective = deepcopy(definition)
    effective["observation_alignment"] = _alignment()
    checked_growth_plan(effective)
    return effective


def _weather_index(plan: ResearchPlan, field: dict, sources: list[dict]) -> dict:
    """一次解析已授权、已验摘要的日快照，拒绝覆盖歧义和不同地块、测量合同或日界。"""
    bindings = {r.variable_code: r.catalog_binding.model_dump(mode="json") for r in plan.collection_requirements
                if r.variable_code in _WEATHER}
    columns = {v.code: {"code": v.code, "name": v.name, "unit": v.unit, "value_kind": "estimated"}
               for v in plan.variables if v.code in _WEATHER}
    indexed, seen = {}, set()
    for evidence in sources:
        snapshot, ref = evidence["snapshot"], str(evidence["snapshot_id"])
        table = source_table(snapshot)
        request = snapshot["request"]
        quality = snapshot["quality"]
        if (ref in seen or len(table["columns"]) != 1 or request["object"] != field["object"]
                or request["reference_point"] != field["reference_point"]
                or quality.get("complete") is not True or quality.get("hourly_count_per_day") != 24
                or snapshot["support"].get("timezone") != "Asia/Shanghai"):
            raise ValueError("气象快照重复，或地块、位置、日界和日值完整性不符合要求。")
        seen.add(ref)
        column, = table["columns"]
        code = column["code"]
        if column != columns.get(code) or snapshot["binding"] != bindings[code]:
            raise ValueError("气象指标与方案采用的 Open-Meteo 来源、单位或估计值性质不符。")
        for row in table["rows"]:
            day, value = row["business_date"], row["values"][code]
            if ((day, code) in indexed or row["object"] != field["object"] or row.get("sample")
                    or not request["start_date"] <= day <= request["end_date"]
                    or (code == _WEATHER[1] and value < 0)):
                raise ValueError("气象日值重复、超出取数范围或降水量无效。")
            indexed[day, code] = value, ref
    return indexed


def _manual_index(content: dict, study_id: str) -> dict:
    """逐值核对采用路径和原观测，不能以相同的值、日期或研究回执代替同次采集。"""
    indexed = {}
    receipts = set(content.get("collection_submission_ids", []))
    for item in content["observation_alignment"]["values"]:
        key = (tuple(item["target_identity"]), item["variable_code"])
        if key in indexed or not item["submission_ids"] or not set(item["submission_ids"]) <= receipts:
            raise ValueError("采收样本的配对证据重复或缺少对应的采用回执。")
        indexed[key] = item
    verified = {}
    for item in content.get("collection_lineage", {}).get("values", []):
        target = item["target"]
        key = (sample_identity({**target, **target["sample"]}, "quadrat"), item["variable_code"])
        pair = indexed.get(key)
        originals = item["source_observations"]
        if (key in verified or not pair or len(originals) != 1 or originals != pair.get("source_observations")
                or not any(path.get("study_id") == study_id and path["submission_ids"] == pair["submission_ids"]
                           for path in item["adoption_paths"])):
            raise ValueError("采收或土检的研究采用路径、配对与原始观测不一致。")
        verified[key] = pair
    if not verified or verified.keys() != indexed.keys():
        raise ValueError("缺少本研究采收或土检的原始观测证据。")
    return verified


def _matching_value(field: dict, code: str, value: float, unit: str) -> bool:
    """共享字段摘要区分整数和浮点数，观测表统一为浮点数，重放时核对原值与单位。"""
    expected = "tuber_dm_kg_ha_quadrat" if code == TARGETS[0] else code
    profile = "tuber_harvest" if code in TARGETS else "soil_testing"
    if (field.get("profile_code") != profile or field.get("field_code") != expected
            or not field.get("capture_id") or not field.get("result_id") or value < 0):
        return False
    candidates = (value, int(value)) if value.is_integer() else (value,)
    return any(identity_sha256({"value": number, "unit": unit}) == field.get("value_sha256") for number in candidates)


def _batch(indexed: dict, identity: tuple, codes: list[str], day: date, values: dict, columns: dict) -> tuple[str, date]:
    """同一原观测可分次补录字段，按原观测及修订核对同批，不要求各字段共用提交号。"""
    batches = set()
    for code in codes:
        pair = indexed.get((identity, code))
        if not pair:
            raise ValueError("采收样本缺少指标配对证据。")
        original, = pair["source_observations"]
        field = original["field"]
        source_day = date.fromisoformat(pair["source_date"])
        if (not original.get("observation_id") or original.get("revision") != 1
                or original["observed_on"] != pair["source_date"] or pair["age_days"] != (day - source_day).days
                or not _matching_value(field, code, values[code], columns[code]["unit"])):
            raise ValueError("土检或采收的原始字段、观测日期、版本或数值无效。")
        batches.add((original["observation_id"], source_day))
    if len(batches) != 1:
        raise ValueError("土壤氮磷钾须来自同次土检，块茎干物质与鲜重须来自同一样方的同次采收。")
    return batches.pop()


def _window(weather: dict, day: date, raw: dict, target_refs: set) -> tuple[dict, list[dict]]:
    """原表仍留存目标日天气，窗口仅使用采收前七个完整自然日，缺测不得补零。"""
    daily = []
    for offset in range(_WINDOW, -1, -1):
        current = (day - timedelta(days=offset)).isoformat()
        entry = {"business_date": current, "snapshot_ids": {}}
        for code in _WEATHER:
            if (current, code) not in weather:
                raise ValueError("缺少 %s 的完整日气象快照，不能生成采收前七日因素。" % current)
            value, ref = weather[current, code]
            if not offset and (ref not in target_refs or raw[code] != value):
                raise ValueError("原始观测表与采收日天气快照不一致。")
            entry[code] = value
            entry["snapshot_ids"][code] = ref
        if offset:
            daily.append(entry)
    return {FEATURES[1]: fsum(row[_WEATHER[0]] for row in daily) / _WINDOW,
            FEATURES[2]: fsum(row[_WEATHER[1]] for row in daily)}, daily


def build_growth(definition: dict, study: dict, content: dict, sources: list[dict]) -> dict:
    """从单实施原表和授权快照重放固定窗口，无数据库读写，保留原日期、样本和来源。"""
    plan = checked_growth_plan(definition)
    context, study_id = study["context_json"], str(study["study_id"])
    schedule = context.get("variety_stage_schedule")
    if (not schedule or len(context["objects"]) != 1 or len(context["sampling_points"]) != 1
            or content.get("data_kind", "user_supplied") != "user_supplied"
            or content.get("observation_alignment", {}).get("policy") != definition["observation_alignment"]):
        raise ValueError("马铃薯分析需要单个地块、单个采样点、品种阶段日程及本研究的准确配对证据。")
    field, = context["objects"]
    sowing = date.fromisoformat(schedule["sowing_date"])
    original = ObservationTable.model_validate(content["observations"]).sealed()
    validate_sample_scope(study, original)
    columns = {column["code"]: column for column in original["columns"]}
    if (set(columns) != set(_SOIL + _WEATHER + TARGETS)
            or any(columns[v.code] != {"code": v.code, "name": v.name, "unit": v.unit,
                                       "value_kind": "estimated" if v.code in _WEATHER else "observed"}
                   for v in plan.variables)):
        raise ValueError("原始观测的指标、单位或测量性质与马铃薯方案不符。")
    manual = _manual_index(content, study_id)
    weather = _weather_index(plan, field, sources)
    rows, proofs, used, samples, harvests = [], [], set(), set(), set()
    target_refs = set(content["source_snapshot_ids"])
    for row in original["rows"]:
        day = date.fromisoformat(row["business_date"])
        sample = row.get("sample") or {}
        if (sample.get("kind") != "quadrat" or sample["variety_no"] != schedule["variety_no"]
                or sample["sample_ref"] in samples or day < sowing or row["object"]["crop_code"] != "potato"):
            raise ValueError("块茎采收需绑定正确的品种、日期和未复用的实际样方。")
        samples.add(sample["sample_ref"])
        identity = sample_identity({**row, **sample}, "quadrat")
        soil_id, soil_day = _batch(manual, identity, _SOIL, day, row["values"], columns)
        harvest_id, harvest_day = _batch(manual, identity, TARGETS, day, row["values"], columns)
        phase = stage_identity({"planned_growth_stage": planned_growth_stage(context, {}, day)})
        soil_phase = stage_identity({"planned_growth_stage": planned_growth_stage(context, {}, soil_day)})
        if (not phase or harvest_id in harvests or harvest_day != day or soil_day < max(sowing, study["observation_start"])
                or (soil_day != day and past_input_age(soil_day, day, _MAX_AGE, soil_phase, phase) is None)):
            raise ValueError("采收日期或样本重复，或土检超出同一预计生育阶段内向前两天的范围。")
        harvests.add(harvest_id)
        factors, daily = _window(weather, day, row["values"], target_refs)
        used.update(ref for entry in daily for ref in entry["snapshot_ids"].values())
        values = {FEATURES[0]: (day - sowing).days, **factors,
                  **{code: row["values"][code] for code in _SOIL + TARGETS}}
        rows.append({**row, "values": values})
        proofs.append({"business_date": row["business_date"], "sample": sample, "soil_observation_id": soil_id,
                       "soil_date": soil_day.isoformat(), "harvest_observation_id": harvest_id,
                       "stage_codes": list(phase[1]), "weather": daily})
    table = ObservationTable.model_validate({"columns": growth_columns() + [columns[c] for c in _SOIL + TARGETS],
                                             "rows": rows}).sealed()
    return {"profile": PROFILE, "study_id": study_id, "sowing_date": sowing.isoformat(), "table": table,
            "source_snapshot_ids": sorted(used), "rows": proofs,
            "rules": {"soil_max_age_days": _MAX_AGE, "previous_days": _WINDOW, "include_target_day": False,
                      "stage_schedule_sha256": identity_sha256(schedule), "purpose": "retrospective"}}
