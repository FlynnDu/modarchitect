# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 16:09
# @Author  : Codex
# @File    : designs.py
"""编排私有草稿与方案版本，协调业务核权、合同和短事务。"""

import os
from collections.abc import Mapping
from datetime import date
from uuid import UUID

from .read_context import request_read

from .business import BusinessGateway, check_sampling
from .inspection import inspect_definition
from .catalog import catalog
from .contracts.enterprise.identity import EnterpriseAccessError, VerifiedPrincipal
from .contracts.identifiers import identity_sha256
from .contracts.model_center.components import Composition, DesignPublication
from .contracts.research.drafts import draft_file, import_draft
from .contracts.research.design_saves import DesignSave
from .contracts.research.plan_file import export_plan, plan_payload
from .collection_catalog import (
    CollectionResolutionRequest, IndicatorSelection, check_plan_items, configured_items, plan_selection, resolve_collection_items,
)
from .contracts.research.collection_settings import PlannedCollectionItem
from .persistence.collection_catalog_store import CollectionCatalogStore
from .contracts.research.plans import ResearchPlan
from .persistence.design_store import DesignConflict, DesignStore, DesignTransaction
from .persistence import design_save_store
from .study_templates import check_study_crop, check_study_methods, check_template_adoption
from .validation import compile_graph, compile_plan, validate_submission
from .system_inputs import resolve_input, validate_input_bindings, validate_input_adoption
from .contracts.research.business_context import bind_business_context
from .crop_varieties import check_plan_variety


def draft_view(row: Mapping) -> dict:
    """输出当前草稿及已分配版本，验证存储的摘要。"""
    configuration = row["configuration_json"]
    if identity_sha256(configuration) != row["configuration_sha256"]:
        raise DesignConflict("Persisted research draft checksum differs")
    return {
        "design_id": row["design_id"],
        "draft_id": row["draft_id"],
        "draft_state": "published" if row["published_version_id"] is not None else "draft",
        "base_version_id": row["base_version_id"],
        "published_version_id": row["published_version_id"],
        "revision": row["revision"],
        "version_name": row["version_name"],
        "configuration": configuration,
        "configuration_sha256": row["configuration_sha256"],
        "updated_at": row["updated_at"],
    }


def _version_summary(row: Mapping) -> dict:
    """验证冻结摘要，输出可用于回读准确版本的索引。"""
    definition = row["contract_json"]
    if (
        identity_sha256(definition) != row["contract_sha256"]
        or definition["revision"] != row["revision"]
    ):
        raise DesignConflict("Persisted research version checksum or revision differs")
    return {
        "design_version_id": row["design_version_id"],
        "version_name": row["version_name"],
        "revision": row["revision"],
        "contract_sha256": row["contract_sha256"],
        "published_at": row["created_at"],
    }


def _version_view(tx: DesignTransaction, row: Mapping) -> dict:
    """校验准确版本及节点绑定，返回冻结定义和可解释的组合。"""
    summary = _version_summary(row)
    definition = row["contract_json"]
    composition = Composition.model_validate(definition["composition"])
    plan = compile_graph(composition)
    frozen = tx.version_bindings(row["design_version_id"])
    expected = {
        node.code: (
            node.component.code,
            node.component.revision,
            catalog()[node.component.code, node.component.revision].contract_sha256,
        )
        for node in composition.nodes
    }
    if frozen != expected:
        raise DesignConflict("Persisted research component bindings differ")
    if "report_plan" in definition:
        plan["report_plan"] = definition["report_plan"]
    return {
        **summary,
        "design_id": row["design_id"],
        "definition": definition,
        "plan": plan,
        "inspection": inspect_definition(definition["research_plan"]).model_dump(mode="json")
        if definition.get("research_plan") is not None else None,
    }


def _append(
    tx: DesignTransaction,
    design_id: UUID,
    publication: DesignPublication,
    latest: Mapping | None,
    *,
    version_name: str | None = None,
) -> tuple[dict, bool]:
    """冻结下一版，完全相同的旧请求重放返回原版。"""
    if latest is not None and publication.revision <= latest["revision"]:
        existing = tx.get_version(design_id=design_id, revision=publication.revision)
        if existing["contract_sha256"] != identity_sha256(
            publication.publication_payload()
        ):
            raise DesignConflict("Published research design version has changed")
        return _version_view(tx, existing), False
    if publication.revision != (latest["revision"] if latest is not None else 0) + 1:
        raise DesignConflict("Research design revision must be the next version")
    digests = {key: entry.contract_sha256 for key, entry in catalog().items()}
    return _version_view(tx, tx.append_version(design_id, publication, digests, version_name=version_name)), True


class ResearchDesigns:
    """使用已验证主体处理同一套草稿与发布规则。"""

    def __init__(self, store: DesignStore, gateway: BusinessGateway):
        """注入持久化和业务选地适配。"""
        self.store = store
        self.gateway = gateway

    def prepare_draft(self, principal: VerifiedPrincipal, configuration: dict, *, check_selection: bool = True,
                      require_collection_plan: bool = False) -> dict:
        """集中核验草稿合同和采集授权，允许调用方在短事务中保存关联数据。"""
        configuration = import_draft(configuration)
        definition = configuration["definition"]
        bind_business_context(definition, None, principal)
        validate_input_bindings(definition)
        self.check_collection_plan(definition, required=require_collection_plan)
        if check_selection:
            check_sampling(self.gateway, principal, definition)
        return configuration

    def check_collection_plan(self, definition: dict, *, required: bool = True) -> None:
        """正式保存和发布共享作物及采集项版本核验。"""
        if "design_mode" in definition or "dataset_policy" in definition or "cleaning_spec" in definition:
            ResearchPlan.model_validate(definition)
        check_study_crop(definition, self.store.engine)
        configured = configured_items(definition)
        if not required and configured is None:
            return
        if definition.get("crop_code") is None:
            if configured is not None:
                raise ValueError("A collection plan requires a study crop")
            return
        selection = plan_selection(definition)
        observations = definition.get("design_mode") == "observations"
        if observations and os.getenv("MODARCHITECT_OBSERVATION_DESIGNS") == "0":
            raise EnterpriseAccessError("Observation design writes are disabled")
        rows = CollectionCatalogStore(self.store.engine).read(item.key for item in selection.indicators) if selection else []
        if not isinstance(configured, (list, tuple)):
            raise ValueError("Confirm the collection plan for the selected study crop")
        check_plan_items(rows, selection, configured, reference_schedule=definition.get("observation_windows") is not None,
                         observations=observations)

    def check_source_collection_window(self, definition: dict, requirements: tuple[str, ...],
                                       start: date, end: date, *, context: dict | None = None,
                                       output_date: date | None = None) -> None:
        """按确切采集项限制第三方手动、实例与日程取数的业务日。"""
        # 输出日期只由服务端日批次传入；客户端取数API不能自报扩大历史范围。
        if output_date is not None:
            from .data_requirements import background_window_covers

            if not background_window_covers(definition, requirements, start, end, output_date):
                raise ValueError("Source acquisition exceeds the exact component background-data window")
            start = end = output_date
        if definition.get("observation_windows") is not None:
            from .collection_schedule import annual_windows

            if annual_windows(definition["observation_windows"], start, end) != [(start, end)]:
                raise ValueError("Source acquisition is outside the shared observation windows")
        settings = {(rule["item_code"], rule["item_version"]): rule for rule in definition.get("collection_plan") or ()}
        if definition.get("observation_windows") is None and not any(rule.get("execution_window") or rule.get("enabled") is False for rule in settings.values()):
            return
        indicators = tuple(
            IndicatorSelection(key=resolve_input(row["catalog_binding"], row["method"])["key"],
                               source_binding=row["catalog_binding"])
            for row in definition["collection_requirements"]
            if row["source"] == "third_party" and (not requirements or row["code"] in requirements)
        )
        if not indicators:
            return
        selection = CollectionResolutionRequest(crop_code=definition["crop_code"], indicators=indicators)
        rows = CollectionCatalogStore(self.store.engine).read(item.key for item in indicators)
        result = resolve_collection_items([row for row in rows if (row["item_code"], row["item_version"]) in settings],
                                          selection)
        if result.unresolved:
            raise ValueError("Source collection differs from the frozen collection plan")
        for category in result.categories:
            for item in category.items:
                rule = PlannedCollectionItem.model_validate(settings[item.item_code, item.item_version])
                window = rule.execution_window
                if not rule.enabled or (window and not window.start_date <= start <= end <= window.end_date):
                    raise ValueError("Source acquisition is outside the enabled collection plan window for %s" % item.item_code)
                if definition.get("observation_windows") is not None:
                    from .collection_schedule import schedule_windows

                    valid = schedule_windows(definition, context or {}, rule.model_dump(mode="json"), start, end)
                    if valid["execution_windows"] != [{"start_date": start.isoformat(), "end_date": end.isoformat()}]:
                        raise ValueError("Source acquisition is outside the variety stage windows")

    def check_adoption(self, definition: dict, retained: dict | None = None, *, owner: VerifiedPrincipal) -> None:
        """共享模板、方法和输入来源采用的服务端规则。"""
        if retained and retained.get("design_mode") != definition.get("design_mode"):
            raise DesignConflict("Changing an existing research design mode requires a new design")
        check_template_adoption(definition, retained)
        check_plan_variety(definition, retained, owner)
        check_study_methods(definition, self.store.engine, retained)
        validate_input_adoption(definition, retained)

    def create(
        self, principal: VerifiedPrincipal, key: str, configuration: dict, *, version_name: str | None = None,
    ) -> tuple[dict, bool]:
        """核验合同及已有显式对象绑定后幂等创建或重开可复用草稿。"""
        configuration = import_draft(configuration)
        bind_business_context(configuration["definition"], None, principal)
        with self.store.transaction(principal) as tx:
            previous = tx.find_creation(key)
            if previous is not None:
                if (previous["initial_sha256"] != identity_sha256(configuration)
                        or previous["initial_version_name"] != version_name):
                    raise DesignConflict("Research draft creation content differs")
                # 准确旧请求只回读当前草稿，不将历史配置重新授予新写入资格。
                return draft_view(tx.get_draft(previous["design_id"])), False
        configuration = self.prepare_draft(principal, configuration)
        self.check_adoption(configuration["definition"], self.creation_definition(principal, key, configuration), owner=principal)
        with self.store.transaction(principal) as tx:
            row, created = tx.create_draft(key, configuration, version_name=version_name)
            return draft_view(row), created

    def creation_definition(self, principal: VerifiedPrincipal, key: str, configuration: dict) -> dict | None:
        """只有准确首次配置的幂等重放可以保留原采用资格。"""
        with self.store.transaction(principal) as tx:
            previous = tx.find_creation(key)
            if previous is not None and previous["initial_sha256"] == identity_sha256(configuration):
                return configuration["definition"]
        return None

    def read(self, principal: VerifiedPrincipal, design_id: UUID) -> dict:
        """按可信企业和主体读取草稿。"""
        with self.store.transaction(principal) as tx:
            draft = draft_view(tx.get_draft(design_id))
            latest = tx.latest_version(design_id)
            if latest is not None:
                draft["latest_version"] = {key: latest[key] for key in ("design_version_id", "version_name")}
            return draft

    def implementation_version(self, principal: VerifiedPrincipal, design_id: UUID, version_id: UUID | None = None) -> dict:
        """实施只从可访问保存方案解析准确发布版本，不能把草稿当成执行内容。"""
        if version_id is None:
            draft = self.read(principal, design_id)
            version_id = draft["published_version_id"] or (draft.get("latest_version") or {}).get("design_version_id")
            if version_id is None:
                raise ValueError("Publish the research plan before implementation")
        version = self.version(principal, version_id=version_id)
        if version["design_id"] != design_id or "research_plan" not in version["definition"]:
            raise LookupError("Published research plan was not found")
        return version

    def list_drafts(self, principal: VerifiedPrincipal, *, limit: int = 100, offset: int = 0) -> list[dict]:
        """列出当前主体的草稿。"""
        with self.store.transaction(principal) as tx:
            return [draft_view(row) for row in tx.list_drafts(limit=limit, offset=offset)]

    def save(
        self,
        principal: VerifiedPrincipal,
        design_id: UUID,
        revision: int,
        configuration: dict,
        *,
        version_name: str | None = None,
        replace_candidate: bool = False,
    ) -> dict:
        """保存前核验已有显式对象绑定，再用短事务更新指定修订。"""
        previous = self.read(principal, design_id)["configuration"]["definition"]
        configuration = self.prepare_draft(principal, configuration)
        self.check_adoption(configuration["definition"], previous, owner=principal)
        with self.store.transaction(principal) as tx:
            return draft_view(tx.save_draft(design_id, revision, configuration, version_name=version_name, replace_candidate=replace_candidate))

    def save_reference(self, principal: VerifiedPrincipal, request_id: UUID, body: DesignSave) -> dict:
        """完整方案与保存回执原子提交，业务登记重试不会再次写方案。"""
        request = body.model_dump(mode="json", exclude_none=True, exclude={"provider_name", "company_id", "version_name"})
        if "version_name" in body.model_fields_set:
            request["version"] = body.version_name
        digest = identity_sha256(request)
        with self.store.transaction(principal) as tx:
            previous = design_save_store.read_receipt(tx, request_id, digest)
            if previous is not None:
                return previous
        submitted = validate_submission(body.configuration)
        submitted = draft_file(bind_business_context(submitted["definition"], body.supplied_business_context(), principal))
        configuration = self.prepare_draft(principal, submitted, check_selection=False,
                                           require_collection_plan=True)
        previous_definition = self.read(principal, body.design_id)["configuration"]["definition"] if body.design_id else None
        self.check_adoption(configuration["definition"], previous_definition, owner=principal)
        with self.store.transaction(principal) as tx:
            design_save_store.lock_request(tx, request_id)
            previous = design_save_store.read_receipt(tx, request_id, digest)
            if previous is not None:
                return previous
            if body.design_id is None:
                draft, _ = tx.create_draft("design-save/" + str(request_id), configuration, version_name=body.version_name)
                if draft["configuration_sha256"] != identity_sha256(configuration):
                    raise DesignConflict("Design save creation identity is already occupied")
            else:
                draft = tx.save_draft(body.design_id, body.expected_revision, configuration, version_name=body.version_name,
                                      replace_candidate="version_name" in body.model_fields_set)
            return design_save_store.record_receipt(tx, request_id, digest, draft)

    def save_receipt(self, principal: VerifiedPrincipal, request_id: UUID) -> dict:
        """只返回本主体已提交结果，未知或其他主体请求不暴露存在性。"""
        with self.store.transaction(principal) as tx:
            value = design_save_store.read_receipt(tx, request_id)
            if value is None:
                raise LookupError("Design save request was not found")
            return value

    def publish(
        self, principal: VerifiedPrincipal, design_id: UUID, revision: int
    ) -> dict:
        """对当前草稿建立不可变版本，网络核权期间不持有数据库锁。"""
        with self.store.transaction(principal) as tx:
            snapshot = draft_view(tx.get_draft(design_id))
            if snapshot["revision"] != revision:
                raise DesignConflict("Research draft revision has changed")
            if snapshot["published_version_id"] is not None:
                return _version_view(tx, tx.get_version(version_id=snapshot["published_version_id"]))
            plan = ResearchPlan.model_validate(snapshot["configuration"]["definition"])
            definition = plan_payload(plan)
        compile_plan(plan, adopted=True, for_execution=False)
        self.check_collection_plan(definition)
        check_study_methods(definition, self.store.engine)
        # 通用方案在应用时绑定对象；历史显式绑定的范围仍须重新核权。
        if plan.sampling_selection is not None:
            check_sampling(self.gateway, principal, definition)
        with self.store.transaction(principal) as tx:
            tx.lock_design(design_id)
            current = tx.get_draft(design_id, lock=True)
            if (
                current["revision"] != revision
                or current["configuration_sha256"] != snapshot["configuration_sha256"]
            ):
                raise DesignConflict("Research draft revision has changed")
            if current["published_version_id"] is not None:
                return _version_view(tx, tx.get_version(version_id=current["published_version_id"]))
            latest = tx.latest_version(design_id)
            publication = DesignPublication(
                name=plan.name,
                composition=plan.composition,
                research_plan=definition,
                revision=(latest["revision"] if latest is not None else 0) + 1,
            )
            result, _ = _append(tx, design_id, publication, latest, version_name=snapshot["version_name"])
            tx.close_draft(current["draft_id"], result["design_version_id"])
            return result

    def open_draft(self, principal: VerifiedPrincipal, version_id: UUID, key: str) -> dict:
        """显式从准确正式版本开启独立草稿，保留同一个方案身份。"""
        with self.store.transaction(principal) as tx:
            version = tx.get_version(version_id=version_id)
            definition = _version_view(tx, version)["definition"].get("research_plan")
            if definition is None:
                raise DesignConflict("Published version has no editable research plan")
            tx.lock_design(version["design_id"])
            session = tx.open_draft(version, key, draft_file(definition))
            return {"design_id": session["design_id"], "draft_id": session["draft_id"],
                    "base_version_id": session["base_version_id"],
                    "revision": session["opened_revision"], "configuration_sha256": session["configuration_sha256"]}

    def publish_direct(
        self,
        principal: VerifiedPrincipal,
        publication: DesignPublication,
        *,
        key: str | None = None,
        design_id: UUID | None = None,
    ) -> tuple[dict, bool]:
        """兼容旧版直接发布入口，保留其准确发布载荷。"""
        if design_id is None and publication.revision != 1:
            raise DesignConflict("A new research design must start at revision one")
        with self.store.transaction(principal) as tx:
            previous = None
            if design_id is not None:
                latest = tx.latest_version(design_id)
                if latest is not None and publication.revision <= latest["revision"]:
                    previous = tx.get_version(design_id=design_id, revision=publication.revision)
            elif key is not None:
                previous = tx.find_published_creation(key)
            if previous is not None:
                if (previous["revision"] != publication.revision
                        or previous["contract_sha256"] != identity_sha256(publication.publication_payload())):
                    raise DesignConflict("Published research design version has changed")
                return _version_view(tx, previous), False
        if publication.research_plan is None:
            compile_graph(publication.composition, adopted=True)
        else:
            draft_file(publication.research_plan)
            plan = ResearchPlan.model_validate(publication.research_plan)
            compile_plan(plan, adopted=True)
            self.check_collection_plan(publication.research_plan)
            check_sampling(self.gateway, principal, publication.research_plan)
            retained = None
            if design_id is not None:
                with self.store.transaction(principal) as tx:
                    previous = tx.latest_version(design_id)
                    retained = previous["contract_json"].get("research_plan") if previous else None
            elif key is not None:
                with self.store.transaction(principal) as tx:
                    previous = tx.find_published_creation(key)
                    if previous is not None and previous["contract_sha256"] == identity_sha256(publication.publication_payload()):
                        retained = publication.research_plan
            self.check_adoption(publication.research_plan, retained, owner=principal)
        with self.store.transaction(principal) as tx:
            if design_id is None:
                if key is None:
                    raise ValueError("Design creation requires an idempotency key")
                design_id, _ = tx.create_design(key)
            tx.lock_design(design_id)
            latest = tx.latest_version(design_id)
            if publication.research_plan is None and latest is not None:
                check_study_methods({}, self.store.engine, latest["contract_json"].get("research_plan"))
            return _append(tx, design_id, publication, latest)

    @request_read
    def version(
        self,
        principal: VerifiedPrincipal,
        *,
        version_id: UUID | None = None,
        design_id: UUID | None = None,
        revision: int | None = None,
        include_dataset_snapshots: bool = False,
    ) -> dict:
        """读回精确版本并验证冻结节点绑定。"""
        with self.store.transaction(principal) as tx:
            row = tx.get_version(
                version_id=version_id, design_id=design_id, revision=revision
            )
            result = _version_view(tx, row)
        if include_dataset_snapshots:
            from .dataset_snapshot_history import snapshot_history

            result["dataset_snapshots"] = snapshot_history(self.store, principal, result["design_id"],
                version_id=result["design_version_id"])
        return result

    def versions(self, principal: VerifiedPrincipal, design_id: UUID) -> list[dict]:
        """返回按修订倒序排列的方案版本。"""
        with self.store.transaction(principal) as tx:
            return [_version_summary(row) for row in tx.list_versions(design_id)]

    def list_published(
        self, principal: VerifiedPrincipal, page: int, page_size: int
    ) -> dict:
        """返回当前主体可访问的最新版方案及分页信息。"""
        with self.store.transaction(principal) as tx:
            rows, total = tx.list_published(page, page_size)
            return {
                "items": [_version_view(tx, row) for row in rows],
                "total": total,
                "page": page,
                "page_size": page_size,
            }

    def configuration(self, principal: VerifiedPrincipal, version_id: UUID) -> dict:
        """以旧配置格式导出准确发布版本中的研究方案。"""
        definition = self.version(principal, version_id=version_id)["definition"]
        if definition.get("research_plan") is None:
            raise LookupError("Research plan was not found")
        return export_plan(ResearchPlan.model_validate(definition["research_plan"]))
