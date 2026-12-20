# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 17:31
# @Author  : Codex
# @File    : crop_varieties.py
"""从MLGrowth按作物读取品种，显式隔离本地模拟目录和真实目录。"""

import os
import re
from datetime import date, timedelta

import httpx
from jsonschema import Draft202012Validator, ValidationError

from .business import BusinessUnavailable
from .contracts.identifiers import identity_sha256
from .crop_growth_stages import growth_stages_from_template, is_tuber_formation
from .contracts.model_center.components import Code, Contract

VARIETY_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


class VarietyStagesUnavailable(BusinessUnavailable):
    """可公开定位的品种阶段依赖不可用，不携带远端响应或凭据。"""


class VarietyStageAnchorRequired(ValueError):
    """品种生产周期不能仅凭播种日期确定所有阶段起点。"""


class PlanSeason(Contract):
    """工作计划已核验的作物、品种号和本茬播种日。"""

    crop_code: Code
    variety_no: str
    sowing_date: date


def read_plan_stage_schedules(seasons: list[PlanSeason]) -> dict:
    """仅返回品种预计日期，不创建研究、任务或实测物候。"""
    items = []
    registrations = {}
    seen = set()
    for season in seasons:
        crop, variety, day = season.crop_code, season.variety_no, season.sowing_date
        if (crop, variety, day) in seen:
            continue
        seen.add((crop, variety, day))
        row = season.model_dump(mode="json")
        try:
            if (crop, variety) not in registrations:
                registrations[crop, variety] = read_variety_registration(crop, variety)
            reg = registrations[crop, variety]
            schedule = read_variety_stage_schedule(crop, variety, day, reg["template_sha256"], registration=reg)
            catalog = schedule.pop("stage_catalog")
            row.update(schedule)
            harvest, _ = derive_harvest_date(crop, variety, day, reg)
            row["estimated_harvest_date"] = harvest.isoformat()
            if crop == "potato":
                row["potato_tuber_formation_codes"] = [
                    stage["code"] for stage in catalog["items"] if is_tuber_formation(stage.get("bbch_code"))
                ]
        except VarietyStagesUnavailable:
            row["issue"] = "品种阶段服务暂不可用，请稍后重试"
        except VarietyStageAnchorRequired:
            row["issue"] = "该品种需要独立的生产周期起点"
        except (ValueError, KeyError, TypeError):
            row["issue"] = "品种编号、参考时长或阶段模板未通过核对"
        items.append(row)
    return {"items": items}


def read_crop_varieties(crop_code: str, *, simulation: bool = False) -> dict:
    """只消费实际品种API；上游不可用时仅显式本地模式提供标记的模拟项。"""
    base = os.getenv("MODARCHITECT_MLGROWTH_URL", "https://api.sumfen.com/mlgrowth").rstrip("/")
    try:
        response = httpx.get(base + "/api/crops/varieties", params={"crop_code": crop_code}, timeout=5)
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows, list) or len(rows) > 10000:
            raise ValueError("Invalid MLGrowth variety catalog")
        items = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid variety catalog entry")
            code = row["variety_no"]
            name = row.get("variety_name_cn") or row["variety_name"]
            if row["crop_code"] != crop_code or not isinstance(code, str) or re.fullmatch(VARIETY_PATTERN, code) is None or not isinstance(name, str) or not name.strip():
                raise ValueError("Variety catalog differs from the selected crop")
            items.append({"variety_no": code, "crop_code": crop_code, "name": name})
        if len({row["variety_no"] for row in items}) != len(items):
            raise ValueError("Variety catalog contains duplicate identifiers")
        return {"crop_code": crop_code, "status": "available", "evidence_kind": "business", "items": items}
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        if simulation:
            return {"crop_code": crop_code, "status": "available", "evidence_kind": "engineering_simulation",
                    "note": "MLGrowth品种列表暂不可用；此项仅供本地配置与任务联验，不代表真实品种或WOFOST运行资格。",
                    "items": [{"variety_no": "SIM_" + crop_code, "crop_code": crop_code, "name": "模拟品种（仅本地预览）"}]}
        return {"crop_code": crop_code, "status": "unavailable", "evidence_kind": "business", "items": []}


def check_plan_variety(definition: dict, retained: dict | None, owner) -> None:
    """新增或换作物/品种时核验目录，准确旧版本的原选择不因上游失联而被改写。"""
    number = definition.get("crop_variety_no")
    if number is None:
        return
    crop = definition.get("crop_code")
    if not isinstance(crop, str) or not crop:
        raise ValueError("Choose a crop before selecting a variety")
    if retained and (retained.get("crop_code"), retained.get("crop_variety_no")) == (crop, number):
        return
    simulation = owner.company.source == "modarchitect_workspace" and os.getenv("MODARCHITECT_LOCAL_BUSINESS_SIMULATION") == "1"
    catalog = read_crop_varieties(crop, simulation=simulation)
    if catalog["status"] != "available":
        raise BusinessUnavailable("MLGrowth crop variety catalog is unavailable")
    if not any(row["variety_no"] == number for row in catalog["items"]):
        raise ValueError("Selected variety does not belong to the research crop")


def read_variety_registration(crop_code: str, variety_no: str) -> dict:
    """全周期和指定阶段共同核验品种身份，上游不可用不能当作校验通过。"""
    if re.fullmatch(VARIETY_PATTERN, variety_no) is None:
        raise ValueError("Invalid crop variety identifier")
    base = os.getenv("MODARCHITECT_MLGROWTH_URL", "https://api.sumfen.com/mlgrowth").rstrip("/")
    key = os.getenv("MODARCHITECT_MLGROWTH_BUSINESS_KEY")
    try:
        response = httpx.get(base + "/api/crops/varieties/" + variety_no,
                            headers={"X-MLGrowth-Business-Key": key} if key else {}, timeout=5)
        response.raise_for_status()
        registration = response.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise ValueError("MLGrowth 中不存在该作物品种，请选择研究作物的真实品种。") from exc
        raise VarietyStagesUnavailable("MLGrowth variety identity is unavailable") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise VarietyStagesUnavailable("MLGrowth variety identity is unavailable") from exc
    if not isinstance(registration, dict) or registration.get("variety_no") != variety_no:
        raise ValueError("MLGrowth 返回的品种编号与本次实施不一致。")
    if registration.get("crop_code") != crop_code:
        raise ValueError("实施品种所属作物（%s）与研究作物（%s）不一致，请选择研究作物的品种。" % (registration.get("crop_code"), crop_code))
    return registration


def variety_identity(registration: dict) -> dict:
    """只封存作物和品种身份依据，不复制模型参数或虚构模型运行资格。"""
    result = {key: registration[key] for key in ("crop_code", "variety_no")}
    return {**result, "sha256": identity_sha256(result)}


def derive_harvest_date(crop_code: str, variety_no: str, sowing_date: date, registration: dict) -> tuple[date, dict]:
    """未填写收获日期时，仅依据 MLGrowth 品种登记的参考种植周期推算预计收获日期，不凭空编造天数。"""
    if not isinstance(registration, dict) or registration.get("crop_code") != crop_code or registration.get("variety_no") != variety_no:
        raise ValueError("MLGrowth 品种登记与当前实施作物或品种不一致，无法推算预计收获日期。")
    cycle_days = None
    source_field = None
    ref_days = registration.get("reference_growth_cycle_days")
    durations = registration.get("stage_durations_days")
    if type(ref_days) is int and 1 <= ref_days <= 730:
        if isinstance(durations, dict) and durations and all(type(v) is int and v >= 0 for v in durations.values()):
            if sum(durations.values()) != ref_days:
                raise ValueError("MLGrowth 品种阶段天数之和与参考种植周期不一致，请手动填写预计收获日期。")
        cycle_days, source_field = ref_days, "reference_growth_cycle_days"
    elif isinstance(registration.get("reference_cycle_totals_days"), dict):
        totals = registration["reference_cycle_totals_days"]
        if len(totals) == 1:
            only_days = next(iter(totals.values()))
            cycles = registration.get("reference_cycles")
            if cycles is not None and (not isinstance(cycles, dict) or cycles.keys() != totals.keys()
                    or any(not isinstance(days, dict) or not days or any(type(n) is not int or n < 0 for n in days.values())
                           or sum(days.values()) != totals[key] for key, days in cycles.items())):
                raise ValueError("MLGrowth 品种参考周期与阶段天数不一致。")
            if type(only_days) is int and 1 <= only_days <= 730:
                cycle_days, source_field = only_days, "reference_cycle_totals_days"
    elif isinstance(durations, dict) and durations and all(type(v) is int and v >= 0 for v in durations.values()):
        total = sum(durations.values())
        if 1 <= total <= 730:
            cycle_days, source_field = total, "stage_durations_days"
    if cycle_days is None:
        raise ValueError("未填写预计或实际收获日期，且 MLGrowth 品种信息缺少可用的参考种植周期（1–730 天），请手动填写预计收获日期。")
    derived = sowing_date + timedelta(days=cycle_days - 1)
    if not 0 <= (derived - sowing_date).days <= 730:
        raise ValueError("按品种参考种植周期推算出的预计收获日期超出支持的单季种植范围（1–730 天），请手动填写。")
    return derived, {
        "source": "variety_reference_cycle",
        "field": source_field,
        "cycle_days": cycle_days,
        "sowing_date": sowing_date.isoformat(),
        "derived_harvest_date": derived.isoformat(),
    }


def require_study_variety(context: dict, crop_code: str | None) -> None:
    """直接实施写入前核验冻结身份；旧无证据实例必须补查真实登记。"""
    binding = context.get("business_binding")
    if not binding:
        return
    if not crop_code:
        raise ValueError("直接实施缺少研究作物，不能核验品种身份。")
    expected = {"crop_code": crop_code, "variety_no": binding["crop_variety_no"]}
    frozen = context.get("variety_identity")
    if frozen is not None:
        if frozen != {**expected, "sha256": identity_sha256(expected)}:
            raise ValueError("Study variety identity differs from the frozen crop binding")
    else:
        read_variety_registration(crop_code, expected["variety_no"])


def read_variety_stage_schedule(crop_code: str, variety_no: str, sowing_date: date, template_sha256: str, *, registration: dict | None = None) -> dict:
    """按登记的准确模板和时长推算参考分段；不把日历推算当实际物候。"""
    base = os.getenv("MODARCHITECT_MLGROWTH_URL", "https://api.sumfen.com/mlgrowth").rstrip("/")
    try:
        registration = registration if registration is not None else read_variety_registration(crop_code, variety_no)
        if registration["crop_code"] != crop_code or registration["variety_no"] != variety_no:
            raise ValueError("Variety identity differs")
        params = {"template_version": registration["template_version"]}
        if registration.get("profile_code"):
            params["profile_code"] = registration["profile_code"]
        response = httpx.get(base + "/api/crops/" + crop_code + "/variety-template", params=params, timeout=5)
        response.raise_for_status()
        template = response.json()
        catalog = growth_stages_from_template(template, crop_code)
        digest = template.pop("template_sha256")
        if (digest != template_sha256 or digest != registration["template_sha256"]
                or identity_sha256(template) != digest or template["crop_code"] != crop_code
                or template["template_version"] != registration["template_version"]
                or catalog.status != "approved"
                or (registration.get("profile_code") is not None
                    and registration["profile_code"] != template.get("profile_code"))):
            raise ValueError("Variety stage template checksum differs")
        stages = template["stages"]["crop_observation_stages"]
        properties = template["request_schema"]["properties"]
        separate_cycles = registration.get("reference_cycles") is not None
        if separate_cycles:
            cycles = template["production_profile"]["cycles"]
            if len(cycles) != 1 or cycles[0]["stages"][0]["code"] not in {"sowing", "planting"}:
                raise VarietyStageAnchorRequired("该品种包含独立生产周期或非播种起点，需补充周期起始日期后才能推算阶段。")
            values = registration["reference_cycles"]
            Draft202012Validator(properties["reference_cycles"]).validate(values)
            if (identity_sha256(values) != registration["reference_cycles_sha256"]
                    or registration["reference_cycle_totals_days"] != {code: sum(days.values()) for code, days in values.items()}):
                raise ValueError("Reference cycle checksum differs")
            durations = values[cycles[0]["code"]]
            duration_digest = registration["reference_cycles_sha256"]
            stages = cycles[0]["stages"]
        else:
            durations = registration["stage_durations_days"]
            Draft202012Validator(properties["stage_durations_days"]).validate(durations)
            duration_digest = registration["stage_durations_sha256"]
            if identity_sha256(durations) != duration_digest or sum(durations.values()) != registration["reference_growth_cycle_days"]:
                raise ValueError("Variety reference duration checksum differs")
        if (not stages or stages[0]["code"] not in {"sowing", "planting"}
                or len(stages) != len({stage["code"] for stage in stages})
                or set(durations) != {stage["code"] for stage in stages}
                or any(type(value) is not int or not 0 <= value <= 3660 for value in durations.values())
                or not 1 <= sum(durations.values()) <= 3660):
            raise ValueError("Variety stages require complete integer durations and a planting anchor")
        rows, cursor = [], sowing_date
        for stage in stages:
            days = durations[stage["code"]]
            rows.append({"code": stage["code"], "name": stage["name"], "duration_days": days,
                         "start_date": cursor.isoformat(), "end_date": (cursor + timedelta(days=max(days - 1, 0))).isoformat(),
                         **({"same_day_onset": True} if separate_cycles and days == 0 else {})})
            cursor += timedelta(days=days)
        return {"crop_code": crop_code, "variety_no": variety_no, "template_version": registration["template_version"],
                "template_sha256": digest, "durations_sha256": duration_digest, "basis": "variety_reference_days",
                "sowing_date": sowing_date.isoformat(), "stages": rows,
                "stage_catalog": {"crop_code": crop_code, "status": "approved", "template_sha256": digest,
                                  "template_version": registration["template_version"], "items": stages}}
    except httpx.HTTPError as exc:
        raise VarietyStagesUnavailable("MLGrowth variety stage registration is unavailable") from exc
    except VarietyStageAnchorRequired:
        raise
    except (ValueError, KeyError, TypeError, OverflowError, ValidationError) as exc:
        raise ValueError("MLGrowth 品种时长、作物或阶段版本不匹配，无法推算采集日历。") from exc
