# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:42
# @Author  : Antigravity
# @File    : registry.py
"""农学清洗算子注册表、3 套标准预设与变量红/黄/绿三档护栏分类器。"""

from __future__ import annotations

from typing import Any

from .spec import CleaningPipelineSpec, VariableGuardrailTier

_FORBIDDEN_KEYWORDS = (
    "yield",
    "harvest",
    "fresh_mass",
    "dry_mass",
    "fruit_weight",
    "fruit_count",
    "irrigat",
    "fertiliz",
    "pesticide",
    "sowing",
    "precip",
    "rain",
    "rainfall",
)

_CONTINUOUS_PHYSICAL_KEYWORDS = (
    "temp",
    "humid",
    "rh",
    "vpd",
    "rad",
    "ppfd",
    "par",
    "co2",
    "wind",
    "soil_moist",
    "vwc",
    "ec",
    "ndvi",
    "evi",
    "lai",
    "gdd",
    "light",
    "pressure",
)


def classify_variable_tier(code: str, role: str = "", source_channel: str = "") -> VariableGuardrailTier:
    """按农学语义与变量角色归入三档防泄漏护栏。"""
    norm_role = (role or "").strip().lower()
    norm_code = (code or "").strip().lower()
    norm_source = (source_channel or "").strip().lower()
    if norm_role in {"target", "validation", "label", "outcome"}:
        return "forbidden"
    if any(token in norm_code for token in _FORBIDDEN_KEYWORDS):
        return "forbidden"
    if norm_source in {"weather", "satellite", "iot", "soil"} or any(
        token in norm_code for token in _CONTINUOUS_PHYSICAL_KEYWORDS
    ):
        return "controlled_physical"
    return "train_fit_only"


OPERATORS: dict[str, dict[str, Any]] = {
    "none": {
        "code": "none",
        "label": "不补值（原样保留或由完整度门禁剔除）",
        "tier": "all",
        "execution_phase": "pre_split",
        "requires_max_gap": False,
        "description": "严格忠实于原始实测值，不做任何人工插值。",
    },
    "linear_gap": {
        "code": "linear_gap",
        "label": "受限线性插值（按最大缺口天数）",
        "tier": "controlled_physical",
        "execution_phase": "pre_split",
        "requires_max_gap": True,
        "max_gap_default": 3,
        "description": "仅适用于温度/辐射/含水率等连续物理量，超出最大缺口天数的断层不补值，并标记 value_origin=imputed。",
    },
    "ffill_limit": {
        "code": "ffill_limit",
        "label": "受限前向填充（不跨未来防泄漏）",
        "tier": "controlled_physical",
        "execution_phase": "pre_split",
        "requires_max_gap": True,
        "max_gap_default": 2,
        "description": "仅引用历史最近观测，绝不偷看未来日期，适用于土壤含水率/棚室微环境短时断流。",
    },
    "satellite_smooth": {
        "code": "satellite_smooth",
        "label": "遥感过境平滑补齐（云遮蔽窗口）",
        "tier": "controlled_physical",
        "execution_phase": "pre_split",
        "requires_max_gap": True,
        "max_gap_default": 7,
        "description": "面向 NDVI/EVI/LAI 等卫星重访周期指标，在云遮蔽窗内线性平滑并记录血缘。",
    },
    "train_median": {
        "code": "train_median",
        "label": "训练集内中位数填充（防泄漏）",
        "tier": "train_fit_only",
        "execution_phase": "train_fit_only",
        "requires_max_gap": False,
        "description": "宽表构表阶段保持空值，仅在模型训练切分后于训练集 fit 再 transform 验证集。",
    },
    "train_mean": {
        "code": "train_mean",
        "label": "训练集内均值填充（防泄漏）",
        "tier": "train_fit_only",
        "execution_phase": "train_fit_only",
        "requires_max_gap": False,
        "description": "仅在训练切分后的训练集内计算均值并应用，避免跨样本分布泄漏。",
    },
    "knn_imputer": {
        "code": "knn_imputer",
        "label": "训练集内 KNN 近邻填充（防泄漏）",
        "tier": "train_fit_only",
        "execution_phase": "train_fit_only",
        "requires_max_gap": False,
        "description": "适用于高维农学特征，严格延迟至训练切分后在训练集内拟合。",
    },
}

PRESETS: dict[str, dict[str, Any]] = {
    "strict_research": {
        "preset_id": "strict_research",
        "label": "严谨科研（同日零插值）",
        "summary": "严格同日实测对齐，异常物理值剔除，缺失行排除，适合同步观测机理试验。",
        "spec": {
            "version": "2.0",
            "preset_id": "strict_research",
            "row_grain": "point_day",
            "time_basis": "same_day",
            "time_alignment": {
                "anchor_mode": "same_day",
                "bucket_days": 1,
                "default_lookback_days": 0,
                "default_window_op": "asof_latest",
                "allow_future_days": 0,
            },
            "deduplication": "latest_revision",
            "default_scale_aggregation": "mean",
            "outlier_policy": "physical_bounds_reject",
            "incomplete_rows": "exclude",
            "min_required_rows": 10,
            "feature_rules": {},
        },
    },
    "standard_field": {
        "preset_id": "standard_field",
        "label": "田间标准（按目标日回溯对齐）",
        "summary": "以目标指标观测日为锚点，自动向前 7 天匹配错期采集的特征项，并支持地块级气象/灌溉广播。",
        "spec": {
            "version": "2.0",
            "preset_id": "standard_field",
            "row_grain": "quadrat_day",
            "time_basis": "window_aggregate",
            "time_alignment": {
                "anchor_mode": "target_driven",
                "bucket_days": 7,
                "default_lookback_days": 7,
                "default_window_op": "asof_latest",
                "allow_future_days": 0,
                "non_overlapping": True,
                "season_carry_slow_features": True,
            },
            "deduplication": "latest_revision",
            "default_scale_aggregation": "mean",
            "outlier_policy": "physical_bounds_flag",
            "incomplete_rows": "preserve_target",
            "min_required_rows": 10,
            "feature_rules": {},
        },
    },
    "continuous_iot": {
        "preset_id": "continuous_iot",
        "label": "连续监测（按周分桶多源融合）",
        "summary": "按固定 7 天时间桶自动聚合错期人工/气象/遥感数据，兼顾连续物理量受限补缺。",
        "spec": {
            "version": "2.0",
            "preset_id": "continuous_iot",
            "row_grain": "plot_day",
            "time_basis": "window_aggregate",
            "time_alignment": {
                "anchor_mode": "calendar_grid",
                "bucket_days": 7,
                "default_lookback_days": 7,
                "default_window_op": "window_mean",
                "allow_future_days": 0,
            },
            "deduplication": "mean_same_slot",
            "default_scale_aggregation": "mean",
            "outlier_policy": "iqr_flag",
            "incomplete_rows": "exclude",
            "min_required_rows": 15,
            "feature_rules": {},
        },
    },
}


def default_cleaning_spec(preset_id: str = "strict_research") -> CleaningPipelineSpec:
    """按预设名构造经过契约校验的默认清洗规则。"""
    raw = PRESETS.get(preset_id, PRESETS["strict_research"])["spec"]
    return CleaningPipelineSpec.model_validate(raw)


WINDOW_OPS: list[dict[str, str]] = [
    {"code": "asof_latest", "label": "取最近一次实测", "short_label": "最近实测"},
    {"code": "window_mean", "label": "取窗口平均值", "short_label": "均值"},
    {"code": "window_median", "label": "取窗口中位数", "short_label": "中位数"},
    {"code": "window_std", "label": "取窗口标准差", "short_label": "标准差"},
    {"code": "window_sum", "label": "窗口内累计求和", "short_label": "累计求和"},
    {"code": "window_max", "label": "取窗口最大值", "short_label": "最大值"},
    {"code": "window_min", "label": "取窗口最小值", "short_label": "最小值"},
]

SCALE_AGGREGATIONS: list[dict[str, str]] = [
    {"code": "mean", "label": "均值"},
    {"code": "median", "label": "中位数"},
    {"code": "std", "label": "标准差"},
    {"code": "sum", "label": "累计求和"},
    {"code": "max", "label": "最大值"},
    {"code": "min", "label": "最小值"},
]


def cleaning_catalog_payload() -> dict[str, Any]:
    """返回前后端与文档共享的唯一算子与预设元数据目录。"""
    return {
        "spec_version": "2.0",
        "presets": list(PRESETS.values()),
        "operators": list(OPERATORS.values()),
        "window_ops": list(WINDOW_OPS),
        "scale_aggregations": list(SCALE_AGGREGATIONS),
        "guardrail_tiers": {
            "forbidden": "红线禁补：目标变量 Y、灌溉/施肥/农事事件、降雨量严格禁止任何插补。",
            "controlled_physical": "黄线受控：连续物理特征 X 允许受限时间插值/前向填充/遥感平滑，须设最大缺口天数并记录 imputed 血缘。",
            "train_fit_only": "绿线后置：统计类 ML 填充延迟至训练切分后仅在训练集内 fit-transform，严禁泄漏。",
        },
    }
