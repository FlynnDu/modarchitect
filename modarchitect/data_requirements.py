# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 01:06
# @Author  : Codex
# @File    : data_requirements.py
"""解释准确组件声明的背景资料窗口，预检不取数，不从任意配方猜测历史需求。"""

from datetime import date, timedelta
from importlib.resources import files
import json
from typing import Literal

from jsonschema import Draft202012Validator

from .catalog import catalog, research_request_schema
from .contracts.model_center.components import Code, Contract
from .contracts.identifiers import identity_sha256
from .execution_contracts import reference_key


class ComponentDataWindow(Contract):
    """现有滚动日值的准确声明；新原生资料模式须连同消费适配器接入。"""

    kind: Literal["trailing_days"]
    input_port: Code
    configuration_port: Code
    variables_field: Code
    anchor_field: Code
    length_field: Code
    continuity: Literal["daily"]


def component_data_windows(reference: dict) -> tuple[ComponentDataWindow, ...]:
    """新组件在自身合同声明；准确历史组件按摘要兼容登记，不改变原制品。"""
    entry = catalog()[reference["code"], reference["revision"]]
    raw = entry.definition.configuration.get("research_model", {}).get("data_windows")
    if raw is None:
        path = files("modarchitect.contracts").joinpath("component-data-windows-v1.json")
        historic = json.loads(path.read_text(encoding="utf-8")).get(reference_key(reference))
        if historic is None:
            return ()
        if historic["contract_sha256"] != entry.contract_sha256:
            raise ValueError("Component data-window declaration checksum differs")
        raw = historic["windows"]
    windows = tuple(ComponentDataWindow.model_validate(row) for row in raw)
    schema = research_request_schema(entry.definition) or {}
    properties = schema.get("properties", {})
    ports = {port.code: port for port in entry.definition.inputs}
    for window in windows:
        if (window.input_port not in ports or ports[window.input_port].data_type.shape != "table"
                or window.configuration_port not in ports
                or properties.get(window.anchor_field, {}).get("format") != "date"
                or properties.get(window.length_field, {}).get("type") != "integer"
                or properties.get(window.variables_field, {}).get("x-research-variables", {}).get("table_port") != window.input_port):
            raise ValueError("Component data-window declaration differs from its actual ports or request schema")
    return windows


def resolved_data_windows(definition: dict, as_of: date) -> list[dict]:
    """逐实际图节点解析窗口，配置顺序、孤立字段和无关算法均不能扩大取数。"""
    result = []
    recipes = definition["input_recipes"]
    for node in definition["composition"]["nodes"]:
        reference = node["component"]
        declarations = component_data_windows(reference)
        bindings = {binding["port"]: binding["source"] for binding in node["bindings"]}
        for declaration in declarations:
            binding = bindings.get(declaration.configuration_port, {})
            recipe = recipes.get(binding.get("port"), {}) if binding.get("node") is None else {}
            if recipe.get("kind") != "configuration":
                raise ValueError("Automatic data preparation requires the component's frozen configuration")
            parameters = dict(recipe["value"])
            slot = recipe.get("runtime_fields", {}).get(declaration.anchor_field)
            if slot == "cutoff_date":
                parameters[declaration.anchor_field] = as_of.isoformat()
            elif slot is not None or parameters.get(declaration.anchor_field) != as_of.isoformat():
                raise ValueError("Component data-window anchor differs from the requested output date")
            schema = research_request_schema(catalog()[reference["code"], reference["revision"]].definition)
            if next(Draft202012Validator(schema).iter_errors(parameters), None) is not None:
                raise ValueError("Component data-window parameters violate the exact request schema")
            days = parameters[declaration.length_field]
            if type(days) is not int or not 1 <= days <= 366:
                raise ValueError("Component data-window length exceeds the bounded daily preparation contract")
            if as_of.toordinal() < days:
                raise ValueError("Component background window precedes the supported calendar")
            data_binding = bindings.get(declaration.input_port, {})
            data_recipe = recipes.get(data_binding.get("port"), {}) if data_binding.get("node") is None else {}
            variables = parameters[declaration.variables_field]
            if data_recipe.get("kind") != "observations" or not set(variables) <= set(data_recipe["variable_codes"]):
                raise ValueError("Component background data requires its actual external observation binding")
            result.append({"node": node["code"], "component": reference, "input_port": declaration.input_port,
                           "contract_sha256": catalog()[reference["code"], reference["revision"]].contract_sha256,
                           "variable_codes": variables, "kind": declaration.kind, "continuity": declaration.continuity,
                           "window_days": days, "output_date": as_of.isoformat(),
                           "start_date": (as_of - timedelta(days=days - 1)).isoformat(), "end_date": as_of.isoformat()})
    if result:
        declared = {(window["node"], window["input_port"]) for window in result}
        for node in definition["composition"]["nodes"]:
            entry = catalog()[node["component"]["code"], node["component"]["revision"]]
            if any(port.data_type.shape == "table" and (node["code"], port.code) not in declared
                   for port in entry.definition.inputs):
                raise ValueError("Mixed component time scopes require an explicit per-port dataset adapter")
    return result


def background_window_covers(definition: dict, requirements: tuple[str, ...], start: date, end: date, output_date: date) -> bool:
    """只有真实消费列的合同窗口可越过采样日期；此判断不替代企业和对象授权。"""
    windows = resolved_data_windows(definition, output_date)
    codes = {code for window in windows for code in window["variable_codes"]}
    selected = [row for row in definition["collection_requirements"]
                if row["source"] == "third_party" and (not requirements or row["code"] in requirements)]
    if not windows or not selected or (requirements and set(requirements) != {row["code"] for row in selected}):
        return False
    return (all(row["variable_code"] in codes for row in selected)
            and min(date.fromisoformat(row["start_date"]) for row in windows) <= start <= end <= output_date)


def missing_window_dates(windows: list[dict], observations: dict, objects: list[dict]) -> list[dict]:
    """按实际对象和每个消费列核对连续日，不用其他对象或额外标签冒充背景覆盖。"""
    members = {(identity_sha256(row["object"]), row["business_date"], code)
               for row in observations["rows"] for code in row["values"]}
    missing = []
    for window in windows:
        first, last = date.fromisoformat(window["start_date"]), date.fromisoformat(window["end_date"])
        for obj in objects:
            identity = identity_sha256(obj)
            for offset in range((last - first).days + 1):
                day = (first + timedelta(days=offset)).isoformat()
                absent = [code for code in window["variable_codes"] if (identity, day, code) not in members]
                if absent:
                    missing.append({"node": window["node"], "object": obj, "business_date": day, "missing_variables": absent})
    return missing
