# -*- coding: utf-8 -*-
# @Time    : 2026/11/4 22:32
# @Author  : feidu
# @File    : plans.py
"""完整研究配置、采集需求和对象分配；缺少实际观测不阻止方案成立。"""

from typing import Annotated, Literal

from pydantic import Field, SerializerFunctionWrapHandler, StrictBool, model_serializer, model_validator

from modarchitect.contracts.model_center.definitions import (
    Code,
    Composition,
    Contract,
    Text,
)
from .variables import StudyContext, UnitKind, Variable
from .evaluation import EvaluationMetricCode, NumericEvaluationGate
from .catalog_bindings import CatalogBinding
from .field_selection import SelectedResearchFields
from modarchitect.cleaning.spec import CleaningPipelineSpec
from .report_layout import ReportOptions
from .collection_settings import AnnualObservationWindow, CollectionTiming, DailyAggregation, PlannedCollectionItem, daily_aggregation_options, validate_observation_windows
from .business_context import BusinessContext
from .observation_alignment import ObservationAlignment
from .collection_settings import CollectionItemReference

STATE_PRODUCT = "wofost_report_state"

Purpose = Literal["explore", "simulate", "fit", "train", "predict", "evaluate"]


def sampling_points_required(unit_kind: object, flag: object = None) -> bool:
    """从观测对象确定定位要求，旧单株与样方记录可能带有缺省 false。"""
    needs_point = unit_kind in ("point", "plant", "quadrat")
    if flag is not None and (not isinstance(flag, bool) or (
        unit_kind not in (None, "plant", "quadrat") and flag != needs_point
    )):
        raise ValueError("Sampling point requirement differs from the observation unit")
    return flag is True if unit_kind is None else needs_point


class CollectionMethod(Contract):
    """冻结采样标准及版本、实际方法和操作说明；不接受执行脚本。"""

    protocol_code: Code
    protocol_version: Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
    method_code: Code
    instructions: Text
    evidence_required: bool = False


class CollectionRequirement(Contract):
    """一项变量/方法/科学支撑的采集要求，实例化后生成业务计划规则。"""

    code: Code
    variable_code: Code
    method: CollectionMethod
    unit_kind: UnitKind
    requires_sampling_points: StrictBool | None = None
    required_for: Annotated[tuple[Purpose, ...], Field(min_length=1)]
    source: Literal["manual", "third_party", "business_system"]
    catalog_binding: CatalogBinding | None = None
    start_offset_days: Annotated[int, Field(strict=True, ge=0, le=730)] = 0
    end_offset_days: Annotated[int | None, Field(strict=True, ge=0, le=730)] = None
    interval_days: Annotated[int | None, Field(strict=True, ge=1, le=366)] = None
    minimum_observations_per_unit: Annotated[int, Field(strict=True, ge=1, le=10000)]
    minimum_independent_units: Annotated[int, Field(strict=True, ge=1, le=10000)]
    daily_aggregation: DailyAggregation | None = None

    @model_validator(mode="after")
    def valid_window(self):
        """缺省终点由实例种植季解析；最低数量是明确计划门槛而非自动功效结论。"""
        sampling_points_required(self.unit_kind, self.requires_sampling_points)
        if self.daily_aggregation is not None and self.daily_aggregation not in daily_aggregation_options(self.source, self.unit_kind, self.variable_code):
            raise ValueError("Daily aggregation requires supported manual observations")
        if self.end_offset_days is not None:
            if self.end_offset_days < self.start_offset_days:
                raise ValueError("Collection requirement window is reversed")
        if len(set(self.required_for)) != len(self.required_for):
            raise ValueError("Collection requirement purposes must be unique")
        return self

    @property
    def needs_sampling_points(self) -> bool:
        """沿用准确观测单位与显式开关推导采集点需求。"""
        return sampling_points_required(self.unit_kind, self.requires_sampling_points)

    @model_serializer(mode="wrap")
    def serialized_requirement(self, handler) -> dict:
        """保留未配置聚合的旧采集要求的精确格式。"""
        result = handler(self)
        if self.daily_aggregation is None:
            result.pop("daily_aggregation", None)
        return result


def collection_schedule_schema() -> dict:
    """投影表单现有的采集频率和最低有效记录约束，复用方案校验的字段定义。"""
    schema = CollectionRequirement.model_json_schema()
    editable = (
        "minimum_observations_per_unit",
        "minimum_independent_units",
        "interval_days",
    )
    return {
        "type": "object",
        "properties": {key: schema["properties"][key] for key in editable},
        "required": [key for key in editable if key in schema["required"]],
    }


TRAINING_CUTOFF = "training_holdout_cutoff_date"


class InputRecipe(Contract):
    """把外部输入映射到观测表、结构化配置或已冻结成果，拒绝任意动态代码。"""

    kind: Literal["observations", "configuration", "artifact", "deferred"]
    variable_codes: tuple[Code, ...] = ()
    value: dict | None = None
    artifact_output: Code | None = None
    runtime_fields: dict[
        Code,
        Literal[
            "cutoff_date",
            "fit_cutoff_date",
            "training_holdout_cutoff_date",
            "cutoff_timestamp",
            "object",
            "season_start",
            "season_end",
        ],
    ] = Field(default_factory=dict)

    @model_validator(mode="after")
    def source_contract(self):
        """每个输入只采用一种来源；成果引用在实例内按准确运行输出解析。"""
        if self.kind == "deferred":
            valid = self.value is None and self.artifact_output is None
        elif self.kind == "observations":
            valid = (
                bool(self.variable_codes)
                and self.value is None
                and self.artifact_output is None
            )
        elif self.kind == "configuration":
            valid = (
                self.value is not None
                and not self.variable_codes
                and self.artifact_output is None
            )
        else:
            valid = (
                self.artifact_output is not None
                and not self.variable_codes
                and self.value is None
            )
        if not valid or len(set(self.variable_codes)) != len(self.variable_codes):
            raise ValueError("Research input recipe is inconsistent")
        if self.runtime_fields and self.kind != "configuration":
            raise ValueError("Runtime fields require a configuration input")
        return self


class EvaluationPolicy(Contract):
    """先明确目标、评价用途及分组边界；无独立证据不得声明生产资格。"""

    target_codes: tuple[Code, ...]
    purpose: Literal["exploratory", "independent_prediction", "mechanistic_validation"]
    split_unit: Literal["experimental_unit", "field_season", "time"]
    holdout_unit_refs: tuple[Text, ...] = ()
    success_criteria: Text
    update_policy: Literal["manual_candidate", "qualified_candidate"] = (
        "manual_candidate"
    )
    maximum_runs: Annotated[int, Field(strict=True, ge=1, le=1000)] = 10
    numeric_gate: NumericEvaluationGate | None = None
    training_percent: Annotated[int, Field(strict=True, ge=1, le=99)] | None = None
    metrics: Annotated[tuple[EvaluationMetricCode, ...], Field(min_length=1)] | None = None

    @model_validator(mode="after")
    def valid_metrics(self):
        """每个选中指标只计算一次，保留已配置门槛使用的指标。"""
        if self.metrics is not None and (
            len(set(self.metrics)) != len(self.metrics)
            or self.numeric_gate is not None and self.numeric_gate.metric not in self.metrics
        ):
            raise ValueError("Evaluation metrics must be unique and include the configured gate metric")
        return self

    @model_serializer(mode="wrap")
    def serialized_policy(self, handler: SerializerFunctionWrapHandler) -> dict:
        """省略未配置的选项，保留历史版本的摘要。"""
        result = handler(self)
        for key in ("training_percent", "metrics"):
            if getattr(self, key) is None:
                result.pop(key, None)
        return result


class ObservationDatasetPolicy(Contract):
    """冻结宽表粒度、时间口径及来源项引用。兼容旧版 1.0 点位同日与 2.0 多尺度规则。"""

    version: Literal["1.0", "2.0"] = "1.0"
    dictionary_version: Literal["2.0.0-draft.3", "2.0.0"] = "2.0.0-draft.3"
    row_unit: Literal["point_day", "quadrat_day", "plot_day", "field_season"] = "point_day"
    time_basis: Literal["same_day", "window_aggregate"] = "same_day"
    invalid_rows: Literal["reject", "flag"] = "reject"
    item_refs: Annotated[tuple[CollectionItemReference, ...], Field(min_length=1, max_length=100)]


class ResearchPlan(Contract):
    """保存点位方案时核验所选地块，实际观测与业务授权仍在实例内绑定。"""

    schema_version: Literal["1.0", "1.1", "1.2", "1.3", "1.4", "1.5"] = "1.0"
    name: Annotated[str, Field(min_length=1, max_length=128, pattern=r"\S")]
    question: Text
    responsible_user_id: Annotated[str, Field(strict=True, min_length=1, max_length=128, pattern=r"^\S+$")] | None = None
    objective: Literal["association", "prediction", "treatment_effect", "mechanistic"]
    purpose: Purpose
    variables: tuple[Variable, ...]
    collection_requirements: tuple[CollectionRequirement, ...]
    pending_input_bindings: tuple[Code, ...] = ()
    sampling_selection: SelectedResearchFields | None = None
    design_mode: Literal["observations"] | None = None
    dataset_policy: ObservationDatasetPolicy | None = None
    cleaning_spec: CleaningPipelineSpec | None = None
    crop_code: Code | None = None
    crop_variety_no: Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")] | None = None
    business_context: BusinessContext | None = None
    collection_plan: Annotated[tuple[PlannedCollectionItem, ...], Field(max_length=100)] | None = None
    observation_windows: Annotated[tuple[AnnualObservationWindow, ...], Field(min_length=1, max_length=12)] | None = None
    collection_timing: CollectionTiming | None = None
    observation_alignment: ObservationAlignment | None = None
    composition: Composition
    input_recipes: dict[Code, InputRecipe]
    evaluation: EvaluationPolicy
    report: ReportOptions | None = None
    layout: dict = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def serialized_definition(self, handler: SerializerFunctionWrapHandler) -> dict:
        """历史方案不补负责人空键，保留原文件和既有科学合同的准确格式。"""
        result = handler(self)
        for key in ("responsible_user_id", "crop_code", "crop_variety_no", "collection_plan", "business_context", "observation_windows",
                    "collection_timing", "observation_alignment", "design_mode", "dataset_policy", "cleaning_spec"):
            if getattr(self, key) is None:
                result.pop(key, None)
        if not self.pending_input_bindings:
            result.pop("pending_input_bindings", None)
        return result

    def requires_source_selection_evidence(
        self, requirement: CollectionRequirement
    ) -> bool:
        """1.4 对受取数属性影响的有效结果要求回传实际属性，旧方案保留原口径。"""
        return (
            self.schema_version in {"1.4", "1.5"}
            and requirement.catalog_binding is not None
            and bool(requirement.catalog_binding.selectors)
        )

    @model_validator(mode="after")
    def check_observation_design(self):
        """无排期观察设计面向全作物、全尺度与多源观测开放，并校验清洗三档护栏。"""
        if self.design_mode is None:
            if "design_mode" in self.model_fields_set or "dataset_policy" in self.model_fields_set or "cleaning_spec" in self.model_fields_set:
                raise ValueError("Observation data rules require an explicit design mode")
            return self
        if (self.dataset_policy is None and self.cleaning_spec is None) or not self.crop_code or not self.collection_requirements:
            raise ValueError("Select a crop and confirm cleaning or observation dataset rules before publishing")
        if any(key in self.model_fields_set for key in ("collection_plan", "collection_timing", "observation_windows")) or self.sampling_selection:
            raise ValueError("Observation designs cannot assign fields, collectors or schedules")
        if any(not row.catalog_binding for row in self.collection_requirements):
            raise ValueError("Observation designs require catalog-bound collection sources")
        if self.cleaning_spec is not None:
            self.cleaning_spec.validate_against_variables(
                [{"code": v.code, "role": v.role} for v in self.variables]
            )
            if self.cleaning_spec.resolved_time_axis() == "season" and self.evaluation.split_unit == "time":
                raise ValueError("Season-level wide datasets cannot use within-season time splitting; use field_season or experimental_unit")
            has_point_source = any(
                row.unit_kind in {"point", "quadrat", "plant"} or row.needs_sampling_points
                for row in self.collection_requirements
            )
            if self.cleaning_spec.row_grain in {"point_day", "quadrat_day"} and not has_point_source:
                raise ValueError("Point or quadrat row grain requires at least one point, quadrat, or plant collection requirement")
        return self

    @model_validator(mode="after")
    def complete_research(self):
        """校验语义引用和数据来源完整性，实际值缺失留给实例的待采集状态。"""
        if self.schema_version not in {"1.2", "1.3", "1.4", "1.5"} and any(
            r.catalog_binding is not None for r in self.collection_requirements
        ):
            raise ValueError("Research source binding requires plan schema 1.2")
        variables = {v.code: v for v in self.variables}
        if not variables and (
            self.schema_version != "1.5"
            or self.purpose not in {"explore", "simulate"}
            or not self.input_recipes
            or not any(recipe.kind in {"artifact", "deferred"} for recipe in self.input_recipes.values())
            or any(recipe.kind not in {"artifact", "configuration", "deferred"} for recipe in self.input_recipes.values())
        ):
            raise ValueError("Observation research requires explicit variable definitions")
        gate = self.evaluation.numeric_gate
        if self.purpose != "train" and (
            self.evaluation.training_percent is not None or self.evaluation.metrics is not None
        ):
            raise ValueError("Training evaluation options require a training plan")
        if self.evaluation.training_percent is not None and (
            self.evaluation.split_unit not in {"time", "field_season"} or gate is not None
            or not any(TRAINING_CUTOFF in recipe.runtime_fields.values() for recipe in self.input_recipes.values())
        ):
            raise ValueError("Training percentage requires automatic date or field-season splitting")
        if self.schema_version == "1.0" and gate is not None:
            raise ValueError("Numeric evaluation requires research plan schema 1.1")
        if gate is not None:
            if (
                gate.target_code not in self.evaluation.target_codes
                or self.evaluation.split_unit != "time"
            ):
                raise ValueError("Numeric evaluation target or split differs")
        if len(variables) != len(self.variables):
            raise ValueError("Research variable codes must be unique")
        requirements = {r.code: r for r in self.collection_requirements}
        if len(requirements) != len(self.collection_requirements):
            raise ValueError("Collection requirement codes must be unique")
        for requirement in self.collection_requirements:
            if requirement.variable_code not in variables:
                raise ValueError("Collection requirement variable is unresolved")
            if (
                requirement.catalog_binding is not None
                and variables[requirement.variable_code].role
                in {"target", "validation"}
                and requirement.catalog_binding.value_nature != "observed"
            ):
                raise ValueError(
                    "Research targets require observed measurement sources"
                )
        targets = set(self.evaluation.target_codes)
        if self.observation_alignment is not None:
            from .observation_alignment import validate_alignment

            validate_alignment({"observation_alignment": self.observation_alignment.model_dump(mode="json"),
                "purpose": self.purpose, "input_recipes": {key: value.model_dump(mode="json") for key, value in self.input_recipes.items()},
                "collection_requirements": [value.model_dump(mode="json") for value in self.collection_requirements],
                "evaluation": self.evaluation.model_dump(mode="json")})
        pending = set(self.pending_input_bindings)
        if not targets <= set(variables) or (
            not targets
            and not any(v.code in pending and v.role == "target" for v in self.variables)
            and (
                self.schema_version != "1.5"
                or self.purpose not in {"explore", "simulate"}
            )
        ):
            raise ValueError("Evaluation targets are unresolved")
        if self.schema_version != "1.5" and any(
            variables[c].role not in {"target", "validation"} for c in targets
        ):
            raise ValueError("Evaluation targets have incompatible research roles")
        external = {item.code for item in self.composition.inputs}
        if set(self.input_recipes) != external:
            raise ValueError("Research input recipes differ from composition inputs")
        # 当前发布路径只信同一方案图内模拟节点产生的报告状态。
        if any(
            item.data_type.semantic == STATE_PRODUCT for item in self.composition.inputs
        ):
            raise ValueError(
                "WOFOST report state must come from an upstream simulation"
            )
        required_variables = {r.variable_code for r in self.collection_requirements}
        if self.collection_plan is not None:
            if self.crop_code is None:
                raise ValueError("A collection plan requires a study crop")
            if len({item.item_code for item in self.collection_plan}) != len(self.collection_plan):
                raise ValueError("Collection plan items must be unique")
        if self.observation_windows is not None:
            validate_observation_windows(self.observation_windows)
            if any(item.execution_window is not None for item in self.collection_plan or ()):
                raise ValueError("Shared observation windows cannot coexist with item execution dates")
        if self.collection_timing is not None and self.collection_timing.version == "1.0" and self.observation_windows is None:
            raise ValueError("Shared collection timing requires annual observation windows")
        if self.collection_timing is None and any(item.frequency_mode == "inherit" for item in self.collection_plan or ()):
            raise ValueError("Inherited collection frequency requires a shared collection timing policy")
        summaries = self.report.summaries if self.report else None
        summary_codes = {summary.variable_code for summary in summaries or ()}
        bound = {item.variable_code for item in self.collection_requirements if item.catalog_binding is not None}
        if (len(pending) != len(self.pending_input_bindings) or not pending <= bound or pending & summary_codes
                or any(variables[code].role not in {"target", "covariate"} for code in pending)):
            raise ValueError("Pending input bindings require distinct catalog indicators for the model")
        supported_summary_codes = {item.variable_code for item in self.collection_requirements if (
            (item.source == "manual" and item.unit_kind in {"point", "field_season"})
            or (item.source == "third_party" and item.unit_kind == "field_season" and item.catalog_binding is not None)
        )}
        if summaries and (len(summaries) != len(summary_codes) or not summary_codes <= supported_summary_codes
                          or summary_codes & targets or any(variables[code].value_type != "number" for code in summary_codes)):
            raise ValueError("Report summaries require distinct supported numeric indicators outside the model targets")
        current_variables = {
            r.variable_code
            for r in self.collection_requirements
            if self.purpose in r.required_for
        }
        for recipe in self.input_recipes.values():
            if summary_codes.intersection(recipe.variable_codes):
                raise ValueError("Report-only indicators cannot be used as model inputs")
            if not set(recipe.variable_codes) <= set(variables):
                raise ValueError("Input recipe variable is unresolved")
            if not set(recipe.variable_codes) <= required_variables:
                raise ValueError("Observation input lacks collection requirements")
            if (
                recipe.kind == "observations"
                and not set(recipe.variable_codes) <= current_variables
            ):
                raise ValueError(
                    "Observation input lacks requirements for the declared purpose"
                )
        if self.objective == "treatment_effect" and not any(
            v.role == "treatment" for v in self.variables
        ):
            raise ValueError(
                "Treatment research requires an explicit treatment variable"
            )
        return self

    def validate_context(self, context: StudyContext) -> None:
        """校验真实单位的分组/处理和数量，不把观测次数当独立试验重复。"""
        assignments = {
            v.code: v for v in self.variables if v.role in {"treatment", "group"}
        }
        units = {unit.unit_ref: unit for unit in context.units}
        for unit in context.units:
            root = units[unit.experimental_unit_ref]
            if set(root.assignments) != set(assignments):
                raise ValueError(
                    "Experimental assignments differ from the research design"
                )
            for code, value in root.assignments.items():
                assignments[code].validate_value(value)
            if unit.unit_ref != root.unit_ref and unit.assignments:
                if unit.assignments != root.assignments:
                    raise ValueError(
                        "Observation unit assignments differ from its experiment"
                    )
        for requirement in self.collection_requirements:
            selected = [u for u in context.units if u.kind == requirement.unit_kind]
            if not selected:
                raise ValueError(
                    "Collection requirement has no matching scientific units"
                )
            if (
                len(
                    {
                        u.experimental_unit_ref
                        for u in selected
                        if self.purpose not in {"fit", "train"}
                        or u.experimental_unit_ref
                        not in self.evaluation.holdout_unit_refs
                    }
                )
                < requirement.minimum_independent_units
            ):
                raise ValueError("Study design has insufficient independent units")
        holdout = set(self.evaluation.holdout_unit_refs)
        if not holdout <= {u.experimental_unit_ref for u in context.units}:
            raise ValueError("Evaluation holdout units are unresolved")
        gate = self.evaluation.numeric_gate
        if (
            gate is not None
            and not context.season_start
            < gate.holdout_start
            <= gate.holdout_end
            <= context.season_end
        ):
            raise ValueError("Research holdout is outside the study season")
