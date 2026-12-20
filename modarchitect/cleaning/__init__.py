# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:40
# @Author  : Antigravity
# @File    : __init__.py
"""独立农学 ETL 清洗引擎与声明式契约入口。"""

from .dataset_builder import build_cleaned_study_dataset, build_observation_table, source_snapshots_to_observations
from .pipeline import CleaningEngine, CleaningResult, ExclusionReport
from .registry import OPERATORS, PRESETS, classify_variable_tier, cleaning_catalog_payload, default_cleaning_spec
from .spec import CleaningPipelineSpec, FeatureCleaningRule, VariableGuardrailTier


def uses_cleaning_pipeline(plan: dict | None) -> bool:
    """判定研究方案是否启用 2.0 资产池清洗管线（统一真源）。"""
    if not isinstance(plan, dict):
        return False
    return (
        plan.get("design_mode") == "observations"
        or plan.get("cleaning_spec") is not None
        or plan.get("dataset_policy") is not None
    )


__all__ = [
    "CleaningEngine",
    "CleaningPipelineSpec",
    "CleaningResult",
    "ExclusionReport",
    "FeatureCleaningRule",
    "OPERATORS",
    "PRESETS",
    "VariableGuardrailTier",
    "build_cleaned_study_dataset",
    "build_observation_table",
    "classify_variable_tier",
    "cleaning_catalog_payload",
    "default_cleaning_spec",
    "source_snapshots_to_observations",
    "uses_cleaning_pipeline",
]
