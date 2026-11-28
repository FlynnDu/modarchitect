-- 业务采集表单 · PostgreSQL 建表脚本
-- 来源：crop-collection-business-forms-20261124.drawdb.json 与同名业务表单配置。
-- 范围：29 张按作物分表的人工观测、第三方指标与快照、第三方表单结果关联。
-- 与同名 drawDB 的 32 张表对应。采集点是否必填由实际观测尺度决定。
--
-- 适用于初始化独立的 business_collection_draft 模式。正式迁移前核对目标模式与业务授权。
-- 本脚本对地块、点位、种植季、MLGrowth 品种及任务保存业务引用。
-- 这些主档由其他服务持有，写入端核验企业归属及其关联关系；本脚本只声明库内外键。
-- 单位由字段合同或指标字典定义。未知值保留 NULL，实际观测到的零值写 0。

BEGIN;

CREATE SCHEMA business_collection_draft;
COMMENT ON SCHEMA business_collection_draft IS '业务采集表单建表草案，涵盖人工采集和第三方平台采集。';
SET LOCAL search_path = business_collection_draft, pg_catalog;

CREATE DOMAIN entity_ref AS text
    CHECK (btrim(VALUE) <> '' AND octet_length(VALUE) <= 128);
CREATE DOMAIN sha256_hex AS text CHECK (VALUE ~ '^[0-9a-f]{64}$');
CREATE DOMAIN finite_value AS numeric
    CHECK (VALUE > '-Infinity'::numeric AND VALUE < 'Infinity'::numeric);
CREATE DOMAIN nonnegative_value AS finite_value CHECK (VALUE >= 0);
CREATE DOMAIN positive_value AS finite_value CHECK (VALUE > 0);
CREATE DOMAIN fraction_value AS finite_value CHECK (VALUE BETWEEN 0 AND 1);
CREATE DOMAIN sample_count AS integer CHECK (VALUE >= 0);
CREATE DOMAIN jsonb_object AS jsonb CHECK (jsonb_typeof(VALUE) = 'object');

COMMENT ON DOMAIN entity_ref IS '稳定业务引用，去除空白后非空，最长 128 字节。';
COMMENT ON DOMAIN sha256_hex IS 'SHA-256 摘要，64 个小写十六进制字符。';
COMMENT ON DOMAIN finite_value IS '有限数值，保留小数，拒绝 NaN 和无穷值。';
COMMENT ON DOMAIN nonnegative_value IS '允许零的有限非负量。';
COMMENT ON DOMAIN positive_value IS '大于零的有限量，例如采样有效面积。';
COMMENT ON DOMAIN fraction_value IS '0 至 1 的比例值，例如 25% 存 0.25。';
COMMENT ON DOMAIN sample_count IS '非负整数计数。';
COMMENT ON DOMAIN jsonb_object IS '结构化 JSON 对象。';

-- 公共列模板只用于建表，提交事务后自动清除。29 张作物表均独立保存数据。
-- LIKE INCLUDING ALL 复用字段、默认值、生成列、约束、索引和列注释。
-- 业务日期与作物代码由数据库生成；地块、采集点和品种由业务记录提供。
CREATE TEMP TABLE manual_obs_columns (
    resource_scope_id uuid NOT NULL,
    record_id uuid NOT NULL,
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    previous_revision integer GENERATED ALWAYS AS (nullif(revision - 1, 0)) STORED,
    task_id uuid NOT NULL,
    collection_kind text GENERATED ALWAYS AS ('manual'::text) STORED,
    field_ref entity_ref NOT NULL,
    point_ref entity_ref,
    season_ref entity_ref NOT NULL,
    sample_kind text NOT NULL CHECK (sample_kind IN ('point', 'plant', 'quadrat', 'field_season')),
    sample_ref entity_ref NOT NULL,
    variety_no entity_ref NOT NULL,
    observed_at timestamptz NOT NULL CHECK (isfinite(observed_at)),
    business_date date GENERATED ALWAYS AS
        ((observed_at AT TIME ZONE 'Asia/Shanghai')::date) STORED NOT NULL,
    procedure_code entity_ref NOT NULL,
    procedure_version entity_ref NOT NULL,
    observed_by_ref entity_ref NOT NULL,
    quality_status text NOT NULL DEFAULT 'pending'
        CHECK (quality_status IN ('pending', 'accepted', 'rejected')),
    stage_code entity_ref,
    harvest_batch_ref entity_ref,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((sample_kind = 'field_season') = (point_ref IS NULL)),
    CHECK (sample_kind <> 'field_season' OR sample_ref = season_ref),
    CHECK (sample_kind <> 'point' OR sample_ref = point_ref),
    PRIMARY KEY (resource_scope_id, record_id, revision)
) ON COMMIT DROP;

CREATE INDEX ON pg_temp.manual_obs_columns (resource_scope_id, field_ref, point_ref, business_date);
CREATE INDEX ON pg_temp.manual_obs_columns (task_id);

COMMENT ON COLUMN pg_temp.manual_obs_columns.resource_scope_id IS '企业资源范围 ID，从可信身份获取。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.record_id IS '稳定的观测记录 ID。同一天多次独立观测各有不同 ID。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.revision IS '记录修订号，从 1 开始。更正沿用 record_id 并增加修订号。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.previous_revision IS '前一修订号，由数据库生成。首个版本为空；外键要求前一修订存在。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.task_id IS '业务采集任务 ID，由写入服务核实任务归属及采样对象。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.collection_kind IS '人工采集，固定为 manual，由数据库生成。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.field_ref IS '必填，企业有权使用的地块稳定标识。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.point_ref IS '点位、单株和样方必须填写真实采集点。地块种植季观测无采集点，保持空值。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.season_ref IS '写入服务根据地块、作物、品种和日期解析的种植季标识。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.sample_kind IS '科学观测尺度：采集点、单株、样方或地块种植季。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.sample_ref IS '实际被测对象。点位等于 point_ref，地块种植季等于 season_ref，其他尺度用对应样本标识。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.variety_no IS '必填，MLGrowth 作物品种唯一编号。写入服务核对品种所属作物及适用种植季。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.observed_at IS '实际测量时刻，保存为带时区时间戳。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.business_date IS '必填，北京时间业务日。由 observed_at 生成，业务提交的日期须在写入前核对一致。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.procedure_code IS '适用的采样与测量规程编号。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.procedure_version IS '采集时采用的规程版本，供审计与旧记录解释。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.observed_by_ref IS '执行现场测量的人员标识，从受权任务或操作者身份取得。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.quality_status IS '观测复核状态：pending 待检查、accepted 合格、rejected 拒绝。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.stage_code IS '采用的作物生育阶段代码。阶段判据由适用的农艺规程定义。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.harvest_batch_ref IS '采收或刈割批次标识，按作物和实际规程填写。';
COMMENT ON COLUMN pg_temp.manual_obs_columns.recorded_at IS '数据库接收此记录修订的时间。';

-- 苜蓿茎叶与刈割 · alfalfa
CREATE TABLE manual_obs_alfalfa (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('alfalfa'::text) STORED NOT NULL,
    cut_date date,
    stubble_height_cm nonnegative_value,
    cut_fresh_mass_kg nonnegative_value,
    dry_matter_fraction fraction_value,
    dry_matter_yield_kg_ha nonnegative_value,
    agb_kg_ha nonnegative_value,
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_alfalfa
);
COMMENT ON TABLE manual_obs_alfalfa IS '苜蓿茎叶与刈割。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_alfalfa.crop_code IS '必填，由表固定为 alfalfa（苜蓿），数据库生成。';
COMMENT ON COLUMN manual_obs_alfalfa.cut_date IS '刈割日期。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_alfalfa.stubble_height_cm IS '留茬高度，单位 cm。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_alfalfa.cut_fresh_mass_kg IS '刈割鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_alfalfa.dry_matter_fraction IS '干物质质量分数，单位 比例，0–1。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_alfalfa.dry_matter_yield_kg_ha IS '干物质产量，单位 kg/ha。观测尺度：样方。由已批准的规程生成，表单只读展示。';
COMMENT ON COLUMN manual_obs_alfalfa.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';

-- 苍术植株与根茎 · atractylodes
CREATE TABLE manual_obs_atractylodes (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('atractylodes'::text) STORED NOT NULL,
    scientific_name text,
    rhizome_fresh_mass_kg nonnegative_value,
    rhizome_dry_mass_kg nonnegative_value,
    drying_batch_ref entity_ref,
    canopy_cover fraction_value,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_atractylodes
);
COMMENT ON TABLE manual_obs_atractylodes IS '苍术植株与根茎。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_atractylodes.crop_code IS '必填，由表固定为 atractylodes（苍术），数据库生成。';
COMMENT ON COLUMN manual_obs_atractylodes.scientific_name IS '实际物种学名。观测尺度：点位、单株、样方、地块种植季。';
COMMENT ON COLUMN manual_obs_atractylodes.rhizome_fresh_mass_kg IS '根茎鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_atractylodes.rhizome_dry_mass_kg IS '根茎干重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_atractylodes.drying_batch_ref IS '干燥批次编号。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_atractylodes.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';

-- 大麦植株与穗粒 · barley
CREATE TABLE manual_obs_barley (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('barley'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    agb_kg_ha nonnegative_value,
    fertile_spikes_per_m2 nonnegative_value,
    grains_per_spike sample_count,
    thousand_grain_mass_g nonnegative_value,
    grain_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_barley
);
COMMENT ON TABLE manual_obs_barley IS '大麦植株与穗粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_barley.crop_code IS '必填，由表固定为 barley（大麦），数据库生成。';
COMMENT ON COLUMN manual_obs_barley.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_barley.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_barley.fertile_spikes_per_m2 IS '每平方米有效穗数，单位 个/m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_barley.grains_per_spike IS '每穗粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_barley.thousand_grain_mass_g IS '千粒重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_barley.grain_moisture_fraction IS '籽粒含水率，单位 比例，0–1。观测尺度：样方。';

-- 木薯植株与块根 · cassava
CREATE TABLE manual_obs_cassava (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cassava'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    canopy_cover fraction_value,
    storage_root_count sample_count,
    storage_root_fresh_mass_kg nonnegative_value,
    dry_matter_fraction fraction_value,
    sampled_area_m2 positive_value,
    storage_root_yield_kg_ha nonnegative_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cassava
);
COMMENT ON TABLE manual_obs_cassava IS '木薯植株与块根。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_cassava.crop_code IS '必填，由表固定为 cassava（木薯），数据库生成。';
COMMENT ON COLUMN manual_obs_cassava.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_cassava.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_cassava.storage_root_count IS '样方块根数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cassava.storage_root_fresh_mass_kg IS '样方块根鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cassava.dry_matter_fraction IS '干物质质量分数，单位 比例，0–1。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cassava.sampled_area_m2 IS '有效采样面积，单位 m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cassava.storage_root_yield_kg_ha IS '块根产量，单位 kg/ha。观测尺度：样方。由已批准的规程生成，表单只读展示。';

-- 蓖麻植株与蒴果籽实 · castor
CREATE TABLE manual_obs_castor (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('castor'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    raceme_order sample_count,
    capsule_count sample_count,
    threshed_seed_mass_kg nonnegative_value,
    seed_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_castor
);
COMMENT ON TABLE manual_obs_castor IS '蓖麻植株与蒴果籽实。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_castor.crop_code IS '必填，由表固定为 castor（蓖麻），数据库生成。';
COMMENT ON COLUMN manual_obs_castor.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_castor.raceme_order IS '果穗层次，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_castor.capsule_count IS '蒴果数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_castor.threshed_seed_mass_kg IS '脱粒后种子重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_castor.seed_moisture_fraction IS '籽粒含水率，单位 比例，0–1。观测尺度：样方。';

-- 棉花植株与棉铃 · cotton
CREATE TABLE manual_obs_cotton (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cotton'::text) STORED NOT NULL,
    plant_height nonnegative_value,
    fruiting_branch_count sample_count,
    boll_count sample_count,
    open_boll_fraction fraction_value,
    seed_cotton_mass_kg nonnegative_value,
    lint_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cotton
);
COMMENT ON TABLE manual_obs_cotton IS '棉花植株与棉铃。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_cotton.crop_code IS '必填，由表固定为 cotton（棉花），数据库生成。';
COMMENT ON COLUMN manual_obs_cotton.plant_height IS '单株株高，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cotton.fruiting_branch_count IS '单株果枝数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cotton.boll_count IS '单株棉铃数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cotton.open_boll_fraction IS '吐絮比例，单位 比例，0–1。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cotton.seed_cotton_mass_kg IS '籽棉质量，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cotton.lint_mass_kg IS '皮棉质量，单位 kg。观测尺度：样方。';

-- 豇豆植株与豆荚 · cowpea
CREATE TABLE manual_obs_cowpea (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cowpea'::text) STORED NOT NULL,
    plant_height nonnegative_value,
    production_use entity_ref,
    marketable_pod_count sample_count,
    pod_length_cm nonnegative_value,
    marketable_pod_fresh_mass_kg nonnegative_value,
    seeds_per_pod sample_count,
    threshed_seed_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cowpea
);
COMMENT ON TABLE manual_obs_cowpea IS '豇豆植株与豆荚。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_cowpea.crop_code IS '必填，由表固定为 cowpea（豇豆），数据库生成。';
COMMENT ON COLUMN manual_obs_cowpea.plant_height IS '单株株高，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cowpea.production_use IS '生产用途。观测尺度：单株、样方。';
COMMENT ON COLUMN manual_obs_cowpea.marketable_pod_count IS '商品鲜荚数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cowpea.pod_length_cm IS '豆荚长度，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cowpea.marketable_pod_fresh_mass_kg IS '商品鲜荚重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cowpea.seeds_per_pod IS '每荚粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cowpea.threshed_seed_mass_kg IS '脱粒后种子重，单位 kg。观测尺度：样方。';

-- 黄瓜植株与商品果 · cucumber
CREATE TABLE manual_obs_cucumber (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cucumber'::text) STORED NOT NULL,
    main_vine_length_cm nonnegative_value,
    node_position sample_count,
    internode_length nonnegative_value,
    marketable_fruit_count sample_count,
    fruit_length_cm nonnegative_value,
    marketable_fruit_fresh_mass_kg nonnegative_value,
    marketable_fruit_yield nonnegative_value,
    grade_code entity_ref,
    CHECK (internode_length IS NULL OR sample_kind = 'plant'),
    CHECK (marketable_fruit_yield IS NULL OR sample_kind = 'quadrat'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cucumber
);
COMMENT ON TABLE manual_obs_cucumber IS '黄瓜植株与商品果。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_cucumber.crop_code IS '必填，由表固定为 cucumber（黄瓜），数据库生成。';
COMMENT ON COLUMN manual_obs_cucumber.main_vine_length_cm IS '主蔓长度，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cucumber.node_position IS '节位，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cucumber.internode_length IS '单株节间长度，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cucumber.marketable_fruit_count IS '商品果数量，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cucumber.fruit_length_cm IS '果长，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_cucumber.marketable_fruit_fresh_mass_kg IS '商品果鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cucumber.marketable_fruit_yield IS '样方商品果产量，单位 kg/m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_cucumber.grade_code IS '商品等级编码。观测尺度：样方。';

-- 蚕豆植株与荚粒 · fababean
CREATE TABLE manual_obs_fababean (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('fababean'::text) STORED NOT NULL,
    plant_height nonnegative_value,
    production_use entity_ref,
    pods_per_plant sample_count,
    seeds_per_pod sample_count,
    seed_fresh_mass_kg nonnegative_value,
    seed_dry_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_fababean
);
COMMENT ON TABLE manual_obs_fababean IS '蚕豆植株与荚粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_fababean.crop_code IS '必填，由表固定为 fababean（蚕豆），数据库生成。';
COMMENT ON COLUMN manual_obs_fababean.plant_height IS '单株株高，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_fababean.production_use IS '生产用途。观测尺度：单株、样方。';
COMMENT ON COLUMN manual_obs_fababean.pods_per_plant IS '每株豆荚数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_fababean.seeds_per_pod IS '每荚粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_fababean.seed_fresh_mass_kg IS '鲜籽质量，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_fababean.seed_dry_mass_kg IS '干籽质量，单位 kg。观测尺度：样方。';

-- 牧草群落与刈割 · forage
CREATE TABLE manual_obs_forage (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('forage'::text) STORED NOT NULL,
    botanical_composition jsonb_object,
    canopy_cover fraction_value,
    cut_date date,
    cut_fresh_mass_kg nonnegative_value,
    cut_dry_mass_kg nonnegative_value,
    agb_kg_ha nonnegative_value,
    CHECK (num_nonnulls(canopy_cover, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_forage
);
COMMENT ON TABLE manual_obs_forage IS '牧草群落与刈割。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_forage.crop_code IS '必填，由表固定为 forage（牧草），数据库生成。';
COMMENT ON COLUMN manual_obs_forage.botanical_composition IS '牧草物种组成。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_forage.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_forage.cut_date IS '刈割日期。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_forage.cut_fresh_mass_kg IS '刈割鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_forage.cut_dry_mass_kg IS '刈割样品干重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_forage.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';

-- 花生植株与荚果 · groundnut
CREATE TABLE manual_obs_groundnut (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('groundnut'::text) STORED NOT NULL,
    canopy_cover fraction_value,
    mature_pod_count sample_count,
    dry_pod_mass_kg nonnegative_value,
    shelled_kernel_mass_kg nonnegative_value,
    sampled_area_m2 positive_value,
    pod_yield_kg_ha nonnegative_value,
    shelling_fraction fraction_value,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_groundnut
);
COMMENT ON TABLE manual_obs_groundnut IS '花生植株与荚果。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_groundnut.crop_code IS '必填，由表固定为 groundnut（花生），数据库生成。';
COMMENT ON COLUMN manual_obs_groundnut.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_groundnut.mature_pod_count IS '成熟荚果数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_groundnut.dry_pod_mass_kg IS '干荚重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_groundnut.shelled_kernel_mass_kg IS '脱壳籽仁质量，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_groundnut.sampled_area_m2 IS '有效采样面积，单位 m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_groundnut.pod_yield_kg_ha IS '荚果产量，单位 kg/ha。观测尺度：样方。由已批准的规程生成，表单只读展示。';
COMMENT ON COLUMN manual_obs_groundnut.shelling_fraction IS '出仁率，单位 比例，0–1。观测尺度：样方。由已批准的规程生成，表单只读展示。';

-- 菊芋植株与块茎 · jerusalem_artichoke
CREATE TABLE manual_obs_jerusalem_artichoke (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('jerusalem_artichoke'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    tuber_count sample_count,
    tuber_fresh_mass_kg nonnegative_value,
    tuber_dry_mass_kg nonnegative_value,
    sampled_area_m2 positive_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_jerusalem_artichoke
);
COMMENT ON TABLE manual_obs_jerusalem_artichoke IS '菊芋植株与块茎。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_jerusalem_artichoke.crop_code IS '必填，由表固定为 jerusalem_artichoke（菊芋），数据库生成。';
COMMENT ON COLUMN manual_obs_jerusalem_artichoke.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_jerusalem_artichoke.tuber_count IS '样方块茎个数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_jerusalem_artichoke.tuber_fresh_mass_kg IS '样方块茎鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_jerusalem_artichoke.tuber_dry_mass_kg IS '块茎干重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_jerusalem_artichoke.sampled_area_m2 IS '有效采样面积，单位 m²。观测尺度：样方。';

-- 小叶菜植株与商品叶 · leafy_vegetable
CREATE TABLE manual_obs_leafy_vegetable (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('leafy_vegetable'::text) STORED NOT NULL,
    scientific_name text,
    marketable_organ entity_ref,
    leaf_length nonnegative_value,
    leaf_fresh_mass nonnegative_value,
    marketable_fresh_mass_kg nonnegative_value,
    grade_code entity_ref,
    CHECK (num_nonnulls(leaf_length, leaf_fresh_mass) = 0 OR sample_kind = 'plant'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_leafy_vegetable
);
COMMENT ON TABLE manual_obs_leafy_vegetable IS '小叶菜植株与商品叶。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_leafy_vegetable.crop_code IS '必填，由表固定为 leafy_vegetable（小叶菜），数据库生成。';
COMMENT ON COLUMN manual_obs_leafy_vegetable.scientific_name IS '实际物种学名。观测尺度：点位、单株、样方、地块种植季。';
COMMENT ON COLUMN manual_obs_leafy_vegetable.marketable_organ IS '商品器官。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_leafy_vegetable.leaf_length IS '叶片长度，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_leafy_vegetable.leaf_fresh_mass IS '单株叶鲜重，单位 g/株。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_leafy_vegetable.marketable_fresh_mass_kg IS '商品部位鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_leafy_vegetable.grade_code IS '商品等级编码。观测尺度：样方。';

-- 玉米植株与穗粒 · maize
CREATE TABLE manual_obs_maize (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('maize'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    canopy_cover fraction_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    ear_height_cm nonnegative_value,
    ear_count sample_count,
    threshed_grain_mass_kg nonnegative_value,
    grain_moisture_fraction fraction_value,
    moisture_basis entity_ref,
    sampled_area_m2 positive_value,
    production_use entity_ref,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (num_nonnulls(canopy_cover, lai, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    CHECK (ear_height_cm IS NULL OR sample_kind = 'plant'),
    CHECK (num_nonnulls(ear_count, threshed_grain_mass_kg, grain_moisture_fraction, sampled_area_m2) = 0 OR sample_kind = 'quadrat'),
    CHECK (grain_moisture_fraction IS NULL OR moisture_basis IS NOT NULL),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_maize
);
COMMENT ON TABLE manual_obs_maize IS '玉米植株与穗粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_maize.crop_code IS '必填，由表固定为 maize（玉米），数据库生成。';
COMMENT ON COLUMN manual_obs_maize.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_maize.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_maize.lai IS '叶面积指数，单位 m²/m²。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_maize.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_maize.ear_height_cm IS '穗位高，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_maize.ear_count IS '果穗数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_maize.threshed_grain_mass_kg IS '脱粒后籽粒重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_maize.grain_moisture_fraction IS '籽粒含水率，单位 比例，0–1。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_maize.moisture_basis IS '含水率计量基准。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_maize.sampled_area_m2 IS '有效采样面积，单位 m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_maize.production_use IS '生产用途。观测尺度：单株、样方。';

-- 中草药植株与药用部位 · medicinal_herb
CREATE TABLE manual_obs_medicinal_herb (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('medicinal_herb'::text) STORED NOT NULL,
    scientific_name text,
    medicine_name text,
    medicinal_organ entity_ref,
    standard_ref entity_ref,
    organ_fresh_mass_kg nonnegative_value,
    organ_dry_mass_kg nonnegative_value,
    processing_batch_ref entity_ref,
    canopy_cover fraction_value,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    CHECK (num_nonnulls(organ_fresh_mass_kg, organ_dry_mass_kg) = 0 OR num_nonnulls(scientific_name, medicine_name, medicinal_organ, standard_ref) = 4),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_medicinal_herb
);
COMMENT ON TABLE manual_obs_medicinal_herb IS '中草药植株与药用部位。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_medicinal_herb.crop_code IS '必填，由表固定为 medicinal_herb（中草药），数据库生成。';
COMMENT ON COLUMN manual_obs_medicinal_herb.scientific_name IS '实际物种学名。观测尺度：点位、单株、样方、地块种植季。';
COMMENT ON COLUMN manual_obs_medicinal_herb.medicine_name IS '药材名。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_medicinal_herb.medicinal_organ IS '药用部位。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_medicinal_herb.standard_ref IS '采用的药材标准编号。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_medicinal_herb.organ_fresh_mass_kg IS '药用器官鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_medicinal_herb.organ_dry_mass_kg IS '药用器官干重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_medicinal_herb.processing_batch_ref IS '药材处理批次编号。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_medicinal_herb.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';

-- 扁蓿豆茎叶与地上干物质 · melilotoides
CREATE TABLE manual_obs_melilotoides (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('melilotoides'::text) STORED NOT NULL,
    scientific_name text,
    production_use entity_ref,
    canopy_cover fraction_value,
    cut_fresh_mass_kg nonnegative_value,
    cut_dry_mass_kg nonnegative_value,
    agb_kg_ha nonnegative_value,
    CHECK (num_nonnulls(canopy_cover, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_melilotoides
);
COMMENT ON TABLE manual_obs_melilotoides IS '扁蓿豆茎叶与地上干物质。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_melilotoides.crop_code IS '必填，由表固定为 melilotoides（扁蓿豆），数据库生成。';
COMMENT ON COLUMN manual_obs_melilotoides.scientific_name IS '实际物种学名。观测尺度：点位、单株、样方、地块种植季。';
COMMENT ON COLUMN manual_obs_melilotoides.production_use IS '生产用途。观测尺度：单株、样方。';
COMMENT ON COLUMN manual_obs_melilotoides.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_melilotoides.cut_fresh_mass_kg IS '刈割鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_melilotoides.cut_dry_mass_kg IS '刈割样品干重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_melilotoides.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';

-- 绿豆植株与荚粒 · mungbean
CREATE TABLE manual_obs_mungbean (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('mungbean'::text) STORED NOT NULL,
    plant_height nonnegative_value,
    mature_pods_per_plant sample_count,
    seeds_per_pod sample_count,
    hundred_seed_mass_g nonnegative_value,
    seed_moisture_fraction fraction_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_mungbean
);
COMMENT ON TABLE manual_obs_mungbean IS '绿豆植株与荚粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_mungbean.crop_code IS '必填，由表固定为 mungbean（绿豆），数据库生成。';
COMMENT ON COLUMN manual_obs_mungbean.plant_height IS '单株株高，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_mungbean.mature_pods_per_plant IS '每株成熟荚数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_mungbean.seeds_per_pod IS '每荚粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_mungbean.hundred_seed_mass_g IS '百粒重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_mungbean.seed_moisture_fraction IS '籽粒含水率，单位 比例，0–1。观测尺度：样方。';

-- 马铃薯植株与块茎干物质 · potato
CREATE TABLE manual_obs_potato (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('potato'::text) STORED NOT NULL,
    canopy_cover fraction_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    tuber_count sample_count,
    tuber_fresh_mass_kg nonnegative_value,
    tuber_sample_ref entity_ref,
    tuber_sample_fresh_mass_g positive_value,
    tuber_sample_dry_mass_g nonnegative_value,
    sampled_area_m2 positive_value,
    tuber_dm_kg_ha nonnegative_value,
    CHECK (num_nonnulls(canopy_cover, lai, agb_kg_ha, tuber_dm_kg_ha) = 0 OR sample_kind = 'field_season'),
    CHECK (num_nonnulls(tuber_count, tuber_fresh_mass_kg, tuber_sample_ref, tuber_sample_fresh_mass_g,
                           tuber_sample_dry_mass_g, sampled_area_m2) = 0 OR sample_kind = 'quadrat'),
    CHECK (tuber_sample_dry_mass_g IS NULL OR (tuber_sample_ref IS NOT NULL
           AND tuber_sample_fresh_mass_g IS NOT NULL AND tuber_sample_dry_mass_g <= tuber_sample_fresh_mass_g)),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_potato
);
COMMENT ON TABLE manual_obs_potato IS '马铃薯植株与块茎干物质。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_potato.crop_code IS '必填，由表固定为 potato（马铃薯），数据库生成。';
COMMENT ON COLUMN manual_obs_potato.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_potato.lai IS '叶面积指数，单位 m²/m²。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_potato.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_potato.tuber_count IS '样方块茎个数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_potato.tuber_fresh_mass_kg IS '样方块茎鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_potato.tuber_sample_ref IS '块茎代表样编号。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_potato.tuber_sample_fresh_mass_g IS '同一块茎代表样鲜重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_potato.tuber_sample_dry_mass_g IS '同一块茎代表样烘干重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_potato.sampled_area_m2 IS '有效采样面积，单位 m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_potato.tuber_dm_kg_ha IS '马铃薯单位面积块茎干物质，单位 kg/ha。观测尺度：地块种植季。由已批准的规程生成，表单只读展示。';

-- 油菜植株与角果籽粒 · rapeseed
CREATE TABLE manual_obs_rapeseed (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('rapeseed'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    agb_kg_ha nonnegative_value,
    silique_count sample_count,
    seeds_per_silique sample_count,
    thousand_seed_mass_g nonnegative_value,
    seed_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_rapeseed
);
COMMENT ON TABLE manual_obs_rapeseed IS '油菜植株与角果籽粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_rapeseed.crop_code IS '必填，由表固定为 rapeseed（油菜），数据库生成。';
COMMENT ON COLUMN manual_obs_rapeseed.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_rapeseed.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_rapeseed.silique_count IS '株上角果数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_rapeseed.seeds_per_silique IS '每角果粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_rapeseed.thousand_seed_mass_g IS '千粒重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_rapeseed.seed_moisture_fraction IS '籽粒含水率，单位 比例，0–1。观测尺度：样方。';

-- 水稻植株与稻穗籽粒 · rice
CREATE TABLE manual_obs_rice (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('rice'::text) STORED NOT NULL,
    plant_height nonnegative_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    fertile_panicle_count sample_count,
    grains_per_panicle sample_count,
    filled_grain_fraction fraction_value,
    grain_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    CHECK (num_nonnulls(lai, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_rice
);
COMMENT ON TABLE manual_obs_rice IS '水稻植株与稻穗籽粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_rice.crop_code IS '必填，由表固定为 rice（水稻），数据库生成。';
COMMENT ON COLUMN manual_obs_rice.plant_height IS '单株株高，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_rice.lai IS '叶面积指数，单位 m²/m²。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_rice.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_rice.fertile_panicle_count IS '有效穗数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_rice.grains_per_panicle IS '每穗粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_rice.filled_grain_fraction IS '结实率，单位 比例，0–1。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_rice.grain_mass_kg IS '籽粒样方质量，单位 kg。观测尺度：样方。';

-- 洋葱植株与鳞茎 · seed_onion
CREATE TABLE manual_obs_seed_onion (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('seed_onion'::text) STORED NOT NULL,
    canopy_cover fraction_value,
    production_use entity_ref,
    leaf_count sample_count,
    bulb_diameter_mm nonnegative_value,
    bulb_fresh_mass_kg nonnegative_value,
    maturity_criterion text,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_seed_onion
);
COMMENT ON TABLE manual_obs_seed_onion IS '洋葱植株与鳞茎。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_seed_onion.crop_code IS '必填，由表固定为 seed_onion（洋葱），数据库生成。';
COMMENT ON COLUMN manual_obs_seed_onion.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_seed_onion.production_use IS '生产用途。观测尺度：单株、样方。';
COMMENT ON COLUMN manual_obs_seed_onion.leaf_count IS '单株叶片数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_seed_onion.bulb_diameter_mm IS '鳞茎直径，单位 mm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_seed_onion.bulb_fresh_mass_kg IS '鳞茎鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_seed_onion.maturity_criterion IS '成熟观察判据。观测尺度：单株。';

-- 大豆植株与荚粒 · soybean
CREATE TABLE manual_obs_soybean (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('soybean'::text) STORED NOT NULL,
    plant_height nonnegative_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    production_use entity_ref,
    pods_per_plant sample_count,
    seeds_per_pod sample_count,
    hundred_seed_mass_g nonnegative_value,
    seed_moisture_fraction fraction_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    CHECK (num_nonnulls(lai, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_soybean
);
COMMENT ON TABLE manual_obs_soybean IS '大豆植株与荚粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_soybean.crop_code IS '必填，由表固定为 soybean（大豆），数据库生成。';
COMMENT ON COLUMN manual_obs_soybean.plant_height IS '单株株高，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_soybean.lai IS '叶面积指数，单位 m²/m²。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_soybean.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_soybean.production_use IS '生产用途。观测尺度：单株、样方。';
COMMENT ON COLUMN manual_obs_soybean.pods_per_plant IS '每株豆荚数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_soybean.seeds_per_pod IS '每荚粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_soybean.hundred_seed_mass_g IS '百粒重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_soybean.seed_moisture_fraction IS '籽粒含水率，单位 比例，0–1。观测尺度：样方。';

-- 甜菜植株与干物质 · sugarbeet
CREATE TABLE manual_obs_sugarbeet (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('sugarbeet'::text) STORED NOT NULL,
    canopy_cover fraction_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    storage_root_fresh_mass_kg nonnegative_value,
    root_sample_ref entity_ref,
    root_sample_fresh_mass_g positive_value,
    root_sample_dry_mass_g nonnegative_value,
    sampled_area_m2 positive_value,
    soluble_solids_brix nonnegative_value,
    soluble_solids_method_ref entity_ref,
    CHECK (num_nonnulls(canopy_cover, lai, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    CHECK (num_nonnulls(storage_root_fresh_mass_kg, root_sample_ref, root_sample_fresh_mass_g,
                           root_sample_dry_mass_g, sampled_area_m2) = 0 OR sample_kind = 'quadrat'),
    CHECK (root_sample_dry_mass_g IS NULL OR (root_sample_ref IS NOT NULL
           AND root_sample_fresh_mass_g IS NOT NULL AND root_sample_dry_mass_g <= root_sample_fresh_mass_g)),
    CHECK (soluble_solids_brix IS NULL OR soluble_solids_method_ref IS NOT NULL),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_sugarbeet
);
COMMENT ON TABLE manual_obs_sugarbeet IS '甜菜植株与干物质。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_sugarbeet.crop_code IS '必填，由表固定为 sugarbeet（甜菜），数据库生成。';
COMMENT ON COLUMN manual_obs_sugarbeet.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_sugarbeet.lai IS '叶面积指数，单位 m²/m²。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_sugarbeet.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_sugarbeet.storage_root_fresh_mass_kg IS '样方贮藏根鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sugarbeet.root_sample_ref IS '贮藏根代表样编号。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sugarbeet.root_sample_fresh_mass_g IS '同一贮藏根代表样鲜重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sugarbeet.root_sample_dry_mass_g IS '同一贮藏根代表样烘干重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sugarbeet.sampled_area_m2 IS '有效采样面积，单位 m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sugarbeet.soluble_solids_brix IS '可溶性固形物（°Bx），单位 °Bx。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sugarbeet.soluble_solids_method_ref IS '可溶性固形物测定方法。观测尺度：样方。';

-- 向日葵植株与花盘籽实 · sunflower
CREATE TABLE manual_obs_sunflower (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('sunflower'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    agb_kg_ha nonnegative_value,
    head_diameter_cm nonnegative_value,
    filled_achene_fraction fraction_value,
    threshed_achene_mass_kg nonnegative_value,
    achene_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_sunflower
);
COMMENT ON TABLE manual_obs_sunflower IS '向日葵植株与花盘籽实。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_sunflower.crop_code IS '必填，由表固定为 sunflower（向日葵），数据库生成。';
COMMENT ON COLUMN manual_obs_sunflower.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_sunflower.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_sunflower.head_diameter_cm IS '花盘直径，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_sunflower.filled_achene_fraction IS '饱满籽实比例，单位 比例，0–1。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sunflower.threshed_achene_mass_kg IS '脱粒后籽实重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sunflower.achene_moisture_fraction IS '籽实含水率，单位 比例，0–1。观测尺度：样方。';

-- 甘薯藤蔓与块根 · sweetpotato
CREATE TABLE manual_obs_sweetpotato (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('sweetpotato'::text) STORED NOT NULL,
    canopy_cover fraction_value,
    agb_kg_ha nonnegative_value,
    main_vine_length_cm nonnegative_value,
    marketable_storage_root_count sample_count,
    other_storage_root_count sample_count,
    marketable_storage_root_fresh_mass_kg nonnegative_value,
    other_storage_root_fresh_mass_kg nonnegative_value,
    storage_root_dry_matter_fraction fraction_value,
    CHECK (num_nonnulls(canopy_cover, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_sweetpotato
);
COMMENT ON TABLE manual_obs_sweetpotato IS '甘薯藤蔓与块根。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_sweetpotato.crop_code IS '必填，由表固定为 sweetpotato（甘薯），数据库生成。';
COMMENT ON COLUMN manual_obs_sweetpotato.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_sweetpotato.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_sweetpotato.main_vine_length_cm IS '主蔓长度，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_sweetpotato.marketable_storage_root_count IS '商品块根个数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sweetpotato.other_storage_root_count IS '非商品块根个数，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sweetpotato.marketable_storage_root_fresh_mass_kg IS '商品块根鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sweetpotato.other_storage_root_fresh_mass_kg IS '非商品块根鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_sweetpotato.storage_root_dry_matter_fraction IS '块根干物质质量分数，单位 比例，0–1。观测尺度：样方。';

-- 烟草植株与商品叶 · tobacco
CREATE TABLE manual_obs_tobacco (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('tobacco'::text) STORED NOT NULL,
    leaf_position sample_count,
    leaf_length nonnegative_value,
    leaf_width nonnegative_value,
    leaf_fresh_mass nonnegative_value,
    cured_leaf_mass_kg nonnegative_value,
    grade_code entity_ref,
    CHECK (num_nonnulls(leaf_length, leaf_width, leaf_fresh_mass) = 0 OR sample_kind = 'plant'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_tobacco
);
COMMENT ON TABLE manual_obs_tobacco IS '烟草植株与商品叶。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_tobacco.crop_code IS '必填，由表固定为 tobacco（烟草），数据库生成。';
COMMENT ON COLUMN manual_obs_tobacco.leaf_position IS '叶位，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tobacco.leaf_length IS '叶片长度，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tobacco.leaf_width IS '叶片宽度，单位 cm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tobacco.leaf_fresh_mass IS '单株叶鲜重，单位 g/株。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tobacco.cured_leaf_mass_kg IS '烘烤后商品叶重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_tobacco.grade_code IS '商品等级编码。观测尺度：样方。';

-- 番茄植株与果穗果实 · tomato
CREATE TABLE manual_obs_tomato (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('tomato'::text) STORED NOT NULL,
    fruit_truss_count sample_count,
    fruit_set_count sample_count,
    marketable_fruit_count sample_count,
    marketable_fruit_fresh_mass_kg nonnegative_value,
    marketable_fruit_yield nonnegative_value,
    stem_diameter nonnegative_value,
    stem_leaf_fresh_mass nonnegative_value,
    grade_code entity_ref,
    CHECK (marketable_fruit_yield IS NULL OR sample_kind = 'quadrat'),
    CHECK (num_nonnulls(stem_diameter, stem_leaf_fresh_mass) = 0 OR sample_kind = 'plant'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_tomato
);
COMMENT ON TABLE manual_obs_tomato IS '番茄植株与果穗果实。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_tomato.crop_code IS '必填，由表固定为 tomato（番茄），数据库生成。';
COMMENT ON COLUMN manual_obs_tomato.fruit_truss_count IS '单株果穗数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tomato.fruit_set_count IS '单株坐果数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tomato.marketable_fruit_count IS '商品果数量，单位 个。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_tomato.marketable_fruit_fresh_mass_kg IS '商品果鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_tomato.marketable_fruit_yield IS '样方商品果产量，单位 kg/m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_tomato.stem_diameter IS '单株茎粗，单位 mm。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tomato.stem_leaf_fresh_mass IS '茎叶总鲜重实测，单位 g/株。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_tomato.grade_code IS '商品等级编码。观测尺度：样方。';

-- 西瓜藤蔓与果实 · watermelon
CREATE TABLE manual_obs_watermelon (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('watermelon'::text) STORED NOT NULL,
    canopy_cover fraction_value,
    fruit_count_per_plant sample_count,
    ripe_fruit_fresh_mass_kg nonnegative_value,
    marketable_fruit_yield nonnegative_value,
    grade_code entity_ref,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    CHECK (marketable_fruit_yield IS NULL OR sample_kind = 'quadrat'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_watermelon
);
COMMENT ON TABLE manual_obs_watermelon IS '西瓜藤蔓与果实。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_watermelon.crop_code IS '必填，由表固定为 watermelon（西瓜），数据库生成。';
COMMENT ON COLUMN manual_obs_watermelon.canopy_cover IS '冠层覆盖度，单位 比例，0–1。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_watermelon.fruit_count_per_plant IS '单株果数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_watermelon.ripe_fruit_fresh_mass_kg IS '成熟果鲜重，单位 kg。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_watermelon.marketable_fruit_yield IS '样方商品果产量，单位 kg/m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_watermelon.grade_code IS '商品等级编码。观测尺度：样方。';

-- 小麦植株与穗粒 · wheat
CREATE TABLE manual_obs_wheat (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('wheat'::text) STORED NOT NULL,
    height_cm nonnegative_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    fertile_spikes_per_m2 nonnegative_value,
    grains_per_spike sample_count,
    thousand_grain_mass_g nonnegative_value,
    grain_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (num_nonnulls(lai, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_wheat
);
COMMENT ON TABLE manual_obs_wheat IS '小麦植株与穗粒。按采样对象保存原始观测，记录修订独立追溯。';
COMMENT ON COLUMN manual_obs_wheat.crop_code IS '必填，由表固定为 wheat（小麦），数据库生成。';
COMMENT ON COLUMN manual_obs_wheat.height_cm IS '点位株高，单位 cm。观测尺度：点位。';
COMMENT ON COLUMN manual_obs_wheat.lai IS '叶面积指数，单位 m²/m²。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_wheat.agb_kg_ha IS '地上生物量，单位 kg/ha。观测尺度：地块种植季。';
COMMENT ON COLUMN manual_obs_wheat.fertile_spikes_per_m2 IS '每平方米有效穗数，单位 个/m²。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_wheat.grains_per_spike IS '每穗粒数，单位 个。观测尺度：单株。';
COMMENT ON COLUMN manual_obs_wheat.thousand_grain_mass_g IS '千粒重，单位 g。观测尺度：样方。';
COMMENT ON COLUMN manual_obs_wheat.grain_moisture_fraction IS '籽粒含水率，单位 比例，0–1。观测尺度：样方。';

CREATE TABLE third_party_metrics (
    metric_code entity_ref PRIMARY KEY,
    collection_kind text NOT NULL CHECK (collection_kind IN ('weather', 'soil', 'satellite')),
    unit_code entity_ref NOT NULL,
    UNIQUE (metric_code, collection_kind, unit_code)
);

COMMENT ON TABLE third_party_metrics IS '第三方采集指标字典，限定气象、土壤和卫星指标的目录单位。';
COMMENT ON COLUMN third_party_metrics.metric_code IS '系统输入目录的指标代码，同一代码对应一个来源类别和单位。';
COMMENT ON COLUMN third_party_metrics.collection_kind IS '来源类别：weather 气象、soil 土壤、satellite 卫星。';
COMMENT ON COLUMN third_party_metrics.unit_code IS '规范单位编码，第三方快照通过复合外键核对。';

-- 目录初始项：气象 7 项，土壤 11 项，卫星 2 项。
INSERT INTO third_party_metrics (metric_code, collection_kind, unit_code) VALUES
    ('temperature_minimum_daily', 'weather', 'celsius'),  -- 日最低气温（℃）
    ('temperature_maximum_daily', 'weather', 'celsius'),  -- 日最高气温（℃）
    ('temperature_mean_daily', 'weather', 'celsius'),  -- 日平均气温（℃）
    ('precipitation_daily', 'weather', 'mm'),  -- 日降水量（mm）
    ('solar_radiation_daily', 'weather', 'kj_m2'),  -- 日太阳辐射（kJ/m²）
    ('wind_speed_2m_daily', 'weather', 'm_s'),  -- 2米日风速（m/s）
    ('vapour_pressure_daily', 'weather', 'kpa'),  -- 日露点换算水汽压（kPa）
    ('soil_bdod', 'soil', 'kg_dm3'),  -- 土壤容重（kg/dm³）
    ('soil_cec', 'soil', 'cmol_kg'),  -- 土壤阳离子交换量（cmol/kg）
    ('soil_cfvo', 'soil', 'percent'),  -- 土壤粗碎片体积分数（%）
    ('soil_clay', 'soil', 'percent'),  -- 土壤黏粒含量（%）
    ('soil_phh2o', 'soil', 'dimensionless'),  -- 土壤pH（水提）（无量纲）
    ('soil_sand', 'soil', 'percent'),  -- 土壤砂粒含量（%）
    ('soil_silt', 'soil', 'percent'),  -- 土壤粉粒含量（%）
    ('soil_soc', 'soil', 'g_kg'),  -- 土壤有机碳（g/kg）
    ('soil_wv0010', 'soil', 'fraction'),  -- 土壤10kPa持水量（比例，0–1）
    ('soil_wv0033', 'soil', 'fraction'),  -- 土壤33kPa持水量（比例，0–1）
    ('soil_wv1500', 'soil', 'fraction'),  -- 土壤1500kPa持水量（比例，0–1）
    ('sentinel2_red_reflectance', 'satellite', 'dimensionless'),  -- 哨兵2红光反射率（B04）（无量纲）
    ('sentinel2_nir_reflectance', 'satellite', 'dimensionless');  -- 哨兵2近红外反射率（B08）（无量纲）

-- 原始快照与业务归档分开。不同业务日期可共享同一份静态土壤快照。
-- CHECK 约束要求各类来源携带真实的时间和空间证据；卫星按实际过境时间确定来源日。
CREATE TABLE third_party_snapshots (
    resource_scope_id uuid NOT NULL,
    platform_snapshot_ref entity_ref NOT NULL,
    task_id uuid NOT NULL,
    collection_kind text NOT NULL,
    metric_code entity_ref NOT NULL,
    unit_code entity_ref NOT NULL,
    value finite_value NOT NULL,
    provider_code entity_ref NOT NULL,
    source_contract_version entity_ref NOT NULL,
    method_version entity_ref NOT NULL,
    boundary_ref entity_ref NOT NULL,
    snapshot_sha256 sha256_hex NOT NULL,
    fetched_at timestamptz NOT NULL,
    source_available_at timestamptz,
    source_evidence jsonb_object NOT NULL,
    business_date date CHECK (isfinite(business_date)),  -- 气象来源日。
    reference_latitude finite_value CHECK (reference_latitude BETWEEN -90 AND 90),
    reference_longitude finite_value CHECK (reference_longitude BETWEEN -180 AND 180),
    soil_cell_ref entity_ref,              -- SoilGrids 像元及土层。
    depth_top_cm integer,
    depth_bottom_cm integer,
    soil_statistic text,
    satellite_scene_ref entity_ref,        -- Sentinel-2 实际过境及像元范围。
    overpass_at timestamptz CHECK (isfinite(overpass_at)),
    pixel_extent_ref entity_ref,
    source_observation_date date GENERATED ALWAYS AS (
        CASE collection_kind
            WHEN 'weather' THEN business_date
            WHEN 'satellite' THEN (overpass_at AT TIME ZONE 'Asia/Shanghai')::date
        END
    ) STORED,
    PRIMARY KEY (resource_scope_id, platform_snapshot_ref),
    UNIQUE (resource_scope_id, platform_snapshot_ref, collection_kind),
    UNIQUE (resource_scope_id, platform_snapshot_ref, collection_kind, source_observation_date),
    FOREIGN KEY (metric_code, collection_kind, unit_code)
        REFERENCES third_party_metrics (metric_code, collection_kind, unit_code),
    CHECK (
        (collection_kind = 'weather'
         AND num_nonnulls(business_date, reference_latitude, reference_longitude) = 3
         AND num_nonnulls(soil_cell_ref, depth_top_cm, depth_bottom_cm, soil_statistic,
                          satellite_scene_ref, overpass_at, pixel_extent_ref) = 0)
        OR
        (collection_kind = 'soil'
         AND num_nonnulls(soil_cell_ref, depth_top_cm, depth_bottom_cm, soil_statistic) = 4
         AND (depth_top_cm, depth_bottom_cm) IN ((0,5), (5,15), (15,30), (30,60), (60,100), (100,200))
         AND soil_statistic = 'mean'
         AND num_nonnulls(business_date, reference_latitude, reference_longitude,
                          satellite_scene_ref, overpass_at, pixel_extent_ref) = 0)
        OR
        (collection_kind = 'satellite'
         AND num_nonnulls(satellite_scene_ref, overpass_at, pixel_extent_ref) = 3
         AND num_nonnulls(business_date, reference_latitude, reference_longitude,
                          soil_cell_ref, depth_top_cm, depth_bottom_cm, soil_statistic) = 0)
    )
);

COMMENT ON TABLE third_party_snapshots IS '按来源快照 ID 保存的第三方指标值及追溯证据。';
COMMENT ON COLUMN third_party_snapshots.resource_scope_id IS '源快照所属企业资源范围。';
COMMENT ON COLUMN third_party_snapshots.platform_snapshot_ref IS '上游来源快照稳定 ID。相同企业内同一快照只保存一份；重收同 ID 时校验摘要。';
COMMENT ON COLUMN third_party_snapshots.task_id IS '首次回传该快照的采集任务 ID，由接入服务验证。';
COMMENT ON COLUMN third_party_snapshots.collection_kind IS '来源类别，由关联的第三方指标字典限定。';
COMMENT ON COLUMN third_party_snapshots.metric_code IS '上游指标编码，一份快照只对应一个指标。';
COMMENT ON COLUMN third_party_snapshots.unit_code IS '归一化后的科学单位代码，必须与指标字典一致。';
COMMENT ON COLUMN third_party_snapshots.value IS '来源适配器归一化得到的有限数值，由服务回填。';
COMMENT ON COLUMN third_party_snapshots.provider_code IS '提供方代码，例如 Open-Meteo、SoilGrids WCS 或 Sentinel-2 来源适配。';
COMMENT ON COLUMN third_party_snapshots.source_contract_version IS '采用的来源合同版本。';
COMMENT ON COLUMN third_party_snapshots.method_version IS '取数、网格处理或单位转换的方法版本。';
COMMENT ON COLUMN third_party_snapshots.boundary_ref IS '取数时使用的授权地块边界版本标识。';
COMMENT ON COLUMN third_party_snapshots.snapshot_sha256 IS '准确上游快照摘要，用于对账与幂等校验。';
COMMENT ON COLUMN third_party_snapshots.fetched_at IS '实际抓取或形成快照的时间。';
COMMENT ON COLUMN third_party_snapshots.source_available_at IS '提供方数据实际可用时间，未知为空。';
COMMENT ON COLUMN third_party_snapshots.source_evidence IS '来源、质量及原始证据引用，按提供方合同记录。';
COMMENT ON COLUMN third_party_snapshots.business_date IS '仅气象快照的来源业务日。业务表单提交日期另见 third_party_form_records。';
COMMENT ON COLUMN third_party_snapshots.reference_latitude IS '气象参考纬度，十进制度，范围 -90 至 90。';
COMMENT ON COLUMN third_party_snapshots.reference_longitude IS '气象参考经度，十进制度，范围 -180 至 180。';
COMMENT ON COLUMN third_party_snapshots.soil_cell_ref IS '土壤数据实际参考像元标识。';
COMMENT ON COLUMN third_party_snapshots.depth_top_cm IS '土层上界深度，cm。';
COMMENT ON COLUMN third_party_snapshots.depth_bottom_cm IS '土层下界深度，cm。';
COMMENT ON COLUMN third_party_snapshots.soil_statistic IS 'SoilGrids 统计方法，当前合同固定为 mean。';
COMMENT ON COLUMN third_party_snapshots.satellite_scene_ref IS '质量合格的实际卫星场景标识。';
COMMENT ON COLUMN third_party_snapshots.overpass_at IS '卫星实际过境时刻，带时区。';
COMMENT ON COLUMN third_party_snapshots.pixel_extent_ref IS '实际使用的像元范围或网格证据标识。';
COMMENT ON COLUMN third_party_snapshots.source_observation_date IS '气象日或卫星实际过境对应的北京时间日期，由数据库生成。土壤为静态参考，保持空值。';

-- 一条关联对应一份来源快照在指定业务表单中的引用。
-- 同一表单的多项指标分别引用各自快照；同一静态快照可以出现在不同业务日期。
-- 第一条外键永远核对企业、快照和来源类型。第二条只在气象或卫星有日期时生效。
CREATE TABLE third_party_form_records (
    form_record_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    resource_scope_id uuid NOT NULL,
    field_ref entity_ref NOT NULL,
    point_ref entity_ref,
    crop_code entity_ref NOT NULL CHECK (crop_code ~ '^[a-z][a-z0-9_]*$'),
    variety_no entity_ref NOT NULL,
    business_date date NOT NULL CHECK (isfinite(business_date)),
    season_ref entity_ref NOT NULL,
    task_id uuid NOT NULL,
    platform_snapshot_ref entity_ref NOT NULL,
    collection_kind text NOT NULL CHECK (collection_kind IN ('weather', 'soil', 'satellite')),
    matched_source_date date GENERATED ALWAYS AS (
        CASE WHEN collection_kind IN ('weather', 'satellite') THEN business_date END
    ) STORED,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_third_party_form_context UNIQUE NULLS NOT DISTINCT
        (resource_scope_id, field_ref, point_ref, crop_code, variety_no,
         business_date, season_ref, platform_snapshot_ref),
    CONSTRAINT fk_form_snapshot_kind
        FOREIGN KEY (resource_scope_id, platform_snapshot_ref, collection_kind)
        REFERENCES third_party_snapshots (resource_scope_id, platform_snapshot_ref, collection_kind),
    CONSTRAINT fk_form_snapshot_date
        FOREIGN KEY (resource_scope_id, platform_snapshot_ref, collection_kind, matched_source_date)
        REFERENCES third_party_snapshots (resource_scope_id, platform_snapshot_ref,
                                         collection_kind, source_observation_date)
);

COMMENT ON TABLE third_party_form_records IS '第三方采集的业务归档上下文及来源快照，空采集点参与唯一去重。';
COMMENT ON COLUMN third_party_form_records.form_record_id IS '业务归档记录的稳定主键，入库时生成。';
COMMENT ON COLUMN third_party_form_records.resource_scope_id IS '从登录身份或授权任务取得的企业资源范围。';
COMMENT ON COLUMN third_party_form_records.field_ref IS '必填，提交该表单的地块标识。';
COMMENT ON COLUMN third_party_form_records.point_ref IS '地块级第三方采集可为空。若附业务定位点，写入服务核对其地块和授权，来源快照的真实空间支撑独立保留。';
COMMENT ON COLUMN third_party_form_records.crop_code IS '必填，MLGrowth 作物代码，与所选种植季及品种核对。';
COMMENT ON COLUMN third_party_form_records.variety_no IS '必填，MLGrowth 品种唯一编号，筛选范围由 crop_code 决定。';
COMMENT ON COLUMN third_party_form_records.business_date IS '必填，北京时间业务归档日期。气象或卫星必须与来源日匹配；土壤可在不同日期引用。';
COMMENT ON COLUMN third_party_form_records.season_ref IS '根据地块、作物、品种及日期解析的真实业务种植季。';
COMMENT ON COLUMN third_party_form_records.task_id IS '本次业务表单采集任务标识。复用历史快照时可与快照的原任务不同。';
COMMENT ON COLUMN third_party_form_records.platform_snapshot_ref IS '引用已有来源快照，每项指标保留上游回查身份。';
COMMENT ON COLUMN third_party_form_records.collection_kind IS '来源类别，数据库核对其与原快照一致。';
COMMENT ON COLUMN third_party_form_records.matched_source_date IS '数据库生成的日期校验键。土壤为空，由来源类别外键单独核对。';
COMMENT ON COLUMN third_party_form_records.recorded_at IS '业务表单引用首次入库的时间。';

-- 按授权地块、采集点与业务日回读；快照回查及复合外键使用快照索引。
CREATE INDEX ON third_party_form_records (resource_scope_id, field_ref, point_ref, business_date);
CREATE INDEX ON third_party_form_records (resource_scope_id, platform_snapshot_ref);
CREATE INDEX ON third_party_snapshots (resource_scope_id, task_id);

COMMIT;
