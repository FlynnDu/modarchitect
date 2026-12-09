# -*- coding: utf-8 -*-
# @Time    : 2026/11/19 16:53
# @Author  : Codex
# @File    : inspection.py
"""从准确方案和组件合同投影资料、参数、节点用途及规则结果。"""

from pydantic import ValidationError
from sqlalchemy.engine import Engine

from .catalog import catalog, research_request_schema
from .collection_catalog import plan_selection, resolve_collection_items
from .collection_frequency_diagnostics import draft_schedules, frequency_alignment
from .persistence.collection_catalog_store import CollectionCatalogStore, CollectionCatalogUnavailable
from .contracts.identifiers import identity_sha256
from .contracts.research.evaluation import DEFAULT_TRAINING_PERCENT, PREDICTION_METRICS
from .contracts.research.inspection import (
    InspectionEvaluation, InspectionEvaluationMetric, InspectionMaterial, InspectionNode,
    InspectionOutput, InspectionPrediction, ResearchInspection, FlowPresentation, FlowStagePresentation,
    ResearchChecks, RuleCheck, normalize_issue,
)
from .contracts.research.plans import TRAINING_CUTOFF, ResearchPlan
from .contracts.research.execution import PURPOSE_OPERATIONS
from .contracts.research.drafts import import_draft
from .contracts.violations import ContractViolation
from .execution_contracts import execution_capability, external_input_codes, input_usages, validate_operation
from .study_templates import check_study_methods, matches_template, native_input_requirements, template
from .system_inputs import input_readiness
from .research_methods import method_declarations
from .method_presentations import presentation_for
from .validation import _requests, check_definition, compile_graph


def check_adoptable_definition(definition: dict, engine: Engine | None) -> dict:
    """把当前模板的方法采用范围纳入结构及科学合同检查。"""
    check = check_definition(definition)
    if check["valid"]:
        try:
            check_study_methods(definition, engine)
        except ContractViolation as exc:
            return {"valid": False, "issues": [exc.issue()]}
    return check


def draft_frequency_fields(definition: dict, collection: CollectionCatalogStore | None) -> dict:
    """使用当前可解析的准确归组补充预警，资料不全时保留原草稿与校验结果。"""
    if collection is None or not definition.get("collection_plan") or not definition.get("crop_code"):
        return {}
    try:
        selection = plan_selection(definition)
        if selection:
            resolved = resolve_collection_items(collection.read(row.key for row in selection.indicators), selection)
            items = [item for category in resolved.categories for item in category.items]
            return {"frequency_alignment": frequency_alignment(definition, draft_schedules(definition, items))}
    except (KeyError, ValueError, TypeError, AttributeError, CollectionCatalogUnavailable):
        # 诊断需要可信目录；结构错误仍交由原草稿检查返回。
        pass
    return {}


def inspect_configuration(configuration: dict, engine: Engine | None, collection: CollectionCatalogStore | None = None) -> dict:
    """草稿检查的旧回执附加统一投影，保证同一次检查解释相同正文。"""
    definition = import_draft(configuration)["definition"]
    check = check_adoptable_definition(definition, engine)
    return {**check, "inspection": inspect_definition(definition, check).model_dump(mode="json"),
            **draft_frequency_fields(definition, collection)}


def _flow_presentation(definition: dict, plan: ResearchPlan, materials: tuple, nodes: list,
                       outputs: list, evaluation: InspectionEvaluation | None) -> FlowPresentation:
    """沿真实端口声明显示文案，资料细节复用materials，不产生运行状态或图坐标。"""
    stages = []
    inputs = [port for port in plan.composition.inputs if plan.input_recipes[port.code].kind != "configuration"]
    for port in inputs:
        stages.append(FlowStagePresentation(
            code="inputs" if len(inputs) == 1 else "input:" + port.code, kind="input",
            title="研究资料" if len(inputs) == 1 and plan.input_recipes[port.code].kind == "observations" else port.name,
            input_code=port.code,
        ))
    labels = plan.layout.get("node_labels")
    labels = labels if isinstance(labels, dict) else {}
    for node in nodes:
        label = labels.get(node.code)
        stages.append(FlowStagePresentation(code="node:" + node.code, kind="calculation",
            title=label if isinstance(label, str) and label.strip() and len(label) <= 2000 else node.name))
    groups = {}
    names = {output.code: output.definition.name for output in outputs}
    for output in plan.composition.outputs:
        origin = output.source.node or "input:" + output.source.port
        groups.setdefault(origin, []).append(output)
    for origin, ports in groups.items():
        stages.append(FlowStagePresentation(code="products" if len(groups) == 1 else "products:" + origin,
            kind="product", title="研究成果" if len(groups) == 1 else
            names.get(ports[0].code, ports[0].code) if len(ports) == 1 else "步骤成果"))
    if evaluation is not None and plan.evaluation.split_unit == "time":
        stages.extend((
            FlowStagePresentation(code="dataset", kind="partition", title="训练与验证数据",
                                  description="前期数据用于训练，后期数据保留用于检验预测效果。"),
            FlowStagePresentation(code="evaluation", kind="evaluation", title="预测效果检验",
                                  description="将未参与训练的实测值与预测值对比，查看预测误差。"),
        ))
        if len(nodes) == 1:
            observed = {binding.source.port for binding in nodes[0].bindings
                        if binding.port == "observations" and binding.source.node is None}
            for material in materials:
                if material.kind == "observations" and material.code in observed:
                    stages.append(FlowStagePresentation(code="data-entry:" + material.code, kind="data_entry",
                        input_code=material.code, title="数据接入与样本构建",
                        description="按准确来源取数或录入，经字段、单位、范围与质量验收，按实际采样身份和时间合同配对构表。"))
    return FlowPresentation(definition_sha256=identity_sha256(definition), stages=tuple(stages))


def inspect_definition(definition: dict, check: dict | None = None) -> ResearchInspection:
    """只读检查不取数、不授予运行资格；非法草稿仍返回相同响应形状。"""
    check = check if check is not None else check_definition(definition)
    configuration = RuleCheck(
        status="passed" if check["valid"] else "blocked",
        issues=tuple(normalize_issue(issue) for issue in check["issues"]),
    )
    checks = ResearchChecks(configuration=configuration)
    result = ResearchInspection(checks=checks)
    try:
        plan = ResearchPlan.model_validate(definition)
    except ValidationError:
        return result
    operation = PURPOSE_OPERATIONS[plan.purpose]
    registered = catalog()
    # 图引用未成立时不推测端口或使用历史上一次检查结果。
    if any((node.component.code, node.component.revision) not in registered for node in plan.composition.nodes):
        return result
    try:
        compile_graph(plan.composition)
    except ValueError:
        return result
    try:
        validate_operation(plan.composition, operation)
    except ContractViolation as exc:
        compatibility = RuleCheck(status="unsupported" if exc.rule == "execution_capability_missing" else "blocked",
                                  issues=(normalize_issue(exc.issue()),))
    else:
        compatibility = RuleCheck(status="passed")
    checks = ResearchChecks(configuration=configuration, operation=compatibility)
    try:
        requests = _requests(plan, for_execution=False)
        usages = input_usages(plan.composition, requests)
    except ValueError:
        # 配置错误由 configuration 中的准确问题表达，不能伪造已推导用途。
        usages = []
    sources = input_readiness(definition) if check["valid"] else []
    indicators = []
    marker = plan.layout.get("study_template")
    if isinstance(marker, dict):
        try:
            row = template(marker["id"], marker["sha256"])
        except (LookupError, KeyError):
            row = None
        if row is not None and matches_template(row, definition) and "bundle_sha256" in row:
            indicators = native_input_requirements(row)
            for node in plan.composition.nodes:
                selected = next((plan.input_recipes[b.source.port].value for b in node.bindings
                                 if b.port == "request" and b.source.node is None
                                 and plan.input_recipes[b.source.port].kind == "configuration"), None)
                if not isinstance(selected, dict) or not isinstance(selected.get("variables"), list):
                    continue
                series = {b.source.port for b in node.bindings if b.port == "series" and b.source.node is None}
                indicators = [item for item in indicators if item["port"] not in series or item["code"] in selected["variables"]]
    materials = tuple(
        InspectionMaterial(
            code=port.code, name=port.name, data_type=port.data_type,
            kind=plan.input_recipes[port.code].kind,
            variable_codes=plan.input_recipes[port.code].variable_codes,
            sources=tuple(source for source in sources if source["variable_code"] in plan.input_recipes[port.code].variable_codes),
            indicators=tuple(item for item in indicators if item["port"] == port.code),
        )
        for port in plan.composition.inputs
        if plan.input_recipes[port.code].kind != "configuration"
        and not any(binding.port == "request" and binding.source.node is None and binding.source.port == port.code for node in plan.composition.nodes for binding in node.bindings)
    )
    nodes = []
    model_ports = {}
    for node in plan.composition.nodes:
        component = registered[node.component.code, node.component.revision].definition
        method = method_declarations().get((node.component.code, node.component.revision))
        capability = execution_capability(node.component.model_dump(mode="json"))
        if capability and capability.state_output:
            model_ports[node.code] = capability.state_output
        binding = next((binding for binding in node.bindings if binding.port == "request" and binding.source.node is None), None)
        recipe = plan.input_recipes[binding.source.port] if binding else None
        nodes.append(InspectionNode(
            code=node.code, name=component.name, component=node.component,
            method_name=method.name if method else None,
            relationship=method.relationship if method else None,
            settings=method.settings if method else (),
            presentation=presentation_for(node.component),
            operations=capability.operations if capability else (), inputs=component.inputs, bindings=node.bindings,
            request_input=binding.source.port if binding else None,
            parameter_schema=research_request_schema(component),
            parameters=recipe.value if recipe else None,
            runtime_fields=recipe.runtime_fields if recipe else {},
            input_usages=tuple(use for use in usages if use["node"] == node.code),
            outputs=component.outputs,
        ))
    outputs = []
    by_code = {node.code: node for node in nodes}
    for output in plan.composition.outputs:
        node = by_code.get(output.source.node)
        port = next((port for port in node.outputs if port.code == output.source.port), None) if node else None
        if port is not None:
            outputs.append(InspectionOutput(
                code=output.code, source=output.source, definition=port,
                reusable_model=model_ports.get(output.source.node) == port.code,
            ))
    prediction = evaluation = None
    reusable_nodes = {output.source.node for output in outputs if output.reusable_model}
    if operation == "train" and check["valid"] and compatibility.status == "passed" and reusable_nodes:
        automatic = any(TRAINING_CUTOFF in node.runtime_fields.values() for node in nodes)
        policy = plan.evaluation
        gate = policy.numeric_gate
        strategy = "configured_window" if gate else "automatic_dates" if automatic else "saved_policy"
        evaluation = InspectionEvaluation(
            strategy=strategy,
            training_percent=(policy.training_percent or DEFAULT_TRAINING_PERCENT) if strategy == "automatic_dates" else None,
            metrics=tuple(
                InspectionEvaluationMetric(
                    code=code, name=name, selected=policy.metrics is None or code in policy.metrics,
                    required=gate is not None and gate.metric == code,
                )
                for code, (name, _) in PREDICTION_METRICS.items()
            ),
        )
        try:
            inputs = external_input_codes(plan, "predict")
        except (KeyError, ValueError):
            # 可提前保存待补齐的管线；用途未解析时不展示可用的预测资料。
            pass
        else:
            targets = tuple(dict.fromkeys(
                use["variable_code"] for use in usages
                if use["node"] in reusable_nodes and use["role"] == "label"
            ))
            prediction = InspectionPrediction(
                input_codes=tuple(variable.code for variable in plan.variables if variable.code in inputs),
                target_codes=targets or plan.evaluation.target_codes,
            )
    flow = _flow_presentation(definition, plan, materials, nodes, outputs, evaluation) if check["valid"] and compatibility.status == "passed" else None
    return ResearchInspection(operation=operation, materials=materials, nodes=tuple(nodes),
                              outputs=tuple(outputs), prediction=prediction, evaluation=evaluation,
                              flow_presentation=flow, checks=checks)
