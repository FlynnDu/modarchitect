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
from .crop_growth_stages import growth_stages_from_template

VARIETY_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


class VarietyStagesUnavailable(BusinessUnavailable):
    """可公开定位的品种阶段依赖不可用，不携带远端响应或凭据。"""


class VarietyStageAnchorRequired(ValueError):
    """品种生产周期不能仅凭播种日期确定所有阶段起点。"""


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


def read_variety_stage_schedule(crop_code: str, variety_no: str, sowing_date: date, template_sha256: str) -> dict:
    """按登记的准确模板和时长推算参考分段；不把日历推算当实际物候。"""
    base = os.getenv("MODARCHITECT_MLGROWTH_URL", "https://api.sumfen.com/mlgrowth").rstrip("/")
    key = os.getenv("MODARCHITECT_MLGROWTH_BUSINESS_KEY")
    headers = {"X-MLGrowth-Business-Key": key} if key else {}
    try:
        response = httpx.get(base + "/api/crops/varieties/" + variety_no, headers=headers, timeout=5)
        response.raise_for_status()
        registration = response.json()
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
