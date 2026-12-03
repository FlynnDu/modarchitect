# -*- coding: utf-8 -*-
# @Time    : 2026/11/12 12:43
# @Author  : Codex
# @File    : execution.py
"""声明研究操作、准确组件的执行能力及节点输入用途。"""

from importlib.resources import files
import json
from typing import Literal

from pydantic import Field, model_serializer, model_validator

from ..model_center.definitions import Code, ComponentReference, Contract

ResearchOperation = Literal["train", "predict", "analyze", "simulate", "calibrate"]
PURPOSE_OPERATIONS = {"train": "train", "explore": "analyze", "simulate": "simulate",
                      "fit": "calibrate", "predict": "predict", "evaluate": "analyze"}
UsagePhase = Literal["training", "application", "analysis", "evaluation"]


class MethodSetting(Contract):
    """准确修订采用的固定算法设置。"""

    code: Code
    name: str
    value: str | bool | int | float


class FieldUsage(Contract):
    """请求字段的科学用途；用途不改变变量本体、单位或来源性质。"""

    role: Literal["feature", "label", "driver", "derived", "analysis"]
    phases: tuple[UsagePhase, ...]

    @model_validator(mode="after")
    def valid_phases(self):
        """阶段必须明确且不重复。"""
        if not self.phases or len(set(self.phases)) != len(self.phases):
            raise ValueError("Variable usage phases must be unique and nonempty")
        return self


class ExecutionCapability(Contract):
    """版本化执行声明；部署镜像资格仍由服务端准确制品登记决定。"""

    operations: tuple[ResearchOperation, ...]
    state_output: Code | None = None
    inference: ComponentReference | None = None
    input_uses: dict[Code, FieldUsage] = Field(default_factory=dict)
    sampling_units: tuple[Literal["field_season", "point", "plant", "quadrat"], ...] = ("field_season",)

    @model_serializer(mode="wrap")
    def preserve_execution_format(self, handler) -> dict:
        """历史能力未声明采样对象时保持原制品和模型的执行声明。"""
        result = handler(self)
        if self.sampling_units == ("field_season",):
            result.pop("sampling_units", None)
        return result

    @model_validator(mode="after")
    def valid_capability(self):
        """禁止空操作、重复操作和无法独立推理的半个训练状态声明。"""
        if not self.operations or len(set(self.operations)) != len(self.operations):
            raise ValueError(
                "Component execution operations must be unique and nonempty"
            )
        if not self.sampling_units or len(set(self.sampling_units)) != len(self.sampling_units):
            raise ValueError("Component sampling units must be explicit and unique")
        if (self.state_output is None) != (self.inference is None):
            raise ValueError("Reusable state requires its exact inference component")
        if (
            self.state_output
            and "train" not in self.operations
            and "calibrate" not in self.operations
        ):
            raise ValueError(
                "Reusable state requires training or calibration capability"
            )
        return self

    def validate_bindings(
        self, schema: dict, inputs: set[str], outputs: set[str]
    ) -> None:
        """能力必须指向真实请求字段、表端口和状态输出。"""
        if self.state_output and self.state_output not in outputs:
            raise ValueError("Declared model state is not a component output")
        for field in self.input_uses:
            binding = (
                schema.get("properties", {})
                .get(field, {})
                .get("x-research-variables", {})
            )
            if binding.get("table_port") not in inputs:
                raise ValueError(
                    "Declared variable usage requires its actual request binding"
                )


class InputUsage(Contract):
    """从权威图和请求推导的节点级用途，不另存第二份因素配置。"""

    node: Code
    port: Code
    field: Code
    variable_code: Code
    role: Literal["feature", "label", "driver", "derived", "analysis"]
    phases: tuple[UsagePhase, ...]
    observed_required: bool


def capability_for_definition(definition, contract_sha256: str) -> ExecutionCapability | None:
    """从组件准确定义及兼容清单解析执行能力，不依赖上层目录加载。"""
    raw = definition.configuration.get("research_model", {}).get("execution")
    if raw is None:
        resource = files("modarchitect.contracts").joinpath("execution-compatibility-v1.json")
        declarations = json.loads(resource.read_text(encoding="utf-8"))
        native = files("modarchitect.contracts").joinpath("native-study-execution-v1.json")
        declarations.update(json.loads(native.read_text(encoding="utf-8")))
        legacy = declarations.get("%s@%s" % (definition.code, definition.revision))
        if legacy is None:
            return None
        if legacy["contract_sha256"] != contract_sha256:
            raise ValueError("Historical execution declaration checksum differs")
        raw = legacy["capability"]
    capability = ExecutionCapability.model_validate(raw)
    capability.validate_bindings(
        definition.configuration.get("research_model", {}).get("request_schema", {}),
        {port.code for port in definition.inputs},
        {port.code for port in definition.outputs},
    )
    return capability
