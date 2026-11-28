-- 同步指标库 1.4.1 的专业显示名称。先应用收获指标映射 SQL。
-- 仅处理这一批草案表单的字段标签及表单版本，保持指标与来源身份。
BEGIN;
SET LOCAL search_path = business_collection_draft, pg_catalog;

CREATE TEMP TABLE named_collection_forms (form_code text PRIMARY KEY, previous_form_version text) ON COMMIT DROP;
INSERT INTO named_collection_forms VALUES
    ('manual_obs_alfalfa', '2026-11-25.draft.4'),
    ('manual_obs_atractylodes', '2026-11-25.draft.4'),
    ('manual_obs_barley', '2026-11-25.draft.4'),
    ('manual_obs_cassava', '2026-11-25.draft.4'),
    ('manual_obs_castor', '2026-11-25.draft.4'),
    ('manual_obs_cotton', '2026-11-25.draft.4'),
    ('manual_obs_cowpea', '2026-11-25.draft.4'),
    ('manual_obs_cucumber', '2026-11-25.draft.4'),
    ('manual_obs_fababean', '2026-11-25.draft.4'),
    ('manual_obs_forage', '2026-11-25.draft.4'),
    ('manual_obs_groundnut', '2026-11-25.draft.4'),
    ('manual_obs_jerusalem_artichoke', '2026-11-25.draft.4'),
    ('manual_obs_leafy_vegetable', '2026-11-25.draft.4'),
    ('manual_obs_maize', '2026-11-25.draft.4'),
    ('manual_obs_medicinal_herb', '2026-11-25.draft.4'),
    ('manual_obs_melilotoides', '2026-11-25.draft.4'),
    ('manual_obs_mungbean', '2026-11-25.draft.4'),
    ('manual_obs_potato', '2026-11-25.draft.4'),
    ('manual_obs_rapeseed', '2026-11-25.draft.4'),
    ('manual_obs_rice', '2026-11-25.draft.4'),
    ('manual_obs_seed_onion', '2026-11-25.draft.4'),
    ('manual_obs_soybean', '2026-11-25.draft.4'),
    ('manual_obs_sugarbeet', '2026-11-25.draft.4'),
    ('manual_obs_sunflower', '2026-11-25.draft.4'),
    ('manual_obs_sweetpotato', '2026-11-25.draft.4'),
    ('manual_obs_tobacco', '2026-11-25.draft.4'),
    ('manual_obs_tomato', '2026-11-25.draft.4'),
    ('manual_obs_watermelon', '2026-11-25.draft.4'),
    ('manual_obs_wheat', '2026-11-25.draft.4');

WITH professional_names(catalog_key, field_label) AS (VALUES
    ('research_variable:internode_length@1.0.0', '节间长'),
    ('research_variable:leaf_fresh_mass@1.0.0', '叶鲜重'),
    ('research_variable:marketable_fruit_yield@1.0.0', '商品果产量'),
    ('research_variable:plant_height@1.0.0', '株高'),
    ('research_variable:stem_diameter@1.0.0', '茎粗'),
    ('research_variable:stem_leaf_fresh_mass@1.0.0', '茎叶总鲜重'),
    ('sampling_indicator:achene_moisture_fraction@1.0.0', '瘦果含水质量分数'),
    ('sampling_indicator:agb_kg_ha@1.1.0', '地上生物量'),
    ('sampling_indicator:boll_count@1.0.0', '棉铃数'),
    ('sampling_indicator:bulb_diameter_mm@1.0.0', '鳞茎横径'),
    ('sampling_indicator:canopy_cover@1.1.0', '冠层覆盖度'),
    ('sampling_indicator:cassava_storage_root_dm_fraction@1.0.0', '块根干物质质量分数'),
    ('sampling_indicator:cured_leaf_mass_kg@1.0.0', '烤后叶重'),
    ('sampling_indicator:cut_dry_mass_kg@1.0.0', '刈割茎叶干重'),
    ('sampling_indicator:cut_fresh_mass_kg@1.0.0', '刈割茎叶鲜重'),
    ('sampling_indicator:dry_pod_mass_kg@1.0.0', '荚果干重'),
    ('sampling_indicator:ear_count@1.0.0', '穗数'),
    ('sampling_indicator:fertile_spikes_per_m2@1.0.0', '有效穗密度'),
    ('sampling_indicator:filled_achene_fraction@1.0.0', '瘦果充实率'),
    ('sampling_indicator:filled_grain_fraction@1.0.0', '籽粒充实率'),
    ('sampling_indicator:forage_dry_matter_fraction@1.0.0', '茎叶干物质质量分数'),
    ('sampling_indicator:fruit_count_per_plant@1.0.0', '果实数'),
    ('sampling_indicator:fruit_length_cm@1.0.0', '果实纵径'),
    ('sampling_indicator:fruit_set_count@1.0.0', '坐果数'),
    ('sampling_indicator:fruit_truss_count@1.0.0', '果穗数'),
    ('sampling_indicator:fruiting_branch_count@1.0.0', '果枝数'),
    ('sampling_indicator:grain_mass_kg@1.0.0', '籽粒重'),
    ('sampling_indicator:grain_moisture_fraction@1.0.0', '籽粒含水质量分数'),
    ('sampling_indicator:height_cm@1.0.0', '株高'),
    ('sampling_indicator:irrigation_depth_daily@1.0.0', '日灌溉深度'),
    ('sampling_indicator:lai@1.1.0', '叶面积指数'),
    ('sampling_indicator:leaf_count@1.0.0', '叶片数'),
    ('sampling_indicator:leaf_position@1.0.0', '叶位序号'),
    ('sampling_indicator:lint_mass_kg@1.0.0', '皮棉重'),
    ('sampling_indicator:marketable_fruit_count@1.0.0', '商品果数'),
    ('sampling_indicator:marketable_storage_root_count@1.0.0', '商品块根数'),
    ('sampling_indicator:mature_pods_per_plant@1.0.0', '成熟荚数'),
    ('sampling_indicator:node_position@1.0.0', '节位序号'),
    ('sampling_indicator:open_boll_fraction@1.0.0', '吐絮率'),
    ('sampling_indicator:other_storage_root_count@1.0.0', '非商品块根数'),
    ('sampling_indicator:pod_length_cm@1.0.0', '荚长'),
    ('sampling_indicator:pods_per_plant@1.0.0', '结荚数'),
    ('sampling_indicator:raceme_order@1.0.0', '果序级次'),
    ('sampling_indicator:ripe_fruit_fresh_mass_kg@1.0.0', '成熟果实鲜重'),
    ('sampling_indicator:root_sample_dry_mass_g@1.0.0', '块根样品烘干重'),
    ('sampling_indicator:root_sample_dry_matter_fraction@1.0.0', '块根干物质质量分数'),
    ('sampling_indicator:root_sample_fresh_mass_g@1.0.0', '块根样品鲜重'),
    ('sampling_indicator:seed_cotton_mass_kg@1.0.0', '籽棉重'),
    ('sampling_indicator:seed_dry_mass_kg@1.0.0', '籽粒干重'),
    ('sampling_indicator:seed_fresh_mass_kg@1.0.0', '籽粒鲜重'),
    ('sampling_indicator:seed_moisture_fraction@1.0.0', '籽实含水质量分数'),
    ('sampling_indicator:seeds_per_pod@1.0.0', '每荚籽粒数'),
    ('sampling_indicator:seeds_per_silique@1.0.0', '每角粒数'),
    ('sampling_indicator:shelled_kernel_mass_kg@1.0.0', '籽仁重'),
    ('sampling_indicator:silique_count@1.0.0', '角果数'),
    ('sampling_indicator:soluble_solids_brix@1.0.0', '可溶性固形物含量'),
    ('sampling_indicator:storage_root_count@1.0.0', '块根数'),
    ('sampling_indicator:storage_root_dry_mass_kg@1.0.0', '块根干重'),
    ('sampling_indicator:storage_root_fresh_mass_kg@1.0.0', '块根鲜重'),
    ('sampling_indicator:storage_root_yield_kg_ha@1.0.0', '块根鲜产量'),
    ('sampling_indicator:threshed_achene_mass_kg@1.0.0', '脱盘瘦果重'),
    ('sampling_indicator:threshed_grain_mass_kg@1.0.0', '脱粒籽粒重'),
    ('sampling_indicator:threshed_seed_mass_kg@1.0.0', '脱壳或脱粒种子重'),
    ('sampling_indicator:tuber_count@1.0.0', '块茎数'),
    ('sampling_indicator:tuber_dm_kg_ha@1.0.0', '块茎干物质'),
    ('sampling_indicator:tuber_dm_kg_ha@1.1.0', '块茎干物质'),
    ('sampling_indicator:tuber_fresh_mass_kg@1.0.0', '块茎鲜重'),
    ('sampling_indicator:tuber_sample_dry_mass_g@1.0.0', '块茎样品烘干重'),
    ('sampling_indicator:tuber_sample_fresh_mass_g@1.0.0', '块茎样品鲜重')
), field_names AS (
    SELECT b.item_code, b.item_version, b.field_code, min(n.field_label) AS field_label
    FROM professional_names n
    JOIN collection_item_indicators b USING (catalog_key)
    JOIN collection_item_versions i USING (item_code, item_version)
    JOIN named_collection_forms v ON v.form_code = i.form_code
    WHERE i.state = 'draft' AND i.form_version = v.previous_form_version
    GROUP BY b.item_code, b.item_version, b.field_code
    HAVING count(DISTINCT n.field_label) = 1
)
UPDATE collection_item_fields f
SET field_label = n.field_label
FROM field_names n
WHERE (f.item_code, f.item_version, f.field_code) = (n.item_code, n.item_version, n.field_code)
  AND f.field_role IN ('observation', 'derived') AND f.field_label IS DISTINCT FROM n.field_label;

UPDATE collection_item_versions i
SET form_version = '2026-11-25.draft.5'
FROM named_collection_forms v
WHERE i.state = 'draft' AND i.form_code = v.form_code AND i.form_version = v.previous_form_version;

COMMIT;
