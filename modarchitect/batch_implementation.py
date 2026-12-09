# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:02
# @Author  : Codex
# @File    : batch_implementation.py
"""批次协调逐地块原始绑定，复用单次实施准备及受权事务写入。"""

import logging
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from .contracts.identifiers import identity_sha256, new_uuid7
from .contracts.research.batch_implementation import BatchReceipt, BatchReceiptEntry
from .contracts.research.business_context import DirectStudyStart
from .persistence.base import DesignConflict
from .persistence.batch_implementation_store import BatchImplementationStore
from .research_applications import CollectionCoverageBlocked


logger = logging.getLogger(__name__)


class BatchImplementations:
    """全量预检后一次确认，数据库回执与后续采集执行状态分别表达。"""

    def __init__(self, applications):
        """不再装配另一套目录、科学或任务执行器。"""
        self.applications = applications
        self.store = BatchImplementationStore(
            applications.studies.runtime.designs.store
        )

    @staticmethod
    def normalized(body):
        """条目顺序无业务语义，局部样本/绑定仍保留其准确合同表达。"""
        value = body.model_dump(mode="json")
        value["entries"].sort(key=lambda row: row["client_item_id"])
        return value

    @staticmethod
    def direct(body, entry):
        """把共享准确版本装配到原单地块合同，子项无覆盖版本的入口。"""
        return DirectStudyStart(
            **entry.study.model_dump(),
            design_id=body.design_id,
            design_version_id=body.design_version_id,
        ).model_copy(update={"dataset_role": entry.dataset_role or entry.study.dataset_role})

    def requirements(self, owner, body):
        """逐地块需求检查不写占位实例，未绑定采集设置不声称可确认。"""
        self.applications.source(owner, body.design_id, body.design_version_id)
        rows = []
        for entry in sorted(body.entries, key=lambda row: row.client_item_id):
            try:
                _, _, required = self.applications.preview(
                    owner,
                    owner,
                    {"mode": "business_direct"},
                    body.design_id,
                    self.direct(body, entry),
                )
                rows.append(
                    {
                        "client_item_id": entry.client_item_id,
                        "requirements": required,
                        "valid": True,
                    }
                )
            except (ValueError, LookupError) as error:
                rows.append(
                    {
                        "client_item_id": entry.client_item_id,
                        "valid": False,
                        "message": str(error),
                    }
                )
        return {
            "entries": rows,
            "creates_records": False,
            "can_confirm": False,
            "binding_required": True,
        }

    def _prepare(self, owner, body, *, include_warnings=False):
        """沿原实施权威规则准备全部成员，任何地块阻断都不丢弃或跳过。"""
        self.applications.source(owner, body.design_id, body.design_version_id)
        prepared, rows, total = [], [], 0
        for entry in sorted(body.entries, key=lambda row: row.client_item_id):
            try:
                item = self.applications.prepare_direct(
                    owner,
                    owner,
                    {"mode": "business_direct"},
                    body.design_id,
                    self.direct(body, entry),
                    entry.collection,
                    include_warnings=include_warnings,
                )
                total += item.preview["total"]
                prepared.append((entry.client_item_id, item))
                rows.append(
                    {
                        "client_item_id": entry.client_item_id,
                        "valid": True,
                        **item.preview,
                    }
                )
            except (ValueError, LookupError) as error:
                diagnostics = (
                    {key: error.preview[key] for key in ("model_data_coverage", "frequency_alignment", "deduplication_warnings")
                     if key in error.preview}
                    if isinstance(error, CollectionCoverageBlocked) else {}
                )
                rows.append({
                    "client_item_id": entry.client_item_id,
                    "valid": False,
                    "message": str(error),
                    **diagnostics,
                })
        if total > 20000:
            raise ValueError(
                "Implementation batch exceeds 20000 total calendar occurrences"
            )
        valid = all(row["valid"] for row in rows)
        result = {
            "design_id": body.design_id,
            "design_version_id": body.design_version_id,
            "creates_records": False,
            "can_confirm": valid,
            "entries": rows,
            "total": total,
        }
        if all((entry.dataset_role or entry.study.dataset_role) == "independent_test" for entry in body.entries):
            result["recommendation"] = "当前批次仅包含独立测试地块，需配合训练地块后方可发起训练。"
        if valid:
            result["preview_sha256"] = identity_sha256(
                {
                    "design_id": str(body.design_id),
                    "design_version_id": str(body.design_version_id),
                    "entries": [
                        [label, item.preview["preview_sha256"]]
                        for label, item in prepared
                    ],
                }
            )
        return result, prepared

    def preview(self, owner, body):
        """批次摘要只依据全量成员，子预览不因展示分页裁剪核验。"""
        return self._prepare(owner, body, include_warnings=True)[0]

    def confirm(self, owner, body, key):
        """全批事务确认并封存回执；重放不重建研究或升级准确版本。"""
        digest = identity_sha256(self.normalized(body))
        previous = self.store.previous(owner, key)
        if previous is not None:
            return self.store.check_replay(previous, digest)
        checked, prepared = self._prepare(owner, body)
        if not checked["can_confirm"]:
            raise ValueError(
                "Every batch field must pass implementation checks before confirmation"
            )
        if checked["preview_sha256"] != body.preview_sha256:
            raise DesignConflict(
                "Batch preview changed; generate and confirm the current full preview"
            )
        with self.store.store.transaction(owner) as tx:
            # 锁稳定请求命名空间，而非空查询结果；同一键跨方案并发也只能确认一次。
            lock = int(
                identity_sha256(
                    [owner.company.source, owner.company.company_id, owner.subject, key]
                )[:16],
                16,
            )
            tx.connection.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock - 2**63}
            )
            tx.lock_design(body.design_id)
            previous = self.store.previous_in(tx, key)
            if previous is not None:
                return self.store.check_replay(previous, digest)
            from .persistence.shared_collection_registration import prelock_batch

            prelock_batch(tx, prepared)
            batch_id = new_uuid7()
            entries = []
            for label, item in prepared:
                child_key = "batch-member:" + identity_sha256([str(batch_id), label])
                study = self.applications.write_prepared(owner, item, child_key, tx)
                entries.append(
                    BatchReceiptEntry(
                        client_item_id=label,
                        study_id=study["study_id"],
                        observation_start=study["observation_start"],
                        observation_end=study["observation_end"],
                    )
                )
            receipt = BatchReceipt(
                batch_id=batch_id,
                design_id=body.design_id,
                design_version_id=body.design_version_id,
                preview_sha256=body.preview_sha256,
                status_url="/api/v1/research/study-batches/" + str(batch_id),
                entries=tuple(entries),
            )
            self.store.save(owner, tx, key, digest, receipt)
        # 提交后的执行失败不伪装成全批回滚；原execution_index保留下一次物化/投递资格。
        for entry in receipt.entries:
            try:
                self.applications.loop.materialize(owner, entry.study_id, limit=500)
            except (ValueError, LookupError, OperationalError):
                logger.warning(
                    "Committed batch member awaits collection recovery: %s",
                    entry.study_id,
                )
        return receipt.model_dump(mode="json")

    def read(self, owner, batch_id):
        """固定回执不变，逐实例实时状态通过原应用视图回读。"""
        row = self.store.read(owner, batch_id)
        entries = [
            {
                "client_item_id": entry["client_item_id"],
                "study_id": entry["study_id"],
                "application": self.applications.loop.view(
                    owner, UUID(entry["study_id"])
                ),
            }
            for entry in row["receipt_json"]["entries"]
        ]
        return {"receipt": row["receipt_json"], "entries": entries}
