# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 18:22
# @Author  : Codex
# @File    : test_model_lifecycle_contracts.py
"""验证准确模型状态与独立推理的通用接入关系，不按算法名称判断资格。"""

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path

import pytest

from modarchitect.catalog import catalog
from modarchitect.contracts.model_center.components import Composition
from modarchitect.execution_contracts import compile_execution, execution_capability, reference_key, validate_execution_profile
import modarchitect.execution_contracts as execution


PAIRS = [(code, revision) for code, revision in catalog()
         if (capability := execution_capability({"code": code, "revision": revision})) and capability.state_output]


def registered_profiles() -> dict:
    """只替换部署镜像身份，组件、类型及用途均读取正式目录。"""
    profiles = {}
    for (code, revision), entry in catalog().items():
        cap = execution_capability({"code": code, "revision": revision})
        row = {"image": "sha256:" + "a" * 64, "outputs": [port.code for port in entry.definition.outputs]}
        if cap and cap.inference:
            row.update(state_output=cap.state_output, inference=reference_key(cap.inference.model_dump(mode="json")))
        profiles["%s@%s" % (code, revision)] = row
    return profiles


def composition() -> Composition:
    """采用正式单节点研究图，校验发生在平台共用执行编译入口。"""
    path = Path(__file__).parents[1] / "modarchitect/web/designer/system-study.json"
    return Composition.model_validate(json.loads(path.read_bytes())["definition"]["composition"])


@pytest.mark.parametrize(("code", "revision"), PAIRS)
def test_all_existing_reusable_model_pairs_keep_exact_contracts(code, revision):
    """全部已登记可复用训练修订保持兼容，不静默修改历史合同。"""
    before = {key: entry.contract_sha256 for key, entry in catalog().items()}
    capability = execution_capability({"code": code, "revision": revision})
    validate_execution_profile("%s@%s" % (code, revision), capability, registered_profiles())
    snapshot = json.loads((Path(__file__).parents[1] / "coding/algorithm-component-inventory-20261126.json").read_bytes())
    historical = {(row["code"], row["revision"]) for row in snapshot["entries"]
                  if (row.get("execution_capability") or {}).get("state_output")}
    assert historical <= set(PAIRS)
    assert before == {key: entry.contract_sha256 for key, entry in catalog().items()}


@pytest.mark.parametrize("defect", [
    "state_semantic", "state_version", "state_unit", "model_input", "optional_state", "predict_operation",
    "missing_output", "output_unit", "required_input", "input_unit", "profile_outputs", "missing_inference",
])
def test_execution_compilation_rejects_incompatible_state_application(monkeypatch, defect):
    """错误状态、输入、输出、操作或制品必须在执行编译阶段被拒绝。"""
    registry = dict(catalog())
    profiles = registered_profiles()
    key = ("multivariate_linear_predict", 1)
    entry = registry[key]
    definition = entry.definition
    inputs, outputs = list(definition.inputs), list(definition.outputs)
    state_index = next(index for index, port in enumerate(inputs) if port.code == "model")
    input_index = next(index for index, port in enumerate(inputs) if port.code == "observations")
    state = inputs[state_index]
    config = deepcopy(definition.configuration)
    if defect.startswith("state_"):
        field, value = {"state_semantic": ("semantic", "unrelated_model"), "state_version": ("version", 99),
                        "state_unit": ("unit", "kg")}[defect]
        inputs[state_index] = state.model_copy(update={"data_type": state.data_type.model_copy(update={field: value})})
    elif defect == "model_input":
        profiles["multivariate_linear_predict@1"]["model_input"] = "not_a_port"
    elif defect == "optional_state":
        inputs[state_index] = state.model_copy(update={"required": False})
    elif defect == "predict_operation":
        config.setdefault("research_model", {})["execution"] = {"operations": ["analyze"]}
    elif defect == "missing_output":
        outputs[0] = outputs[0].model_copy(update={"code": "other_predictions"})
        profiles["multivariate_linear_predict@1"]["outputs"] = ["other_predictions"]
    elif defect == "output_unit":
        outputs[0] = outputs[0].model_copy(update={"data_type": outputs[0].data_type.model_copy(update={"unit": "kg"})})
    elif defect == "required_input":
        inputs.append(inputs[input_index].model_copy(update={"code": "unbound_drivers"}))
    elif defect == "input_unit":
        inputs[input_index] = inputs[input_index].model_copy(update={
            "data_type": inputs[input_index].data_type.model_copy(update={"unit": "kg"})})
    elif defect == "profile_outputs":
        profiles["multivariate_linear_predict@1"]["outputs"] = []
    elif defect == "missing_inference":
        profiles.pop("multivariate_linear_predict@1")
    registry[key] = replace(entry, definition=definition.model_copy(update={"inputs": tuple(inputs), "outputs": tuple(outputs),
                                                                            "configuration": config}))
    monkeypatch.setattr(execution, "catalog", lambda: registry)
    with pytest.raises(ValueError):
        compile_execution(composition(), "train", profiles)


def test_new_component_identity_can_bind_a_declared_state_port_without_algorithm_branches(monkeypatch):
    """不登记新生产算法；独立合同夹具证明新身份与非默认状态端口走同一编译规则。"""
    registry = dict(catalog())
    profiles = registered_profiles()
    train = registry["multivariate_linear_training", 1]
    infer = registry["multivariate_linear_predict", 1]
    capability = execution_capability({"code": "multivariate_linear_training", "revision": 1}).model_dump(mode="json")
    capability["inference"] = {"code": "reviewed_curve_apply", "revision": 1}
    config = deepcopy(train.definition.configuration)
    config.setdefault("research_model", {})["execution"] = capability
    registry["reviewed_curve_fit", 1] = replace(train, definition=train.definition.model_copy(update={
        "code": "reviewed_curve_fit", "configuration": config}))
    infer_config = deepcopy(infer.definition.configuration)
    infer_config.setdefault("research_model", {})["execution"] = {"operations": ["predict"]}
    registry["reviewed_curve_apply", 1] = replace(infer, definition=infer.definition.model_copy(update={
        "code": "reviewed_curve_apply", "configuration": infer_config,
        "inputs": tuple(port.model_copy(update={"code": "parameters"}) if port.code == "model" else port for port in infer.definition.inputs)}))
    profiles["reviewed_curve_fit@1"] = {**profiles["multivariate_linear_training@1"], "inference": "reviewed_curve_apply@1"}
    profiles["reviewed_curve_apply@1"] = {**profiles["multivariate_linear_predict@1"], "model_input": "parameters"}
    graph = composition().model_dump(mode="json")
    graph["nodes"][0]["component"] = {"code": "reviewed_curve_fit", "revision": 1}
    monkeypatch.setattr(execution, "catalog", lambda: registry)
    result = compile_execution(Composition.model_validate(graph), "train", profiles)
    assert result["reviewed_curve_fit@1"]["inference"] == capability["inference"]
