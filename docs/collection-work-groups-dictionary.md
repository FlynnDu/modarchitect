# 采集作业归档字段词典

版本：`2026-12-02.2`。本词典从同一版本化归档合同生成，29人工活动表与3自动来源表；实际DDL以项目Alembic元数据为准，不另维护一套可漂移的建表实现。

具体表结构见[结构审阅SQL快照](collection-work-groups-schema.sql)。该文件由同一archive_tables()元数据生成，不能代替正式Alembic 0033及0034的RLS、原始证据核验触发器、不可变保护和最小授权。

每个表须保存 company_id、entity_id、entity_info_id、site_id、crop_variety_no 原始业务来源，并保留企业范围、准确任务/回执/表单/来源及实际日期。site_id是完整业务关联ID，不是point_ref；整地块不伪造采样点。五列非空不能代替授权核验。

数值列可空，因任务只采选定子集；必填、精确范围、样本配对及跨字段校验由冻结任务的原合同负责。共表列schema是精确合同的宽松并集，不能把某作物的上限强加给另一作物；未定义上限不补一个通用上限。

## 公共身份列（从实际SQLAlchemy元数据导出）

| 列名 | PostgreSQL类型 | 允许NULL | 外键 | 含义 |
| --- | --- | --- | --- | --- |
| archive_id | UUID | 否 | [] | 不可变结构化归档身份 |
| study_id | UUID | 否 | ["research_studies.study_id"] | 准确研究实例 |
| provider_name | TEXT | 否 | [] | 企业来源，不能省略后仅按company_id配对 |
| company_id | BIGINT | 否 | [] | 原始企业编号 |
| entity_id | BIGINT | 否 | [] | 原始业务entity编号，不推测主档语义 |
| entity_info_id | BIGINT | 否 | [] | 原始业务entity_info编号 |
| site_id | BIGINT | 否 | [] | 原始业务site编号，不等同point_ref |
| crop_variety_no | TEXT | 否 | [] | 准确MLGrowth品种编号 |
| evidence_kind | TEXT | 否 | [] | 真实或工程模拟等来源性质，保留原标签 |
| source_kind | VARCHAR(16) | 否 | [] | 人工或第三方准确来源类别 |
| profile_code | TEXT | 否 | [] | 已登记活动身份 |
| archive_contract_sha256 | VARCHAR(64) | 否 | [] | 准确版本归档合同摘要，防止同名活动重新解释已存值 |
| item_code | TEXT | 否 | [] | 准确采集项目录代码 |
| item_version | TEXT | 否 | [] | 准确采集项版本 |
| form_code | TEXT | 否 | [] | 原科学表单代码 |
| form_version | TEXT | 否 | [] | 准确科学表单版本 |
| task_id | UUID | 是 | ["research_collection_tasks.task_id"] | 人工冻结任务 |
| submission_id | UUID | 是 | ["research_collection_submissions.submission_id"] | 原人工成功回执 |
| acquisition_id | UUID | 是 | ["input_acquisitions.acquisition_id"] | 第三方准确取数身份 |
| snapshot_id | UUID | 是 | ["input_source_snapshots.snapshot_id"] | 第三方不可变来源快照 |
| record_index | INTEGER | 否 | [] | 原回执或快照内准确行序号 |
| record_ref | TEXT | 否 | [] | 原记录引用，不能用来替代业务五列 |
| field_ref | TEXT | 否 | [] | 准确地块引用 |
| season_ref | TEXT | 否 | [] | 准确种植季引用 |
| crop_code | TEXT | 否 | [] | 实际作物代码 |
| point_ref | TEXT | 是 | [] | 授权采样单元引用，整地块为NULL |
| sample_ref | TEXT | 是 | [] | 真实独立样株或样方引用 |
| unit_kind | VARCHAR(16) | 否 | [] | 准确科学尺度 |
| collector_ref | TEXT | 是 | [] | 最终提交责任人，自动来源不伪造人员 |
| planned_date | DATE | 是 | [] | 人工任务计划日期 |
| observed_on | DATE | 是 | [] | 真实采样日期，不等同结果录入日期 |
| recorded_at | TIMESTAMP WITH TIME ZONE | 否 | [] | 平台记录接收时间 |
| record_context | JSONB | 否 | [] | 原记录上下文，用于回读一致性而非唯一数值存储 |
| reference_windows | JSONB | 否 | [] | 第三方资料准确有效时间窗；静态资料不伪造每日独立观测 |


## 来源快照归档标记（原表的可空增量列）

| 表 | 列 | PostgreSQL类型 | 允许NULL | 含义 |
| --- | --- | --- | --- | --- |
| input_source_snapshots | archive_contract_sha256 | VARCHAR(64) | 是 | NULL为原历史路径；新非空标记固定准确归档合同，读取时必须有完整类型行并核对数值与原摘要，不能缺行回退JSON |


该列独立于snapshot_json和原snapshot_sha256；迁移不修改旧JSON或重算旧摘要，不依据当前业务身份猜测历史应有类型行。


## 物理结果列与实际约束


### research_obs_aboveground_dry_biomass · 样方地上干物质测定

过程：`destructive_sample_and_drying`；取样影响：`destructive`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| agb_kg_ha_quadrat | NUMERIC | 地上生物量 | kg_ha | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | agb_kg_ha_quadrat > '-Infinity'::numeric AND agb_kg_ha_quadrat < 'Infinity'::numeric AND agb_kg_ha_quadrat >= 0 |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_bulb_fresh · 样方鳞茎采收称鲜

过程：`harvest_and_fresh_weighing`；取样影响：`destructive`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| bulb_fresh_mass_kg | NUMERIC | 鳞茎鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | bulb_fresh_mass_kg > '-Infinity'::numeric AND bulb_fresh_mass_kg < 'Infinity'::numeric AND bulb_fresh_mass_kg >= 0 |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_canopy_environment · 冠层环境观测

过程：`in_situ_instrument`；取样影响：`non_destructive`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| canopy_air_co2_ppm | NUMERIC | 冠层空气 CO₂ 浓度 | ppm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| canopy_ppfd_observed | NUMERIC | 冠层光合光子通量密度（PPFD） | umol_m2_s | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | canopy_air_co2_ppm > '-Infinity'::numeric AND canopy_air_co2_ppm < 'Infinity'::numeric AND canopy_air_co2_ppm >= 0 |
| CheckConstraint | canopy_ppfd_observed > '-Infinity'::numeric AND canopy_ppfd_observed < 'Infinity'::numeric AND canopy_ppfd_observed >= 0 |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_canopy_survey · 冠层生长观测

过程：`instrument_or_direct_measurement`；取样影响：`method_dependent`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| canopy_cover_point | NUMERIC | 冠层覆盖度 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| height_cm | NUMERIC | 株高 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| lai_point | NUMERIC | 叶面积指数 | m2_m2 | {"type":"number","minimum":0,"maximum":15} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | canopy_cover_point > '-Infinity'::numeric AND canopy_cover_point < 'Infinity'::numeric AND canopy_cover_point >= 0 AND canopy_cover_point <= 1 |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | height_cm > '-Infinity'::numeric AND height_cm < 'Infinity'::numeric AND height_cm >= 0 |
| CheckConstraint | lai_point > '-Infinity'::numeric AND lai_point < 'Infinity'::numeric AND lai_point >= 0 AND lai_point <= 15 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_cotton_ginning · 轧花后皮棉称重

过程：`ginning`；取样影响：`harvest_processing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| lint_mass_kg | NUMERIC | 皮棉重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | lint_mass_kg > '-Infinity'::numeric AND lint_mass_kg < 'Infinity'::numeric AND lint_mass_kg >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_cotton_harvest · 籽棉采收称重

过程：`seed_cotton_harvest`；取样影响：`harvest`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| seed_cotton_mass_kg | NUMERIC | 籽棉重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | seed_cotton_mass_kg > '-Infinity'::numeric AND seed_cotton_mass_kg < 'Infinity'::numeric AND seed_cotton_mass_kg >= 0 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_forage_sample_chain · 同次刈割样本鲜干重与干物质结果

过程：`same_sample_final_result_chain`；取样影响：`retain_exact_harvest_sample_and_subsample_pairing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| cut_dry_mass_kg | NUMERIC | 刈割茎叶干重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| cut_fresh_mass_kg | NUMERIC | 刈割茎叶鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| dry_matter_fraction | NUMERIC | 茎叶干物质质量分数 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| dry_matter_yield_kg_ha | NUMERIC | 干物质产量 | kg_ha | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| stubble_height_cm | NUMERIC | 留茬高度 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | cut_dry_mass_kg > '-Infinity'::numeric AND cut_dry_mass_kg < 'Infinity'::numeric AND cut_dry_mass_kg >= 0 |
| CheckConstraint | cut_fresh_mass_kg > '-Infinity'::numeric AND cut_fresh_mass_kg < 'Infinity'::numeric AND cut_fresh_mass_kg >= 0 |
| CheckConstraint | dry_matter_fraction > '-Infinity'::numeric AND dry_matter_fraction < 'Infinity'::numeric AND dry_matter_fraction >= 0 AND dry_matter_fraction <= 1 |
| CheckConstraint | dry_matter_yield_kg_ha > '-Infinity'::numeric AND dry_matter_yield_kg_ha < 'Infinity'::numeric AND dry_matter_yield_kg_ha >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | stubble_height_cm > '-Infinity'::numeric AND stubble_height_cm < 'Infinity'::numeric AND stubble_height_cm >= 0 |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_fresh_pod_harvest · 商品鲜荚采收称重

过程：`marketable_pod_harvest`；取样影响：`harvest`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| marketable_pod_count | NUMERIC | 商品鲜荚数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| marketable_pod_fresh_mass_kg | NUMERIC | 商品鲜荚重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | marketable_pod_count > '-Infinity'::numeric AND marketable_pod_count < 'Infinity'::numeric AND marketable_pod_count = trunc(marketable_pod_count) AND marketable_pod_count >= 0 |
| CheckConstraint | marketable_pod_fresh_mass_kg > '-Infinity'::numeric AND marketable_pod_fresh_mass_kg < 'Infinity'::numeric AND marketable_pod_fresh_mass_kg >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_fresh_seed_harvest · 鲜籽粒剥荚称重

过程：`fresh_seed_harvest_processing`；取样影响：`harvest`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| seed_fresh_mass_kg | NUMERIC | 籽粒鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | seed_fresh_mass_kg > '-Infinity'::numeric AND seed_fresh_mass_kg < 'Infinity'::numeric AND seed_fresh_mass_kg >= 0 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_fruit_harvest · 样方果实批次采收称重

过程：`fruit_harvest`；取样影响：`harvest`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| marketable_fruit_count | NUMERIC | 商品果数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| marketable_fruit_fresh_mass_kg | NUMERIC | 商品果鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| ripe_fruit_fresh_mass_kg | NUMERIC | 成熟果实鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | marketable_fruit_count > '-Infinity'::numeric AND marketable_fruit_count < 'Infinity'::numeric AND marketable_fruit_count = trunc(marketable_fruit_count) AND marketable_fruit_count >= 0 |
| CheckConstraint | marketable_fruit_fresh_mass_kg > '-Infinity'::numeric AND marketable_fruit_fresh_mass_kg < 'Infinity'::numeric AND marketable_fruit_fresh_mass_kg >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | ripe_fruit_fresh_mass_kg > '-Infinity'::numeric AND ripe_fruit_fresh_mass_kg < 'Infinity'::numeric AND ripe_fruit_fresh_mass_kg >= 0 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_fruit_period_yield · 明确统计期商品果产量登记

过程：`period_yield_result`；取样影响：`period_aggregation`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| marketable_fruit_yield | NUMERIC | 商品果产量 | kg_m2 | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | marketable_fruit_yield > '-Infinity'::numeric AND marketable_fruit_yield < 'Infinity'::numeric AND marketable_fruit_yield >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_grain_sample_testing · 籽粒收获与样品检测

过程：`sample_grain_classification`；取样影响：`method_dependent`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| achene_moisture_fraction | NUMERIC | 瘦果含水质量分数 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| filled_achene_fraction | NUMERIC | 瘦果充实率 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| filled_grain_fraction | NUMERIC | 籽粒充实率 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| grain_mass_kg | NUMERIC | 籽粒重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| grain_moisture_fraction | NUMERIC | 籽粒含水质量分数 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| hundred_seed_mass_g | NUMERIC | 百粒重 | g | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| seed_dry_mass_kg | NUMERIC | 籽粒干重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| seed_moisture_fraction | NUMERIC | 籽实含水质量分数 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| thousand_grain_mass_g | NUMERIC | 千粒重 | g | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| thousand_seed_mass_g | NUMERIC | 千粒重 | g | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| threshed_achene_mass_kg | NUMERIC | 脱盘瘦果重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| threshed_grain_mass_kg | NUMERIC | 脱粒籽粒重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| threshed_seed_mass_kg | NUMERIC | 脱壳或脱粒种子重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | achene_moisture_fraction > '-Infinity'::numeric AND achene_moisture_fraction < 'Infinity'::numeric AND achene_moisture_fraction >= 0 AND achene_moisture_fraction <= 1 |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | filled_achene_fraction > '-Infinity'::numeric AND filled_achene_fraction < 'Infinity'::numeric AND filled_achene_fraction >= 0 AND filled_achene_fraction <= 1 |
| CheckConstraint | filled_grain_fraction > '-Infinity'::numeric AND filled_grain_fraction < 'Infinity'::numeric AND filled_grain_fraction >= 0 AND filled_grain_fraction <= 1 |
| CheckConstraint | grain_mass_kg > '-Infinity'::numeric AND grain_mass_kg < 'Infinity'::numeric AND grain_mass_kg >= 0 |
| CheckConstraint | grain_moisture_fraction > '-Infinity'::numeric AND grain_moisture_fraction < 'Infinity'::numeric AND grain_moisture_fraction >= 0 AND grain_moisture_fraction <= 1 |
| CheckConstraint | hundred_seed_mass_g > '-Infinity'::numeric AND hundred_seed_mass_g < 'Infinity'::numeric AND hundred_seed_mass_g >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | seed_dry_mass_kg > '-Infinity'::numeric AND seed_dry_mass_kg < 'Infinity'::numeric AND seed_dry_mass_kg >= 0 |
| CheckConstraint | seed_moisture_fraction > '-Infinity'::numeric AND seed_moisture_fraction < 'Infinity'::numeric AND seed_moisture_fraction >= 0 AND seed_moisture_fraction <= 1 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | thousand_grain_mass_g > '-Infinity'::numeric AND thousand_grain_mass_g < 'Infinity'::numeric AND thousand_grain_mass_g >= 0 |
| CheckConstraint | thousand_seed_mass_g > '-Infinity'::numeric AND thousand_seed_mass_g < 'Infinity'::numeric AND thousand_seed_mass_g >= 0 |
| CheckConstraint | threshed_achene_mass_kg > '-Infinity'::numeric AND threshed_achene_mass_kg < 'Infinity'::numeric AND threshed_achene_mass_kg >= 0 |
| CheckConstraint | threshed_grain_mass_kg > '-Infinity'::numeric AND threshed_grain_mass_kg < 'Infinity'::numeric AND threshed_grain_mass_kg >= 0 |
| CheckConstraint | threshed_seed_mass_kg > '-Infinity'::numeric AND threshed_seed_mass_kg < 'Infinity'::numeric AND threshed_seed_mass_kg >= 0 |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_groundnut_harvest · 花生荚果采收与样品检测

过程：`same_sample_final_result_chain`；取样影响：`retain_exact_harvest_sample_and_subsample_pairing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| dry_pod_mass_kg | NUMERIC | 荚果干重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| mature_pod_count | NUMERIC | 成熟荚果数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| pod_yield_kg_ha | NUMERIC | 荚果产量 | kg_ha | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| shelled_kernel_mass_kg | NUMERIC | 籽仁重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| shelling_fraction | NUMERIC | 出仁率 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | dry_pod_mass_kg > '-Infinity'::numeric AND dry_pod_mass_kg < 'Infinity'::numeric AND dry_pod_mass_kg >= 0 |
| CheckConstraint | mature_pod_count > '-Infinity'::numeric AND mature_pod_count < 'Infinity'::numeric AND mature_pod_count = trunc(mature_pod_count) AND mature_pod_count >= 0 |
| CheckConstraint | pod_yield_kg_ha > '-Infinity'::numeric AND pod_yield_kg_ha < 'Infinity'::numeric AND pod_yield_kg_ha >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | shelled_kernel_mass_kg > '-Infinity'::numeric AND shelled_kernel_mass_kg < 'Infinity'::numeric AND shelled_kernel_mass_kg >= 0 |
| CheckConstraint | shelling_fraction > '-Infinity'::numeric AND shelling_fraction < 'Infinity'::numeric AND shelling_fraction >= 0 AND shelling_fraction <= 1 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_irrigation_daily · 整地块日灌溉记录

过程：`daily_operation_record`；取样影响：`not_a_sample_removal`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| irrigation_depth_daily | NUMERIC | 日灌溉深度 | mm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | irrigation_depth_daily > '-Infinity'::numeric AND irrigation_depth_daily < 'Infinity'::numeric AND irrigation_depth_daily >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_leafy_harvest · 样方商品叶菜采收称鲜

过程：`marketable_organ_harvest`；取样影响：`harvest`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| marketable_fresh_mass_kg | NUMERIC | 商品部位鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | marketable_fresh_mass_kg > '-Infinity'::numeric AND marketable_fresh_mass_kg < 'Infinity'::numeric AND marketable_fresh_mass_kg >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_medicinal_harvest · 药用器官采收测定

过程：`same_sample_final_result_chain`；取样影响：`retain_exact_harvest_sample_and_subsample_pairing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| organ_dry_mass_kg | NUMERIC | 药用器官干重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| organ_fresh_mass_kg | NUMERIC | 药用器官鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | organ_dry_mass_kg > '-Infinity'::numeric AND organ_dry_mass_kg < 'Infinity'::numeric AND organ_dry_mass_kg >= 0 |
| CheckConstraint | organ_fresh_mass_kg > '-Infinity'::numeric AND organ_fresh_mass_kg < 'Infinity'::numeric AND organ_fresh_mass_kg >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_plant_fresh_biomass · 单株茎叶鲜重测定

过程：`destructive_fresh_weighing`；取样影响：`destructive`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| leaf_fresh_mass | NUMERIC | 叶鲜重 | g_plant | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| stem_fresh_mass | NUMERIC | 茎鲜重 | g_plant | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| stem_leaf_fresh_mass | NUMERIC | 茎叶总鲜重 | g_plant | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | leaf_fresh_mass > '-Infinity'::numeric AND leaf_fresh_mass < 'Infinity'::numeric AND leaf_fresh_mass >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | stem_fresh_mass > '-Infinity'::numeric AND stem_fresh_mass < 'Infinity'::numeric AND stem_fresh_mass >= 0 |
| CheckConstraint | stem_leaf_fresh_mass > '-Infinity'::numeric AND stem_leaf_fresh_mass < 'Infinity'::numeric AND stem_leaf_fresh_mass >= 0 |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_plant_growth_survey · 植株生长调查

过程：`plant_observation`；取样影响：`method_dependent`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| boll_count | NUMERIC | 棉铃数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| bulb_diameter_mm | NUMERIC | 鳞茎横径 | mm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| ear_height_cm | NUMERIC | 穗位高 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| fruit_count_per_plant | NUMERIC | 果实数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| fruit_length_cm | NUMERIC | 果实纵径 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| fruit_set_count | NUMERIC | 坐果数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| fruit_truss_count | NUMERIC | 果穗数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| fruiting_branch_count | NUMERIC | 果枝数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| head_diameter_cm | NUMERIC | 花盘直径 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| internode_length | NUMERIC | 节间长 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| leaf_count | NUMERIC | 叶片数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| leaf_length | NUMERIC | 叶片长度 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| leaf_position | NUMERIC | 叶位序号 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| leaf_width | NUMERIC | 叶片宽度 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| main_vine_length_cm | NUMERIC | 主蔓长度 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| mature_pods_per_plant | NUMERIC | 成熟荚数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| node_position | NUMERIC | 节位序号 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| open_boll_fraction | NUMERIC | 吐絮率 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| plant_height | NUMERIC | 株高 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| pod_length_cm | NUMERIC | 荚长 | cm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| pods_per_plant | NUMERIC | 结荚数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| raceme_order | NUMERIC | 果序级次 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| silique_count | NUMERIC | 角果数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| stem_diameter | NUMERIC | 茎粗 | mm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | boll_count > '-Infinity'::numeric AND boll_count < 'Infinity'::numeric AND boll_count = trunc(boll_count) AND boll_count >= 0 |
| CheckConstraint | bulb_diameter_mm > '-Infinity'::numeric AND bulb_diameter_mm < 'Infinity'::numeric AND bulb_diameter_mm >= 0 |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | ear_height_cm > '-Infinity'::numeric AND ear_height_cm < 'Infinity'::numeric AND ear_height_cm >= 0 |
| CheckConstraint | fruit_count_per_plant > '-Infinity'::numeric AND fruit_count_per_plant < 'Infinity'::numeric AND fruit_count_per_plant = trunc(fruit_count_per_plant) AND fruit_count_per_plant >= 0 |
| CheckConstraint | fruit_length_cm > '-Infinity'::numeric AND fruit_length_cm < 'Infinity'::numeric AND fruit_length_cm >= 0 |
| CheckConstraint | fruit_set_count > '-Infinity'::numeric AND fruit_set_count < 'Infinity'::numeric AND fruit_set_count = trunc(fruit_set_count) AND fruit_set_count >= 0 |
| CheckConstraint | fruit_truss_count > '-Infinity'::numeric AND fruit_truss_count < 'Infinity'::numeric AND fruit_truss_count = trunc(fruit_truss_count) AND fruit_truss_count >= 0 |
| CheckConstraint | fruiting_branch_count > '-Infinity'::numeric AND fruiting_branch_count < 'Infinity'::numeric AND fruiting_branch_count = trunc(fruiting_branch_count) AND fruiting_branch_count >= 0 |
| CheckConstraint | head_diameter_cm > '-Infinity'::numeric AND head_diameter_cm < 'Infinity'::numeric AND head_diameter_cm >= 0 |
| CheckConstraint | internode_length > '-Infinity'::numeric AND internode_length < 'Infinity'::numeric AND internode_length >= 0 |
| CheckConstraint | leaf_count > '-Infinity'::numeric AND leaf_count < 'Infinity'::numeric AND leaf_count = trunc(leaf_count) AND leaf_count >= 0 |
| CheckConstraint | leaf_length > '-Infinity'::numeric AND leaf_length < 'Infinity'::numeric AND leaf_length >= 0 |
| CheckConstraint | leaf_position > '-Infinity'::numeric AND leaf_position < 'Infinity'::numeric AND leaf_position = trunc(leaf_position) AND leaf_position >= 0 |
| CheckConstraint | leaf_width > '-Infinity'::numeric AND leaf_width < 'Infinity'::numeric AND leaf_width >= 0 |
| CheckConstraint | main_vine_length_cm > '-Infinity'::numeric AND main_vine_length_cm < 'Infinity'::numeric AND main_vine_length_cm >= 0 |
| CheckConstraint | mature_pods_per_plant > '-Infinity'::numeric AND mature_pods_per_plant < 'Infinity'::numeric AND mature_pods_per_plant = trunc(mature_pods_per_plant) AND mature_pods_per_plant >= 0 |
| CheckConstraint | node_position > '-Infinity'::numeric AND node_position < 'Infinity'::numeric AND node_position = trunc(node_position) AND node_position >= 0 |
| CheckConstraint | open_boll_fraction > '-Infinity'::numeric AND open_boll_fraction < 'Infinity'::numeric AND open_boll_fraction >= 0 AND open_boll_fraction <= 1 |
| CheckConstraint | plant_height > '-Infinity'::numeric AND plant_height < 'Infinity'::numeric AND plant_height >= 0 |
| CheckConstraint | pod_length_cm > '-Infinity'::numeric AND pod_length_cm < 'Infinity'::numeric AND pod_length_cm >= 0 |
| CheckConstraint | pods_per_plant > '-Infinity'::numeric AND pods_per_plant < 'Infinity'::numeric AND pods_per_plant = trunc(pods_per_plant) AND pods_per_plant >= 0 |
| CheckConstraint | raceme_order > '-Infinity'::numeric AND raceme_order < 'Infinity'::numeric AND raceme_order = trunc(raceme_order) AND raceme_order >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | silique_count > '-Infinity'::numeric AND silique_count < 'Infinity'::numeric AND silique_count = trunc(silique_count) AND silique_count >= 0 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | stem_diameter > '-Infinity'::numeric AND stem_diameter < 'Infinity'::numeric AND stem_diameter >= 0 |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_plant_leaf_area · 单株总叶面积测定

过程：`direct_leaf_area_measurement`；取样影响：`method_dependent`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| plant_leaf_area | NUMERIC | 总叶面积 | cm2_plant | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | plant_leaf_area > '-Infinity'::numeric AND plant_leaf_area < 'Infinity'::numeric AND plant_leaf_area >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_pod_seed_count · 单株指定荚籽粒测定

过程：`selected_organ_measurement`；取样影响：`subsample_extraction`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| seeds_per_pod | NUMERIC | 每荚籽粒数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| seeds_per_silique | NUMERIC | 每角粒数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | seeds_per_pod > '-Infinity'::numeric AND seeds_per_pod < 'Infinity'::numeric AND seeds_per_pod = trunc(seeds_per_pod) AND seeds_per_pod >= 0 |
| CheckConstraint | seeds_per_silique > '-Infinity'::numeric AND seeds_per_silique < 'Infinity'::numeric AND seeds_per_silique = trunc(seeds_per_silique) AND seeds_per_silique >= 0 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_quadrat_reproductive_count · 样方生殖器官计数

过程：`quadrat_counting`；取样影响：`method_dependent`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| capsule_count | NUMERIC | 蒴果数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| ear_count | NUMERIC | 穗数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| fertile_panicle_count | NUMERIC | 有效穗数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| fertile_spikes_per_m2 | NUMERIC | 有效穗密度 | count_m2 | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | capsule_count > '-Infinity'::numeric AND capsule_count < 'Infinity'::numeric AND capsule_count = trunc(capsule_count) AND capsule_count >= 0 |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | ear_count > '-Infinity'::numeric AND ear_count < 'Infinity'::numeric AND ear_count = trunc(ear_count) AND ear_count >= 0 |
| CheckConstraint | fertile_panicle_count > '-Infinity'::numeric AND fertile_panicle_count < 'Infinity'::numeric AND fertile_panicle_count = trunc(fertile_panicle_count) AND fertile_panicle_count >= 0 |
| CheckConstraint | fertile_spikes_per_m2 > '-Infinity'::numeric AND fertile_spikes_per_m2 < 'Infinity'::numeric AND fertile_spikes_per_m2 >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_rhizome_harvest · 根茎采收测定

过程：`same_sample_final_result_chain`；取样影响：`retain_exact_harvest_sample_and_subsample_pairing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| rhizome_dry_mass_kg | NUMERIC | 根茎干重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| rhizome_fresh_mass_kg | NUMERIC | 根茎鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | rhizome_dry_mass_kg > '-Infinity'::numeric AND rhizome_dry_mass_kg < 'Infinity'::numeric AND rhizome_dry_mass_kg >= 0 |
| CheckConstraint | rhizome_fresh_mass_kg > '-Infinity'::numeric AND rhizome_fresh_mass_kg < 'Infinity'::numeric AND rhizome_fresh_mass_kg >= 0 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_root_zone_temperature · 根区温度测定

过程：`in_situ_instrument`；取样影响：`probe_installation`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| root_zone_temperature_10cm | NUMERIC | 根区温度（10 cm） | celsius | {"type":"number","minimum":-40,"maximum":90} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | root_zone_temperature_10cm > '-Infinity'::numeric AND root_zone_temperature_10cm < 'Infinity'::numeric AND root_zone_temperature_10cm >= -40 AND root_zone_temperature_10cm <= 90 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_soil_testing · 土壤检测

过程：`soil_sampling_and_lab`；取样影响：`soil_core_removal`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| soil_exchangeable_k_0_20cm | NUMERIC | 0–20 cm 土样交换性钾 | mg_kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_nitrate_n_0_20cm | NUMERIC | 0–20 cm 土样硝态氮 | mg_kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_olsen_p_0_20cm | NUMERIC | 0–20 cm 土样 Olsen 有效磷 | mg_kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | soil_exchangeable_k_0_20cm > '-Infinity'::numeric AND soil_exchangeable_k_0_20cm < 'Infinity'::numeric AND soil_exchangeable_k_0_20cm >= 0 |
| CheckConstraint | soil_nitrate_n_0_20cm > '-Infinity'::numeric AND soil_nitrate_n_0_20cm < 'Infinity'::numeric AND soil_nitrate_n_0_20cm >= 0 |
| CheckConstraint | soil_olsen_p_0_20cm > '-Infinity'::numeric AND soil_olsen_p_0_20cm < 'Infinity'::numeric AND soil_olsen_p_0_20cm >= 0 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_spike_grain_count · 单株指定穗粒数测定

过程：`selected_organ_measurement`；取样影响：`subsample_extraction`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| grains_per_panicle | NUMERIC | 每穗粒数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| grains_per_spike | NUMERIC | 每穗粒数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | grains_per_panicle > '-Infinity'::numeric AND grains_per_panicle < 'Infinity'::numeric AND grains_per_panicle = trunc(grains_per_panicle) AND grains_per_panicle >= 0 |
| CheckConstraint | grains_per_spike > '-Infinity'::numeric AND grains_per_spike < 'Infinity'::numeric AND grains_per_spike = trunc(grains_per_spike) AND grains_per_spike >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_storage_root_harvest · 储藏根采收与样品检测

过程：`same_sample_final_result_chain`；取样影响：`retain_exact_harvest_sample_and_subsample_pairing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| dry_matter_fraction | NUMERIC | 块根干物质质量分数 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| marketable_storage_root_count | NUMERIC | 商品块根数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| marketable_storage_root_fresh_mass_kg | NUMERIC | 商品块根鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| other_storage_root_count | NUMERIC | 非商品块根数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| other_storage_root_fresh_mass_kg | NUMERIC | 非商品块根鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| root_sample_dry_mass_g | NUMERIC | 块根样品烘干重 | g | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| root_sample_dry_matter_fraction | NUMERIC | 块根干物质质量分数 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| root_sample_fresh_mass_g | NUMERIC | 块根样品鲜重 | g | {"type":"number","exclusiveMinimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| soluble_solids_brix | NUMERIC | 可溶性固形物含量 | brix | {"type":"number","minimum":0,"maximum":100} | 可空；本次所选必填及精确范围按原冻结任务 |
| storage_root_count | NUMERIC | 块根数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| storage_root_dry_mass_kg | NUMERIC | 块根干重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| storage_root_dry_matter_fraction | NUMERIC | 块根干物质质量分数 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| storage_root_fresh_mass_kg | NUMERIC | 块根鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| storage_root_yield_kg_ha | NUMERIC | 块根鲜产量 | kg_ha | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | dry_matter_fraction > '-Infinity'::numeric AND dry_matter_fraction < 'Infinity'::numeric AND dry_matter_fraction >= 0 AND dry_matter_fraction <= 1 |
| CheckConstraint | marketable_storage_root_count > '-Infinity'::numeric AND marketable_storage_root_count < 'Infinity'::numeric AND marketable_storage_root_count = trunc(marketable_storage_root_count) AND marketable_storage_root_count >= 0 |
| CheckConstraint | marketable_storage_root_fresh_mass_kg > '-Infinity'::numeric AND marketable_storage_root_fresh_mass_kg < 'Infinity'::numeric AND marketable_storage_root_fresh_mass_kg >= 0 |
| CheckConstraint | other_storage_root_count > '-Infinity'::numeric AND other_storage_root_count < 'Infinity'::numeric AND other_storage_root_count = trunc(other_storage_root_count) AND other_storage_root_count >= 0 |
| CheckConstraint | other_storage_root_fresh_mass_kg > '-Infinity'::numeric AND other_storage_root_fresh_mass_kg < 'Infinity'::numeric AND other_storage_root_fresh_mass_kg >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | root_sample_dry_mass_g > '-Infinity'::numeric AND root_sample_dry_mass_g < 'Infinity'::numeric AND root_sample_dry_mass_g >= 0 |
| CheckConstraint | root_sample_dry_matter_fraction > '-Infinity'::numeric AND root_sample_dry_matter_fraction < 'Infinity'::numeric AND root_sample_dry_matter_fraction >= 0 AND root_sample_dry_matter_fraction <= 1 |
| CheckConstraint | root_sample_fresh_mass_g > '-Infinity'::numeric AND root_sample_fresh_mass_g < 'Infinity'::numeric AND root_sample_fresh_mass_g > 0 |
| CheckConstraint | soluble_solids_brix > '-Infinity'::numeric AND soluble_solids_brix < 'Infinity'::numeric AND soluble_solids_brix >= 0 AND soluble_solids_brix <= 100 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | storage_root_count > '-Infinity'::numeric AND storage_root_count < 'Infinity'::numeric AND storage_root_count = trunc(storage_root_count) AND storage_root_count >= 0 |
| CheckConstraint | storage_root_dry_mass_kg > '-Infinity'::numeric AND storage_root_dry_mass_kg < 'Infinity'::numeric AND storage_root_dry_mass_kg >= 0 |
| CheckConstraint | storage_root_dry_matter_fraction > '-Infinity'::numeric AND storage_root_dry_matter_fraction < 'Infinity'::numeric AND storage_root_dry_matter_fraction >= 0 AND storage_root_dry_matter_fraction <= 1 |
| CheckConstraint | storage_root_fresh_mass_kg > '-Infinity'::numeric AND storage_root_fresh_mass_kg < 'Infinity'::numeric AND storage_root_fresh_mass_kg >= 0 |
| CheckConstraint | storage_root_yield_kg_ha > '-Infinity'::numeric AND storage_root_yield_kg_ha < 'Infinity'::numeric AND storage_root_yield_kg_ha >= 0 |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_substrate_water · 基质含水率测定

过程：`in_situ_instrument`；取样影响：`probe_installation`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| substrate_water_content_observed | NUMERIC | 基质体积含水率 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | substrate_water_content_observed > '-Infinity'::numeric AND substrate_water_content_observed < 'Infinity'::numeric AND substrate_water_content_observed >= 0 AND substrate_water_content_observed <= 1 |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_tobacco_curing · 烟叶烤调后称重

过程：`curing`；取样影响：`harvest_processing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| cured_leaf_mass_kg | NUMERIC | 烤后叶重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | cured_leaf_mass_kg > '-Infinity'::numeric AND cured_leaf_mass_kg < 'Infinity'::numeric AND cured_leaf_mass_kg >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_tuber_harvest · 块茎采收测定

过程：`same_sample_final_result_chain`；取样影响：`retain_exact_harvest_sample_and_subsample_pairing`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| tuber_count | NUMERIC | 块茎数 | count | {"type":"integer","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| tuber_dm_kg_ha_quadrat | NUMERIC | 块茎干物质 | kg_ha | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| tuber_dry_mass_kg | NUMERIC | 块茎干重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| tuber_fresh_mass_kg | NUMERIC | 块茎鲜重 | kg | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| tuber_sample_dry_mass_g | NUMERIC | 块茎样品烘干重 | g | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| tuber_sample_fresh_mass_g | NUMERIC | 块茎样品鲜重 | g | {"type":"number","exclusiveMinimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | tuber_count > '-Infinity'::numeric AND tuber_count < 'Infinity'::numeric AND tuber_count = trunc(tuber_count) AND tuber_count >= 0 |
| CheckConstraint | tuber_dm_kg_ha_quadrat > '-Infinity'::numeric AND tuber_dm_kg_ha_quadrat < 'Infinity'::numeric AND tuber_dm_kg_ha_quadrat >= 0 |
| CheckConstraint | tuber_dry_mass_kg > '-Infinity'::numeric AND tuber_dry_mass_kg < 'Infinity'::numeric AND tuber_dry_mass_kg >= 0 |
| CheckConstraint | tuber_fresh_mass_kg > '-Infinity'::numeric AND tuber_fresh_mass_kg < 'Infinity'::numeric AND tuber_fresh_mass_kg >= 0 |
| CheckConstraint | tuber_sample_dry_mass_g > '-Infinity'::numeric AND tuber_sample_dry_mass_g < 'Infinity'::numeric AND tuber_sample_dry_mass_g >= 0 |
| CheckConstraint | tuber_sample_fresh_mass_g > '-Infinity'::numeric AND tuber_sample_fresh_mass_g < 'Infinity'::numeric AND tuber_sample_fresh_mass_g > 0 |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_weather · 气象自动资料

过程：`exact_automatic_source_snapshot`；取样影响：`no_manual_sampling`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| daylight_duration_daily | NUMERIC | 天文日长 | hour | {"type":"number","minimum":0,"maximum":24} | 可空；本次所选必填及精确范围按原冻结任务 |
| precipitation_daily | NUMERIC | 日降水量 | mm | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| reference_et0_daily | NUMERIC | 日参考蒸散量（ET₀） | mm | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| relative_humidity_mean_daily | NUMERIC | 日均空气相对湿度 | percent | {"type":"number","minimum":0,"maximum":100} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_moisture_7_28cm_daily | NUMERIC | 7–28 cm 日均土壤体积含水率 | fraction | {"type":"number","minimum":0,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_temperature_0_7cm_daily | NUMERIC | 0–7 cm 表土日均温 | celsius | {"type":"number","minimum":-95,"maximum":65} | 可空；本次所选必填及精确范围按原冻结任务 |
| solar_radiation_daily | NUMERIC | 日太阳辐射 | kj_m2 | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| temperature_maximum_daily | NUMERIC | 日最高气温 | celsius | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| temperature_mean_daily | NUMERIC | 日平均气温 | celsius | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| temperature_minimum_daily | NUMERIC | 日最低气温 | celsius | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| vapour_pressure_daily | NUMERIC | 日露点换算水汽压 | kpa | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| vpd_maximum_daily | NUMERIC | 日最大水汽压亏缺（VPD） | kpa | {"type":"number","minimum":0} | 可空；本次所选必填及精确范围按原冻结任务 |
| wind_speed_2m_daily | NUMERIC | 2米日风速 | m_s | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | daylight_duration_daily > '-Infinity'::numeric AND daylight_duration_daily < 'Infinity'::numeric AND daylight_duration_daily >= 0 AND daylight_duration_daily <= 24 |
| CheckConstraint | precipitation_daily > '-Infinity'::numeric AND precipitation_daily < 'Infinity'::numeric |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | reference_et0_daily > '-Infinity'::numeric AND reference_et0_daily < 'Infinity'::numeric AND reference_et0_daily >= 0 |
| CheckConstraint | relative_humidity_mean_daily > '-Infinity'::numeric AND relative_humidity_mean_daily < 'Infinity'::numeric AND relative_humidity_mean_daily >= 0 AND relative_humidity_mean_daily <= 100 |
| CheckConstraint | soil_moisture_7_28cm_daily > '-Infinity'::numeric AND soil_moisture_7_28cm_daily < 'Infinity'::numeric AND soil_moisture_7_28cm_daily >= 0 AND soil_moisture_7_28cm_daily <= 1 |
| CheckConstraint | soil_temperature_0_7cm_daily > '-Infinity'::numeric AND soil_temperature_0_7cm_daily < 'Infinity'::numeric AND soil_temperature_0_7cm_daily >= -95 AND soil_temperature_0_7cm_daily <= 65 |
| CheckConstraint | solar_radiation_daily > '-Infinity'::numeric AND solar_radiation_daily < 'Infinity'::numeric |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| CheckConstraint | temperature_maximum_daily > '-Infinity'::numeric AND temperature_maximum_daily < 'Infinity'::numeric |
| CheckConstraint | temperature_mean_daily > '-Infinity'::numeric AND temperature_mean_daily < 'Infinity'::numeric |
| CheckConstraint | temperature_minimum_daily > '-Infinity'::numeric AND temperature_minimum_daily < 'Infinity'::numeric |
| CheckConstraint | vapour_pressure_daily > '-Infinity'::numeric AND vapour_pressure_daily < 'Infinity'::numeric |
| CheckConstraint | vpd_maximum_daily > '-Infinity'::numeric AND vpd_maximum_daily < 'Infinity'::numeric AND vpd_maximum_daily >= 0 |
| CheckConstraint | wind_speed_2m_daily > '-Infinity'::numeric AND wind_speed_2m_daily < 'Infinity'::numeric |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_soil · 土壤自动资料

过程：`exact_automatic_source_snapshot`；取样影响：`no_manual_sampling`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| soil_bdod | NUMERIC | 土壤容重 | kg_dm3 | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_cec | NUMERIC | 土壤阳离子交换量 | cmol_kg | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_cfvo | NUMERIC | 土壤粗碎片体积分数 | percent | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_clay | NUMERIC | 土壤黏粒含量 | percent | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_phh2o | NUMERIC | 土壤pH（水提） | dimensionless | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_sand | NUMERIC | 土壤砂粒含量 | percent | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_silt | NUMERIC | 土壤粉粒含量 | percent | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_soc | NUMERIC | 土壤有机碳 | g_kg | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_wv0010 | NUMERIC | 土壤10kPa持水量 | fraction | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_wv0033 | NUMERIC | 土壤33kPa持水量 | fraction | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |
| soil_wv1500 | NUMERIC | 土壤1500kPa持水量 | fraction | {"type":"number"} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | soil_bdod > '-Infinity'::numeric AND soil_bdod < 'Infinity'::numeric |
| CheckConstraint | soil_cec > '-Infinity'::numeric AND soil_cec < 'Infinity'::numeric |
| CheckConstraint | soil_cfvo > '-Infinity'::numeric AND soil_cfvo < 'Infinity'::numeric |
| CheckConstraint | soil_clay > '-Infinity'::numeric AND soil_clay < 'Infinity'::numeric |
| CheckConstraint | soil_phh2o > '-Infinity'::numeric AND soil_phh2o < 'Infinity'::numeric |
| CheckConstraint | soil_sand > '-Infinity'::numeric AND soil_sand < 'Infinity'::numeric |
| CheckConstraint | soil_silt > '-Infinity'::numeric AND soil_silt < 'Infinity'::numeric |
| CheckConstraint | soil_soc > '-Infinity'::numeric AND soil_soc < 'Infinity'::numeric |
| CheckConstraint | soil_wv0010 > '-Infinity'::numeric AND soil_wv0010 < 'Infinity'::numeric |
| CheckConstraint | soil_wv0033 > '-Infinity'::numeric AND soil_wv0033 < 'Infinity'::numeric |
| CheckConstraint | soil_wv1500 > '-Infinity'::numeric AND soil_wv1500 < 'Infinity'::numeric |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


### research_obs_satellite · 卫星自动资料

过程：`exact_automatic_source_snapshot`；取样影响：`no_manual_sampling`。

| 列名 | PostgreSQL类型 | 含义 | 单位 | 共表最宽校验 | 可空/准确约束 |
| --- | --- | --- | --- | --- | --- |
| sentinel2_evi2_neighborhood | NUMERIC | 双波段增强植被指数（EVI2） | dimensionless | {"type":"number","minimum":-2.5,"maximum":2.5} | 可空；本次所选必填及精确范围按原冻结任务 |
| sentinel2_gndvi_neighborhood | NUMERIC | 绿光归一化植被指数（GNDVI） | dimensionless | {"type":"number","minimum":-1,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| sentinel2_ndmi_neighborhood | NUMERIC | 归一化水分指数（NDMI） | dimensionless | {"type":"number","minimum":-1,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| sentinel2_ndre_neighborhood | NUMERIC | 红边归一化植被指数（NDRE） | dimensionless | {"type":"number","minimum":-1,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| sentinel2_ndvi_neighborhood | NUMERIC | 归一化植被指数（NDVI） | dimensionless | {"type":"number","minimum":-1,"maximum":1} | 可空；本次所选必填及精确范围按原冻结任务 |
| sentinel2_savi_neighborhood | NUMERIC | 土壤调节植被指数（SAVI） | dimensionless | {"type":"number","minimum":-1.5,"maximum":1.5} | 可空；本次所选必填及精确范围按原冻结任务 |

| 实际约束种类 | 约束定义 |
| --- | --- |
| CheckConstraint | (source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL) |
| CheckConstraint | (unit_kind = 'field_season') = (point_ref IS NULL) |
| CheckConstraint | (unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL) |
| CheckConstraint | company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0 |
| CheckConstraint | record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> '' |
| CheckConstraint | sentinel2_evi2_neighborhood > '-Infinity'::numeric AND sentinel2_evi2_neighborhood < 'Infinity'::numeric AND sentinel2_evi2_neighborhood >= -2.5 AND sentinel2_evi2_neighborhood <= 2.5 |
| CheckConstraint | sentinel2_gndvi_neighborhood > '-Infinity'::numeric AND sentinel2_gndvi_neighborhood < 'Infinity'::numeric AND sentinel2_gndvi_neighborhood >= -1 AND sentinel2_gndvi_neighborhood <= 1 |
| CheckConstraint | sentinel2_ndmi_neighborhood > '-Infinity'::numeric AND sentinel2_ndmi_neighborhood < 'Infinity'::numeric AND sentinel2_ndmi_neighborhood >= -1 AND sentinel2_ndmi_neighborhood <= 1 |
| CheckConstraint | sentinel2_ndre_neighborhood > '-Infinity'::numeric AND sentinel2_ndre_neighborhood < 'Infinity'::numeric AND sentinel2_ndre_neighborhood >= -1 AND sentinel2_ndre_neighborhood <= 1 |
| CheckConstraint | sentinel2_ndvi_neighborhood > '-Infinity'::numeric AND sentinel2_ndvi_neighborhood < 'Infinity'::numeric AND sentinel2_ndvi_neighborhood >= -1 AND sentinel2_ndvi_neighborhood <= 1 |
| CheckConstraint | sentinel2_savi_neighborhood > '-Infinity'::numeric AND sentinel2_savi_neighborhood < 'Infinity'::numeric AND sentinel2_savi_neighborhood >= -1.5 AND sentinel2_savi_neighborhood <= 1.5 |
| CheckConstraint | source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season') |
| ForeignKeyConstraint | acquisition_id → input_acquisitions.acquisition_id |
| ForeignKeyConstraint | snapshot_id → input_source_snapshots.snapshot_id |
| ForeignKeyConstraint | study_id → research_studies.study_id |
| ForeignKeyConstraint | submission_id → research_collection_submissions.submission_id |
| ForeignKeyConstraint | task_id → research_collection_tasks.task_id |
| PrimaryKeyConstraint | archive_id |
| UniqueConstraint | snapshot_id, record_index |
| UniqueConstraint | submission_id, record_index |


## 准确项与来源关系

| 采集项 | 作物/活动 | 原项/表单 | 准确指标 → 结果列 |
| --- | --- | --- | --- |
| manual_alfalfa_aboveground_dry_biomass@2026-12-02.1 | alfalfa / aboveground_dry_biomass | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_alfalfa_canopy_environment@2026-12-02.2 | alfalfa / canopy_environment | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_alfalfa_canopy_survey@2026-12-02.2 | alfalfa / canopy_survey | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | ["sampling_indicator:height_cm@1.0.0 → height_cm"] |
| manual_alfalfa_forage_sample_chain@2026-12-02.1 | alfalfa / forage_sample_chain | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | ["sampling_indicator:cut_fresh_mass_kg@1.0.0 → cut_fresh_mass_kg","sampling_indicator:dry_matter_yield_kg_ha@1.0.0 → dry_matter_yield_kg_ha","sampling_indicator:forage_dry_matter_fraction@1.0.0 → dry_matter_fraction","sampling_indicator:stubble_height_cm@1.0.0 → stubble_height_cm"] |
| manual_alfalfa_irrigation_daily@2026-12-02.1 | alfalfa / irrigation_daily | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_alfalfa_root_zone_temperature@2026-12-02.1 | alfalfa / root_zone_temperature | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_alfalfa_soil_testing@2026-12-02.2 | alfalfa / soil_testing | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_atractylodes_canopy_environment@2026-12-02.2 | atractylodes / canopy_environment | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_atractylodes_canopy_survey@2026-12-02.2 | atractylodes / canopy_survey | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_atractylodes_irrigation_daily@2026-12-02.1 | atractylodes / irrigation_daily | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_atractylodes_rhizome_harvest@2026-12-02.2 | atractylodes / rhizome_harvest | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | ["sampling_indicator:rhizome_dry_mass_kg@1.0.0 → rhizome_dry_mass_kg","sampling_indicator:rhizome_fresh_mass_kg@1.0.0 → rhizome_fresh_mass_kg"] |
| manual_atractylodes_root_zone_temperature@2026-12-02.1 | atractylodes / root_zone_temperature | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_atractylodes_soil_testing@2026-12-02.2 | atractylodes / soil_testing | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_barley_aboveground_dry_biomass@2026-12-02.1 | barley / aboveground_dry_biomass | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_barley_canopy_environment@2026-12-02.2 | barley / canopy_environment | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_barley_canopy_survey@2026-12-02.2 | barley / canopy_survey | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:height_cm@1.0.0 → height_cm"] |
| manual_barley_grain_sample_testing@2026-12-02.2 | barley / grain_sample_testing | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:grain_moisture_fraction@1.0.0 → grain_moisture_fraction","sampling_indicator:thousand_grain_mass_g@1.0.0 → thousand_grain_mass_g"] |
| manual_barley_irrigation_daily@2026-12-02.1 | barley / irrigation_daily | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_barley_quadrat_reproductive_count@2026-12-02.1 | barley / quadrat_reproductive_count | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:fertile_spikes_per_m2@1.0.0 → fertile_spikes_per_m2"] |
| manual_barley_root_zone_temperature@2026-12-02.1 | barley / root_zone_temperature | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_barley_soil_testing@2026-12-02.2 | barley / soil_testing | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_barley_spike_grain_count@2026-12-02.1 | barley / spike_grain_count | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | ["sampling_indicator:grains_per_spike@1.0.0 → grains_per_spike"] |
| manual_cassava_canopy_environment@2026-12-02.2 | cassava / canopy_environment | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_cassava_canopy_survey@2026-12-02.2 | cassava / canopy_survey | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point","sampling_indicator:height_cm@1.0.0 → height_cm"] |
| manual_cassava_irrigation_daily@2026-12-02.1 | cassava / irrigation_daily | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_cassava_root_zone_temperature@2026-12-02.1 | cassava / root_zone_temperature | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_cassava_soil_testing@2026-12-02.2 | cassava / soil_testing | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_cassava_storage_root_harvest@2026-12-02.2 | cassava / storage_root_harvest | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | ["sampling_indicator:cassava_storage_root_dm_fraction@1.0.0 → dry_matter_fraction","sampling_indicator:storage_root_count@1.0.0 → storage_root_count","sampling_indicator:storage_root_fresh_mass_kg@1.0.0 → storage_root_fresh_mass_kg","sampling_indicator:storage_root_yield_kg_ha@1.0.0 → storage_root_yield_kg_ha"] |
| manual_castor_canopy_environment@2026-12-02.2 | castor / canopy_environment | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_castor_canopy_survey@2026-12-02.2 | castor / canopy_survey | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:height_cm@1.0.0 → height_cm"] |
| manual_castor_grain_sample_testing@2026-12-02.2 | castor / grain_sample_testing | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:seed_moisture_fraction@1.0.0 → seed_moisture_fraction","sampling_indicator:threshed_seed_mass_kg@1.0.0 → threshed_seed_mass_kg"] |
| manual_castor_irrigation_daily@2026-12-02.1 | castor / irrigation_daily | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_castor_plant_growth_survey@2026-12-02.2 | castor / plant_growth_survey | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:raceme_order@1.0.0 → raceme_order"] |
| manual_castor_quadrat_reproductive_count@2026-12-02.1 | castor / quadrat_reproductive_count | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:capsule_count@1.0.0 → capsule_count"] |
| manual_castor_root_zone_temperature@2026-12-02.1 | castor / root_zone_temperature | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_castor_soil_testing@2026-12-02.2 | castor / soil_testing | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_cotton_canopy_environment@2026-12-02.2 | cotton / canopy_environment | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_cotton_cotton_ginning@2026-12-02.1 | cotton / cotton_ginning | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | ["sampling_indicator:lint_mass_kg@1.0.0 → lint_mass_kg"] |
| manual_cotton_cotton_harvest@2026-12-02.1 | cotton / cotton_harvest | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | ["sampling_indicator:seed_cotton_mass_kg@1.0.0 → seed_cotton_mass_kg"] |
| manual_cotton_irrigation_daily@2026-12-02.1 | cotton / irrigation_daily | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_cotton_plant_growth_survey@2026-12-02.2 | cotton / plant_growth_survey | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | ["research_variable:plant_height@1.0.0 → plant_height","sampling_indicator:boll_count@1.0.0 → boll_count","sampling_indicator:fruiting_branch_count@1.0.0 → fruiting_branch_count","sampling_indicator:open_boll_fraction@1.0.0 → open_boll_fraction"] |
| manual_cotton_root_zone_temperature@2026-12-02.1 | cotton / root_zone_temperature | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_cotton_soil_testing@2026-12-02.2 | cotton / soil_testing | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_cowpea_canopy_environment@2026-12-02.2 | cowpea / canopy_environment | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_cowpea_fresh_pod_harvest@2026-12-02.1 | cowpea / fresh_pod_harvest | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["sampling_indicator:marketable_pod_count@1.0.0 → marketable_pod_count","sampling_indicator:marketable_pod_fresh_mass_kg@1.0.0 → marketable_pod_fresh_mass_kg"] |
| manual_cowpea_grain_sample_testing@2026-12-02.2 | cowpea / grain_sample_testing | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["sampling_indicator:threshed_seed_mass_kg@1.0.0 → threshed_seed_mass_kg"] |
| manual_cowpea_irrigation_daily@2026-12-02.1 | cowpea / irrigation_daily | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_cowpea_plant_growth_survey@2026-12-02.2 | cowpea / plant_growth_survey | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["research_variable:plant_height@1.0.0 → plant_height","sampling_indicator:pod_length_cm@1.0.0 → pod_length_cm"] |
| manual_cowpea_pod_seed_count@2026-12-02.1 | cowpea / pod_seed_count | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["sampling_indicator:seeds_per_pod@1.0.0 → seeds_per_pod"] |
| manual_cowpea_root_zone_temperature@2026-12-02.1 | cowpea / root_zone_temperature | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_cowpea_soil_testing@2026-12-02.2 | cowpea / soil_testing | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_cucumber_canopy_environment@2026-12-02.2 | cucumber / canopy_environment | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["sampling_indicator:canopy_air_co2_ppm@1.0.0 → canopy_air_co2_ppm","sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_cucumber_fruit_harvest@2026-12-02.1 | cucumber / fruit_harvest | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["sampling_indicator:marketable_fruit_count@1.0.0 → marketable_fruit_count","sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0 → marketable_fruit_fresh_mass_kg"] |
| manual_cucumber_fruit_period_yield@2026-12-02.1 | cucumber / fruit_period_yield | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["research_variable:marketable_fruit_yield@1.0.0 → marketable_fruit_yield"] |
| manual_cucumber_irrigation_daily@2026-12-02.1 | cucumber / irrigation_daily | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_cucumber_plant_growth_survey@2026-12-02.2 | cucumber / plant_growth_survey | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["research_variable:internode_length@1.0.0 → internode_length","sampling_indicator:fruit_length_cm@1.0.0 → fruit_length_cm","sampling_indicator:main_vine_length_cm@1.0.0 → main_vine_length_cm","sampling_indicator:node_position@1.0.0 → node_position"] |
| manual_cucumber_root_zone_temperature@2026-12-02.1 | cucumber / root_zone_temperature | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_cucumber_soil_testing@2026-12-02.2 | cucumber / soil_testing | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_cucumber_substrate_water@2026-12-02.1 | cucumber / substrate_water | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | ["sampling_indicator:substrate_water_content_observed@1.0.0 → substrate_water_content_observed"] |
| manual_fababean_canopy_environment@2026-12-02.2 | fababean / canopy_environment | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_fababean_fresh_seed_harvest@2026-12-02.1 | fababean / fresh_seed_harvest | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["sampling_indicator:seed_fresh_mass_kg@1.0.0 → seed_fresh_mass_kg"] |
| manual_fababean_grain_sample_testing@2026-12-02.2 | fababean / grain_sample_testing | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["sampling_indicator:seed_dry_mass_kg@1.0.0 → seed_dry_mass_kg"] |
| manual_fababean_irrigation_daily@2026-12-02.1 | fababean / irrigation_daily | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_fababean_plant_growth_survey@2026-12-02.2 | fababean / plant_growth_survey | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["research_variable:plant_height@1.0.0 → plant_height","sampling_indicator:pods_per_plant@1.0.0 → pods_per_plant"] |
| manual_fababean_pod_seed_count@2026-12-02.1 | fababean / pod_seed_count | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["sampling_indicator:seeds_per_pod@1.0.0 → seeds_per_pod"] |
| manual_fababean_root_zone_temperature@2026-12-02.1 | fababean / root_zone_temperature | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_fababean_soil_testing@2026-12-02.2 | fababean / soil_testing | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_forage_aboveground_dry_biomass@2026-12-02.1 | forage / aboveground_dry_biomass | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_forage_canopy_environment@2026-12-02.2 | forage / canopy_environment | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_forage_canopy_survey@2026-12-02.2 | forage / canopy_survey | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_forage_forage_sample_chain@2026-12-02.1 | forage / forage_sample_chain | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | ["sampling_indicator:cut_dry_mass_kg@1.0.0 → cut_dry_mass_kg","sampling_indicator:cut_fresh_mass_kg@1.0.0 → cut_fresh_mass_kg"] |
| manual_forage_irrigation_daily@2026-12-02.1 | forage / irrigation_daily | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_forage_root_zone_temperature@2026-12-02.1 | forage / root_zone_temperature | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_forage_soil_testing@2026-12-02.2 | forage / soil_testing | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_groundnut_canopy_environment@2026-12-02.2 | groundnut / canopy_environment | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_groundnut_canopy_survey@2026-12-02.2 | groundnut / canopy_survey | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_groundnut_groundnut_harvest@2026-12-02.2 | groundnut / groundnut_harvest | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | ["sampling_indicator:dry_pod_mass_kg@1.0.0 → dry_pod_mass_kg","sampling_indicator:mature_pod_count@1.0.0 → mature_pod_count","sampling_indicator:pod_yield_kg_ha@1.0.0 → pod_yield_kg_ha","sampling_indicator:shelled_kernel_mass_kg@1.0.0 → shelled_kernel_mass_kg","sampling_indicator:shelling_fraction@1.0.0 → shelling_fraction"] |
| manual_groundnut_irrigation_daily@2026-12-02.1 | groundnut / irrigation_daily | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_groundnut_root_zone_temperature@2026-12-02.1 | groundnut / root_zone_temperature | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_groundnut_soil_testing@2026-12-02.2 | groundnut / soil_testing | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_jerusalem_artichoke_canopy_environment@2026-12-02.2 | jerusalem_artichoke / canopy_environment | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_jerusalem_artichoke_canopy_survey@2026-12-02.2 | jerusalem_artichoke / canopy_survey | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | ["sampling_indicator:height_cm@1.0.0 → height_cm"] |
| manual_jerusalem_artichoke_irrigation_daily@2026-12-02.1 | jerusalem_artichoke / irrigation_daily | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_jerusalem_artichoke_root_zone_temperature@2026-12-02.1 | jerusalem_artichoke / root_zone_temperature | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_jerusalem_artichoke_soil_testing@2026-12-02.2 | jerusalem_artichoke / soil_testing | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_jerusalem_artichoke_tuber_harvest@2026-12-02.2 | jerusalem_artichoke / tuber_harvest | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | ["sampling_indicator:tuber_count@1.0.0 → tuber_count","sampling_indicator:tuber_dry_mass_kg@1.0.0 → tuber_dry_mass_kg","sampling_indicator:tuber_fresh_mass_kg@1.0.0 → tuber_fresh_mass_kg"] |
| manual_leafy_vegetable_canopy_environment@2026-12-02.2 | leafy_vegetable / canopy_environment | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["sampling_indicator:canopy_air_co2_ppm@1.0.0 → canopy_air_co2_ppm","sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_leafy_vegetable_irrigation_daily@2026-12-02.1 | leafy_vegetable / irrigation_daily | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_leafy_vegetable_leafy_harvest@2026-12-02.1 | leafy_vegetable / leafy_harvest | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["sampling_indicator:marketable_leafy_crop_fresh_mass_kg@1.0.0 → marketable_fresh_mass_kg"] |
| manual_leafy_vegetable_plant_fresh_biomass@2026-12-02.1 | leafy_vegetable / plant_fresh_biomass | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["research_variable:leaf_fresh_mass@1.0.0 → leaf_fresh_mass"] |
| manual_leafy_vegetable_plant_growth_survey@2026-12-02.2 | leafy_vegetable / plant_growth_survey | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["research_variable:leaf_length@1.0.0 → leaf_length"] |
| manual_leafy_vegetable_root_zone_temperature@2026-12-02.1 | leafy_vegetable / root_zone_temperature | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_leafy_vegetable_soil_testing@2026-12-02.2 | leafy_vegetable / soil_testing | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_leafy_vegetable_substrate_water@2026-12-02.1 | leafy_vegetable / substrate_water | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | ["sampling_indicator:substrate_water_content_observed@1.0.0 → substrate_water_content_observed"] |
| manual_maize_aboveground_dry_biomass@2026-12-02.1 | maize / aboveground_dry_biomass | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_maize_canopy_environment@2026-12-02.2 | maize / canopy_environment | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_maize_canopy_survey@2026-12-02.2 | maize / canopy_survey | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point","sampling_indicator:height_cm@1.0.0 → height_cm","sampling_indicator:lai@1.1.0 → lai_point"] |
| manual_maize_grain_sample_testing@2026-12-02.2 | maize / grain_sample_testing | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:grain_moisture_fraction@1.0.0 → grain_moisture_fraction","sampling_indicator:threshed_grain_mass_kg@1.0.0 → threshed_grain_mass_kg"] |
| manual_maize_irrigation_daily@2026-12-02.1 | maize / irrigation_daily | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_maize_plant_growth_survey@2026-12-02.2 | maize / plant_growth_survey | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:ear_height_cm@1.0.0 → ear_height_cm"] |
| manual_maize_quadrat_reproductive_count@2026-12-02.1 | maize / quadrat_reproductive_count | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:ear_count@1.0.0 → ear_count"] |
| manual_maize_root_zone_temperature@2026-12-02.1 | maize / root_zone_temperature | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_maize_soil_testing@2026-12-02.2 | maize / soil_testing | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_medicinal_herb_canopy_environment@2026-12-02.2 | medicinal_herb / canopy_environment | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_medicinal_herb_canopy_survey@2026-12-02.2 | medicinal_herb / canopy_survey | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_medicinal_herb_irrigation_daily@2026-12-02.1 | medicinal_herb / irrigation_daily | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_medicinal_herb_medicinal_harvest@2026-12-02.2 | medicinal_herb / medicinal_harvest | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | ["sampling_indicator:organ_dry_mass_kg@1.0.0 → organ_dry_mass_kg","sampling_indicator:organ_fresh_mass_kg@1.0.0 → organ_fresh_mass_kg"] |
| manual_medicinal_herb_root_zone_temperature@2026-12-02.1 | medicinal_herb / root_zone_temperature | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_medicinal_herb_soil_testing@2026-12-02.2 | medicinal_herb / soil_testing | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_melilotoides_aboveground_dry_biomass@2026-12-02.1 | melilotoides / aboveground_dry_biomass | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_melilotoides_canopy_environment@2026-12-02.2 | melilotoides / canopy_environment | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_melilotoides_canopy_survey@2026-12-02.2 | melilotoides / canopy_survey | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_melilotoides_forage_sample_chain@2026-12-02.1 | melilotoides / forage_sample_chain | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | ["sampling_indicator:cut_dry_mass_kg@1.0.0 → cut_dry_mass_kg","sampling_indicator:cut_fresh_mass_kg@1.0.0 → cut_fresh_mass_kg"] |
| manual_melilotoides_irrigation_daily@2026-12-02.1 | melilotoides / irrigation_daily | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_melilotoides_root_zone_temperature@2026-12-02.1 | melilotoides / root_zone_temperature | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_melilotoides_soil_testing@2026-12-02.2 | melilotoides / soil_testing | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_mungbean_canopy_environment@2026-12-02.2 | mungbean / canopy_environment | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_mungbean_grain_sample_testing@2026-12-02.2 | mungbean / grain_sample_testing | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | ["sampling_indicator:hundred_seed_mass_g@1.0.0 → hundred_seed_mass_g","sampling_indicator:seed_moisture_fraction@1.0.0 → seed_moisture_fraction"] |
| manual_mungbean_irrigation_daily@2026-12-02.1 | mungbean / irrigation_daily | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_mungbean_plant_growth_survey@2026-12-02.2 | mungbean / plant_growth_survey | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | ["research_variable:plant_height@1.0.0 → plant_height","sampling_indicator:mature_pods_per_plant@1.0.0 → mature_pods_per_plant"] |
| manual_mungbean_pod_seed_count@2026-12-02.1 | mungbean / pod_seed_count | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | ["sampling_indicator:seeds_per_pod@1.0.0 → seeds_per_pod"] |
| manual_mungbean_root_zone_temperature@2026-12-02.1 | mungbean / root_zone_temperature | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_mungbean_soil_testing@2026-12-02.2 | mungbean / soil_testing | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_potato_aboveground_dry_biomass@2026-12-02.1 | potato / aboveground_dry_biomass | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_potato_canopy_environment@2026-12-02.2 | potato / canopy_environment | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_potato_canopy_survey@2026-12-02.2 | potato / canopy_survey | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point","sampling_indicator:lai@1.1.0 → lai_point"] |
| manual_potato_irrigation_daily@2026-12-02.1 | potato / irrigation_daily | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_potato_root_zone_temperature@2026-12-02.1 | potato / root_zone_temperature | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_potato_soil_testing@2026-12-02.2 | potato / soil_testing | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_potato_tuber_harvest@2026-12-02.2 | potato / tuber_harvest | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | ["sampling_indicator:tuber_count@1.0.0 → tuber_count","sampling_indicator:tuber_dm_kg_ha@1.1.0 → tuber_dm_kg_ha_quadrat","sampling_indicator:tuber_fresh_mass_kg@1.0.0 → tuber_fresh_mass_kg","sampling_indicator:tuber_sample_dry_mass_g@1.0.0 → tuber_sample_dry_mass_g","sampling_indicator:tuber_sample_fresh_mass_g@1.0.0 → tuber_sample_fresh_mass_g"] |
| manual_rapeseed_aboveground_dry_biomass@2026-12-02.1 | rapeseed / aboveground_dry_biomass | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_rapeseed_canopy_environment@2026-12-02.2 | rapeseed / canopy_environment | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_rapeseed_canopy_survey@2026-12-02.2 | rapeseed / canopy_survey | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:height_cm@1.0.0 → height_cm"] |
| manual_rapeseed_grain_sample_testing@2026-12-02.2 | rapeseed / grain_sample_testing | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:seed_moisture_fraction@1.0.0 → seed_moisture_fraction","sampling_indicator:thousand_seed_mass_g@1.0.0 → thousand_seed_mass_g"] |
| manual_rapeseed_irrigation_daily@2026-12-02.1 | rapeseed / irrigation_daily | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_rapeseed_plant_growth_survey@2026-12-02.2 | rapeseed / plant_growth_survey | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:silique_count@1.0.0 → silique_count"] |
| manual_rapeseed_pod_seed_count@2026-12-02.1 | rapeseed / pod_seed_count | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:seeds_per_silique@1.0.0 → seeds_per_silique"] |
| manual_rapeseed_root_zone_temperature@2026-12-02.1 | rapeseed / root_zone_temperature | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_rapeseed_soil_testing@2026-12-02.2 | rapeseed / soil_testing | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_rice_aboveground_dry_biomass@2026-12-02.1 | rice / aboveground_dry_biomass | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_rice_canopy_environment@2026-12-02.2 | rice / canopy_environment | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_rice_canopy_survey@2026-12-02.2 | rice / canopy_survey | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:lai@1.1.0 → lai_point"] |
| manual_rice_grain_sample_testing@2026-12-02.2 | rice / grain_sample_testing | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:filled_grain_fraction@1.0.0 → filled_grain_fraction","sampling_indicator:grain_mass_kg@1.0.0 → grain_mass_kg"] |
| manual_rice_irrigation_daily@2026-12-02.1 | rice / irrigation_daily | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_rice_plant_growth_survey@2026-12-02.2 | rice / plant_growth_survey | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["research_variable:plant_height@1.0.0 → plant_height"] |
| manual_rice_quadrat_reproductive_count@2026-12-02.1 | rice / quadrat_reproductive_count | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:fertile_panicle_count@1.0.0 → fertile_panicle_count"] |
| manual_rice_root_zone_temperature@2026-12-02.1 | rice / root_zone_temperature | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_rice_soil_testing@2026-12-02.2 | rice / soil_testing | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_rice_spike_grain_count@2026-12-02.1 | rice / spike_grain_count | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | ["sampling_indicator:grains_per_panicle@1.0.0 → grains_per_panicle"] |
| manual_seed_onion_bulb_fresh@2026-12-02.1 | seed_onion / bulb_fresh | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | ["sampling_indicator:bulb_fresh_mass_kg@1.0.0 → bulb_fresh_mass_kg"] |
| manual_seed_onion_canopy_environment@2026-12-02.2 | seed_onion / canopy_environment | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_seed_onion_canopy_survey@2026-12-02.2 | seed_onion / canopy_survey | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_seed_onion_irrigation_daily@2026-12-02.1 | seed_onion / irrigation_daily | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_seed_onion_plant_growth_survey@2026-12-02.2 | seed_onion / plant_growth_survey | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | ["sampling_indicator:bulb_diameter_mm@1.0.0 → bulb_diameter_mm","sampling_indicator:leaf_count@1.0.0 → leaf_count"] |
| manual_seed_onion_root_zone_temperature@2026-12-02.1 | seed_onion / root_zone_temperature | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_seed_onion_soil_testing@2026-12-02.2 | seed_onion / soil_testing | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_soybean_aboveground_dry_biomass@2026-12-02.1 | soybean / aboveground_dry_biomass | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_soybean_canopy_environment@2026-12-02.2 | soybean / canopy_environment | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_soybean_canopy_survey@2026-12-02.2 | soybean / canopy_survey | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:lai@1.1.0 → lai_point"] |
| manual_soybean_grain_sample_testing@2026-12-02.2 | soybean / grain_sample_testing | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:hundred_seed_mass_g@1.0.0 → hundred_seed_mass_g","sampling_indicator:seed_moisture_fraction@1.0.0 → seed_moisture_fraction"] |
| manual_soybean_irrigation_daily@2026-12-02.1 | soybean / irrigation_daily | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_soybean_plant_growth_survey@2026-12-02.2 | soybean / plant_growth_survey | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["research_variable:plant_height@1.0.0 → plant_height","sampling_indicator:pods_per_plant@1.0.0 → pods_per_plant"] |
| manual_soybean_pod_seed_count@2026-12-02.1 | soybean / pod_seed_count | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:seeds_per_pod@1.0.0 → seeds_per_pod"] |
| manual_soybean_root_zone_temperature@2026-12-02.1 | soybean / root_zone_temperature | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_soybean_soil_testing@2026-12-02.2 | soybean / soil_testing | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_sugarbeet_aboveground_dry_biomass@2026-12-02.1 | sugarbeet / aboveground_dry_biomass | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_sugarbeet_canopy_environment@2026-12-02.2 | sugarbeet / canopy_environment | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_sugarbeet_canopy_survey@2026-12-02.2 | sugarbeet / canopy_survey | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point","sampling_indicator:lai@1.1.0 → lai_point"] |
| manual_sugarbeet_irrigation_daily@2026-12-02.1 | sugarbeet / irrigation_daily | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_sugarbeet_root_zone_temperature@2026-12-02.1 | sugarbeet / root_zone_temperature | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_sugarbeet_soil_testing@2026-12-02.2 | sugarbeet / soil_testing | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_sugarbeet_storage_root_harvest@2026-12-02.2 | sugarbeet / storage_root_harvest | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | ["sampling_indicator:root_sample_dry_mass_g@1.0.0 → root_sample_dry_mass_g","sampling_indicator:root_sample_dry_matter_fraction@1.0.0 → root_sample_dry_matter_fraction","sampling_indicator:root_sample_fresh_mass_g@1.0.0 → root_sample_fresh_mass_g","sampling_indicator:soluble_solids_brix@1.0.0 → soluble_solids_brix","sampling_indicator:storage_root_dry_mass_kg@1.0.0 → storage_root_dry_mass_kg","sampling_indicator:storage_root_fresh_mass_kg@1.0.0 → storage_root_fresh_mass_kg"] |
| manual_sunflower_aboveground_dry_biomass@2026-12-02.1 | sunflower / aboveground_dry_biomass | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_sunflower_canopy_environment@2026-12-02.2 | sunflower / canopy_environment | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_sunflower_canopy_survey@2026-12-02.2 | sunflower / canopy_survey | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:height_cm@1.0.0 → height_cm"] |
| manual_sunflower_grain_sample_testing@2026-12-02.2 | sunflower / grain_sample_testing | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:achene_moisture_fraction@1.0.0 → achene_moisture_fraction","sampling_indicator:filled_achene_fraction@1.0.0 → filled_achene_fraction","sampling_indicator:threshed_achene_mass_kg@1.0.0 → threshed_achene_mass_kg"] |
| manual_sunflower_irrigation_daily@2026-12-02.1 | sunflower / irrigation_daily | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_sunflower_plant_growth_survey@2026-12-02.2 | sunflower / plant_growth_survey | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:head_diameter_cm@1.0.0 → head_diameter_cm"] |
| manual_sunflower_root_zone_temperature@2026-12-02.1 | sunflower / root_zone_temperature | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_sunflower_soil_testing@2026-12-02.2 | sunflower / soil_testing | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_sweetpotato_aboveground_dry_biomass@2026-12-02.1 | sweetpotato / aboveground_dry_biomass | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_sweetpotato_canopy_environment@2026-12-02.2 | sweetpotato / canopy_environment | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_sweetpotato_canopy_survey@2026-12-02.2 | sweetpotato / canopy_survey | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_sweetpotato_irrigation_daily@2026-12-02.1 | sweetpotato / irrigation_daily | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_sweetpotato_plant_growth_survey@2026-12-02.2 | sweetpotato / plant_growth_survey | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:main_vine_length_cm@1.0.0 → main_vine_length_cm"] |
| manual_sweetpotato_root_zone_temperature@2026-12-02.1 | sweetpotato / root_zone_temperature | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_sweetpotato_soil_testing@2026-12-02.2 | sweetpotato / soil_testing | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_sweetpotato_storage_root_harvest@2026-12-02.2 | sweetpotato / storage_root_harvest | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | ["sampling_indicator:marketable_storage_root_count@1.0.0 → marketable_storage_root_count","sampling_indicator:marketable_storage_root_fresh_mass_kg@1.0.0 → marketable_storage_root_fresh_mass_kg","sampling_indicator:other_storage_root_count@1.0.0 → other_storage_root_count","sampling_indicator:other_storage_root_fresh_mass_kg@1.0.0 → other_storage_root_fresh_mass_kg","sampling_indicator:storage_root_dry_matter_fraction@1.0.0 → storage_root_dry_matter_fraction"] |
| manual_tobacco_canopy_environment@2026-12-02.2 | tobacco / canopy_environment | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_tobacco_irrigation_daily@2026-12-02.1 | tobacco / irrigation_daily | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_tobacco_plant_fresh_biomass@2026-12-02.1 | tobacco / plant_fresh_biomass | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | ["research_variable:leaf_fresh_mass@1.0.0 → leaf_fresh_mass"] |
| manual_tobacco_plant_growth_survey@2026-12-02.2 | tobacco / plant_growth_survey | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | ["research_variable:leaf_length@1.0.0 → leaf_length","research_variable:leaf_width@1.0.0 → leaf_width","sampling_indicator:leaf_position@1.0.0 → leaf_position"] |
| manual_tobacco_root_zone_temperature@2026-12-02.1 | tobacco / root_zone_temperature | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_tobacco_soil_testing@2026-12-02.2 | tobacco / soil_testing | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_tobacco_tobacco_curing@2026-12-02.1 | tobacco / tobacco_curing | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | ["sampling_indicator:cured_leaf_mass_kg@1.0.0 → cured_leaf_mass_kg"] |
| manual_tomato_canopy_environment@2026-12-02.2 | tomato / canopy_environment | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["sampling_indicator:canopy_air_co2_ppm@1.0.0 → canopy_air_co2_ppm","sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_tomato_fruit_harvest@2026-12-02.1 | tomato / fruit_harvest | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["sampling_indicator:marketable_fruit_count@1.0.0 → marketable_fruit_count","sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0 → marketable_fruit_fresh_mass_kg"] |
| manual_tomato_fruit_period_yield@2026-12-02.1 | tomato / fruit_period_yield | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["research_variable:marketable_fruit_yield@1.0.0 → marketable_fruit_yield"] |
| manual_tomato_irrigation_daily@2026-12-02.1 | tomato / irrigation_daily | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_tomato_plant_fresh_biomass@2026-12-02.1 | tomato / plant_fresh_biomass | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["research_variable:stem_fresh_mass@1.0.0 → stem_fresh_mass","research_variable:stem_leaf_fresh_mass@1.0.0 → stem_leaf_fresh_mass"] |
| manual_tomato_plant_growth_survey@2026-12-02.2 | tomato / plant_growth_survey | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["research_variable:stem_diameter@1.0.0 → stem_diameter","sampling_indicator:fruit_set_count@1.0.0 → fruit_set_count","sampling_indicator:fruit_truss_count@1.0.0 → fruit_truss_count"] |
| manual_tomato_plant_leaf_area@2026-12-02.1 | tomato / plant_leaf_area | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["research_variable:plant_leaf_area@1.0.0 → plant_leaf_area"] |
| manual_tomato_root_zone_temperature@2026-12-02.1 | tomato / root_zone_temperature | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_tomato_soil_testing@2026-12-02.2 | tomato / soil_testing | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_tomato_substrate_water@2026-12-02.1 | tomato / substrate_water | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | ["sampling_indicator:substrate_water_content_observed@1.0.0 → substrate_water_content_observed"] |
| manual_watermelon_canopy_environment@2026-12-02.2 | watermelon / canopy_environment | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:canopy_air_co2_ppm@1.0.0 → canopy_air_co2_ppm","sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_watermelon_canopy_survey@2026-12-02.2 | watermelon / canopy_survey | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:canopy_cover@1.1.0 → canopy_cover_point"] |
| manual_watermelon_fruit_harvest@2026-12-02.1 | watermelon / fruit_harvest | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:ripe_fruit_fresh_mass_kg@1.0.0 → ripe_fruit_fresh_mass_kg"] |
| manual_watermelon_fruit_period_yield@2026-12-02.1 | watermelon / fruit_period_yield | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["research_variable:marketable_fruit_yield@1.0.0 → marketable_fruit_yield"] |
| manual_watermelon_irrigation_daily@2026-12-02.1 | watermelon / irrigation_daily | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_watermelon_plant_growth_survey@2026-12-02.2 | watermelon / plant_growth_survey | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:fruit_count_per_plant@1.0.0 → fruit_count_per_plant"] |
| manual_watermelon_root_zone_temperature@2026-12-02.1 | watermelon / root_zone_temperature | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_watermelon_soil_testing@2026-12-02.2 | watermelon / soil_testing | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_watermelon_substrate_water@2026-12-02.1 | watermelon / substrate_water | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ["sampling_indicator:substrate_water_content_observed@1.0.0 → substrate_water_content_observed"] |
| manual_wheat_aboveground_dry_biomass@2026-12-02.1 | wheat / aboveground_dry_biomass | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:agb_kg_ha@1.1.0 → agb_kg_ha_quadrat"] |
| manual_wheat_canopy_environment@2026-12-02.2 | wheat / canopy_environment | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:canopy_ppfd_observed@1.0.0 → canopy_ppfd_observed"] |
| manual_wheat_canopy_survey@2026-12-02.2 | wheat / canopy_survey | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:height_cm@1.0.0 → height_cm","sampling_indicator:lai@1.1.0 → lai_point"] |
| manual_wheat_grain_sample_testing@2026-12-02.2 | wheat / grain_sample_testing | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:grain_moisture_fraction@1.0.0 → grain_moisture_fraction","sampling_indicator:thousand_grain_mass_g@1.0.0 → thousand_grain_mass_g"] |
| manual_wheat_irrigation_daily@2026-12-02.1 | wheat / irrigation_daily | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:irrigation_depth_daily@1.0.0 → irrigation_depth_daily"] |
| manual_wheat_quadrat_reproductive_count@2026-12-02.1 | wheat / quadrat_reproductive_count | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:fertile_spikes_per_m2@1.0.0 → fertile_spikes_per_m2"] |
| manual_wheat_root_zone_temperature@2026-12-02.1 | wheat / root_zone_temperature | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:root_zone_temperature_10cm@1.0.0 → root_zone_temperature_10cm"] |
| manual_wheat_soil_testing@2026-12-02.2 | wheat / soil_testing | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 → soil_exchangeable_k_0_20cm","sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 → soil_nitrate_n_0_20cm","sampling_indicator:soil_olsen_p_0_20cm@1.0.0 → soil_olsen_p_0_20cm"] |
| manual_wheat_spike_grain_count@2026-12-02.1 | wheat / spike_grain_count | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | ["sampling_indicator:grains_per_spike@1.0.0 → grains_per_spike"] |
| third_party_satellite@2026-11-24.draft.1 | None / satellite | third_party_satellite@2026-11-24.draft.1 / third_party_satellite@2026-11-25.draft.3 | ["variable_source:sentinel2_evi2_neighborhood@1.0.0 → sentinel2_evi2_neighborhood","variable_source:sentinel2_gndvi_neighborhood@1.0.0 → sentinel2_gndvi_neighborhood","variable_source:sentinel2_ndmi_neighborhood@1.0.0 → sentinel2_ndmi_neighborhood","variable_source:sentinel2_ndre_neighborhood@1.0.0 → sentinel2_ndre_neighborhood","variable_source:sentinel2_ndvi_neighborhood@1.0.0 → sentinel2_ndvi_neighborhood","variable_source:sentinel2_savi_neighborhood@1.0.0 → sentinel2_savi_neighborhood"] |
| third_party_soil@2026-11-24.draft.1 | None / soil | third_party_soil@2026-11-24.draft.1 / third_party_soil@2026-11-24.draft.2 | ["variable_source:soil_bdod@1.0.0 → soil_bdod","variable_source:soil_cec@1.0.0 → soil_cec","variable_source:soil_cfvo@1.0.0 → soil_cfvo","variable_source:soil_clay@1.0.0 → soil_clay","variable_source:soil_phh2o@1.0.0 → soil_phh2o","variable_source:soil_sand@1.0.0 → soil_sand","variable_source:soil_silt@1.0.0 → soil_silt","variable_source:soil_soc@1.0.0 → soil_soc","variable_source:soil_wv0010@1.0.0 → soil_wv0010","variable_source:soil_wv0033@1.0.0 → soil_wv0033","variable_source:soil_wv1500@1.0.0 → soil_wv1500"] |
| third_party_weather@2026-11-24.draft.1 | None / weather | third_party_weather@2026-11-24.draft.1 / third_party_weather@2026-11-25.draft.3 | ["variable_source:daylight_duration_daily@1.0.0 → daylight_duration_daily","variable_source:precipitation_daily@1.0.0 → precipitation_daily","variable_source:reference_et0_daily@1.0.0 → reference_et0_daily","variable_source:relative_humidity_mean_daily@1.0.0 → relative_humidity_mean_daily","variable_source:soil_moisture_7_28cm_daily@1.0.0 → soil_moisture_7_28cm_daily","variable_source:soil_temperature_0_7cm_daily@1.0.0 → soil_temperature_0_7cm_daily","variable_source:solar_radiation_daily@1.0.0 → solar_radiation_daily","variable_source:temperature_maximum_daily@1.0.0 → temperature_maximum_daily","variable_source:temperature_mean_daily@1.0.0 → temperature_mean_daily","variable_source:temperature_minimum_daily@1.0.0 → temperature_minimum_daily","variable_source:vapour_pressure_daily@1.0.0 → vapour_pressure_daily","variable_source:vpd_maximum_daily@1.0.0 → vpd_maximum_daily","variable_source:wind_speed_2m_daily@1.0.0 → wind_speed_2m_daily"] |


每个mapping保存parent_contract_sha256和完整准确来源版本/摘要，生成时与379条旧资格及人工表单摘要逐条核对。这个核对仅证明父合同未漂移；新目录/新物理归档的行为准入须另有实际验收。自动项原item版本不变，30批准字段按原取数合同落地，内部卫星字段不开放为新输入。
