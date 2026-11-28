# 第三方采集表单字段

数值由平台不可变来源快照管理，业务 MySQL 的 mc_source_acquisition 保存请求、状态和快照引用；目录缓存见 mc_form_version/mc_item_version。
本页为自动来源字段字典，不通过人工 submission 录入。按实际研究 resolve 的命中指标展示。历史/内部字段不得作为新研究输入。

## third_party_satellite — 卫星采集

采集项：`third_party_satellite@2026-11-24.draft.1`；表单版本：`2026-11-25.draft.3`。

|字段|名称|单位代码|尺度|准确指标/采用资格|单字段校验|
|---|---|---|---|---|---|
|sentinel2_evi2_neighborhood|双波段增强植被指数（EVI2）|dimensionless|field_season|variable_source:sentinel2_evi2_neighborhood@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 2.5, "minimum": -2.5}|
|sentinel2_gndvi_neighborhood|绿光归一化植被指数（GNDVI）|dimensionless|field_season|variable_source:sentinel2_gndvi_neighborhood@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 1, "minimum": -1}|
|sentinel2_ndmi_neighborhood|归一化水分指数（NDMI）|dimensionless|field_season|variable_source:sentinel2_ndmi_neighborhood@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 1, "minimum": -1}|
|sentinel2_ndre_neighborhood|红边归一化植被指数（NDRE）|dimensionless|field_season|variable_source:sentinel2_ndre_neighborhood@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 1, "minimum": -1}|
|sentinel2_ndvi_neighborhood|归一化植被指数（NDVI）|dimensionless|field_season|variable_source:sentinel2_ndvi_neighborhood@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 1, "minimum": -1}|
|sentinel2_nir_reflectance|哨兵2近红外反射率（B08）|dimensionless|field_season|variable_source:sentinel2_nir_reflectance@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|sentinel2_red_reflectance|哨兵2红光反射率（B04）|dimensionless|field_season|variable_source:sentinel2_red_reflectance@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|sentinel2_savi_neighborhood|土壤调节植被指数（SAVI）|dimensionless|field_season|variable_source:sentinel2_savi_neighborhood@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 1.5, "minimum": -1.5}|

## third_party_soil — 土壤采集

采集项：`third_party_soil@2026-11-24.draft.1`；表单版本：`2026-11-24.draft.2`。

|字段|名称|单位代码|尺度|准确指标/采用资格|单字段校验|
|---|---|---|---|---|---|
|soil_bdod|土壤容重|kg_dm3|field_season|variable_source:soil_bdod@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_cec|土壤阳离子交换量|cmol_kg|field_season|variable_source:soil_cec@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_cfvo|土壤粗碎片体积分数|percent|field_season|variable_source:soil_cfvo@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_clay|土壤黏粒含量|percent|field_season|variable_source:soil_clay@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_phh2o|土壤pH（水提）|dimensionless|field_season|variable_source:soil_phh2o@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_sand|土壤砂粒含量|percent|field_season|variable_source:soil_sand@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_silt|土壤粉粒含量|percent|field_season|variable_source:soil_silt@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_soc|土壤有机碳|g_kg|field_season|variable_source:soil_soc@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_wv0010|土壤10kPa持水量|fraction|field_season|variable_source:soil_wv0010@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_wv0033|土壤33kPa持水量|fraction|field_season|variable_source:soil_wv0033@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|soil_wv1500|土壤1500kPa持水量|fraction|field_season|variable_source:soil_wv1500@1.0.0 (历史/内部/待核定)|{"type": "number"}|

## third_party_weather — 气象采集

采集项：`third_party_weather@2026-11-24.draft.1`；表单版本：`2026-11-25.draft.3`。

|字段|名称|单位代码|尺度|准确指标/采用资格|单字段校验|
|---|---|---|---|---|---|
|daylight_duration_daily|天文日长|hour|field_season|variable_source:daylight_duration_daily@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 24, "minimum": 0}|
|precipitation_daily|日降水量|mm|field_season|variable_source:precipitation_daily@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|reference_et0_daily|日参考蒸散量（ET₀）|mm|field_season|variable_source:reference_et0_daily@1.0.0 (历史/内部/待核定)|{"type": "number", "minimum": 0}|
|relative_humidity_mean_daily|日均空气相对湿度|percent|field_season|variable_source:relative_humidity_mean_daily@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 100, "minimum": 0}|
|soil_moisture_7_28cm_daily|7–28 cm 日均土壤体积含水率|fraction|field_season|variable_source:soil_moisture_7_28cm_daily@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 1, "minimum": 0}|
|soil_temperature_0_7cm_daily|0–7 cm 表土日均温|celsius|field_season|variable_source:soil_temperature_0_7cm_daily@1.0.0 (历史/内部/待核定)|{"type": "number", "maximum": 65, "minimum": -95}|
|solar_radiation_daily|日太阳辐射|kj_m2|field_season|variable_source:solar_radiation_daily@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|temperature_maximum_daily|日最高气温|celsius|field_season|variable_source:temperature_maximum_daily@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|temperature_mean_daily|日平均气温|celsius|field_season|variable_source:temperature_mean_daily@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|temperature_minimum_daily|日最低气温|celsius|field_season|variable_source:temperature_minimum_daily@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|vapour_pressure_daily|日露点换算水汽压|kpa|field_season|variable_source:vapour_pressure_daily@1.0.0 (历史/内部/待核定)|{"type": "number"}|
|vpd_maximum_daily|日最大水汽压亏缺（VPD）|kpa|field_season|variable_source:vpd_maximum_daily@1.0.0 (历史/内部/待核定)|{"type": "number", "minimum": 0}|
|wind_speed_2m_daily|2米日风速|m_s|field_season|variable_source:wind_speed_2m_daily@1.0.0 (历史/内部/待核定)|{"type": "number"}|

取数属性按 research-inputs.json 的 source.selection_schema 选择；任务发布不等于已取到数据。
NDVI是自动第三方指标；B04/B08仅保留内部/历史证据，不能展示为当前可选模型输入。约60m×60m参考窗口不等于整地块均值。
