# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 16:46
# @Author  : Codex
# @File    : observation_products.py
"""从验收记录计算同尺度的日值和报告专用汇总。"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from statistics import mean, median, pstdev

from .contracts.identifiers import identity_sha256
from .collection_quality import validate_record_fields
from .collection_schedule import record_business_date
from .runtime.contracts import ObservationTable


_AGGREGATES = {"mean": mean, "max": max, "min": min, "median": median, "std": pstdev}


def measurement_scope(scope):
    """聚合键只包含真实对象/位置/样本，人员和计划物候日期保留为证据而非新样本。"""
    return {key: scope.get(key) for key in ("object", "point_ref", "sample_ref", "variety_no")}


def source_report_bindings(definition: dict) -> dict[str, dict]:
    """从方案取出仅供报告采用的第三方来源合同。"""
    codes = {row["variable_code"] for row in (definition.get("report") or {}).get("summaries") or ()}
    return {row["variable_code"]: row["catalog_binding"] for row in definition["collection_requirements"]
            if row["variable_code"] in codes and row["source"] == "third_party"}


def source_report_rows(bindings: dict[str, dict], sources: list[dict], start: date, end: date) -> list[dict]:
    """同一对象和日期采用最新的准确快照，并保留原始来源标识。"""
    from .input_sources.contracts import source_table

    rows = {}
    dates = {(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)}
    ordered = sorted(sources, key=lambda item: (datetime.fromisoformat(item["snapshot"]["acquired_at"]), item["snapshot_id"]))
    for evidence in ordered:
        snapshot = evidence["snapshot"]
        table = source_table(snapshot, dates)
        column, = table["columns"]
        code = column["code"]
        if bindings.get(code) != snapshot["binding"]:
            continue
        for observation in table["rows"]:
            day = date.fromisoformat(observation["business_date"])
            if start <= day <= end:
                obj = observation["object"]
                rows[identity_sha256(obj), day, code] = {
                    "object": obj, "point_ref": None, "variety_no": None, "business_date": day.isoformat(),
                    "variable_code": code, "unit": column["unit"], "value": observation["values"][code],
                    "submission_ids": [], "snapshot_id": evidence["snapshot_id"],
                    "acquired_at": datetime.fromisoformat(snapshot["acquired_at"]),
                    "temporal_support": snapshot["support"]["temporal_support"],
                }
    return list(rows.values())


def required_model_rules(definition: dict, plan: dict) -> tuple[str, ...]:
    """完整构表只检查实际进入模型的采集规则，报告任务不阻断。"""
    codes = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
             for code in recipe.get("variable_codes", ())}
    return tuple(rule["rule_code"] for rule in plan["rules"]
                 if any(item["code"] in codes for item in rule["indicators"]))


def collection_products(definition: dict, plan: dict, accepted: list[dict], *, source_rows: Sequence[dict] = ()) -> dict:
    """以完整对象、品种、采样点及业务日聚合，保留所用回执。"""
    rules = {rule["rule_code"]: rule for rule in plan["rules"]}
    summaries = {item["variable_code"]: item for item in (definition.get("report") or {}).get("summaries") or ()}
    records, errors = {}, []
    for submitted in accepted:
        rule = rules[submitted["rule_code"]]
        fields = {item["field_code"]: item for item in rule["indicators"]}
        scope = submitted["scope"]
        for observation in submitted["records"]:
            validate_record_fields(fields, observation["record_ref"], observation["measurements"])
            day = record_business_date(rule, submitted["business_date"], observation)
            record_scope = dict(scope)
            if rule.get("completion_window") is not None:
                if day != submitted["business_date"]:
                    record_scope.pop("planned_growth_stage", None)
                if observation.get("planned_growth_stage"):
                    record_scope["planned_growth_stage"] = observation["planned_growth_stage"]
            for field, value in observation["measurements"].items():
                indicator = fields[field]
                code = indicator["code"]
                key = (identity_sha256(measurement_scope(record_scope)), day, code)
                bucket = records.setdefault(key, {
                    **record_scope, "business_date": day, "variable_code": code,
                    "unit": indicator["unit"], "aggregation": indicator["requirement"].get("daily_aggregation"),
                    "unit_kind": rule.get("unit_kind", indicator.get("unit_kind", "point" if scope["point_ref"] else "field_season")),
                    "measurements": {}, "record_refs": set(), "submission_ids": set(), "source_observations": {},
                })
                ref = observation.get("source_observation_id") or (str(submitted.get("task_id", submitted["submission_id"])) + ":" + observation["record_ref"])
                previous = bucket["measurements"].setdefault(ref, value["value"])
                if previous != value["value"]:
                    raise ValueError("Conflicting collection values for the same business record")
                bucket["submission_ids"].add(str(submitted["submission_id"]))
                bucket["record_refs"].add(observation["record_ref"])
                if observation.get("source_observation_id"):
                    source = observation["source_fields"][field]
                    original = {"observation_id": observation["source_observation_id"], "revision": 1,
                                "field": source, "observed_on": day.isoformat()}
                    previous = bucket["source_observations"].setdefault(ref, original)
                    if previous != original:
                        raise ValueError("The same original observation has conflicting field provenance")

    daily, report_groups = [], defaultdict(list)
    for (object_key, day, code), bucket in sorted(records.items()):
        measurements = bucket.pop("measurements")
        values = tuple(measurements.values())
        refs = sorted(bucket.pop("submission_ids"))
        business_refs = sorted(bucket.pop("record_refs"))
        summary = summaries.get(code)
        operation = bucket["aggregation"] or (summary["operation"] if summary and code != "irrigation_depth_daily" else None)
        if operation is None and len(values) > 1:
            errors.append({**bucket, "reason": "daily_aggregation_required", "record_count": len(values)})
            continue
        daily_value = _AGGREGATES[operation](values) if operation else values[0]
        row = {**bucket, "business_date": day.isoformat(), "value": daily_value,
               "record_refs": business_refs, "submission_ids": refs}
        originals = row.pop("source_observations")
        if originals:
            row["source_observations"] = [originals[key] for key in sorted(originals)]
        if summary:
            period = day - timedelta(days=day.weekday()) if summary["period"] == "week" else day
            report_groups[object_key, period, code].append(row)
        else:
            daily.append(row)

    for row in source_rows:
        code = row["variable_code"]
        day = date.fromisoformat(row["business_date"])
        period = day - timedelta(days=day.weekday()) if summaries[code]["period"] == "week" else day
        report_groups[identity_sha256(row["object"]), period, code].append(row)

    reports = []
    for (_, period, code), rows in sorted(report_groups.items()):
        summary = summaries[code]
        static = rows[0].get("temporal_support") == "static"
        if static:
            # 静态网格值按日期展开只用于对齐，汇总仍表示一个参考值。
            rows = [max(rows, key=lambda row: (row["acquired_at"], row["snapshot_id"]))]
        first = rows[0]
        stages = {identity_sha256(row["growth_stage"]) for row in rows if row.get("growth_stage") is not None}
        uniform_stage = len(stages) == 1 and all(row.get("growth_stage") is not None for row in rows)
        result = {
            **{key: first[key] for key in ("object", "point_ref", "variety_no", "unit", "variable_code")},
            **{key: first[key] for key in ("sample_ref", "unit_kind") if key in first},
            **({"growth_stage": first["growth_stage"]} if uniform_stage else {}),
            "period_start": period.isoformat(), "period": summary["period"], "operation": summary["operation"],
            "value": _AGGREGATES[summary["operation"]]([row["value"] for row in rows]), "observed_days": 0 if static else len(rows),
            "submission_ids": sorted({ref for row in rows for ref in row["submission_ids"]}),
        }
        if "snapshot_id" in first:
            result.update(temporal_support=first["temporal_support"],
                          source_snapshot_ids=sorted({row["snapshot_id"] for row in rows}))
        reports.append(result)
    return {"daily": daily, "report_summaries": reports, "issues": errors,
            "missing_report_indicators": sorted(summaries.keys() - {row["variable_code"] for row in reports})}


def daily_model_table(definition: dict, products: dict) -> tuple[ObservationTable | None, list[str]]:
    """按实际目标尺度配对模型所用日值，保留准确回执。"""
    from .sample_datasets import sample_model_table, target_sampling_kind

    if target_sampling_kind(definition) != "field_season" or definition.get("observation_alignment"):
        return sample_model_table(definition, products)
    needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
              for code in recipe.get("variable_codes", ())}
    manual = {req["variable_code"] for req in definition["collection_requirements"]
              if req["source"] == "manual" and req["variable_code"] in needed}
    if not manual:
        return None, []
    if any(issue["variable_code"] in manual for issue in products["issues"]):
        raise ValueError("Set a daily aggregation rule for repeated model observations")
    rows, refs, varieties, lineage = {}, set(), {}, []
    for result in products["daily"]:
        code = result["variable_code"]
        if code not in manual:
            continue
        if result["point_ref"] is not None:
            raise ValueError("Point observations cannot enter a field-season dataset")
        obj, day = result["object"], result["business_date"]
        object_key = identity_sha256(obj)
        variety = result["variety_no"]
        if varieties.setdefault(object_key, variety) != variety:
            raise ValueError("A field-season model object cannot combine observations from multiple varieties")
        row = rows.setdefault((object_key, day), {"object": obj, "business_date": day, "values": {}})
        if code in row["values"]:
            raise ValueError("Multiple observations cannot supply the same field-season model value")
        row["values"][code] = result["value"]
        refs.update(result["submission_ids"])
        if result.get("source_observations"):
            lineage.append({"target": {"object": obj, "business_date": day}, "variable_code": code,
                "source_observations": result["source_observations"],
                "adoption_paths": [{"submission_ids": result["submission_ids"]}]})
    if not rows or any(row["values"].keys() != manual for row in rows.values()):
        raise ValueError("Accepted collection data does not cover the required manual model indicators")
    columns = [{key: variable[key] for key in ("code", "name", "unit")}
               for variable in definition["variables"] if variable["code"] in manual]
    if lineage:
        products["collection_lineage"] = {"format": "shared_collection_lineage_v1", "values": lineage}
    return ObservationTable.model_validate({"columns": columns, "rows": list(rows.values())}), sorted(refs)
