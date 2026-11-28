# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 23:43
# @Author  : Codex
# @File    : collection_forms.py
"""统一最终指标录入合同与历史原始测量合同，按准确协议核验并保留来源。"""

from functools import cache
from importlib.resources import files
import json
import math
from typing import Literal

from jsonschema import Draft202012Validator, FormatChecker

from .contracts.identifiers import identity_sha256

EntryFormat = Literal["indicator_results_v1", "legacy_raw_v1"]
RESULT_ENTRY = "indicator_results_v1"
LEGACY_ENTRY = "legacy_raw_v1"


def entry_form(rule: dict, entry_format: EntryFormat = RESULT_ENTRY) -> dict:
    """从任务冻结指标生成最终值合同；历史原始协议保留原字段及计算规则。"""
    original = rule.get("form_contract") or {"fields": {
        item["field_code"]: {"name": item["name"], "unit": item["unit"], "schema": item["validation_schema"]}
        for item in rule["indicators"]}, "calculations": {}, "validation_rules": []}
    if entry_format == LEGACY_ENTRY:
        return original
    if entry_format != RESULT_ENTRY:
        raise ValueError("Unsupported collection entry format")
    fields = {}
    for item in rule["indicators"]:
        code = item["field_code"]
        field = original["fields"][code]
        guidance = item.get("requirement", {}).get("method", {}).get("instructions", "")
        recipe = original["calculations"].get(code)
        if recipe:
            guidance += " 参考换算：%s = %s × (%s) ÷ (%s)。填写已核算结果，平台不复算原始测量。" % (
                field["name"], recipe["factor"], " × ".join(original["fields"][key]["name"] for key in recipe["numerators"]),
                " × ".join(original["fields"][key]["name"] for key in recipe["denominators"]))
        fields[code] = {**field, "guidance": guidance}
    rules = [row for row in original["validation_rules"] if row.get("rule") == "lte" and {row["left"], row["right"]} <= fields.keys()]
    value = {"fields": fields, "calculations": {}, "validation_rules": rules, "entry_format": RESULT_ENTRY}
    return {**value, "sha256": identity_sha256(value)}


@cache
def _contracts() -> tuple[dict, dict]:
    """加载随安装包发布的准确表单和明确计算式，不依赖源码目录。"""
    root = files("modarchitect.contracts")
    return (json.loads(root.joinpath("manual-collection-forms-v1.json").read_bytes()),
            json.loads(root.joinpath("manual-collection-calculations-v1.json").read_bytes()))


def _schema(field: dict) -> dict:
    """按表单真实控件与已登记范围形成校验，不补造未知科学阈值。"""
    numeric = field["control"] in {"integer", "decimal"} or field.get("read_only")
    result = {"type": "integer" if field["control"] == "integer" else "number"} if numeric else {
        "type": "string", "minLength": 1, "pattern": r"\S",
    }
    for source, target in (("min", "minimum"), ("max", "maximum"), ("exclusive_min", "exclusiveMinimum")):
        if source in field:
            value = field[source]
            if source == "exclusive_min" and isinstance(value, bool):
                if value:
                    result[target] = field["min"]
                    result.pop("minimum", None)
            else:
                result[target] = value
    if field["control"] == "date":
        result["format"] = "date"
    if field.get("options"):
        result["enum"] = [item["value"] if isinstance(item, dict) else item for item in field["options"]]
    return result


def freeze_form(form_code: str, form_version: str, unit_kind: str, indicators: list[dict],
                validation_rules: list[dict]) -> dict:
    """闭包展开本次指标的原始字段、面积和配对证据，冻结准确规程。"""
    contracts, calculations = _contracts()
    form = contracts["forms"].get(form_code)
    if form is None or form_version != contracts["version"]:
        raise ValueError("The exact executable manual form version is unavailable")
    fields = {field["code"]: field for field in form["fields"]}
    selected = {item["field_code"] for item in indicators}
    needed, pending, derived = set(), list(selected), {}
    recipes = calculations.get(form_code, {})
    while pending:
        code = pending.pop()
        if code in needed:
            continue
        field = fields.get(code)
        if field is None or unit_kind not in field["scales"]:
            raise ValueError("The collection form field or its sampling scale is unsupported: %s" % code)
        needed.add(code)
        if field.get("read_only"):
            recipe = recipes.get(code)
            if recipe is None:
                raise ValueError("A derived collection field has no approved calculation: %s" % code)
            derived[code] = recipe
            pending.extend([*recipe["numerators"], *recipe["denominators"]])
        for rule in validation_rules:
            if code in rule.get("when", {}).get("any_present", ()):
                pending.extend(rule["require"])
            if rule.get("rule") == "lte" and code == rule["left"]:
                pending.append(rule["right"])
            if set(rule) not in ({"when", "require"}, {"rule", "left", "right", "when_present"}):
                raise ValueError("The collection form declares an unsupported quality rule")
    frozen = {code: {"name": fields[code]["label"], "unit": fields[code].get("unit_code"),
                     "schema": _schema(fields[code])} for code in sorted(needed)}
    active = [rule for rule in validation_rules if set(rule.get("when", {}).get("any_present", ())) & needed
              or rule.get("left") in needed]
    value = {"fields": frozen, "calculations": derived, "validation_rules": active}
    return {**value, "sha256": identity_sha256(value)}


def validate_form_record(form: dict, measurements: dict, context: dict) -> tuple[dict, dict]:
    """按调用方指定的准确录入合同检查字段；旧原始协议才执行冻结换算。"""
    expected = set(form["fields"]) - form["calculations"].keys()
    numeric = {key for key in expected if form["fields"][key]["unit"] is not None}
    textual = expected - numeric
    if set(measurements) != numeric or set(context) != textual:
        missing = expected - measurements.keys() - context.keys()
        extra = measurements.keys() | context.keys()
        extra -= expected
        raise ValueError("Collection form raw fields differ; missing: %s; unexpected: %s" % (
            ", ".join(sorted(missing)), ", ".join(sorted(extra)),
        ))
    values = dict(context)
    for code, measurement in measurements.items():
        if measurement["unit"] != form["fields"][code]["unit"]:
            raise ValueError("Incorrect unit for collection field %s" % code)
        values[code] = measurement["value"]
    for code, value in values.items():
        if not Draft202012Validator(form["fields"][code]["schema"], format_checker=FormatChecker()).is_valid(value):
            raise ValueError("Collection field %s violates its frozen form validation" % code)
        if isinstance(value, (int, float)) and (isinstance(value, bool) or not math.isfinite(value)):
            raise ValueError("Collection form field is not a finite number: %s" % code)
    for code, recipe in form["calculations"].items():
        value = recipe["factor"]
        for field in recipe["numerators"]:
            value *= values[field]
        for field in recipe["denominators"]:
            if values[field] <= 0:
                raise ValueError("Derived collection field requires a positive denominator: %s" % field)
            value /= values[field]
        values[code] = value
    for code, value in values.items():
        if isinstance(value, (int, float)) and (isinstance(value, bool) or not math.isfinite(value)):
            raise ValueError("Collection form field is not a finite number: %s" % code)
        if not Draft202012Validator(form["fields"][code]["schema"], format_checker=FormatChecker()).is_valid(value):
            raise ValueError("Collection field %s violates its frozen form validation" % code)
    for rule in form["validation_rules"]:
        if rule.get("rule") == "lte" and rule["left"] in values and rule["right"] in values:
            if values[rule["left"]] > values[rule["right"]]:
                raise ValueError("Collection paired measurement %s exceeds %s" % (rule["left"], rule["right"]))
        if set(rule.get("when", {}).get("any_present", ())) & values.keys():
            if not set(rule["require"]) <= values.keys():
                raise ValueError("Collection form is missing conditional evidence")
    return values, {key: value for key, value in measurements.items()}
