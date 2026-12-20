# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 22:10
# @Author  : Codex
# @File    : dataset_partitions.py
"""独立地块隔离与冻结行统计，训练和独立评分共用同一证据边界。"""

from shapely.geometry import shape

from .contracts.identifiers import identity_sha256


class PartitionViolation(ValueError):
    """分区泄漏为拒绝执行的合同错误，不能降级为资料等待。"""


def field_boundaries(study: dict) -> list[tuple[tuple, object]]:
    """只认可完整真实地块边界，点位或名称不构成独立测试证据。"""
    context = study["context_json"]
    units = context.get("field_units", [])
    if not units:
        raise PartitionViolation("Independent testing requires frozen physical field boundaries")
    expected = {row["object"]["field_ref"] for row in context.get("objects", [])}
    if expected and expected != {row["object"]["field_ref"] for row in units}:
        raise PartitionViolation("Independent testing requires boundaries for every physical field")
    result = []
    for unit in units:
        boundary = shape(unit["geometry"])
        if boundary.geom_type not in {"Polygon", "MultiPolygon"} or not boundary.is_valid or boundary.area <= 0:
            raise PartitionViolation("Independent testing requires valid complete field polygons")
        # field_ref 不含种植季；同一物理地块换作物/季节仍不是独立新地块。
        identity = (unit["object"]["field_ref"],)
        result.append((identity, boundary))
    return result


def validate_partition_fields(training: list[dict], independent: list[dict]) -> None:
    """测试地块与任一训练地块不能同源或空间重叠，接壤但不相交面积可接受。"""
    if not independent:
        return
    left = [entry for study in training for entry in field_boundaries(study)]
    right = [entry for study in independent for entry in field_boundaries(study)]
    for identity, boundary in left:
        for other_id, other in right:
            if identity == other_id or boundary.equals(other) or boundary.intersection(other).area > 1e-12:
                raise PartitionViolation("Training and independent test physical fields overlap")


def original_references(content: dict) -> tuple[set, set, set]:
    """从已验收逐值血缘提取原始身份，不以各研究采用回执冒充原始隔离。"""
    observations, submissions = set(), set(content.get("collection_submission_ids", []))
    for value in content.get("collection_lineage", {}).get("values", []):
        for source in value["source_observations"]:
            for key in ("observation_id", "source_observation_id"):
                if source.get(key):
                    observations.add(source[key])
            for key in ("submission_id", "collection_submission_id", "capture_id"):
                if source.get(key):
                    submissions.add(source[key])
    sources = set(content.get("source_snapshot_ids", []))
    sources.update(content.get("exploration", {}).get("source_snapshot_ids", []))
    return observations, submissions, sources


def validate_partition_originals(training: dict, independent: dict) -> None:
    """相同原始观测、提交或来源快照不能跨入拟合和独立测试两边。"""
    if any(left & right for left, right in zip(original_references(training), original_references(independent))):
        raise PartitionViolation("Training and independent test partitions share original observations or submissions")


def training_cutoff(definition: dict, table: dict) -> str | None:
    """读取组件实际拟合参数或同一运行时截止规则，不另定随机划分。"""
    from .contracts.research.plans import TRAINING_CUTOFF, ResearchPlan
    from .runtime.evaluation_ops import configuration
    from .runtime.preparation import _training_cutoff

    runtime = any(TRAINING_CUTOFF in recipe.get("runtime_fields", {}).values() for recipe in definition["input_recipes"].values())
    cutoff = _training_cutoff(ResearchPlan.model_validate(definition), table) if runtime else None
    cutoffs = set()
    for recipe in definition["input_recipes"].values():
        if recipe["kind"] == "configuration":
            parameters = configuration(recipe, definition, table, training_cutoff=cutoff)
            value = parameters.get("training_end") or parameters.get("fit_through")
            if value:
                cutoffs.add(value)
    if len(cutoffs) > 1:
        return None
    return next(iter(cutoffs), cutoff)


def unmatched_rows(content: dict) -> int:
    """按未配成完整行的对象/日期/样本计数，避免一行缺多字段重复计数。"""
    values = content.get("observation_alignment", {}).get("excluded_source_values", [])
    identities = {identity_sha256(value["target_identity"]) for value in values}
    if content.get("exploration"):
        # 探索以真实采收为锚，向前未找到同阶段土检的采收也须逐样方计入。
        identities.update(identity_sha256(row["identity"]) for row in content["observation_alignment"].get("excluded_rows", []))
    # 自动来源组装排除项是完整行记录；保留其精确身份，而非当作独立重复。
    identities.update(identity_sha256({key: value.get(key) for key in ("object", "business_date", "sample")})
                      for value in content.get("excluded_source_rows", []))
    return len(identities)


def partition_unmatched(parts: list[tuple[dict, dict]]) -> int:
    """汇集成员未配对证据后去重，不遗漏第三方来源装配时排除的行。"""
    if len(parts) == 1 and parts[0][1].get("exploration"):
        return unmatched_rows(parts[0][1])
    return unmatched_rows({"observation_alignment": {"excluded_source_values": [
        value for _, content in parts for value in content.get("observation_alignment", {}).get("excluded_source_values", [])]},
        "excluded_source_rows": [value for _, content in parts for value in content.get("excluded_source_rows", [])]})


def dataset_summary(content: dict, definition: dict, *, cutoff: str | None = None) -> dict:
    """从冻结内容确定行数；历史快照只读计算，不回写摘要或观测。"""
    if "dataset_summary" in content:
        return content["dataset_summary"]
    rows = content["observations"]["rows"]
    kinds = {(row.get("sample") or {}).get("kind", "field_season") for row in rows}
    unit = next(iter(kinds)) if len(kinds) == 1 else "mixed"
    labels = {"quadrat": "样方", "plant": "样株", "point": "采样点", "field_season": "地块种植季", "mixed": "混合观测单元"}
    cleaning = definition.get("cleaning_spec") or {}
    time_axis = (content.get("cleaning_report") or {}).get("time_axis")
    if time_axis is None and cleaning:
        if cleaning.get("row_grain") == "field_season":
            time_axis = "season"
        elif (cleaning.get("time_alignment") or {}).get("anchor_mode") == "calendar_grid" and (cleaning.get("time_alignment") or {}).get("bucket_days", 1) > 1:
            time_axis = "period"
        else:
            time_axis = "day"
    if time_axis == "season":
        org_label = "按 %s（整季汇总）组织" % labels[unit]
    elif time_axis == "period":
        org_label = "按 %s × 观察周期 组织" % labels[unit]
    else:
        org_label = "按 %s × 数据日期 组织" % labels[unit]
    organization = {"organization_unit": unit, "organization_unit_label": org_label}
    if content.get("prediction_mode") or content.get("external_validation"):
        # 事后应用不属于训练、开发或原冻结测试分区。
        return {**organization, "total_rows": len(rows), "independent_test_rows": 0,
                "training_rows": 0, "dev_validation_rows": 0, "unmatched_count": 0, "training_cutoff": None}
    if content.get("exploration") and content.get("independent_validation"):
        # 评分专用快照只含训练时已选定的独立行。配对排除证据及时间切分仍属于原训练快照。
        return {**organization, "total_rows": len(rows), "independent_test_rows": len(rows),
                "training_rows": 0, "dev_validation_rows": 0, "unmatched_count": 0, "training_cutoff": None}
    split_unit = (definition.get("evaluation") or {}).get("split_unit")
    if split_unit == "field_season":
        try:
            from .contracts.research.plans import ResearchPlan
            from .runtime.preparation import _field_season_holdout

            cutoff, holdout_objects = _field_season_holdout(ResearchPlan.model_validate(definition), content["observations"])
            holdout_set = {(obj["field_ref"], obj["crop_code"], obj["season_ref"]) for obj in holdout_objects}
            training = sum(
                (row["object"]["field_ref"], row["object"]["crop_code"], row["object"]["season_ref"]) not in holdout_set
                for row in rows
            )
        except ValueError:
            cutoff = None
            training = None
    else:
        try:
            cutoff = cutoff or training_cutoff(definition, content["observations"])
        except ValueError:
            # 历史草量快照可能尚不能确定留出边界；未知不冒充零行或回写历史。
            cutoff = None
        training = sum(row["business_date"] <= cutoff for row in rows) if cutoff else None
    independent = content.get("independent_test", {})
    test_rows = len(independent.get("observations", {}).get("rows", []))
    return {"total_rows": len(rows) + test_rows, "training_rows": training,
            "dev_validation_rows": len(rows) - training if training is not None else None,
            "independent_test_rows": test_rows,
            "unmatched_count": unmatched_rows(content) + independent.get("unmatched_count", 0),
            **organization,
            "training_cutoff": cutoff}
