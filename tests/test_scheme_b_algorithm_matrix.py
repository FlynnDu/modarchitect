# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 23:25
# @Author  : Antigravity
# @File    : test_scheme_b_algorithm_matrix.py
"""方案 B 全算法矩阵端到端验证：多地块/多样方/错开日期/特征缺失防泄漏填补/地块聚合/周期/整季切分。"""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
import json

import numpy as np
import pytest

from components.adaptive_regression.component import predict as adaptive_predict, train as adaptive_train
from components.extended_tabular.component import predict as ext_predict, train as ext_train
from components.extended_tabular.specs import SEEDED
from components.sample_learning.component import predict as sample_predict, train as sample_train
from components.sigmoid_curves.component import predict as curve_predict, train as curve_train
from components.training_diagnostics.adaptive import diagnose as diagnose_v2
from components.training_diagnostics.component import diagnose as diagnose_v1
from modarchitect.cleaning import CleaningEngine, CleaningPipelineSpec, build_observation_table
from modarchitect.cleaning.spec import FeatureCleaningRule, TimeAlignmentRule
from modarchitect.dataset_partitions import dataset_summary
from modarchitect.runtime.contracts import ObservationTable
from modarchitect.runtime.evaluation_ops import evaluate
from modarchitect.runtime.preparation import _field_season_holdout, validate_sampling_units


def _mock_definition(
    *,
    cleaning_spec: CleaningPipelineSpec,
    split_unit: str = "time",
    component_code: str = "random_forest_training",
    component_revision: int = 2,
) -> dict:
    """构造最小合法 2.0 观测研究方案定义，供契约准备、宽表映射与摘要校验共用。"""
    return {
        "schema_version": "1.5",
        "name": "番茄多地块多尺度验证方案",
        "question": "验证多地块、多样方、错开日期、特征缺失与多时间轴训练链路",
        "objective": "prediction",
        "purpose": "train",
        "crop_code": "tomato",
        "design_mode": "observations",
        "cleaning_spec": cleaning_spec.model_dump(mode="json"),
        "variables": [
            {
                "code": "soil_n_mg_kg",
                "name": "土壤硝态氮",
                "definition_version": "1.0.0",
                "description": "播前土壤硝态氮含量",
                "value_type": "number",
                "unit": "mg/kg",
                "role": "covariate",
            },
            {
                "code": "irrigation_mm",
                "name": "阶段灌溉量",
                "definition_version": "1.0.0",
                "description": "地块灌溉累积水量",
                "value_type": "number",
                "unit": "mm",
                "role": "driver",
            },
            {
                "code": "plant_height_cm",
                "name": "植株高度",
                "definition_version": "1.0.0",
                "description": "样方实测株高",
                "value_type": "number",
                "unit": "cm",
                "role": "driver",
            },
            {
                "code": "fruit_fresh_mass",
                "name": "商品果鲜重",
                "definition_version": "1.0.0",
                "description": "样方批次采收鲜重",
                "value_type": "number",
                "unit": "kg",
                "role": "target",
            },
        ],
        "collection_requirements": [
            {
                "code": "req_soil_n",
                "variable_code": "soil_n_mg_kg",
                "source": "manual",
                "catalog_binding": {
                    "kind": "sampling_indicator",
                    "code": "soil_n_mg_kg",
                    "definition_version": "1.0.0",
                    "contract_sha256": "1" * 64,
                    "value_nature": "observed",
                },
                "method": {
                    "protocol_code": "soil_protocol",
                    "protocol_version": "1.0.0",
                    "method_code": "soil_test",
                    "instructions": "采集 0-20cm 土样测定硝态氮",
                },
                "unit_kind": "field_season",
                "minimum_observations_per_unit": 1,
                "minimum_independent_units": 1,
                "required_for": ["train"],
            },
            {
                "code": "req_irrig",
                "variable_code": "irrigation_mm",
                "source": "manual",
                "catalog_binding": {
                    "kind": "sampling_indicator",
                    "code": "irrigation_mm",
                    "definition_version": "1.0.0",
                    "contract_sha256": "2" * 64,
                    "value_nature": "observed",
                },
                "method": {
                    "protocol_code": "irrig_protocol",
                    "protocol_version": "1.0.0",
                    "method_code": "irrigation_log",
                    "instructions": "记录整地块日灌溉水量",
                },
                "unit_kind": "field_season",
                "minimum_observations_per_unit": 1,
                "minimum_independent_units": 1,
                "required_for": ["train"],
            },
            {
                "code": "req_height",
                "variable_code": "plant_height_cm",
                "source": "manual",
                "catalog_binding": {
                    "kind": "sampling_indicator",
                    "code": "plant_height_cm",
                    "definition_version": "1.0.0",
                    "contract_sha256": "3" * 64,
                    "value_nature": "observed",
                },
                "method": {
                    "protocol_code": "height_protocol",
                    "protocol_version": "1.0.0",
                    "method_code": "ruler_measure",
                    "instructions": "测量样方平均株高",
                },
                "unit_kind": "quadrat",
                "minimum_observations_per_unit": 1,
                "minimum_independent_units": 1,
                "required_for": ["train"],
            },
            {
                "code": "req_fruit",
                "variable_code": "fruit_fresh_mass",
                "source": "manual",
                "catalog_binding": {
                    "kind": "sampling_indicator",
                    "code": "fruit_fresh_mass",
                    "definition_version": "1.0.0",
                    "contract_sha256": "4" * 64,
                    "value_nature": "observed",
                },
                "method": {
                    "protocol_code": "harvest_protocol",
                    "protocol_version": "1.0.0",
                    "method_code": "batch_weigh",
                    "instructions": "称量样方商品果批次鲜重",
                },
                "unit_kind": "quadrat",
                "minimum_observations_per_unit": 1,
                "minimum_independent_units": 1,
                "required_for": ["train"],
            },
        ],
        "composition": {
            "inputs": [
                {
                    "code": "obs",
                    "name": "观测数据",
                    "role": "driver",
                    "data_type": {
                        "semantic": "research_observation_table",
                        "shape": "table",
                        "unit": "1",
                        "alignment": "business_date",
                    },
                },
                {
                    "code": "cfg",
                    "name": "训练参数",
                    "role": "parameter",
                    "data_type": {
                        "semantic": "component_configuration",
                        "shape": "bundle",
                        "unit": "1",
                        "alignment": "static",
                    },
                },
            ],
            "nodes": [
                {
                    "code": "learner",
                    "component": {"code": component_code, "revision": component_revision},
                    "bindings": [
                        {"port": "observations", "source": {"node": None, "port": "obs"}},
                        {"port": "request", "source": {"node": None, "port": "cfg"}},
                    ],
                }
            ],
            "outputs": [
                {"code": "pred", "source": {"node": "learner", "port": "predictions"}},
            ],
        },
        "input_recipes": {
            "obs": {
                "kind": "observations",
                "variable_codes": ["soil_n_mg_kg", "irrigation_mm", "plant_height_cm", "fruit_fresh_mass"],
            },
            "cfg": {
                "kind": "configuration",
                "value": {
                    "features": ["soil_n_mg_kg", "irrigation_mm", "plant_height_cm"],
                    "targets": ["fruit_fresh_mass"],
                },
                "runtime_fields": {"training_end": "training_holdout_cutoff_date"},
            },
        },
        "evaluation": {
            "target_codes": ["fruit_fresh_mass"],
            "purpose": "independent_prediction",
            "split_unit": split_unit,
            "success_criteria": "RMSE 达标",
            "training_percent": 75,
        },
    }


def _multi_plot_staggered_observations() -> tuple[list[dict], dict[int, dict[str, str]]]:
    """2 个地块 × 2 个样方 × 8 次采收，包含播前土壤、错开日期灌溉、偶发漏测株高。"""
    site_map = {
        101: {"field_ref": "plot_101", "crop_code": "tomato", "season_ref": "2026S1"},
        102: {"field_ref": "plot_102", "crop_code": "tomato", "season_ref": "2026S1"},
    }
    obs: list[dict] = []
    start = date(2026, 5, 1)
    for site_idx, site_id in enumerate((101, 102)):
        # 播前一次性土壤测试（跨季沿用）
        obs.append(
            {
                "site_id": site_id,
                "field_ref": site_map[site_id]["field_ref"],
                "point_ref": "",
                "season_ref": "2026S1",
                "crop_code": "tomato",
                "unit_kind": "field_season",
                "item_code": "soil_test",
                "observed_on": date(2026, 4, 15),
                "revision": 1,
                "void_reason": "",
                "measurements_json": {"soil_n_mg_kg": 80.0 + site_idx * 15.0},
            }
        )
        for step in range(8):
            harvest_day = start + timedelta(days=step * 7 + 5)
            irrig_day = harvest_day - timedelta(days=2)
            height_day = harvest_day - timedelta(days=1)
            irrig = 10.0 + step * 1.5 + site_idx * 2.0
            obs.append(
                {
                    "site_id": site_id,
                    "field_ref": site_map[site_id]["field_ref"],
                    "point_ref": "",
                    "season_ref": "2026S1",
                    "crop_code": "tomato",
                    "unit_kind": "field_season",
                    "item_code": "daily_irrigation",
                    "observed_on": irrig_day,
                    "revision": 1,
                    "void_reason": "",
                    "measurements_json": {"irrigation_mm": irrig},
                }
            )
            for q_idx, point_ref in enumerate(("Q-A", "Q-B")):
                height = 45.0 + step * 6.0 + q_idx * 3.0 + site_idx * 2.0
                # 模拟真实田间漏测：第 2 轮和第 7 轮的 Q-B 未测株高（分别落在训练集与验证集）
                if not (step in {2, 6} and point_ref == "Q-B"):
                    obs.append(
                        {
                            "site_id": site_id,
                            "field_ref": site_map[site_id]["field_ref"],
                            "point_ref": point_ref,
                            "sample_ref": point_ref,
                            "crop_variety_no": "TOM-01",
                            "season_ref": "2026S1",
                            "crop_code": "tomato",
                            "unit_kind": "quadrat",
                            "item_code": "plant_growth",
                            "observed_on": height_day,
                            "revision": 1,
                            "void_reason": "",
                            "measurements_json": {"plant_height_cm": height},
                        }
                    )
                mass = 1.8 + 0.04 * height + 0.05 * irrig + 0.01 * (80.0 + site_idx * 15.0)
                obs.append(
                    {
                        "site_id": site_id,
                        "field_ref": site_map[site_id]["field_ref"],
                        "point_ref": point_ref,
                        "sample_ref": point_ref,
                        "crop_variety_no": "TOM-01",
                        "season_ref": "2026S1",
                        "crop_code": "tomato",
                        "unit_kind": "quadrat",
                        "item_code": "fruit_harvest",
                        "observed_on": harvest_day,
                        "revision": 1,
                        "void_reason": "",
                        "measurements_json": {"fruit_fresh_mass": round(mass, 4)},
                    }
                )
    return obs, site_map


@pytest.mark.parametrize(
    "algorithm",
    ["multivariate_linear", "random_forest", "xgboost", "gaussian_process"],
)
def test_sample_learning_missing_features_zero_leakage(algorithm: str) -> None:
    """sample_learning 四大算法端到端支持多地块/多样方/错开日期/缺失特征且零数据泄漏。"""
    obs, site_map = _multi_plot_staggered_observations()
    spec = CleaningPipelineSpec(
        preset_id="standard_field",
        row_grain="quadrat_day",
        time_basis="window_aggregate",
        incomplete_rows="preserve_target",
        time_alignment=TimeAlignmentRule(
            anchor_mode="target_driven",
            default_lookback_days=7,
            default_window_op="asof_latest",
            non_overlapping=True,
            season_carry_slow_features=True,
        ),
        feature_rules={"irrigation_mm": FeatureCleaningRule(align_op="window_sum", lookback_days=7)},
    )
    definition = _mock_definition(cleaning_spec=spec)
    variables = [
        {"code": v["code"], "role": v["role"], "source_channel": "manual"}
        for v in definition["variables"]
    ]
    cleaned = CleaningEngine().run(obs, spec, variables)
    assert cleaned.report.retained_rows == 32
    assert cleaned.report.preserved_partial_rows == 4  # 2 plots × 2 missing height steps

    table = build_observation_table(cleaned, definition, spec=spec, site_map=site_map, default_variety="TOM-01")
    validate_sampling_units(definition, table)
    assert any(row["values"]["plant_height_cm"] is None for row in table["rows"])

    params = {
        "features": ["soil_n_mg_kg", "irrigation_mm", "plant_height_cm"],
        "targets": ["fruit_fresh_mass"],
        "training_end": "2026-06-10",
    }
    trained = sample_train({"observations": table}, params, algorithm=algorithm)
    model = json.loads(json.dumps(trained["trained_model"], allow_nan=False))
    assert "feature_medians" in model
    assert len(trained["predictions"]["rows"]) == 8

    # 篡改验证集特征缺失与非缺失值，严禁影响训练集拟合的 feature_medians 与模型权重
    tampered = deepcopy(table)
    for row in tampered["rows"]:
        if row["business_date"] > params["training_end"]:
            row["values"]["plant_height_cm"] = 99999.0 if row["values"]["plant_height_cm"] is None else None
            row["values"]["fruit_fresh_mass"] = 99999.0
    repeated = sample_train({"observations": tampered}, params, algorithm=algorithm)
    assert repeated["trained_model"]["feature_medians"] == model["feature_medians"]
    assert repeated["trained_model"]["states"] == model["states"]

    # 独立预测含 None 特征的新行必须无错返回有限数值
    pred_table = {
        **table,
        "columns": [c for c in table["columns"] if c["code"] != "fruit_fresh_mass"],
        "rows": [
            {**row, "values": {k: v for k, v in row["values"].items() if k != "fruit_fresh_mass"}}
            for row in table["rows"]
            if row["business_date"] > params["training_end"]
        ],
    }
    predicted = sample_predict({"observations": pred_table, "model": model}, {}, algorithm=algorithm)
    key_fn = lambda r: (r["object"]["field_ref"], r["business_date"], (r.get("sample") or {}).get("point_ref"))
    assert {key_fn(r): r["values"] for r in predicted["predictions"]["rows"]} == {
        key_fn(r): r["values"] for r in trained["predictions"]["rows"]
    }

    # 训练诊断同步支持含缺失特征的训练表
    diag = diagnose_v1(
        {"observations": table, "model": model},
        {"training_component": {"code": f"{algorithm}_training", "revision": 2}},
    )
    assert len(diag["fitted_values"]["rows"]) == model["training_rows"]


@pytest.mark.parametrize(
    "algorithm",
    ["ridge", "lasso", "svr", "knn", "extra_trees", "gradient_boosting", "lightgbm", "catboost", "mlp"],
)
def test_extended_tabular_missing_features_and_plot_aggregation(algorithm: str) -> None:
    """extended_tabular 家族支持样方聚合到整地块（plot_day）+ 缺失特征训练期中位数填补。"""
    obs, site_map = _multi_plot_staggered_observations()
    spec = CleaningPipelineSpec(
        preset_id="standard_field",
        row_grain="plot_day",
        time_basis="window_aggregate",
        incomplete_rows="preserve_target",
        time_alignment=TimeAlignmentRule(
            anchor_mode="target_driven",
            default_lookback_days=7,
            default_window_op="asof_latest",
            non_overlapping=True,
            season_carry_slow_features=True,
        ),
    )
    definition = _mock_definition(cleaning_spec=spec, component_code=f"{algorithm}_training", component_revision=1)
    variables = [{"code": v["code"], "role": v["role"], "source_channel": "manual"} for v in definition["variables"]]
    cleaned = CleaningEngine().run(obs, spec, variables)
    assert cleaned.report.retained_rows == 16  # 2 plots × 8 dates (quadrats aggregated to plot!)

    table = build_observation_table(cleaned, definition, spec=spec, site_map=site_map)
    # 整地块粒度下不带 sample 字段，validate_sampling_units 按 cleaning_spec.row_grain 放行
    assert all("sample" not in row for row in table["rows"])
    validate_sampling_units(definition, table)
    # 人工制造 2 个地块日级缺失特征（分别位于训练集与验证集）
    table["rows"][1]["values"]["plant_height_cm"] = None
    table["rows"][-1]["values"]["plant_height_cm"] = None
    table = ObservationTable.model_validate(table).sealed()

    params = {
        "features": ["soil_n_mg_kg", "irrigation_mm", "plant_height_cm"],
        "targets": ["fruit_fresh_mass"],
        "training_end": "2026-06-10",
    }
    if algorithm in SEEDED:
        params["seed"] = 17
    trained = ext_train({"observations": table}, params, algorithm=algorithm)
    model = json.loads(json.dumps(trained["trained_model"], allow_nan=False))
    assert "feature_medians" in model
    assert model["sampling_kind"] == "field_season"
    assert len(trained["predictions"]["rows"]) == 4

    pred_table = {
        **table,
        "columns": [c for c in table["columns"] if c["code"] != "fruit_fresh_mass"],
        "rows": [
            {**row, "values": {k: v for k, v in row["values"].items() if k != "fruit_fresh_mass"}}
            for row in table["rows"]
            if row["business_date"] > params["training_end"]
        ],
    }
    predicted = ext_predict({"observations": pred_table, "model": model}, {}, algorithm=algorithm)
    assert predicted["predictions"] == trained["predictions"]

    diag = diagnose_v1(
        {"observations": table, "model": model},
        {"training_component": {"code": f"{algorithm}_training", "revision": 1}},
    )
    assert len(diag["fitted_values"]["rows"]) == model["training_rows"]


def test_adaptive_regression_v3_and_calendar_grid_period_axis() -> None:
    """按固定周期合并（calendar_grid）+ multivariate_linear@r3（含常量特征与缺失特征）。"""
    obs, site_map = _multi_plot_staggered_observations()
    # 将两个地块土壤硝态氮设为相同常量，验证 v3 自动筛除常量列且允许其它特征缺失
    for rec in obs:
        if "soil_n_mg_kg" in rec["measurements_json"]:
            rec["measurements_json"]["soil_n_mg_kg"] = 85.0

    spec = CleaningPipelineSpec(
        preset_id="standard_field",
        row_grain="quadrat_day",
        time_basis="window_aggregate",
        incomplete_rows="preserve_target",
        time_alignment=TimeAlignmentRule(
            anchor_mode="calendar_grid",
            bucket_days=7,
            default_window_op="window_mean",
        ),
    )
    definition = _mock_definition(
        cleaning_spec=spec,
        component_code="multivariate_linear_training",
        component_revision=3,
    )
    variables = [{"code": v["code"], "role": v["role"], "source_channel": "manual"} for v in definition["variables"]]
    cleaned = CleaningEngine().run(obs, spec, variables)
    assert cleaned.time_axis == "period"
    assert cleaned.report.retained_rows >= 24

    table = build_observation_table(cleaned, definition, spec=spec, site_map=site_map, default_variety="TOM-01")
    # 校验摘要组织口径为 观察周期
    summary = dataset_summary(
        {"observations": table, "cleaning_report": {"time_axis": "period"}},
        definition,
    )
    assert "观察周期" in summary["organization_unit_label"]
    assert summary["training_rows"] >= 8
    assert summary["dev_validation_rows"] >= 2

    params = {
        "features": ["soil_n_mg_kg", "irrigation_mm", "plant_height_cm"],
        "targets": ["fruit_fresh_mass"],
        "training_end": summary["training_cutoff"],
    }
    trained = adaptive_train({"observations": table}, params)
    state = json.loads(json.dumps(trained["trained_model"], allow_nan=False))
    assert "soil_n_mg_kg" in state["feature_selection"]["constants"]
    assert state["feature_selection"]["active_features"] == ["irrigation_mm", "plant_height_cm"]
    assert len(trained["predictions"]["rows"]) == summary["dev_validation_rows"]

    diag = diagnose_v2(
        {"observations": table, "model": state},
        {"training_component": {"code": "multivariate_linear_training", "revision": 3}},
    )
    assert len(diag["fitted_values"]["rows"]) == summary["training_rows"]

    # 独立预测允许常量列为 None（按训练常量填补，不视为背景漂移）
    future_rows = [
        {**row, "values": {**row["values"], "soil_n_mg_kg": None}}
        for row in table["rows"]
        if row["business_date"] > summary["training_cutoff"]
    ]
    pred_table = {**table, "rows": future_rows}
    pred = adaptive_predict({"observations": pred_table, "model": state}, {})
    assert len(pred["predictions"]["rows"]) == len(future_rows)


def test_field_season_same_harvest_date_split_across_algorithms() -> None:
    """12 个地块在完全相同的采收日结束整季汇总，验证 field_season 对象留出切分与全算法训练/诊断。"""
    obs: list[dict] = []
    site_map: dict[int, dict[str, str]] = {}
    same_harvest_day = date(2026, 9, 20)
    for idx in range(12):
        sid = 200 + idx
        site_map[sid] = {"field_ref": f"plot_{sid}", "crop_code": "tomato", "season_ref": "2026S1"}
        irrig = 180.0 + idx * 12.0
        height = 95.0 + idx * 4.5
        soil = 60.0 + (idx % 4) * 10.0
        # 真实 S 型生长-产量关系（覆盖 <0.2 至 >0.8 饱和区间，满足 Gompertz 可辨识性）
        s_yield = 45.0 * float(np.exp(-np.exp(-0.15 * (height - 110.0)))) + 0.01 * irrig + 0.005 * soil
        # 所有地块均在同一天完成季末采收（business_date 全部为 2026-09-20！）
        obs.append(
            {
                "site_id": sid,
                "field_ref": f"plot_{sid}",
                "point_ref": "",
                "season_ref": "2026S1",
                "crop_code": "tomato",
                "unit_kind": "field_season",
                "item_code": "season_summary",
                "observed_on": same_harvest_day,
                "revision": 1,
                "void_reason": "",
                "measurements_json": {
                    "soil_n_mg_kg": soil,
                    "irrigation_mm": irrig,
                    **({"plant_height_cm": height} if idx not in {3, 10} else {}),
                    "fruit_fresh_mass": round(s_yield, 4),
                },
            }
        )

    spec = CleaningPipelineSpec(
        preset_id="custom",
        row_grain="field_season",
        time_basis="window_aggregate",
        incomplete_rows="preserve_target",
        min_required_rows=10,
    )
    definition = _mock_definition(cleaning_spec=spec, split_unit="field_season")
    variables = [{"code": v["code"], "role": v["role"], "source_channel": "manual"} for v in definition["variables"]]
    cleaned = CleaningEngine().run(obs, spec, variables)
    assert cleaned.time_axis == "season"
    assert cleaned.report.retained_rows == 12
    assert cleaned.rows[0]["observed_on"] == ""
    assert cleaned.rows[0]["period_end"] == "2026-09-20"

    table = build_observation_table(cleaned, definition, spec=spec, site_map=site_map)
    validate_sampling_units(definition, table)
    # 全部 12 行同日，传统日期切分会失败，但 field_season 切分按独立地块对象完美拆成 9 训练 + 3 留出！
    assert len({row["business_date"] for row in table["rows"]}) == 1
    from modarchitect.contracts.research.plans import ResearchPlan

    cutoff, holdout_objects = _field_season_holdout(ResearchPlan.model_validate(definition), table)
    assert cutoff == "2026-09-20"
    assert len(holdout_objects) == 3

    summary = dataset_summary({"observations": table, "cleaning_report": {"time_axis": "season"}}, definition)
    assert "整季汇总" in summary["organization_unit_label"]
    assert summary["training_rows"] == 9
    assert summary["dev_validation_rows"] == 3

    params = {
        "features": ["soil_n_mg_kg", "irrigation_mm", "plant_height_cm"],
        "targets": ["fruit_fresh_mass"],
        "training_end": cutoff,
        "holdout_objects": holdout_objects,
    }
    # 1) RandomForest (@r2)
    rf = sample_train({"observations": table}, params, algorithm="random_forest")
    assert rf["trained_model"]["split_unit"] == "field_season"
    assert len(rf["predictions"]["rows"]) == 3
    rf_metrics = evaluate({"pred": rf["predictions"]}, table, {"pred": cutoff}, holdout_objects=holdout_objects)
    assert rf_metrics[0]["status"] == "evaluated" and rf_metrics[0]["rows"] == 3

    # 2) Ridge + LightGBM (extended_tabular)
    for algo in ("ridge", "lightgbm"):
        p = {**params, **({"seed": 17} if algo in SEEDED else {})}
        out = ext_train({"observations": table}, p, algorithm=algo)
        assert out["trained_model"]["split_unit"] == "field_season"
        assert len(out["predictions"]["rows"]) == 3
        diag = diagnose_v1(
            {"observations": table, "model": out["trained_model"]},
            {"training_component": {"code": f"{algo}_training", "revision": 1}},
        )
        assert len(diag["fitted_values"]["rows"]) == 9

    # 3) Gompertz 单因素生长曲线（含缺失驱动值）
    curve_params = {
        "features": ["plant_height_cm"],
        "targets": ["fruit_fresh_mass"],
        "training_end": cutoff,
        "holdout_objects": holdout_objects,
        "allow_extrapolation": True,
    }
    curve = curve_train({"observations": table}, curve_params, algorithm="gompertz")
    assert curve["trained_model"]["split_unit"] == "field_season"
    assert "x_median" in curve["trained_model"]
    assert len(curve["predictions"]["rows"]) == 3
    pred_curve = curve_predict({"observations": table, "model": curve["trained_model"]}, {}, algorithm="gompertz")
    assert len(pred_curve["predictions"]["rows"]) == 12


def test_reject_all_null_feature_and_null_target() -> None:
    """安全红线：训练特征整列全缺或目标列为 None 必须严格拒绝。"""
    obs, site_map = _multi_plot_staggered_observations()
    spec = CleaningPipelineSpec(
        preset_id="standard_field",
        row_grain="plot_day",
        time_basis="window_aggregate",
        incomplete_rows="preserve_target",
        time_alignment=TimeAlignmentRule(anchor_mode="target_driven", default_lookback_days=7),
    )
    definition = _mock_definition(cleaning_spec=spec)
    variables = [{"code": v["code"], "role": v["role"], "source_channel": "manual"} for v in definition["variables"]]
    cleaned = CleaningEngine().run(obs, spec, variables)
    table = build_observation_table(cleaned, definition, spec=spec, site_map=site_map)
    params = {
        "features": ["soil_n_mg_kg", "irrigation_mm", "plant_height_cm"],
        "targets": ["fruit_fresh_mass"],
        "training_end": "2026-06-10",
    }

    all_null_feat = deepcopy(table)
    for row in all_null_feat["rows"]:
        row["values"]["plant_height_cm"] = None
    with pytest.raises(ValueError, match="no finite observations"):
        sample_train({"observations": all_null_feat}, params, algorithm="random_forest")
    with pytest.raises(ValueError, match="no finite observations"):
        ext_train({"observations": all_null_feat}, params, algorithm="ridge")

    null_target = deepcopy(table)
    null_target["rows"][0]["values"]["fruit_fresh_mass"] = None
    with pytest.raises(ValueError, match="complete finite"):
        sample_train({"observations": null_target}, params, algorithm="random_forest")
    with pytest.raises(ValueError, match="complete finite"):
        ext_train({"observations": null_target}, params, algorithm="ridge")
