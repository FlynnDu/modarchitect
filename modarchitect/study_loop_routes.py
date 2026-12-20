# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 12:22
# @Author  : Codex
# @File    : study_loop_routes.py
"""业务实施日历与训练状态协议，平台维护采集和训练权威记录。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field

from .business import BusinessUnavailable
from .collection_scheduler import require_collection_instance, require_collection_schedule
from .collection_tasks import CollectionSubmission, CollectionSubmissionView
from .collection_forms import EntryFormat, RESULT_ENTRY
from .collection_groups import CollectionGroups, CollectionGroupSubmission
from .collection_group_spreadsheets import CollectionGroupSpreadsheets, CollectionImportItem, CollectionImportItems
from .collection_spreadsheets import CollectionSpreadsheets, MEDIA_TYPE
from .collection_workspace import ViewerPermission, issue_ticket, router as page_sessions, viewer_owner
from .contracts.enterprise.identity import VerifiedPrincipal
from .contracts.research.collection_settings import CollectionSchedulerInstance
from .contracts.research.training_submission import TrainingSubmissionConflictResponse
from .routes import Principal, require_key
from .runtime.contracts import IndependentValidationRequest
from .runtime.routes import worker_key
from .persistence.collection_catalog_store import CollectionCatalogUnavailable
from .study_calendar import ActivateCollection, CalendarTick, SourceRetry, StageConfirmation
from .study_loop import StudyCollectionLoop
from .study_routes import Studies
from .training_scope import TrainingScopeRequest, adopt_scope
from .observation_revisions import ObservationRevision, observation_page, revise_observation

business = APIRouter(prefix="/api/v1/research/studies/{study_id}", tags=["研究采集日历与训练"], dependencies=[Depends(require_key)])
internal = APIRouter(prefix="/internal/v1/collection-calendar", dependencies=[Depends(worker_key)])
ViewerOwner = Annotated[VerifiedPrincipal, Depends(viewer_owner)]


class CollectionImportResult(BaseModel):
    """预检统计与确认后的原任务回执，供业务端按同一身份镜像。"""
    preview: bool
    tasks: int
    records: int
    blank_rows: int
    receipts: list[CollectionSubmissionView]
    items: list[CollectionImportItem] = Field(default_factory=list)


class TrainingStartRequest(BaseModel):
    """旧合同接收空体，当前模式只附带预期代次，禁止客户端指定训练材料。"""

    model_config = {"extra": "forbid"}
    expected_generation: int | None = Field(default=None, strict=True, gt=0)


def collection_loop(studies: Studies) -> StudyCollectionLoop:
    """复用已验证的研究实例服务。"""
    return StudyCollectionLoop(studies)


Loop = Annotated[StudyCollectionLoop, Depends(collection_loop)]


@business.get("/observation-revisions")
def observation_values(study_id: UUID, owner: Principal, service: Loop, response: Response,
                       after: UUID | None = None) -> dict:
    """只读获准研究下可核对原件的人工观测。"""
    response.headers["Cache-Control"] = "no-store"
    return observation_page(service, owner, study_id, after)


@business.post("/observation-revisions", status_code=201)
def observation_revision(study_id: UUID, body: ObservationRevision, owner: Principal, service: Loop) -> dict:
    """仅接受当前业务主体在已采用范围内核对过的单项观测更正。"""
    return revise_observation(service, owner, study_id, body)


@business.get("/published-overview")
def published_overview(study_id: UUID, owner: Principal, studies: Studies,
                       view: Literal["readiness", "growth", "overview"], response: Response) -> dict:
    """独立业务概览只读已发布结果，不接收客户端指定的成员、代次或刷新指令。"""
    response.headers["Cache-Control"] = "no-store"
    service = studies.runtime.overviews
    return service.read(owner, study_id, view) if service else {"status": "unavailable"}


def collection_routes(owner_dependency) -> APIRouter:
    """业务后端和单研究会话共用协议，各入口分别验证身份。"""
    router = APIRouter()

    @router.get("/collection-import/items", response_model=CollectionImportItems)
    def import_items(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """列出当前研究各准确采集项的历史待补组和可下载组数量。"""
        return CollectionGroupSpreadsheets(service).items(owner, study_id)

    @router.get("/collection-import/group-template", response_class=Response,
                responses={200: {"content": {MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}}}})
    def group_template(study_id: UUID, owner: owner_dependency, service: Loop, item_code: str | None = None,
                       item_version: str | None = None, form_code: str | None = None, form_version: str | None = None) -> Response:
        """按准确采集项下载日期版模板；只有一个待补项时允许省略选择。"""
        return Response(CollectionGroupSpreadsheets(service).template(owner, study_id, item_code=item_code,
                        item_version=item_version, form_code=form_code, form_version=form_version), media_type=MEDIA_TYPE,
                        headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="collection-history.xlsx"'})

    @router.post("/collection-import/groups", response_model=CollectionImportResult)
    def group_upload(study_id: UUID, content: Annotated[bytes, Body(media_type=MEDIA_TYPE)],
                     owner: owner_dependency, service: Loop, preview: bool = True) -> dict:
        """联合工作簿预检与整批事务验收，阶段与身份来自原研究。"""
        return CollectionGroupSpreadsheets(service).upload(owner, study_id, content, preview=preview)

    @router.get("/collection-import/template", response_class=Response,
                responses={200: {"content": {MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}}}})
    def spreadsheet_template(study_id: UUID, rule_code: str, start_date: date, end_date: date,
                             owner: owner_dependency, service: Loop) -> Response:
        """按已下达任务生成动态Excel，下载无写入且继承研究授权。"""
        content = CollectionSpreadsheets(service.manual).template(owner, study_id, rule_code, start_date, end_date)
        return Response(content, media_type=MEDIA_TYPE, headers={"Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="collection-tasks.xlsx"'})

    @router.post("/collection-import", response_model=CollectionImportResult)
    def spreadsheet_upload(study_id: UUID, rule_code: str, content: Annotated[bytes, Body(media_type=MEDIA_TYPE)],
                           owner: owner_dependency, service: Loop, preview: bool = True) -> dict:
        """二进制上传默认只预检；明确确认后整批验收，不开放自动来源代填。"""
        return CollectionSpreadsheets(service.manual).upload(owner, study_id, rule_code, content, preview=preview)

    @router.get("/collection-application/requirements")
    def requirements(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """列出全部实际下达绑定要求，不让业务端自行推断表单或点位规则。"""
        return service.requirements(owner, study_id)


    @router.post("/collection-application", status_code=201)
    def activate(study_id: UUID, body: ActivateCollection, owner: owner_dependency, service: Loop) -> dict:
        """一次固定全部执行安排；相同绑定重放，改绑定返回冲突。"""
        return service.activate(owner, study_id, body)


    @router.get("/collection-application")
    def application(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """查询冻结实施设置及首轮训练状态。"""
        return service.view(owner, study_id)


    @router.get("/collection-calendar")
    def calendar(study_id: UUID, start_date: date, end_date: date, owner: owner_dependency, service: Loop,
                 offset: Annotated[int, Query(ge=0, le=20000)] = 0,
                 limit: Annotated[int, Query(ge=1, le=200)] = 100,
                 kind: Literal["manual", "automatic"] | None = None) -> dict:
        """分页查询月份或日期范围内的任务、表单、人员和准确状态。"""
        return service.calendar(owner, study_id, start_date, end_date, offset=offset, limit=limit, kind=kind)


    @router.post("/collection-calendar/{event_id}/observed-stage")
    def stage(study_id: UUID, event_id: UUID, body: StageConfirmation, owner: owner_dependency, service: Loop) -> dict:
        """确认同地块同日的实际物候并下达适用任务。"""
        return service.confirm_stage(owner, study_id, event_id, body)

    @router.get("/collection-calendar/{event_id}/form")
    def group_form(study_id: UUID, event_id: UUID, owner: owner_dependency, service: Loop, entry_format: EntryFormat = RESULT_ENTRY) -> dict:
        """查询同次采集的最终指标与方法说明；显式旧协议保留原始字段。"""
        return CollectionGroups(service).form_detail(owner, study_id, event_id, entry_format)

    @router.post("/collection-calendar/{event_id}/submission")
    def group_submit(study_id: UUID, event_id: UUID, body: CollectionGroupSubmission,
                     request: Request, owner: owner_dependency, service: Loop) -> dict:
        """一次原子验收整张采集表单，不接受漏填的待办成员。"""
        key = request.headers.get("Idempotency-Key", "")
        if not 1 <= len(key) <= 128:
            raise ValueError("Collection submission requires an idempotency key")
        return CollectionGroups(service).submit(owner, study_id, event_id, key, body)


    @router.post("/collection-application/advance")
    def advance(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """恢复人工任务下达和首轮训练，自动取数时钟只接受真实海豚回调。"""
        return service.advance(owner, study_id)


    @router.get("/training-readiness")
    def readiness(study_id: UUID, owner: owner_dependency, service: Loop, through_date: date | None = None) -> dict:
        """返回真实完整样本与划分门槛，数据不足不创建训练运行。"""
        from .training_submission import inspect_training_submission

        if study_id in service.studies.runtime.overview_studies:
            from .persistence.base import DesignConflict

            raise DesignConflict("Read the published study overview instead of rebuilding training readiness")
        evidence, dataset = service.readiness(owner, study_id, through_date=through_date)
        state = inspect_training_submission(service, owner, study_id, evidence, dataset)
        return {**evidence, "training_submission": state.model_dump(mode="json")}

    @router.get("/dataset-snapshots")
    def snapshots(study_id: UUID, owner: owner_dependency, service: Loop, view: Literal["full", "summary"] = "full") -> dict:
        """列出当前实施的准确冻结记录及各自三组样本数。"""
        from .dataset_snapshots import list_snapshots

        return list_snapshots(service, owner, study_id, summary=view == "summary")

    @router.get("/training-scope")
    def training_scope(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """显示已明确采用的成员及方法，不自动加入后来新增实施。"""
        from .training_scope import validate_members

        anchor, version = service.studies.applied(owner, study_id)
        scope = service.scopes.read(owner, study_id)
        if scope:
            validate_members(service.studies, owner, study_id, tuple(UUID(value) for value in scope["scope_json"]["study_ids"]),
                             tuple(UUID(value) for value in scope["scope_json"].get("independent_test_study_ids", [])))
        methods = [node["component"] for node in version["definition"]["research_plan"]["composition"]["nodes"]]
        result = {"scope": scope, "candidates": service.scopes.candidates(owner, anchor), "methods": methods}
        scope_def = (scope.get("scope_json") or {}).get("definition") or {} if scope else {}
        uses_cleaning = bool(scope_def.get("design_mode") == "observations" or scope_def.get("cleaning_spec") is not None or scope_def.get("dataset_policy") is not None)
        if scope and (study_id in service.studies.runtime.overview_studies or uses_cleaning) and owner.subject == "business_api" and service.studies.runtime.overviews is not None:
            current = service.studies.runtime.overviews.training_summary(owner, study_id, scope["scope_id"])
            result["overview_generation"] = current.get("generation")
        return result

    @router.post("/training-scope", status_code=201)
    def set_training_scope(study_id: UUID, body: TrainingScopeRequest, owner: owner_dependency, service: Loop) -> dict:
        """按相同准确方案与当前授权封存训练成员，变更形成新采用记录。"""
        return adopt_scope(service, owner, study_id, body)

    @router.post("/scope-training", status_code=202, responses={409: {"model": TrainingSubmissionConflictResponse}})
    def scope_training(study_id: UUID, owner: owner_dependency, service: Loop,
                       body: Annotated[TrainingStartRequest | None, Body()] = None) -> dict:
        """当前已采用范围构表训练，同一资料幂等，历史训练保持可回查。"""
        from .training_scope import start_scope_training

        return start_scope_training(service, owner, study_id, reject_duplicates=True,
                                    expected_generation=body.expected_generation if body else None)

    @router.post("/scope-training/{run_id}/model", status_code=201)
    def scope_model(study_id: UUID, run_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """验收成功运行后保存可复用模型，重复请求复用原模型身份。"""
        return service.studies.save_model(owner, study_id, run_id, "研究范围模型")

    @router.post("/scope-training/{run_id}/independent-validation", status_code=202)
    def independent_validation(study_id: UUID, run_id: UUID, owner: owner_dependency, service: Loop,
                               body: IndependentValidationRequest | None = None,
                               key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> dict:
        """无请求体沿原冻结分区评分，外部验证独立留档。"""
        from .independent_validation import start_validation

        return start_validation(service.studies, owner, study_id, run_id, body, key)


    @router.post("/initial-training", status_code=202, responses={409: {"model": TrainingSubmissionConflictResponse}})
    def train(study_id: UUID, owner: owner_dependency, service: Loop, response: Response,
              body: Annotated[TrainingStartRequest | None, Body()] = None) -> dict:
        """明确请求首轮训练；未就绪时返回等待原因，同一研究只产生一轮。"""
        result = service.start_training(owner, study_id, reject_duplicates=True,
                                        expected_generation=body.expected_generation if body else None)
        if result.get("training_status") == "independent_test_only":
            response.status_code = 422
        return result

    @router.get("/training")
    def training(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """返回实际过程、实测、拟合及留出结果，不向页面发送完整模型状态。"""
        return service.dashboard(owner, study_id)

    @router.get("/collection-summary")
    def summary(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """日历只取研究与任务摘要，不传输训练数据及模型成果。"""
        return service.dashboard(owner, study_id, include_results=False)

    @router.get("/collection-calendar/{event_id}/source-data")
    def source_data(study_id: UUID, event_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """自动采集表单只读准确快照值，待采时返回空记录。"""
        return service.source_data(owner, study_id, event_id)

    @router.post("/collection-calendar/{event_id}/retry", status_code=202)
    def retry(study_id: UUID, event_id: UUID, body: SourceRetry, owner: owner_dependency, service: Loop) -> dict:
        """按前次失败身份幂等重试，未知结果不盲目再次投递。"""
        return service.retry_source(owner, study_id, event_id, body.previous_acquisition_id)

    @router.get("/collection-scheduler")
    def scheduling(study_id: UUID, owner: owner_dependency, service: Loop) -> dict:
        """按实际配置核对海豚时钟，失败时明确保留待启用状态。"""
        service.studies.applied(owner, study_id)
        try:
            return require_collection_schedule()
        except BusinessUnavailable:
            return {"status": "unavailable", "message": "采集日历的海豚时钟尚未就绪，自动任务仍在等待调度。"}


    return router


business.include_router(collection_routes(Principal))
page_sessions.include_router(collection_routes(ViewerOwner), prefix="/studies/{study_id}")


@business.post("/viewer-sessions")
def viewer_ticket(study_id: UUID, body: ViewerPermission, response: Response, owner: Principal, service: Loop) -> dict:
    """业务后端为已授权研究签发短期页面权限，服务密钥留在后端。"""
    service.studies.applied(owner, study_id)
    response.headers["Cache-Control"] = "no-store"
    return issue_ticket(owner, study_id, body.access)


@page_sessions.get("/studies/{study_id}/collection-tasks/{task_id}")
def page_task(study_id: UUID, task_id: UUID, owner: ViewerOwner, service: Loop) -> dict:
    """返回单任务的准确表单合同供页面生成录入字段。"""
    service.studies.applied(owner, study_id)
    return service.manual.detail(owner, study_id, task_id)


@page_sessions.post("/studies/{study_id}/collection-tasks/{task_id}/submission")
def page_submit(study_id: UUID, task_id: UUID, body: CollectionSubmission, request: Request,
                owner: ViewerOwner, service: Loop) -> dict:
    """同一录入权威验收管理会话提交，保留不可变回执和幂等键。"""
    key = request.headers.get("Idempotency-Key", "")
    if not 1 <= len(key) <= 128:
        raise ValueError("Collection submission requires an idempotency key")
    return service.manual.submit(owner, study_id, task_id, key, body)


@internal.get("/scheduler")
def schedule_status() -> dict:
    """维护端在线核对日历时钟，不把环境变量存在当作已启用。"""
    return require_collection_schedule()


@internal.post("/initial-dispatch")
def initial_dispatch(service: Loop) -> dict:
    """投递进程消费服务端持久实施请求，不接受客户端指定日期或主体。"""
    return service.dispatch_initial()


@internal.post("/overview-dispatch")
def overview_dispatch(service: Loop) -> dict:
    """旧 dispatcher 滚动停用期间的兼容应答，不再驱动构表。"""
    return {"advanced": False, "status": "disabled"}


@internal.post("/manual-dispatch")
def manual_dispatch(service: Loop) -> dict:
    """已有dispatcher有界领取手工派发，身份只能由服务端持久索引恢复。"""
    return service.dispatch_manual()


@internal.post("/tick")
def tick(body: CalendarTick, service: Loop) -> dict:
    """真实海豚分钟回调恢复持久进度，重复回调不重复下达或训练。"""
    require_collection_instance(body.scheduler_instance_id, body.scheduled_at)
    return advance_scheduled_studies(service, body.scheduled_at)


@internal.post("/trigger")
def trigger(body: CollectionSchedulerInstance, service: Loop) -> dict:
    """真实海豚回调只传内置实例号，服务端取得并核对准确逻辑时刻。"""
    logical = require_collection_instance(body.scheduler_instance_id, purpose=body.purpose)
    if body.purpose == "overview":
        runtime = service.studies.runtime
        if runtime.overviews is None or not runtime.overviews.refresh:
            raise BusinessUnavailable("Daily overview is disabled")
        result = runtime.overviews.dispatch(body.after_study_id, logical=logical)
        cursor = result.get("study_id")
        return {"done": not cursor, "next_after_study_id": cursor, "items": [result] if cursor else []}
    if body.paginated or body.purpose == "maintenance":
        return advance_scheduled_page(service, logical, body)
    return advance_scheduled_studies(service, logical)


def advance_scheduled_page(service: StudyCollectionLoop, logical, body: CollectionSchedulerInstance) -> dict:
    """每次短请求推进一个研究的一批；重复游标复用原任务幂等身份。"""
    entry = service.store.next_study(body.after_study_id)
    if entry is None:
        return {"done": True, "next_after_study_id": None, "items": []}
    owner, study_id = entry
    try:
        result = service.advance(owner, study_id, through=logical, scheduled=True,
                                 collect=body.purpose == "collection", recover=body.purpose == "maintenance")
        more = result.get("has_pending_work", False)
        status = "advanced"
    except (ValueError, LookupError, BusinessUnavailable, CollectionCatalogUnavailable):
        service.store.ticked(owner, study_id)
        more, status = False, "blocked"
    cursor = body.after_study_id if more else study_id
    return {"done": False, "next_after_study_id": str(cursor) if cursor else None,
            "items": [{"study_id": str(study_id), "status": status}]}


def advance_scheduled_studies(service: StudyCollectionLoop, logical) -> dict:
    """两种可信触发协议共用有界推进，不重复业务状态逻辑。"""
    outcomes = []
    for owner, study_id in service.store.due_studies():
        try:
            service.advance(owner, study_id, through=logical, scheduled=True)
            outcomes.append({"study_id": str(study_id), "status": "advanced"})
        except (ValueError, LookupError, BusinessUnavailable, CollectionCatalogUnavailable):
            # 每个研究独立授权/资格；一个研究失败不能阻止其他研究恢复。
            service.store.ticked(owner, study_id)
            outcomes.append({"study_id": str(study_id), "status": "blocked"})
    return {"items": outcomes}
