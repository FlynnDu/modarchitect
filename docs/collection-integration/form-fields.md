# 作物表单字段

固定版本：`2026-11-25.draft.6`。29 作物独立表；原始字段、只读结果、准确测量对象如下。
字段存在不等于已审核；动态必填以任务 rule.form_contract 为准。只读结果不提交。

## alfalfa — 苜蓿茎叶与刈割

表：`manual_obs_alfalfa`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|cut_date|刈割日期|date / DATE|—|quadrat|{}|否|
|stubble_height_cm|留茬高度|decimal / DOUBLE|cm|quadrat|{"min": 0}|否|
|cut_fresh_mass_kg|刈割茎叶鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|dry_matter_fraction|茎叶干物质质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|dry_matter_yield_kg_ha|干物质产量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|是|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0, "max": 500}|否|

条件规则：`[{"when": {"any_present": ["cut_fresh_mass_kg"]}, "require": ["cut_date"]}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## atractylodes — 苍术植株与根茎

表：`manual_obs_atractylodes`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|scientific_name|实际物种学名|text / TEXT|—|point/plant/quadrat/field_season|{}|否|
|rhizome_fresh_mass_kg|根茎鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|rhizome_dry_mass_kg|根茎干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|drying_batch_ref|干燥批次编号|text / TEXT|—|quadrat|{}|否|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## barley — 大麦植株与穗粒

表：`manual_obs_barley`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|fertile_spikes_per_m2|有效穗密度|decimal / DOUBLE|count_m2|quadrat|{"min": 0}|否|
|grains_per_spike|每穗粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|thousand_grain_mass_g|千粒重|decimal / DOUBLE|g|quadrat|{"min": 0}|否|
|grain_moisture_fraction|籽粒含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## cassava — 木薯植株与块根

表：`manual_obs_cassava`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|storage_root_count|块根数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|storage_root_fresh_mass_kg|块根鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|dry_matter_fraction|块根干物质质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"min": 0, "exclusive_min": true}|否|
|storage_root_yield_kg_ha|块根鲜产量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|是|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## castor — 蓖麻植株与蒴果籽实

表：`manual_obs_castor`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|raceme_order|果序级次|integer / BIGINT|count|plant|{"min": 0}|否|
|capsule_count|蒴果数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|threshed_seed_mass_kg|脱壳或脱粒种子重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|seed_moisture_fraction|籽实含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## cotton — 棉花植株与棉铃

表：`manual_obs_cotton`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|plant_height|株高|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|fruiting_branch_count|果枝数|integer / BIGINT|count|plant|{"min": 0}|否|
|boll_count|棉铃数|integer / BIGINT|count|plant|{"min": 0}|否|
|open_boll_fraction|吐絮率|decimal / DOUBLE|fraction|plant|{"min": 0, "max": 1}|否|
|seed_cotton_mass_kg|籽棉重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|lint_mass_kg|皮棉重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## cowpea — 豇豆植株与豆荚

表：`manual_obs_cowpea`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|plant_height|株高|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|production_use|生产用途|select / TEXT|—|plant/quadrat|{"options": [{"value": "fresh_pod", "label": "鲜荚"}, {"value": "dry_seed", "label": "干籽"}]}|否|
|marketable_pod_count|商品鲜荚数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|pod_length_cm|荚长|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|marketable_pod_fresh_mass_kg|商品鲜荚重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|seeds_per_pod|每荚籽粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|threshed_seed_mass_kg|脱壳或脱粒种子重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## cucumber — 黄瓜植株与商品果

表：`manual_obs_cucumber`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|main_vine_length_cm|主蔓长度|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|node_position|节位序号|integer / BIGINT|count|plant|{"min": 0}|否|
|internode_length|节间长|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|marketable_fruit_count|商品果数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|fruit_length_cm|果实纵径|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|marketable_fruit_fresh_mass_kg|商品果鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|marketable_fruit_yield|商品果产量|decimal / DOUBLE|kg_m2|quadrat|{"min": 0}|否|
|grade_code|商品等级编码|text / TEXT|—|quadrat|{}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|canopy_air_co2_ppm|冠层空气 CO₂ 浓度|decimal / DOUBLE|ppm|point|{"min": 0}|否|
|substrate_water_content_observed|基质体积含水率|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## fababean — 蚕豆植株与荚粒

表：`manual_obs_fababean`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|plant_height|株高|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|production_use|生产用途|select / TEXT|—|plant/quadrat|{"options": [{"value": "fresh_seed", "label": "鲜籽"}, {"value": "dry_seed", "label": "干籽"}]}|否|
|pods_per_plant|结荚数|integer / BIGINT|count|plant|{"min": 0}|否|
|seeds_per_pod|每荚籽粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|seed_fresh_mass_kg|籽粒鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|seed_dry_mass_kg|籽粒干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## forage — 牧草群落与刈割

表：`manual_obs_forage`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|botanical_composition|牧草物种组成|species_mix / TEXT|—|quadrat|{}|否|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|cut_date|刈割日期|date / DATE|—|quadrat|{}|否|
|cut_fresh_mass_kg|刈割茎叶鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|cut_dry_mass_kg|刈割茎叶干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["cut_fresh_mass_kg", "cut_dry_mass_kg"]}, "require": ["cut_date", "botanical_composition"]}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## groundnut — 花生植株与荚果

表：`manual_obs_groundnut`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|mature_pod_count|成熟荚果数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|dry_pod_mass_kg|荚果干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|shelled_kernel_mass_kg|籽仁重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"min": 0, "exclusive_min": true}|否|
|pod_yield_kg_ha|荚果产量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|是|
|shelling_fraction|出仁率|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|是|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## jerusalem_artichoke — 菊芋植株与块茎

表：`manual_obs_jerusalem_artichoke`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|tuber_count|块茎数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|tuber_fresh_mass_kg|块茎鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|tuber_dry_mass_kg|块茎干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"min": 0, "exclusive_min": true}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## leafy_vegetable — 小叶菜植株与商品叶

表：`manual_obs_leafy_vegetable`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|scientific_name|实际物种学名|text / TEXT|—|point/plant/quadrat/field_season|{}|否|
|marketable_organ|商品器官|text / TEXT|—|quadrat|{}|否|
|leaf_length|叶片长度|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|leaf_fresh_mass|叶鲜重|decimal / DOUBLE|g_plant|plant|{"min": 0}|否|
|marketable_fresh_mass_kg|商品部位鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|grade_code|商品等级编码|text / TEXT|—|quadrat|{}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|canopy_air_co2_ppm|冠层空气 CO₂ 浓度|decimal / DOUBLE|ppm|point|{"min": 0}|否|
|substrate_water_content_observed|基质体积含水率|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["marketable_fresh_mass_kg"]}, "require": ["scientific_name", "marketable_organ"]}]`

## maize — 玉米植株与穗粒

表：`manual_obs_maize`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|lai|叶面积指数|decimal / DOUBLE|m2_m2|field_season|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|ear_height_cm|穗位高|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|ear_count|穗数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|threshed_grain_mass_kg|脱粒籽粒重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|grain_moisture_fraction|籽粒含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|moisture_basis|含水率计量基准|select / TEXT|—|quadrat|{"options": [{"value": "wet_mass", "label": "以鲜样总质量为分母"}]}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"min": 0, "exclusive_min": true}|否|
|production_use|生产用途|select / TEXT|—|plant/quadrat|{"options": [{"value": "grain", "label": "成熟籽粒"}, {"value": "fresh_ear", "label": "鲜食穗"}]}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|lai_point|叶面积指数|decimal / DOUBLE|m2_m2|point|{"min": 0, "max": 15}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["grain_moisture_fraction"]}, "require": ["moisture_basis"]}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## medicinal_herb — 中草药植株与药用部位

表：`manual_obs_medicinal_herb`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|scientific_name|实际物种学名|text / TEXT|—|point/plant/quadrat/field_season|{}|否|
|medicine_name|药材名|text / TEXT|—|quadrat|{}|否|
|medicinal_organ|药用部位|text / TEXT|—|quadrat|{}|否|
|standard_ref|采用的药材标准编号|text / TEXT|—|quadrat|{}|否|
|organ_fresh_mass_kg|药用器官鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|organ_dry_mass_kg|药用器官干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|processing_batch_ref|药材处理批次编号|text / TEXT|—|quadrat|{}|否|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["organ_fresh_mass_kg", "organ_dry_mass_kg"]}, "require": ["scientific_name", "medicine_name", "medicinal_organ", "standard_ref"]}]`

## melilotoides — 扁蓿豆茎叶与地上干物质

表：`manual_obs_melilotoides`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|scientific_name|实际物种学名|text / TEXT|—|point/plant/quadrat/field_season|{}|否|
|production_use|生产用途|select / TEXT|—|plant/quadrat|{"options": [{"value": "forage", "label": "饲草"}]}|否|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|cut_fresh_mass_kg|刈割茎叶鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|cut_dry_mass_kg|刈割茎叶干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["cut_fresh_mass_kg", "cut_dry_mass_kg"]}, "require": ["scientific_name", "production_use"]}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## mungbean — 绿豆植株与荚粒

表：`manual_obs_mungbean`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|plant_height|株高|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|mature_pods_per_plant|成熟荚数|integer / BIGINT|count|plant|{"min": 0}|否|
|seeds_per_pod|每荚籽粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|hundred_seed_mass_g|百粒重|decimal / DOUBLE|g|quadrat|{"min": 0}|否|
|seed_moisture_fraction|籽实含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## potato — 马铃薯植株与块茎干物质

表：`manual_obs_potato`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|lai|叶面积指数|decimal / DOUBLE|m2_m2|field_season|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|tuber_count|块茎数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|tuber_fresh_mass_kg|块茎鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|tuber_sample_ref|块茎代表样编号|text / TEXT|—|quadrat|{}|否|
|tuber_sample_fresh_mass_g|块茎样品鲜重|decimal / DOUBLE|g|quadrat|{"min": 0, "exclusive_min": true}|否|
|tuber_sample_dry_mass_g|块茎样品烘干重|decimal / DOUBLE|g|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"min": 0, "exclusive_min": true}|否|
|tuber_dm_kg_ha|块茎干物质|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|是|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|lai_point|叶面积指数|decimal / DOUBLE|m2_m2|point|{"min": 0, "max": 15}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|tuber_dm_kg_ha_quadrat|块茎干物质|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|是|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["tuber_sample_dry_mass_g"]}, "require": ["tuber_sample_ref", "tuber_sample_fresh_mass_g"]}, {"rule": "lte", "left": "tuber_sample_dry_mass_g", "right": "tuber_sample_fresh_mass_g", "when_present": true}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}, {"when": {"any_present": ["tuber_dm_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## rapeseed — 油菜植株与角果籽粒

表：`manual_obs_rapeseed`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|silique_count|角果数|integer / BIGINT|count|plant|{"min": 0}|否|
|seeds_per_silique|每角粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|thousand_seed_mass_g|千粒重|decimal / DOUBLE|g|quadrat|{"min": 0}|否|
|seed_moisture_fraction|籽实含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## rice — 水稻植株与稻穗籽粒

表：`manual_obs_rice`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|plant_height|株高|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|lai|叶面积指数|decimal / DOUBLE|m2_m2|field_season|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|fertile_panicle_count|有效穗数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|grains_per_panicle|每穗粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|filled_grain_fraction|籽粒充实率|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|grain_mass_kg|籽粒重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|lai_point|叶面积指数|decimal / DOUBLE|m2_m2|point|{"min": 0, "max": 15}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## seed_onion — 洋葱植株与鳞茎

表：`manual_obs_seed_onion`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|production_use|生产用途|select / TEXT|—|plant/quadrat|{"options": [{"value": "bulb", "label": "商品鳞茎"}, {"value": "seed", "label": "制种，当前字段待补"}]}|否|
|leaf_count|叶片数|integer / BIGINT|count|plant|{"min": 0}|否|
|bulb_diameter_mm|鳞茎横径|decimal / DOUBLE|mm|plant|{"min": 0}|否|
|bulb_fresh_mass_kg|鳞茎鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|maturity_criterion|成熟观察判据|text / TEXT|—|plant|{}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## soybean — 大豆植株与荚粒

表：`manual_obs_soybean`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|plant_height|株高|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|lai|叶面积指数|decimal / DOUBLE|m2_m2|field_season|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|production_use|生产用途|select / TEXT|—|plant/quadrat|{"options": [{"value": "fresh_seed", "label": "鲜食籽粒"}, {"value": "dry_seed", "label": "成熟籽粒"}]}|否|
|pods_per_plant|结荚数|integer / BIGINT|count|plant|{"min": 0}|否|
|seeds_per_pod|每荚籽粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|hundred_seed_mass_g|百粒重|decimal / DOUBLE|g|quadrat|{"min": 0}|否|
|seed_moisture_fraction|籽实含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|lai_point|叶面积指数|decimal / DOUBLE|m2_m2|point|{"min": 0, "max": 15}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## sugarbeet — 甜菜植株与储藏根

表：`manual_obs_sugarbeet`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|lai|叶面积指数|decimal / DOUBLE|m2_m2|field_season|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|storage_root_fresh_mass_kg|块根鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|root_sample_ref|贮藏根代表样编号|text / TEXT|—|quadrat|{}|否|
|root_sample_fresh_mass_g|块根样品鲜重|decimal / DOUBLE|g|quadrat|{"min": 0, "exclusive_min": true}|否|
|root_sample_dry_mass_g|块根样品烘干重|decimal / DOUBLE|g|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"min": 0, "exclusive_min": true}|否|
|soluble_solids_brix|可溶性固形物含量|decimal / DOUBLE|brix|quadrat|{"min": 0, "max": 100}|否|
|soluble_solids_method_ref|可溶性固形物测定方法|text / TEXT|—|quadrat|{}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|lai_point|叶面积指数|decimal / DOUBLE|m2_m2|point|{"min": 0, "max": 15}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|storage_root_dry_mass_kg|块根干重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|root_sample_dry_matter_fraction|块根干物质质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|是|

条件规则：`[{"when": {"any_present": ["root_sample_dry_mass_g"]}, "require": ["root_sample_ref", "root_sample_fresh_mass_g"]}, {"rule": "lte", "left": "root_sample_dry_mass_g", "right": "root_sample_fresh_mass_g", "when_present": true}, {"when": {"any_present": ["soluble_solids_brix"]}, "require": ["soluble_solids_method_ref"]}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}, {"rule": "lte", "left": "storage_root_dry_mass_kg", "right": "storage_root_fresh_mass_kg", "when_present": true}]`

## sunflower — 向日葵植株与花盘籽实

表：`manual_obs_sunflower`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|head_diameter_cm|花盘直径|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|filled_achene_fraction|瘦果充实率|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|threshed_achene_mass_kg|脱盘瘦果重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|achene_moisture_fraction|瘦果含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## sweetpotato — 甘薯藤蔓与块根

表：`manual_obs_sweetpotato`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|main_vine_length_cm|主蔓长度|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|marketable_storage_root_count|商品块根数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|other_storage_root_count|非商品块根数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|marketable_storage_root_fresh_mass_kg|商品块根鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|other_storage_root_fresh_mass_kg|非商品块根鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|storage_root_dry_matter_fraction|块根干物质质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`

## tobacco — 烟草植株与商品叶

表：`manual_obs_tobacco`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|leaf_position|叶位序号|integer / BIGINT|count|plant|{"min": 0}|否|
|leaf_length|叶片长度|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|leaf_width|叶片宽度|decimal / DOUBLE|cm|plant|{"min": 0}|否|
|leaf_fresh_mass|叶鲜重|decimal / DOUBLE|g_plant|plant|{"min": 0}|否|
|cured_leaf_mass_kg|烤后叶重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|grade_code|商品等级编码|text / TEXT|—|quadrat|{}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## tomato — 番茄植株与果穗果实

表：`manual_obs_tomato`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|fruit_truss_count|果穗数|integer / BIGINT|count|plant|{"min": 0}|否|
|fruit_set_count|坐果数|integer / BIGINT|count|plant|{"min": 0}|否|
|marketable_fruit_count|商品果数|integer / BIGINT|count|quadrat|{"min": 0}|否|
|marketable_fruit_fresh_mass_kg|商品果鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|marketable_fruit_yield|商品果产量|decimal / DOUBLE|kg_m2|quadrat|{"min": 0}|否|
|stem_diameter|茎粗|decimal / DOUBLE|mm|plant|{"min": 0}|否|
|stem_leaf_fresh_mass|茎叶总鲜重|decimal / DOUBLE|g_plant|plant|{"min": 0}|否|
|grade_code|商品等级编码|text / TEXT|—|quadrat|{}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|canopy_air_co2_ppm|冠层空气 CO₂ 浓度|decimal / DOUBLE|ppm|point|{"min": 0}|否|
|substrate_water_content_observed|基质体积含水率|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|plant_leaf_area|总叶面积|decimal / DOUBLE|cm2_plant|plant|{"min": 0}|否|
|stem_fresh_mass|茎鲜重|decimal / DOUBLE|g_plant|plant|{"min": 0}|否|

条件规则：`[]`

## watermelon — 西瓜藤蔓与果实

表：`manual_obs_watermelon`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|canopy_cover|冠层覆盖度|decimal / DOUBLE|fraction|field_season|{"min": 0, "max": 1}|否|
|fruit_count_per_plant|果实数|integer / BIGINT|count|plant|{"min": 0}|否|
|ripe_fruit_fresh_mass_kg|成熟果实鲜重|decimal / DOUBLE|kg|quadrat|{"min": 0}|否|
|marketable_fruit_yield|商品果产量|decimal / DOUBLE|kg_m2|quadrat|{"min": 0}|否|
|grade_code|商品等级编码|text / TEXT|—|quadrat|{}|否|
|canopy_cover_point|冠层覆盖度|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|canopy_air_co2_ppm|冠层空气 CO₂ 浓度|decimal / DOUBLE|ppm|point|{"min": 0}|否|
|substrate_water_content_observed|基质体积含水率|decimal / DOUBLE|fraction|point|{"min": 0, "max": 1}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[]`

## wheat — 小麦植株与穗粒

表：`manual_obs_wheat`。

|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|
|---|---|---|---|---|---|---|
|height_cm|株高|decimal / DOUBLE|cm|point|{"min": 0}|否|
|lai|叶面积指数|decimal / DOUBLE|m2_m2|field_season|{"min": 0}|否|
|agb_kg_ha|地上生物量|decimal / DOUBLE|kg_ha|field_season|{"min": 0}|否|
|fertile_spikes_per_m2|有效穗密度|decimal / DOUBLE|count_m2|quadrat|{"min": 0}|否|
|grains_per_spike|每穗粒数|integer / BIGINT|count|plant|{"min": 0}|否|
|thousand_grain_mass_g|千粒重|decimal / DOUBLE|g|quadrat|{"min": 0}|否|
|grain_moisture_fraction|籽粒含水质量分数|decimal / DOUBLE|fraction|quadrat|{"min": 0, "max": 1}|否|
|lai_point|叶面积指数|decimal / DOUBLE|m2_m2|point|{"min": 0, "max": 15}|否|
|agb_kg_ha_quadrat|地上生物量|decimal / DOUBLE|kg_ha|quadrat|{"min": 0}|否|
|sampled_area_m2|有效采样面积|decimal / DOUBLE|m2|quadrat|{"exclusive_min": 0}|否|
|root_zone_temperature_10cm|根区温度（10 cm）|decimal / DOUBLE|celsius|point|{"min": -40, "max": 90}|否|
|canopy_ppfd_observed|冠层光合光子通量密度（PPFD）|decimal / DOUBLE|umol_m2_s|point|{"min": 0}|否|
|irrigation_depth_daily|日灌溉深度|decimal / DOUBLE|mm|field_season|{"min": 0}|否|
|soil_nitrate_n_0_20cm|0–20 cm 土样硝态氮|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_olsen_p_0_20cm|0–20 cm 土样 Olsen 有效磷|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|
|soil_exchangeable_k_0_20cm|0–20 cm 土样交换性钾|decimal / DOUBLE|mg_kg|point|{"min": 0}|否|

条件规则：`[{"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}]`
