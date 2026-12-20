# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 13:03
# @Author  : Codex
# @File    : study_overviews.py
"""以已采用范围和真实成员输入驱动后台刷新及训练冻结。"""

import os
from datetime import datetime, time, timedelta
from uuid import UUID

from sqlalchemy import func, select

from .business import BusinessUnavailable
from .cleaning import CleaningEngine, CleaningPipelineSpec, default_cleaning_spec
from .cleaning.dataset_builder import _study_site_context
from .contracts.enterprise.identity import EnterpriseAccessError
from .contracts.identifiers import identity_sha256
from .datasets import training_input_digest
from .overview_refresh import OverviewService, OverviewTarget, ScopeNotAdopted
from .persistence import overview_store
from .persistence.asset_sync_store import asset_observations
from .persistence.base import DesignConflict, internal_principal, now
from .persistence.collection_tables import applications, events, execution_index
from .persistence.training_scope_store import TrainingScopeStore, registered_scope
from .published_overview import OverviewVersion
from .studies import ResearchStudies
from .study_calendar import BUSINESS_ZONE
from .training_scope import validate_members

index = execution_index.c


def _check_automatic_contract(plan):
    """只有显式登记的准确玉米模板允许混合来源，不能仅凭模板标签扩展资格。"""
    from .study_templates import featured_template_key, template

    reviewed = template("soil-weather-biomass")
    if (plan.get("crop_code") != "maize"
            or os.getenv("MODARCHITECT_OVERVIEW_BIOMASS_SHA256") != reviewed["sha256"]
            or featured_template_key(plan) != (reviewed["id"], reviewed["sha256"])
            or any(plan.get(k) != reviewed["definition"][k] for k in
                   ("variables", "collection_requirements", "composition"))):
        raise DesignConflict("Automatic sources require a reviewed dataset contract")


def install_study_inputs(runtime, studies, **options):
    """部署名单仅选择处理范围，企业、工作区与成员权限必须另行校验。"""
    runtime.overview_studies = frozenset(UUID(str(value)) for value in studies)
    runtime.overviews = StudyOverviews(runtime, **options)


class StudyOverviews(OverviewService):
    """复用原有领取、全量构表与发布，仅接入真实版本及受权调度。"""

    def __init__(self, runtime, **options):
        """只接受服务端恢复的实际研究范围。"""
        super().__init__(runtime, self.resolve_inputs, **options)

    def authorized_scope(self, tx, study_id):
        """按固定顺序锁定各成员版本，发布和冻结前均重新核实。"""
        strict_whitelist = os.getenv("MODARCHITECT_STRICT_OVERVIEW_WHITELIST") == "1"
        scope = TrainingScopeStore.read_in(tx, study_id)
        if not scope:
            if strict_whitelist and study_id not in self.runtime.overview_studies:
                raise EnterpriseAccessError("Study is not enabled for published inputs")
            ResearchStudies(self.runtime).applied(tx.principal, study_id, for_execution=True)
            raise ScopeNotAdopted("An adopted training scope is required")
        body = scope["scope_json"]
        plan = body["definition"]
        uses_cleaning_pipeline = (
            plan.get("design_mode") == "observations"
            or plan.get("cleaning_spec") is not None
            or plan.get("dataset_policy") is not None
        )
        if not uses_cleaning_pipeline and study_id not in self.runtime.overview_studies:
            raise EnterpriseAccessError("Study is not enabled for published inputs")
        train = tuple(map(UUID, body["study_ids"]))
        tests = tuple(map(UUID, body.get("independent_test_study_ids", ())))
        anchor, _, participants = validate_members(ResearchStudies(self.runtime), tx.principal, study_id, train, tests)
        from .potato_growth import PROFILE, checked_growth_plan

        if body.get("exploration") == PROFILE:
            checked_growth_plan(plan)
        elif uses_cleaning_pipeline:
            spec = (
                CleaningPipelineSpec.model_validate(plan["cleaning_spec"])
                if plan.get("cleaning_spec") is not None
                else default_cleaning_spec("strict_research")
            )
            spec.validate_against_variables(list(plan.get("variables") or ()))
        else:
            if plan.get("crop_code") == "tomato":
                from .study_templates import featured_template_key, template

                reviewed = template("tomato-microclimate-fruit-set")
                if featured_template_key(plan) != (reviewed["id"], reviewed["sha256"]):
                    raise DesignConflict("Unreviewed tomato template")
            elif plan.get("crop_code") != "maize":
                raise DesignConflict("Unreviewed dataset template")
            if tx.connection.scalar(select(events.c.study_id).where(
                    events.c.study_id.in_(train + tests), events.c.kind != "manual").limit(1)):
                _check_automatic_contract(plan)
        if uses_cleaning_pipeline:
            rows = tx.connection.execute(select(index.study_id, index.input_revision, index.overview_scope_id)
                .where(index.study_id.in_(train + tests))
                .order_by(index.study_id).with_for_update(read=True)).all()
            by_study = {row.study_id: row for row in rows}
            anchor_row = by_study.get(study_id)
            if (anchor_row is None or anchor_row.overview_scope_id != scope["scope_id"]
                    or str(anchor["design_version_id"]) != body["design_version_id"]):
                raise DesignConflict("Study membership or registered scope changed")
            revisions = {sid: (by_study[sid].input_revision if sid in by_study else 0) for sid in train + tests}
        else:
            rows = tx.connection.execute(select(index.study_id, index.input_revision, index.overview_scope_id)
                .join(applications, applications.c.study_id == index.study_id)
                .where(index.study_id.in_(train + tests), applications.c.status == "active")
                .order_by(index.study_id).with_for_update(read=True, of=execution_index)).all()
            if len(rows) != len(train) + len(tests) or not any(
                row.study_id == study_id and row.overview_scope_id == scope["scope_id"] for row in rows
            ) or str(anchor["design_version_id"]) != body["design_version_id"]:
                raise DesignConflict("Study membership or registered scope changed")
            revisions = {row.study_id: row.input_revision for row in rows}
        return {**scope, "design_id": anchor["design_id"],
                "participants": participants,
                "uses_cleaning_pipeline": uses_cleaning_pipeline,
                "observation_end": max(member["observation_end"] for member in participants)}, revisions

    def resolve_inputs(self, tx, study_id):
        """各成员共享同一业务日界线，单次刷新合并尚未发布的输入变更（含资产池新增观测）。"""
        scope, revisions = self.authorized_scope(tx, study_id)
        day = now().astimezone(BUSINESS_ZONE).date()
        valid_until = datetime.combine(day + timedelta(days=1), time.min, BUSINESS_ZONE)
        # 与 scope_readiness 的逐地块截止一致。最后一块结束后，换日不再改变任何成员窗口。
        cutoff = min(day - timedelta(days=1), scope["observation_end"])
        digest_parts = ["daily-v2", str(scope["scope_id"]), scope["scope_sha256"],
                        cutoff.isoformat(), [[str(key), value] for key, value in revisions.items()]]
        asset_counts = None
        if scope.get("uses_cleaning_pipeline"):
            plan = scope["scope_json"]["definition"]
            crop_code = str(plan.get("crop_code") or "")
            site_ids = sorted({
                sid for member in scope.get("participants") or ()
                for sid in _study_site_context(member)[0]
            })
            if site_ids and crop_code:
                t = asset_observations.c
                grouped = tx.connection.execute(
                    select(
                        t.item_code,
                        t.source_channel,
                        func.count(t.observation_id).label("cnt"),
                        func.max(t.observed_on).label("latest_on"),
                        func.max(t.created_at).label("latest_created"),
                    )
                    .where(
                        t.company_id == tx.principal.company.company_id,
                        t.crop_code == crop_code,
                        t.site_id.in_(site_ids),
                        t.void_reason == "",
                        t.observed_on <= cutoff,
                    )
                    .group_by(t.item_code, t.source_channel)
                ).all()
                total_cnt = 0
                latest_created = None
                by_item: dict[str, dict] = {}
                by_channel: dict[str, dict] = {}
                for row in grouped:
                    cnt = int(row.cnt or 0)
                    total_cnt += cnt
                    if row.latest_created and (latest_created is None or row.latest_created > latest_created):
                        latest_created = row.latest_created
                    latest_on_str = row.latest_on.isoformat() if row.latest_on else ""
                    item_key = str(row.item_code or "").strip()
                    ch_key = str(row.source_channel or "manual").strip() or "manual"
                    if item_key:
                        prev_item = by_item.get(item_key)
                        by_item[item_key] = {
                            "count": (prev_item["count"] if prev_item else 0) + cnt,
                            "latest_on": max(prev_item["latest_on"], latest_on_str) if prev_item else latest_on_str,
                            "channel": ch_key,
                        }
                    prev_ch = by_channel.get(ch_key)
                    by_channel[ch_key] = {
                        "count": (prev_ch["count"] if prev_ch else 0) + cnt,
                        "latest_on": max(prev_ch["latest_on"], latest_on_str) if prev_ch else latest_on_str,
                    }
                digest_parts.append([total_cnt, latest_created.isoformat() if latest_created else ""])
                asset_counts = {
                    "total": total_cnt,
                    "by_item": by_item,
                    "by_channel": by_channel,
                }
        digest = identity_sha256(digest_parts)
        current = overview_store.projection(tx, study_id, design_id=scope["design_id"])
        generation = 1
        if current:
            abandoned = current.as_of is None and current.valid_until <= now()
            generation = current.generation + int(abandoned or current.input_sha256 != digest)
        version = OverviewVersion(tx.principal.company, scope["scope_sha256"], digest, generation)
        return OverviewTarget(study_id, scope["scope_id"], version, valid_until,
                              tuple(revisions), scope["scope_json"]["design_version_id"], current, asset_counts)

    def training_summary(self, owner, study_id, scope_id=None):
        """手动和定时提交均只取有效发布。停刷后不再发出可提交代次。"""
        if not self.refresh:
            return {}
        with self.store.transaction(owner) as tx:
            if registered_scope(tx, study_id) is None:
                return {}
            target = self._target(tx, study_id)
            if scope_id is not None and scope_id != target.scope_id:
                raise DesignConflict("Training scope changed during authorization")
            return self.published(tx, target, "readiness", background=True)

    def dispatch(self, after=None, *, logical=None):
        """海豚分页推进一份已采用范围。发布和同日重放仍受版本与租约保护。"""
        from .persistence.study_loop_store import StudyLoopStore

        if not self.refresh:
            return {"advanced": False, "status": "disabled"}
        strict_whitelist = os.getenv("MODARCHITECT_STRICT_OVERVIEW_WHITELIST") == "1"
        registered = self.runtime.overview_studies if (strict_whitelist or self.runtime.overview_studies) else None
        job = StudyLoopStore(self.store).next_study(after, registered=registered, require_scope=True)
        if not job:
            return {"advanced": False, "status": "idle"}
        owner, study_id = job
        if logical and logical.astimezone(BUSINESS_ZONE).date() != now().astimezone(BUSINESS_ZONE).date():
            raise DesignConflict("Daily overview instance expired")
        try:
            with self.store.transaction(owner) as tx:
                self.request(tx, study_id)
            status = self.run_next(owner, study_id)
        except (ValueError, LookupError, BusinessUnavailable):
            if logical is None:
                raise
            # 一个失效范围不能阻塞本批后续研究。Worker 翻完所有页后再向海豚报告失败。
            status = "blocked"
        return {"advanced": status == "published", "status": status, "study_id": str(study_id)}

    def training_material(self, tx, study_id, expected):
        """锁内核对真实输入、已发布摘要和全量材料，绝不在请求内重算缺失结果。"""
        target = self._target(tx, study_id)
        if not self.refresh or expected != target.version.generation:
            raise DesignConflict("Refresh the current training generation before submission")
        c = overview_store.current.c
        from .persistence.wide_table import restore_matrices

        query = select(c.material_id, c.evidence_sha256, c.content_json).where(
            c.study_id == study_id, c.generation == expected, c.as_of.is_not(None)
        ).with_for_update()
        rows = restore_matrices(tx.connection, tx.connection.execute(query).mappings())
        content = rows[0]["content_json"] if rows else None
        result = self.published(tx, target, "readiness", background=True)
        evidence = result.get("data", {})
        if (not content or evidence.get("status") != "ready" or content.get("study_id") != str(study_id)
                or content.get("overview") != target.provenance()
                or identity_sha256(content) != evidence.get("dataset_sha256")
                or training_input_digest(content) != evidence.get("training_input_sha256")):
            raise DesignConflict("Published training material is unavailable or changed")
        return {**evidence, "overview_generation": expected}, content


def build_asset_wide_dataset(
    connection,
    *,
    company_id: int,
    crop_code: str,
    site_ids: list[int],
    plan: dict,
    entity_info_id: int | None = None,
    point_refs: list[str] | None = None,
    as_of: datetime | None = None,
) -> dict:
    """按研究方案冻结的清洗规则从 PG 多源资产池构表并输出大宽表、血缘与剔除报告。"""
    spec = (
        CleaningPipelineSpec.model_validate(plan["cleaning_spec"])
        if plan.get("cleaning_spec") is not None
        else default_cleaning_spec("strict_research")
    )
    item_codes = sorted(
        {
            str(ref["item_code"])
            for ref in ((plan.get("dataset_policy") or {}).get("item_refs") or ())
            if ref.get("item_code")
        }
    )
    observations = query_asset_observations(
        connection,
        company_id=company_id,
        crop_code=crop_code,
        site_ids=site_ids,
        item_codes=item_codes or None,
        entity_info_id=entity_info_id,
        point_refs=point_refs,
    )
    variables = list(plan.get("variables") or ())
    cleaned = CleaningEngine().run(observations, spec, variables, as_of=as_of)
    ready = cleaned.blocked_reason is None and cleaned.report.retained_rows >= spec.min_required_rows
    return {
        "status": "ready" if ready else "insufficient_data",
        "blocked_reason": cleaned.blocked_reason,
        "cleaning_spec_version": spec.version,
        "row_grain": spec.row_grain,
        "time_axis": cleaned.time_axis,
        "min_required_rows": spec.min_required_rows,
        "rows": cleaned.rows,
        "cell_lineage": cleaned.cell_lineage,
        "exclusion_report": cleaned.report.to_dict(),
    }
