# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 21:15
# @Author  : Codex
# @File    : contracts.py
"""研究运行的有限数值输入、调用结果和模型资源合同。"""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_serializer, model_validator

from ..contracts.identifiers import identity_sha256
from ..contracts.model_center.components import Code, Contract, Text
from ..contracts.research.design_saves import VersionName
from ..contracts.research.business_context import BusinessContextFields
from ..contracts.research.variables import Finite
from ..contracts.research.execution import ResearchOperation
from ..contracts.research.inspection import ResearchChecks


class Column(Contract):
    """保留科学单位和来源性质的数值列。"""

    code: Code
    name: Text
    unit: Text
    value_kind: Literal["observed", "estimated", "predicted"] = "observed"


class ObjectReference(Contract):
    """用户上传数据中的完整地块作物种植季身份。"""

    field_ref: Text
    crop_code: Code
    season_ref: Text


class SamplingReference(Contract):
    """地块内实际观测对象，单株和样方保留父采集点及品种。"""

    kind: Literal["point", "plant", "quadrat"]
    point_ref: Text
    sample_ref: Text
    variety_no: Text

    @model_validator(mode="after")
    def point_identity(self):
        """点位自身即观测对象，不另造独立样本编号。"""
        if self.kind == "point" and self.sample_ref != self.point_ref:
            raise ValueError("Point sample identity must equal its authorized point reference")
        return self


class Observation(Contract):
    """同一对象业务日的一组有限数值；特征列允许显式 None（由训练期防泄漏填补），目标列须非空。"""

    object: ObjectReference
    business_date: date
    values: dict[Code, Finite | None]
    sample: SamplingReference | None = None

    @model_serializer(mode="wrap")
    def preserve_field_format(self, handler) -> dict:
        """旧地块观测不增加空字段，保留旧快照和请求摘要。"""
        result = handler(self)
        if self.sample is None:
            result.pop("sample", None)
        return result


class ObservationTable(Contract):
    """首批日尺度构表合同；输入来源摘要由服务端重新计算。"""

    columns: Annotated[tuple[Column, ...], Field(max_length=256)]
    rows: Annotated[tuple[Observation, ...], Field(min_length=1, max_length=5000)]
    source_sha256: tuple[str, ...] = ()

    @model_validator(mode="after")
    def consistent_rows(self):
        """核对列代码和完整对象日期唯一，阻止错位或隐式缺列。"""
        columns = {item.code for item in self.columns}
        if len(columns) != len(self.columns):
            raise ValueError("Observation columns must be unique")
        keys = set()
        for row in self.rows:
            obj = row.object
            key = (obj.field_ref, obj.crop_code, obj.season_ref, row.business_date,
                   identity_sha256(row.sample.model_dump(mode="json")) if row.sample else None)
            if key in keys or set(row.values) != columns:
                raise ValueError(
                    "Observation rows have duplicate keys or missing columns"
                )
            keys.add(key)
        return self

    def sealed(self) -> dict:
        """按实际上传数据建立来源摘要，忽略客户端自行声明的摘要。"""
        content = self.model_dump(mode="json", exclude={"source_sha256"})
        return {**content, "source_sha256": [identity_sha256(content)]}


class ResearchDataInput(Contract):
    """新调用只引用数据集；历史观测表和来源数组继续兼容。"""

    observations: ObservationTable | None = None
    data_kind: Literal["synthetic", "user_supplied"] = "user_supplied"
    source_snapshot_ids: Annotated[tuple[UUID, ...], Field(max_length=36)] = ()
    dataset_snapshot_id: UUID | None = None

    @model_validator(mode="after")
    def one_input_channel(self):
        """准确数据集自带可信性质和来源，不接受第二份可冲突的客户端声明。"""
        if self.dataset_snapshot_id is not None and (
            self.observations is not None or self.source_snapshot_ids or "data_kind" in self.model_fields_set
        ):
            raise ValueError("Dataset reference cannot be combined with inline data or source declarations")
        return self


class SavePlan(ResearchDataInput, BusinessContextFields):
    """未完成配置与观测共用一个并发修订，完整校验留给发布执行。"""

    definition: dict
    version_name: VersionName = None
    expected_revision: Annotated[int, Field(strict=True, ge=1)] = 1


class ExecutionCheckRequest(ResearchDataInput):
    """检查当前编辑方案，不创建运行；指定资料与观测输入不能混用。"""

    definition: dict
    design_id: UUID | None = None
    operation: Literal["train", "analyze", "simulate", "calibrate"]


class RuleIssue(Contract):
    """可定位的单条平台规则问题，不包含原始输入。"""

    rule: str
    code: str | None = None
    node: str | None = None
    port: str | None = None
    path: tuple[str | int, ...]
    message: str


class ExecutionCheckResult(Contract):
    """调用方只需判断是否可执行，并在失败时读取规则问题。"""

    can_execute: bool
    issues: tuple[RuleIssue, ...]
    checks: ResearchChecks = Field(default_factory=ResearchChecks)


class TrainingRequest(ResearchDataInput):
    """引用准确草稿修订并提交用户自有观测。"""

    design_id: UUID
    expected_revision: Annotated[int, Field(strict=True, ge=1)]


class ExecutionRequest(TrainingRequest):
    """显式操作的新请求；旧训练请求不新增默认字段以保留幂等身份。"""

    operation: Literal["train", "analyze", "simulate", "calibrate"]


class TemplateExecutionRequest(Contract):
    """只引用已批准案例，不接受客户端替换原生观测或镜像。"""

    design_id: UUID
    expected_revision: Annotated[int, Field(strict=True, ge=1)]
    template_id: str
    template_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RunView(Contract):
    """面向页面的运行状态，不泄露 Worker 凭据或封存输入。"""

    run_id: UUID
    design_id: UUID
    design_version_id: UUID
    study_id: UUID | None = None
    dataset_snapshot_id: UUID | None = None
    kind: ResearchOperation
    status: Literal[
        "queued",
        "dispatching",
        "submitted",
        "running",
        "succeeded",
        "failed",
        "uncertain",
    ]
    attempt_id: UUID | None
    scheduler_id: str | None
    input_sha256: str
    result_json: dict | None
    result_sha256: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class RunReportView(RunView):
    """运行详情可附带数据集中的独立采集汇总。"""

    collection_report: dict | None = None


class RunList(Contract):
    """明确列表中每个运行的操作身份与状态。"""

    items: list[RunView]


class PredictionRequest(ResearchDataInput):
    """引用已有训练模型，输入只包含后续预测所需因子。"""

    model_id: UUID


SiteIds = Annotated[tuple[Annotated[int, Field(strict=True, gt=0, lt=2**63)], ...], Field(max_length=100)]


def _check_sites(sites: tuple[int, ...], start: date | None, end: date | None) -> None:
    """授权查询只接受互异的地块和完整有序的闭区间。"""
    if not sites or len(set(sites)) != len(sites):
        raise ValueError("Select distinct site IDs")
    if (start is None) != (end is None) or (start and start > end):
        raise ValueError("Select a complete ordered date range")


class StudyPredictionRequest(PredictionRequest):
    """仅扩展实施预测，旧请求及个人工作区的输入合同保持原状。"""

    prediction_mode: Literal["manual_scenario", "asset_pool_auto"] | None = None
    data_kind: Literal["synthetic", "user_supplied", "scenario", "asset_pool_observed"] = "user_supplied"
    target_site_ids: SiteIds = ()
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="before")
    @classmethod
    def application_kind(cls, data):
        """仅在明确声明情景或自动取数时补全配套标识，拒绝冲突声明。"""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        if data.get("data_kind") == "scenario":
            data.setdefault("prediction_mode", "manual_scenario")
        if data.get("prediction_mode"):
            kind = "scenario" if data["prediction_mode"] == "manual_scenario" else "asset_pool_observed"
            data.setdefault("data_kind", kind)
        return data

    @model_validator(mode="after")
    def application_channel(self):
        """自动模式不能上传数值，情景不能引用已验收的来源或数据集。"""
        if self.prediction_mode and (self.dataset_snapshot_id or self.source_snapshot_ids):
            raise ValueError("Model application cannot substitute stored snapshots")
        if self.prediction_mode == "asset_pool_auto":
            _check_sites(self.target_site_ids, self.start_date, self.end_date)
            if self.observations or self.data_kind != "asset_pool_observed":
                raise ValueError("Automatic prediction requires only sites and optional date range")
        elif self.target_site_ids or self.start_date or self.end_date:
            raise ValueError("Site selection requires automatic prediction")
        elif self.prediction_mode == "manual_scenario":
            if self.data_kind != "scenario" or not self.observations:
                raise ValueError("Manual scenario requires scenario observations")
        elif self.data_kind not in {"user_supplied", "synthetic"}:
            raise ValueError("Explicit model application mode required")
        return self

    @model_serializer(mode="wrap")
    def original_request(self, handler) -> dict:
        """旧研究预测重试沿用原请求摘要。"""
        result = handler(self)
        if self.prediction_mode is None:
            for key in ("prediction_mode", "target_site_ids", "start_date", "end_date"):
                result.pop(key, None)
        return result


class IndependentValidationRequest(Contract):
    """原冻结分区、外部实测表、企业资产地块三选一。"""

    mode: Literal["frozen", "manual_external_table", "asset_pool_plot"] = "frozen"
    observations: ObservationTable | None = None
    site_ids: SiteIds = ()
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validation_channel(self):
        """禁止上传替代自动取数或静默忽略外部表。"""
        if self.mode == "asset_pool_plot":
            _check_sites(self.site_ids, self.start_date, self.end_date)
        elif self.site_ids or self.start_date or self.end_date:
            raise ValueError("Site selection requires asset pool validation")
        if (self.mode == "manual_external_table") != (self.observations is not None):
            raise ValueError("Only manual external validation requires an observation table")
        return self


class ModelRequest(Contract):
    """将成功训练结果登记为可重复使用的准确模型。"""

    run_id: UUID
    name: Annotated[str, Field(min_length=1, max_length=128)]


class DispatchRequest(Contract):
    """调度器只传递运行身份和单运行的调度凭据。"""

    run_id: UUID
    dispatch_token: Annotated[str, Field(min_length=32, max_length=128)]


class Attempt(Contract):
    """当前领取与续租使用同一个准确执行尝试身份。"""

    attempt_id: UUID


class Completion(Attempt):
    """当前执行尝试的完整成功成果或明确失败。"""

    result: dict | None = None
    error: Annotated[str, Field(max_length=1000)] | None = None

    @model_validator(mode="after")
    def one_outcome(self):
        """确保一次回传只有成功或失败一种结论。"""
        if (self.result is None) == (self.error is None):
            raise ValueError("A completion requires exactly one outcome")
        return self
