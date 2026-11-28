-- 扩充环境和卫星指标。依次执行业务表单、采集项目录和现场尺度增补三个既有草案脚本后使用。
-- 草案字段增补与准确来源绑定处于同一事务。已发布采集项须另发新版，避免覆盖历史。
BEGIN;
SET LOCAL search_path = business_collection_draft, pg_catalog;

CREATE TEMP TABLE environment_indicator_seed (
    collection_kind text, catalog_key text, code text, label text, unit_code text, unit_label text,
    unit_kind text, min_value numeric, max_value numeric, source_kind text, source_code text,
    source_version text, source_sha256 text, derived boolean, crop_codes text, validation_schema text
) ON COMMIT DROP;

INSERT INTO environment_indicator_seed VALUES
    ('weather', 'variable_source:relative_humidity_mean_daily@1.0.0', 'relative_humidity_mean_daily', '日均空气相对湿度', 'percent', '%', 'field_season', 0, 100, 'variable_source', 'openmeteo_weather_relative_humidity_mean_daily', '1.0.0', '662bd49fd07d5e07afcef47ceb561e6c4772d6966d97672289273e6f932b3abc', false, NULL, '{"type":"number","minimum":0,"maximum":100}'),
    ('weather', 'variable_source:vpd_maximum_daily@1.0.0', 'vpd_maximum_daily', '日最大水汽压亏缺（VPD）', 'kpa', 'kPa', 'field_season', 0, NULL, 'variable_source', 'openmeteo_weather_vpd_maximum_daily', '1.0.0', 'ca55e97f5fefae6db6ba7a8baa5187ed627224d84af38437c0e850d5d3382940', false, NULL, '{"type":"number","minimum":0}'),
    ('weather', 'variable_source:daylight_duration_daily@1.0.0', 'daylight_duration_daily', '天文日长', 'hour', 'h', 'field_season', 0, 24, 'variable_source', 'openmeteo_weather_daylight_duration_daily', '1.0.0', 'd621efe075acb0a9ac9de8eeb2146749404dce91a46f061f84bc8ae538e92b10', false, NULL, '{"type":"number","minimum":0,"maximum":24}'),
    ('weather', 'variable_source:reference_et0_daily@1.0.0', 'reference_et0_daily', '日参考蒸散量（ET₀）', 'mm', 'mm', 'field_season', 0, NULL, 'variable_source', 'openmeteo_weather_reference_et0_daily', '1.0.0', 'a858a671a13320404f94674a9060b44bfc24f71870fd2a718b0f2cbf02baad7b', false, NULL, '{"type":"number","minimum":0}'),
    ('weather', 'variable_source:soil_temperature_0_7cm_daily@1.0.0', 'soil_temperature_0_7cm_daily', '0–7 cm 表土日均温', 'celsius', '°C', 'field_season', -95, 65, 'variable_source', 'openmeteo_weather_soil_temperature_0_7cm_daily', '1.0.0', '94fdd68383e1ed9555fd39b9bd03d492fa42b1d6aaff30da557d94c78ffacfc3', false, NULL, '{"type":"number","minimum":-95,"maximum":65}'),
    ('weather', 'variable_source:soil_moisture_7_28cm_daily@1.0.0', 'soil_moisture_7_28cm_daily', '7–28 cm 日均土壤体积含水率', 'fraction', 'm³/m³', 'field_season', 0, 1, 'variable_source', 'openmeteo_weather_soil_moisture_7_28cm_daily', '1.0.0', '4c6de9c37ab3f77844b733f095658ac84f8869191c97c12b3a7d93312d236d56', false, NULL, '{"type":"number","minimum":0,"maximum":1}'),
    ('satellite', 'variable_source:sentinel2_ndvi_neighborhood@1.0.0', 'sentinel2_ndvi_neighborhood', '归一化植被指数（NDVI）', 'dimensionless', '无量纲', 'field_season', -1, 1, 'variable_source', 'sentinelhub_s2_l2a_neighborhood_ndvi', '1.0.0', 'ecf1e4a25d32b9e258e9e1c851789cba7d618cb6734586bb9ba443185e9516c0', true, NULL, '{"type":"number","minimum":-1,"maximum":1}'),
    ('satellite', 'variable_source:sentinel2_gndvi_neighborhood@1.0.0', 'sentinel2_gndvi_neighborhood', '绿光归一化植被指数（GNDVI）', 'dimensionless', '无量纲', 'field_season', -1, 1, 'variable_source', 'sentinelhub_s2_l2a_neighborhood_gndvi', '1.0.0', '51e90117ed8051ff0e17726aa56ca19caaaecb01eba0e7fa7a0ee402359e6feb', true, NULL, '{"type":"number","minimum":-1,"maximum":1}'),
    ('satellite', 'variable_source:sentinel2_savi_neighborhood@1.0.0', 'sentinel2_savi_neighborhood', '土壤调节植被指数（SAVI）', 'dimensionless', '无量纲', 'field_season', -1.5, 1.5, 'variable_source', 'sentinelhub_s2_l2a_neighborhood_savi', '1.0.0', '39627efddecfc48bdbf3783612f0081a5dd15d358e08bbd3a21c42ea9935016b', true, NULL, '{"type":"number","minimum":-1.5,"maximum":1.5}'),
    ('satellite', 'variable_source:sentinel2_evi2_neighborhood@1.0.0', 'sentinel2_evi2_neighborhood', '双波段增强植被指数（EVI2）', 'dimensionless', '无量纲', 'field_season', -2.5, 2.5, 'variable_source', 'sentinelhub_s2_l2a_neighborhood_evi2', '1.0.0', 'a96bf4fdd9ceffae32c856adda1879b84ed1f4402185018b8e4d31739cb55b15', true, NULL, '{"type":"number","minimum":-2.5,"maximum":2.5}'),
    ('satellite', 'variable_source:sentinel2_ndre_neighborhood@1.0.0', 'sentinel2_ndre_neighborhood', '红边归一化植被指数（NDRE）', 'dimensionless', '无量纲', 'field_season', -1, 1, 'variable_source', 'sentinelhub_s2_l2a_neighborhood_ndre', '1.0.0', 'b853b7721d4d1b31b56617061024662b6e074490f99a6eea6db8e122e714d8b5', true, NULL, '{"type":"number","minimum":-1,"maximum":1}'),
    ('satellite', 'variable_source:sentinel2_ndmi_neighborhood@1.0.0', 'sentinel2_ndmi_neighborhood', '归一化水分指数（NDMI）', 'dimensionless', '无量纲', 'field_season', -1, 1, 'variable_source', 'sentinelhub_s2_l2a_neighborhood_ndmi', '1.0.0', '4efb0d5a974309b3ca2bec398e1e779f3cf039b99e931d15f82cc92a4cddc0d2', true, NULL, '{"type":"number","minimum":-1,"maximum":1}'),
    ('manual', 'sampling_indicator:root_zone_temperature_10cm@1.0.0', 'root_zone_temperature_10cm', '根区温度（10 cm）', 'celsius', '°C', 'point', -40, 90, 'sampling_indicator', 'root_zone_temperature_10cm', '1.0.0', '213b2575248d1552ec2d1647120e7ac524318afe89d3ace9638b24bb8172b86e', false, NULL, '{"type":"number","minimum":-40,"maximum":90}'),
    ('manual', 'sampling_indicator:canopy_ppfd_observed@1.0.0', 'canopy_ppfd_observed', '冠层光合光子通量密度（PPFD）', 'umol_m2_s', 'µmol/(m²·s)', 'point', 0, NULL, 'sampling_indicator', 'canopy_ppfd_observed', '1.0.0', 'dc9876e67e063e1016461d37f73ebb2504a100955037d567e928b92e64b67afa', false, NULL, '{"type":"number","minimum":0}'),
    ('manual', 'sampling_indicator:canopy_air_co2_ppm@1.0.0', 'canopy_air_co2_ppm', '冠层空气 CO₂ 浓度', 'ppm', 'ppm', 'point', 0, NULL, 'sampling_indicator', 'canopy_air_co2_ppm', '1.0.0', '8abe88ce1eb8d601254c286e1a9465379c0058e55eeec6d2bb57b1fb212b13c5', false, 'cucumber,leafy_vegetable,tomato,watermelon', '{"type":"number","minimum":0}'),
    ('manual', 'sampling_indicator:substrate_water_content_observed@1.0.0', 'substrate_water_content_observed', '基质体积含水率', 'fraction', 'm³/m³', 'point', 0, 1, 'sampling_indicator', 'substrate_water_content_observed', '1.0.0', '057ab290f9b3e9e66b533238e3a05dc46ed53bdc978962f58920a614a069b394', false, 'cucumber,leafy_vegetable,tomato,watermelon', '{"type":"number","minimum":0,"maximum":1}'),
    ('manual', 'sampling_indicator:irrigation_depth_daily@1.0.0', 'irrigation_depth_daily', '地块日灌溉深度', 'mm', 'mm', 'field_season', 0, NULL, 'sampling_indicator', 'irrigation_depth_daily', '1.0.0', '6f6259ae1caf367e59522ce859375b1e03092de4d1538cdd42960edc3742c769', false, NULL, '{"type":"number","minimum":0}'),
    ('manual', 'sampling_indicator:soil_nitrate_n_0_20cm@1.0.0', 'soil_nitrate_n_0_20cm', '0–20 cm 土样硝态氮', 'mg_kg', 'mg/kg', 'point', 0, NULL, 'sampling_indicator', 'soil_nitrate_n_0_20cm', '1.0.0', '6c0be24de86025285e5544ae49a88e454d87c67a3304b2ea799cfe56b9271e69', false, NULL, '{"type":"number","minimum":0}'),
    ('manual', 'sampling_indicator:soil_olsen_p_0_20cm@1.0.0', 'soil_olsen_p_0_20cm', '0–20 cm 土样 Olsen 有效磷', 'mg_kg', 'mg/kg', 'point', 0, NULL, 'sampling_indicator', 'soil_olsen_p_0_20cm', '1.0.0', 'f45a8fc4a792ca81398dbbb519acff95e9c1dea37f26c8c779756798569096f7', false, NULL, '{"type":"number","minimum":0}'),
    ('manual', 'sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0', 'soil_exchangeable_k_0_20cm', '0–20 cm 土样交换性钾', 'mg_kg', 'mg/kg', 'point', 0, NULL, 'sampling_indicator', 'soil_exchangeable_k_0_20cm', '1.0.0', 'de758e93e6cc618ba17db49a5dc90dfc3d8ae5f61ccb340419263fa1ef7e50c9', false, NULL, '{"type":"number","minimum":0}');

DO $apply$
DECLARE
    item record;
    predicate text;
BEGIN
    IF NOT EXISTS (SELECT FROM collection_item_versions WHERE collection_kind = 'manual' AND state = 'draft')
       OR NOT EXISTS (SELECT FROM collection_item_versions WHERE item_code = 'third_party_weather' AND state = 'draft')
       OR NOT EXISTS (SELECT FROM collection_item_versions WHERE item_code = 'third_party_satellite' AND state = 'draft') THEN
        RAISE EXCEPTION 'The existing business collection drafts are required';
    END IF;
    UPDATE collection_item_versions SET form_version = '2026-11-25.draft.3'
    WHERE state = 'draft' AND collection_kind IN ('manual', 'weather', 'satellite');
    FOR item IN
        SELECT i.item_code, i.item_version, i.storage_relation, s.*
        FROM collection_item_versions i JOIN environment_indicator_seed s USING (collection_kind)
        WHERE i.state = 'draft'
          AND (s.crop_codes IS NULL OR i.crop_code = ANY(string_to_array(s.crop_codes, ',')))
    LOOP
        IF item.collection_kind = 'manual' THEN
            predicate := format('sample_kind = %L', item.unit_kind);
            IF item.min_value IS NOT NULL THEN
                predicate := predicate || format(' AND %I >= %L::numeric', item.code, item.min_value);
            END IF;
            IF item.max_value IS NOT NULL THEN
                predicate := predicate || format(' AND %I <= %L::numeric', item.code, item.max_value);
            END IF;
            EXECUTE format('ALTER TABLE %s ADD COLUMN IF NOT EXISTS %I finite_value CHECK (%I IS NULL OR (%s))',
                           item.storage_relation, item.code, item.code, predicate);
            EXECUTE format('COMMENT ON COLUMN %s.%I IS %L', item.storage_relation, item.code, item.label);
        END IF;

        INSERT INTO collection_item_fields (
            item_code, item_version, field_code, field_role, field_label, storage_column,
            observation_scales, read_only, unit_code, unit_label, validation_schema
        ) VALUES (
            item.item_code, item.item_version, item.code, CASE WHEN item.derived THEN 'derived' ELSE 'observation' END,
            item.label, CASE WHEN item.collection_kind = 'manual' THEN item.code ELSE 'value' END,
            ARRAY[item.unit_kind], item.collection_kind <> 'manual', item.unit_code, item.unit_label,
            item.validation_schema::jsonb
        ) ON CONFLICT (item_code, item_version, field_code) DO NOTHING;

        INSERT INTO collection_item_indicators (
            item_code, item_version, catalog_key, source_kind, source_code, source_version, source_sha256,
            unit_kind, field_code, mapping_kind, binding_state, review_note
        ) VALUES (
            item.item_code, item.item_version, item.catalog_key, item.source_kind, item.source_code, item.source_version,
            item.source_sha256, item.unit_kind, item.code, CASE WHEN item.derived THEN 'derived' ELSE 'direct' END,
            'source_matched', '准确指标、尺度与字段已对账。业务侧确认发布后采用。'
        ) ON CONFLICT DO NOTHING;
    END LOOP;
END
$apply$;

-- spatial_aggregation 取值随来源绑定与场景证据封存。只读结果沿用第三方快照长表。
COMMIT;
