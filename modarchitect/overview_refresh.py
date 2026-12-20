# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 12:31
# @Author  : Codex
# @File    : overview_refresh.py
"""授权事件登记、后台一次全量构表和同代发布。读取路径不调用构表。"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from uuid import UUID

from fastapi.encoders import jsonable_encoder

from .contracts.enterprise.identity import EnterpriseAccessError, require_aware
from .contracts.identifiers import identity_sha256
from .growth_pipeline import growth_pipeline
from .persistence import overview_store
from .persistence.base import now
from .persistence.design_store import DesignTransaction
from .published_overview import GROWTH_CARDS, OverviewVersion, read_published_overview, require_overview_owner, require_scope
from .read_context import read_context
from .studies import ResearchStudies
from .study_loop import StudyCollectionLoop


@dataclass(frozen=True, slots=True)
class OverviewTarget:
    """由服务端核准的研究、实际采用范围和有效输入。到期时间来自权威依赖。"""

    study_id: UUID
    scope_id: UUID | None
    version: OverviewVersion
    valid_until: datetime
    members: tuple[UUID, ...] = ()
    design_version_id: str | None = None
    summary_row: object = field(default=None, compare=False, repr=False)
    asset_counts: dict | None = field(default=None, compare=False, repr=False)

    def provenance(self):
        """发布材料和永久快照共用同一份可追溯的输入身份。"""
        return {"generation": self.version.generation, "input_sha256": self.version.input_sha256,
                "scope_sha256": self.version.scope_sha256}

    def matches(self, job) -> bool:
        """排除工作已被取代或授权有效期已变化的情况。"""
        return (self.version.generation == job["generation"] and self.version.input_sha256 == job["input_sha256"]
                and self.version.scope_sha256 == job["scope_sha256"] and self.valid_until == job["valid_until"])


def build_overview(runtime, owner, target: OverviewTarget):
    """沿用当前全量构表和历史卡片，发布内容不包含训练许可、原始观测或历史列表。"""
    loop = StudyCollectionLoop(ResearchStudies(runtime))
    study_id = target.study_id
    with read_context():
        study, _ = loop.studies.applied(owner, study_id)
        scope = loop.scopes.read(owner, study_id)
        if (scope["scope_id"] if scope else None) != target.scope_id:
            raise EnterpriseAccessError("Overview training scope differs")
        evidence, dataset = loop.readiness(owner, study_id)
        if dataset and (study_id in runtime.overview_studies or target.members):
            from .persistence.dataset_store import snapshot_content

            content = snapshot_content(dataset["content_json"], study_id)
            content["overview"] = target.provenance()
            evidence = {**evidence, "dataset_sha256": identity_sha256(content)}
            dataset = {"content_json": content}
        growth = growth_pipeline(loop, owner, study["design_id"], design_version_id=study["design_version_id"],
                                 study_id=study_id, summary_view=True, prepared=(evidence, dataset))
    readiness = {key: evidence[key] for key in (
        "status", "message", "through_date", "dataset_sha256", "training_input_sha256", "dataset_summary",
        "validation_basis", "blocked_count", "minimum_required_training_rows", "minimum_required_dev_validation_rows",
    ) if key in evidence}
    cards = {key: growth[key] for key in GROWTH_CARDS}
    cards["training_card"].pop("can_start_training", None)
    summary = {"readiness": readiness, "growth": cards}
    if target.members:
        from .training_submission import scope_request_identity

        readiness["built_at"] = now().isoformat()
        if evidence["status"] == "ready" and evidence.get("training_input_sha256"):
            summary["request_key"], _ = scope_request_identity(study_id, evidence["training_input_sha256"], True)
    return (dataset["content_json"] if dataset else None), jsonable_encoder(summary)


class ScopeNotAdopted(ValueError):
    """研究已授权，尚未保存首份数据集范围。"""


class OverviewService:
    """每次向可信解析器取得当前代次。写侧解析器须在传入事务内锁定相应授权和输入。"""

    def __init__(self, runtime, resolve: Callable[[DesignTransaction, UUID], OverviewTarget | None], *,
                 refresh=False, views=frozenset(), lease=timedelta(minutes=5)):
        """后台和两个概览入口独立开启，默认全部关闭。"""
        if lease <= timedelta(0):
            raise ValueError("Overview lease must be positive")
        self.runtime = runtime
        self.store = runtime.designs.store
        self.resolve = resolve
        self.refresh = refresh
        self.views = frozenset(views)
        self.lease = lease

    def _target(self, tx, study_id):
        """缺失或错属时拒绝，不从历史或缓存推断授权。"""
        require_overview_owner(tx.principal, now(), background=True)
        target = self.resolve(tx, study_id)
        if (not isinstance(target, OverviewTarget) or target.study_id != study_id
                or not isinstance(target.valid_until, datetime)
                or (target.scope_id is not None and not isinstance(target.scope_id, UUID))):
            raise EnterpriseAccessError("Overview study authorization required")
        require_scope(tx.principal, target.version)
        require_aware(target.valid_until)
        if not target.version.valid_inputs() or target.valid_until <= now():
            raise EnterpriseAccessError("Overview input version is unavailable")
        # 授权范围与本地采用是两种身份。即使成员再次相同，新的采用也不能命中旧结果。
        scope = identity_sha256([target.version.scope_sha256, str(study_id), str(target.scope_id)])
        return replace(target, version=replace(target.version, scope_sha256=scope))

    def request(self, tx, study_id: UUID) -> bool:
        """与受权事件同事务失效。停止计算期间仍合并待办，避免恢复后漏掉变化。"""
        self.store.validate_transaction(tx.principal, tx)
        return overview_store.request(tx, self._target(tx, study_id))

    def run_next(self, owner, study_id=None) -> str:
        """后台每次处理一件。计算不持有行锁，异常时不发布，租约到期后可重试。"""
        if not self.refresh:
            return "disabled"
        require_overview_owner(owner, now(), background=True)
        with self.store.transaction(owner) as tx:
            job = overview_store.claim(tx, self.lease, study_id)
        if not job:
            return "idle"
        # 先提交租约。撤权或暂时查不到当前版本时，不能让同一任务持续阻挡后续研究。
        with self.store.transaction(owner) as tx:
            target = self._target(tx, job["study_id"])
        if not target.matches(job):
            return "superseded"
        as_of = now()
        content, summary = build_overview(self.runtime, owner, target)
        with self.store.transaction(owner) as tx:
            if self._target(tx, target.study_id) != target:
                return "superseded"
            published = overview_store.publish(tx, job, as_of, content, summary)
        return "published" if published else "superseded"

    def read(self, owner, study_id: UUID, view: str) -> dict:
        """新模式没有实时重算回退。读取授权和投影共用一次短事务。"""
        required = {"readiness", "growth"} if view == "overview" else {view}
        if not required <= self.views:
            return {"status": "unavailable"}
        with self.store.transaction(owner) as tx:
            try:
                target = self._target(tx, study_id)
            except ScopeNotAdopted:
                return {"status": "pending_refresh"}
            result = self.published(tx, target, view)
            if result["status"] == "current" and target.members:
                if view != "growth":
                    ready = result["data"]["readiness"] if view == "overview" else result["data"]
                    ready["checked_at"] = target.summary_row["requested_at"].isoformat()
                    submitted = target.summary_row["run_status"]
                    ready["can_submit_training"] = bool(self.refresh and ready["status"] == "ready"
                        and target.summary_row["summary_json"].get("request_key") and not submitted)
                    if submitted:
                        ready["current_run_status"] = submitted
                        ready["submission_block_reason"] = "相同训练输入已有运行，请查看训练记录。"
                    elif not self.refresh:
                        ready["submission_block_reason"] = "当前研究已暂停构建和训练。"
                    if target.asset_counts is not None:
                        ready["asset_source_counts"] = target.asset_counts
                result.update(study_id=study_id, study_ids=target.members, scope_id=target.scope_id,
                              design_version_id=target.design_version_id)
            return result

    @staticmethod
    def published(tx, target, view, *, background=False):
        """概览和训练使用同一份有效性、时点与摘要校验。"""
        def read(_, scope):
            """真实成员的授权过程已读取当前行，保留独立解析器的按需查询。"""
            if target.members:
                return overview_store.from_projection(tx, scope, target.summary_row)
            return overview_store.read(tx, target.study_id, scope)

        return read_published_overview(
            tx.principal, target.version, view, read,
            now=now(), enabled=True, background=background,
        )
