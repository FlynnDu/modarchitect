# -*- coding: utf-8 -*-
# @Time    : 2026/11/12 15:55
# @Author  : Codex
# @File    : study_templates.py
"""提供有来源的现成方案，核验原生案例输入而不公开受限业务档案。"""

from copy import deepcopy
from functools import lru_cache
from importlib.resources import files
import json
import os
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy.engine import Engine

from .catalog import catalog, research_request_schema
from .collection_catalog import crop_types
from .contracts.identifiers import identity_sha256
from .contracts.platform_codes import Space, directory_key, platform_code
from .contracts.research.plans import ResearchPlan
from .contracts.research.input_bindings import ResearchInputBindingError
from .contracts.violations import ContractViolation
from .execution_contracts import execution_capability
from .persistence.study_template_method_store import bundled_template_methods, study_template_method_scope
from .persistence.study_template_crop_store import study_template_crop_scopes
from .research_methods import method_declarations
from .validation import compile_plan, _requests
from .system_inputs import input_readiness, validate_input_bindings
from .study_inputs import native_input_requirements

CURRENT_CATALOGS = ("study-templates-v1.json", "study-templates-growth-v1.json",
                    "study-templates-tomato-v1.json", "study-templates-potato-tomato-v1.json")
ARCHIVED_CATALOGS = tuple("study-templates-archive-v%s.json" % version for version in (8, 7, 6, 5, 4, 3, 2, 1))


def featured_template_key(definition: dict) -> tuple[str, str] | None:
    """只承认安装包中具有准确采用身份的精选模板。"""
    layout = definition.get("layout")
    marker = layout.get("study_template") if isinstance(layout, dict) else None
    if not isinstance(marker, dict):
        return None
    key = marker.get("id"), marker.get("sha256")
    return key if all(isinstance(part, str) for part in key) and key in _featured_template_keys() else None


def featured_template_methods(key: tuple[str, str], engine: Engine | None) -> tuple[tuple[str, int], ...] | None:
    """精选模板采用数据库范围；准确历史模板继续按原合同解释。"""
    if key in _featured_template_keys():
        return study_template_method_scope(key, engine)
    template(*key)
    return None


def check_template_adoption(definition: dict, retained: dict | None = None) -> None:
    """新方案不得引用已退出采用的模板，已有方案可继续保留原引用。"""
    key = featured_template_key(definition)
    if key is not None and key not in _adoptable_template_keys() and (retained is None or featured_template_key(retained) != key):
        raise ContractViolation("The study template is no longer available for new research",
                                ["layout", "study_template"], "study_template_withdrawn")


def _study_methods(definition: dict) -> dict[tuple[str, int], tuple[int, str | None]]:
    """识别目录方法及可复用训练节点，与资料处理节点区分。"""
    composition = definition.get("composition")
    nodes = composition.get("nodes", ()) if isinstance(composition, dict) else ()
    methods = {}
    for index, node in enumerate(nodes or ()):
        candidate = node.get("component") if isinstance(node, dict) else None
        if not isinstance(candidate, dict):
            continue
        code, revision = candidate.get("code"), candidate.get("revision")
        if not isinstance(code, str) or type(revision) is not int or (code, revision) not in catalog():
            continue
        capability = execution_capability(candidate)
        if (code, revision) in method_declarations() or (capability and "train" in capability.operations and capability.state_output):
            methods[code, revision] = index, node.get("code")
    return methods


def check_study_methods(definition: dict, engine: Engine | None, retained: dict | None = None) -> None:
    """核对新采用的方法，并防止已有模板草稿通过移除引用绕过范围。"""
    key = featured_template_key(definition)
    previous = featured_template_key(retained) if retained is not None else None
    if previous is not None and key != previous:
        raise ContractViolation("The study template reference cannot change on an existing plan",
                                ["layout", "study_template"], "study_template_identity_changed")
    if key is None:
        return
    methods = _study_methods(definition)
    previous_methods = _study_methods(retained) if retained is not None and previous == key else {}
    choices = set(study_template_method_scope(key, engine))
    for (code, revision), (index, node) in methods.items():
        if (code, revision) not in choices and (code, revision) not in previous_methods:
            raise ContractViolation("The study template does not allow method %s@%s" % (code, revision),
                                    ["composition", "nodes", index, "component"], "study_template_method_not_allowed", node=node)


def check_study_crop(definition: dict, engine: Engine | None = None) -> None:
    """核验所选作物是否属于模板准确版本或自定义方案的目录范围。"""
    layout = definition.get("layout", {})
    key = featured_template_key(definition)
    if key is None and layout.get("crop_required") is not True:
        return
    crop = definition.get("crop_code")
    if not crop:
        raise ValueError("Select a crop before saving the study")
    if crop not in {row["crop_code"] for row in crop_types()["items"]}:
        raise ValueError("Select a crop from the crop directory")
    if key is not None and crop not in study_template_crop_scopes(engine).get(key, ()):
        raise ValueError("The selected crop is not supported by this study template")


def _template_rows(filename: str) -> list[dict]:
    """当前与归档定义都必须保留准确摘要。"""
    source = files("modarchitect.contracts").joinpath(filename)
    rows = json.loads(source.read_text(encoding="utf-8"))
    for row in rows:
        body = {key: value for key, value in row.items() if key != "sha256"}
        if identity_sha256(body) != row["sha256"]:
            raise ValueError("Study template checksum differs")
    return rows


@lru_cache(maxsize=1)
def _template_index() -> tuple[dict, dict]:
    """安装包内容只校验一次，按准确身份索引；不缓存数据库采用资格。"""
    exact, latest = {}, {}
    for filename in (*CURRENT_CATALOGS, *ARCHIVED_CATALOGS):
        for row in _template_rows(filename):
            exact.setdefault((row["id"], row["sha256"]), row)
            latest.setdefault(row["id"], row)
    return exact, latest


def _current_template_rows() -> list[dict]:
    """新旧主题共用目录资格和准确摘要回读。"""
    return [row for filename in CURRENT_CATALOGS for row in _template_rows(filename)]


def templates() -> list[dict]:
    """新目录只采用具备自有数据训练、验证和模型复用闭环的研究。"""
    allowed = _adoptable_template_keys()
    return [row for row in _current_template_rows() if (row["id"], row["sha256"]) in allowed]


@lru_cache(maxsize=1)
def _featured_template_keys() -> frozenset[tuple[str, str]]:
    """已登记的精选模板保留准确身份及作物和方法规则。"""
    registered = study_template_crop_scopes().keys() & bundled_template_methods().keys()
    rows = _current_template_rows() + [row for filename in ARCHIVED_CATALOGS for row in _template_rows(filename)
                                       if (row["id"], row["sha256"]) in registered]
    return frozenset((row["id"], row["sha256"]) for row in rows
                     if row.get("listed", True) and not training_template_issues(row))


@lru_cache(maxsize=1)
def _adoptable_template_keys() -> frozenset[tuple[str, str]]:
    """旧生长趋势分类只有日期曲线，保留定义用于历史回读。"""
    featured = _featured_template_keys()
    return frozenset((row["id"], row["sha256"]) for row in _current_template_rows()
                     if row.get("researcher", {}).get("category") != "生长趋势" and (row["id"], row["sha256"]) in featured)


def template(template_id: str, checksum: str | None = None) -> dict:
    """稳定身份和准确摘要共同解析历史版本，不静默替换保存过的研究。"""
    exact, latest = _template_index()
    row = exact.get((template_id, checksum)) if checksum is not None else latest.get(template_id)
    if row is not None:
        return deepcopy(row)
    raise LookupError("Study template was not found")


def design_template(template_id: str, checksum: str | None = None) -> dict:
    """默认详情与新目录共用资格；准确摘要只用于恢复原研究定义。"""
    row = template(template_id, checksum)
    if checksum is None and (row["id"], row["sha256"]) not in _adoptable_template_keys():
        raise LookupError("Study template is no longer available for new research")
    return row


def scientific_definition(definition: dict) -> dict:
    """名称、负责人和展示说明不改变科学输入；冻结案例的依赖不得替换。"""
    return {key: value for key, value in definition.items() if key not in {"name", "question", "layout", "responsible_user_id"}}


def matches_template(row: dict, definition: dict) -> bool:
    """只放行登记的研究参数，不以改参数为由更换图结构或数据来源。"""
    actual, expected = deepcopy(scientific_definition(definition)), deepcopy(scientific_definition(row["definition"]))
    for port, fields in row.get("editable_parameters", {}).items():
        for value in (actual, expected):
            recipe = value.get("input_recipes", {}).get(port, {})
            if recipe.get("kind") != "configuration":
                return False
            if not isinstance(recipe.get("value"), dict):
                return False
            for field in fields:
                recipe["value"].pop(field, None)
    return actual == expected


def input_policy(row: dict) -> dict:
    """声明当前模板允许的数据调整及启动入口，不把目录定义当成取数成功。"""
    fixed = "bundle_sha256" in row
    user_data = False
    if not fixed:
        try:
            validate_input_bindings(row["definition"], require_catalog=True)
            readiness = input_readiness(row["definition"])
            user_data = bool(readiness) and all(
                item["execution"]["available"] for item in readiness
            )
        except ValueError:
            user_data = False
    selection = any("variables" in fields for fields in row.get("editable_parameters", {}).values())
    return {
        "mode": "approved_dataset" if fixed else (
            "user_observations" if user_data else "synthetic_demo_only"
        ),
        "editable": (["indicators"] if selection else []) if fixed else (
            ["records", "inputs", "factors", "targets"] if row["definition"]["purpose"] == "train" else ["records", "inputs"]),
    }


def training_template_issues(row: dict) -> tuple[str, ...]:
    """按真实科学合同审查采用资格，不把已登记来源与运行制品在线混为一谈。"""
    from .execution_contracts import execution_capability, input_usages, validate_operation

    definition = row["definition"]
    issues = []
    if row["operation"] != "train" or definition.get("purpose") != "train":
        issues.append("not_training")
    if definition.get("objective") != "prediction" or not definition["evaluation"]["target_codes"]:
        issues.append("no_growth_prediction_target")
    if "bundle_sha256" in row or any(recipe["kind"] in {"artifact", "deferred"}
                                    for recipe in definition["input_recipes"].values()):
        issues.append("fixed_or_unbound_inputs")
    try:
        # 只核验来源合同资格；取数尚未完成不改变研究定义的采用资格。
        validate_input_bindings(definition, require_catalog=True)
    except ValueError:
        issues.append("non_catalog_inputs")
    if issues:
        return tuple(issues)
    try:
        plan = ResearchPlan.model_validate(definition)
        compile_plan(plan, adopted=True, for_execution=False)
        validate_operation(plan.composition, "train")
        exports = {(output.source.node, output.source.port) for output in plan.composition.outputs}
        states, predictions = set(), set()
        for node in plan.composition.nodes:
            capability = execution_capability(node.component.model_dump(mode="json"))
            if capability.state_output:
                states.add((node.code, capability.state_output))
                inference = execution_capability(capability.inference.model_dump(mode="json"))
                if inference is None or "predict" not in inference.operations:
                    raise ValueError("Reusable model requires independent inference")
                component = catalog()[node.component.code, node.component.revision].definition
                predictions.update((node.code, port.code) for port in component.outputs
                                   if port.code != capability.state_output and port.data_type.shape == "table")
        if not exports.intersection(states) or not exports.intersection(predictions):
            issues.append("no_reusable_prediction_outputs")
        uses = input_usages(plan.composition, _requests(plan, for_execution=False))
        targets = {use["variable_code"] for use in uses if use["role"] == "label"}
        predictors = any(use["role"] in {"feature", "driver"} and "training" in use["phases"]
                         and "application" in use["phases"] for use in uses)
        if not set(plan.evaluation.target_codes) <= targets or not predictors:
            issues.append("no_factor_target_relationship")
        if plan.evaluation.split_unit != "time":
            issues.append("unsupported_holdout")
    except ValueError:
        issues.append("no_valid_training_contract")
    return tuple(issues)


def template_view(row: dict, *, include_definition: bool = False, for_adoption: bool = False, crop_codes: tuple[str, ...] | None = None) -> dict:
    """目录只提供方案与来源说明，受限原始数据始终由服务器持有。"""
    result = {key: deepcopy(value) for key, value in row.items() if key not in {"definition", "observations", "prediction_observations", "bundles", "bundle_sha256", "expected_outputs", "input_file"}}
    result["platform_code"] = platform_code(Space.TEMPLATE, row["id"])
    icon_name = row["id"]
    if files("modarchitect").joinpath("web", "designer", "study-icons", icon_name + ".svg").is_file():
        result["icon_name"] = icon_name
    if row.get("researcher"):
        info = row["researcher"]
        result.update(summary=info["question"], output_description=info["outcome"], limitations=deepcopy(info["limits"]), sources=deepcopy(info.get("references", [])))
        result.pop("source_lineage", None)
    result["execution_mode"] = "frozen_case" if "bundle_sha256" in row else "observations"
    result["input_policy"] = input_policy(row)
    if crop_codes is None:
        crop_codes = study_template_crop_scopes().get((row["id"], row["sha256"]), ())
    choices = [item for item in crop_types()["items"] if item["crop_code"] in crop_codes]
    default = choices[0] if len(choices) == 1 else None
    if choices:
        result["crop_policy"] = {"required": True, "locked": default is not None, "crops": choices}
        if default:
            result["crop_policy"].update(default_crop_code=default["crop_code"], default_crop_name=default["name"])
    if include_definition:
        if "bundle_sha256" in row:
            result["input_requirements"] = native_input_requirements(row)
            if result.get("researcher"):
                result["researcher"]["data_usage"] = "此版本使用指定示例资料，不能替换底层资料或启用每日任务；开展自有研究需采用指标与来源已明确的新版本。"
        result["definition"] = deepcopy(row["definition"])
        result["definition"]["layout"]["study_template"] = {"id": row["id"], "sha256": row["sha256"]}
        if for_adoption and default:
            result["definition"]["crop_code"] = default["crop_code"]
        result["observations"] = deepcopy(row.get("observations"))
        result["prediction_observations"] = deepcopy(row.get("prediction_observations"))
    return result


def featured_template_views(engine: Engine | None) -> list[dict]:
    """列表只提供关系表中仍有适用作物的精选模板。"""
    scopes = study_template_crop_scopes(engine)
    return [template_view(row, crop_codes=scopes[row["id"], row["sha256"]])
            for row in templates() if scopes.get((row["id"], row["sha256"]))]


def featured_template_view(template_id: str, checksum: str | None, engine: Engine | None) -> dict:
    """默认入口受当前关系约束，准确摘要仍可回读历史模板定义。"""
    row = design_template(directory_key(Space.TEMPLATE, template_id), checksum)
    scope = study_template_crop_scopes(engine).get((row["id"], row["sha256"]), ())
    if checksum is None and not scope:
        raise LookupError("Study template has no applicable crops for new research")
    return template_view(row, include_definition=True, for_adoption=checksum is None, crop_codes=scope)


def frozen_inputs(row: dict) -> dict:
    """仅加载模板登记的封存数据；实际内容必须逐份匹配批准摘要。"""
    values = row.get("bundles")
    if values is None:
        directory = os.getenv("MODARCHITECT_STUDY_BUNDLES")
        if not directory:
            raise ValueError("Approved frozen study inputs are not configured")
        root = Path(directory).resolve()
        path = (root / row.get("input_file", row["id"] + ".json")).resolve()
        if path.parent != root:
            raise ValueError("Frozen study input path is invalid")
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Approved frozen study inputs are unavailable") from exc
    if not isinstance(values, dict) or set(values) != set(row["bundle_sha256"]):
        raise ValueError("Frozen study input ports differ")
    for port, value in values.items():
        if identity_sha256(value) != row["bundle_sha256"][port]:
            raise ValueError("Approved frozen study input checksum differs: %s" % port)
    return values


def validate_native_inputs(definition: dict, values: dict) -> None:
    """按真实端口核验原生请求；更深的科学约束继续由独立组件负责。"""
    plan = ResearchPlan.model_validate(definition)
    compile_plan(plan, adopted=True)
    if any(recipe.kind not in {"artifact", "configuration"} for recipe in plan.input_recipes.values()):
        raise ValueError("Template research requires approved data and declared parameters")
    if set(values) != {code for code, recipe in plan.input_recipes.items() if recipe.kind == "artifact"}:
        raise ValueError("Frozen study inputs differ from its composition")
    for node in plan.composition.nodes:
        entry = catalog()[node.component.code, node.component.revision]
        schema = research_request_schema(entry.definition)
        for binding in node.bindings:
            if binding.port == "request" and binding.source.node is None and schema:
                recipe = plan.input_recipes[binding.source.port]
                supplied = recipe.value if recipe.kind == "configuration" else values[binding.source.port]
                Draft202012Validator(schema, format_checker=FormatChecker()).validate(supplied)


def validate_template_parameters(row: dict, definition: dict) -> None:
    """按方案已登记的指标选项校验增选与删除，不能只依赖页面复选框。"""
    options = row.get("indicator_options")
    if options is None:
        return
    schema = {"type": "array", "items": {"enum": [item["code"] for item in options]}}
    for port, fields in row.get("editable_parameters", {}).items():
        if "variables" not in fields:
            continue
        value = definition["input_recipes"][port]["value"].get("variables")
        if next(Draft202012Validator(schema).iter_errors(value), None) is not None:
            node = next(item for item in definition["composition"]["nodes"] if any(
                binding["source"].get("node") is None and binding["source"]["port"] == port
                for binding in item["bindings"]
            ))
            raise ResearchInputBindingError(node["code"], "request", port, "variables",
                                            "Selected indicators are outside the approved input")
