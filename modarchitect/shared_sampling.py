# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 10:00
# @Author  : Codex
# @File    : shared_sampling.py
"""按业务数据授权从当前企业的验收回执投影，复用原采样构表。"""

from collections import defaultdict
from datetime import datetime, timezone

from shapely.geometry import shape

from .contracts.enterprise.identity import EnterpriseAccessError
from .contracts.research.business_context import has_collection_scope
from .contracts.research.sharing import ShareAuthorization, Sharing
from .observation_alignment import excludes_incomplete
from .observation_products import collection_products, required_model_rules
from .persistence.collection_task_store import CollectionTaskStore
from .sample_datasets import validate_sample_scope


def active_grants(auth: ShareAuthorization) -> dict:
    """授权状态由持服务凭据的 AgentP 实时核验，截止时刻再由引擎校验。"""
    now = datetime.now(timezone.utc)
    grants = {}
    for grant in auth.grants:
        if (grant.target_id != auth.team_id or grant.source_id == auth.team_id
                or grant.share_id in grants or grant.valid_until and grant.valid_until <= now):
            raise EnterpriseAccessError("Data sharing grant is invalid or expired")
        grants[grant.share_id] = grant.model_dump(mode="json")
    return grants


def authorize_run(frozen: dict | None, auth: ShareAuthorization | None) -> None:
    """新运行不得仅凭历史快照、资产授权或其他团队的规则使用资料。"""
    if not frozen or not auth or auth.team_id != frozen["team_id"] or (
        active_grants(auth) != {g["share_id"]: g for g in frozen["grants"]}
    ):
        raise EnterpriseAccessError("Current authorization for the frozen observations is required")


def adoption_paths(value, origins, study_id):
    """保留每条回执的实际来源研究，不归到目标实例。"""
    paths = []
    for path in value["adoption_paths"]:
        grouped = defaultdict(list)
        for ref in path["submission_ids"]:
            grouped[origins[ref] if origins else str(study_id)].append(ref)
        for origin, refs in grouped.items():
            paths.append({**path, "study_id": origin, "submission_ids": refs})
    return paths


def target_scope(source, target, scope, source_team, target_team):
    """直接实施的季次含团队身份；逐项核实同季后只转换本次构表的对象副本。"""
    left, right = source.get("business_binding"), target.get("business_binding")
    if not left and not right:
        return scope
    if (not left or not right or left["entity_info_id"] != source_team
            or right["entity_info_id"] != target_team):
        raise EnterpriseAccessError("Study team does not match data authorization")
    keys = ("provider_name", "company_id", "entity_id", "site_id", "crop_variety_no",
            "sowing_date", "harvest_date")
    if (any(not left.get(k) or left[k] != right.get(k) for k in keys)
            or not shape(left["geometry"]).equals(shape(right["geometry"]))
            or scope["variety_no"] != left["crop_variety_no"]):
        raise ValueError("Shared field, planting season or variety differs")
    if len(source["objects"]) != 1 or len(target["objects"]) != 1:
        raise ValueError("Ambiguous direct study field")
    obj = target["objects"][0]["object"]
    if (source["objects"][0]["object"] != scope["object"] or
            any(obj[k] != scope["object"][k] for k in ("field_ref", "crop_code"))):
        raise ValueError("Shared study object differs")
    if point := scope.get("point_ref"):
        locations = [[p for p in binding["sampling_points"] if p["point_ref"] == point]
                     for binding in (left, right)]
        if any(len(items) != 1 for items in locations) or not shape(
                locations[0][0]["geometry"]).equals(shape(locations[1][0]["geometry"])):
            raise ValueError("Shared sampling location differs")
    return {**scope, "object": obj}


def shared_products(studies, owner, study, definition, sharing: Sharing, cutoff):
    """按回执和原记录定位，先校验完整原件，再按授权字段构造日值。"""
    grants = active_grants(sharing)
    grouped = defaultdict(list)
    used = set()
    for ref in sharing.records:
        if ref.share_id is None:
            if ref.team_id != sharing.team_id or ref.study_id != study["study_id"]:
                raise EnterpriseAccessError("Own records must belong to the target study")
        else:
            if (grants.get(ref.share_id, {}).get("source_id") != ref.team_id
                    or ref.study_id == study["study_id"] or not ref.team_name.strip()):
                raise EnterpriseAccessError("Shared record does not match its data grant")
            used.add(ref.share_id)
        grouped[ref.study_id].append(ref)
    if used != grants.keys():
        raise ValueError("Unused sharing grant")

    store = CollectionTaskStore(studies.runtime.designs.store)
    # 即使投影完全来自其他研究，目标已下达的必需任务仍遵循原完整性策略。
    grouped.setdefault(study["study_id"], [])
    requirements = {r["variable_code"]: r for r in definition["collection_requirements"]}
    needed = {code for recipe in definition["input_recipes"].values()
              if recipe.get("kind") == "observations" for code in recipe.get("variable_codes", ())}
    rules, accepted, origins = [], [], []
    seen = set()
    for source_id, refs in grouped.items():
        own = source_id == study["study_id"]
        if own:
            source, source_plan = study, definition
        else:
            source, version = studies.applied(owner, source_id, for_execution=True)
            source_plan = version["definition"]["research_plan"]
        context = source["context_json"]
        if (not has_collection_scope(context) or context.get("dataset_role") == "independent_test"
                or len({ref.team_id for ref in refs}) > 1):
            raise EnterpriseAccessError("Invalid source study")
        source_requirements = {r["variable_code"]: r for r in source_plan["collection_requirements"]}
        plan = store.plan(owner, source_id)
        if not refs and not plan:
            continue
        if not plan:
            raise LookupError("Source plan not found")
        by_code = {rule["rule_code"]: rule for rule in plan["rules"]}
        required = required_model_rules(definition, plan) if own and not excludes_incomplete(definition) else ()
        rows = store.accepted(owner, source_id, study["observation_start"], cutoff or study["observation_end"],
                              require_complete_rules=required)
        records = {(row["submission_id"], row["task_id"], record["record_ref"]): (row, record)
                   for row in rows for record in row["records"]}
        for ref in refs:
            key = (ref.submission_id, ref.task_id, ref.record_ref)
            if key not in records:
                raise LookupError("Accepted source record not found")
            row, record = records[key]
            rule = by_code[row["rule_code"]]
            fields = {item["field_code"]: item for item in rule["indicators"]}
            selected = []
            for field in ref.fields:
                if field not in fields or field not in record["measurements"] or (*key, field) in seen:
                    raise ValueError("Duplicate or unknown accepted field")
                seen.add((*key, field))
                item = fields[field]
                code = item["code"]
                if (code not in needed or code not in requirements or
                        source_requirements.get(code) != requirements[code]):
                    raise ValueError("Shared indicator differs from target collection contract")
                selected.append(item)
            rule_code = str(len(rules))
            rules.append({**rule, "rule_code": rule_code, "indicators": selected})
            projected = {**record, "measurements": {k: record["measurements"][k] for k in ref.fields}}
            scope = target_scope(context, study["context_json"], row["scope"], ref.team_id, sharing.team_id)
            accepted.append({**row, "rule_code": rule_code, "records": [projected], "scope": scope})
            origins.append({**ref.model_dump(mode="json"), "readonly": ref.share_id is not None,
                            "source_object": row["scope"]["object"],
                            "field_codes": {i["field_code"]: i["code"] for i in selected}})
    products = collection_products(definition, {"rules": rules}, accepted)
    if products["issues"]:
        raise ValueError("Shared records do not have a valid daily aggregation")
    for row in products["daily"]:
        sample = {"point_ref": row["point_ref"]} if row.get("point_ref") else None
        validate_sample_scope(study, {"rows": [{**row, "sample": sample}]})
        binding = study["context_json"].get("business_binding")
        if binding and binding["crop_variety_no"] != row["variety_no"]:
            raise ValueError("Shared variety differs from the target study")
    return products, {**sharing.model_dump(mode="json", exclude={"records"}), "records": origins}
