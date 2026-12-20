# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 21:27
# @Author  : Codex
# @File    : executor.py
"""按封存拓扑交接实际成果，保存整条模型的训练状态并评价留出结果。"""

from copy import deepcopy
from datetime import date, timedelta
from time import monotonic
from collections.abc import Callable

from .containers import Artifact, ContainerRunner
from .evaluation_ops import (
    _reference_digest as _reference_digest,
    configuration,
    evaluate,
    independent_evaluation,
    observation_input,
    table_key as table_key,
)
from .profiles import profile_key
from .growth_projection import execution_inputs, model_projection
from ..contracts.model_center.components import Composition
from ..execution_contracts import compile_execution


def execute(
    payload: dict, runner: ContainerRunner, heartbeat: Callable[[], None] | None = None
) -> dict:
    """训练时保存状态，预测时依次复用每个已训练节点及原变换。"""
    prediction = payload["kind"] == "predict"
    if not prediction:
        declarations = compile_execution(
            Composition.model_validate(payload["plan"]["composition"]),
            payload["kind"],
            payload["profiles"],
        )
        if payload.get("execution_contracts", declarations) != declarations:
            raise ValueError(
                "Frozen execution declaration differs from the exact component"
            )
    pipeline = (
        deepcopy(payload["pipeline"])
        if prediction
        else {
            "format": "research_pipeline_v1",
            "plan": payload["plan"],
            "order": payload["order"],
            "profiles": dict(payload["profiles"]),
            "states": {},
            "state_ports": {},
            "cutoffs": {},
            "training_data_kind": payload.get("data_kind", "user_supplied"),
        }
    )
    if not prediction and payload.get("training_diagnostics"):
        pipeline["profiles"].pop(profile_key(payload["training_diagnostics"]["component"]))
    if not prediction and payload.get("input_sources") is not None:
        pipeline["input_sources"] = payload["input_sources"]
    plan, table = execution_inputs(payload, pipeline["plan"])
    if not prediction and payload.get("exploration") is not None:
        pipeline["exploration"] = model_projection(payload["exploration"])
        pipeline["input_columns"] = table["columns"]
        pipeline["last_input"] = max(table["rows"], key=lambda row: row["business_date"])
    elif not prediction and table is not None:
        last = deepcopy(max(table["rows"], key=lambda row: row["business_date"]))
        last["business_date"] = (
            date.fromisoformat(last["business_date"]) + timedelta(days=1)
        ).isoformat()
        for column in table["columns"]:
            if column["unit"] == "day" and last["values"].get(column["code"]) is not None:
                last["values"][column["code"]] += 1
        pipeline["input_columns"] = table["columns"]
        pipeline["last_input"] = last
    nodes = {node["code"]: node for node in plan["composition"]["nodes"]}
    products, receipts = {}, []
    diagnostics = {}
    deadline = monotonic() + 240
    for code in pipeline["order"]:
        if monotonic() >= deadline:
            raise ValueError("Research run exceeded its total execution budget")
        if heartbeat is not None:
            heartbeat()
        node = nodes[code]
        component = node["component"]
        key = profile_key(component)
        profile = pipeline["profiles"][key]
        inputs, parameters = {}, {}
        for binding in node["bindings"]:
            source, port = binding["source"], binding["port"]
            if source.get("node") is not None:
                inputs[port] = products[source["node"]][source["port"]]
                continue
            recipe = plan["input_recipes"][source["port"]]
            if recipe["kind"] == "configuration":
                if not (prediction and profile.get("inference")):
                    parameters = configuration(recipe, plan, table, payload.get("execution_context"),
                                               payload.get("training_cutoff"), payload.get("holdout_objects"))
            elif recipe["kind"] == "artifact":
                inputs[port] = Artifact.encode(payload["artifact_inputs"][source["port"]])
            else:
                inputs[port] = observation_input(table, recipe["variable_codes"])
        if not prediction:
            boundaries = [
                pipeline["cutoffs"].get(binding["source"].get("node"))
                for binding in node["bindings"]
            ]
            boundaries.extend(
                parameters.get(field) for field in ("training_end", "fit_through")
            )
            pipeline["cutoffs"][code] = max(
                (value for value in boundaries if value), default=None
            )
        if prediction and profile.get("inference"):
            inference = profile["inference"]
            infer_code, infer_revision = inference.rsplit("@", 1)
            component = {"code": infer_code, "revision": int(infer_revision)}
            profile = pipeline["profiles"][inference]
            inputs[profile.get("model_input", "model")] = Artifact.encode(
                pipeline["states"][code]
            )
            parameters = {}
        result = runner.call(component, profile, parameters, inputs)
        state_port = pipeline["profiles"][key].get("state_output")
        if not prediction and state_port:
            pipeline["states"][code] = result[state_port].value
            pipeline["state_ports"][code] = state_port
        if prediction and code in pipeline["states"]:
            result[pipeline["state_ports"][code]] = Artifact.encode(
                pipeline["states"][code]
            )
        if payload.get("training_diagnostics") and payload["kind"] == "train" and profile.get("state_output"):
            from .training_diagnostics import diagnose_node

            table_outputs = {name: artifact.value for name, artifact in result.items() if name != profile["state_output"]}
            evidence, diagnostic_receipt = diagnose_node(payload, runner, node["component"], inputs,
                                                          result[profile["state_output"]], table_outputs,
                                                          pipeline["cutoffs"][code], plan["evaluation"].get("metrics"))
            diagnostics[code] = {**evidence, "receipt": diagnostic_receipt}
        products[code] = result
        receipts.append(
            {
                "node": code,
                "component": component,
                "image": profile["image"],
                "inputs": {port: item.digest for port, item in inputs.items()},
                "outputs": {port: item.digest for port, item in result.items()},
            }
        )
    outputs = {
        output["code"]: products[output["source"]["node"]][
            output["source"]["port"]
        ].value
        for output in plan["composition"]["outputs"]
    }
    for output in plan["composition"]["outputs"]:
        expected = payload.get("expected_outputs", {}).get(output["code"])
        if expected and products[output["source"]["node"]][output["source"]["port"]].digest != expected:
            raise ValueError("Frozen case output differs from its approved reference")
    if payload["kind"] == "train" and not pipeline["states"]:
        raise ValueError("Research graph did not produce a reusable training model")
    validation_key = "external_validation" if "external_validation" in payload else "independent_validation"
    independent = independent_evaluation(outputs, payload.get("external_reference", table),
                                         payload[validation_key]) if payload.get(validation_key) else None
    return {
        **{key: payload[key] for key in ("prediction_mode", "source_label", "asset_lineage") if key in payload},
        **({validation_key: independent} if independent else {}),
        **({"training_diagnostics": diagnostics} if diagnostics else {}),
        "outputs": outputs,
        "metrics": independent["metric_details"] if independent else evaluate(
            outputs,
            table,
            {
                output["code"]: pipeline["cutoffs"].get(output["source"]["node"])
                for output in plan["composition"]["outputs"]
            },
            plan["evaluation"].get("metrics"),
            holdout_end=(plan["evaluation"].get("numeric_gate") or {}).get("holdout_end") if not prediction else None,
            holdout_objects=payload.get("holdout_objects") if not prediction else None,
        ) if table is not None else [],
        "receipts": receipts,
        "pipeline": pipeline if prediction or pipeline["states"] else None,
        "operation": payload["kind"],
        "data_kind": payload.get("data_kind", "user_supplied"),
        "input_sources": payload.get("input_sources"),
        "template_id": payload.get("template_id"),
    }
