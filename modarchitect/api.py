# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 15:31
# @Author  : Codex
# @File    : api.py
"""装配模型设计服务的 HTTP 入口和运行资源。"""

from contextlib import asynccontextmanager
from importlib.metadata import version
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from .business import BusinessGateway, BusinessSettings, BusinessUnavailable
from .catalog import CatalogConflict
from .crop_varieties import VarietyStagesUnavailable
from .contracts.enterprise.identity import EnterpriseAccessError
from .designer import assets, router as designer_router
from .designs import ResearchDesigns
from .persistence.collection_catalog_store import CollectionCatalogStore, CollectionCatalogUnavailable
from .persistence.study_template_crop_store import StudyTemplateCropUnavailable
from .persistence.study_template_method_store import StudyTemplateMethodUnavailable
from .contracts.violations import ContractViolation
from .persistence.asset_sync_store import AssetSyncConflict
from .persistence.design_store import DesignConflict, DesignStore, StudyVersionConflict
from .routes import compatibility, directory, research
from .runtime.routes import internal, workspace
from .runtime.service import ResearchRuntime
from .runtime.store import RuntimeStore
from .runtime.preparation import ExecutionRejected
from .validation import DesignValidationError
from .input_sources.routes import workspace as source_workspace, internal as source_internal
from .input_sources.service import InputAcquisition
from .persistence.source_store import SourceStore
from .runtime.dataset_routes import router as dataset_router
from .report_tasks.routes import workspace as report_workspace, business as report_business, internal as report_internal
from .study_routes import workspace as study_workspace, business as study_business, lineage_actions
from .study_loop_routes import business as collection_business, internal as collection_internal, ViewerOwner
from .collection_workspace import router as collection_page
from .report_tasks.service import ReportTasks
from .persistence.report_store import ReportStore
from .persistence.study_loop_store import StudyLoopStore
from .training_submission import TrainingSubmissionConflict
from .collection_conflicts import PhysicalSampleConflict
from .application_routes import business as application_business, workspace as application_workspace, summaries as application_summaries


def _configured_gateway() -> BusinessGateway:
    """从部署变量装配固定业务端点。"""
    return BusinessGateway(
        BusinessSettings(
            identity_url=os.getenv("MODARCHITECT_IDENTITY_URL"),
            identity_audience=os.getenv("MODARCHITECT_IDENTITY_AUDIENCE"),
            identity_key=os.getenv("MODARCHITECT_IDENTITY_KEY"),
            selection_url=os.getenv("MODARCHITECT_SELECTION_URL"),
            selection_audience=os.getenv("MODARCHITECT_SELECTION_AUDIENCE"),
            selection_key=os.getenv("MODARCHITECT_SELECTION_KEY"),
        )
    )


async def _domain_error(_request: Request, exc: Exception) -> JSONResponse:
    """统一映射已知错误并隐藏业务上游及数据库正文。"""
    if isinstance(exc, (RequestValidationError, ValidationError)):
        status, detail = 422, "Research contract validation failed"
    elif isinstance(exc, EnterpriseAccessError):
        status, detail = 403, str(exc)
    elif isinstance(exc, (DesignConflict, CatalogConflict, AssetSyncConflict)):
        status, detail = 409, str(exc)
    elif isinstance(exc, LookupError):
        status, detail = 404, "Research resource was not found"
    elif isinstance(exc, CollectionCatalogUnavailable):
        status, detail = 503, "Collection catalog is unavailable"
    elif isinstance(exc, StudyTemplateCropUnavailable):
        status, detail = 503, "Study template crop directory is unavailable"
    elif isinstance(exc, StudyTemplateMethodUnavailable):
        status, detail = 503, "Study template method directory is unavailable"
    elif isinstance(exc, VarietyStagesUnavailable):
        status, detail = 503, "无法从 MLGrowth 核验品种资料或阶段时长，请检查品种登记与品种 API，恢复后重试。"
    elif isinstance(exc, (BusinessUnavailable, OperationalError)):
        status, detail = 503, "Research dependency is unavailable"
    else:
        status, detail = 422, str(exc)
    body = {"detail": detail}
    if isinstance(exc, TrainingSubmissionConflict):
        body.update(detail=exc.state.message, code=exc.state.code, created=False,
                    training_submission=exc.state.model_dump(mode="json"))
    elif isinstance(exc, PhysicalSampleConflict):
        conflict = exc.conflict
        sample = conflict["sample_ref"] or "当前样本"
        if exc.code == "physical_sample_already_recorded":
            message = "样本“%s”的块茎采收结果已录入，不能重复登记。请核对原始采收记录。" % sample
        elif exc.code == "physical_sample_assignment_conflict":
            message = "样本“%s”已安排由采集人员%s采集，本次指定为%s，不能重复分配。请复用已有采集安排，或先处理人员调整。" % (
                sample, conflict["existing_collector_ref"], conflict["requested_collector_ref"])
        else:
            message = "样本“%s”已有采集安排，本次采集日期或测量要求与原安排不相容。请核对后复用已有作业，避免重复采收。" % sample
        body.update(detail=message, message=message, code=exc.code, conflict=conflict)
    elif isinstance(exc, (ExecutionRejected, DesignValidationError)):
        body["issues"] = exc.issues
    elif isinstance(exc, ContractViolation):
        body["issues"] = [exc.issue()]
    elif isinstance(exc, StudyVersionConflict):
        body["issues"] = [{"rule": "study_version_conflict", "path": ["version_name"], "message": str(exc)}]
    elif isinstance(exc, (RequestValidationError, ValidationError)):
        body["issues"] = [{"rule": "plan_contract", "path": list(item["loc"]),
                           "message": item["msg"]}
                          for item in exc.errors()]
    return JSONResponse(body, status_code=status)


def health() -> dict[str, str]:
    """返回应用进程的存活状态。"""
    return {"status": "ok"}


def create_app(
    *,
    database_url: str | None = None,
    business_key: str | None = None,
    api_key: str | None = None,
    authentication_mode: str | None = None,
    proxy_prefix: str | None = None,
    gateway: BusinessGateway | None = None,
    overview_resolver=None,
) -> FastAPI:
    """装配应用。没有部署配置时保留目录、OpenAPI 和存活入口。"""
    url = database_url or os.getenv("MODARCHITECT_DATABASE_URL")
    engine = (
        create_engine(url, pool_pre_ping=True, hide_parameters=True) if url else None
    )
    store = DesignStore(engine) if engine is not None else None
    overview_studies = os.getenv("MODARCHITECT_OVERVIEW_STUDIES", "").strip()
    gateway = gateway or _configured_gateway()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        """检查运行角色并释放连接池。"""
        try:
            if store is not None:
                store.verify_runtime_role()
                RuntimeStore(store).verify_role()
                SourceStore(store).verify_role()
                StudyLoopStore(store).verify_role()
                if overview_resolver is not None or overview_studies:
                    from .persistence.overview_store import verify_runtime_role

                    verify_runtime_role(engine, study_inputs=bool(overview_studies))
            yield
        finally:
            if engine is not None:
                engine.dispose()

    prefix = (proxy_prefix if proxy_prefix is not None else os.getenv("MODARCHITECT_PROXY_PREFIX", "")).rstrip("/")
    application = FastAPI(
        title="modarchitect", version=version("modarchitect"), lifespan=lifespan,
        root_path_in_servers=False,
        responses={422: {
            "description": "请求或研究合同不符合要求",
            "content": {"application/json": {"schema": {
                "type": "object", "required": ["detail"],
                "properties": {
                    "detail": {"type": "string"},
                    "issues": {"type": "array", "items": {"type": "object"}},
                },
            }}},
        }},
    )

    @application.middleware("http")
    async def reuse_authorized_reads(request: Request, call_next):
        """仅在单次GET中复用准确版本和快照；写请求不保留可变状态。"""
        from .read_context import read_context

        if request.method == "GET":
            with read_context():
                return await call_next(request)
        return await call_next(request)

    @application.middleware("http")
    async def restore_proxy_prefix(request: Request, call_next):
        """只采用部署明确允许的前缀，恢复代理已去除的ASGI路径。"""
        path = request.scope["path"]
        if prefix and request.headers.get("X-Forwarded-Prefix") == prefix:
            request.scope["root_path"] = prefix
            request.scope["path"] = prefix + request.scope["path"]
            request.scope["raw_path"] = prefix.encode("utf-8") + request.scope["raw_path"]
        if path == application.openapi_url:
            # 显式根地址按当次入口生成，不污染直连与代理共用的schema缓存。
            return JSONResponse({
                **application.openapi(),
                "servers": [{"url": request.scope.get("root_path") or "/"}],
            })
        return await call_next(request)

    @application.middleware("http")
    async def bound_research_input(request: Request, call_next):
        """流式限制研究上传和内部结果正文，避免先读取无限输入。"""
        if request.method in {"POST", "PUT"} and request.url.path.startswith((
            "/api/v1/workspace", "/api/v1/research", "/api/v1/model-center/designs",
            "/api/v1/model-center/collection-items", "/internal/v1/research",
            "/internal/v1/input-acquisitions", "/internal/v1/report-tasks",
            "/api/v1/collection-workspace", "/internal/v1/collection-calendar",
        )):
            chunks, total = [], 0
            async for chunk in request.stream():
                total += len(chunk)
                if total > 8_000_000:
                    return JSONResponse({"detail": "Research input exceeds its byte budget"}, status_code=413)
                chunks.append(chunk)
            request._body = b"".join(chunks)
        return await call_next(request)

    mode = authentication_mode or os.getenv("MODARCHITECT_AUTH_MODE", "api_key")
    if mode not in {"api_key", "delegation"}:
        raise ValueError("Research authentication mode is invalid")
    application.state.authentication_mode = mode
    application.state.api_key = api_key or business_key or os.getenv("MODARCHITECT_API_KEY")
    if mode == "delegation" and not application.state.api_key:
        application.state.api_key = os.getenv("MODARCHITECT_BUSINESS_KEY")
    application.state.gateway = gateway
    application.state.collection_catalog = CollectionCatalogStore(engine) if engine is not None else None
    application.state.study_template_crop_engine = engine
    application.state.design_service = (
        ResearchDesigns(store, gateway) if store is not None else None
    )
    application.state.research_runtime = (
        ResearchRuntime(application.state.design_service, RuntimeStore(store))
        if store is not None else None
    )
    overview_refresh = os.getenv("MODARCHITECT_READINESS_REFRESH") == "1"
    if store is not None and (overview_resolver is not None or overview_studies or overview_refresh):
        from .overview_refresh import OverviewService
        from .study_overviews import install_study_inputs

        runtime = application.state.research_runtime
        options = dict(
            refresh=overview_refresh,
            views={view for view in ("readiness", "growth") if os.getenv("MODARCHITECT_%s_DIRECT" % view.upper()) == "1"},
        )
        if overview_resolver is not None:
            runtime.overviews = OverviewService(runtime, overview_resolver, **options)
        else:
            install_study_inputs(runtime, [item.strip() for item in overview_studies.split(",") if item.strip()], **options)
    application.state.input_acquisition = (
        InputAcquisition(application.state.design_service, SourceStore(store)) if store is not None else None
    )
    application.state.research_datasets = (
        application.state.research_runtime.datasets if store is not None else None
    )
    application.state.report_tasks = (
        ReportTasks(application.state.research_runtime, ReportStore(store)) if store is not None else None
    )
    application.add_api_route("/health", health, methods=["GET"], summary="进程存活")
    for error in (
        ValueError,
        LookupError,
        BusinessUnavailable,
        CollectionCatalogUnavailable,
        StudyTemplateCropUnavailable,
        StudyTemplateMethodUnavailable,
        OperationalError,
        RequestValidationError,
    ):
        application.add_exception_handler(error, _domain_error)
    for router in (directory, compatibility, research, designer_router, workspace, internal, source_workspace, source_internal, dataset_router, report_workspace, report_business, report_internal):
        application.include_router(router)
    application.include_router(study_workspace)
    application.include_router(study_business)
    application.include_router(collection_business)
    application.include_router(collection_internal)
    application.include_router(collection_page)
    application.include_router(lineage_actions(ViewerOwner), prefix="/api/v1/collection-workspace")
    application.include_router(application_business)
    application.include_router(application_workspace)
    application.include_router(application_summaries)
    from .collector_workspace import router as collector_workspace

    application.include_router(collector_workspace)
    from .business_workspace import router as business_workspace
    from .asset_observations import router as asset_observations_router
    from .cleaning.routes import router as cleaning_router

    application.include_router(business_workspace)
    application.include_router(asset_observations_router)
    application.include_router(cleaning_router)
    application.mount("/designer", assets, name="designer")
    return application


app = create_app()
