# -*- coding: utf-8 -*-
# @Time    : 2026/11/12 21:52
# @Author  : Codex
# @File    : source_store.py
"""持久化独立采集执行和不可变来源快照，保持主体隔离与准确回执。"""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import date, timedelta
from secrets import compare_digest, token_urlsafe
from uuid import UUID

from .base import owner_columns, owner_fields
from ..contracts.platform_codes import Space
from .platform_codes import CatalogNumber

from sqlalchemy import (
    CheckConstraint,
    Connection,
    Column,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    JSON,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    insert,
    or_,
    select,
    text,
    update,
)

from ..contracts.identifiers import identity_sha256, new_uuid7
from ..contracts.enterprise.identity import VerifiedPrincipal
from ..input_sources.contracts import instant, validate_acquisition_result
from ..read_context import member_evidence
from .base import DesignConflict, internal_principal
from .design_store import DesignStore
from .dispatch_capacity import ACQUISITION_STATUS
from .schema import metadata

acquisitions = Table(
    "input_acquisitions",
    metadata,
    Column("acquisition_id", Uuid, primary_key=True),
    Column("design_id", ForeignKey("research_designs.design_id"), nullable=False),
    Column("study_id", Uuid),
    Column("request_key", String(128), nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("input_json", JSON, nullable=False),
    Column("input_sha256", String(64), nullable=False),
    Column("status", ACQUISITION_STATUS, nullable=False),
    Column("attempt_id", Uuid),
    Column("lease_until", DateTime(timezone=True)),
    Column("scheduler_id", String(128)),
    Column("result_sha256", String(64)),
    Column("error", String(1000)),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("design_id", "request_key", name="uq_input_acquisition_request"),
    UniqueConstraint("acquisition_id", "study_id", name="uq_acquisition_study_identity"),
    ForeignKeyConstraint(["study_id", "design_id"],
                         ["research_studies.study_id", "research_studies.design_id"], name="fk_acquisition_study"),
    CheckConstraint(
        "input_sha256 ~ '^[a-f0-9]{64}$' AND request_sha256 ~ '^[a-f0-9]{64}$'",
        name="ck_input_acquisition_sha",
    ),
)
snapshots = Table(
    "input_source_snapshots",
    metadata,
    Column("snapshot_id", Uuid, primary_key=True),
    Column(
        "acquisition_id",
        ForeignKey("input_acquisitions.acquisition_id"),
        nullable=False,
    ),
    Column("variable_code", CatalogNumber(Space.VARIABLE), nullable=False),
    Column("snapshot_json", JSON, nullable=False),
    *(Column(key, Date, Computed("make_date(" + ",".join(
        f"split_part(snapshot_json #>> '{{request,{key}}}', '-', {part})::int" for part in (1, 2, 3)
    ) + ")", persisted=True)) for key in ("start_date", "end_date")),
    Column("snapshot_sha256", String(64), nullable=False),
    Column("archive_contract_sha256", String(64)),
    UniqueConstraint(
        "acquisition_id", "variable_code", name="uq_acquisition_source_variable"
    ),
    CheckConstraint("snapshot_sha256 ~ '^[a-f0-9]{64}$'", name="ck_input_snapshot_sha"),
    CheckConstraint("archive_contract_sha256 IS NULL OR archive_contract_sha256 ~ '^[a-f0-9]{64}$'", name="ck_source_archive_sha"),
)
dispatch = Table(
    "input_acquisition_dispatch",
    metadata,
    Column(
        "acquisition_id",
        ForeignKey("input_acquisitions.acquisition_id"),
        primary_key=True,
    ),
    *owner_columns(),
    Column("dispatch_token", String(128), nullable=False),
    Column("status", ACQUISITION_STATUS, nullable=False),
    Column("claimed_at", DateTime(timezone=True)),
)


class SourceStore:
    """网络发生在事务外；写入、领取和回传通过同一身份及数据库锁保护。"""

    def __init__(self, store: DesignStore):
        """复用现有低权限事务入口，不另建数据库连接池。"""
        self.store = store

    def verify_role(self) -> None:
        """启动前检查新资料表的强制行级安全和非所有者执行身份。"""
        with self.store.engine.connect() as connection:
            count = connection.execute(
                text("""
                SELECT count(*) FROM pg_class c WHERE c.relnamespace='public'::regnamespace
                AND c.relname IN ('input_acquisitions','input_source_snapshots')
                AND c.relrowsecurity AND c.relforcerowsecurity AND NOT pg_has_role(c.relowner,'MEMBER')
            """)
            ).scalar_one()
        if count != 2:
            raise RuntimeError("Input source row security is not configured")

    def _view(self, connection: Connection, row: Mapping) -> dict:
        """最小公开状态只含读取采集所需的结果和失败原因。"""
        ids = (
            connection.execute(
                select(snapshots.c.snapshot_id).where(
                    snapshots.c.acquisition_id == row["acquisition_id"]
                )
            )
            .scalars()
            .all()
        )
        return {
            "acquisition_id": str(row["acquisition_id"]),
            "status": row["status"],
            "snapshot_ids": [str(v) for v in ids],
            "error": row["error"],
        }

    def enqueue(
        self,
        owner: VerifiedPrincipal,
        design_id: UUID,
        key: str,
        request_sha: str,
        payload: dict,
        *,
        frozen_version_id: UUID | None = None,
        study_id: UUID | None = None,
    ) -> dict:
        """锁定同一方案后创建唯一采集和投递记录，重放不重新获取数据。"""
        with self.store.transaction(owner) as tx:
            tx.lock_design(design_id)
            old = (
                tx.connection.execute(
                    select(acquisitions).where(
                        acquisitions.c.design_id == design_id,
                        acquisitions.c.request_key == key,
                    )
                )
                .mappings()
                .first()
            )
            if old:
                if old["request_sha256"] != request_sha:
                    raise DesignConflict(
                        "Acquisition request key refers to different inputs"
                    )
                return self._view(tx.connection, old)
            from .schema import drafts

            if frozen_version_id is not None:
                version = tx.get_version(version_id=frozen_version_id)
                definition = version["contract_json"].get("research_plan")
                if version["design_id"] != design_id or definition is None or identity_sha256(definition) != payload.get("definition_sha256"):
                    raise DesignConflict("Frozen acquisition definition differs")
            else:
                revision = tx.connection.execute(
                    select(drafts.c.revision).where(drafts.c.design_id == design_id)
                ).scalar_one()
                if revision != payload["request"]["expected_revision"]:
                    raise DesignConflict("Research draft revision has changed")
            identity = new_uuid7()
            row = dict(
                acquisition_id=identity,
                design_id=design_id,
                study_id=study_id,
                request_key=key,
                request_sha256=request_sha,
                input_json=payload,
                input_sha256=identity_sha256(payload),
                status="queued",
                created_at=instant(),
                updated_at=instant(),
                error=None,
            )
            tx.connection.execute(insert(acquisitions).values(**row))
            tx.connection.execute(
                insert(dispatch).values(
                    acquisition_id=identity,
                    **owner_fields(owner),
                    dispatch_token=token_urlsafe(48),
                    status="queued",
                )
            )
            return self._view(tx.connection, row)

    def read(self, owner: VerifiedPrincipal, identity: UUID, *, study_id: UUID | None = None) -> dict:
        """按可信主体读取采集状态。"""
        query = select(acquisitions).where(acquisitions.c.acquisition_id == identity)
        if study_id is not None:
            query = query.where(acquisitions.c.study_id == study_id)
        with self.store.transaction(owner) as tx:
            row = (
                tx.connection.execute(query)
                .mappings()
                .first()
            )
            if row is None:
                raise LookupError("Input acquisition was not found")
            return self._view(tx.connection, row)

    def replay(
        self, owner: VerifiedPrincipal, design_id: UUID, key: str, request_sha: str
    ) -> dict | None:
        """草稿修改后仍可重放首次采集请求，不用新定义重做网络访问。"""
        with self.store.transaction(owner) as tx:
            row = (
                tx.connection.execute(
                    select(acquisitions).where(
                        acquisitions.c.design_id == design_id,
                        acquisitions.c.request_key == key,
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                return None
            if row["request_sha256"] != request_sha:
                raise DesignConflict(
                    "Acquisition request key refers to different inputs"
                )
            return self._view(tx.connection, row)

    def read_snapshot(self, owner: VerifiedPrincipal, identity: UUID, *, study_ids: tuple[UUID | None, ...] | None = None) -> dict:
        """受权读回准确证据并重新核对内容摘要。"""
        with self.store.transaction(owner) as tx:
            query = select(snapshots).where(snapshots.c.snapshot_id == identity)
            if study_ids:
                query = query.join(acquisitions).where(or_(*(acquisitions.c.study_id == study_id for study_id in study_ids)))
            row = (
                tx.connection.execute(
                    query
                )
                .mappings()
                .first()
            )
            if row is None:
                raise LookupError("Input source snapshot was not found")
            from .collection_archive_store import read_source_archive

            return self._snapshot_evidence({**row, "snapshot_json": read_source_archive(tx.connection, row)})

    @staticmethod
    def _snapshot_evidence(row: Mapping) -> dict:
        """核对持久化摘要后返回快照与来源标识。"""
        if identity_sha256(row["snapshot_json"]) != row["snapshot_sha256"]:
            raise DesignConflict("Persisted source snapshot checksum differs")
        return {"snapshot_id": str(row["snapshot_id"]), "sha256": row["snapshot_sha256"],
                "snapshot": row["snapshot_json"]}

    def study_report_snapshots(self, owner: VerifiedPrincipal, study_id: UUID,
                               codes: set[str], start: date, end: date) -> list[dict]:
        """读取实例范围内相交日期的已完成快照，继续使用主体的数据库权限。"""
        query = select(snapshots).join(acquisitions).where(
            acquisitions.c.study_id == study_id, acquisitions.c.status == "succeeded",
            snapshots.c.variable_code.in_(codes),
            snapshots.c.start_date <= end,
            or_(snapshots.c.end_date >= start,
                snapshots.c.snapshot_json["format"].as_string() == "static_source_snapshot_v2"),
        ).limit(1001)
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(query).mappings().all()
            if len(rows) > 1000:
                raise ValueError("Select a smaller collection data window")
            from .collection_archive_store import read_source_archives

            verified = read_source_archives(tx.connection, rows)
            return [self._snapshot_evidence({**row, "snapshot_json": verified[row["snapshot_id"]]}) for row in rows]

    def resolve(
        self, owner: VerifiedPrincipal, identities: Sequence[UUID], *, study_id: UUID | None = None,
        allow_prior_unbound: bool = False,
    ) -> list[dict]:
        """同一受权事务批量读取，按原引用顺序核验全部准确资料。"""
        if len(set(identities)) != len(identities) or len(identities) > 1800:
            raise ValueError("Source snapshot references must be unique and bounded")
        if not identities:
            return []
        cached, remember = member_evidence(self, owner, study_id, allow_prior_unbound)
        missing = [key for key in identities if key not in cached] if cached else identities
        fresh = self._resolve_batch(owner, missing, study_id, allow_prior_unbound) if missing else {}
        if remember:
            cached.update(deepcopy(fresh))
        return [fresh[key] if key in fresh else deepcopy(cached[key]) for key in identities]

    def _resolve_batch(self, owner, identities, study_id, allow_prior_unbound) -> dict[UUID, dict]:
        """完整核验同一事务的查询结果，异常时不向其他批次暴露部分结果。"""
        allowed = (study_id, None) if allow_prior_unbound else (study_id,)
        with self.store.transaction(owner) as tx:
            rows = tx.connection.execute(select(snapshots).join(acquisitions).where(
                snapshots.c.snapshot_id.in_(identities),
                or_(*(acquisitions.c.study_id == identity for identity in allowed)),
            )).mappings().all()
            found = {row["snapshot_id"]: row for row in rows}
            from .collection_archive_store import read_source_archives

            verified = read_source_archives(tx.connection, rows)
            result = {}
            for identity in identities:
                if identity not in found:
                    raise LookupError("Input source snapshot was not found")
                result[identity] = self._snapshot_evidence({**found[identity], "snapshot_json": verified[identity]})
            return result

    def next_dispatch(self) -> dict | None:
        """内部队列只存投递凭据，原始资料始终受 RLS 保护。"""
        from .dispatch_capacity import worker_slot_available
        from .dispatch_context import workflow_scope

        self.expire_inactive()
        claimed_at = instant()
        with self.store.engine.begin() as connection:
            if not worker_slot_available(connection):
                return None
            row = (
                connection.execute(
                    select(dispatch)
                    .where(dispatch.c.status == "queued")
                    .with_for_update(skip_locked=True)
                    .limit(1)
                )
                .mappings()
                .first()
            )
            if row is None:
                return None
            row = dict(row)
            connection.execute(
                update(dispatch)
                .where(dispatch.c.acquisition_id == row["acquisition_id"])
                .values(status="dispatching", claimed_at=claimed_at)
            )
        try:
            with self.store.transaction(internal_principal(row)) as tx:
                acquisition = tx.connection.execute(select(acquisitions.c.study_id, acquisitions.c.input_json).where(
                    acquisitions.c.acquisition_id == row["acquisition_id"],
                )).mappings().one()
                sources = sorted({item["entry"]["source"]["name"] for item in acquisition["input_json"]["items"]})
                scope = workflow_scope(tx.connection, acquisition["study_id"], "、".join(sources) + "采集")
        except Exception:
            with self.store.engine.begin() as connection:
                connection.execute(
                    update(dispatch)
                    .where(dispatch.c.acquisition_id == row["acquisition_id"],
                           dispatch.c.status == "dispatching",
                           dispatch.c.claimed_at == claimed_at)
                    .values(status="queued", claimed_at=None)
                )
            raise
        return {
            "acquisition_id": str(row["acquisition_id"]),
            "dispatch_token": row["dispatch_token"],
            **({"workflow_scope": scope} if scope else {}),
        }

    def _owner(self, identity: UUID, token: str | None = None) -> VerifiedPrincipal:
        """仅内部入口使用队列的封存主体恢复事务，校验单任务凭据。"""
        with self.store.engine.connect() as connection:
            row = (
                connection.execute(
                    select(dispatch).where(dispatch.c.acquisition_id == identity)
                )
                .mappings()
                .first()
            )
        if row is None or (
            token is not None and not compare_digest(row["dispatch_token"], token)
        ):
            raise LookupError("Input acquisition dispatch was not found")
        return internal_principal(row)

    def dispatch_result(
        self, identity: UUID, scheduler_id: str | None, error: str | None
    ) -> None:
        """真实回执不覆盖已完成、已取消或已领取的状态。"""
        with self.store.transaction(self._owner(identity)) as tx:
            row = (
                tx.connection.execute(
                    select(acquisitions)
                    .where(acquisitions.c.acquisition_id == identity)
                    .with_for_update()
                )
                .mappings()
                .one()
            )
            values = {"scheduler_id": scheduler_id, "updated_at": instant()}
            if row["status"] in {"queued", "dispatching"}:
                values.update(status="uncertain" if error else "submitted", error=error)
                tx.connection.execute(
                    update(dispatch)
                    .where(dispatch.c.acquisition_id == identity)
                    .values(status=values["status"])
                )
            tx.connection.execute(
                update(acquisitions)
                .where(acquisitions.c.acquisition_id == identity)
                .values(**values)
            )

    def claim(self, identity: UUID, token: str) -> dict:
        """唯一活动尝试领取准确载荷，取消或失败后不能以重投重启。"""
        with self.store.transaction(self._owner(identity, token)) as tx:
            row = (
                tx.connection.execute(
                    select(acquisitions)
                    .where(acquisitions.c.acquisition_id == identity)
                    .with_for_update()
                )
                .mappings()
                .one()
            )
            if row["status"] in {"succeeded", "failed", "cancelled"}:
                return {"finished": True, "status": row["status"]}
            if row["status"] == "running":
                raise DesignConflict("Input acquisition already has an active attempt")
            if identity_sha256(row["input_json"]) != row["input_sha256"]:
                raise DesignConflict("Sealed acquisition input checksum differs")
            attempt = new_uuid7()
            tx.connection.execute(
                update(acquisitions)
                .where(acquisitions.c.acquisition_id == identity)
                .values(
                    status="running",
                    attempt_id=attempt,
                    lease_until=instant() + timedelta(minutes=5),
                    updated_at=instant(),
                    error=None,
                )
            )
            tx.connection.execute(
                update(dispatch)
                .where(dispatch.c.acquisition_id == identity)
                .values(status="running")
            )
            return {
                "finished": False,
                "attempt_id": str(attempt),
                "input": row["input_json"],
                "input_sha256": row["input_sha256"],
            }

    def heartbeat(self, identity: UUID, attempt: UUID) -> None:
        """取消、过期或其他尝试不能续租。"""
        with self.store.transaction(self._owner(identity)) as tx:
            changed = tx.connection.execute(
                update(acquisitions)
                .where(
                    acquisitions.c.acquisition_id == identity,
                    acquisitions.c.attempt_id == attempt,
                    acquisitions.c.status == "running",
                    acquisitions.c.lease_until >= instant(),
                )
                .values(
                    lease_until=instant() + timedelta(minutes=5), updated_at=instant()
                )
            )
            if changed.rowcount != 1:
                raise DesignConflict("Input acquisition attempt is no longer active")

    def complete(
        self, identity: UUID, attempt: UUID, result: dict | None, error: str | None
    ) -> dict:
        """只接纳当前尝试；完整批次与不可变快照在一个短事务提交。"""
        digest = identity_sha256(result) if result is not None else None
        with self.store.transaction(self._owner(identity)) as tx:
            row = (
                tx.connection.execute(
                    select(acquisitions)
                    .where(acquisitions.c.acquisition_id == identity)
                    .with_for_update()
                )
                .mappings()
                .one()
            )
            if row["attempt_id"] != attempt:
                raise DesignConflict("Input acquisition attempt is no longer current")
            if (
                row["status"] in {"succeeded", "failed"}
                and row["result_sha256"] == digest
                and row["error"] == error
            ):
                return self._view(tx.connection, row)
            if row["status"] != "running" or row["lease_until"] < instant():
                raise DesignConflict(
                    "Input acquisition attempt has expired or completed"
                )
            if result is not None:
                if set(result) != {"snapshots"}:
                    raise ValueError("Acquisition completion has undeclared outputs")
                for snapshot in validate_acquisition_result(
                    row["input_json"], result["snapshots"]
                ):
                    raw = snapshot.model_dump(mode="json")
                    from .collection_archive_store import prepare_source_archive, persist_source_archive

                    archive = prepare_source_archive(tx.connection, dict(row), raw)
                    stored = dict(tx.connection.execute(
                        insert(snapshots).values(
                            snapshot_id=new_uuid7(),
                            acquisition_id=identity,
                            variable_code=(snapshot.static_record.column.code if snapshot.static_record else snapshot.observations.columns[0].code),
                            snapshot_json=raw,
                            snapshot_sha256=identity_sha256(raw),
                            archive_contract_sha256=archive["contract_sha256"] if archive else None,
                        ).returning(snapshots)
                    ).mappings().one())
                    persist_source_archive(tx.connection, dict(row), stored, archive)
            status = "succeeded" if result is not None else "failed"
            tx.connection.execute(
                update(acquisitions)
                .where(acquisitions.c.acquisition_id == identity)
                .values(
                    status=status,
                    result_sha256=digest,
                    error=error,
                    updated_at=instant(),
                )
            )
            tx.connection.execute(
                update(dispatch)
                .where(dispatch.c.acquisition_id == identity)
                .values(status=status)
            )
            return self._view(tx.connection, {**row, "status": status, "error": error})

    def cancel(self, owner: VerifiedPrincipal, identity: UUID) -> dict:
        """撤销回传权，网络请求结束后的迟到结果不得发布；不宣称进程已停止。"""
        with self.store.transaction(owner) as tx:
            row = (
                tx.connection.execute(
                    select(acquisitions)
                    .where(acquisitions.c.acquisition_id == identity)
                    .with_for_update()
                )
                .mappings()
                .first()
            )
            if row is None:
                raise LookupError("Input acquisition was not found")
            if row["status"] not in {"succeeded", "failed", "cancelled"}:
                tx.connection.execute(
                    update(acquisitions)
                    .where(acquisitions.c.acquisition_id == identity)
                    .values(status="cancelled", updated_at=instant())
                )
                tx.connection.execute(
                    update(dispatch)
                    .where(dispatch.c.acquisition_id == identity)
                    .values(status="cancelled")
                )
                row = {**row, "status": "cancelled"}
            return self._view(tx.connection, row)

    def expire_inactive(self) -> None:
        """失联尝试失败，未取得明确调度回执的任务进入待对账。"""
        with self.store.engine.connect() as connection:
            pending = (
                connection.execute(
                    select(dispatch)
                    .where(
                        dispatch.c.status.in_(["dispatching", "submitted", "running"])
                    )
                    .limit(200)
                )
                .mappings()
                .all()
            )
        for job in pending:
            with self.store.transaction(internal_principal(job)) as tx:
                row = (
                    tx.connection.execute(
                        select(acquisitions)
                        .where(acquisitions.c.acquisition_id == job["acquisition_id"])
                        .with_for_update()
                    )
                    .mappings()
                    .one()
                )
                expired = row["status"] == "running" and row["lease_until"] < instant()
                unknown = row["status"] in {
                    "queued",
                    "dispatching",
                    "submitted",
                } and job["claimed_at"] < instant() - timedelta(minutes=10)
                if expired or unknown:
                    status = "failed" if expired else "uncertain"
                    tx.connection.execute(
                        update(acquisitions)
                        .where(acquisitions.c.acquisition_id == row["acquisition_id"])
                        .values(
                            status=status,
                            error="Source worker lease expired"
                            if expired
                            else "Source dispatch requires reconciliation",
                            updated_at=instant(),
                        )
                    )
                    tx.connection.execute(
                        update(dispatch)
                        .where(dispatch.c.acquisition_id == row["acquisition_id"])
                        .values(status=status)
                    )
