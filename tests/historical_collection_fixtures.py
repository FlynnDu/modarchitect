# -*- coding: utf-8 -*-
# @Time    : 2026/12/11 22:33
# @Author  : Codex
# @File    : historical_collection_fixtures.py
"""构造旧版已持久化的独立采用待办，保留真实约束，不替换新登记规则。"""

from sqlalchemy import insert

from batch_shared_fixtures import SCOPE, publish, binding, application_payload
from manual_dispatch_fixtures import materialize_study
from modarchitect.collection_task_contracts import CollectionTaskRequest, _scope
from modarchitect.contracts.identifiers import identity_sha256, new_uuid7
from modarchitect.contracts.research.business_context import DirectStudyStart
from modarchitect.contracts.research.collection_application import ActivateCollection
from modarchitect.observation_alignment import default_alignment_settings
from modarchitect.persistence.base import internal_principal, now
from modarchitect.persistence.bulk_insert import insert_rows
from modarchitect.persistence.collection_tables import applications, events, execution_index
from modarchitect.persistence.shared_collection_registration import register_events
from modarchitect.persistence.shared_collection_tables import jobs, members
from modarchitect.research_applications import ResearchApplications
from modarchitect.shared_collection_rules import member_window, physical_signature
from modarchitect.studies import ResearchStudies
from modarchitect.study_calendar import RULE_VIEW_ONLY_KEYS


def legacy_separate_study(client, site, source_job, *, target_job_id=None, materialize=True):
    """仅播种旧版合法记录形态；后续查询/采用全部通过当前公开HTTP验证。"""
    saved, version = publish(client)
    payload = application_payload(client, binding(saved, version, site=site))
    service = ResearchApplications(ResearchStudies(client.app.state.research_runtime))
    owner = internal_principal({"source": SCOPE["provider_name"], "company_id": SCOPE["company_id"], "subject": "business_api"})
    prepared = service.prepare_direct(owner, owner, {"mode": "business_direct"},
        DirectStudyStart.model_validate(payload["study"]).design_id,
        DirectStudyStart.model_validate(payload["study"]), ActivateCollection.model_validate(payload["collection"]))
    store = service.studies.runtime.designs.store
    with store.transaction(owner) as tx:
        study = {**service.studies.create(owner, prepared.body, str(new_uuid7()),
            prepared_context=prepared.context, transaction=tx), "context_json": prepared.context}
        service.loop.manual.store.save_plan(owner, study,
            [{key: value for key, value in rule.items() if key not in RULE_VIEW_ONLY_KEYS}
             for rule in prepared.required["manual_rules"]], transaction=tx)
        settings = {**prepared.collection.model_dump(mode="json"), "occurrence_count": len(prepared.occurrences),
            **default_alignment_settings(prepared.preview["model_data_coverage"]),
            "automatic_rules": prepared.required["automatic_rules"], "growth_stage_templates": prepared.required["growth_stage_templates"],
            "collection_timing": prepared.source["definition"]["research_plan"]["collection_timing"]}
        tx.connection.execute(insert(applications).values(study_id=study["study_id"], design_id=study["design_id"],
            request_sha256=identity_sha256(prepared.collection.model_dump(mode="json", exclude={"daily_training_time"})),
            settings_json=settings, status="active", training_json={"status": "collecting_data"}))
        calendar = [{**row, "event_id": new_uuid7(), "study_id": study["study_id"], "status": "planned"}
                    for row in prepared.occurrences]
        insert_rows(tx.connection, events, calendar)
        selected = next(row for row in calendar if row["kind"] == "manual"
            and row["business_date"].isoformat() == source_job["window"]["start_date"]
            and row["spec"]["rule"]["archive"]["profile_code"] == source_job["scope"]["profile_code"])
        rule = selected["spec"]["rule"]
        scope = _scope(study, rule, CollectionTaskRequest.model_validate(selected["spec"]["request"]), require_stage=False)
        signature = physical_signature(study["context_json"], rule, scope)
        job_id = target_job_id or new_uuid7()
        if target_job_id is None:
            from modarchitect.shared_collection_rules import physical_bucket

            tx.connection.execute(insert(jobs).values(job_id=job_id, resource_scope_id=tx._scope_id(),
                subject=owner.subject, collector_ref=scope["collector_ref"], signature_json=signature,
                bucket_sha256=identity_sha256(signature), physical_sha256=physical_bucket(signature),
                crop_variety_no=scope["variety_no"], **signature["business_context"]))
        tx.connection.execute(insert(members).values(member_id=new_uuid7(), job_id=job_id, study_id=study["study_id"],
            event_id=selected["event_id"], rule_code=rule["rule_code"], rule_json=rule,
            **member_window(rule, selected["business_date"])))
        register_events(tx, study, [row for row in calendar if row["event_id"] != selected["event_id"]])
        tx.connection.execute(insert(execution_index).values(study_id=study["study_id"],
            owner_json={"source": owner.company.source, "company_id": owner.company.company_id, "subject": owner.subject},
            last_tick=now(), manual_dispatch_after=now()))
    if materialize:
        materialize_study(client, str(study["study_id"]))
    return str(study["study_id"])
