-- 作物品种、按作物分表的人工观察、三维表型及第三方快照
-- PostgreSQL 16 验收草案。一次性在空库或独立模式执行。
-- 接入时分别映射 MLGrowth 作物品种、业务对象及 modarchitect 来源快照。
-- 公司身份、业务对象授权、表单语义及发布资格由对应的权威服务验证。

BEGIN;

CREATE SCHEMA crop_collection_draft;
SET LOCAL search_path = crop_collection_draft, pg_catalog;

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

-- 本地关联键。正式系统以现有 MLGrowth 作物和品种主档为准。
CREATE TABLE crop_types (
    crop_code entity_ref PRIMARY KEY CHECK (crop_code ~ '^[a-z][a-z0-9_]*$'),
    display_name text NOT NULL CHECK (btrim(display_name) <> '')
);

CREATE TABLE crop_varieties (
    variety_no entity_ref PRIMARY KEY,
    crop_code entity_ref NOT NULL REFERENCES crop_types,
    variety_name text NOT NULL CHECK (btrim(variety_name) <> ''),
    owner_scope_id uuid,  -- NULL 表示公共品种；企业品种的可见性由授权服务验证。
    UNIQUE (crop_code, variety_no)
);

CREATE TABLE variety_form_templates (
    crop_code entity_ref NOT NULL REFERENCES crop_types,
    template_version entity_ref NOT NULL,
    identity_schema jsonb_object NOT NULL,
    phenology_schema jsonb_object NOT NULL DEFAULT '{}',
    parameter_profiles jsonb_object NOT NULL DEFAULT '{}', -- 从配套 JSON 按作物导入。
    published_at timestamptz,
    PRIMARY KEY (crop_code, template_version)
);

CREATE TABLE variety_profile_revisions (
    variety_no entity_ref NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    crop_code entity_ref NOT NULL,
    template_version entity_ref NOT NULL,
    identity_values jsonb_object NOT NULL,
    phenology_values jsonb_object NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (variety_no, revision),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (crop_code, template_version) REFERENCES variety_form_templates
);

CREATE TABLE variety_parameter_assets (
    variety_no entity_ref NOT NULL,
    profile_revision integer NOT NULL,
    model_code entity_ref NOT NULL,
    model_version entity_ref NOT NULL,
    asset_ref entity_ref NOT NULL,
    asset_sha256 sha256_hex NOT NULL,
    validation_status text NOT NULL DEFAULT 'pending'
        CHECK (validation_status IN ('pending', 'approved', 'rejected')),
    provenance jsonb_object NOT NULL, -- 来源、适用条件、参考品种与审核证据。
    PRIMARY KEY (variety_no, model_code, model_version, asset_ref),
    FOREIGN KEY (variety_no, profile_revision) REFERENCES variety_profile_revisions
);

-- 一条采集项定义对应一个版本；field_schema 记录指标、字段、单位和适用尺度。
CREATE TABLE collection_item_versions (
    item_code entity_ref NOT NULL,
    item_version entity_ref NOT NULL,
    display_name text NOT NULL CHECK (btrim(display_name) <> ''),
    collection_kind text NOT NULL CHECK (collection_kind IN
        ('manual', 'phenotype_3d', 'weather', 'soil', 'satellite')),
    manual_crop_code entity_ref REFERENCES crop_types,
    field_schema jsonb_object NOT NULL,
    PRIMARY KEY (item_code, item_version),
    UNIQUE (item_code, item_version, collection_kind),
    UNIQUE (item_code, item_version, manual_crop_code),
    CHECK ((collection_kind = 'manual') = (manual_crop_code IS NOT NULL)),
    CHECK (collection_kind <> 'manual' OR item_code = 'manual_obs_' || manual_crop_code)
);

CREATE TABLE sampling_rules (
    rule_id uuid PRIMARY KEY,
    plan_ref entity_ref NOT NULL,
    plan_version entity_ref NOT NULL,
    rule_code entity_ref NOT NULL,
    crop_code entity_ref NOT NULL REFERENCES crop_types,
    item_code entity_ref NOT NULL,
    item_version entity_ref NOT NULL,
    collection_kind text NOT NULL,
    manual_crop_code entity_ref GENERATED ALWAYS AS
        (CASE WHEN collection_kind = 'manual' THEN crop_code END) STORED,
    sample_kind text NOT NULL CHECK (sample_kind IN ('field_season', 'point', 'quadrat', 'plant')),
    trigger_kind text NOT NULL CHECK (trigger_kind IN ('scheduled', 'event', 'manual')),
    schedule_rule jsonb_object NOT NULL,  -- 频率、时间或事件窗口、时区由采样计划合同校验。
    assignment_rule jsonb_object NOT NULL,
    execution_scope jsonb_object NOT NULL,
    enabled boolean NOT NULL DEFAULT true,
    UNIQUE (plan_ref, plan_version, rule_code),
    UNIQUE (rule_id, collection_kind, crop_code, sample_kind),
    FOREIGN KEY (item_code, item_version, collection_kind)
        REFERENCES collection_item_versions (item_code, item_version, collection_kind),
    FOREIGN KEY (item_code, item_version, manual_crop_code)
        REFERENCES collection_item_versions (item_code, item_version, manual_crop_code)
);

CREATE TABLE sampling_aggregation_rules (
    rule_id uuid NOT NULL REFERENCES sampling_rules,
    metric_code entity_ref NOT NULL,
    aggregation text NOT NULL CHECK (aggregation IN ('as_is', 'mean', 'median', 'sum')),
    grouping_rule jsonb_object NOT NULL, -- 来源、时间窗、对象键与科学尺度。
    min_valid_count integer NOT NULL DEFAULT 1 CHECK (min_valid_count > 0),
    missing_policy jsonb_object NOT NULL,
    PRIMARY KEY (rule_id, metric_code)
);

CREATE TABLE collection_tasks (
    task_id uuid PRIMARY KEY,
    resource_scope_id uuid NOT NULL, -- 与现有企业资源范围身份对应。
    rule_id uuid NOT NULL,
    collection_kind text NOT NULL,
    crop_code entity_ref NOT NULL,
    execution_ref entity_ref NOT NULL, -- 研究实例或地块采集配置。
    field_ref entity_ref NOT NULL,
    season_ref entity_ref NOT NULL,
    sample_kind text NOT NULL,
    sample_ref entity_ref NOT NULL,
    window_start timestamptz NOT NULL,
    window_end timestamptz NOT NULL CHECK (window_end > window_start),
    assignee_ref entity_ref,
    scheduler_ref entity_ref,
    request_sha256 sha256_hex NOT NULL, -- 服务端用冻结配置、对象与窗口计算幂等键。
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'succeeded', 'failed', 'cancelled')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (resource_scope_id, request_sha256),
    UNIQUE (resource_scope_id, task_id, collection_kind),
    UNIQUE (resource_scope_id, task_id, collection_kind, crop_code,
            field_ref, season_ref, sample_kind, sample_ref),
    FOREIGN KEY (rule_id, collection_kind, crop_code, sample_kind)
        REFERENCES sampling_rules (rule_id, collection_kind, crop_code, sample_kind)
);

-- 公共列模板随事务结束清除。以下各作物均为可独立查询的普通物理表。
-- 同一表可写同一天的多次观测。记录更正用原 record_id 加新 revision。
CREATE TEMP TABLE manual_obs_columns (
    resource_scope_id uuid NOT NULL,
    record_id uuid NOT NULL,
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    previous_revision integer GENERATED ALWAYS AS (nullif(revision - 1, 0)) STORED,
    task_id uuid NOT NULL,
    collection_kind text GENERATED ALWAYS AS ('manual'::text) STORED,
    field_ref entity_ref NOT NULL,
    season_ref entity_ref NOT NULL,
    sample_kind text NOT NULL,
    sample_ref entity_ref NOT NULL,
    variety_no entity_ref,
    observed_at timestamptz NOT NULL,
    business_date date GENERATED ALWAYS AS
        ((observed_at AT TIME ZONE 'Asia/Shanghai')::date) STORED,
    procedure_code entity_ref NOT NULL,
    procedure_version entity_ref NOT NULL,
    observed_by_ref entity_ref NOT NULL,
    quality_status text NOT NULL DEFAULT 'pending'
        CHECK (quality_status IN ('pending', 'accepted', 'rejected')),
    stage_code entity_ref,
    harvest_batch_ref entity_ref,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (resource_scope_id, record_id, revision)
) ON COMMIT DROP;

CREATE INDEX ON pg_temp.manual_obs_columns (resource_scope_id, field_ref, season_ref, business_date);
CREATE INDEX ON pg_temp.manual_obs_columns (task_id);

-- 苜蓿茎叶与刈割
CREATE TABLE manual_obs_alfalfa (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('alfalfa'::text) STORED,
    cut_date date,
    stubble_height_cm nonnegative_value,
    cut_fresh_mass_kg nonnegative_value,
    dry_matter_fraction fraction_value,
    dry_matter_yield_kg_ha nonnegative_value,
    agb_kg_ha nonnegative_value,
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_alfalfa,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 苍术植株与根茎
CREATE TABLE manual_obs_atractylodes (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('atractylodes'::text) STORED,
    scientific_name text,
    rhizome_fresh_mass_kg nonnegative_value,
    rhizome_dry_mass_kg nonnegative_value,
    drying_batch_ref entity_ref,
    canopy_cover fraction_value,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_atractylodes,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 大麦植株与穗粒
CREATE TABLE manual_obs_barley (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('barley'::text) STORED,
    height_cm nonnegative_value,
    agb_kg_ha nonnegative_value,
    fertile_spikes_per_m2 nonnegative_value,
    grains_per_spike sample_count,
    thousand_grain_mass_g nonnegative_value,
    grain_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_barley,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 木薯植株与块根
CREATE TABLE manual_obs_cassava (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cassava'::text) STORED,
    height_cm nonnegative_value,
    canopy_cover fraction_value,
    storage_root_count sample_count,
    storage_root_fresh_mass_kg nonnegative_value,
    dry_matter_fraction fraction_value,
    sampled_area_m2 positive_value,
    storage_root_yield_kg_ha nonnegative_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cassava,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 蓖麻植株与蒴果籽实
CREATE TABLE manual_obs_castor (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('castor'::text) STORED,
    height_cm nonnegative_value,
    raceme_order sample_count,
    capsule_count sample_count,
    threshed_seed_mass_kg nonnegative_value,
    seed_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_castor,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 棉花植株与棉铃
CREATE TABLE manual_obs_cotton (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cotton'::text) STORED,
    plant_height nonnegative_value,
    fruiting_branch_count sample_count,
    boll_count sample_count,
    open_boll_fraction fraction_value,
    seed_cotton_mass_kg nonnegative_value,
    lint_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cotton,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 豇豆植株与豆荚
CREATE TABLE manual_obs_cowpea (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cowpea'::text) STORED,
    plant_height nonnegative_value,
    production_use entity_ref,
    marketable_pod_count sample_count,
    pod_length_cm nonnegative_value,
    marketable_pod_fresh_mass_kg nonnegative_value,
    seeds_per_pod sample_count,
    threshed_seed_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cowpea,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 黄瓜植株与商品果
CREATE TABLE manual_obs_cucumber (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('cucumber'::text) STORED,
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
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_cucumber,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 蚕豆植株与荚粒
CREATE TABLE manual_obs_fababean (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('fababean'::text) STORED,
    plant_height nonnegative_value,
    production_use entity_ref,
    pods_per_plant sample_count,
    seeds_per_pod sample_count,
    seed_fresh_mass_kg nonnegative_value,
    seed_dry_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_fababean,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 牧草群落与刈割
CREATE TABLE manual_obs_forage (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('forage'::text) STORED,
    botanical_composition jsonb_object,
    canopy_cover fraction_value,
    cut_date date,
    cut_fresh_mass_kg nonnegative_value,
    cut_dry_mass_kg nonnegative_value,
    agb_kg_ha nonnegative_value,
    CHECK (num_nonnulls(canopy_cover, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_forage,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 花生植株与荚果
CREATE TABLE manual_obs_groundnut (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('groundnut'::text) STORED,
    canopy_cover fraction_value,
    mature_pod_count sample_count,
    dry_pod_mass_kg nonnegative_value,
    shelled_kernel_mass_kg nonnegative_value,
    sampled_area_m2 positive_value,
    pod_yield_kg_ha nonnegative_value,
    shelling_fraction fraction_value,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_groundnut,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 菊芋植株与块茎
CREATE TABLE manual_obs_jerusalem_artichoke (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('jerusalem_artichoke'::text) STORED,
    height_cm nonnegative_value,
    tuber_count sample_count,
    tuber_fresh_mass_kg nonnegative_value,
    tuber_dry_mass_kg nonnegative_value,
    sampled_area_m2 positive_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_jerusalem_artichoke,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 小叶菜植株与商品叶
CREATE TABLE manual_obs_leafy_vegetable (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('leafy_vegetable'::text) STORED,
    scientific_name text,
    marketable_organ entity_ref,
    leaf_length nonnegative_value,
    leaf_fresh_mass nonnegative_value,
    marketable_fresh_mass_kg nonnegative_value,
    grade_code entity_ref,
    CHECK (num_nonnulls(leaf_length, leaf_fresh_mass) = 0 OR sample_kind = 'plant'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_leafy_vegetable,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 玉米植株与穗粒
CREATE TABLE manual_obs_maize (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('maize'::text) STORED,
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
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_maize,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 中草药植株与药用部位
CREATE TABLE manual_obs_medicinal_herb (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('medicinal_herb'::text) STORED,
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
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_medicinal_herb,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 扁蓿豆茎叶与地上干物质
CREATE TABLE manual_obs_melilotoides (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('melilotoides'::text) STORED,
    scientific_name text,
    production_use entity_ref,
    canopy_cover fraction_value,
    cut_fresh_mass_kg nonnegative_value,
    cut_dry_mass_kg nonnegative_value,
    agb_kg_ha nonnegative_value,
    CHECK (num_nonnulls(canopy_cover, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_melilotoides,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 绿豆植株与荚粒
CREATE TABLE manual_obs_mungbean (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('mungbean'::text) STORED,
    plant_height nonnegative_value,
    mature_pods_per_plant sample_count,
    seeds_per_pod sample_count,
    hundred_seed_mass_g nonnegative_value,
    seed_moisture_fraction fraction_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_mungbean,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 马铃薯植株与块茎干物质
CREATE TABLE manual_obs_potato (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('potato'::text) STORED,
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
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_potato,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 油菜植株与角果籽粒
CREATE TABLE manual_obs_rapeseed (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('rapeseed'::text) STORED,
    height_cm nonnegative_value,
    agb_kg_ha nonnegative_value,
    silique_count sample_count,
    seeds_per_silique sample_count,
    thousand_seed_mass_g nonnegative_value,
    seed_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_rapeseed,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 水稻植株与稻穗籽粒
CREATE TABLE manual_obs_rice (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('rice'::text) STORED,
    plant_height nonnegative_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    fertile_panicle_count sample_count,
    grains_per_panicle sample_count,
    filled_grain_fraction fraction_value,
    grain_mass_kg nonnegative_value,
    CHECK (plant_height IS NULL OR sample_kind = 'plant'),
    CHECK (num_nonnulls(lai, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_rice,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 洋葱植株与鳞茎
CREATE TABLE manual_obs_seed_onion (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('seed_onion'::text) STORED,
    canopy_cover fraction_value,
    production_use entity_ref,
    leaf_count sample_count,
    bulb_diameter_mm nonnegative_value,
    bulb_fresh_mass_kg nonnegative_value,
    maturity_criterion text,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_seed_onion,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 大豆植株与荚粒
CREATE TABLE manual_obs_soybean (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('soybean'::text) STORED,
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
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_soybean,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 甜菜植株与干物质
CREATE TABLE manual_obs_sugarbeet (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('sugarbeet'::text) STORED,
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
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_sugarbeet,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 向日葵植株与花盘籽实
CREATE TABLE manual_obs_sunflower (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('sunflower'::text) STORED,
    height_cm nonnegative_value,
    agb_kg_ha nonnegative_value,
    head_diameter_cm nonnegative_value,
    filled_achene_fraction fraction_value,
    threshed_achene_mass_kg nonnegative_value,
    achene_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (agb_kg_ha IS NULL OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_sunflower,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 甘薯藤蔓与块根
CREATE TABLE manual_obs_sweetpotato (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('sweetpotato'::text) STORED,
    canopy_cover fraction_value,
    agb_kg_ha nonnegative_value,
    main_vine_length_cm nonnegative_value,
    marketable_storage_root_count sample_count,
    other_storage_root_count sample_count,
    marketable_storage_root_fresh_mass_kg nonnegative_value,
    other_storage_root_fresh_mass_kg nonnegative_value,
    storage_root_dry_matter_fraction fraction_value,
    CHECK (num_nonnulls(canopy_cover, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_sweetpotato,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 烟草植株与商品叶
CREATE TABLE manual_obs_tobacco (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('tobacco'::text) STORED,
    leaf_position sample_count,
    leaf_length nonnegative_value,
    leaf_width nonnegative_value,
    leaf_fresh_mass nonnegative_value,
    cured_leaf_mass_kg nonnegative_value,
    grade_code entity_ref,
    CHECK (num_nonnulls(leaf_length, leaf_width, leaf_fresh_mass) = 0 OR sample_kind = 'plant'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_tobacco,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 番茄植株与果穗果实
CREATE TABLE manual_obs_tomato (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('tomato'::text) STORED,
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
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_tomato,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 西瓜藤蔓与果实
CREATE TABLE manual_obs_watermelon (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('watermelon'::text) STORED,
    canopy_cover fraction_value,
    fruit_count_per_plant sample_count,
    ripe_fruit_fresh_mass_kg nonnegative_value,
    marketable_fruit_yield nonnegative_value,
    grade_code entity_ref,
    CHECK (canopy_cover IS NULL OR sample_kind = 'field_season'),
    CHECK (marketable_fruit_yield IS NULL OR sample_kind = 'quadrat'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_watermelon,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 小麦植株与穗粒
CREATE TABLE manual_obs_wheat (
    LIKE pg_temp.manual_obs_columns INCLUDING ALL,
    crop_code entity_ref GENERATED ALWAYS AS ('wheat'::text) STORED,
    height_cm nonnegative_value,
    lai nonnegative_value,
    agb_kg_ha nonnegative_value,
    fertile_spikes_per_m2 nonnegative_value,
    grains_per_spike sample_count,
    thousand_grain_mass_g nonnegative_value,
    grain_moisture_fraction fraction_value,
    CHECK (height_cm IS NULL OR sample_kind = 'point'),
    CHECK (num_nonnulls(lai, agb_kg_ha) = 0 OR sample_kind = 'field_season'),
    FOREIGN KEY (crop_code, variety_no) REFERENCES crop_varieties (crop_code, variety_no),
    FOREIGN KEY (resource_scope_id, record_id, previous_revision) REFERENCES manual_obs_wheat,
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code, field_ref,
                 season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

-- 三维表型走独立的现场影像和重建链路。
CREATE TABLE phenotype_image_sets (
    resource_scope_id uuid NOT NULL,
    image_set_id uuid NOT NULL,
    task_id uuid NOT NULL,
    collection_kind text GENERATED ALWAYS AS ('phenotype_3d'::text) STORED,
    crop_code entity_ref NOT NULL,
    field_ref entity_ref NOT NULL,
    season_ref entity_ref NOT NULL,
    sample_kind text NOT NULL CHECK (sample_kind IN ('plant', 'quadrat')),
    sample_ref entity_ref NOT NULL,
    capture_point_ref entity_ref NOT NULL,
    captured_by_ref entity_ref NOT NULL,
    captured_at timestamptz NOT NULL,
    calibration jsonb_object NOT NULL,
    quality_status text NOT NULL DEFAULT 'pending'
        CHECK (quality_status IN ('pending', 'accepted', 'rejected')),
    PRIMARY KEY (resource_scope_id, image_set_id),
    FOREIGN KEY (resource_scope_id, task_id, collection_kind, crop_code,
                 field_ref, season_ref, sample_kind, sample_ref)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind,
                                     crop_code, field_ref, season_ref, sample_kind, sample_ref)
);

CREATE TABLE phenotype_images (
    resource_scope_id uuid NOT NULL,
    image_set_id uuid NOT NULL,
    view_number integer NOT NULL CHECK (view_number > 0),
    artifact_ref entity_ref NOT NULL,
    artifact_sha256 sha256_hex NOT NULL,
    PRIMARY KEY (resource_scope_id, image_set_id, view_number),
    UNIQUE (resource_scope_id, image_set_id, artifact_sha256),
    FOREIGN KEY (resource_scope_id, image_set_id) REFERENCES phenotype_image_sets
);

CREATE TABLE phenotype_reconstructions (
    resource_scope_id uuid NOT NULL,
    reconstruction_id uuid NOT NULL,
    image_set_id uuid NOT NULL,
    application_run_ref entity_ref NOT NULL,
    reconstruction_version entity_ref NOT NULL,
    status text NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    artifact_ref entity_ref,
    artifact_sha256 sha256_hex,
    quality_status text CHECK (quality_status IN ('pending', 'accepted', 'rejected')),
    quality_evidence jsonb_object,
    PRIMARY KEY (resource_scope_id, reconstruction_id),
    UNIQUE (resource_scope_id, application_run_ref),
    FOREIGN KEY (resource_scope_id, image_set_id) REFERENCES phenotype_image_sets,
    CHECK (status <> 'succeeded' OR num_nonnulls(
        artifact_ref, artifact_sha256, quality_status, quality_evidence) = 4)
);

CREATE TABLE phenotype_measurements (
    resource_scope_id uuid NOT NULL,
    reconstruction_id uuid NOT NULL,
    metric_code entity_ref NOT NULL,
    unit_code entity_ref NOT NULL,
    sample_kind text NOT NULL CHECK (sample_kind IN ('point', 'plant', 'quadrat', 'field_season')),
    sample_ref entity_ref NOT NULL,
    method_version entity_ref NOT NULL,
    measured_value finite_value NOT NULL,
    PRIMARY KEY (resource_scope_id, reconstruction_id, metric_code, sample_kind, sample_ref),
    FOREIGN KEY (resource_scope_id, reconstruction_id) REFERENCES phenotype_reconstructions
);

-- 20 个来源指标与单位取自已整理的系统输入目录；接入时从权威目录核对。
CREATE TABLE third_party_metrics (
    metric_code entity_ref PRIMARY KEY,
    collection_kind text NOT NULL CHECK (collection_kind IN ('weather', 'soil', 'satellite')),
    unit_code entity_ref NOT NULL,
    UNIQUE (metric_code, collection_kind, unit_code)
);

INSERT INTO third_party_metrics (metric_code, collection_kind, unit_code) VALUES
    ('temperature_minimum_daily', 'weather', 'celsius'),
    ('temperature_maximum_daily', 'weather', 'celsius'),
    ('temperature_mean_daily', 'weather', 'celsius'),
    ('precipitation_daily', 'weather', 'mm'),
    ('solar_radiation_daily', 'weather', 'kj_m2'),
    ('wind_speed_2m_daily', 'weather', 'm_s'),
    ('vapour_pressure_daily', 'weather', 'kpa'),
    ('soil_bdod', 'soil', 'kg_dm3'),
    ('soil_cec', 'soil', 'cmol_kg'),
    ('soil_cfvo', 'soil', 'percent'),
    ('soil_clay', 'soil', 'percent'),
    ('soil_phh2o', 'soil', 'dimensionless'),
    ('soil_sand', 'soil', 'percent'),
    ('soil_silt', 'soil', 'percent'),
    ('soil_soc', 'soil', 'g_kg'),
    ('soil_wv0010', 'soil', 'fraction'),
    ('soil_wv0033', 'soil', 'fraction'),
    ('soil_wv1500', 'soil', 'fraction'),
    ('sentinel2_red_reflectance', 'satellite', 'dimensionless'),
    ('sentinel2_nir_reflectance', 'satellite', 'dimensionless');

-- 一个上游快照对应一个指标，沿用平台来源快照身份。时间与空间支撑按来源校验。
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
    business_date date,                   -- 气象业务日。
    reference_latitude finite_value CHECK (reference_latitude BETWEEN -90 AND 90),
    reference_longitude finite_value CHECK (reference_longitude BETWEEN -180 AND 180),
    soil_cell_ref entity_ref,              -- SoilGrids 像元及土层。
    depth_top_cm integer,
    depth_bottom_cm integer,
    soil_statistic text,
    satellite_scene_ref entity_ref,        -- Sentinel-2 实际过境及像元范围。
    overpass_at timestamptz,
    pixel_extent_ref entity_ref,
    PRIMARY KEY (resource_scope_id, platform_snapshot_ref),
    FOREIGN KEY (resource_scope_id, task_id, collection_kind)
        REFERENCES collection_tasks (resource_scope_id, task_id, collection_kind),
    FOREIGN KEY (metric_code, collection_kind, unit_code) REFERENCES third_party_metrics (metric_code, collection_kind, unit_code),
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

CREATE INDEX ON collection_tasks (resource_scope_id, field_ref, season_ref, window_start);
CREATE INDEX ON third_party_snapshots (resource_scope_id, task_id);

COMMIT;
