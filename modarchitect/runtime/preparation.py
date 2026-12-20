# -*- coding: utf-8 -*-
# @Time    : 2026/11/12 18:38
# @Author  : Codex
# @File    : preparation.py
"""执行预检与实际启动共用准备规则；校验失败不创建版本、运行或调度任务。"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from pydantic import ValidationError

from ..contracts.research.input_bindings import ResearchInputBindingError
from ..contracts.research.evaluation import DEFAULT_TRAINING_PERCENT
from ..contracts.research.plans import TRAINING_CUTOFF, ResearchPlan
from ..execution_contracts import compile_execution, external_input_codes, execution_capability
from ..study_templates import frozen_inputs, matches_template, template, validate_native_inputs, validate_template_parameters
from ..contracts.violations import ContractViolation
from ..contracts.research.execution import PURPOSE_OPERATIONS
from ..system_inputs import seal_input_sources
from ..validation import compile_plan
from .contracts import ObservationTable
from .growth_projection import model_projection, validate_projection
from ..catalog import catalog
from ..sample_datasets import validate_sampling_pairing
from ..sampling_requirements import require_sampling_readiness


def validate_sampling_units(definition: dict, table: dict) -> None:
    """采用真实目标尺度或清洗规则显式聚合粒度核对整条计算链，旧组件不能隐式忽略样本身份。"""
    kinds = {row["sample"]["kind"] if row.get("sample") else "field_season" for row in table["rows"]}
    cleaning = definition.get("cleaning_spec") or {}
    if cleaning.get("row_grain") in {"plot_day", "field_season"}:
        expected = "field_season"
    else:
        expected = validate_sampling_pairing(definition)
    if len(kinds) != 1 or expected not in kinds:
        raise ValueError("Observation sampling scale differs from the declared target sampling scale")
    if expected != "field_season":
        targets = set(definition["evaluation"]["target_codes"])
        target_kinds = {row["unit_kind"] for row in definition["collection_requirements"] if row["variable_code"] in targets}
        if target_kinds == {"point", "quadrat"} and any(
                row["sample"]["sample_ref"] != row["sample"]["point_ref"] for row in table["rows"]):
            raise ValueError("Mixed point and quadrat targets require the same sampling unit, not a subsample")
    for node in definition["composition"]["nodes"]:
        reference = node["component"]
        entry = catalog()[reference["code"], reference["revision"]]
        if any(port.data_type.semantic == "research_observation_table" for port in entry.definition.inputs):
            capability = execution_capability(reference)
            if capability is None or not kinds <= set(capability.sampling_units):
                raise ValueError("Component %s@%s does not support the actual sampling scale" % (
                    reference["code"], reference["revision"],
                ))


RULES = {
    "plan_contract": ("方案结构", "补齐方案字段，确保变量、输入与输出引用一致。"),
    "template_identity": ("指定资料资格", "采用准确版本的研究方案；不能用上传数据替代指定资料。"),
    "template_edit": ("指定资料编辑范围", "仅修改本方案声明的参数；改变输入结构时另建采用相应来源的研究。"),
    "plan_dependencies": ("输入输出与连接", "核对必需输入、参数、因素、目标、科学单位以及组件连接。"),
    "operation": ("研究操作", "使用当前方案及全部组件共同支持的研究操作。"),
    "execution_artifact": ("计算制品", "检查准确组件版本及已登记的运行环境是否可用。"),
    "input_data": ("本次数据", "提供非空观测，保持完整对象、日期、数值和数据列一致。"),
    "input_source": ("输入来源资格", "从系统目录采用准确指标、单位和来源；合成演示不能当作真实地块研究。"),
    "input_bindings": ("节点变量与数据", "新增或删除变量后同步调整数据列和模型参数；训练目标必须有实测。"),
    "sampling_requirements": ("实际采样规格", "补足每真实单元的观测次数及有依据的独立试验单元，不能重复计算共享事实。"),
}
PURPOSES = {PURPOSE_OPERATIONS[purpose]: purpose for purpose in ("train", "explore", "simulate", "fit")}


class ExecutionRejected(ValueError):
    """保留旧错误正文，并给新调用方提供稳定规则与定位信息。"""

    def __init__(self, rule: str, error: ValueError | str, path: list | None = None):
        """不保存原始输入或凭据，只保留可公开的失败说明。"""
        super().__init__("Research contract validation failed" if isinstance(error, ValidationError) else str(error))
        location = path or []
        if isinstance(error, ResearchInputBindingError):
            location = error.path
        self.issues = [{"rule": rule, "path": location, "message": str(error)}]
        if isinstance(error, ContractViolation):
            self.issues = [{"rule": rule, "code": error.rule, "path": error.path,
                            "message": str(error), "node": error.node, "port": error.port}]
        if isinstance(error, ValidationError):
            self.issues = [{"rule": rule, "path": list(item["loc"]), "message": item["msg"]}
                           for item in error.errors(include_input=False, include_context=False, include_url=False)]


@dataclass(frozen=True)
class PreparedRun:
    """只有完成全部准备校验的输入才能交给启动流程封存入队。"""

    payload: dict


def _check(rule: str, action: Callable, path: list | None = None):
    """为已有权威校验补充规则身份，不在这里重写组件或来源判断。"""
    try:
        return action()
    except ExecutionRejected:
        raise
    except ValueError as exc:
        raise ExecutionRejected(rule, exc, path) from exc
    except OSError as exc:
        raise ExecutionRejected(rule, "Required research input or execution resource is unavailable", path) from exc


def _base(definition: dict, operation: str, select_profiles: Callable,
          *, strict_purpose: bool = True) -> tuple[ResearchPlan, dict]:
    """共用结构、连接、操作和准确制品检查。"""
    plan = _check("plan_contract", lambda: ResearchPlan.model_validate(definition))
    compiled = _check("plan_dependencies", lambda: compile_plan(plan, adopted=True))
    if strict_purpose and plan.purpose != PURPOSES[operation]:
        raise ExecutionRejected("operation", "Research purpose differs from the requested operation", ["purpose"])
    registered = _check("execution_artifact", lambda: select_profiles(definition))
    execution = _check("operation", lambda: compile_execution(plan.composition, operation, registered))
    return plan, {"kind": operation, "plan": definition, "order": compiled["order"],
                  "profiles": registered, "execution_contracts": execution,
                  "variable_usages": compiled.get("variable_usages", [])}


def prepare_observations(definition: dict, operation: str,
                         observations: ObservationTable | None, data_kind: str,
                         subject: str, select_profiles: Callable,
                         *, strict_purpose: bool = True,
                         source_snapshots: list[dict] = (), alignment_evidence: dict | None = None,
                         scientific_contexts: tuple | list = (), field_units=(), sampling_observations=(),
                         exploration: dict | None = None) -> PreparedRun:
    """准备普通观测执行，真实来源、变量绑定和标签资格使用现有权威规则。"""
    if data_kind in {"scenario", "external_observed", "asset_pool_observed"}:
        raise ExecutionRejected("input_source", "Model application inputs are for prediction only")
    policy = definition.get("observation_alignment") or {}
    if policy.get("past_inputs") and (alignment_evidence is None or alignment_evidence.get("policy") != policy):
        raise ExecutionRejected("input_bindings", "跨日输入必须从本研究已验收任务构表并封存配对证据，不能用上传表替代。", ["observations"])
    if any(recipe.get("kind") == "artifact" for recipe in definition.get("input_recipes", {}).values() if isinstance(recipe, dict)):
        raise ExecutionRejected("template_identity", "Approved artifact inputs require template execution", ["input_recipes"])
    plan, payload = _base(definition, operation, select_profiles, strict_purpose=strict_purpose)
    if observations is None:
        raise ExecutionRejected("input_data", "Research observations are required", ["observations"])
    table = observations.sealed()
    _check("input_bindings", lambda: validate_sampling_units(definition, table), ["observations"])
    sources = _check("input_source", lambda: seal_input_sources(definition, table, data_kind, subject, source_snapshots=source_snapshots), ["observations"])

    def check_columns() -> None:
        """同一份表同时服务因素和标签时，按准确节点用途核验本次数据。"""
        columns = {column["code"]: column for column in table["columns"]}
        variables = {variable.code: variable for variable in plan.variables}
        observed_codes = {use["variable_code"] for use in payload["variable_usages"] if use["observed_required"]}
        needed_codes = external_input_codes(plan, operation)
        for recipe in plan.input_recipes.values():
            if recipe.kind != "observations":
                continue
            for code in recipe.variable_codes:
                if code not in needed_codes:
                    continue
                if code not in columns or columns[code]["unit"] != variables[code].unit:
                    raise ValueError("Observation variable or scientific unit differs: %s" % code)
                observed_required = code in observed_codes if plan.schema_version == "1.5" else variables[code].role in {"target", "validation"}
                if observed_required and columns[code]["value_kind"] != "observed":
                    raise ValueError("Training labels require observed measurements")
                for row in table["rows"]:
                    value = row["values"][code]
                    if value is None:
                        if observed_required:
                            raise ValueError("Training target %s cannot be missing" % code)
                        continue
                    variables[code].validate_value(value)

    _check("input_bindings", check_columns, ["observations"])
    if operation in {"train", "calibrate"}:
        payload["sampling_requirements"] = _check("sampling_requirements", lambda: require_sampling_readiness(
            definition, table, scientific_contexts=scientific_contexts, alignment_evidence=alignment_evidence,
            source_snapshots=source_snapshots, field_units=field_units, sampling_observations=sampling_observations), ["observations"])
    if any(TRAINING_CUTOFF in recipe.runtime_fields.values() for recipe in plan.input_recipes.values()):
        if plan.evaluation.split_unit == "field_season":
            cutoff, holdout_objects = _check("input_data", lambda: _field_season_holdout(plan, table), ["observations"])
            payload["training_cutoff"] = cutoff
            payload["holdout_objects"] = holdout_objects
        else:
            cutoff = _check("input_data", lambda: _training_cutoff(plan, table), ["observations"])
            payload["training_cutoff"] = cutoff
    if exploration is not None:
        if operation != "train" or data_kind != "user_supplied":
            raise ExecutionRejected("operation", "探索性训练只能采用已验收的研究资料。")
        _check("input_bindings", lambda: validate_projection(definition, table, exploration), ["exploration"])
        payload["exploration"] = exploration
    payload.pop("variable_usages")
    payload.update(observations=table, data_kind=data_kind, input_sources=sources)
    return PreparedRun(payload)


def _field_season_holdout(plan: ResearchPlan, table: dict) -> tuple[str, list[dict]]:
    """按独立地块种植季对象确定训练与留出集合，解决整季汇总同日采收无法按日期切分的问题。"""
    objects = sorted({
        (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"])
        for row in table["rows"]
    })
    if len(objects) < 2:
        raise ValueError("Field-season evaluation requires observations from at least two distinct field-seasons")
    explicit = set(plan.evaluation.holdout_unit_refs)
    if explicit:
        holdout = [obj for obj in objects if obj[0] in explicit or f"{obj[0]}:{obj[2]}" in explicit]
        train = [obj for obj in objects if obj not in set(holdout)]
        if not train or not holdout:
            raise ValueError("Configured holdout_unit_refs must leave both training and holdout field-seasons")
    else:
        percent = plan.evaluation.training_percent or DEFAULT_TRAINING_PERCENT
        train_count = min(len(objects) - 1, max(1, len(objects) * percent // 100))
        train, holdout = objects[:train_count], objects[train_count:]
    train_set = set(train)
    train_dates = [
        row["business_date"] for row in table["rows"]
        if (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) in train_set
    ]
    cutoff = max(train_dates)
    holdout_objects = [{"field_ref": f, "crop_code": c, "season_ref": s} for f, c, s in holdout]
    return cutoff, holdout_objects


def _training_cutoff(plan: ResearchPlan, table: dict) -> str:
    """从本次观测业务日确定边界，优先遵循明确的评价窗口。"""
    days = sorted({row["business_date"] for row in table["rows"]})
    if len(days) < 2:
        raise ValueError("Automatic evaluation needs observations on at least two distinct dates")
    gate = plan.evaluation.numeric_gate
    if gate:
        cutoff = (gate.holdout_start - timedelta(days=1)).isoformat()
        window_start, window_end = gate.holdout_start.isoformat(), gate.holdout_end.isoformat()
        if days[0] > cutoff or not any(window_start <= day <= window_end for day in days):
            raise ValueError("The specified evaluation dates need both training and holdout observations")
        return cutoff
    percent = plan.evaluation.training_percent or DEFAULT_TRAINING_PERCENT
    return days[max(1, len(days) * percent // 100) - 1]


def prepare_template(definition: dict, template_id: str, checksum: str,
                     subject: str, select_profiles: Callable) -> PreparedRun:
    """准备指定资料执行；不允许以改参、增删输入或伪造模板标记替换来源。"""
    row = _check("template_identity", lambda: template(template_id, checksum))
    if row["sha256"] != checksum or "bundle_sha256" not in row:
        raise ExecutionRejected("template_identity", "Frozen study template identity differs")
    if not matches_template(row, definition):
        raise ExecutionRejected("template_edit", "Frozen study scientific definition has changed", ["input_recipes"])
    _check("input_bindings", lambda: validate_template_parameters(row, definition))
    inputs = _check("template_identity", lambda: frozen_inputs(row))
    _check("input_bindings", lambda: validate_native_inputs(definition, inputs), ["input_recipes"])
    _, payload = _base(definition, row["operation"], select_profiles)
    sources = {
        "format": "research_frozen_inputs_v1", "subject": subject,
        "template_id": row["id"], "template_sha256": row["sha256"],
        "inputs": [{"port": port, "sha256": digest, "channel": "synthetic_demo" if row["data_kind"] == "synthetic" else "frozen_archive", "variable": {"name": port}}
                   for port, digest in row["bundle_sha256"].items()],
    }
    from ..contracts.identifiers import identity_sha256

    sources["sha256"] = identity_sha256(sources)
    payload.pop("variable_usages")
    payload.update(artifact_inputs=inputs, data_kind=row["data_kind"], input_sources=sources,
                   template_id=row["id"], expected_outputs=row.get("expected_outputs", {}))
    return PreparedRun(payload)


def prepare_prediction(model: dict, observations: ObservationTable, data_kind: str,
                       subject: str, registered: dict, source_snapshots: list[dict],
                       *, external_validation: bool = False) -> PreparedRun:
    """准确模型的纯推理准备供私有、持续和发布入口共用，不读取训练标签。"""
    if "exploration" in model["model_json"]:
        raise ValueError("探索性模型只支持本轮冻结的独立地块评分，不能用于普通预测或发布。")
    if data_kind not in {"scenario", "external_observed"} and (model["model_json"]["plan"].get("observation_alignment") or {}).get("past_inputs"):
        raise ValueError("采用跨日输入的回顾性模型暂不开放独立预测；预测输入须具备同一配对合同及逐值日期证据。")
    return _prediction_inputs(model, observations, data_kind, subject, registered, source_snapshots,
                              external_validation=external_validation)


def prepare_growth_validation(model: dict, content: dict, subject: str, registered: dict,
                              source_snapshots: list[dict]) -> PreparedRun:
    """只接受已核权并重放的原训练快照，以其唯一独立分区和匹配模型进行回顾性评分。"""
    pipeline = model["model_json"]
    scope = content.get("training_scope") or {}
    partition = content.get("independent_test") or {}
    training, test = content.get("exploration"), partition.get("exploration")
    if (not training or not test or content.get("data_kind") != "user_supplied"
            or pipeline.get("exploration") != model_projection(training)
            or pipeline["plan"] != scope.get("definition")
            or scope.get("exploration") != training.get("profile")
            or [m["study_id"] for m in scope.get("members", [])] != [training["study_id"]]
            or [m["study_id"] for m in partition.get("members", [])] != [test["study_id"]]
            or test["study_id"] == training["study_id"]
            or (partition.get("observation_alignment") or {}).get("policy") != pipeline["plan"]["observation_alignment"]):
        raise ValueError("独立地块、探索规则或模型与冻结训练范围不一致。")
    validate_projection(pipeline["plan"], content["observations"], training)
    prepared = _prediction_inputs(model, ObservationTable.model_validate(partition["observations"]),
                                  content["data_kind"], subject, registered, source_snapshots)
    validate_projection(pipeline["plan"], prepared.payload["observations"], test)
    return PreparedRun({**prepared.payload, "exploration": test})


def _prediction_inputs(model: dict, observations: ObservationTable, data_kind: str,
                       subject: str, registered: dict, source_snapshots: list[dict],
                       *, external_validation: bool = False) -> PreparedRun:
    """核验模型制品与原始观测，普通预测和受限评分走同一来源与尺度门槛。"""
    frozen = model["model_json"]["profiles"]
    if any(registered.get(code) != spec for code, spec in frozen.items()):
        raise ValueError("The model execution artifacts are no longer available")
    table = observations.sealed()
    validate_sampling_units(model["model_json"]["plan"], table)
    plan = ResearchPlan.model_validate(model["model_json"]["plan"])
    needed = external_input_codes(plan, "predict")
    columns = {column["code"]: column for column in table["columns"]}
    application = data_kind in {"scenario", "external_observed", "asset_pool_observed"}
    targets = set(plan.evaluation.target_codes) if external_validation else set()
    required = needed | targets
    if external_validation and (data_kind not in {"external_observed", "asset_pool_observed"}
                                or not targets or targets & needed):
        raise ValueError("外部实测目标必须与模型输入特征分离。")
    if application and (source_snapshots or set(columns) != required):
        raise ValueError("请按准确模型提供全部输入特征，只有外部验证须同时提供全部实测目标。")
    if any(columns[code]["value_kind"] != "observed" for code in targets):
        raise ValueError("外部验证目标必须为实测值。")
    for variable in plan.variables:
        if variable.code not in required:
            continue
        if variable.code not in columns or columns[variable.code]["unit"] != variable.unit:
            raise ValueError("Prediction variable or scientific unit differs: %s" % variable.code)
        for row in table["rows"]:
            value = row["values"][variable.code]
            if value is None and not application:
                continue
            try:
                variable.validate_value(value)
            except ValueError as exc:
                if not application:
                    raise
                bounds = "，".join(f"{label} {bound}" for label, bound in (
                    ("最小值", variable.minimum), ("最大值", variable.maximum)) if bound is not None)
                raise ValueError(f"指标 {variable.code} 必须是物理范围内的有限数值。{bounds}") from exc
    sources = seal_input_sources(model["model_json"]["plan"], table, data_kind, subject,
                                 allow_legacy=model["model_json"].get("input_sources") is None,
                                 source_snapshots=source_snapshots, prediction=True)
    extra = {}
    if data_kind == "scenario":
        extra.update(prediction_mode="manual_scenario", source_label="情景推演（用户输入）")
    elif data_kind == "asset_pool_observed" and not external_validation:
        extra.update(prediction_mode="asset_pool_auto", source_label="资产池实证")
    if external_validation:
        # 原表作为验证凭据单独封存，推理组件及其输入摘要中均不含实测目标。
        extra["external_reference"] = table
        table = ObservationTable.model_validate({
            "columns": [col for col in table["columns"] if col["code"] in needed],
            "rows": [{**row, "values": {k: v for k, v in row["values"].items() if k in needed}}
                     for row in table["rows"]],
        }).sealed()
    return PreparedRun({"kind": "predict", "pipeline": model["model_json"], "observations": table, **extra,
                        "profiles": frozen, "model_id": str(model["model_id"]),
                        "model_sha256": model["model_sha256"], "data_kind": data_kind,
                        "input_sources": sources})


def rule_catalog() -> dict:
    """公开当前实现的规则范围，能力声明不能代替一次实际执行检查。"""
    return {"version": "1.0", "rules": [{"code": code, "name": name, "guidance": guidance}
                                          for code, (name, guidance) in RULES.items()]}
