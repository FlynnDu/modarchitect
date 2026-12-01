# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 13:31
# @Author  : Codex
# @File    : daily_training.py
"""复用采集构表和运行队列，按海豚逻辑日期封存每日训练证据。"""

from datetime import timedelta
from uuid import UUID

from .collection_tasks import BUSINESS_ZONE
from .contracts.identifiers import identity_sha256
from .runtime.store import now
from .studies import StudyExecution


def advance_daily_training(loop, owner, study_id: UUID, instant) -> None:
    """恢复未结束运行；新版等待状态可重评，封存后不变，数据截至上一业务日。"""
    application = loop.store.read(owner, study_id)
    local = instant.astimezone(BUSINESS_ZONE)
    if instant > now():
        raise ValueError("Daily training cannot use a future scheduler time")
    schedule = application["settings_json"].get("daily_training_time")
    if not schedule or application["status"] != "active" or not application["settings_json"]["auto_train"]:
        return
    cycles = loop.store.daily_cycles(owner, study_id, limit=1)
    previous = cycles[0] if cycles else None
    if previous and previous["run_id"]:
        run = loop.studies.read_run(owner, study_id, previous["run_id"])
        model_id = previous["model_id"]
        if run["status"] == "succeeded" and model_id is None:
            model = loop.studies.save_model(owner, study_id, previous["run_id"], "每日训练 " + previous["scheduled_date"].isoformat())
            model_id = UUID(str(model["model_id"]))
        loop.store.daily_training(owner, study_id, previous["scheduled_date"],
            {**previous["training_json"], "status": run["status"], "run_id": str(run["run_id"]), "error": run["error"]},
            run_id=previous["run_id"], model_id=model_id)
        if run["status"] not in {"succeeded", "failed", "cancelled"}:
            return
    day = local.date()
    study, _ = loop.studies.applied(owner, study_id)
    if (local.strftime("%H:%M") < schedule or day < application["created_at"].astimezone(BUSINESS_ZONE).date()
            or day > study["observation_end"] + timedelta(days=1)):
        return
    if previous and previous["scheduled_date"] >= day:
        # 旧周期保持原等待语义；新版仅在尚未封存数据集及运行时重评等待结果。
        waiting = previous["training_json"]["status"] in {"waiting_collection", "waiting_data", "insufficient_data", "collecting_data", "waiting_execution"}
        recheck = application["settings_json"].get("collection_timing") and waiting and previous["dataset_id"] is None and previous["run_id"] is None
        if previous["scheduled_date"] > day or (previous["training_json"]["status"] != "preparing" and not recheck):
            return
    row = loop.store.daily_training(owner, study_id, day, {"status": "preparing"},
        **({"recheck_waiting": True} if application["settings_json"].get("collection_timing") else {}))
    if row["training_json"]["status"] != "preparing":
        return
    if row["dataset_id"] is None:
        cutoff = min(day - timedelta(days=1), study["observation_end"])
        if cutoff < study["observation_start"]:
            loop.store.daily_training(owner, study_id, day, {"status": "collecting_data", "through_date": cutoff.isoformat(),
                "message": "尚无已结束的研究采集日，等待采集计划开始。"})
            return
        evidence, dataset = loop.readiness(owner, study_id, through_date=cutoff)
        if evidence["status"] != "ready":
            loop.store.daily_training(owner, study_id, day, evidence)
            return
        fingerprint = "training_input_sha256" if evidence.get("training_input_sha256") else "dataset_sha256"
        prior_digest = previous["training_json"].get(fingerprint) if previous else None
        unchanged = prior_digest == evidence[fingerprint]
        if fingerprint == "dataset_sha256":
            # 旧周期记录的是封存前摘要，仅在同实施比较时兼容；不改写旧证据。
            unchanged = unchanged or prior_digest == identity_sha256(dataset["content_json"])
        if previous and previous["training_json"]["status"] in {"succeeded", "no_new_data"} and unchanged:
            loop.store.daily_training(owner, study_id, day, {**evidence, "status": "no_new_data",
                "message": "资料与上一周期相同，本日不重复训练。"})
            return
        if dataset["content_json"].get("training_scope"):
            from .training_scope import enqueue_scope_training

            run = enqueue_scope_training(loop, owner, study, evidence, dataset)
            progress = {**run, "run_id": str(run["run_id"]), "dataset_snapshot_id": str(run["dataset_snapshot_id"])}
            loop.store.daily_training(owner, study_id, day, progress,
                dataset_id=run["dataset_snapshot_id"], run_id=run["run_id"])
            return
        sealed = loop.studies.runtime.datasets.store.save(owner, study["design_id"], dataset["content_json"], study_id=study_id)
        row = loop.store.daily_training(owner, study_id, day,
            {**evidence, "dataset_sha256": sealed["content_sha256"], "status": "preparing"}, dataset_id=sealed["dataset_id"])
    run = loop.studies.run(owner, study_id, StudyExecution(dataset_snapshot_id=row["dataset_id"], operation="train",
        include_training_diagnostics=True), "daily-training:" + day.isoformat())
    loop.store.daily_training(owner, study_id, day, {**row["training_json"], "status": run["status"]},
        dataset_id=row["dataset_id"], run_id=run["run_id"])
