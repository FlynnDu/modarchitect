# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:52
# @Author  : Antigravity
# @File    : test_cleaning_engine.py
"""验证独立 6 阶段农学清洗引擎、红/黄/绿三档防泄漏护栏与多尺度广播。"""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from modarchitect.cleaning import (
    CleaningEngine,
    CleaningPipelineSpec,
    FeatureCleaningRule,
    classify_variable_tier,
    cleaning_catalog_payload,
    default_cleaning_spec,
)


def test_guardrail_classification_and_red_tier_rejection() -> None:
    """目标变量、农事事件、降雨归入红线，禁止配置任何插值算子。"""
    assert classify_variable_tier("fruit_fresh_mass", role="target") == "forbidden"
    assert classify_variable_tier("irrigation_mm", role="input") == "forbidden"
    assert classify_variable_tier("rainfall_mm", role="input") == "forbidden"
    assert classify_variable_tier("air_temp_c", role="input", source_channel="weather") == "controlled_physical"
    assert classify_variable_tier("stem_diameter_mm", role="input", source_channel="manual") == "train_fit_only"

    spec = CleaningPipelineSpec(
        feature_rules={
            "fruit_fresh_mass": FeatureCleaningRule(missing_policy="linear_gap", max_gap_days=3),
        }
    )
    with pytest.raises(ValueError, match="strictly forbids interpolation"):
        spec.validate_against_variables([{"code": "fruit_fresh_mass", "role": "target"}])

    spec_rain = CleaningPipelineSpec(
        feature_rules={
            "rainfall_mm": FeatureCleaningRule(missing_policy="ffill_limit", max_gap_days=2),
        }
    )
    with pytest.raises(ValueError, match="strictly forbids interpolation"):
        spec_rain.validate_against_variables([{"code": "rainfall_mm", "role": "input"}])


def test_six_stage_pipeline_broadcast_dedup_bounds_and_yellow_imputation() -> None:
    """验证去重、物理值域筛选、地块->样方广播、受限线性插值血缘与绿线后置记录。"""
    variables = [
        {"code": "air_temp_c", "role": "input", "source_channel": "weather"},
        {"code": "stem_diameter_mm", "role": "input", "source_channel": "manual"},
        {"code": "fruit_fresh_mass", "role": "target", "source_channel": "manual"},
    ]
    spec = CleaningPipelineSpec(
        preset_id="custom",
        row_grain="point_day",
        deduplication="latest_revision",
        outlier_policy="physical_bounds_reject",
        incomplete_rows="exclude",
        feature_rules={
            "air_temp_c": FeatureCleaningRule(
                missing_policy="linear_gap",
                max_gap_days=3,
                min_bound=-20.0,
                max_bound=60.0,
            ),
            "stem_diameter_mm": FeatureCleaningRule(missing_policy="train_median"),
        },
    )
    as_of = datetime(2026, 5, 10, tzinfo=timezone.utc)
    observations = [
        # 5-01 地块气象 + 样方 A 实测（两条修订测试去重）
        {
            "site_id": 101, "point_ref": "", "crop_code": "tomato", "item_code": "weather_daily",
            "observed_on": date(2026, 5, 1), "available_at": datetime(2026, 5, 1, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "", "measurements_json": {"air_temp_c": 20.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "tomato_harvest",
            "observed_on": date(2026, 5, 1), "available_at": datetime(2026, 5, 1, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "", "measurements_json": {"fruit_fresh_mass": 1.0, "stem_diameter_mm": 8.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "tomato_harvest",
            "observed_on": date(2026, 5, 1), "available_at": datetime(2026, 5, 1, 13, tzinfo=timezone.utc),
            "revision": 2, "void_reason": "", "measurements_json": {"fruit_fresh_mass": 1.2, "stem_diameter_mm": 8.5},
        },
        # 5-02 样方 A 有产量，气温缺失且 stem_diameter_mm 缺失（由绿线延迟至训练期）
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "tomato_harvest",
            "observed_on": date(2026, 5, 2), "available_at": datetime(2026, 5, 2, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "", "measurements_json": {"fruit_fresh_mass": 1.4},
        },
        # 5-03 地块气象（24.0）+ 样方 A 实测（5-02 气温应插值为 22.0 且血缘为 imputed）
        {
            "site_id": 101, "point_ref": "", "crop_code": "tomato", "item_code": "weather_daily",
            "observed_on": date(2026, 5, 3), "available_at": datetime(2026, 5, 3, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "", "measurements_json": {"air_temp_c": 24.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "tomato_harvest",
            "observed_on": date(2026, 5, 3), "available_at": datetime(2026, 5, 3, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "", "measurements_json": {"fruit_fresh_mass": 1.6, "stem_diameter_mm": 9.0},
        },
        # 5-04 超出物理上界（99.0℃）的气温记录，应被剔除导致该行按 exclude 丢弃
        {
            "site_id": 101, "point_ref": "", "crop_code": "tomato", "item_code": "weather_daily",
            "observed_on": date(2026, 5, 4), "available_at": datetime(2026, 5, 4, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "", "measurements_json": {"air_temp_c": 99.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "tomato_harvest",
            "observed_on": date(2026, 5, 4), "available_at": datetime(2026, 5, 4, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "", "measurements_json": {"fruit_fresh_mass": 1.8},
        },
        # 作废记录，阶段 1 剔除
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "tomato_harvest",
            "observed_on": date(2026, 5, 5), "available_at": datetime(2026, 5, 5, 12, tzinfo=timezone.utc),
            "revision": 1, "void_reason": "duplicate_entry", "measurements_json": {"fruit_fresh_mass": 2.0},
        },
    ]

    result = CleaningEngine().run(observations, spec, variables, as_of=as_of)
    assert result.blocked_reason is None
    assert result.report.dropped_void_or_future == 1
    assert result.report.deduplicated_records == 1
    assert result.report.dropped_bounds_values == 1
    assert result.report.imputed_cells == 1
    assert result.report.dropped_incomplete_rows == 1
    assert result.report.retained_rows == 3
    assert result.report.deferred_train_imputers == {"stem_diameter_mm": "train_median"}

    by_date = {row["observed_on"]: (row, lin) for row, lin in zip(result.rows, result.cell_lineage)}
    assert by_date["2026-05-01"][0]["fruit_fresh_mass"] == 1.2
    assert by_date["2026-05-01"][1]["air_temp_c"] == "observed_broadcast"
    assert by_date["2026-05-02"][0]["air_temp_c"] == 22.0
    assert by_date["2026-05-02"][1]["air_temp_c"] == "imputed"
    assert by_date["2026-05-02"][0]["stem_diameter_mm"] is None


def test_catalog_payload_and_presets() -> None:
    """确认预设与算子元数据完备。"""
    payload = cleaning_catalog_payload()
    assert payload["spec_version"] == "2.0"
    assert len(payload["presets"]) == 3
    assert len(payload["operators"]) == 7
    assert default_cleaning_spec("continuous_iot").row_grain == "plot_day"


def test_staggered_dates_target_driven_and_calendar_grid_alignment() -> None:
    """验证跨日期不同采集项通过目标锚点回溯对齐与周期分桶对齐，且绝不偷看未来数据。"""
    from modarchitect.cleaning.spec import TimeAlignmentRule

    variables = [
        {"code": "soil_n_mg_kg", "role": "input", "source_channel": "manual"},
        {"code": "plant_height_cm", "role": "input", "source_channel": "manual"},
        {"code": "irrigation_mm", "role": "input", "source_channel": "manual"},
        {"code": "fruit_fresh_mass", "role": "target", "source_channel": "manual"},
    ]
    observations = [
        # 5-01 地块级土壤检测（慢变，30 天有效）
        {
            "site_id": 101, "point_ref": "", "crop_code": "tomato", "item_code": "soil_test",
            "observed_on": date(2026, 5, 1), "revision": 1, "void_reason": "",
            "measurements_json": {"soil_n_mg_kg": 85.0},
        },
        # 5-03、5-07 整地块灌溉（回溯 7 天累计求和 = 10 + 15 = 25）
        {
            "site_id": 101, "point_ref": "", "crop_code": "tomato", "item_code": "daily_irrigation",
            "observed_on": date(2026, 5, 3), "revision": 1, "void_reason": "",
            "measurements_json": {"irrigation_mm": 10.0},
        },
        {
            "site_id": 101, "point_ref": "", "crop_code": "tomato", "item_code": "daily_irrigation",
            "observed_on": date(2026, 5, 7), "revision": 1, "void_reason": "",
            "measurements_json": {"irrigation_mm": 15.0},
        },
        # 5-06 样方 A 株高（比 5-08 采收日早 2 天）
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "plant_growth",
            "observed_on": date(2026, 5, 6), "revision": 1, "void_reason": "",
            "measurements_json": {"plant_height_cm": 62.5},
        },
        # 5-08 样方 A 果实采收（目标锚点日）
        {
            "site_id": 101, "point_ref": "Q-A", "crop_code": "tomato", "item_code": "fruit_harvest",
            "observed_on": date(2026, 5, 8), "revision": 1, "void_reason": "",
            "measurements_json": {"fruit_fresh_mass": 3.4},
        },
        # 5-09 未来灌溉 99.0（绝不能泄漏进 5-08 的锚点行！）
        {
            "site_id": 101, "point_ref": "", "crop_code": "tomato", "item_code": "daily_irrigation",
            "observed_on": date(2026, 5, 9), "revision": 1, "void_reason": "",
            "measurements_json": {"irrigation_mm": 99.0},
        },
    ]

    spec = CleaningPipelineSpec(
        preset_id="standard_field",
        row_grain="quadrat_day",
        time_basis="window_aggregate",
        time_alignment=TimeAlignmentRule(
            anchor_mode="target_driven",
            default_lookback_days=7,
            default_window_op="asof_latest",
            allow_future_days=0,
        ),
        feature_rules={
            "soil_n_mg_kg": FeatureCleaningRule(align_op="asof_latest", lookback_days=30),
            "irrigation_mm": FeatureCleaningRule(align_op="window_sum", lookback_days=7),
        },
    )
    res = CleaningEngine().run(observations, spec, variables)
    assert res.blocked_reason is None
    assert res.report.retained_rows == 1
    assert res.report.aligned_cells == 3
    row = res.rows[0]
    lin = res.cell_lineage[0]
    assert row["observed_on"] == "2026-05-08"
    assert row["fruit_fresh_mass"] == 3.4
    assert row["plant_height_cm"] == 62.5
    assert row["soil_n_mg_kg"] == 85.0
    assert row["irrigation_mm"] == 25.0  # 严禁包含 5-09 的 99.0！
    assert lin["plant_height_cm"] == "aligned_asof"
    assert lin["soil_n_mg_kg"] == "aligned_asof"
    assert lin["irrigation_mm"] == "aligned_window"
    assert lin["fruit_fresh_mass"] == "observed"

    # 测试 7 天周期分桶模式（plot_day）
    grid_spec = CleaningPipelineSpec(
        preset_id="continuous_iot",
        row_grain="plot_day",
        time_basis="window_aggregate",
        time_alignment=TimeAlignmentRule(
            anchor_mode="calendar_grid",
            bucket_days=10,
            default_lookback_days=10,
            default_window_op="asof_latest",
        ),
        feature_rules={
            "irrigation_mm": FeatureCleaningRule(align_op="window_sum", lookback_days=10),
        },
    )
    grid_res = CleaningEngine().run(observations, grid_spec, variables)
    assert grid_res.time_axis == "period"
    assert grid_res.report.retained_rows == 1
    assert grid_res.rows[0]["period_index"] == 1
    assert grid_res.rows[0]["period_start"] == "2026-05-01"
    assert grid_res.rows[0]["period_end"] == "2026-05-10"
    assert grid_res.rows[0]["fruit_fresh_mass"] == 3.4
    assert grid_res.rows[0]["plant_height_cm"] == 62.5
    assert grid_res.rows[0]["soil_n_mg_kg"] == 85.0
    assert grid_res.rows[0]["irrigation_mm"] == 124.0  # 10 + 15 + 99 落入同一 10 天桶


def test_non_overlapping_truncation_slow_soil_carry_and_target_preservation() -> None:
    """验证 (T_prev, T] 零重叠截断、播前慢变土壤跨季沿用、缺失次要特征时不浪费黄金目标行与整季 time_axis。"""
    from modarchitect.cleaning.spec import TimeAlignmentRule

    variables = [
        {"code": "soil_n_mg_kg", "role": "input", "source_channel": "manual"},
        {"code": "plant_height_cm", "role": "input", "source_channel": "manual"},
        {"code": "irrigation_mm", "role": "input", "source_channel": "manual"},
        {"code": "fruit_fresh_mass", "role": "target", "source_channel": "manual"},
    ]
    observations = [
        # 4-20 播前土壤硝态氮（远超 10 天窗口，但同季次慢变属性应自动跨季沿用）
        {
            "site_id": 101, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "soil_test", "observed_on": date(2026, 4, 20), "revision": 1, "void_reason": "",
            "measurements_json": {"soil_n_mg_kg": 92.0},
        },
        # 5-08 灌溉 12mm，5-09 株高 55cm，5-10 第一次采收
        {
            "site_id": 101, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "daily_irrigation", "observed_on": date(2026, 5, 8), "revision": 1, "void_reason": "",
            "measurements_json": {"irrigation_mm": 12.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "plant_growth", "observed_on": date(2026, 5, 9), "revision": 1, "void_reason": "",
            "measurements_json": {"plant_height_cm": 55.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "fruit_harvest", "observed_on": date(2026, 5, 10), "revision": 1, "void_reason": "",
            "measurements_json": {"fruit_fresh_mass": 2.8},
        },
        # 5-13 灌溉 8mm（期间漏测株高），5-15 第二次采收（距上次 5 天 < 回溯上限 10 天）
        {
            "site_id": 101, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "daily_irrigation", "observed_on": date(2026, 5, 13), "revision": 1, "void_reason": "",
            "measurements_json": {"irrigation_mm": 8.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "fruit_harvest", "observed_on": date(2026, 5, 15), "revision": 1, "void_reason": "",
            "measurements_json": {"fruit_fresh_mass": 3.5},
        },
    ]

    spec = CleaningPipelineSpec(
        preset_id="standard_field",
        row_grain="quadrat_day",
        time_basis="window_aggregate",
        incomplete_rows="preserve_target",
        time_alignment=TimeAlignmentRule(
            anchor_mode="target_driven",
            default_lookback_days=10,
            default_window_op="asof_latest",
            non_overlapping=True,
            season_carry_slow_features=True,
        ),
        feature_rules={
            "irrigation_mm": FeatureCleaningRule(align_op="window_sum", lookback_days=10),
        },
    )
    res = CleaningEngine().run(observations, spec, variables)
    assert res.time_axis == "day"
    assert res.report.retained_rows == 2
    assert res.report.preserved_partial_rows == 1  # 5-15 缺株高但保留黄金目标行！
    assert res.report.season_carried_cells == 2  # 两次采收都自动沿用 4-20 播前土壤

    r1, r2 = res.rows[0], res.rows[1]
    l1, l2 = res.cell_lineage[0], res.cell_lineage[1]
    assert r1["observed_on"] == "2026-05-10"
    assert r1["irrigation_mm"] == 12.0
    assert r1["soil_n_mg_kg"] == 92.0
    assert l1["soil_n_mg_kg"] == "aligned_season_carry"

    # 关键断言：5-15 窗口被截断在 (5-10, 5-15]，绝不重复计入 5-08 的 12mm 灌溉，也不重复沿用 5-09 的株高！
    assert r2["observed_on"] == "2026-05-15"
    assert r2["window_start"] == "2026-05-11"
    assert r2["irrigation_mm"] == 8.0
    assert r2["plant_height_cm"] is None
    assert r2["soil_n_mg_kg"] == 92.0
    assert l2["plant_height_cm"] == "missing"
    assert l2["soil_n_mg_kg"] == "aligned_season_carry"

    # 整季汇总模式输出 time_axis == "season"
    season_spec = CleaningPipelineSpec(
        preset_id="custom",
        row_grain="field_season",
        time_basis="window_aggregate",
        incomplete_rows="preserve_target",
    )
    season_res = CleaningEngine().run(observations, season_spec, variables)
    assert season_res.time_axis == "season"
    assert season_res.report.retained_rows == 1
    assert season_res.rows[0]["time_axis"] == "season"
    assert season_res.rows[0]["observed_on"] == ""

    # 全地块级记录（无任何 point_ref）即使传入 quadrat_day，也安全降级为 plot_day 并记录审计标记，不产 0 行
    plot_only_obs = [
        {
            "site_id": 201, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "daily_irrigation", "observed_on": date(2026, 5, 8), "revision": 1, "void_reason": "",
            "measurements_json": {"irrigation_mm": 14.0},
        },
        {
            "site_id": 201, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "plot_harvest", "observed_on": date(2026, 5, 10), "revision": 1, "void_reason": "",
            "measurements_json": {"fruit_fresh_mass": 120.0},
        },
    ]
    fallback_res = CleaningEngine().run(plot_only_obs, spec, variables)
    assert fallback_res.report.fallback_to_plot_grain is True
    assert fallback_res.report.retained_rows == 1
    assert fallback_res.rows[0]["fruit_fresh_mass"] == 120.0
    assert fallback_res.rows[0]["irrigation_mm"] == 14.0


def test_median_and_std_aggregations_across_all_four_modes_and_observation_table() -> None:
    """验证中位数与标准差在全部 4 种对齐模式、单样本标准差退化及 ObservationTable 构表链路中全部通过。"""
    from statistics import pstdev
    from modarchitect.cleaning.dataset_builder import build_observation_table
    from modarchitect.cleaning.spec import TimeAlignmentRule

    payload = cleaning_catalog_payload()
    assert {item["code"] for item in payload["window_ops"]} >= {"window_median", "window_std"}
    assert {item["code"] for item in payload["scale_aggregations"]} >= {"median", "std"}

    variables = [
        {"code": "air_temp_c", "role": "input", "source_channel": "weather"},
        {"code": "soil_moist_pct", "role": "input", "source_channel": "iot"},
        {"code": "irrigation_mm", "role": "input", "source_channel": "manual"},
        {"code": "fruit_fresh_mass", "role": "target", "source_channel": "manual"},
    ]
    observations = [
        {
            "site_id": 101, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "weather_daily", "observed_on": date(2026, 5, 2), "revision": 1, "void_reason": "",
            "measurements_json": {"air_temp_c": 18.0, "soil_moist_pct": 30.0},
        },
        {
            "site_id": 101, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "weather_daily", "observed_on": date(2026, 5, 4), "revision": 1, "void_reason": "",
            "measurements_json": {"air_temp_c": 20.0, "soil_moist_pct": 36.0},
        },
        {
            "site_id": 101, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "weather_daily", "observed_on": date(2026, 5, 6), "revision": 1, "void_reason": "",
            "measurements_json": {"air_temp_c": 34.0},
        },
        {
            "site_id": 101, "point_ref": "", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "daily_irrigation", "observed_on": date(2026, 5, 5), "revision": 1, "void_reason": "",
            "measurements_json": {"irrigation_mm": 15.0},
        },
        {
            "site_id": 101, "point_ref": "Q-A", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "fruit_harvest", "observed_on": date(2026, 5, 7), "revision": 1, "void_reason": "",
            "measurements_json": {"fruit_fresh_mass": 2.5},
        },
        {
            "site_id": 101, "point_ref": "Q-B", "season_ref": "2026S1", "crop_code": "tomato",
            "item_code": "fruit_harvest", "observed_on": date(2026, 5, 7), "revision": 1, "void_reason": "",
            "measurements_json": {"fruit_fresh_mass": 3.5},
        },
    ]

    td_spec = CleaningPipelineSpec(
        preset_id="standard_field",
        row_grain="quadrat_day",
        time_basis="window_aggregate",
        time_alignment=TimeAlignmentRule(
            anchor_mode="target_driven",
            default_lookback_days=7,
            default_window_op="window_median",
        ),
        feature_rules={
            "air_temp_c": FeatureCleaningRule(align_op="window_median", lookback_days=7),
            "soil_moist_pct": FeatureCleaningRule(align_op="window_std", lookback_days=7),
            "irrigation_mm": FeatureCleaningRule(align_op="window_std", lookback_days=7),
        },
    )
    td_res = CleaningEngine().run(observations, td_spec, variables)
    assert td_res.report.retained_rows == 2
    assert td_res.rows[0]["air_temp_c"] == 20.0
    assert td_res.rows[0]["soil_moist_pct"] == pytest.approx(pstdev([30.0, 36.0]))
    assert td_res.rows[0]["irrigation_mm"] == 0.0  # 单条记录标准差安全退化为 0.0

    grid_spec = CleaningPipelineSpec(
        preset_id="continuous_iot",
        row_grain="plot_day",
        time_basis="window_aggregate",
        time_alignment=TimeAlignmentRule(
            anchor_mode="calendar_grid",
            bucket_days=7,
            default_lookback_days=7,
            default_window_op="window_std",
        ),
        feature_rules={
            "air_temp_c": FeatureCleaningRule(align_op="window_median", lookback_days=7),
            "fruit_fresh_mass": FeatureCleaningRule(align_op="window_mean", lookback_days=7),
        },
    )
    grid_res = CleaningEngine().run(observations, grid_spec, variables)
    assert grid_res.report.retained_rows == 1
    assert grid_res.rows[0]["air_temp_c"] == 20.0
    assert grid_res.rows[0]["soil_moist_pct"] == pytest.approx(pstdev([30.0, 36.0]))
    assert grid_res.rows[0]["fruit_fresh_mass"] == 3.0

    season_spec = CleaningPipelineSpec(
        preset_id="custom",
        row_grain="field_season",
        time_basis="window_aggregate",
        time_alignment=TimeAlignmentRule(
            anchor_mode="same_day",
            default_window_op="window_median",
        ),
        feature_rules={
            "soil_moist_pct": FeatureCleaningRule(align_op="window_std"),
            "fruit_fresh_mass": FeatureCleaningRule(align_op="window_sum"),
        },
    )
    season_res = CleaningEngine().run(observations, season_spec, variables)
    assert season_res.report.retained_rows == 1
    assert season_res.rows[0]["air_temp_c"] == 20.0
    assert season_res.rows[0]["soil_moist_pct"] == pytest.approx(pstdev([30.0, 36.0]))
    assert season_res.rows[0]["fruit_fresh_mass"] == 6.0

    same_day_std_spec = CleaningPipelineSpec(
        preset_id="strict_research",
        row_grain="plot_day",
        time_basis="same_day",
        default_scale_aggregation="std",
        incomplete_rows="preserve_target",
    )
    sd_res = CleaningEngine().run(observations, same_day_std_spec, variables)
    harvest_row = next(r for r in sd_res.rows if r["observed_on"] == "2026-05-07")
    assert harvest_row["fruit_fresh_mass"] == pytest.approx(pstdev([2.5, 3.5]))

    definition = {
        "crop_code": "tomato",
        "variables": [
            {"code": "air_temp_c", "name": "日均气温", "unit": "degC", "role": "covariate"},
            {"code": "soil_moist_pct", "name": "土壤含水率", "unit": "%", "role": "covariate"},
            {"code": "irrigation_mm", "name": "日灌溉量", "unit": "mm", "role": "covariate"},
            {"code": "fruit_fresh_mass", "name": "果实鲜重", "unit": "kg", "role": "target"},
        ],
        "input_recipes": {
            "observations": {
                "kind": "observations",
                "variable_codes": ["air_temp_c", "soil_moist_pct", "irrigation_mm", "fruit_fresh_mass"],
            }
        },
        "collection_requirements": [],
    }
    obs_table = build_observation_table(
        td_res,
        definition,
        spec=td_spec,
        site_map={101: {"field_ref": "F101", "crop_code": "tomato", "season_ref": "2026S1"}},
    )
    assert len(obs_table["rows"]) == 2
    assert obs_table["rows"][0]["values"]["air_temp_c"] == 20.0
    assert obs_table["rows"][0]["values"]["soil_moist_pct"] == pytest.approx(pstdev([30.0, 36.0]))
    assert obs_table["rows"][0]["values"]["irrigation_mm"] == 0.0



