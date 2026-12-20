# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 14:53
# @Author  : Codex
# @File    : collection_catalog.py
"""按准确指标和来源查找采集项，生成只读的采样计划预览。"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from functools import lru_cache
from importlib.resources import files
import json
from typing import Annotated, Literal

from jsonschema import Draft202012Validator
from pydantic import Field, model_validator

from .contracts.model_center.components import Code, Contract
from .contracts.platform_codes import FORM_REVISIONS, ITEM_REVISIONS, Space, indicator_number, platform_code
from .contracts.research.catalog_bindings import CatalogBinding
from .contracts.research.collection_settings import CollectionItemReference, PlannedCollectionItem
from .contracts.research.plans import CollectionMethod, sampling_points_required
from .contracts.research.variables import Finite, UnitKind
from .input_taxonomy import category_names
from .crop_growth_stages import read_crop_growth_stages
from .system_inputs import input_catalog, resolve_input
from .collection_archives import archive_item, archive_profile, current_manual_routes, select_archive_rows
from .contracts.identifiers import identity_sha256


CatalogKey = Annotated[str, Field(min_length=1, max_length=128)]
Selectors = Annotated[dict[Code, Annotated[str, Field(min_length=1, max_length=128)]], Field(max_length=16)]
AutomaticSamplingFlag = Annotated[bool, Field(description="采样计划是否显示为自动。仅第三方数据为 true。")]
POTATO_FIELD_SUMMARIES = frozenset({
    "sampling_indicator:canopy_cover@1.0.0", "sampling_indicator:tuber_dm_kg_ha@1.0.0",
})
POTATO_TUBER_SAMPLE = "sampling_indicator:tuber_dm_kg_ha@1.1.0"
IssueCode = Literal[
    "unknown_indicator", "unsupported_category", "conflicting_source_selectors",
    "missing_source_selectors", "invalid_source_selectors", "source_binding_changed",
    "no_mapping_for_crop", "no_exact_mapping", "ambiguous_mapping",
]


class IndicatorSelection(Contract):
    """采用现有系统输入目录的准确键及已选择的取数属性。"""

    key: CatalogKey
    selectors: Selectors | None = None
    source_binding: CatalogBinding | None = None


class CollectionResolutionRequest(Contract):
    """在确定的作物范围内预览多项外部观测。"""

    crop_code: Code
    indicators: Annotated[tuple[IndicatorSelection, ...], Field(min_length=1, max_length=100)]
    item_refs: Annotated[tuple[CollectionItemReference, ...] | None, Field(max_length=100)] = None

    @model_validator(mode="after")
    def unique_item_refs(self):
        """准确引用只出现一次，空集合不等于改用默认目录。"""
        if self.item_refs is not None and len({(row.item_code, row.item_version) for row in self.item_refs}) != len(self.item_refs):
            raise ValueError("Collection item references must be unique")
        return self


class CollectionArchive(Contract):
    """作业类别与受控实体归档的只读描述，不代表已完成数据采集。"""

    profile_code: str
    profile_name: str
    process: str
    sampling_impact: str
    storage_table: str
    contract_sha256: str


class CollectionIndicator(Contract):
    """采集项内的实际指标字段或明确的待补字段。"""

    key: str
    code: str
    name: str
    unit: str
    unit_kind: Literal["point", "plant", "quadrat", "field_season"]
    source_binding: CatalogBinding
    field_code: str | None = None
    proposed_field_code: str | None = None
    mapping_kind: Literal["direct", "derived"]
    planning_status: Literal["field_missing", "pending_review", "selectable"]
    source_channel_available: bool
    temporal_support: str | None = None


class CollectionItem(Contract):
    """采集项的公开业务身份与准确表单版本。"""

    item_code: str
    item_version: str
    display_name: str
    collection_kind: Literal["manual", "weather", "soil", "satellite"]
    is_automatic: AutomaticSamplingFlag
    crop_code: str | None = None
    form_code: str
    form_version: str
    state: Literal["draft", "published"]
    archive: CollectionArchive | None = None
    current_for_new_plan: bool = True
    independent_item_refs: tuple["CollectionItemReference", ...] = ()


class CollectionValueRange(Contract):
    """指标科学定义已经登记的闭区间边界。"""

    minimum: Finite | None = None
    maximum: Finite | None = None


class CollectionStandard(Contract):
    """该指标字段关联的准确目录及测量规程。"""

    key: str
    platform_code: int
    unit_kind: UnitKind
    requires_sampling_points: bool
    source_code: str | None
    method: CollectionMethod
    valid_range: CollectionValueRange
    applicable_for_new_plan: bool


class ListedCollectionIndicator(Contract):
    """业务表单里可展示的一个观测字段或计算结果。"""

    field_code: str
    platform_code: int
    unit_platform_code: int
    name: str
    unit_code: str
    unit_label: str
    observation_scales: tuple[UnitKind, ...]
    read_only: bool
    validation_schema: dict[str, object]
    standard_status: Literal["registered", "pending_definition", "requires_review"]
    standards: tuple[CollectionStandard, ...]


class ListedCollectionItem(CollectionItem):
    """目录以采集项为首层，展开即可获取指标及校验。"""

    platform_code: int
    platform_revision: int
    form_platform_code: int
    form_revision: int
    profile_platform_code: int | None = None
    requires_tuber_formation: bool | None = None
    indicator_count: int
    indicators: tuple[ListedCollectionIndicator, ...]
    form_validation_rules: tuple[dict[str, object], ...]


class ResolvedCollectionItem(CollectionItem):
    """采样预览仅包含当前研究实际匹配的指标。"""

    indicators: tuple[CollectionIndicator, ...]
    requires_sampling_points: Annotated[bool, Field(description="本次选中的指标是否需要选择业务采样点。")]
    legacy_field_scope: bool = False
    requires_tuber_formation: bool = False


class CollectionCategory(Contract):
    """同一业务采集分类下的目录项。"""

    code: Literal["manual", "third_party"]
    name: str
    is_automatic: AutomaticSamplingFlag
    items: tuple[ResolvedCollectionItem, ...]


class CollectionSourceCategory(Contract):
    """指标库一级分类及其在采样计划中的显示标识。"""

    code: str
    name: str
    is_automatic: AutomaticSamplingFlag


class CollectionDirectory(Contract):
    """全局采集项目录。"""

    items: tuple[ListedCollectionItem, ...]
    source_categories: tuple[CollectionSourceCategory, ...]


class UnresolvedIndicator(Contract):
    """一条无法唯一归组的指标及可处理原因。"""

    key: str
    reason: IssueCode
    selectors: dict[str, str]
    missing_selectors: tuple[str, ...] = ()
    is_automatic: AutomaticSamplingFlag | None = None


class CollectionResolution(Contract):
    """归组后的采集项和每条未解析的指标。"""

    categories: tuple[CollectionCategory, ...]
    unresolved: tuple[UnresolvedIndicator, ...]
    source_categories: tuple[CollectionSourceCategory, ...]


@lru_cache(maxsize=1)
def crop_types() -> dict:
    """投影已核对的 MLGrowth 作物代码，保留已采用方案所用目录依据。"""
    return json.loads(files("modarchitect.contracts").joinpath("crop-types-20261124.json").read_text(encoding="utf-8"))


def configured_items(definition: dict):
    """按持久化的方案模式选择唯一的采集项版本清单。"""
    if definition.get("design_mode") == "observations":
        return (definition.get("dataset_policy") or {}).get("item_refs")
    return definition.get("collection_plan")


def plan_item_refs(definition: dict) -> tuple[CollectionItemReference, ...] | None:
    """投影已确认准确项，不因旧定义缺作物或默认字段而改变历史合同。"""
    configured = configured_items(definition)
    return tuple(CollectionItemReference(item_code=row["item_code"], item_version=row["item_version"])
                 for row in configured) if configured is not None else None


def plan_selection(definition: dict) -> CollectionResolutionRequest | None:
    """从正式方案的准确来源取归组键，平台待接入来源保留在方案中。"""
    crop = definition.get("crop_code")
    if crop not in {item["crop_code"] for item in crop_types()["items"]}:
        raise ValueError("Research crop is not registered: %s" % crop)
    indicators = []
    for requirement in definition.get("collection_requirements", ()):
        binding = requirement.get("catalog_binding")
        if requirement["source"] not in {"manual", "third_party"}:
            continue
        if binding is None:
            raise ValueError("Bind indicator %s to the catalog before confirming the selected crop" % requirement["variable_code"])
        entry = resolve_input(binding, requirement["method"])
        indicators.append(IndicatorSelection(key=entry["key"], source_binding=binding))
    return CollectionResolutionRequest(crop_code=crop, indicators=tuple(indicators),
        item_refs=plan_item_refs(definition)) if indicators else None


def validate_collection_locations(catalog, definition: dict, assignments) -> None:
    """按本次准确指标解析逐采集项位置要求，不能凭全局一个点满足所有项。"""
    selection = plan_selection(definition)
    if selection is None:
        raise ValueError("Research has no supported collection indicators")
    resolved = resolve_collection_items(catalog.read(row.key for row in selection.indicators), selection)
    if resolved.unresolved:
        raise ValueError("Collection location assignment has unresolved indicators")
    enabled = {(row["item_code"], row["item_version"]) for row in configured_items(definition) or () if row.get("enabled", True)}
    expected = {(item.item_code, item.item_version): item.requires_sampling_points
                for category in resolved.categories for item in category.items if (item.item_code, item.item_version) in enabled}
    actual = {(row.item_code, row.item_version): row for row in assignments}
    if actual.keys() != expected.keys():
        raise ValueError("Assign locations to every enabled exact collection item")
    if any(bool(actual[key].point_refs) != required for key, required in expected.items()):
        raise ValueError("Point collection items require assigned locations; whole-field items must use the field geometry")
    automatic = {(item.item_code, item.item_version) for category in resolved.categories for item in category.items if item.is_automatic}
    if any(row.collectors for key, row in actual.items() if key in automatic):
        raise ValueError("Automatic collection items do not accept manual collectors")


def check_plan_items(rows: list[Mapping], selection: CollectionResolutionRequest | None, configured: list | tuple, *,
                     reference_schedule: bool = False, observations: bool = False) -> None:
    """核对准确来源，只有旧方案还要核对排期。"""
    actual = {(item["item_code"], item["item_version"]) for item in configured}
    expected = {}
    if selection is not None:
        available = {(row["item_code"], row["item_version"]) for row in rows
                     if row["state"] != "retired" and row["crop_code"] in {None, selection.crop_code}}
        if not actual <= available:
            raise ValueError("Collection plan differs from the selected crop and indicators; confirm it again")
        selection = selection.model_copy(update={"item_refs": plan_item_refs({"collection_plan": configured})})
        result = resolve_collection_items(rows, selection)
        if result.unresolved:
            issue = result.unresolved[0]
            raise ValueError("Indicator %s is unavailable for %s (%s)" % (issue.key, selection.crop_code, issue.reason))
        expected = {(item.item_code, item.item_version): item for category in result.categories for item in category.items}
    if len(actual) != len(configured) or expected.keys() != actual:
        raise ValueError("Collection plan differs from the selected crop and indicators; confirm it again")
    if observations:
        if any(not item.current_for_new_plan for item in expected.values()):
            raise ValueError("Observation design requires current collection items")
        return
    settings = [PlannedCollectionItem.model_validate(item) for item in configured]
    stages = None
    for setting in settings:
        item = expected[setting.item_code, setting.item_version]
        if not item.is_automatic:
            setting.validate_fixed_schedule()
            if item.archive is not None and setting.completion_window is None:
                raise ValueError("Structured manual collection requires an all-day completion window")
        period = setting.growth_stages
        if item.legacy_field_scope and (setting.execution_window or period):
            raise ValueError("Potato field sampling requires point canopy cover and quadrat tuber dry matter; adopt the site observation versions")
        if setting.enabled and item.requires_tuber_formation and period is not None and period.mode == "all":
            raise ValueError("Potato tuber dry matter requires an approved tuber formation stage")
        if period is None or period.mode == "all":
            continue
        if item.is_automatic and not reference_schedule:
            raise ValueError("Automatic collection does not yet support verified growth-stage windows")
        if stages is None:
            stages = read_crop_growth_stages(selection.crop_code)
        if stages.status != "approved" or period.template_sha256 != stages.template_sha256:
            raise ValueError("Approved MLGrowth growth stages are unavailable or changed; confirm them again")
        allowed = stages.potato_tuber_formation_codes if item.requires_tuber_formation else {stage.code for stage in stages.items}
        if not set(period.stage_codes).issubset(allowed):
            raise ValueError("Selected growth stages are not applicable to this crop and collection item")


def _is_automatic(category: str) -> bool:
    """第三方数据在采样计划中显示为自动。"""
    return category == "third_party"


def _source_categories() -> tuple[CollectionSourceCategory, ...]:
    """为两个接口提供同一个完整的来源分类视图。"""
    return tuple(
        CollectionSourceCategory(code=code, name=name, is_automatic=_is_automatic(code))
        for code, name in category_names().items()
    )


def _archive_view(row: Mapping) -> CollectionArchive | None:
    """仅展示随包准确项声明的归档类别，路由不来自请求或任意目录字符串。"""
    item = archive_item(row["item_code"], row["item_version"])
    if item is None:
        return None
    profile = archive_profile(item["profile_code"])
    return CollectionArchive(profile_code=profile["code"], profile_name=profile["name"], process=profile["process"],
        sampling_impact=profile["sampling_impact"],
        storage_table=current_manual_routes().get((item["item_code"], item["item_version"]), profile["storage_table"]),
        contract_sha256=identity_sha256({"item": item, "profile": profile}))


def _items(rows: Iterable[Mapping], crop_code: str | None) -> dict[tuple[str, str], CollectionItem]:
    """从一次数据库读取中提取当前版本，选择作物时仅保留适用项。"""
    stored_fields = CollectionItem.model_fields.keys() - {"is_automatic", "archive", "current_for_new_plan", "independent_item_refs"}
    current = current_manual_routes()
    items = {
        (row["item_code"], row["item_version"]): CollectionItem(
            **{field: row[field] for field in stored_fields},
            is_automatic=_is_automatic("manual" if row["collection_kind"] == "manual" else "third_party"),
            archive=_archive_view(row),
            independent_item_refs=tuple(CollectionItemReference(**ref) for ref in
                (archive_item(row["item_code"], row["item_version"]) or {}).get("replaces", [])),
            current_for_new_plan=archive_item(row["item_code"], row["item_version"]) is None
                or row["collection_kind"] != "manual" or (row["item_code"], row["item_version"]) in current,
        )
        for row in rows
    }
    if crop_code is None:
        return items
    if crop_code not in {item["crop_code"] for item in crop_types()["items"]}:
        raise ValueError("Crop code is not in the collection catalog")
    return {key: item for key, item in items.items() if item.crop_code in {crop_code, None}}


def _categories(items: Iterable[ResolvedCollectionItem]) -> tuple[CollectionCategory, ...]:
    """以固定业务分类顺序展示实际非空采集项。"""
    manual, third_party = [], []
    for item in items:
        (manual if item.collection_kind == "manual" else third_party).append(item)
    return tuple(
        CollectionCategory(code=code, name=name, is_automatic=_is_automatic(code), items=tuple(members))
        for code, name, members in (
            ("manual", "人工采集", manual), ("third_party", "第三方平台采集", third_party),
        )
        if members
    )


def _item_identity(row: Mapping) -> tuple[str, str]:
    """从同一目录读取中定位一个准确采集项版本。"""
    return row["item_code"], row["item_version"]


def _exact_relation(row: Mapping, unit_kind: str, source: CatalogBinding) -> bool:
    """核对同一套来源版本、摘要及科学尺度。"""
    return (
        row["source_kind"], row["source_code"], row["source_version"], row["source_sha256"], row["unit_kind"]
    ) == (source.kind, source.code, source.definition_version, source.contract_sha256, unit_kind)


def _standards(rows: list[Mapping], entries: dict) -> tuple[CollectionStandard, ...]:
    """从指标库回读可核验的测量规程及有效范围，保持原始科学口径。"""
    standards = []
    for row in rows:
        entry = entries.get(row["catalog_key"])
        if entry is None or row["unit_code"] != entry["variable"]["unit"]:
            continue
        source = CatalogBinding.model_validate(entry["source"]["binding"])
        if not _exact_relation(row, entry["unit_kind"], source):
            continue
        variable = entry["variable"]
        standards.append(CollectionStandard(
            platform_code=indicator_number(entry["key"]),
            key=entry["key"], unit_kind=row["unit_kind"], requires_sampling_points=entry["requires_sampling_points"],
            source_code=source.source_system,
            method=entry["source"]["method"], valid_range=CollectionValueRange(
                minimum=variable["minimum"], maximum=variable["maximum"],
            ),
            applicable_for_new_plan=row["eligible_for_new_plan"] and entry["selectable"],
        ))
    return tuple(standards)


def _listed_indicator(rows: list[Mapping], entries: dict) -> ListedCollectionIndicator:
    """将某一表单字段的录入约束及已登记标准汇总为一条指标。"""
    first = rows[0]
    standards = _standards(rows, entries)
    status = "registered" if standards else (
        "requires_review" if any(row["catalog_key"] for row in rows) else "pending_definition"
    )
    return ListedCollectionIndicator(
        platform_code=platform_code(Space.FIELD, first["item_code"] + "/" + first["field_code"]),
        unit_platform_code=platform_code(Space.UNIT, first["unit_code"]),
        field_code=first["field_code"], name=first["field_label"], unit_code=first["unit_code"],
        unit_label=first["unit_label"], observation_scales=first["observation_scales"],
        read_only=first["read_only"], validation_schema=first["validation_schema"],
        standard_status=status, standards=standards,
    )


def collection_directory(rows: list[Mapping], crop_code: str | None) -> CollectionDirectory:
    """返回采集项和指标字段，不把证据、配置或多来源重复行计入指标数。"""
    rows = select_archive_rows(rows)
    items = _items(rows, crop_code)
    entries = {entry["key"]: entry for entry in input_catalog()["items"]}
    grouped_fields = defaultdict(lambda: defaultdict(list))
    form_rules = {}
    for row in rows:
        key = _item_identity(row)
        form_rules[key] = row["validation_rules"]
        if row["field_code"] is not None:
            grouped_fields[key][row["field_code"]].append(row)
    return CollectionDirectory(
        items=tuple(
            ListedCollectionItem(
                platform_code=platform_code(Space.ITEM, item.item_code),
                platform_revision=ITEM_REVISIONS[item.item_version],
                form_platform_code=platform_code(Space.FORM, item.form_code),
                form_revision=FORM_REVISIONS[item.form_version],
                profile_platform_code=platform_code(Space.PROFILE, item.archive.profile_code) if item.archive else None,
                **item.model_dump(), indicator_count=len(grouped_fields[key]), form_validation_rules=form_rules[key],
                requires_tuber_formation=True if item.crop_code == "potato" and any(
                    row["catalog_key"] == POTATO_TUBER_SAMPLE for group in grouped_fields[key].values() for row in group
                ) else None,
                indicators=tuple(_listed_indicator(group, entries) for group in grouped_fields[key].values()),
            )
            for key, item in items.items()
        ),
        source_categories=_source_categories(),
    )


def _source(
    selected: IndicatorSelection, entry: dict | None,
) -> CatalogBinding | UnresolvedIndicator:
    """沿用目录的准确来源和属性合同，保留可诊断的选择缺口。"""
    supplied = selected.source_binding
    selectors = supplied.selectors if supplied else selected.selectors or {}
    issue = {"key": selected.key, "selectors": selectors}
    if entry is None:
        return UnresolvedIndicator(**issue, reason="unknown_indicator")
    issue["is_automatic"] = _is_automatic(entry["category"])
    if entry["category"] not in {"manual", "third_party"}:
        return UnresolvedIndicator(**issue, reason="unsupported_category")
    if supplied and selected.selectors is not None and selected.selectors != selectors:
        return UnresolvedIndicator(**issue, reason="conflicting_source_selectors")

    source = entry["source"]
    binding = CatalogBinding.model_validate({**source["binding"], "selectors": selectors})
    if supplied is not None and supplied != binding:
        return UnresolvedIndicator(**issue, reason="source_binding_changed")

    schema = source["selection_schema"]
    missing = tuple(sorted(set(schema["required"]) - selectors.keys()))
    if missing:
        return UnresolvedIndicator(**issue, reason="missing_source_selectors", missing_selectors=missing)
    if not Draft202012Validator(schema).is_valid(selectors):
        return UnresolvedIndicator(**issue, reason="invalid_source_selectors")
    return binding


def _match(
    rows: list[Mapping], unit_kind: str, source: CatalogBinding,
) -> Mapping | IssueCode:
    """只采用准确来源和尺度唯一的关系，优先选择已审核发布的版本。"""
    if not rows:
        return "no_mapping_for_crop"
    matching = [row for row in rows if _exact_relation(row, unit_kind, source)]
    if not matching:
        return "no_exact_mapping"
    candidates = [row for row in matching if row["eligible_for_new_plan"]] or matching
    return candidates[0] if len(candidates) == 1 else "ambiguous_mapping"


def resolve_collection_items(
    rows: list[Mapping], request: CollectionResolutionRequest,
) -> CollectionResolution:
    """为当前作物查找准确指标关系，保留未匹配项和同一指标的不同取数属性。"""
    refs = [row.model_dump() for row in request.item_refs] if request.item_refs is not None else None
    rows = select_archive_rows(rows, refs)
    items = _items(rows, request.crop_code)
    entries = {entry["key"]: entry for entry in input_catalog()["items"]}
    by_indicator = defaultdict(list)
    for row in rows:
        if row["catalog_key"] and (row["item_code"], row["item_version"]) in items:
            by_indicator[row["catalog_key"]].append(row)

    matched = defaultdict(list)
    unresolved = []
    seen = set()
    for selection in request.indicators:
        entry = entries.get(selection.key)
        source = _source(selection, entry)
        if isinstance(source, UnresolvedIndicator):
            unresolved.append(source)
            continue
        identity = (selection.key, tuple(sorted(source.selectors.items())))
        if identity in seen:
            continue
        seen.add(identity)
        row = _match(by_indicator[selection.key], entry["unit_kind"], source)
        if isinstance(row, str):
            unresolved.append(UnresolvedIndicator(
                key=selection.key, reason=row, selectors=source.selectors,
                is_automatic=_is_automatic(entry["category"]),
            ))
            continue

        variable = entry["variable"]
        status = "field_missing" if row["field_code"] is None else (
            "selectable" if row["eligible_for_new_plan"] else "pending_review"
        )
        matched[row["item_code"], row["item_version"]].append(
            CollectionIndicator(
                key=selection.key, code=variable["code"], name=variable["name"], unit=variable["unit"],
                unit_kind=row["unit_kind"], source_binding=source, field_code=row["field_code"],
                proposed_field_code=row["proposed_field_code"], mapping_kind=row["mapping_kind"],
                planning_status=status, source_channel_available=entry["execution"]["available"],
                    temporal_support=((entry.get("source") or {}).get("definition") or {}).get("support", {}).get("temporal_support"),
            )
        )

    return CollectionResolution(
        categories=_categories(
            ResolvedCollectionItem(
                **item.model_dump(), indicators=tuple(matched[key]),
                requires_sampling_points=any(sampling_points_required(indicator.unit_kind) for indicator in matched[key]),
                legacy_field_scope=request.crop_code == "potato" and any(indicator.key in POTATO_FIELD_SUMMARIES for indicator in matched[key]),
                requires_tuber_formation=request.crop_code == "potato" and any(indicator.key == POTATO_TUBER_SAMPLE for indicator in matched[key]),
            )
            for key, item in items.items() if key in matched
        ),
        unresolved=tuple(unresolved),
        source_categories=_source_categories(),
    )
