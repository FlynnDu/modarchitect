# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 16:36
# @Author  : Codex
# @File    : component_catalog_v1.py
"""组件关系合同第一版。建库登记、设计保存、准确版本回读共用同一映射。"""

from copy import deepcopy

from sqlalchemy import (
    ARRAY, Boolean, CheckConstraint, Column, Enum, ForeignKey, Integer, JSON,
    SmallInteger, String, Table, Text, UniqueConstraint, Uuid, select,
)

from ..contracts.identifiers import identity_sha256
from ..contracts.platform_codes import Space
from .base import DesignConflict
from .classifications import TYPES

_MAIN = ("code", "revision", "name", "summary", "category", "execution_mode", "algorithm",
         "mechanism", "requirements", "limitations", "composable")
_OPTIONAL = ("requires_instance", "related_capabilities", "runtime_parameters", "selection_options")
_IMPLEMENTATION = ("module", "symbol", "source_sha256")
_DATA_TYPE = ("semantic", "version", "shape", "unit", "alignment")
_EXECUTION = ("operations", "sampling_units")


def catalog_tables(metadata, *, number_column=None):
    """按组件版本、端口方向和声明顺序建立准确引用。"""
    def code(space):
        """0055 的历史 DDL 使用原字段，其后由当前元数据提供整数列。"""
        if number_column is None:
            return Column("code", String(96), nullable=False)
        return number_column("code", space)

    # 0055 初建时保存发行原值，当前表按登记的类型及单位编解码。
    current = number_column is not None
    def category(key, family, *, many=False, nullable=False, legacy=None):
        """历史版本在写入 0055 时尚未分配分类号。"""
        kind = TYPES[family]
        if current:
            return kind.column(key, nullable=nullable, many=many)
        original = legacy or (ARRAY(Text) if many else Enum(*kind.codes, name=family))
        return Column(key, original, nullable=nullable)

    definitions = Table(
        "model_component_definitions", metadata,
        Column("definition_id", Uuid, primary_key=True),
        code(Space.COMPONENT),
        Column("revision", Integer, nullable=False),
        Column("contract_sha256", String(64), nullable=False),
        Column("name", Text, nullable=False),
        Column("summary", Text, nullable=False),
        category("category", "model_component_category"),
        category("execution_mode", "model_execution_mode"),
        Column("algorithm", Text, nullable=False),
        Column("mechanism", Text, nullable=False),
        Column("module", Text, nullable=False),
        Column("symbol", Text, nullable=False),
        Column("source_sha256", String(64), nullable=False),
        Column("requirements", ARRAY(Text), nullable=False),
        Column("limitations", ARRAY(Text), nullable=False),
        Column("composable", Boolean, nullable=False),
        Column("requires_instance", Boolean),
        category("related_capabilities", "model_capability", many=True, nullable=True),
        Column("runtime_parameters", ARRAY(Text)),
        category("operations", "research_run_kind", many=True, nullable=True),
        category("sampling_units", "observation_scale", many=True, nullable=True),
        Column("selection_options", JSON(none_as_null=True)),
        *([category("model_kind", "research_model_kind", nullable=True)] if current else []),
        Column("configuration", JSON, nullable=False),
        UniqueConstraint("code", "revision", name="uq_component_revision"),
        CheckConstraint("revision >= 1", name="ck_component_revision"),
        CheckConstraint("contract_sha256 ~ '^[a-f0-9]{64}$'", name="ck_component_sha256"),
        CheckConstraint("source_sha256 ~ '^[a-f0-9]{64}$'", name="ck_component_source_sha256"),
    )
    ports = Table(
        "model_component_ports", metadata,
        Column("definition_id", ForeignKey(definitions.c.definition_id), primary_key=True),
        Column("is_output", Boolean, primary_key=True),
        Column("position", SmallInteger, primary_key=True),
        code(Space.PORT),
        Column("name", Text, nullable=False),
        Column("description", Text, nullable=False),
        category("semantic", "model_port_semantic", legacy=String(96)),
        Column("version", Integer, nullable=False),
        category("shape", "model_port_shape"),
        number_column("unit", Space.UNIT) if current else Column("unit", Text, nullable=False),
        category("alignment", "model_port_alignment"),
        Column("required", Boolean),
        Column("allow_none", Boolean),
        category("projection", "model_port_projection", nullable=True),
        category("output_view", "model_output_view", legacy=String(96), nullable=True),
        Column("declares_view", Boolean, nullable=False),
        UniqueConstraint("definition_id", "is_output", "code", name="uq_model_port_code"),
        CheckConstraint("position >= 0 AND version > 0 AND (declares_view OR output_view IS NULL)",
                        name="ck_model_port_contract"),
    )
    parameters = Table(
        "model_component_parameters", metadata,
        Column("definition_id", ForeignKey(definitions.c.definition_id), primary_key=True),
        Column("position", SmallInteger, primary_key=True),
        code(Space.PARAMETER),
        Column("required", Boolean, nullable=False),
        Column("annotation", Text),
        Column("default_value", Text),
        UniqueConstraint("definition_id", "code", name="uq_model_parameter_code"),
        CheckConstraint("position >= 0", name="ck_model_parameter_position"),
    )
    return definitions, ports, parameters


def split_contract(identity, contract, *, legacy=False):
    """只拆准确声明。保留动态算法模式，禁止不认识的字段在拆分中静默丢失。"""
    value = deepcopy(contract)
    ports, parameters = [], []
    for direction in ("inputs", "outputs"):
        for position, port in enumerate(value.pop(direction)):
            dtype = port.pop("data_type")
            ports.append(dict(definition_id=identity, is_output=direction == "outputs", position=position,
                              declares_view="output_view" in port, **dtype, **port))
    for position, parameter in enumerate(value.pop("native_parameters")):
        parameters.append(dict(definition_id=identity, position=position,
                               default_value=parameter.pop("default", None), **parameter))
    value.update(value.pop("implementation"))
    model = value["configuration"].get("research_model", {})
    if not legacy:
        value["model_kind"] = model.pop("kind", None)
    execution = model.get("execution", {})
    for key in _EXECUTION:
        value[key] = execution.pop(key, None)
    return value, ports, parameters


def verified_components(connection, tables, query):
    """批量读父子表，核验原始规范摘要。节点数增加不增加查询轮数。"""
    _, ports, parameters = tables
    rows = list(connection.execute(query).mappings())
    contracts = {}
    for row in rows:
        definition = {key: row[key] for key in _MAIN}
        definition.update({key: row[key] for key in _OPTIONAL if row[key] is not None})
        definition["implementation"] = {key: row[key] for key in _IMPLEMENTATION}
        definition["configuration"] = deepcopy(row["configuration"])
        if row.get("model_kind") is not None:
            definition["configuration"]["research_model"]["kind"] = row["model_kind"]
        for key in _EXECUTION:
            if row[key] is not None:
                definition["configuration"]["research_model"]["execution"][key] = row[key]
        definition.update(inputs=[], outputs=[], native_parameters=[])
        contracts[row["definition_id"]] = definition
    if not rows:
        return rows
    for table in (ports, parameters):
        children = select(table).where(table.c.definition_id.in_(contracts.keys())).order_by(*table.primary_key)
        for child in connection.execute(children).mappings():
            item = {key: value for key, value in child.items() if value is not None}
            definition = contracts[item.pop("definition_id")]
            position = item.pop("position")
            if table is ports:
                target = definition["outputs" if item.pop("is_output") else "inputs"]
                item["data_type"] = {key: item.pop(key) for key in _DATA_TYPE}
                if item.pop("declares_view"):
                    item.setdefault("output_view", None)
            else:
                target = definition["native_parameters"]
                if "default_value" in item:
                    item["default"] = item.pop("default_value")
            if position != len(target):
                raise DesignConflict("Persisted component order differs")
            target.append(item)
    for row in rows:
        if identity_sha256(contracts[row["definition_id"]]) != row["contract_sha256"]:
            raise DesignConflict("Persisted component contract checksum differs")
    return [dict(row, contract=contracts[row["definition_id"]]) for row in rows]
