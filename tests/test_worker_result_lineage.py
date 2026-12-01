# -*- coding: utf-8 -*-
# @Time    : 2026/12/2 00:38
# @Author  : Codex
# @File    : test_worker_result_lineage.py
"""通过实际科学执行结果验证 Worker 成果与封存输入的一致关系。"""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from modarchitect.runtime.contracts import ObservationTable
from modarchitect.runtime.containers import Artifact
from modarchitect.runtime.executor import execute
from modarchitect.runtime.preparation import prepare_observations, prepare_prediction
from modarchitect.runtime.service import execution_profiles, profiles
from modarchitect.contracts.identifiers import identity_sha256
from test_research_runtime import ScientificRunner, profiles_file

ROOT = Path(__file__).parents[1]


@pytest.fixture
def training_case(tmp_path, monkeypatch):
    """仅替换容器传输，采用完整封存输入与真实组件计算，不访问数据库。"""
    monkeypatch.setenv("MODARCHITECT_RUNTIME_PROFILES", str(profiles_file(tmp_path / "profiles.json")))
    sample = json.loads((ROOT / "modarchitect/web/designer/multivariable-study.json").read_text(encoding="utf-8"))
    prepared = prepare_observations(sample["definition"], "train", ObservationTable.model_validate(sample["observations"]),
                                    "synthetic", "lineage-test", execution_profiles)
    payload = prepared.payload
    return payload, execute(payload, ScientificRunner()), sample


def test_result_from_changed_plan_is_rejected(training_case):
    """租约正确也不能把不同训练因素的 pipeline 绑定到原封存运行。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    payload, original, _ = training_case
    changed = deepcopy(original)
    configuration = next(recipe["value"] for recipe in changed["pipeline"]["plan"]["input_recipes"].values()
                         if "features" in recipe.get("value", {}))
    configuration["features"] = configuration["features"][:-1]
    assert changed["pipeline"]["plan"] != payload["plan"]
    with pytest.raises(ValueError, match="pipeline.plan"):
        validate_result_lineage(payload, changed)


@pytest.mark.parametrize("field", ["operation", "data_kind", "input_sources", "template_id", "order", "profiles",
                                  "states", "state_ports", "cutoffs", "input_columns", "last_input", "receipt",
                                  "outputs"])
def test_frozen_identity_and_state_relationships_cannot_be_replaced(training_case, field):
    """分别篡改已有冻结身份和状态关系，每个可独立串单的位置都必须拒绝。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    payload, original, _ = training_case
    changed = deepcopy(original)
    if field in {"operation", "data_kind", "input_sources", "template_id"}:
        changed[field] = "different"
    elif field == "order":
        changed["pipeline"]["order"].append("unknown")
    elif field == "profiles":
        next(iter(changed["pipeline"]["profiles"].values()))["image"] = "sha256:" + "a" * 64
    elif field in {"states", "state_ports", "cutoffs"}:
        changed["pipeline"][field] = {}
    elif field == "input_columns":
        changed["pipeline"][field][0]["unit"] = "incorrect"
    elif field == "last_input":
        changed["pipeline"][field]["business_date"] = "1900-01-01"
    elif field == "receipt":
        changed["receipts"][0]["component"]["revision"] += 1
    else:
        changed["outputs"]["unknown"] = {}
    with pytest.raises(ValueError, match="Worker result lineage"):
        validate_result_lineage(payload, changed)


def test_accurate_training_result_remains_unchanged(training_case):
    """准确成果校验通过且不重写输入、状态或原始回执摘要。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    payload, result, _ = training_case
    before = deepcopy((payload, result))
    validate_result_lineage(payload, result)
    assert (payload, result) == before


@pytest.mark.parametrize("kind", ["chain", "calendar", "analysis"])
def test_actual_multi_node_and_analysis_results(training_case, kind):
    """真实多节点转换和分析继续采用准确拓扑，分析不被强求生成模型。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    sample = json.loads((ROOT / "modarchitect/web/designer" / (kind + "-study.json")).read_text(encoding="utf-8"))
    operation = "analyze" if kind == "analysis" else "train"
    prepared = prepare_observations(sample["definition"], operation, ObservationTable.model_validate(sample["observations"]),
                                    "synthetic", "lineage-test", execution_profiles)
    result = execute(prepared.payload, ScientificRunner())
    validate_result_lineage(prepared.payload, result)
    if kind == "analysis":
        assert result["pipeline"] is None
        changed = deepcopy(result)
        changed["pipeline"] = {"states": {"invented": {}}}
        with pytest.raises(ValueError, match="pipeline"):
            validate_result_lineage(prepared.payload, changed)
    else:
        assert len(result["receipts"]) > 1
        changed = json.loads(json.dumps(result))
        receipt = changed["receipts"][-1]
        port = next(iter(receipt["inputs"]))
        receipt["inputs"][port] = "b" * 64
        with pytest.raises(ValueError, match="receipts"):
            validate_result_lineage(prepared.payload, changed)


def test_legacy_queued_input_remains_bound_without_inventing_sources(training_case):
    """旧已封存输入缺可选字段仍须校验，且不能趁兼容附加虚假训练来源。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    payload = deepcopy(training_case[0])
    for field in ("execution_contracts", "input_sources", "data_kind"):
        payload.pop(field, None)
    result = execute(payload, ScientificRunner())
    assert "input_sources" not in result["pipeline"]
    assert result["data_kind"] == "user_supplied"
    validate_result_lineage(payload, result)
    result["pipeline"]["input_sources"] = {"fake": True}
    with pytest.raises(ValueError, match="pipeline"):
        validate_result_lineage(payload, result)


def test_prediction_reuses_exact_pipeline_and_current_prediction_sources(training_case):
    """预测准确保留旧模型，当前输入来源与训练来源分别校验而不互相覆盖。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    _, trained, sample = training_case
    model = {"model_json": trained["pipeline"], "model_id": "lineage-model", "model_sha256": identity_sha256(trained["pipeline"])}
    prediction = prepare_prediction(model, ObservationTable.model_validate(sample["prediction_observations"]),
                                    "synthetic", "lineage-test", profiles(), [])
    runner = ScientificRunner()
    result = execute(prediction.payload, runner)
    assert all("training" not in code for code in runner.calls)
    assert result["input_sources"] != result["pipeline"]["input_sources"]
    validate_result_lineage(prediction.payload, result)
    for field in ("states", "profiles", "cutoffs", "input_sources"):
        changed = deepcopy(result)
        changed["pipeline"][field] = {}
        with pytest.raises(ValueError, match="pipeline"):
            validate_result_lineage(prediction.payload, changed)
    changed = deepcopy(result)
    changed["input_sources"] = result["pipeline"]["input_sources"]
    with pytest.raises(ValueError, match="input_sources"):
        validate_result_lineage(prediction.payload, changed)


def test_training_diagnostic_receipt_is_bound_to_its_training_node(training_case):
    """独立拟合诊断从模型注册表剔除但其输入状态、准确制品和证据仍须一致。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage
    from modarchitect.runtime.training_diagnostics import enable_training_diagnostics

    payload = deepcopy(training_case[0])
    enable_training_diagnostics(payload)
    result = execute(payload, ScientificRunner())
    assert result["training_diagnostics"]
    validate_result_lineage(payload, result)
    changed = deepcopy(result)
    next(iter(changed["training_diagnostics"].values()))["receipt"]["inputs"]["model"] = "c" * 64
    with pytest.raises(ValueError, match="training_diagnostics"):
        validate_result_lineage(payload, changed)


def test_raw_file_digest_is_not_replaced_by_canonical_json_digest(training_case):
    """合法容器输出空白不同仍接受，其原文件摘要保持准确并不伪造内容证明。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    class PrettyFileRunner(ScientificRunner):
        """只改变合法输出文件序列化格式，科学计算结果不变。"""

        def call(self, component, profile, parameters, inputs):
            """返回保留额外空白的准确文件，模拟允许的第三方组件输出。"""
            result = super().call(component, profile, parameters, inputs)
            return {key: Artifact(json.dumps(value.value, indent=2).encode("utf-8")) for key, value in result.items()}

    payload, _, _ = training_case
    result = execute(payload, PrettyFileRunner())
    code, state = next(iter(result["pipeline"]["states"].items()))
    port = result["pipeline"]["state_ports"][code]
    receipt = next(row for row in result["receipts"] if row["node"] == code)
    assert receipt["outputs"][port] != Artifact.encode(state).digest
    validate_result_lineage(payload, result)


def test_all_independent_model_states_are_required(training_case):
    """冻结图有两个训练节点时，不能只保存其中一个状态却声称图执行完整。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    payload = deepcopy(training_case[0])
    graph = payload["plan"]["composition"]
    candidate = deepcopy(graph["nodes"][0])
    candidate["code"] = "second_model"
    graph["nodes"].append(candidate)
    payload["order"].append(candidate["code"])
    result = execute(payload, ScientificRunner())
    assert len(result["pipeline"]["states"]) == 2
    validate_result_lineage(payload, result)
    result["pipeline"]["states"].pop("second_model")
    with pytest.raises(ValueError, match="pipeline.states"):
        validate_result_lineage(payload, result)


def test_native_simulation_preserves_artifact_edges_and_reference_outputs(training_case):
    """原生历史模拟图保留 artifact 与输出引用；传输替身不声称证明科学算法。"""
    from modarchitect.catalog import catalog
    from modarchitect.contracts.research.plans import ResearchPlan
    from modarchitect.runtime.result_lineage import validate_result_lineage
    from modarchitect.study_templates import frozen_inputs, template
    from modarchitect.validation import compile_plan

    row = template("greenhouse-water-balance")
    plan = ResearchPlan.model_validate(row["definition"])
    selected = {"%s@%s" % (node.component.code, node.component.revision): {
        "image": "sha256:" + "d" * 64,
        "outputs": [port.code for port in catalog()[node.component.code, node.component.revision].definition.outputs],
    } for node in plan.composition.nodes}

    class NativeProtocolRunner:
        """历史模块不在本环境执行，只交付原生声明输出验证编排协议。"""

        def call(self, component, profile, parameters, artifacts):
            """把准确调用及输入摘要写成有区别的输出，避免图边退化成同值。"""
            return {port: Artifact.encode({"component": component, "inputs": {key: value.digest for key, value in artifacts.items()}})
                    for port in profile["outputs"]}

    payload = {"kind": "simulate", "plan": row["definition"], "profiles": selected,
               "order": compile_plan(plan)["order"], "artifact_inputs": frozen_inputs(row)}
    result = execute(payload, NativeProtocolRunner())
    assert result["pipeline"] is None
    validate_result_lineage(payload, result)
    changed = deepcopy(result)
    changed["receipts"][0]["inputs"][next(iter(changed["receipts"][0]["inputs"]))] = "e" * 64
    with pytest.raises(ValueError, match="receipts"):
        validate_result_lineage(payload, changed)
    output = plan.composition.outputs[0]
    receipt = next(item for item in result["receipts"] if item["node"] == output.source.node)
    payload["expected_outputs"] = {output.code: receipt["outputs"][output.source.port]}
    validate_result_lineage(payload, result)
    payload["expected_outputs"][output.code] = "e" * 64
    with pytest.raises(ValueError, match="outputs"):
        validate_result_lineage(payload, result)


@pytest.mark.parametrize("operation", ["simulate", "calibrate"])
def test_non_training_operation_can_keep_declared_stateless_preparation(training_case, operation):
    """准确日期步骤支持非训练操作，其合法成果不被强求训练状态或授予新资格。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    sample = json.loads((ROOT / "modarchitect/web/designer/calendar-study.json").read_text(encoding="utf-8"))
    prepared = prepare_observations(sample["definition"], "train", ObservationTable.model_validate(sample["observations"]),
                                    "synthetic", "lineage-test", execution_profiles)
    payload = prepared.payload
    graph = payload["plan"]["composition"]
    graph["nodes"] = [node for node in graph["nodes"] if node["component"]["code"] == "research_calendar_axis"]
    node = graph["nodes"][0]
    graph["outputs"] = [{"code": "dated_table", "source": {"node": node["code"], "port": "table"}}]
    payload.update(kind=operation, order=[node["code"]], profiles=execution_profiles(payload["plan"]))
    payload.pop("execution_contracts")
    result = execute(payload, ScientificRunner())
    assert result["pipeline"] is None and result["operation"] == operation
    validate_result_lineage(payload, result)
    result["operation"] = "train"
    with pytest.raises(ValueError, match="operation"):
        validate_result_lineage(payload, result)


@pytest.mark.parametrize("field,value", [("pipeline", None), ("pipeline", []), ("receipts", None),
                                         ("receipts", [{}]), ("outputs", []), ("metrics", {}),
                                         ("input_sources", None)])
def test_malformed_worker_result_is_a_validation_error(training_case, field, value):
    """外部回传缺失必要关系只能产生业务验证错误，不能写成功或抛结构异常。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    payload, original, _ = training_case
    result = deepcopy(original)
    result[field] = value
    with pytest.raises(ValueError, match="Worker result lineage"):
        validate_result_lineage(payload, result)


@pytest.mark.parametrize("field", ["inputs", "outputs", "image", "component", "node"])
def test_independent_receipt_identity_tampering_is_rejected(training_case, field):
    """JSON 回传无 Python 共享引用，独立篡改回执身份也须逐字段拒绝。"""
    from modarchitect.runtime.result_lineage import validate_result_lineage

    payload, original, _ = training_case
    changed = json.loads(json.dumps(original))
    receipt = changed["receipts"][0]
    if field in {"inputs", "outputs"}:
        receipt[field][next(iter(receipt[field]))] = "invalid-digest"
    elif field == "component":
        receipt[field]["revision"] += 1
    else:
        receipt[field] = "different"
    assert changed["pipeline"] == original["pipeline"]
    with pytest.raises(ValueError, match="receipts"):
        validate_result_lineage(payload, changed)
