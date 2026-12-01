# MySQL 表词典

MySQL 8.4；业务端接入建议结构。模型中心仍使用 PostgreSQL。
所有业务关联含 provider_name/company_id；标识符区分大小写。时间保存 UTC，业务日期按 Asia/Shanghai。
表单宽表可选列均允许 NULL；当前最终值录入按任务 entry_form 验证必填、单位及质量规则，旧原始测量合同保留。
启用严格 SQL 模式（含 STRICT_TRANS_TABLES、NO_ZERO_DATE、NO_ZERO_IN_DATE），保持外键与 CHECK 生效；禁止用宽松日期转换绕过校验。
回执和观测在同一业务事务写入；未收到成功回执只保存 mc_submission_attempt，不写已验收表。
字段全目录见 [form-fields.md](form-fields.md)。DDL：[mysql-schema.sql](mysql-schema.sql)。

## mc_form_version

准确表单版本缓存

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|form_code|VARCHAR(96)|否|form_code|
|form_version|VARCHAR(128)|否|form_version|
|definition_json|JSON|否|完整字段、尺度和质量规则，保留原版本|

约束：

- `PRIMARY KEY (form_code,form_version)`
- `CHECK(JSON_TYPE(definition_json)='OBJECT')`

## mc_item_version

人工及第三方采集项缓存

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|item_code|VARCHAR(96)|否|采集项代码|
|item_version|VARCHAR(128)|否|采集项版本|
|form_code|VARCHAR(96)|否|表单代码|
|form_version|VARCHAR(128)|否|准确表单版本|
|collection_kind|VARCHAR(16)|否|manual/weather/soil/satellite|
|definition_json|JSON|否|collection-items 中完整采集项，包括状态和指标|

约束：

- `PRIMARY KEY(item_code,item_version)`
- `FOREIGN KEY(form_code,form_version) REFERENCES mc_form_version(form_code,form_version)`
- `CHECK(collection_kind IN ('manual','weather','soil','satellite'))`

## mc_indicator_mapping

准确指标、作物、表单字段和采集项映射缓存

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|mapping_id|CHAR(64)|否|下列准确关系的 SHA-256，缓存唯一键|
|crop_code|VARCHAR(96)|否|第一步选择的作物代码|
|catalog_key|VARCHAR(128)|否|含版本的准确指标 key|
|item_code|VARCHAR(96)|否|采集项代码|
|item_version|VARCHAR(128)|否|准确版本|
|field_code|VARCHAR(96)|是|真实字段，待补字段允许空|
|definition_json|JSON|否|完整 resolve.indicators 项；source_binding/单位/尺度/状态|

约束：

- `PRIMARY KEY(mapping_id)`
- `FOREIGN KEY(item_code,item_version) REFERENCES mc_item_version(item_code,item_version)`

## mc_study_binding

业务研究与平台实例关联，人工和纯第三方研究共用

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台实例 UUID|
|study_json|JSON|否|完整实例响应，含版本、对象、授权单元与观察日期|

约束：

- `PRIMARY KEY(provider_name,company_id,study_id)`
- `CHECK(company_id>0)`

## mc_collection_plan

实施实例冻结人工计划镜像

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|实施实例 UUID|
|design_id|CHAR(36)|否|方案 UUID|
|design_version_id|CHAR(36)|否|固定版本 UUID|
|plan_json|JSON|否|确认计划接口完整响应；不可改写 rules|
|created_at|DATETIME(6)|否|UTC 时间|

约束：

- `PRIMARY KEY(provider_name,company_id,study_id)`
- `FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)`

## mc_collection_task

业务待办与平台任务关联

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务 UUID|
|study_id|CHAR(36)|否|实施实例 UUID|
|rule_code|VARCHAR(96)|否|冻结规则代码|
|crop_code|VARCHAR(96)|否|任务 object.crop_code|
|field_ref|TEXT|否|准确地块引用|
|season_ref|TEXT|否|种植季引用|
|point_ref|TEXT|是|选定点或区域引用；整地块为空|
|sample_ref|TEXT|是|plant/quadrat 必填；其余为空|
|variety_no|TEXT|否|任务品种编号，业务端核验归属|
|unit_kind|VARCHAR(16)|否|冻结测量对象 field_season/point/plant/quadrat|
|business_date|DATE|否|北京时间业务日|
|task_json|JSON|否|完整任务含 rule/form_contract/物候证据|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id)`
- `UNIQUE(provider_name,company_id,task_id,unit_kind)`
- `UNIQUE(provider_name,company_id,task_id,unit_kind,crop_code)`
- `FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_collection_plan(provider_name,company_id,study_id)`
- `CHECK(unit_kind IN ('field_season','point','plant','quadrat'))`
- `CHECK((unit_kind='field_season' AND point_ref IS NULL) OR (unit_kind<>'field_season' AND point_ref IS NOT NULL AND CHAR_LENGTH(TRIM(point_ref))>0))`
- `CHECK((unit_kind IN ('plant','quadrat') AND sample_ref IS NOT NULL AND CHAR_LENGTH(TRIM(sample_ref))>0) OR (unit_kind IN ('field_season','point') AND sample_ref IS NULL))`
- `CHECK(CHAR_LENGTH(TRIM(variety_no))>0)`

## mc_submission_attempt

业务待发送及失败草稿，不属于已验收观测

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|request_id|CHAR(36)|否|发送前持久化，作为 Idempotency-Key|
|task_id|CHAR(36)|否|平台任务 UUID|
|payload_json|JSON|否|原始请求，未知结果重试时保持不变|
|payload_sha256|CHAR(64)|否|业务原请求摘要；不是平台标准化记录摘要|
|send_state|VARCHAR(16)|否|pending/saved/rejected|
|response_json|JSON|是|原始成功或失败响应，服务端去除敏感信息|
|updated_at|DATETIME(6)|否|UTC 时间|

约束：

- `PRIMARY KEY(provider_name,company_id,request_id)`
- `UNIQUE(provider_name,company_id,request_id,task_id)`
- `FOREIGN KEY(provider_name,company_id,task_id) REFERENCES mc_collection_task(provider_name,company_id,task_id)`
- `CHECK(send_state IN ('pending','saved','rejected'))`

## mc_collection_receipt

唯一不可变成功回执，只有 HTTP200 completed 后写入

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|一个任务至多一个已验收回执|
|submission_id|CHAR(36)|否|平台回执 UUID|
|request_id|CHAR(36)|否|成功请求 UUID|
|accepted_records|INT|否|1..200|
|response_json|JSON|否|完整成功回执|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id)`
- `UNIQUE(provider_name,company_id,submission_id)`
- `FOREIGN KEY(provider_name,company_id,task_id) REFERENCES mc_collection_task(provider_name,company_id,task_id)`
- `FOREIGN KEY(provider_name,company_id,request_id,task_id) REFERENCES mc_submission_attempt(provider_name,company_id,request_id,task_id)`
- `CHECK(accepted_records BETWEEN 1 AND 200)`

## mc_observation

成功回执下的原始观测头与证据

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|成功回执任务|
|record_key|CHAR(64)|否|UTF-8 record_ref 的 SHA-256，本地长引用索引|
|record_ref|TEXT|否|原始业务记录引用；同批不能重复|
|unit_kind|VARCHAR(16)|否|与任务相同|
|crop_code|VARCHAR(96)|否|与任务的作物相同，由复合外键约束|
|observed_on|DATE|是|新最终值协议的实际采集日期；不伪造时刻|
|observed_at|DATETIME(6)|是|旧时刻协议转 UTC 保存；与 observed_on 必须且只能填写一个|
|observation_json|JSON|否|保持成功观测原文；新日期协议不含补充记录，旧回执不重写|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `UNIQUE(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `FOREIGN KEY(provider_name,company_id,task_id) REFERENCES mc_collection_receipt(provider_name,company_id,task_id)`
- `FOREIGN KEY(provider_name,company_id,task_id,unit_kind,crop_code) REFERENCES mc_collection_task(provider_name,company_id,task_id,unit_kind,crop_code)`
- `CHECK(CHAR_LENGTH(TRIM(record_ref))>0)`
- `CONSTRAINT mc_observation_actual_date_ck CHECK((observed_on IS NOT NULL AND observed_at IS NULL) OR (observed_on IS NULL AND observed_at IS NOT NULL))`

## mc_source_acquisition

第三方采集请求和快照引用，不能用人工任务替代

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|acquisition_id|CHAR(36)|否|平台采集 UUID|
|study_id|CHAR(36)|否|实施实例 UUID|
|request_id|CHAR(36)|否|Idempotency-Key|
|request_json|JSON|否|原始范围、对象及需求代码|
|response_json|JSON|否|原始 status/snapshot_ids/error，空快照不代表成功|

约束：

- `PRIMARY KEY(provider_name,company_id,acquisition_id)`
- `FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)`

## manual_obs_alfalfa

苜蓿茎叶与刈割

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|cut_date|DATE|是|刈割日期；单位=文本；测量=quadrat|
|stubble_height_cm|DOUBLE|是|留茬高度；单位=cm；测量=quadrat|
|cut_fresh_mass_kg|DOUBLE|是|刈割茎叶鲜重；单位=kg；测量=quadrat|
|dry_matter_fraction|DOUBLE|是|茎叶干物质质量分数；单位=fraction；测量=quadrat|
|dry_matter_yield_kg_ha|DOUBLE|是|干物质产量；单位=kg_ha；测量=quadrat；只读计算|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='alfalfa')`
- `CHECK(`cut_date` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`stubble_height_cm` IS NULL OR (unit_kind IN ('quadrat') AND `stubble_height_cm`>=0))`
- `CHECK(`cut_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `cut_fresh_mass_kg`>=0))`
- `CHECK(`dry_matter_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `dry_matter_fraction`>=0 AND `dry_matter_fraction`<=1))`
- `CHECK(`dry_matter_yield_kg_ha` IS NULL OR (unit_kind IN ('quadrat') AND `dry_matter_yield_kg_ha`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0 AND `height_cm`<=500))`

## manual_obs_atractylodes

苍术植株与根茎

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|scientific_name|TEXT|是|实际物种学名；单位=文本；测量=point/plant/quadrat/field_season|
|rhizome_fresh_mass_kg|DOUBLE|是|根茎鲜重；单位=kg；测量=quadrat|
|rhizome_dry_mass_kg|DOUBLE|是|根茎干重；单位=kg；测量=quadrat|
|drying_batch_ref|TEXT|是|干燥批次编号；单位=文本；测量=quadrat|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='atractylodes')`
- `CHECK(`scientific_name` IS NULL OR (unit_kind IN ('point','plant','quadrat','field_season')))`
- `CHECK(`rhizome_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `rhizome_fresh_mass_kg`>=0))`
- `CHECK(`rhizome_dry_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `rhizome_dry_mass_kg`>=0))`
- `CHECK(`drying_batch_ref` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_barley

大麦植株与穗粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|fertile_spikes_per_m2|DOUBLE|是|有效穗密度；单位=count_m2；测量=quadrat|
|grains_per_spike|BIGINT|是|每穗粒数；单位=count；测量=plant|
|thousand_grain_mass_g|DOUBLE|是|千粒重；单位=g；测量=quadrat|
|grain_moisture_fraction|DOUBLE|是|籽粒含水质量分数；单位=fraction；测量=quadrat|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='barley')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`fertile_spikes_per_m2` IS NULL OR (unit_kind IN ('quadrat') AND `fertile_spikes_per_m2`>=0))`
- `CHECK(`grains_per_spike` IS NULL OR (unit_kind IN ('plant') AND `grains_per_spike`>=0))`
- `CHECK(`thousand_grain_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `thousand_grain_mass_g`>=0))`
- `CHECK(`grain_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `grain_moisture_fraction`>=0 AND `grain_moisture_fraction`<=1))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_cassava

木薯植株与块根

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|storage_root_count|BIGINT|是|块根数；单位=count；测量=quadrat|
|storage_root_fresh_mass_kg|DOUBLE|是|块根鲜重；单位=kg；测量=quadrat|
|dry_matter_fraction|DOUBLE|是|块根干物质质量分数；单位=fraction；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|storage_root_yield_kg_ha|DOUBLE|是|块根鲜产量；单位=kg_ha；测量=quadrat；只读计算|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='cassava')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`storage_root_count` IS NULL OR (unit_kind IN ('quadrat') AND `storage_root_count`>=0))`
- `CHECK(`storage_root_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `storage_root_fresh_mass_kg`>=0))`
- `CHECK(`dry_matter_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `dry_matter_fraction`>=0 AND `dry_matter_fraction`<=1))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat') AND `sampled_area_m2`>0))`
- `CHECK(`storage_root_yield_kg_ha` IS NULL OR (unit_kind IN ('quadrat') AND `storage_root_yield_kg_ha`>=0))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_castor

蓖麻植株与蒴果籽实

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|raceme_order|BIGINT|是|果序级次；单位=count；测量=plant|
|capsule_count|BIGINT|是|蒴果数；单位=count；测量=quadrat|
|threshed_seed_mass_kg|DOUBLE|是|脱壳或脱粒种子重；单位=kg；测量=quadrat|
|seed_moisture_fraction|DOUBLE|是|籽实含水质量分数；单位=fraction；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='castor')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`raceme_order` IS NULL OR (unit_kind IN ('plant') AND `raceme_order`>=0))`
- `CHECK(`capsule_count` IS NULL OR (unit_kind IN ('quadrat') AND `capsule_count`>=0))`
- `CHECK(`threshed_seed_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `threshed_seed_mass_kg`>=0))`
- `CHECK(`seed_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `seed_moisture_fraction`>=0 AND `seed_moisture_fraction`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_cotton

棉花植株与棉铃

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|plant_height|DOUBLE|是|株高；单位=cm；测量=plant|
|fruiting_branch_count|BIGINT|是|果枝数；单位=count；测量=plant|
|boll_count|BIGINT|是|棉铃数；单位=count；测量=plant|
|open_boll_fraction|DOUBLE|是|吐絮率；单位=fraction；测量=plant|
|seed_cotton_mass_kg|DOUBLE|是|籽棉重；单位=kg；测量=quadrat|
|lint_mass_kg|DOUBLE|是|皮棉重；单位=kg；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='cotton')`
- `CHECK(`plant_height` IS NULL OR (unit_kind IN ('plant') AND `plant_height`>=0))`
- `CHECK(`fruiting_branch_count` IS NULL OR (unit_kind IN ('plant') AND `fruiting_branch_count`>=0))`
- `CHECK(`boll_count` IS NULL OR (unit_kind IN ('plant') AND `boll_count`>=0))`
- `CHECK(`open_boll_fraction` IS NULL OR (unit_kind IN ('plant') AND `open_boll_fraction`>=0 AND `open_boll_fraction`<=1))`
- `CHECK(`seed_cotton_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `seed_cotton_mass_kg`>=0))`
- `CHECK(`lint_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `lint_mass_kg`>=0))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_cowpea

豇豆植株与豆荚

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|plant_height|DOUBLE|是|株高；单位=cm；测量=plant|
|production_use|TEXT|是|生产用途；单位=文本；测量=plant/quadrat|
|marketable_pod_count|BIGINT|是|商品鲜荚数；单位=count；测量=quadrat|
|pod_length_cm|DOUBLE|是|荚长；单位=cm；测量=plant|
|marketable_pod_fresh_mass_kg|DOUBLE|是|商品鲜荚重；单位=kg；测量=quadrat|
|seeds_per_pod|BIGINT|是|每荚籽粒数；单位=count；测量=plant|
|threshed_seed_mass_kg|DOUBLE|是|脱壳或脱粒种子重；单位=kg；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='cowpea')`
- `CHECK(`plant_height` IS NULL OR (unit_kind IN ('plant') AND `plant_height`>=0))`
- `CHECK(`production_use` IS NULL OR (unit_kind IN ('plant','quadrat') AND `production_use` IN ('fresh_pod','dry_seed')))`
- `CHECK(`marketable_pod_count` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_pod_count`>=0))`
- `CHECK(`pod_length_cm` IS NULL OR (unit_kind IN ('plant') AND `pod_length_cm`>=0))`
- `CHECK(`marketable_pod_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_pod_fresh_mass_kg`>=0))`
- `CHECK(`seeds_per_pod` IS NULL OR (unit_kind IN ('plant') AND `seeds_per_pod`>=0))`
- `CHECK(`threshed_seed_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `threshed_seed_mass_kg`>=0))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_cucumber

黄瓜植株与商品果

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|main_vine_length_cm|DOUBLE|是|主蔓长度；单位=cm；测量=plant|
|node_position|BIGINT|是|节位序号；单位=count；测量=plant|
|internode_length|DOUBLE|是|节间长；单位=cm；测量=plant|
|marketable_fruit_count|BIGINT|是|商品果数；单位=count；测量=quadrat|
|fruit_length_cm|DOUBLE|是|果实纵径；单位=cm；测量=plant|
|marketable_fruit_fresh_mass_kg|DOUBLE|是|商品果鲜重；单位=kg；测量=quadrat|
|marketable_fruit_yield|DOUBLE|是|商品果产量；单位=kg_m2；测量=quadrat|
|grade_code|TEXT|是|商品等级编码；单位=文本；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|canopy_air_co2_ppm|DOUBLE|是|冠层空气 CO₂ 浓度；单位=ppm；测量=point|
|substrate_water_content_observed|DOUBLE|是|基质体积含水率；单位=fraction；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='cucumber')`
- `CHECK(`main_vine_length_cm` IS NULL OR (unit_kind IN ('plant') AND `main_vine_length_cm`>=0))`
- `CHECK(`node_position` IS NULL OR (unit_kind IN ('plant') AND `node_position`>=0))`
- `CHECK(`internode_length` IS NULL OR (unit_kind IN ('plant') AND `internode_length`>=0))`
- `CHECK(`marketable_fruit_count` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fruit_count`>=0))`
- `CHECK(`fruit_length_cm` IS NULL OR (unit_kind IN ('plant') AND `fruit_length_cm`>=0))`
- `CHECK(`marketable_fruit_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fruit_fresh_mass_kg`>=0))`
- `CHECK(`marketable_fruit_yield` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fruit_yield`>=0))`
- `CHECK(`grade_code` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`canopy_air_co2_ppm` IS NULL OR (unit_kind IN ('point') AND `canopy_air_co2_ppm`>=0))`
- `CHECK(`substrate_water_content_observed` IS NULL OR (unit_kind IN ('point') AND `substrate_water_content_observed`>=0 AND `substrate_water_content_observed`<=1))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_fababean

蚕豆植株与荚粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|plant_height|DOUBLE|是|株高；单位=cm；测量=plant|
|production_use|TEXT|是|生产用途；单位=文本；测量=plant/quadrat|
|pods_per_plant|BIGINT|是|结荚数；单位=count；测量=plant|
|seeds_per_pod|BIGINT|是|每荚籽粒数；单位=count；测量=plant|
|seed_fresh_mass_kg|DOUBLE|是|籽粒鲜重；单位=kg；测量=quadrat|
|seed_dry_mass_kg|DOUBLE|是|籽粒干重；单位=kg；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='fababean')`
- `CHECK(`plant_height` IS NULL OR (unit_kind IN ('plant') AND `plant_height`>=0))`
- `CHECK(`production_use` IS NULL OR (unit_kind IN ('plant','quadrat') AND `production_use` IN ('fresh_seed','dry_seed')))`
- `CHECK(`pods_per_plant` IS NULL OR (unit_kind IN ('plant') AND `pods_per_plant`>=0))`
- `CHECK(`seeds_per_pod` IS NULL OR (unit_kind IN ('plant') AND `seeds_per_pod`>=0))`
- `CHECK(`seed_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `seed_fresh_mass_kg`>=0))`
- `CHECK(`seed_dry_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `seed_dry_mass_kg`>=0))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_forage

牧草群落与刈割

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|botanical_composition|TEXT|是|牧草物种组成；单位=文本；测量=quadrat|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|cut_date|DATE|是|刈割日期；单位=文本；测量=quadrat|
|cut_fresh_mass_kg|DOUBLE|是|刈割茎叶鲜重；单位=kg；测量=quadrat|
|cut_dry_mass_kg|DOUBLE|是|刈割茎叶干重；单位=kg；测量=quadrat|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='forage')`
- `CHECK(`botanical_composition` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`cut_date` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`cut_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `cut_fresh_mass_kg`>=0))`
- `CHECK(`cut_dry_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `cut_dry_mass_kg`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_groundnut

花生植株与荚果

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|mature_pod_count|BIGINT|是|成熟荚果数；单位=count；测量=quadrat|
|dry_pod_mass_kg|DOUBLE|是|荚果干重；单位=kg；测量=quadrat|
|shelled_kernel_mass_kg|DOUBLE|是|籽仁重；单位=kg；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|pod_yield_kg_ha|DOUBLE|是|荚果产量；单位=kg_ha；测量=quadrat；只读计算|
|shelling_fraction|DOUBLE|是|出仁率；单位=fraction；测量=quadrat；只读计算|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='groundnut')`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`mature_pod_count` IS NULL OR (unit_kind IN ('quadrat') AND `mature_pod_count`>=0))`
- `CHECK(`dry_pod_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `dry_pod_mass_kg`>=0))`
- `CHECK(`shelled_kernel_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `shelled_kernel_mass_kg`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat') AND `sampled_area_m2`>0))`
- `CHECK(`pod_yield_kg_ha` IS NULL OR (unit_kind IN ('quadrat') AND `pod_yield_kg_ha`>=0))`
- `CHECK(`shelling_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `shelling_fraction`>=0 AND `shelling_fraction`<=1))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_jerusalem_artichoke

菊芋植株与块茎

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|tuber_count|BIGINT|是|块茎数；单位=count；测量=quadrat|
|tuber_fresh_mass_kg|DOUBLE|是|块茎鲜重；单位=kg；测量=quadrat|
|tuber_dry_mass_kg|DOUBLE|是|块茎干重；单位=kg；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='jerusalem_artichoke')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`tuber_count` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_count`>=0))`
- `CHECK(`tuber_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_fresh_mass_kg`>=0))`
- `CHECK(`tuber_dry_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_dry_mass_kg`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat') AND `sampled_area_m2`>0))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_leafy_vegetable

小叶菜植株与商品叶

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|scientific_name|TEXT|是|实际物种学名；单位=文本；测量=point/plant/quadrat/field_season|
|marketable_organ|TEXT|是|商品器官；单位=文本；测量=quadrat|
|leaf_length|DOUBLE|是|叶片长度；单位=cm；测量=plant|
|leaf_fresh_mass|DOUBLE|是|叶鲜重；单位=g_plant；测量=plant|
|marketable_fresh_mass_kg|DOUBLE|是|商品部位鲜重；单位=kg；测量=quadrat|
|grade_code|TEXT|是|商品等级编码；单位=文本；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|canopy_air_co2_ppm|DOUBLE|是|冠层空气 CO₂ 浓度；单位=ppm；测量=point|
|substrate_water_content_observed|DOUBLE|是|基质体积含水率；单位=fraction；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='leafy_vegetable')`
- `CHECK(`scientific_name` IS NULL OR (unit_kind IN ('point','plant','quadrat','field_season')))`
- `CHECK(`marketable_organ` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`leaf_length` IS NULL OR (unit_kind IN ('plant') AND `leaf_length`>=0))`
- `CHECK(`leaf_fresh_mass` IS NULL OR (unit_kind IN ('plant') AND `leaf_fresh_mass`>=0))`
- `CHECK(`marketable_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fresh_mass_kg`>=0))`
- `CHECK(`grade_code` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`canopy_air_co2_ppm` IS NULL OR (unit_kind IN ('point') AND `canopy_air_co2_ppm`>=0))`
- `CHECK(`substrate_water_content_observed` IS NULL OR (unit_kind IN ('point') AND `substrate_water_content_observed`>=0 AND `substrate_water_content_observed`<=1))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_maize

玉米植株与穗粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|lai|DOUBLE|是|叶面积指数；单位=m2_m2；测量=field_season|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|ear_height_cm|DOUBLE|是|穗位高；单位=cm；测量=plant|
|ear_count|BIGINT|是|穗数；单位=count；测量=quadrat|
|threshed_grain_mass_kg|DOUBLE|是|脱粒籽粒重；单位=kg；测量=quadrat|
|grain_moisture_fraction|DOUBLE|是|籽粒含水质量分数；单位=fraction；测量=quadrat|
|moisture_basis|TEXT|是|含水率计量基准；单位=文本；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|production_use|TEXT|是|生产用途；单位=文本；测量=plant/quadrat|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|lai_point|DOUBLE|是|叶面积指数；单位=m2_m2；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='maize')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`lai` IS NULL OR (unit_kind IN ('field_season') AND `lai`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`ear_height_cm` IS NULL OR (unit_kind IN ('plant') AND `ear_height_cm`>=0))`
- `CHECK(`ear_count` IS NULL OR (unit_kind IN ('quadrat') AND `ear_count`>=0))`
- `CHECK(`threshed_grain_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `threshed_grain_mass_kg`>=0))`
- `CHECK(`grain_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `grain_moisture_fraction`>=0 AND `grain_moisture_fraction`<=1))`
- `CHECK(`moisture_basis` IS NULL OR (unit_kind IN ('quadrat') AND `moisture_basis` IN ('wet_mass')))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat') AND `sampled_area_m2`>0))`
- `CHECK(`production_use` IS NULL OR (unit_kind IN ('plant','quadrat') AND `production_use` IN ('grain','fresh_ear')))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`lai_point` IS NULL OR (unit_kind IN ('point') AND `lai_point`>=0 AND `lai_point`<=15))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_medicinal_herb

中草药植株与药用部位

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|scientific_name|TEXT|是|实际物种学名；单位=文本；测量=point/plant/quadrat/field_season|
|medicine_name|TEXT|是|药材名；单位=文本；测量=quadrat|
|medicinal_organ|TEXT|是|药用部位；单位=文本；测量=quadrat|
|standard_ref|TEXT|是|采用的药材标准编号；单位=文本；测量=quadrat|
|organ_fresh_mass_kg|DOUBLE|是|药用器官鲜重；单位=kg；测量=quadrat|
|organ_dry_mass_kg|DOUBLE|是|药用器官干重；单位=kg；测量=quadrat|
|processing_batch_ref|TEXT|是|药材处理批次编号；单位=文本；测量=quadrat|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='medicinal_herb')`
- `CHECK(`scientific_name` IS NULL OR (unit_kind IN ('point','plant','quadrat','field_season')))`
- `CHECK(`medicine_name` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`medicinal_organ` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`standard_ref` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`organ_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `organ_fresh_mass_kg`>=0))`
- `CHECK(`organ_dry_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `organ_dry_mass_kg`>=0))`
- `CHECK(`processing_batch_ref` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_melilotoides

扁蓿豆茎叶与地上干物质

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|scientific_name|TEXT|是|实际物种学名；单位=文本；测量=point/plant/quadrat/field_season|
|production_use|TEXT|是|生产用途；单位=文本；测量=plant/quadrat|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|cut_fresh_mass_kg|DOUBLE|是|刈割茎叶鲜重；单位=kg；测量=quadrat|
|cut_dry_mass_kg|DOUBLE|是|刈割茎叶干重；单位=kg；测量=quadrat|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='melilotoides')`
- `CHECK(`scientific_name` IS NULL OR (unit_kind IN ('point','plant','quadrat','field_season')))`
- `CHECK(`production_use` IS NULL OR (unit_kind IN ('plant','quadrat') AND `production_use` IN ('forage')))`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`cut_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `cut_fresh_mass_kg`>=0))`
- `CHECK(`cut_dry_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `cut_dry_mass_kg`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_mungbean

绿豆植株与荚粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|plant_height|DOUBLE|是|株高；单位=cm；测量=plant|
|mature_pods_per_plant|BIGINT|是|成熟荚数；单位=count；测量=plant|
|seeds_per_pod|BIGINT|是|每荚籽粒数；单位=count；测量=plant|
|hundred_seed_mass_g|DOUBLE|是|百粒重；单位=g；测量=quadrat|
|seed_moisture_fraction|DOUBLE|是|籽实含水质量分数；单位=fraction；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='mungbean')`
- `CHECK(`plant_height` IS NULL OR (unit_kind IN ('plant') AND `plant_height`>=0))`
- `CHECK(`mature_pods_per_plant` IS NULL OR (unit_kind IN ('plant') AND `mature_pods_per_plant`>=0))`
- `CHECK(`seeds_per_pod` IS NULL OR (unit_kind IN ('plant') AND `seeds_per_pod`>=0))`
- `CHECK(`hundred_seed_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `hundred_seed_mass_g`>=0))`
- `CHECK(`seed_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `seed_moisture_fraction`>=0 AND `seed_moisture_fraction`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_potato

马铃薯植株与块茎干物质

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|lai|DOUBLE|是|叶面积指数；单位=m2_m2；测量=field_season|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|tuber_count|BIGINT|是|块茎数；单位=count；测量=quadrat|
|tuber_fresh_mass_kg|DOUBLE|是|块茎鲜重；单位=kg；测量=quadrat|
|tuber_sample_ref|TEXT|是|块茎代表样编号；单位=文本；测量=quadrat|
|tuber_sample_fresh_mass_g|DOUBLE|是|块茎样品鲜重；单位=g；测量=quadrat|
|tuber_sample_dry_mass_g|DOUBLE|是|块茎样品烘干重；单位=g；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|tuber_dm_kg_ha|DOUBLE|是|块茎干物质；单位=kg_ha；测量=field_season；只读计算|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|lai_point|DOUBLE|是|叶面积指数；单位=m2_m2；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|tuber_dm_kg_ha_quadrat|DOUBLE|是|块茎干物质；单位=kg_ha；测量=quadrat；只读计算|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='potato')`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`lai` IS NULL OR (unit_kind IN ('field_season') AND `lai`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`tuber_count` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_count`>=0))`
- `CHECK(`tuber_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_fresh_mass_kg`>=0))`
- `CHECK(`tuber_sample_ref` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`tuber_sample_fresh_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_sample_fresh_mass_g`>0))`
- `CHECK(`tuber_sample_dry_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_sample_dry_mass_g`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat') AND `sampled_area_m2`>0))`
- `CHECK(`tuber_dm_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `tuber_dm_kg_ha`>=0))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`lai_point` IS NULL OR (unit_kind IN ('point') AND `lai_point`>=0 AND `lai_point`<=15))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`tuber_dm_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `tuber_dm_kg_ha_quadrat`>=0))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`
- `CHECK(`tuber_sample_dry_mass_g` IS NULL OR `tuber_sample_fresh_mass_g` IS NULL OR `tuber_sample_dry_mass_g`<=`tuber_sample_fresh_mass_g`)`

## manual_obs_rapeseed

油菜植株与角果籽粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|silique_count|BIGINT|是|角果数；单位=count；测量=plant|
|seeds_per_silique|BIGINT|是|每角粒数；单位=count；测量=plant|
|thousand_seed_mass_g|DOUBLE|是|千粒重；单位=g；测量=quadrat|
|seed_moisture_fraction|DOUBLE|是|籽实含水质量分数；单位=fraction；测量=quadrat|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='rapeseed')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`silique_count` IS NULL OR (unit_kind IN ('plant') AND `silique_count`>=0))`
- `CHECK(`seeds_per_silique` IS NULL OR (unit_kind IN ('plant') AND `seeds_per_silique`>=0))`
- `CHECK(`thousand_seed_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `thousand_seed_mass_g`>=0))`
- `CHECK(`seed_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `seed_moisture_fraction`>=0 AND `seed_moisture_fraction`<=1))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_rice

水稻植株与稻穗籽粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|plant_height|DOUBLE|是|株高；单位=cm；测量=plant|
|lai|DOUBLE|是|叶面积指数；单位=m2_m2；测量=field_season|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|fertile_panicle_count|BIGINT|是|有效穗数；单位=count；测量=quadrat|
|grains_per_panicle|BIGINT|是|每穗粒数；单位=count；测量=plant|
|filled_grain_fraction|DOUBLE|是|籽粒充实率；单位=fraction；测量=quadrat|
|grain_mass_kg|DOUBLE|是|籽粒重；单位=kg；测量=quadrat|
|lai_point|DOUBLE|是|叶面积指数；单位=m2_m2；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='rice')`
- `CHECK(`plant_height` IS NULL OR (unit_kind IN ('plant') AND `plant_height`>=0))`
- `CHECK(`lai` IS NULL OR (unit_kind IN ('field_season') AND `lai`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`fertile_panicle_count` IS NULL OR (unit_kind IN ('quadrat') AND `fertile_panicle_count`>=0))`
- `CHECK(`grains_per_panicle` IS NULL OR (unit_kind IN ('plant') AND `grains_per_panicle`>=0))`
- `CHECK(`filled_grain_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `filled_grain_fraction`>=0 AND `filled_grain_fraction`<=1))`
- `CHECK(`grain_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `grain_mass_kg`>=0))`
- `CHECK(`lai_point` IS NULL OR (unit_kind IN ('point') AND `lai_point`>=0 AND `lai_point`<=15))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_seed_onion

洋葱植株与鳞茎

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|production_use|TEXT|是|生产用途；单位=文本；测量=plant/quadrat|
|leaf_count|BIGINT|是|叶片数；单位=count；测量=plant|
|bulb_diameter_mm|DOUBLE|是|鳞茎横径；单位=mm；测量=plant|
|bulb_fresh_mass_kg|DOUBLE|是|鳞茎鲜重；单位=kg；测量=quadrat|
|maturity_criterion|TEXT|是|成熟观察判据；单位=文本；测量=plant|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='seed_onion')`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`production_use` IS NULL OR (unit_kind IN ('plant','quadrat') AND `production_use` IN ('bulb','seed')))`
- `CHECK(`leaf_count` IS NULL OR (unit_kind IN ('plant') AND `leaf_count`>=0))`
- `CHECK(`bulb_diameter_mm` IS NULL OR (unit_kind IN ('plant') AND `bulb_diameter_mm`>=0))`
- `CHECK(`bulb_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `bulb_fresh_mass_kg`>=0))`
- `CHECK(`maturity_criterion` IS NULL OR (unit_kind IN ('plant')))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_soybean

大豆植株与荚粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|plant_height|DOUBLE|是|株高；单位=cm；测量=plant|
|lai|DOUBLE|是|叶面积指数；单位=m2_m2；测量=field_season|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|production_use|TEXT|是|生产用途；单位=文本；测量=plant/quadrat|
|pods_per_plant|BIGINT|是|结荚数；单位=count；测量=plant|
|seeds_per_pod|BIGINT|是|每荚籽粒数；单位=count；测量=plant|
|hundred_seed_mass_g|DOUBLE|是|百粒重；单位=g；测量=quadrat|
|seed_moisture_fraction|DOUBLE|是|籽实含水质量分数；单位=fraction；测量=quadrat|
|lai_point|DOUBLE|是|叶面积指数；单位=m2_m2；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='soybean')`
- `CHECK(`plant_height` IS NULL OR (unit_kind IN ('plant') AND `plant_height`>=0))`
- `CHECK(`lai` IS NULL OR (unit_kind IN ('field_season') AND `lai`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`production_use` IS NULL OR (unit_kind IN ('plant','quadrat') AND `production_use` IN ('fresh_seed','dry_seed')))`
- `CHECK(`pods_per_plant` IS NULL OR (unit_kind IN ('plant') AND `pods_per_plant`>=0))`
- `CHECK(`seeds_per_pod` IS NULL OR (unit_kind IN ('plant') AND `seeds_per_pod`>=0))`
- `CHECK(`hundred_seed_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `hundred_seed_mass_g`>=0))`
- `CHECK(`seed_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `seed_moisture_fraction`>=0 AND `seed_moisture_fraction`<=1))`
- `CHECK(`lai_point` IS NULL OR (unit_kind IN ('point') AND `lai_point`>=0 AND `lai_point`<=15))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_sugarbeet

甜菜植株与储藏根

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|lai|DOUBLE|是|叶面积指数；单位=m2_m2；测量=field_season|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|storage_root_fresh_mass_kg|DOUBLE|是|块根鲜重；单位=kg；测量=quadrat|
|root_sample_ref|TEXT|是|贮藏根代表样编号；单位=文本；测量=quadrat|
|root_sample_fresh_mass_g|DOUBLE|是|块根样品鲜重；单位=g；测量=quadrat|
|root_sample_dry_mass_g|DOUBLE|是|块根样品烘干重；单位=g；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|soluble_solids_brix|DOUBLE|是|可溶性固形物含量；单位=brix；测量=quadrat|
|soluble_solids_method_ref|TEXT|是|可溶性固形物测定方法；单位=文本；测量=quadrat|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|lai_point|DOUBLE|是|叶面积指数；单位=m2_m2；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|
|storage_root_dry_mass_kg|DOUBLE|是|块根干重；单位=kg；测量=quadrat|
|root_sample_dry_matter_fraction|DOUBLE|是|块根干物质质量分数；单位=fraction；测量=quadrat；只读计算|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='sugarbeet')`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`lai` IS NULL OR (unit_kind IN ('field_season') AND `lai`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`storage_root_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `storage_root_fresh_mass_kg`>=0))`
- `CHECK(`root_sample_ref` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_sample_fresh_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `root_sample_fresh_mass_g`>0))`
- `CHECK(`root_sample_dry_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `root_sample_dry_mass_g`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat') AND `sampled_area_m2`>0))`
- `CHECK(`soluble_solids_brix` IS NULL OR (unit_kind IN ('quadrat') AND `soluble_solids_brix`>=0 AND `soluble_solids_brix`<=100))`
- `CHECK(`soluble_solids_method_ref` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`lai_point` IS NULL OR (unit_kind IN ('point') AND `lai_point`>=0 AND `lai_point`<=15))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`
- `CHECK(`storage_root_dry_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `storage_root_dry_mass_kg`>=0))`
- `CHECK(`root_sample_dry_matter_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `root_sample_dry_matter_fraction`>=0 AND `root_sample_dry_matter_fraction`<=1))`
- `CHECK(`root_sample_dry_mass_g` IS NULL OR `root_sample_fresh_mass_g` IS NULL OR `root_sample_dry_mass_g`<=`root_sample_fresh_mass_g`)`
- `CHECK(`storage_root_dry_mass_kg` IS NULL OR `storage_root_fresh_mass_kg` IS NULL OR `storage_root_dry_mass_kg`<=`storage_root_fresh_mass_kg`)`

## manual_obs_sunflower

向日葵植株与花盘籽实

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|head_diameter_cm|DOUBLE|是|花盘直径；单位=cm；测量=plant|
|filled_achene_fraction|DOUBLE|是|瘦果充实率；单位=fraction；测量=quadrat|
|threshed_achene_mass_kg|DOUBLE|是|脱盘瘦果重；单位=kg；测量=quadrat|
|achene_moisture_fraction|DOUBLE|是|瘦果含水质量分数；单位=fraction；测量=quadrat|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='sunflower')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`head_diameter_cm` IS NULL OR (unit_kind IN ('plant') AND `head_diameter_cm`>=0))`
- `CHECK(`filled_achene_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `filled_achene_fraction`>=0 AND `filled_achene_fraction`<=1))`
- `CHECK(`threshed_achene_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `threshed_achene_mass_kg`>=0))`
- `CHECK(`achene_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `achene_moisture_fraction`>=0 AND `achene_moisture_fraction`<=1))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_sweetpotato

甘薯藤蔓与块根

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|main_vine_length_cm|DOUBLE|是|主蔓长度；单位=cm；测量=plant|
|marketable_storage_root_count|BIGINT|是|商品块根数；单位=count；测量=quadrat|
|other_storage_root_count|BIGINT|是|非商品块根数；单位=count；测量=quadrat|
|marketable_storage_root_fresh_mass_kg|DOUBLE|是|商品块根鲜重；单位=kg；测量=quadrat|
|other_storage_root_fresh_mass_kg|DOUBLE|是|非商品块根鲜重；单位=kg；测量=quadrat|
|storage_root_dry_matter_fraction|DOUBLE|是|块根干物质质量分数；单位=fraction；测量=quadrat|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='sweetpotato')`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`main_vine_length_cm` IS NULL OR (unit_kind IN ('plant') AND `main_vine_length_cm`>=0))`
- `CHECK(`marketable_storage_root_count` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_storage_root_count`>=0))`
- `CHECK(`other_storage_root_count` IS NULL OR (unit_kind IN ('quadrat') AND `other_storage_root_count`>=0))`
- `CHECK(`marketable_storage_root_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_storage_root_fresh_mass_kg`>=0))`
- `CHECK(`other_storage_root_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `other_storage_root_fresh_mass_kg`>=0))`
- `CHECK(`storage_root_dry_matter_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `storage_root_dry_matter_fraction`>=0 AND `storage_root_dry_matter_fraction`<=1))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_tobacco

烟草植株与商品叶

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|leaf_position|BIGINT|是|叶位序号；单位=count；测量=plant|
|leaf_length|DOUBLE|是|叶片长度；单位=cm；测量=plant|
|leaf_width|DOUBLE|是|叶片宽度；单位=cm；测量=plant|
|leaf_fresh_mass|DOUBLE|是|叶鲜重；单位=g_plant；测量=plant|
|cured_leaf_mass_kg|DOUBLE|是|烤后叶重；单位=kg；测量=quadrat|
|grade_code|TEXT|是|商品等级编码；单位=文本；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='tobacco')`
- `CHECK(`leaf_position` IS NULL OR (unit_kind IN ('plant') AND `leaf_position`>=0))`
- `CHECK(`leaf_length` IS NULL OR (unit_kind IN ('plant') AND `leaf_length`>=0))`
- `CHECK(`leaf_width` IS NULL OR (unit_kind IN ('plant') AND `leaf_width`>=0))`
- `CHECK(`leaf_fresh_mass` IS NULL OR (unit_kind IN ('plant') AND `leaf_fresh_mass`>=0))`
- `CHECK(`cured_leaf_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `cured_leaf_mass_kg`>=0))`
- `CHECK(`grade_code` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_tomato

番茄植株与果穗果实

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|fruit_truss_count|BIGINT|是|果穗数；单位=count；测量=plant|
|fruit_set_count|BIGINT|是|坐果数；单位=count；测量=plant|
|marketable_fruit_count|BIGINT|是|商品果数；单位=count；测量=quadrat|
|marketable_fruit_fresh_mass_kg|DOUBLE|是|商品果鲜重；单位=kg；测量=quadrat|
|marketable_fruit_yield|DOUBLE|是|商品果产量；单位=kg_m2；测量=quadrat|
|stem_diameter|DOUBLE|是|茎粗；单位=mm；测量=plant|
|stem_leaf_fresh_mass|DOUBLE|是|茎叶总鲜重；单位=g_plant；测量=plant|
|grade_code|TEXT|是|商品等级编码；单位=文本；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|canopy_air_co2_ppm|DOUBLE|是|冠层空气 CO₂ 浓度；单位=ppm；测量=point|
|substrate_water_content_observed|DOUBLE|是|基质体积含水率；单位=fraction；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|
|plant_leaf_area|DOUBLE|是|总叶面积；单位=cm2_plant；测量=plant|
|stem_fresh_mass|DOUBLE|是|茎鲜重；单位=g_plant；测量=plant|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='tomato')`
- `CHECK(`fruit_truss_count` IS NULL OR (unit_kind IN ('plant') AND `fruit_truss_count`>=0))`
- `CHECK(`fruit_set_count` IS NULL OR (unit_kind IN ('plant') AND `fruit_set_count`>=0))`
- `CHECK(`marketable_fruit_count` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fruit_count`>=0))`
- `CHECK(`marketable_fruit_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fruit_fresh_mass_kg`>=0))`
- `CHECK(`marketable_fruit_yield` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fruit_yield`>=0))`
- `CHECK(`stem_diameter` IS NULL OR (unit_kind IN ('plant') AND `stem_diameter`>=0))`
- `CHECK(`stem_leaf_fresh_mass` IS NULL OR (unit_kind IN ('plant') AND `stem_leaf_fresh_mass`>=0))`
- `CHECK(`grade_code` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`canopy_air_co2_ppm` IS NULL OR (unit_kind IN ('point') AND `canopy_air_co2_ppm`>=0))`
- `CHECK(`substrate_water_content_observed` IS NULL OR (unit_kind IN ('point') AND `substrate_water_content_observed`>=0 AND `substrate_water_content_observed`<=1))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`
- `CHECK(`plant_leaf_area` IS NULL OR (unit_kind IN ('plant') AND `plant_leaf_area`>=0))`
- `CHECK(`stem_fresh_mass` IS NULL OR (unit_kind IN ('plant') AND `stem_fresh_mass`>=0))`

## manual_obs_watermelon

西瓜藤蔓与果实

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|canopy_cover|DOUBLE|是|冠层覆盖度；单位=fraction；测量=field_season|
|fruit_count_per_plant|BIGINT|是|果实数；单位=count；测量=plant|
|ripe_fruit_fresh_mass_kg|DOUBLE|是|成熟果实鲜重；单位=kg；测量=quadrat|
|marketable_fruit_yield|DOUBLE|是|商品果产量；单位=kg_m2；测量=quadrat|
|grade_code|TEXT|是|商品等级编码；单位=文本；测量=quadrat|
|canopy_cover_point|DOUBLE|是|冠层覆盖度；单位=fraction；测量=point|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|canopy_air_co2_ppm|DOUBLE|是|冠层空气 CO₂ 浓度；单位=ppm；测量=point|
|substrate_water_content_observed|DOUBLE|是|基质体积含水率；单位=fraction；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='watermelon')`
- `CHECK(`canopy_cover` IS NULL OR (unit_kind IN ('field_season') AND `canopy_cover`>=0 AND `canopy_cover`<=1))`
- `CHECK(`fruit_count_per_plant` IS NULL OR (unit_kind IN ('plant') AND `fruit_count_per_plant`>=0))`
- `CHECK(`ripe_fruit_fresh_mass_kg` IS NULL OR (unit_kind IN ('quadrat') AND `ripe_fruit_fresh_mass_kg`>=0))`
- `CHECK(`marketable_fruit_yield` IS NULL OR (unit_kind IN ('quadrat') AND `marketable_fruit_yield`>=0))`
- `CHECK(`grade_code` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`canopy_cover_point` IS NULL OR (unit_kind IN ('point') AND `canopy_cover_point`>=0 AND `canopy_cover_point`<=1))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`canopy_air_co2_ppm` IS NULL OR (unit_kind IN ('point') AND `canopy_air_co2_ppm`>=0))`
- `CHECK(`substrate_water_content_observed` IS NULL OR (unit_kind IN ('point') AND `substrate_water_content_observed`>=0 AND `substrate_water_content_observed`<=1))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## manual_obs_wheat

小麦植株与穗粒

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|task_id|CHAR(36)|否|平台任务|
|record_key|CHAR(64)|否|对应 mc_observation.record_key|
|crop_code|VARCHAR(96)|否|固定作物，必须与任务及记录相同|
|unit_kind|VARCHAR(16)|否|精确测量对象，来自任务|
|height_cm|DOUBLE|是|株高；单位=cm；测量=point|
|lai|DOUBLE|是|叶面积指数；单位=m2_m2；测量=field_season|
|agb_kg_ha|DOUBLE|是|地上生物量；单位=kg_ha；测量=field_season|
|fertile_spikes_per_m2|DOUBLE|是|有效穗密度；单位=count_m2；测量=quadrat|
|grains_per_spike|BIGINT|是|每穗粒数；单位=count；测量=plant|
|thousand_grain_mass_g|DOUBLE|是|千粒重；单位=g；测量=quadrat|
|grain_moisture_fraction|DOUBLE|是|籽粒含水质量分数；单位=fraction；测量=quadrat|
|lai_point|DOUBLE|是|叶面积指数；单位=m2_m2；测量=point|
|agb_kg_ha_quadrat|DOUBLE|是|地上生物量；单位=kg_ha；测量=quadrat|
|sampled_area_m2|DOUBLE|是|有效采样面积；单位=m2；测量=quadrat|
|root_zone_temperature_10cm|DOUBLE|是|根区温度（10 cm）；单位=celsius；测量=point|
|canopy_ppfd_observed|DOUBLE|是|冠层光合光子通量密度（PPFD）；单位=umol_m2_s；测量=point|
|irrigation_depth_daily|DOUBLE|是|日灌溉深度；单位=mm；测量=field_season|
|soil_nitrate_n_0_20cm|DOUBLE|是|0–20 cm 土样硝态氮；单位=mg_kg；测量=point|
|soil_olsen_p_0_20cm|DOUBLE|是|0–20 cm 土样 Olsen 有效磷；单位=mg_kg；测量=point|
|soil_exchangeable_k_0_20cm|DOUBLE|是|0–20 cm 土样交换性钾；单位=mg_kg；测量=point|

约束：

- `PRIMARY KEY(provider_name,company_id,task_id,record_key)`
- `FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)`
- `CHECK(crop_code='wheat')`
- `CHECK(`height_cm` IS NULL OR (unit_kind IN ('point') AND `height_cm`>=0))`
- `CHECK(`lai` IS NULL OR (unit_kind IN ('field_season') AND `lai`>=0))`
- `CHECK(`agb_kg_ha` IS NULL OR (unit_kind IN ('field_season') AND `agb_kg_ha`>=0))`
- `CHECK(`fertile_spikes_per_m2` IS NULL OR (unit_kind IN ('quadrat') AND `fertile_spikes_per_m2`>=0))`
- `CHECK(`grains_per_spike` IS NULL OR (unit_kind IN ('plant') AND `grains_per_spike`>=0))`
- `CHECK(`thousand_grain_mass_g` IS NULL OR (unit_kind IN ('quadrat') AND `thousand_grain_mass_g`>=0))`
- `CHECK(`grain_moisture_fraction` IS NULL OR (unit_kind IN ('quadrat') AND `grain_moisture_fraction`>=0 AND `grain_moisture_fraction`<=1))`
- `CHECK(`lai_point` IS NULL OR (unit_kind IN ('point') AND `lai_point`>=0 AND `lai_point`<=15))`
- `CHECK(`agb_kg_ha_quadrat` IS NULL OR (unit_kind IN ('quadrat') AND `agb_kg_ha_quadrat`>=0))`
- `CHECK(`sampled_area_m2` IS NULL OR (unit_kind IN ('quadrat')))`
- `CHECK(`root_zone_temperature_10cm` IS NULL OR (unit_kind IN ('point') AND `root_zone_temperature_10cm`>=-40 AND `root_zone_temperature_10cm`<=90))`
- `CHECK(`canopy_ppfd_observed` IS NULL OR (unit_kind IN ('point') AND `canopy_ppfd_observed`>=0))`
- `CHECK(`irrigation_depth_daily` IS NULL OR (unit_kind IN ('field_season') AND `irrigation_depth_daily`>=0))`
- `CHECK(`soil_nitrate_n_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_nitrate_n_0_20cm`>=0))`
- `CHECK(`soil_olsen_p_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_olsen_p_0_20cm`>=0))`
- `CHECK(`soil_exchangeable_k_0_20cm` IS NULL OR (unit_kind IN ('point') AND `soil_exchangeable_k_0_20cm`>=0))`

## 动态检查及数据库边界

- 先核对可信企业、任务/实例及地块/作物/种植季/品种/单元；再按任务 entry_form 核对实际录入字段、类型、单位、范围和配对依据。
- 任一记录不合法，整批拒绝；HTTP200 completed 后才能写 receipt/observation/作物表。HTTP409 不覆盖旧记录。
- 当前 indicator_results_v1 直接提交已测定或核算的最终指标，平台校验任务合同；legacy_raw_v1 仅按历史原始字段及只读计算规则执行。宽表只镜像平台已验收值，不根据历史 read_only 推测当前录入字段。
- 新冻结全天规则 entry_protocol=date_results_v1 只接受 observed_on 和显式最终值协议；无标记历史规则保留 observed_at/原证据及摘要。MySQL 日期列互斥只约束日期形态，不能替代平台任务协议校验。
- MySQL CHECK 不跨表检查任务 JSON；业务服务必须执行上述流程。外键只保证企业及记录归属，不能替代字段必填/授权/质量规则。
- 表单缓存同时保留准确历史字段；当前是否可采用以 API selectable_keys 和 planning_status 为准。种子 SQL 不批准待审核关系。
- company/用户/地块/采样区域/品种表复用业务系统；其真实主键未知，本交付不伪造外键。

MySQL 行为依据：[CHECK](https://dev.mysql.com/doc/refman/8.4/en/create-table-check-constraints.html)、[JSON](https://dev.mysql.com/doc/refman/8.4/en/json.html)。
