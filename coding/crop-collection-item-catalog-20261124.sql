-- 业务采集项目录及现有指标关联。PostgreSQL 18.4 评审草案。
-- 先执行 crop-collection-business-forms-20261124.sql。
-- 本脚本保留初始基线，现场观测尺度增补见 manual-observation-scopes-20261125.sql。
-- 字段种子来自业务表单 draft.2。指标及来源引用来自现网目录 1.1.0，不另建指标定义。
-- 仅维护元数据。真实五项表单必填及观测记录沿用原表结构。
-- 种子全部保留待审状态。批准后发布对应版本，再允许第 4 步采用。

BEGIN;
SET LOCAL search_path = business_collection_draft, pg_catalog;

CREATE TABLE collection_item_versions (
    item_code entity_ref NOT NULL,
    item_version entity_ref NOT NULL,
    display_name text NOT NULL CHECK (btrim(display_name) <> ''),
    collection_kind text NOT NULL CHECK (collection_kind IN ('manual', 'weather', 'soil', 'satellite')),
    crop_code entity_ref CHECK (crop_code ~ '^[a-z][a-z0-9_]*$'),
    form_code entity_ref NOT NULL,
    form_version entity_ref NOT NULL,
    storage_relation regclass NOT NULL,
    validation_rules jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(validation_rules) = 'array'),
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'published', 'retired')),
    published_at timestamptz,
    PRIMARY KEY (item_code, item_version),
    CHECK ((collection_kind = 'manual') = (crop_code IS NOT NULL)),
    CHECK ((state = 'draft') = (published_at IS NULL))
);
COMMENT ON TABLE collection_item_versions IS '采集项总表，按版本登记作物范围、采集分类、表单及受管的存储映射。';
COMMENT ON COLUMN collection_item_versions.item_code IS '稳定采集项编码。界面用此编码引用采集项。';
COMMENT ON COLUMN collection_item_versions.item_version IS '采集项及关联的准确版本。已采用关系随方案原版本回读。';
COMMENT ON COLUMN collection_item_versions.display_name IS '采样计划展示时的采集项名称。';
COMMENT ON COLUMN collection_item_versions.collection_kind IS '人工、气象、土壤或卫星。显示归类和科学来源各依自己的准确合同。';
COMMENT ON COLUMN collection_item_versions.crop_code IS '人工项的作物代码。第三方采集定义适用作物通用时为空，实际表单仍必填作物。';
COMMENT ON COLUMN collection_item_versions.form_code IS '配套业务表单编码。';
COMMENT ON COLUMN collection_item_versions.form_version IS '本采集项引用的业务表单配置版本。';
COMMENT ON COLUMN collection_item_versions.storage_relation IS '部署时受控登记的存储表身份。第三方指标值存于快照，业务上下文另存于 third_party_form_records。';
COMMENT ON COLUMN collection_item_versions.validation_rules IS '表单版本的跨字段校验，包括条件必填、组合值比较等，不修改指标科学定义。';
COMMENT ON COLUMN collection_item_versions.state IS 'draft 待发布、published 可采用、retired 退出新采用且保留回读。';
COMMENT ON COLUMN collection_item_versions.published_at IS '目录版本发布时刻，草案为空。';

CREATE TABLE collection_item_fields (
    item_code entity_ref NOT NULL,
    item_version entity_ref NOT NULL,
    field_code entity_ref NOT NULL,
    field_role text NOT NULL CHECK (field_role IN ('observation', 'derived', 'evidence', 'configuration')),
    field_label text NOT NULL CHECK (btrim(field_label) <> ''),
    storage_column entity_ref,
    observation_scales text[] NOT NULL,
    read_only boolean NOT NULL,
    unit_code entity_ref,
    unit_label text,
    validation_schema jsonb_object NOT NULL DEFAULT '{}',
    PRIMARY KEY (item_code, item_version, field_code),
    FOREIGN KEY (item_code, item_version) REFERENCES collection_item_versions,
    CHECK (observation_scales <@ ARRAY['point','plant','quadrat','field_season']::text[]),
    CHECK (field_role = 'configuration' OR (storage_column IS NOT NULL AND cardinality(observation_scales) > 0)),
    CHECK (field_role <> 'derived' OR read_only),
    CONSTRAINT ck_collection_field_unit_pair CHECK ((unit_code IS NULL) = (unit_label IS NULL)),
    CONSTRAINT ck_collection_indicator_field_schema CHECK (
        field_role NOT IN ('observation', 'derived')
        OR (unit_code IS NOT NULL AND COALESCE(validation_schema->>'type' IN ('number', 'integer'), false))
    )
);
COMMENT ON TABLE collection_item_fields IS '采集项字段明细。业务表单字段包含观测、结果、证据或选项，指标身份由关系表登记。';
COMMENT ON COLUMN collection_item_fields.item_code IS '所属采集项编码。';
COMMENT ON COLUMN collection_item_fields.item_version IS '所属总表的准确版本。';
COMMENT ON COLUMN collection_item_fields.field_code IS '表单字段代码。自动项指标用指标代码定位快照行。';
COMMENT ON COLUMN collection_item_fields.field_role IS '表单用途，包含 observation、derived、evidence、configuration。';
COMMENT ON COLUMN collection_item_fields.field_label IS '业务表单标签，从该版本的表单配置生成。';
COMMENT ON COLUMN collection_item_fields.storage_column IS '原始存储列。配置项可由接入合同解析，自动指标按指标编码过滤后取 value。';
COMMENT ON COLUMN collection_item_fields.observation_scales IS '表单字段允许的科学尺度，空数组用于无观测尺度的配置项。';
COMMENT ON COLUMN collection_item_fields.read_only IS '表单展示只读，例如第三方结果或由规程导出的值。';
COMMENT ON COLUMN collection_item_fields.unit_code IS '业务表单字段的单位编码。正式指标读取准确标准中的规范单位。';
COMMENT ON COLUMN collection_item_fields.unit_label IS '供人工采集显示的单位标签，例如 kg、cm 或比例。';
COMMENT ON COLUMN collection_item_fields.validation_schema IS '版本化单字段录入规则，字段无具体上限时不设置默认阈值。';

CREATE TABLE collection_item_indicators (
    binding_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_code entity_ref NOT NULL,
    item_version entity_ref NOT NULL,
    catalog_key entity_ref NOT NULL,
    source_kind text NOT NULL CHECK (source_kind IN ('sampling_indicator', 'research_variable', 'variable_source')),
    source_code entity_ref NOT NULL,
    source_version entity_ref NOT NULL,
    source_sha256 sha256_hex NOT NULL,
    unit_kind text NOT NULL CHECK (unit_kind IN ('point','plant','quadrat','field_season')),
    field_code entity_ref,
    proposed_field_code entity_ref,
    mapping_kind text NOT NULL CHECK (mapping_kind IN ('direct', 'derived')),
    binding_state text NOT NULL CHECK (binding_state IN ('in_review', 'source_matched', 'field_missing', 'approved')),
    review_note text NOT NULL CHECK (btrim(review_note) <> ''),
    FOREIGN KEY (item_code, item_version) REFERENCES collection_item_versions,
    FOREIGN KEY (item_code, item_version, field_code) REFERENCES collection_item_fields,
    UNIQUE NULLS NOT DISTINCT (
        item_code, item_version, catalog_key, source_kind, source_code, source_version, source_sha256, unit_kind, field_code
    ),
    CHECK (
        (binding_state = 'field_missing' AND field_code IS NULL AND proposed_field_code IS NOT NULL)
        OR (binding_state <> 'field_missing' AND field_code IS NOT NULL AND proposed_field_code IS NULL)
    )
);
CREATE INDEX ON collection_item_indicators (catalog_key, source_code, source_version, unit_kind);
COMMENT ON TABLE collection_item_indicators IS '采集项与科研指标的多对多关系，以准确指标、来源、尺度和实际字段解释每条关系。';
COMMENT ON COLUMN collection_item_indicators.binding_id IS '目录内部关系标识，跨系统回读同时保留准确版本及来源身份。';
COMMENT ON COLUMN collection_item_indicators.item_code IS '可提供该指标的采集项。';
COMMENT ON COLUMN collection_item_indicators.item_version IS '关系所属采集项版本。';
COMMENT ON COLUMN collection_item_indicators.catalog_key IS '权威指标库入口键，包含指标定义版本。科学单位从权威目录读取。';
COMMENT ON COLUMN collection_item_indicators.source_kind IS '现有 CatalogBinding.kind 所属来源合同类型。';
COMMENT ON COLUMN collection_item_indicators.source_code IS '现有 CatalogBinding.code，区分同一指标的不同来源。';
COMMENT ON COLUMN collection_item_indicators.source_version IS '现有来源合同版本。';
COMMENT ON COLUMN collection_item_indicators.source_sha256 IS '准确来源合同摘要。土层等采用值随后在研究方案确认。';
COMMENT ON COLUMN collection_item_indicators.unit_kind IS '指标要求的准确科学观测尺度。';
COMMENT ON COLUMN collection_item_indicators.field_code IS '提供该指标的实际字段。缺字段候选只有 proposed_field_code。';
COMMENT ON COLUMN collection_item_indicators.proposed_field_code IS '候选拟增字段，仅用于缺口评审。';
COMMENT ON COLUMN collection_item_indicators.mapping_kind IS 'direct 表示直接读标准值。derived 表示按准确规程由原始记录产生。';
COMMENT ON COLUMN collection_item_indicators.binding_state IS 'in_review 待审、source_matched 与目录来源匹配、field_missing 待补字段、approved 审核通过。';
COMMENT ON COLUMN collection_item_indicators.review_note IS '审查证据、待验条件或候选理由。';

CREATE VIEW collection_item_catalog_view AS
SELECT
    v.item_code, v.item_version, v.display_name, v.collection_kind, v.crop_code,
    v.form_code, v.form_version, v.storage_relation, v.state AS item_state,
    f.field_code, f.field_label, f.field_role, f.storage_column, f.observation_scales, f.read_only,
    b.catalog_key, b.source_kind, b.source_code, b.source_version, b.source_sha256,
    b.unit_kind, b.proposed_field_code, b.mapping_kind, b.binding_state, b.review_note,
    (v.state = 'published' AND b.binding_state IS NOT DISTINCT FROM 'approved') AS eligible_for_new_plan,
    f.unit_code, f.unit_label, f.validation_schema
FROM collection_item_versions v
JOIN collection_item_fields f USING (item_code, item_version)
LEFT JOIN collection_item_indicators b USING (item_code, item_version, field_code)
UNION ALL
SELECT
    v.item_code, v.item_version, v.display_name, v.collection_kind, v.crop_code,
    v.form_code, v.form_version, v.storage_relation, v.state,
    NULL, NULL, NULL, NULL, NULL, NULL,
    b.catalog_key, b.source_kind, b.source_code, b.source_version, b.source_sha256,
    b.unit_kind, b.proposed_field_code, b.mapping_kind, b.binding_state, b.review_note, false,
    NULL, NULL, NULL
FROM collection_item_versions v
JOIN collection_item_indicators b USING (item_code, item_version)
WHERE b.field_code IS NULL;
COMMENT ON VIEW collection_item_catalog_view IS '业务评审的目录总览。含已登记字段、指标匹配、表单候选及缺字段关系。';

-- 29 个作物人工项、3 个通用第三方项。统一继承业务表单指定的五项必填。
INSERT INTO collection_item_versions (item_code, item_version, display_name, collection_kind, crop_code, form_code, form_version, storage_relation, validation_rules) VALUES
    ('manual_obs_alfalfa', '2026-11-24.draft.1', '苜蓿茎叶与刈割', 'manual', 'alfalfa', 'manual_obs_alfalfa', '2026-11-24.draft.2', 'manual_obs_alfalfa'::regclass, '[{"when":{"any_present":["cut_fresh_mass_kg"]},"require":["cut_date"]}]'::jsonb),
    ('manual_obs_atractylodes', '2026-11-24.draft.1', '苍术植株与根茎', 'manual', 'atractylodes', 'manual_obs_atractylodes', '2026-11-24.draft.2', 'manual_obs_atractylodes'::regclass, '[]'::jsonb),
    ('manual_obs_barley', '2026-11-24.draft.1', '大麦植株与穗粒', 'manual', 'barley', 'manual_obs_barley', '2026-11-24.draft.2', 'manual_obs_barley'::regclass, '[]'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', '木薯植株与块根', 'manual', 'cassava', 'manual_obs_cassava', '2026-11-24.draft.2', 'manual_obs_cassava'::regclass, '[]'::jsonb),
    ('manual_obs_castor', '2026-11-24.draft.1', '蓖麻植株与蒴果籽实', 'manual', 'castor', 'manual_obs_castor', '2026-11-24.draft.2', 'manual_obs_castor'::regclass, '[]'::jsonb),
    ('manual_obs_cotton', '2026-11-24.draft.1', '棉花植株与棉铃', 'manual', 'cotton', 'manual_obs_cotton', '2026-11-24.draft.2', 'manual_obs_cotton'::regclass, '[]'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', '豇豆植株与豆荚', 'manual', 'cowpea', 'manual_obs_cowpea', '2026-11-24.draft.2', 'manual_obs_cowpea'::regclass, '[]'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', '黄瓜植株与商品果', 'manual', 'cucumber', 'manual_obs_cucumber', '2026-11-24.draft.2', 'manual_obs_cucumber'::regclass, '[]'::jsonb),
    ('manual_obs_fababean', '2026-11-24.draft.1', '蚕豆植株与荚粒', 'manual', 'fababean', 'manual_obs_fababean', '2026-11-24.draft.2', 'manual_obs_fababean'::regclass, '[]'::jsonb),
    ('manual_obs_forage', '2026-11-24.draft.1', '牧草群落与刈割', 'manual', 'forage', 'manual_obs_forage', '2026-11-24.draft.2', 'manual_obs_forage'::regclass, '[{"when":{"any_present":["cut_fresh_mass_kg","cut_dry_mass_kg"]},"require":["cut_date","botanical_composition"]}]'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', '花生植株与荚果', 'manual', 'groundnut', 'manual_obs_groundnut', '2026-11-24.draft.2', 'manual_obs_groundnut'::regclass, '[]'::jsonb),
    ('manual_obs_jerusalem_artichoke', '2026-11-24.draft.1', '菊芋植株与块茎', 'manual', 'jerusalem_artichoke', 'manual_obs_jerusalem_artichoke', '2026-11-24.draft.2', 'manual_obs_jerusalem_artichoke'::regclass, '[]'::jsonb),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', '小叶菜植株与商品叶', 'manual', 'leafy_vegetable', 'manual_obs_leafy_vegetable', '2026-11-24.draft.2', 'manual_obs_leafy_vegetable'::regclass, '[{"when":{"any_present":["marketable_fresh_mass_kg"]},"require":["scientific_name","marketable_organ"]}]'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', '玉米植株与穗粒', 'manual', 'maize', 'manual_obs_maize', '2026-11-24.draft.2', 'manual_obs_maize'::regclass, '[{"when":{"any_present":["grain_moisture_fraction"]},"require":["moisture_basis"]}]'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', '中草药植株与药用部位', 'manual', 'medicinal_herb', 'manual_obs_medicinal_herb', '2026-11-24.draft.2', 'manual_obs_medicinal_herb'::regclass, '[{"when":{"any_present":["organ_fresh_mass_kg","organ_dry_mass_kg"]},"require":["scientific_name","medicine_name","medicinal_organ","standard_ref"]}]'::jsonb),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', '扁蓿豆茎叶与地上干物质', 'manual', 'melilotoides', 'manual_obs_melilotoides', '2026-11-24.draft.2', 'manual_obs_melilotoides'::regclass, '[{"when":{"any_present":["cut_fresh_mass_kg","cut_dry_mass_kg"]},"require":["scientific_name","production_use"]}]'::jsonb),
    ('manual_obs_mungbean', '2026-11-24.draft.1', '绿豆植株与荚粒', 'manual', 'mungbean', 'manual_obs_mungbean', '2026-11-24.draft.2', 'manual_obs_mungbean'::regclass, '[]'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', '马铃薯植株与块茎干物质', 'manual', 'potato', 'manual_obs_potato', '2026-11-24.draft.2', 'manual_obs_potato'::regclass, '[{"when":{"any_present":["tuber_sample_dry_mass_g"]},"require":["tuber_sample_ref","tuber_sample_fresh_mass_g"]},{"rule":"lte","left":"tuber_sample_dry_mass_g","right":"tuber_sample_fresh_mass_g","when_present":true}]'::jsonb),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', '油菜植株与角果籽粒', 'manual', 'rapeseed', 'manual_obs_rapeseed', '2026-11-24.draft.2', 'manual_obs_rapeseed'::regclass, '[]'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', '水稻植株与稻穗籽粒', 'manual', 'rice', 'manual_obs_rice', '2026-11-24.draft.2', 'manual_obs_rice'::regclass, '[]'::jsonb),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', '洋葱植株与鳞茎', 'manual', 'seed_onion', 'manual_obs_seed_onion', '2026-11-24.draft.2', 'manual_obs_seed_onion'::regclass, '[]'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', '大豆植株与荚粒', 'manual', 'soybean', 'manual_obs_soybean', '2026-11-24.draft.2', 'manual_obs_soybean'::regclass, '[]'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', '甜菜植株与干物质', 'manual', 'sugarbeet', 'manual_obs_sugarbeet', '2026-11-24.draft.2', 'manual_obs_sugarbeet'::regclass, '[{"when":{"any_present":["root_sample_dry_mass_g"]},"require":["root_sample_ref","root_sample_fresh_mass_g"]},{"rule":"lte","left":"root_sample_dry_mass_g","right":"root_sample_fresh_mass_g","when_present":true},{"when":{"any_present":["soluble_solids_brix"]},"require":["soluble_solids_method_ref"]}]'::jsonb),
    ('manual_obs_sunflower', '2026-11-24.draft.1', '向日葵植株与花盘籽实', 'manual', 'sunflower', 'manual_obs_sunflower', '2026-11-24.draft.2', 'manual_obs_sunflower'::regclass, '[]'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', '甘薯藤蔓与块根', 'manual', 'sweetpotato', 'manual_obs_sweetpotato', '2026-11-24.draft.2', 'manual_obs_sweetpotato'::regclass, '[]'::jsonb),
    ('manual_obs_tobacco', '2026-11-24.draft.1', '烟草植株与商品叶', 'manual', 'tobacco', 'manual_obs_tobacco', '2026-11-24.draft.2', 'manual_obs_tobacco'::regclass, '[]'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', '番茄植株与果穗果实', 'manual', 'tomato', 'manual_obs_tomato', '2026-11-24.draft.2', 'manual_obs_tomato'::regclass, '[]'::jsonb),
    ('manual_obs_watermelon', '2026-11-24.draft.1', '西瓜藤蔓与果实', 'manual', 'watermelon', 'manual_obs_watermelon', '2026-11-24.draft.2', 'manual_obs_watermelon'::regclass, '[]'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', '小麦植株与穗粒', 'manual', 'wheat', 'manual_obs_wheat', '2026-11-24.draft.2', 'manual_obs_wheat'::regclass, '[]'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', '气象采集', 'weather', NULL, 'third_party_weather', '2026-11-24.draft.2', 'third_party_snapshots'::regclass, '[]'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', '土壤采集', 'soil', NULL, 'third_party_soil', '2026-11-24.draft.2', 'third_party_snapshots'::regclass, '[]'::jsonb),
    ('third_party_satellite', '2026-11-24.draft.1', '卫星采集', 'satellite', NULL, 'third_party_satellite', '2026-11-24.draft.2', 'third_party_snapshots'::regclass, '[]'::jsonb);

-- 197 个人工字段、20 项第三方观测和 5 个第三方配置字段。未登记字段仅存在于表单明细。
INSERT INTO collection_item_fields (item_code, item_version, field_code, field_role, field_label, storage_column, observation_scales, read_only,
                                    unit_code, unit_label, validation_schema) VALUES
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'cut_date', 'evidence', '刈割日期', 'cut_date', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'stubble_height_cm', 'observation', '留茬高度', 'stubble_height_cm', ARRAY['quadrat']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'cut_fresh_mass_kg', 'observation', '刈割鲜重', 'cut_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'dry_matter_fraction', 'observation', '干物质质量分数', 'dry_matter_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'dry_matter_yield_kg_ha', 'derived', '干物质产量', 'dry_matter_yield_kg_ha', ARRAY['quadrat']::text[], true, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_atractylodes', '2026-11-24.draft.1', 'scientific_name', 'configuration', '实际物种学名', 'scientific_name', ARRAY['point', 'plant', 'quadrat', 'field_season']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_atractylodes', '2026-11-24.draft.1', 'rhizome_fresh_mass_kg', 'observation', '根茎鲜重', 'rhizome_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_atractylodes', '2026-11-24.draft.1', 'rhizome_dry_mass_kg', 'observation', '根茎干重', 'rhizome_dry_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_atractylodes', '2026-11-24.draft.1', 'drying_batch_ref', 'evidence', '干燥批次编号', 'drying_batch_ref', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_atractylodes', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_barley', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_barley', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_barley', '2026-11-24.draft.1', 'fertile_spikes_per_m2', 'observation', '每平方米有效穗数', 'fertile_spikes_per_m2', ARRAY['quadrat']::text[], false, 'count_m2', '个/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_barley', '2026-11-24.draft.1', 'grains_per_spike', 'observation', '每穗粒数', 'grains_per_spike', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_barley', '2026-11-24.draft.1', 'thousand_grain_mass_g', 'observation', '千粒重', 'thousand_grain_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_barley', '2026-11-24.draft.1', 'grain_moisture_fraction', 'observation', '籽粒含水率', 'grain_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'storage_root_count', 'observation', '样方块根数', 'storage_root_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'storage_root_fresh_mass_kg', 'observation', '样方块根鲜重', 'storage_root_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'dry_matter_fraction', 'observation', '干物质质量分数', 'dry_matter_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'sampled_area_m2', 'evidence', '有效采样面积', 'sampled_area_m2', ARRAY['quadrat']::text[], false, 'm2', 'm²', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'storage_root_yield_kg_ha', 'derived', '块根产量', 'storage_root_yield_kg_ha', ARRAY['quadrat']::text[], true, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_castor', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_castor', '2026-11-24.draft.1', 'raceme_order', 'observation', '果穗层次', 'raceme_order', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_castor', '2026-11-24.draft.1', 'capsule_count', 'observation', '蒴果数', 'capsule_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_castor', '2026-11-24.draft.1', 'threshed_seed_mass_kg', 'observation', '脱粒后种子重', 'threshed_seed_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_castor', '2026-11-24.draft.1', 'seed_moisture_fraction', 'observation', '籽粒含水率', 'seed_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_cotton', '2026-11-24.draft.1', 'plant_height', 'observation', '单株株高', 'plant_height', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cotton', '2026-11-24.draft.1', 'fruiting_branch_count', 'observation', '单株果枝数', 'fruiting_branch_count', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_cotton', '2026-11-24.draft.1', 'boll_count', 'observation', '单株棉铃数', 'boll_count', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_cotton', '2026-11-24.draft.1', 'open_boll_fraction', 'observation', '吐絮比例', 'open_boll_fraction', ARRAY['plant']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_cotton', '2026-11-24.draft.1', 'seed_cotton_mass_kg', 'observation', '籽棉质量', 'seed_cotton_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cotton', '2026-11-24.draft.1', 'lint_mass_kg', 'observation', '皮棉质量', 'lint_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'plant_height', 'observation', '单株株高', 'plant_height', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'production_use', 'configuration', '生产用途', 'production_use', ARRAY['plant', 'quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'marketable_pod_count', 'observation', '商品鲜荚数', 'marketable_pod_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'pod_length_cm', 'observation', '豆荚长度', 'pod_length_cm', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'marketable_pod_fresh_mass_kg', 'observation', '商品鲜荚重', 'marketable_pod_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'seeds_per_pod', 'observation', '每荚粒数', 'seeds_per_pod', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'threshed_seed_mass_kg', 'observation', '脱粒后种子重', 'threshed_seed_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'main_vine_length_cm', 'observation', '主蔓长度', 'main_vine_length_cm', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'node_position', 'observation', '节位', 'node_position', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'internode_length', 'observation', '单株节间长度', 'internode_length', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'marketable_fruit_count', 'observation', '商品果数量', 'marketable_fruit_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'fruit_length_cm', 'observation', '果长', 'fruit_length_cm', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'marketable_fruit_fresh_mass_kg', 'observation', '商品果鲜重', 'marketable_fruit_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'marketable_fruit_yield', 'observation', '样方商品果产量', 'marketable_fruit_yield', ARRAY['quadrat']::text[], false, 'kg_m2', 'kg/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'grade_code', 'configuration', '商品等级编码', 'grade_code', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_fababean', '2026-11-24.draft.1', 'plant_height', 'observation', '单株株高', 'plant_height', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_fababean', '2026-11-24.draft.1', 'production_use', 'configuration', '生产用途', 'production_use', ARRAY['plant', 'quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_fababean', '2026-11-24.draft.1', 'pods_per_plant', 'observation', '每株豆荚数', 'pods_per_plant', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_fababean', '2026-11-24.draft.1', 'seeds_per_pod', 'observation', '每荚粒数', 'seeds_per_pod', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_fababean', '2026-11-24.draft.1', 'seed_fresh_mass_kg', 'observation', '鲜籽质量', 'seed_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_fababean', '2026-11-24.draft.1', 'seed_dry_mass_kg', 'observation', '干籽质量', 'seed_dry_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_forage', '2026-11-24.draft.1', 'botanical_composition', 'configuration', '牧草物种组成', 'botanical_composition', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_forage', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_forage', '2026-11-24.draft.1', 'cut_date', 'evidence', '刈割日期', 'cut_date', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_forage', '2026-11-24.draft.1', 'cut_fresh_mass_kg', 'observation', '刈割鲜重', 'cut_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_forage', '2026-11-24.draft.1', 'cut_dry_mass_kg', 'observation', '刈割样品干重', 'cut_dry_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_forage', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'mature_pod_count', 'observation', '成熟荚果数', 'mature_pod_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'dry_pod_mass_kg', 'observation', '干荚重', 'dry_pod_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'shelled_kernel_mass_kg', 'observation', '脱壳籽仁质量', 'shelled_kernel_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'sampled_area_m2', 'evidence', '有效采样面积', 'sampled_area_m2', ARRAY['quadrat']::text[], false, 'm2', 'm²', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'pod_yield_kg_ha', 'derived', '荚果产量', 'pod_yield_kg_ha', ARRAY['quadrat']::text[], true, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'shelling_fraction', 'derived', '出仁率', 'shelling_fraction', ARRAY['quadrat']::text[], true, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_jerusalem_artichoke', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_jerusalem_artichoke', '2026-11-24.draft.1', 'tuber_count', 'observation', '样方块茎个数', 'tuber_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_jerusalem_artichoke', '2026-11-24.draft.1', 'tuber_fresh_mass_kg', 'observation', '样方块茎鲜重', 'tuber_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_jerusalem_artichoke', '2026-11-24.draft.1', 'tuber_dry_mass_kg', 'observation', '块茎干重', 'tuber_dry_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_jerusalem_artichoke', '2026-11-24.draft.1', 'sampled_area_m2', 'evidence', '有效采样面积', 'sampled_area_m2', ARRAY['quadrat']::text[], false, 'm2', 'm²', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'scientific_name', 'configuration', '实际物种学名', 'scientific_name', ARRAY['point', 'plant', 'quadrat', 'field_season']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'marketable_organ', 'configuration', '商品器官', 'marketable_organ', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'leaf_length', 'observation', '叶片长度', 'leaf_length', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'leaf_fresh_mass', 'observation', '单株叶鲜重', 'leaf_fresh_mass', ARRAY['plant']::text[], false, 'g_plant', 'g/株', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'marketable_fresh_mass_kg', 'observation', '商品部位鲜重', 'marketable_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'grade_code', 'configuration', '商品等级编码', 'grade_code', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'lai', 'observation', '叶面积指数', 'lai', ARRAY['field_season']::text[], false, 'm2_m2', 'm²/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'ear_height_cm', 'observation', '穗位高', 'ear_height_cm', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'ear_count', 'observation', '果穗数', 'ear_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'threshed_grain_mass_kg', 'observation', '脱粒后籽粒重', 'threshed_grain_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'grain_moisture_fraction', 'observation', '籽粒含水率', 'grain_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'moisture_basis', 'evidence', '含水率计量基准', 'moisture_basis', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'sampled_area_m2', 'evidence', '有效采样面积', 'sampled_area_m2', ARRAY['quadrat']::text[], false, 'm2', 'm²', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_maize', '2026-11-24.draft.1', 'production_use', 'configuration', '生产用途', 'production_use', ARRAY['plant', 'quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'scientific_name', 'configuration', '实际物种学名', 'scientific_name', ARRAY['point', 'plant', 'quadrat', 'field_season']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'medicine_name', 'configuration', '药材名', 'medicine_name', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'medicinal_organ', 'configuration', '药用部位', 'medicinal_organ', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'standard_ref', 'evidence', '采用的药材标准编号', 'standard_ref', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'organ_fresh_mass_kg', 'observation', '药用器官鲜重', 'organ_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'organ_dry_mass_kg', 'observation', '药用器官干重', 'organ_dry_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'processing_batch_ref', 'evidence', '药材处理批次编号', 'processing_batch_ref', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'scientific_name', 'configuration', '实际物种学名', 'scientific_name', ARRAY['point', 'plant', 'quadrat', 'field_season']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'production_use', 'configuration', '生产用途', 'production_use', ARRAY['plant', 'quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'cut_fresh_mass_kg', 'observation', '刈割鲜重', 'cut_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'cut_dry_mass_kg', 'observation', '刈割样品干重', 'cut_dry_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_mungbean', '2026-11-24.draft.1', 'plant_height', 'observation', '单株株高', 'plant_height', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_mungbean', '2026-11-24.draft.1', 'mature_pods_per_plant', 'observation', '每株成熟荚数', 'mature_pods_per_plant', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_mungbean', '2026-11-24.draft.1', 'seeds_per_pod', 'observation', '每荚粒数', 'seeds_per_pod', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_mungbean', '2026-11-24.draft.1', 'hundred_seed_mass_g', 'observation', '百粒重', 'hundred_seed_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_mungbean', '2026-11-24.draft.1', 'seed_moisture_fraction', 'observation', '籽粒含水率', 'seed_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'lai', 'observation', '叶面积指数', 'lai', ARRAY['field_season']::text[], false, 'm2_m2', 'm²/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'tuber_count', 'observation', '样方块茎个数', 'tuber_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'tuber_fresh_mass_kg', 'observation', '样方块茎鲜重', 'tuber_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'tuber_sample_ref', 'evidence', '块茎代表样编号', 'tuber_sample_ref', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'tuber_sample_fresh_mass_g', 'evidence', '同一块茎代表样鲜重', 'tuber_sample_fresh_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'tuber_sample_dry_mass_g', 'evidence', '同一块茎代表样烘干重', 'tuber_sample_dry_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'sampled_area_m2', 'evidence', '有效采样面积', 'sampled_area_m2', ARRAY['quadrat']::text[], false, 'm2', 'm²', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_potato', '2026-11-24.draft.1', 'tuber_dm_kg_ha', 'derived', '马铃薯单位面积块茎干物质', 'tuber_dm_kg_ha', ARRAY['field_season']::text[], true, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'silique_count', 'observation', '株上角果数', 'silique_count', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'seeds_per_silique', 'observation', '每角果粒数', 'seeds_per_silique', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'thousand_seed_mass_g', 'observation', '千粒重', 'thousand_seed_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'seed_moisture_fraction', 'observation', '籽粒含水率', 'seed_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', 'plant_height', 'observation', '单株株高', 'plant_height', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', 'lai', 'observation', '叶面积指数', 'lai', ARRAY['field_season']::text[], false, 'm2_m2', 'm²/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', 'fertile_panicle_count', 'observation', '有效穗数', 'fertile_panicle_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', 'grains_per_panicle', 'observation', '每穗粒数', 'grains_per_panicle', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', 'filled_grain_fraction', 'observation', '结实率', 'filled_grain_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_rice', '2026-11-24.draft.1', 'grain_mass_kg', 'observation', '籽粒样方质量', 'grain_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', 'production_use', 'configuration', '生产用途', 'production_use', ARRAY['plant', 'quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', 'leaf_count', 'observation', '单株叶片数', 'leaf_count', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', 'bulb_diameter_mm', 'observation', '鳞茎直径', 'bulb_diameter_mm', ARRAY['plant']::text[], false, 'mm', 'mm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', 'bulb_fresh_mass_kg', 'observation', '鳞茎鲜重', 'bulb_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', 'maturity_criterion', 'configuration', '成熟观察判据', 'maturity_criterion', ARRAY['plant']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'plant_height', 'observation', '单株株高', 'plant_height', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'lai', 'observation', '叶面积指数', 'lai', ARRAY['field_season']::text[], false, 'm2_m2', 'm²/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'production_use', 'configuration', '生产用途', 'production_use', ARRAY['plant', 'quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'pods_per_plant', 'observation', '每株豆荚数', 'pods_per_plant', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'seeds_per_pod', 'observation', '每荚粒数', 'seeds_per_pod', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'hundred_seed_mass_g', 'observation', '百粒重', 'hundred_seed_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'seed_moisture_fraction', 'observation', '籽粒含水率', 'seed_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'lai', 'observation', '叶面积指数', 'lai', ARRAY['field_season']::text[], false, 'm2_m2', 'm²/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'storage_root_fresh_mass_kg', 'observation', '样方贮藏根鲜重', 'storage_root_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'root_sample_ref', 'evidence', '贮藏根代表样编号', 'root_sample_ref', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'root_sample_fresh_mass_g', 'evidence', '同一贮藏根代表样鲜重', 'root_sample_fresh_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'root_sample_dry_mass_g', 'evidence', '同一贮藏根代表样烘干重', 'root_sample_dry_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'sampled_area_m2', 'evidence', '有效采样面积', 'sampled_area_m2', ARRAY['quadrat']::text[], false, 'm2', 'm²', '{"type":"number","exclusiveMinimum":0}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'soluble_solids_brix', 'observation', '可溶性固形物（°Bx）', 'soluble_solids_brix', ARRAY['quadrat']::text[], false, 'brix', '°Bx', '{"type":"number","minimum":0,"maximum":100}'::jsonb),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'soluble_solids_method_ref', 'evidence', '可溶性固形物测定方法', 'soluble_solids_method_ref', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'head_diameter_cm', 'observation', '花盘直径', 'head_diameter_cm', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'filled_achene_fraction', 'observation', '饱满籽实比例', 'filled_achene_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'threshed_achene_mass_kg', 'observation', '脱粒后籽实重', 'threshed_achene_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'achene_moisture_fraction', 'observation', '籽实含水率', 'achene_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'main_vine_length_cm', 'observation', '主蔓长度', 'main_vine_length_cm', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'marketable_storage_root_count', 'observation', '商品块根个数', 'marketable_storage_root_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'other_storage_root_count', 'observation', '非商品块根个数', 'other_storage_root_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'marketable_storage_root_fresh_mass_kg', 'observation', '商品块根鲜重', 'marketable_storage_root_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'other_storage_root_fresh_mass_kg', 'observation', '非商品块根鲜重', 'other_storage_root_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'storage_root_dry_matter_fraction', 'observation', '块根干物质质量分数', 'storage_root_dry_matter_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'leaf_position', 'observation', '叶位', 'leaf_position', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'leaf_length', 'observation', '叶片长度', 'leaf_length', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'leaf_width', 'observation', '叶片宽度', 'leaf_width', ARRAY['plant']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'leaf_fresh_mass', 'observation', '单株叶鲜重', 'leaf_fresh_mass', ARRAY['plant']::text[], false, 'g_plant', 'g/株', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'cured_leaf_mass_kg', 'observation', '烘烤后商品叶重', 'cured_leaf_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'grade_code', 'configuration', '商品等级编码', 'grade_code', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'fruit_truss_count', 'observation', '单株果穗数', 'fruit_truss_count', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'fruit_set_count', 'observation', '单株坐果数', 'fruit_set_count', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'marketable_fruit_count', 'observation', '商品果数量', 'marketable_fruit_count', ARRAY['quadrat']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'marketable_fruit_fresh_mass_kg', 'observation', '商品果鲜重', 'marketable_fruit_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'marketable_fruit_yield', 'observation', '样方商品果产量', 'marketable_fruit_yield', ARRAY['quadrat']::text[], false, 'kg_m2', 'kg/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'stem_diameter', 'observation', '单株茎粗', 'stem_diameter', ARRAY['plant']::text[], false, 'mm', 'mm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'stem_leaf_fresh_mass', 'observation', '茎叶总鲜重实测', 'stem_leaf_fresh_mass', ARRAY['plant']::text[], false, 'g_plant', 'g/株', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'grade_code', 'configuration', '商品等级编码', 'grade_code', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_watermelon', '2026-11-24.draft.1', 'canopy_cover', 'observation', '冠层覆盖度', 'canopy_cover', ARRAY['field_season']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('manual_obs_watermelon', '2026-11-24.draft.1', 'fruit_count_per_plant', 'observation', '单株果数', 'fruit_count_per_plant', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_watermelon', '2026-11-24.draft.1', 'ripe_fruit_fresh_mass_kg', 'observation', '成熟果鲜重', 'ripe_fruit_fresh_mass_kg', ARRAY['quadrat']::text[], false, 'kg', 'kg', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_watermelon', '2026-11-24.draft.1', 'marketable_fruit_yield', 'observation', '样方商品果产量', 'marketable_fruit_yield', ARRAY['quadrat']::text[], false, 'kg_m2', 'kg/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_watermelon', '2026-11-24.draft.1', 'grade_code', 'configuration', '商品等级编码', 'grade_code', ARRAY['quadrat']::text[], false, NULL, NULL, '{}'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'height_cm', 'observation', '点位株高', 'height_cm', ARRAY['point']::text[], false, 'cm', 'cm', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'lai', 'observation', '叶面积指数', 'lai', ARRAY['field_season']::text[], false, 'm2_m2', 'm²/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'agb_kg_ha', 'observation', '地上生物量', 'agb_kg_ha', ARRAY['field_season']::text[], false, 'kg_ha', 'kg/ha', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'fertile_spikes_per_m2', 'observation', '每平方米有效穗数', 'fertile_spikes_per_m2', ARRAY['quadrat']::text[], false, 'count_m2', '个/m²', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'grains_per_spike', 'observation', '每穗粒数', 'grains_per_spike', ARRAY['plant']::text[], false, 'count', '个', '{"type":"integer","minimum":0}'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'thousand_grain_mass_g', 'observation', '千粒重', 'thousand_grain_mass_g', ARRAY['quadrat']::text[], false, 'g', 'g', '{"type":"number","minimum":0}'::jsonb),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'grain_moisture_fraction', 'observation', '籽粒含水率', 'grain_moisture_fraction', ARRAY['quadrat']::text[], false, 'fraction', '比例，0–1', '{"type":"number","minimum":0,"maximum":1}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'metric_codes', 'configuration', '采集指标', NULL, ARRAY[]::text[], false, NULL, NULL, '{}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'temperature_minimum_daily', 'observation', '日最低气温', 'value', ARRAY['field_season']::text[], true, 'celsius', '℃', '{"type":"number"}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'temperature_maximum_daily', 'observation', '日最高气温', 'value', ARRAY['field_season']::text[], true, 'celsius', '℃', '{"type":"number"}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'temperature_mean_daily', 'observation', '日平均气温', 'value', ARRAY['field_season']::text[], true, 'celsius', '℃', '{"type":"number"}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'precipitation_daily', 'observation', '日降水量', 'value', ARRAY['field_season']::text[], true, 'mm', 'mm', '{"type":"number"}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'solar_radiation_daily', 'observation', '日太阳辐射', 'value', ARRAY['field_season']::text[], true, 'kj_m2', 'kJ/m²', '{"type":"number"}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'wind_speed_2m_daily', 'observation', '2米日风速', 'value', ARRAY['field_season']::text[], true, 'm_s', 'm/s', '{"type":"number"}'::jsonb),
    ('third_party_weather', '2026-11-24.draft.1', 'vapour_pressure_daily', 'observation', '日露点换算水汽压', 'value', ARRAY['field_season']::text[], true, 'kpa', 'kPa', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'metric_codes', 'configuration', '采集指标', NULL, ARRAY[]::text[], false, NULL, NULL, '{}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'depth', 'configuration', '土层', NULL, ARRAY[]::text[], false, NULL, NULL, '{}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_statistic', 'configuration', '统计方法', NULL, ARRAY[]::text[], true, NULL, NULL, '{}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_bdod', 'observation', '土壤容重', 'value', ARRAY['field_season']::text[], true, 'kg_dm3', 'kg/dm³', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_cec', 'observation', '土壤阳离子交换量', 'value', ARRAY['field_season']::text[], true, 'cmol_kg', 'cmol/kg', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_cfvo', 'observation', '土壤粗碎片体积分数', 'value', ARRAY['field_season']::text[], true, 'percent', '%', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_clay', 'observation', '土壤黏粒含量', 'value', ARRAY['field_season']::text[], true, 'percent', '%', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_phh2o', 'observation', '土壤pH（水提）', 'value', ARRAY['field_season']::text[], true, 'dimensionless', '无量纲', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_sand', 'observation', '土壤砂粒含量', 'value', ARRAY['field_season']::text[], true, 'percent', '%', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_silt', 'observation', '土壤粉粒含量', 'value', ARRAY['field_season']::text[], true, 'percent', '%', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_soc', 'observation', '土壤有机碳', 'value', ARRAY['field_season']::text[], true, 'g_kg', 'g/kg', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_wv0010', 'observation', '土壤10kPa持水量', 'value', ARRAY['field_season']::text[], true, 'fraction', '比例，0–1', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_wv0033', 'observation', '土壤33kPa持水量', 'value', ARRAY['field_season']::text[], true, 'fraction', '比例，0–1', '{"type":"number"}'::jsonb),
    ('third_party_soil', '2026-11-24.draft.1', 'soil_wv1500', 'observation', '土壤1500kPa持水量', 'value', ARRAY['field_season']::text[], true, 'fraction', '比例，0–1', '{"type":"number"}'::jsonb),
    ('third_party_satellite', '2026-11-24.draft.1', 'metric_codes', 'configuration', '采集指标', NULL, ARRAY[]::text[], false, NULL, NULL, '{}'::jsonb),
    ('third_party_satellite', '2026-11-24.draft.1', 'sentinel2_red_reflectance', 'observation', '哨兵2红光反射率（B04）', 'value', ARRAY['field_season']::text[], true, 'dimensionless', '无量纲', '{"type":"number"}'::jsonb),
    ('third_party_satellite', '2026-11-24.draft.1', 'sentinel2_nir_reflectance', 'observation', '哨兵2近红外反射率（B08）', 'value', ARRAY['field_season']::text[], true, 'dimensionless', '无量纲', '{"type":"number"}'::jsonb);

-- 57 条人工候选关系，20 条第三方关联，3 条缺字段候选。没有一条关系在此脚本中被发布或批准。
INSERT INTO collection_item_indicators (item_code, item_version, catalog_key, source_kind, source_code, source_version, source_sha256,
                                       unit_kind, field_code, proposed_field_code, mapping_kind, binding_state, review_note) VALUES
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_alfalfa', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', NULL, 'height_cm', 'direct', 'field_missing', '目前只有留茬高度。先核对标准点位株高规程，再补同口径字段。PEAQ 样方最高茎应另行登记。'),
    ('manual_obs_atractylodes', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_barley', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_barley', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_cassava', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_castor', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_cotton', '2026-11-24.draft.1', 'research_variable:plant_height@1.0.0', 'research_variable', 'plant_height', '1.0.0', 'a9194ae308bea19dd41686a57069d0b3a0a4dab2726c6b25d2217ba811d0b670', 'plant', 'plant_height', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_cowpea', '2026-11-24.draft.1', 'research_variable:plant_height@1.0.0', 'research_variable', 'plant_height', '1.0.0', 'a9194ae308bea19dd41686a57069d0b3a0a4dab2726c6b25d2217ba811d0b670', 'plant', 'plant_height', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'research_variable:internode_length@1.0.0', 'research_variable', 'internode_length', '1.0.0', '2a83fd300951f7fc78afcbfc34d29be42393e0e1d66ba29fd43a45af5efd6cf5', 'plant', 'internode_length', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_cucumber', '2026-11-24.draft.1', 'research_variable:marketable_fruit_yield@1.0.0', 'research_variable', 'marketable_fruit_yield', '1.0.0', '7544b2b93789f5bae01ab1e853265b52bc5cc40f2d43b147172d0cbd0f2f63a6', 'quadrat', 'marketable_fruit_yield', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_fababean', '2026-11-24.draft.1', 'research_variable:plant_height@1.0.0', 'research_variable', 'plant_height', '1.0.0', 'a9194ae308bea19dd41686a57069d0b3a0a4dab2726c6b25d2217ba811d0b670', 'plant', 'plant_height', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_forage', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_forage', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_groundnut', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_jerusalem_artichoke', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'research_variable:leaf_length@1.0.0', 'research_variable', 'leaf_length', '1.0.0', 'ea2831ab8d40bcc721176ca63449cd94941bff2841dfd35585b68ab6c4f6048f', 'plant', 'leaf_length', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_leafy_vegetable', '2026-11-24.draft.1', 'research_variable:leaf_fresh_mass@1.0.0', 'research_variable', 'leaf_fresh_mass', '1.0.0', 'aa7a08c6f2e6922e631c3286c4ca66c9ab38a7de407208b42fe25ae1c49b05f6', 'plant', 'leaf_fresh_mass', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_maize', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_maize', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_maize', '2026-11-24.draft.1', 'sampling_indicator:lai@1.0.0', 'sampling_indicator', 'lai', '1.0.0', '33d3e338766b32fd68873f2a15d0aa46a88bf3de55bfcd654b1c330f5b9afd55', 'field_season', 'lai', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_maize', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_medicinal_herb', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_melilotoides', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_mungbean', '2026-11-24.draft.1', 'research_variable:plant_height@1.0.0', 'research_variable', 'plant_height', '1.0.0', 'a9194ae308bea19dd41686a57069d0b3a0a4dab2726c6b25d2217ba811d0b670', 'plant', 'plant_height', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_potato', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_potato', '2026-11-24.draft.1', 'sampling_indicator:lai@1.0.0', 'sampling_indicator', 'lai', '1.0.0', '33d3e338766b32fd68873f2a15d0aa46a88bf3de55bfcd654b1c330f5b9afd55', 'field_season', 'lai', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_potato', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_potato', '2026-11-24.draft.1', 'sampling_indicator:tuber_dm_kg_ha@1.0.0', 'sampling_indicator', 'tuber_dm_kg_ha', '1.0.0', 'cd8ef158ced608bab5e04c475a095c5468e34eff35b205d00a9a2dd550aceee8', 'field_season', 'tuber_dm_kg_ha', NULL, 'derived', 'in_review', '核对马铃薯适用范围、有效采样面积、代表样干鲜重及破坏性采样规程。'),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_rapeseed', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_rice', '2026-11-24.draft.1', 'research_variable:plant_height@1.0.0', 'research_variable', 'plant_height', '1.0.0', 'a9194ae308bea19dd41686a57069d0b3a0a4dab2726c6b25d2217ba811d0b670', 'plant', 'plant_height', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_rice', '2026-11-24.draft.1', 'sampling_indicator:lai@1.0.0', 'sampling_indicator', 'lai', '1.0.0', '33d3e338766b32fd68873f2a15d0aa46a88bf3de55bfcd654b1c330f5b9afd55', 'field_season', 'lai', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_rice', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_seed_onion', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'research_variable:plant_height@1.0.0', 'research_variable', 'plant_height', '1.0.0', 'a9194ae308bea19dd41686a57069d0b3a0a4dab2726c6b25d2217ba811d0b670', 'plant', 'plant_height', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'sampling_indicator:lai@1.0.0', 'sampling_indicator', 'lai', '1.0.0', '33d3e338766b32fd68873f2a15d0aa46a88bf3de55bfcd654b1c330f5b9afd55', 'field_season', 'lai', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_soybean', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'sampling_indicator:lai@1.0.0', 'sampling_indicator', 'lai', '1.0.0', '33d3e338766b32fd68873f2a15d0aa46a88bf3de55bfcd654b1c330f5b9afd55', 'field_season', 'lai', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_sugarbeet', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_sunflower', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_sweetpotato', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'research_variable:leaf_length@1.0.0', 'research_variable', 'leaf_length', '1.0.0', 'ea2831ab8d40bcc721176ca63449cd94941bff2841dfd35585b68ab6c4f6048f', 'plant', 'leaf_length', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'research_variable:leaf_width@1.0.0', 'research_variable', 'leaf_width', '1.0.0', '57cf3d3a31afbb2f6d9b0d0c9a5acb56ca5b78cf156bb4494892d88a737b0d4f', 'plant', 'leaf_width', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_tobacco', '2026-11-24.draft.1', 'research_variable:leaf_fresh_mass@1.0.0', 'research_variable', 'leaf_fresh_mass', '1.0.0', 'aa7a08c6f2e6922e631c3286c4ca66c9ab38a7de407208b42fe25ae1c49b05f6', 'plant', 'leaf_fresh_mass', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'research_variable:marketable_fruit_yield@1.0.0', 'research_variable', 'marketable_fruit_yield', '1.0.0', '7544b2b93789f5bae01ab1e853265b52bc5cc40f2d43b147172d0cbd0f2f63a6', 'quadrat', 'marketable_fruit_yield', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'research_variable:stem_diameter@1.0.0', 'research_variable', 'stem_diameter', '1.0.0', '384e9cdfadb16d08685b4c6e56f8361efcbc3490cf15fd7c9d35a6bd53f26cca', 'plant', 'stem_diameter', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'research_variable:stem_leaf_fresh_mass@1.0.0', 'research_variable', 'stem_leaf_fresh_mass', '1.0.0', 'e90c14578c31a1bacd9e01a337c3adb063ad56348efc9ec9e4766b04a5e8c5d7', 'plant', 'stem_leaf_fresh_mass', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'research_variable:plant_leaf_area@1.0.0', 'research_variable', 'plant_leaf_area', '1.0.0', '0e48110c5ffac6a43156e814968e2d30fcac9a7bdb27797fafa253558a6dcacc', 'plant', NULL, 'plant_leaf_area', 'direct', 'field_missing', '已登记单株总叶面积。缺直接全叶面积字段，按所选规程新增。'),
    ('manual_obs_tomato', '2026-11-24.draft.1', 'research_variable:stem_fresh_mass@1.0.0', 'research_variable', 'stem_fresh_mass', '1.0.0', 'd2598a5376deaf422c2c373e05c689e6c05ae12a5a7c11884e131c9a4baf65b6', 'plant', NULL, 'stem_fresh_mass', 'direct', 'field_missing', '已登记单株茎鲜重。缺单独称茎字段，现有茎叶总鲜重不能替代。'),
    ('manual_obs_watermelon', '2026-11-24.draft.1', 'sampling_indicator:canopy_cover@1.0.0', 'sampling_indicator', 'canopy_cover', '1.0.0', '9f4897bce90f6fa697d4f390101b7698d4eb8d92a7337a0965d6c5bfa330796a', 'field_season', 'canopy_cover', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_watermelon', '2026-11-24.draft.1', 'research_variable:marketable_fruit_yield@1.0.0', 'research_variable', 'marketable_fruit_yield', '1.0.0', '7544b2b93789f5bae01ab1e853265b52bc5cc40f2d43b147172d0cbd0f2f63a6', 'quadrat', 'marketable_fruit_yield', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'sampling_indicator:height_cm@1.0.0', 'sampling_indicator', 'height_cm', '1.0.0', '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa', 'point', 'height_cm', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'sampling_indicator:lai@1.0.0', 'sampling_indicator', 'lai', '1.0.0', '33d3e338766b32fd68873f2a15d0aa46a88bf3de55bfcd654b1c330f5b9afd55', 'field_season', 'lai', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('manual_obs_wheat', '2026-11-24.draft.1', 'sampling_indicator:agb_kg_ha@1.0.0', 'sampling_indicator', 'agb_kg_ha', '1.0.0', '3dbc02d63215a298c35fbfd4ea2abe35a43ba7cb4e85102804261c98cc4e2570', 'field_season', 'agb_kg_ha', NULL, 'direct', 'in_review', '已有同代码、同单位且尺度相容的表单字段。需审核器官、规程及实际通道。'),
    ('third_party_weather', '2026-11-24.draft.1', 'variable_source:temperature_minimum_daily@1.0.0', 'variable_source', 'openmeteo_weather_temperature_minimum_daily', '1.0.0', '08f97fc8a6a86f7a916649b548fbacd542849aa40080a18ed61c5b81fe2bdd21', 'field_season', 'temperature_minimum_daily', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_weather', '2026-11-24.draft.1', 'variable_source:temperature_maximum_daily@1.0.0', 'variable_source', 'openmeteo_weather_temperature_maximum_daily', '1.0.0', 'f5de7995fa906fa85b57046c0359765baa0dde30e41f18cf4c164e1198f6dcd8', 'field_season', 'temperature_maximum_daily', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_weather', '2026-11-24.draft.1', 'variable_source:temperature_mean_daily@1.0.0', 'variable_source', 'openmeteo_weather_temperature_mean_daily', '1.0.0', '27b6e8044804d85c4a5ef2ba3dbeb47e567a9e28bc027414e7ef033ac9bed7a1', 'field_season', 'temperature_mean_daily', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_weather', '2026-11-24.draft.1', 'variable_source:precipitation_daily@1.0.0', 'variable_source', 'openmeteo_weather_precipitation_daily', '1.0.0', '0a2b99dc7b33a8bcc77346f22b32bbb22a523c335c5ef849dd5cdcb7cfe288d6', 'field_season', 'precipitation_daily', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_weather', '2026-11-24.draft.1', 'variable_source:solar_radiation_daily@1.0.0', 'variable_source', 'openmeteo_weather_solar_radiation_daily', '1.0.0', 'eecfcf54a5e8cbd69df8f2706676f1f5d3d555127deca4d1f77fe27254527c2b', 'field_season', 'solar_radiation_daily', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_weather', '2026-11-24.draft.1', 'variable_source:wind_speed_2m_daily@1.0.0', 'variable_source', 'openmeteo_weather_wind_speed_2m_daily', '1.0.0', 'd405b127f56021119b80248d33f20206b1d2875f25555750c3351b60816bd50f', 'field_season', 'wind_speed_2m_daily', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_weather', '2026-11-24.draft.1', 'variable_source:vapour_pressure_daily@1.0.0', 'variable_source', 'openmeteo_weather_vapour_pressure_daily', '1.0.0', 'c3047bcc9a4ba6eb5f0a48e048f358d19fd48fbd50d59a76e6f90b166d983733', 'field_season', 'vapour_pressure_daily', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_bdod@1.0.0', 'variable_source', 'soilgrids_reference_soil_bdod', '2.0.0', 'ee103c80b511e89279ef426f4697f759847d1e2717dfe68ed9ac18e5f20e6aa1', 'field_season', 'soil_bdod', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_cec@1.0.0', 'variable_source', 'soilgrids_reference_soil_cec', '2.0.0', 'fdd2e15e374a6ffbcaf3bf8c55df523126b37dd34b41c5d97908331dad8e0c43', 'field_season', 'soil_cec', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_cfvo@1.0.0', 'variable_source', 'soilgrids_reference_soil_cfvo', '2.0.0', 'd8420a1c5a0e61ee061965d8219637e85cdbd4cbd49c96397e41fa6ee2407287', 'field_season', 'soil_cfvo', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_clay@1.0.0', 'variable_source', 'soilgrids_reference_soil_clay', '2.0.0', '2db9da519ea62de917f012fa918b636b82468f552e2a2aac0fcedc0988b8450a', 'field_season', 'soil_clay', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_phh2o@1.0.0', 'variable_source', 'soilgrids_reference_soil_phh2o', '2.0.0', '347775eae64206ca19c1bc178dbadad6774e0060fd5081a527482dd6d5b9d8ba', 'field_season', 'soil_phh2o', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_sand@1.0.0', 'variable_source', 'soilgrids_reference_soil_sand', '2.0.0', '3d6fff2edae1a17bec882fa8061a33ffa61c7da3bf99aa0677dd44a18c5dae50', 'field_season', 'soil_sand', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_silt@1.0.0', 'variable_source', 'soilgrids_reference_soil_silt', '2.0.0', '975b52eb4a62446adf342dc2ff164a9c3960f718bad96597c000da990985e029', 'field_season', 'soil_silt', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_soc@1.0.0', 'variable_source', 'soilgrids_reference_soil_soc', '2.0.0', 'adb81f85c24a78f4863d3817c2469c4410c9ed66952dcd7293ca6bbc86e56535', 'field_season', 'soil_soc', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_wv0010@1.0.0', 'variable_source', 'soilgrids_reference_soil_wv0010', '2.0.0', '41f9a2d5168c3f8bdc983f321a733f6f9295691840d586c73d336369d8af1f0c', 'field_season', 'soil_wv0010', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_wv0033@1.0.0', 'variable_source', 'soilgrids_reference_soil_wv0033', '2.0.0', '643c1452d2c2f36573ccab820db15d36ed414844230bd9b4599cb871eface8a6', 'field_season', 'soil_wv0033', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_soil', '2026-11-24.draft.1', 'variable_source:soil_wv1500@1.0.0', 'variable_source', 'soilgrids_reference_soil_wv1500', '2.0.0', 'e72f7767652ff8bc3436b7b4f78c086bd24e908e4a035925ed48a39cabcb9ee0', 'field_season', 'soil_wv1500', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_satellite', '2026-11-24.draft.1', 'variable_source:sentinel2_red_reflectance@1.0.0', 'variable_source', 'sentinelhub_sentinel2_red_reflectance', '1.0.0', '8efdf9e54ea5904ec3b33db21cd84b8d20ac927b2dfa59358b16d527cb7c85fa', 'field_season', 'sentinel2_red_reflectance', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。'),
    ('third_party_satellite', '2026-11-24.draft.1', 'variable_source:sentinel2_nir_reflectance@1.0.0', 'variable_source', 'sentinelhub_sentinel2_nir_reflectance', '1.0.0', '1589ffd103202c9c176f71b64579a1c002bc558dd602b07bf593c0218c8b956b', 'field_season', 'sentinel2_nir_reflectance', NULL, 'direct', 'source_matched', '来源合同及表单指标已逐项对账。业务版本须发布，实际取数继续核对授权、时点和证据。');

-- 校验有实际存储列的字段均可在采集项引用的关系中找到。
DO $verify$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM collection_item_fields f
        JOIN collection_item_versions v USING (item_code, item_version)
        WHERE f.storage_column IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM pg_attribute a
            WHERE a.attrelid = v.storage_relation AND a.attname::text = f.storage_column
              AND a.attnum > 0 AND NOT a.attisdropped
        )
    ) THEN
        RAISE EXCEPTION 'Collection catalog field points to a column that is not in its storage relation';
    END IF;
    IF EXISTS (
        SELECT 1 FROM collection_item_indicators b
        JOIN collection_item_fields f USING (item_code, item_version, field_code)
        WHERE NOT (b.unit_kind = ANY(f.observation_scales))
    ) THEN
        RAISE EXCEPTION 'Collection catalog indicator does not match the field observation scale';
    END IF;
END;
$verify$;

COMMIT;
