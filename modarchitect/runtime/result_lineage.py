# -*- coding: utf-8 -*-
# @Time    : 2026/12/2 00:39
# @Author  : Codex
# @File    : result_lineage.py
"""在成功落库和新模型登记前核对成果与准确封存输入的关系。"""

from copy import deepcopy
from datetime import date, timedelta
import re

from ..contracts.identifiers import identity_sha256
from .containers import Artifact
from .growth_projection import execution_inputs, model_projection, validate_growth_state


def _require(condition: bool, field: str) -> None:
    """用稳定的字段路径报告串单或缺失，不在错误中泄露研究内容。"""
    if not condition:
        raise ValueError("Worker result lineage differs at %s" % field)


def _equal(actual, expected, field: str) -> None:
    """比较完整 JSON 身份，避免布尔值与整数的宽松相等。"""
    _require(identity_sha256(actual) == identity_sha256(expected), field)


def _digests(value, ports: set[str], field: str) -> None:
    """核对端口和原文件摘要形状，不把 JSON 内容摘要当作原字节摘要。"""
    _require(isinstance(value, dict) and set(value) == ports, field)
    _require(all(isinstance(item, str) and re.fullmatch(r"[a-f0-9]{64}", item) for item in value.values()), field)


def _key(component: dict) -> str:
    """使用封存代码和准确修订定位制品，不读取当前注册表。"""
    return "%s@%s" % (component["code"], component["revision"])


def _pipeline_identity(payload: dict, result: dict, plan: dict, profiles: dict, order: list,
                       cutoffs: dict, state_ports: dict) -> None:
    """核对模型的固定结构、状态节点及可复算的训练时间和样本信息。"""
    pipeline = result["pipeline"]
    if payload["kind"] == "predict":
        _equal(pipeline, payload["pipeline"], "pipeline")
        return
    if not state_ports:
        _require(payload["kind"] != "train", "pipeline.states")
        _require(pipeline is None, "pipeline")
        return
    _require(isinstance(pipeline, dict), "pipeline")
    expected = {"format": "research_pipeline_v1", "plan": plan, "order": order,
                "profiles": profiles, "state_ports": state_ports, "cutoffs": cutoffs,
                "training_data_kind": payload.get("data_kind", "user_supplied")}
    if payload.get("input_sources") is not None:
        expected["input_sources"] = payload["input_sources"]
    table = payload.get("observations")
    if payload.get("exploration") is not None:
        expected["exploration"] = model_projection(payload["exploration"])
        expected["input_columns"] = table["columns"]
        expected["last_input"] = max(table["rows"], key=lambda row: row["business_date"])
    elif table is not None:
        last = deepcopy(max(table["rows"], key=lambda row: row["business_date"]))
        last["business_date"] = (date.fromisoformat(last["business_date"]) + timedelta(days=1)).isoformat()
        for column in table["columns"]:
            if column["unit"] == "day":
                last["values"][column["code"]] += 1
        expected.update(input_columns=table["columns"], last_input=last)
    _require(set(pipeline) == set(expected) | {"states"}, "pipeline.fields")
    for field, value in expected.items():
        _equal(pipeline[field], value, "pipeline." + field)
    states = pipeline["states"]
    _require(isinstance(states, dict) and set(states) == set(state_ports), "pipeline.states")
    _require(all(isinstance(value, dict) for value in states.values()), "pipeline.states")


def _receipts(payload: dict, result: dict, plan: dict, profiles: dict, order: list) -> tuple[dict, dict]:
    """沿冻结拓扑核对准确调用及每一条可重建输入或上游传递的摘要。"""
    from .evaluation_ops import configuration, observation_input

    prediction = payload["kind"] == "predict"
    receipts = result["receipts"]
    _require(isinstance(receipts, list) and len(receipts) == len(order), "receipts")
    nodes = {node["code"]: node for node in plan["composition"]["nodes"]}
    _require(len(order) == len(nodes) and set(order) == set(nodes), "input.order")
    seen, cutoffs = {}, {}
    for code, receipt in zip(order, receipts, strict=True):
        prefix = "receipts." + code
        _require(isinstance(receipt, dict), prefix)
        _require({"node", "component", "image", "inputs", "outputs"} <= set(receipt), prefix)
        node = nodes[code]
        component = node["component"]
        profile = profiles[_key(component)]
        inputs, parameters = {}, {}
        for binding in node["bindings"]:
            source, port = binding["source"], binding["port"]
            if source.get("node") is not None:
                _require(source["node"] in seen, "input.order")
                inputs[port] = seen[source["node"]]["outputs"][source["port"]]
                continue
            recipe = plan["input_recipes"][source["port"]]
            if recipe["kind"] == "configuration":
                if not (prediction and profile.get("inference")):
                    parameters = configuration(recipe, plan, payload.get("observations"),
                                               payload.get("execution_context"), payload.get("training_cutoff"))
            elif recipe["kind"] == "artifact":
                inputs[port] = Artifact.encode(payload["artifact_inputs"][source["port"]]).digest
            else:
                inputs[port] = observation_input(payload["observations"], recipe["variable_codes"]).digest
        if not prediction:
            boundaries = [cutoffs.get(binding["source"].get("node")) for binding in node["bindings"]]
            boundaries.extend(parameters.get(field) for field in ("training_end", "fit_through"))
            cutoffs[code] = max((value for value in boundaries if value), default=None)
        if prediction and profile.get("inference"):
            inference = profile["inference"]
            infer_code, revision = inference.rsplit("@", 1)
            component = {"code": infer_code, "revision": int(revision)}
            profile = profiles[inference]
            inputs[profile.get("model_input", "model")] = Artifact.encode(payload["pipeline"]["states"][code]).digest
        _equal(receipt["node"], code, prefix + ".node")
        _equal(receipt["component"], component, prefix + ".component")
        _equal(receipt["image"], profile["image"], prefix + ".image")
        _equal(receipt["inputs"], inputs, prefix + ".inputs")
        ports = set(profile["outputs"])
        if prediction and code in payload["pipeline"]["states"]:
            ports.add(payload["pipeline"]["state_ports"][code])
        _digests(receipt["outputs"], ports, prefix + ".outputs")
        if prediction and code in payload["pipeline"]["states"]:
            # 推理返回的原状态由 executor 重新编码，只有此端口可从 JSON 准确复算原字节。
            state_port = payload["pipeline"]["state_ports"][code]
            _equal(receipt["outputs"][state_port], Artifact.encode(payload["pipeline"]["states"][code]).digest,
                   prefix + ".outputs." + state_port)
        seen[code] = receipt
    _require(isinstance(result["outputs"], dict), "outputs")
    _require(set(result["outputs"]) == {output["code"] for output in plan["composition"]["outputs"]}, "outputs")
    _require(all(isinstance(value, dict) for value in result["outputs"].values()), "outputs")
    for output in plan["composition"]["outputs"]:
        source = output["source"]
        actual = seen[source["node"]]["outputs"][source["port"]]
        expected = payload.get("expected_outputs", {}).get(output["code"])
        if expected:
            _equal(actual, expected, "outputs." + output["code"])
    return cutoffs, seen


def _diagnostics(payload: dict, result: dict, state_ports: dict, cutoffs: dict, receipts: dict) -> None:
    """绑定独立拟合诊断的准确合同、训练节点和证据摘要，不重新拟合算法。"""
    declaration = payload.get("training_diagnostics") if payload["kind"] == "train" else None
    diagnostics = result.get("training_diagnostics", {})
    expected_nodes = set(state_ports) if declaration else set()
    _require(isinstance(diagnostics, dict) and set(diagnostics) == expected_nodes, "training_diagnostics")
    if not declaration:
        return
    profile = payload["profiles"][_key(declaration["component"])]
    for code, evidence in diagnostics.items():
        prefix = "training_diagnostics." + code
        _require(isinstance(evidence, dict) and isinstance(evidence.get("receipt"), dict), prefix)
        receipt = evidence["receipt"]
        _require({"component", "contract_sha256", "image", "inputs", "outputs", "evidence_sha256"} <= set(receipt), prefix + ".receipt")
        for field in ("component", "contract_sha256"):
            _equal(receipt[field], declaration[field], prefix + ".receipt." + field)
        _equal(receipt["image"], profile["image"], prefix + ".receipt.image")
        inputs = {"observations": receipts[code]["inputs"]["observations"],
                  "model": receipts[code]["outputs"][state_ports[code]]}
        _equal(receipt["inputs"], inputs, prefix + ".receipt.inputs")
        _digests(receipt["outputs"], {"fitted_values"}, prefix + ".receipt.outputs")
        _equal(evidence.get("training_cutoff"), cutoffs[code], prefix + ".training_cutoff")
        _equal(receipt["evidence_sha256"], identity_sha256({key: value for key, value in evidence.items() if key != "receipt"}),
               prefix + ".receipt.evidence_sha256")


def validate_result_lineage(payload: dict, result: dict) -> None:
    """拒绝错方案、错版本、错来源或不一致状态回执；异常为有界 ValueError。

    只核对准确封存协议及可重建关系，不查询最新资格，不修改历史 JSON，
    不将解析后 JSON 的摘要冒充容器原始输出文件摘要，也不重新计算科学算法。
    """
    _require(isinstance(payload, dict) and isinstance(result, dict), "result")
    _require({"operation", "data_kind", "input_sources", "template_id", "pipeline", "outputs", "receipts", "metrics"} <= set(result), "result.fields")
    try:
        operation = payload["kind"]
        _require(operation in {"train", "predict", "analyze", "simulate", "calibrate"}, "operation")
        for field, expected in (("operation", operation), ("data_kind", payload.get("data_kind", "user_supplied")),
                                ("input_sources", payload.get("input_sources")), ("template_id", payload.get("template_id"))):
            _equal(result[field], expected, field)
        _require(isinstance(result["metrics"], list), "metrics")
        for field in ("prediction_mode", "source_label", "asset_lineage"):
            if field in payload:
                _equal(result.get(field), payload[field], field)
        frozen = payload["pipeline"] if operation == "predict" else payload
        plan, order, profiles = frozen["plan"], frozen["order"], dict(frozen["profiles"])
        if operation != "predict" and payload.get("training_diagnostics"):
            profiles.pop(_key(payload["training_diagnostics"]["component"]))
        state_ports = {node["code"]: profiles[_key(node["component"])]["state_output"]
                       for node in plan["composition"]["nodes"] if profiles[_key(node["component"])].get("state_output")}
        # 先报告完整方案偏离，避免同一篡改沿共享引用表现成不直观的回执错误。
        if isinstance(result["pipeline"], dict) and operation != "predict":
            _equal(result["pipeline"].get("plan"), plan, "pipeline.plan")
        component_plan, table = execution_inputs(payload, plan)
        if payload.get("exploration") is not None:
            payload = {**payload, "observations": table}
        cutoffs, receipts = _receipts(payload, result, component_plan, profiles, order)
        _pipeline_identity(payload, result, plan, profiles, order, cutoffs, state_ports)
        if operation == "train" and payload.get("exploration") is not None:
            validate_growth_state(result, table, payload["training_cutoff"])
        _diagnostics(payload, result, state_ports, cutoffs, receipts)
        if payload.get("independent_validation") or payload.get("external_validation"):
            from .evaluation_ops import independent_evaluation

            key = "external_validation" if "external_validation" in payload else "independent_validation"
            _require(operation == "predict", key + ".operation")
            report = independent_evaluation(result["outputs"], payload.get("external_reference", payload["observations"]),
                                            payload[key])
            _equal(result.get(key), report, key)
            if key == "external_validation":
                _equal(result["metrics"], report["metric_details"], "metrics")
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError("Worker result lineage has an invalid frozen or result structure") from exc
