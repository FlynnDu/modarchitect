# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 16:11
# @Author  : Codex
# @File    : routes.py
"""声明版本化研究设计 HTTP 接口及可信身份依赖。"""

from datetime import datetime, timedelta, timezone
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    Body,
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Path,
    Query,
    Request,
    Response,
)
from pydantic import Field

from .api_auth import api_key_header as api_key_header, local_simulation, require_key
from .catalog import catalog, component
from .contracts.platform_codes import Space, directory_key, indicator_number, platform_code
from .collection_catalog import (
    POTATO_FIELD_SUMMARIES, CollectionDirectory, CollectionResolution, CollectionResolutionRequest,
    collection_directory, crop_types, resolve_collection_items,
)
from .crop_growth_stages import CropGrowthStages, read_crop_growth_stages
from .crop_varieties import PlanSeason, read_crop_varieties, read_plan_stage_schedules
from .inspection import draft_frequency_fields, inspect_configuration, inspect_definition
from .contracts.research.collection_diagnostics_openapi import FREQUENCY_RESPONSE, FREQUENCY_SCHEMA
from .contracts.research.inspection import ResearchInspection
from .contracts.enterprise.identity import CompanyIdentity, VerifiedPrincipal
from .contracts.enterprise.business_scope import BusinessScope
from .contracts.model_center.components import Code, Composition, Contract, DesignPublication
from .contracts.model_center.composition import compatible
from .contracts.model_center.component_packages import (
    ComponentPackageManifest,
    ComponentPackagePortTypes,
    ComponentPackageValidation,
)
from .contracts.research.drafts import draft_file
from .contracts.research.design_saves import DesignSave, DesignReference, VersionName
from .contracts.research.field_selection import FieldSelectionQuery
from .contracts.research.plan_file import (
    plan_sha256,
    requirement_payload,
)
from .contracts.research.plans import ResearchPlan, Purpose
from .designs import ResearchDesigns
from .persistence.collection_catalog_store import CollectionCatalogStore, CollectionCatalogUnavailable
from .package_preflight import registered_port_types, validate_manifest
from .validation import compile_graph, compile_plan, load_configuration
from .runtime.service import component_record, profiles
from .research_methods import ResearchMethodDirectory, method_directory
from .study_templates import check_study_methods, featured_template_methods, featured_template_view, featured_template_views
from .system_inputs import configure_input, input_catalog
from .contracts.research.variables import VariableRole


async def request_business_scope(
    request: Request,
    provider_name: str | None = None,
    company_id: Annotated[int | None, Query(gt=0, lt=2**63)] = None,
) -> BusinessScope | None:
    """API-Key模式从正文或查询采用范围，冲突时拒绝而不猜测企业。"""
    if request.app.state.authentication_mode != "api_key":
        return None
    query = {"provider_name": provider_name, "company_id": company_id}
    body = {}
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    is_json = media_type == "application/json" or (media_type.startswith("application/") and media_type.endswith("+json"))
    if request.method in {"POST", "PUT"} and is_json:
        try:
            value = await request.json()
        except ValueError:
            raise HTTPException(422, "Business request must be valid JSON")
        if isinstance(value, dict):
            body = {name: value.get(name) for name in query}
            if isinstance(value.get("study"), dict):
                nested = {name: value["study"].get(name) for name in query}
                if any(body[name] is not None and nested[name] is not None and body[name] != nested[name] for name in query):
                    raise HTTPException(422, "Business outer and study scopes differ")
                body = {name: body[name] if body[name] is not None else nested[name] for name in query}
    if any(query[name] is not None and body.get(name) is not None
           and query[name] != body[name] for name in query):
        raise HTTPException(422, "Business body and query scopes differ")
    selected = {name: body.get(name) if body.get(name) is not None else query[name] for name in query}
    return BusinessScope.model_validate(selected)


def principal(
    request: Request,
    scope: Annotated[BusinessScope | None, Depends(request_business_scope)],
) -> VerifiedPrincipal:
    """新部署信任持Key业务后端的企业声明，历史委托模式显式保留。"""
    if request.app.state.authentication_mode == "api_key":
        now = datetime.now(timezone.utc)
        return VerifiedPrincipal(CompanyIdentity(scope.provider_name, scope.company_id),
                                 "business_api", "modarchitect_api", "api_key_v1",
                                 now, now + timedelta(minutes=10))
    return delegated_principal(request)


def delegated_principal(request: Request) -> VerifiedPrincipal:
    """复用历史部署的签名委托核验。"""
    delegation = request.headers.get("X-Enterprise-Delegation")
    if not delegation or len(delegation) > 8192:
        raise HTTPException(401, "Enterprise delegation is required")
    return request.app.state.gateway.identify(delegation)


def require_platform_template_access(request: Request) -> None:
    """平台目录在 API Key 模式下只依赖路由的业务凭据校验。"""
    if request.app.state.authentication_mode == "delegation":
        delegated_principal(request)


def design_service(request: Request) -> ResearchDesigns:
    """取得装配完成的方案服务。"""
    service = request.app.state.design_service
    if service is None:
        raise HTTPException(503, "Research database is not configured")
    return service


class PublishDraft(Contract):
    """使用明确的草稿修订发布。"""

    expected_revision: Annotated[int, Field(strict=True, ge=1)]


class SaveDraft(PublishDraft):
    """使用草稿修订及完整配置文件更新。"""

    configuration: dict
    version_name: VersionName = None


Principal = Annotated[VerifiedPrincipal, Depends(principal)]
DesignService = Annotated[ResearchDesigns, Depends(design_service)]
RequestKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128)
]

directory = APIRouter(prefix="/api/v1/model-center", tags=["组件目录"])
compatibility = APIRouter(
    prefix="/api/v1/model-center",
    tags=["方案版本"],
    dependencies=[Depends(require_key)],
)
research = APIRouter(
    prefix="/api/v1/research",
    tags=["研究设计"],
    dependencies=[Depends(require_key)],
)


@research.get("/designs/{design_id}/growth-pipeline")
def read_growth_pipeline(design_id: UUID, principal: Principal, request: Request, response: Response,
                         design_version_id: UUID | None = None, study_id: UUID | None = None,
                         view: Literal["full", "summary"] = "full",
                         x_growth_checks: str | None = Header(default=None)) -> dict:
    """聚合当前主体准确方案的冻结统计，不执行模型或独立评分。"""
    from .growth_pipeline import growth_pipeline
    from .study_loop import StudyCollectionLoop
    from .studies import ResearchStudies

    runtime = request.app.state.research_runtime
    if runtime is None:
        raise HTTPException(503, "Study persistence is not configured")
    checks = {} if view == "summary" and x_growth_checks == "frozen-v1" else None
    result = growth_pipeline(StudyCollectionLoop(ResearchStudies(runtime)), principal, design_id,
                             design_version_id=design_version_id, study_id=study_id,
                             summary_view=view == "summary", checks=checks)
    if checks is not None:
        response.headers["Cache-Control"] = "no-store"
        if checks:
            response.headers["X-Growth-Checks"] = json.dumps(checks, separators=(",", ":"))
    return result


@research.get("/study-templates", dependencies=[Depends(require_platform_template_access)])
def business_templates(request: Request) -> dict:
    """返回平台可采用的默认方案目录。"""
    return {"items": featured_template_views(request.app.state.study_template_crop_engine)}


@research.get("/study-templates/{template_id}", dependencies=[Depends(require_platform_template_access)])
def business_template(template_id: str, request: Request, sha256: str | None = None) -> dict:
    """复用准确模板投影，不向浏览器发送受限原生资料。"""
    result = featured_template_view(template_id, sha256, request.app.state.study_template_crop_engine)
    return {**result, "inspection": inspect_definition(result["definition"]).model_dump(mode="json")}


@research.get("/models")
def business_models(owner: Principal, service: DesignService) -> dict:
    """按企业用户读取已保存模型，沿用模型存储的主体隔离。"""
    from .runtime.store import RuntimeStore

    return {"items": RuntimeStore(service.store).list_models(owner)}


@research.get("/models/{model_id}")
def business_model(model_id: UUID, owner: Principal, service: DesignService) -> dict:
    """准确模型仅向其所属主体返回，不因目录可见而授予私有模型访问权。"""
    from .runtime.store import RuntimeStore

    return RuntimeStore(service.store).model(owner, model_id)


class ConfigureInput(Contract):
    """选择系统输入身份、目录允许的属性和研究角色。"""

    key: str
    selectors: dict[str, str] = Field(default_factory=dict)
    role: VariableRole = "covariate"
    required_for: Annotated[tuple[Purpose, ...], Field(min_length=1)] = ("train",)


@directory.get("/research-inputs")
def list_research_inputs() -> dict:
    """公开四类标准定义和来源限制，不包含企业数据或凭据。"""
    data = input_catalog()
    return {**data, "items": [
        dict(item, platform_code=indicator_number(item["key"]),
             variable_platform_code=platform_code(Space.VARIABLE, item["variable"]["code"]))
        for item in data["items"]
    ]}


@directory.get("/research-rules")
def research_rules() -> dict:
    """公开研究输入、计算与输出的规则入口及当前实现范围。"""
    from .runtime.preparation import rule_catalog

    return rule_catalog()


@directory.get("/research-methods", response_model=ResearchMethodDirectory)
def list_research_methods(request: Request, template_id: str | None = None,
                          template_sha256: str | None = None) -> ResearchMethodDirectory:
    """列出新研究可选的关系训练方法及平台配置规则。"""
    try:
        registered = profiles()
    except (OSError, ValueError):
        registered = {}
    if template_id is None and template_sha256 is None:
        return method_directory(registered)
    if not template_id or not template_sha256:
        raise ValueError("Both the template ID and exact checksum are required")
    scope = featured_template_methods((template_id, template_sha256), request.app.state.study_template_crop_engine)
    return method_directory(registered, allowed_scope=set(scope) if scope is not None else None)


@directory.post("/research-inputs/configure")
def configure_research_input(body: ConfigureInput) -> dict:
    """从权威定义生成方案输入，拒绝任意单位及来源。"""
    return configure_input(body.key, body.selectors, body.role, required_for=body.required_for)


def collection_catalog_store(request: Request) -> CollectionCatalogStore:
    """取得应用的只读采集项目录。"""
    store = request.app.state.collection_catalog
    if store is None:
        raise CollectionCatalogUnavailable("Collection catalog is unavailable")
    return store


CollectionStore = Annotated[CollectionCatalogStore, Depends(collection_catalog_store)]
_COLLECTION_UNAVAILABLE = {503: {"description": "采集目录尚未初始化或暂不可读"}}


@directory.get("/crop-types")
def list_crop_types() -> dict:
    """返回经核对的跨系统作物代码和显示名称。"""
    return crop_types()


@directory.get("/crop-types/{crop_code}/collection-indicators", responses=_COLLECTION_UNAVAILABLE)
def crop_collection_indicators(crop_code: Code, store: CollectionStore) -> dict:
    """返回当前作物已登记映射的指标，供采用控件筛选。"""
    if crop_code not in {item["crop_code"] for item in crop_types()["items"]}:
        raise LookupError("Research crop was not found")
    entries = input_catalog()["items"]
    rows = store.read(entry["key"] for entry in entries)
    keys = {row["catalog_key"] for row in rows if row["crop_code"] in {None, crop_code} and row["catalog_key"]}
    selectable = keys & {entry["key"] for entry in entries if entry["selectable"]
                         and entry["category"] in {"manual", "third_party"}}
    if crop_code == "potato":
        selectable -= POTATO_FIELD_SUMMARIES
    return {"crop_code": crop_code, "keys": sorted(keys), "selectable_keys": sorted(selectable)}


@directory.get("/crop-types/{crop_code}/growth-stages")
def crop_growth_stages(crop_code: Code) -> CropGrowthStages:
    """按第一步选定的作物投影 MLGrowth 审核的田间阶段。"""
    if crop_code not in {item["crop_code"] for item in crop_types()["items"]}:
        raise LookupError("Research crop was not found")
    return read_crop_growth_stages(crop_code)


@directory.post("/collection-items/stage-schedules", dependencies=[Depends(require_key)])
def plan_stage_schedules(seasons: Annotated[list[PlanSeason], Body(min_length=1, max_length=50)]) -> dict:
    """按工作计划的品种和播种日核验预计生育阶段。"""
    allowed = {item["crop_code"] for item in crop_types()["items"]}
    if any(season.crop_code not in allowed for season in seasons):
        raise LookupError("Research crop was not found")
    return read_plan_stage_schedules(seasons)


@directory.get("/crop-types/{crop_code}/varieties")
def crop_varieties(crop_code: Code, request: Request) -> dict:
    """按当前作物读取MLGrowth品种，模拟目录只在明确本地预览中展示。"""
    if crop_code not in {item["crop_code"] for item in crop_types()["items"]}:
        raise LookupError("Research crop was not found")
    return read_crop_varieties(crop_code, simulation=local_simulation(request))


@directory.get("/collection-items", response_model_exclude_none=True, responses=_COLLECTION_UNAVAILABLE)
def list_collection_items(store: CollectionStore, crop_code: Code | None = None) -> CollectionDirectory:
    """列出采集项及各项指标的单位、测量标准和填报规则。"""
    return collection_directory(store.read(), crop_code)


@directory.post("/collection-items/resolve", response_model_exclude_none=True, responses=_COLLECTION_UNAVAILABLE)
def preview_collection_items(body: CollectionResolutionRequest, store: CollectionStore) -> CollectionResolution:
    """根据所选作物、指标和来源属性预览采样计划归组。"""
    return resolve_collection_items(store.read(indicator.key for indicator in body.indicators), body)


from .collection_regroup import CollectionRegroupRequest, regroup_collection_items  # noqa: E402


@directory.post("/collection-items/regroup", responses=_COLLECTION_UNAVAILABLE)
def regroup_collection_plan(body: CollectionRegroupRequest, store: CollectionStore) -> dict:
    """显式重新归组的只读预览，原安排冲突时必须先解决再保存。"""
    return regroup_collection_items(store.read(indicator.key for indicator in body.indicators), body)


@directory.get("/components")
def list_components(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    """分页列出当前采用的组件。"""
    entries = [
        component_record(item) for item in catalog().values() if item.available_for_new_design
    ]
    start = (page - 1) * page_size
    return {
        "items": entries[start : start + page_size],
        "total": len(entries),
        "page": page,
        "page_size": page_size,
    }


@directory.get("/components/{code}")
def get_component(
    code: str, revision: Annotated[int | None, Query(ge=1)] = None
) -> dict:
    """返回当前组件或指定的准确历史版本。"""
    return component_record(component(directory_key(Space.COMPONENT, code), revision))


@directory.get("/components/{code}/versions")
def component_versions(code: str) -> dict:
    """列出可用于历史解释的准确版本。"""
    code = directory_key(Space.COMPONENT, code)
    component(code)
    items = [
        component_record(item) for (key, _), item in reversed(catalog().items()) if key == code
    ]
    return {"items": items, "total": len(items)}


@directory.get("/components/{code}/outputs/{output}/compatible-inputs")
def compatible_inputs(
    code: str,
    output: str,
    revision: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    """只列出当前采用组件中数据合同相等的输入端口。"""
    code = directory_key(Space.COMPONENT, code)
    definition = component(code, revision).definition
    source = next((item for item in definition.outputs if item.code == output), None)
    if source is None:
        raise LookupError("Component output was not found")
    items = [
        {
            "code": item.definition.code,
            "revision": item.definition.revision,
            "input": port.code,
        }
        for item in catalog().values()
        if item.available_for_new_design
        for port in item.definition.inputs
        if compatible(source.data_type, port.data_type)
    ]
    return {
        "source": {"code": code, "revision": definition.revision, "output": output},
        "items": items,
        "total": len(items),
    }


@directory.post("/compositions/validate")
def validate_composition(body: Composition) -> dict:
    """按准确端口及节点依赖编译新组合。"""
    return compile_graph(body, adopted=True)


@directory.get("/component-packages/schema")
def component_manifest_schema() -> dict:
    """公布内置和供方组件包共同遵循的上传清单格式。"""
    return ComponentPackageManifest.model_json_schema()


@directory.get("/component-packages/port-types")
def component_package_port_types() -> ComponentPackagePortTypes:
    """列出候选文件制品可申报的已登记端口类型。"""
    items = registered_port_types()
    return ComponentPackagePortTypes(items=items, total=len(items))


@compatibility.post("/component-packages/validate", tags=["组件目录"])
def preflight_component(body: ComponentPackageManifest) -> ComponentPackageValidation:
    """校验候选清单和目录兼容性，返回候选摘要。"""
    return validate_manifest(body)


@research.post("/plans/validate")
def validate_plan(body: ResearchPlan, request: Request) -> dict:
    """检查完整方案，返回科学摘要和采集要求。"""
    compiled = compile_plan(body, adopted=True)
    definition = body.model_dump(mode="json")
    check_study_methods(definition, request.app.state.study_template_crop_engine)
    return {
        "plan_sha256": plan_sha256(body),
        "compiled": compiled,
        "collection_requirements": [
            requirement_payload(item) for item in body.collection_requirements
        ],
        **draft_frequency_fields(definition, request.app.state.collection_catalog),
    }


@research.post("/configurations/draft")
def configuration_draft(body: dict) -> dict:
    """生成可携带和校验的未完成草稿文件。"""
    return draft_file(body)


@research.post("/configurations/check")
def configuration_check(body: dict, request: Request) -> dict:
    """检查草稿完整性和科学合同，返回可定位问题。"""
    return inspect_configuration(body, request.app.state.study_template_crop_engine, request.app.state.collection_catalog)


@research.post("/definitions/inspect", response_model=ResearchInspection)
def inspect_research_definition(body: dict) -> ResearchInspection:
    """为编辑中的研究返回统一事实，不持久化也不检查实际取数。"""
    return inspect_definition(body)


@research.post("/configurations/import")
def configuration_import(body: dict) -> dict:
    """校验文件摘要，按准确版本读入历史配置。"""
    return load_configuration(body)


@research.post("/field-selections/resolve")
def resolve_fields(
    body: FieldSelectionQuery, request: Request, owner: Principal
) -> dict:
    """从业务端解析当前主体有权选择的地块和点位。"""
    return request.app.state.gateway.resolve(owner, body).model_dump(mode="json")


@research.post(
    "/design-drafts", status_code=201, responses={
        200: {**FREQUENCY_RESPONSE[200], "description": "创建重放"},
        201: {"content": {"application/json": {"schema": FREQUENCY_SCHEMA}}},
    }
)
def create_draft(
    body: dict,
    request: Request,
    response: Response,
    owner: Principal,
    service: DesignService,
    key: RequestKey,
    version_name: VersionName = None,
) -> dict:
    """幂等创建私有草稿。"""
    value, created = service.create(owner, key, body, version_name=version_name)
    response.status_code = 201 if created else 200
    return {**value, **draft_frequency_fields(value["configuration"]["definition"], request.app.state.collection_catalog)}


@research.get("/design-drafts")
def list_drafts(owner: Principal, service: DesignService) -> dict:
    """列出当前主体可见的草稿。"""
    return {"items": service.list_drafts(owner)}


@research.post("/design-saves", response_model=DesignReference)
def save_design_reference(
    body: DesignSave, owner: Principal, service: DesignService,
    request_id: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> dict:
    """原子保存完整配置并返回供业务关联采用的准确回执。"""
    return service.save_reference(owner, request_id, body)


@research.get("/design-saves/{request_id}", response_model=DesignReference)
def get_save_receipt(request_id: UUID, owner: Principal, service: DesignService) -> dict:
    """响应丢失或业务登记失败时，按原请求查询已提交保存结果。"""
    return service.save_receipt(owner, request_id)


@research.get("/design-drafts/{design_id}")
def get_draft(design_id: UUID, request: Request, owner: Principal, service: DesignService) -> dict:
    """按原身份重开私有草稿。"""
    result = service.read(owner, design_id)
    definition = result["configuration"]["definition"]
    return {**result, "inspection": inspect_definition(definition).model_dump(mode="json"),
            **draft_frequency_fields(definition, request.app.state.collection_catalog)}


@research.put("/design-drafts/{design_id}")
def update_draft(
    design_id: UUID, body: SaveDraft, request: Request, owner: Principal, service: DesignService
) -> dict:
    """核对修订后保存草稿。"""
    result = service.save(owner, design_id, body.expected_revision, body.configuration, version_name=body.version_name,
                          replace_candidate="version_name" in body.model_fields_set)
    return {**result, **draft_frequency_fields(result["configuration"]["definition"], request.app.state.collection_catalog)}


@research.post("/design-drafts/{design_id}/check", responses=FREQUENCY_RESPONSE)
def check_saved_draft(
    design_id: UUID, request: Request, owner: Principal, service: DesignService
) -> dict:
    """使用与配置检查相同的规则检查已保存草稿。"""
    return inspect_configuration(service.read(owner, design_id)["configuration"],
                                 request.app.state.study_template_crop_engine, request.app.state.collection_catalog)


@research.post("/design-drafts/{design_id}/publish")
def publish_draft(
    design_id: UUID, body: PublishDraft, owner: Principal, service: DesignService
) -> dict:
    """发布当前草稿修订。"""
    return service.publish(owner, design_id, body.expected_revision)


@research.get("/design-drafts/{design_id}/versions")
def list_applicable_versions(design_id: UUID, owner: Principal, service: DesignService) -> dict:
    """按方案读取供应用选择的准确版本。"""
    return {"items": service.versions(owner, design_id)}


@research.get("/design-versions/{version_id}")
def get_design_version(version_id: UUID, owner: Principal, service: DesignService) -> dict:
    """按系统 UUID 回读准确版本名称、修订及冻结定义。"""
    return service.version(owner, version_id=version_id, include_dataset_snapshots=True)


@research.get("/design-versions/{version_id}/configuration")
def get_configuration(
    version_id: UUID, owner: Principal, service: DesignService
) -> dict:
    """导出准确发布版本的旧配置格式。"""
    return service.configuration(owner, version_id)


@research.post("/design-versions/{version_id}/drafts")
def open_version_draft(version_id: UUID, owner: Principal, service: DesignService, key: RequestKey) -> dict:
    """显式开启独立草稿，同一请求重放不会覆盖或重新开启编辑。"""
    return service.open_draft(owner, version_id, key)


@compatibility.post(
    "/designs", status_code=201, responses={200: {"description": "创建重放"}}
)
def create_design(
    body: DesignPublication,
    request: Request,
    response: Response,
    owner: Principal,
    service: DesignService,
    key: RequestKey,
) -> dict:
    """处理旧版直接创建方案首版。"""
    result, created = service.publish_direct(owner, body, key=key)
    response.status_code = 201 if created else 200
    return {**result, **draft_frequency_fields(result["definition"].get("research_plan", {}), request.app.state.collection_catalog)}


@compatibility.get("/designs/{design_id}")
def get_design(design_id: UUID, owner: Principal, service: DesignService) -> dict:
    """读取当前主体的最新发布方案。"""
    return service.version(owner, design_id=design_id, include_dataset_snapshots=True)


@compatibility.get("/designs")
def list_designs(
    owner: Principal,
    service: DesignService,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict:
    """分页读取当前用户已发布的方案。"""
    return service.list_published(owner, page, page_size)


@compatibility.get("/designs/{design_id}/versions")
def list_versions(design_id: UUID, owner: Principal, service: DesignService) -> dict:
    """列出准确方案的历史版本。"""
    items = service.versions(owner, design_id)
    return {"items": items, "total": len(items)}


@compatibility.get("/designs/{design_id}/versions/{revision}")
def get_version(
    design_id: UUID,
    revision: Annotated[int, Path(ge=1)],
    owner: Principal,
    service: DesignService,
) -> dict:
    """读取准确历史版本。"""
    return service.version(owner, design_id=design_id, revision=revision, include_dataset_snapshots=True)


@compatibility.post(
    "/designs/{design_id}/versions",
    status_code=201,
    responses={200: {"description": "发布重放"}},
)
def publish_version(
    design_id: UUID,
    body: DesignPublication,
    response: Response,
    owner: Principal,
    service: DesignService,
) -> dict:
    """处理旧版直接追加准确方案版本。"""
    value, created = service.publish_direct(owner, body, design_id=design_id)
    response.status_code = 201 if created else 200
    return value
