-- 里程碑关系审查：补齐三个准确人工指标的实体字段。
-- 在既有六个采集目录增量脚本之后执行；不发布草案，不改已冻结的任务。
BEGIN;
SET LOCAL search_path = business_collection_draft, pg_catalog;

ALTER TABLE manual_obs_alfalfa ADD COLUMN IF NOT EXISTS height_cm nonnegative_value
    CHECK (height_cm IS NULL OR (sample_kind = 'point' AND height_cm <= 500));
ALTER TABLE manual_obs_tomato ADD COLUMN IF NOT EXISTS plant_leaf_area nonnegative_value
    CHECK (plant_leaf_area IS NULL OR sample_kind = 'plant');
ALTER TABLE manual_obs_tomato ADD COLUMN IF NOT EXISTS stem_fresh_mass nonnegative_value
    CHECK (stem_fresh_mass IS NULL OR sample_kind = 'plant');
COMMENT ON COLUMN manual_obs_alfalfa.height_cm IS '株高，cm；保留准确目录的点位观测尺度，需实际测量规程及证据。';
COMMENT ON COLUMN manual_obs_tomato.plant_leaf_area IS '单株总叶面积，cm²/株；按单株身份直接量测，不是 LAI 或冠层投影。';
COMMENT ON COLUMN manual_obs_tomato.stem_fresh_mass IS '单株茎鲜重，g/株；排除根、叶和果实，不能用茎叶合重替代。';

CREATE TEMP TABLE milestone_form_fields (
    crop_code text, catalog_key text, source_sha256 text, field_code text,
    label text, unit_code text, unit_label text, unit_kind text, validation_schema jsonb
) ON COMMIT DROP;
INSERT INTO milestone_form_fields VALUES
    ('alfalfa', 'sampling_indicator:height_cm@1.0.0',
     '63a3973c5ad23bfe8ea049f45091ad324747c5c4f6c2f467515dc778382eaafa',
     'height_cm', '株高', 'cm', 'cm', 'point', '{"type":"number","minimum":0,"maximum":500}'),
    ('tomato', 'research_variable:plant_leaf_area@1.0.0',
     '0e48110c5ffac6a43156e814968e2d30fcac9a7bdb27797fafa253558a6dcacc',
     'plant_leaf_area', '总叶面积', 'cm2_plant', 'cm²/株', 'plant', '{"type":"number","minimum":0}'),
    ('tomato', 'research_variable:stem_fresh_mass@1.0.0',
     'd2598a5376deaf422c2c373e05c689e6c05ae12a5a7c11884e131c9a4baf65b6',
     'stem_fresh_mass', '茎鲜重', 'g_plant', 'g/株', 'plant', '{"type":"number","minimum":0}');

INSERT INTO collection_item_fields (
    item_code, item_version, field_code, field_role, field_label, storage_column,
    observation_scales, read_only, unit_code, unit_label, validation_schema
)
SELECT i.item_code, i.item_version, f.field_code, 'observation', f.label, f.field_code,
       ARRAY[f.unit_kind], false, f.unit_code, f.unit_label, f.validation_schema
FROM milestone_form_fields f JOIN collection_item_versions i ON i.crop_code = f.crop_code AND i.state = 'draft'
ON CONFLICT (item_code, item_version, field_code) DO NOTHING;

UPDATE collection_item_indicators b
SET field_code = f.field_code, proposed_field_code = NULL, binding_state = 'source_matched',
    review_note = '里程碑审查补齐实体字段、量纲和科学尺度；待业务规程审核，不自动取得执行资格。'
FROM milestone_form_fields f, collection_item_versions i
WHERE i.crop_code = f.crop_code AND i.state = 'draft' AND i.item_code = b.item_code
    AND i.item_version = b.item_version AND b.catalog_key = f.catalog_key
    AND b.source_sha256 = f.source_sha256 AND b.unit_kind = f.unit_kind AND b.binding_state = 'field_missing';

DO $verify$
BEGIN
    IF EXISTS (
        SELECT FROM milestone_form_fields m
        LEFT JOIN collection_item_versions i ON i.crop_code = m.crop_code AND i.state = 'draft'
        LEFT JOIN collection_item_fields f ON f.item_code = i.item_code AND f.item_version = i.item_version
            AND f.field_code = m.field_code
        LEFT JOIN collection_item_indicators b ON b.item_code = i.item_code AND b.item_version = i.item_version
            AND b.catalog_key = m.catalog_key AND b.source_sha256 = m.source_sha256 AND b.unit_kind = m.unit_kind
        WHERE f.field_code IS NULL OR f.unit_code IS DISTINCT FROM m.unit_code
            OR f.observation_scales IS DISTINCT FROM ARRAY[m.unit_kind] OR f.read_only
            OR f.validation_schema IS DISTINCT FROM m.validation_schema
            OR b.field_code IS DISTINCT FROM m.field_code OR b.binding_state <> 'source_matched'
    ) THEN
        RAISE EXCEPTION 'Milestone form fields do not match the exact indicator, unit, scale and schema';
    END IF;
END
$verify$;

UPDATE collection_item_versions SET form_version = '2026-11-25.draft.6'
WHERE state = 'draft' AND collection_kind = 'manual' AND form_version IN (
    '2026-11-25.draft.5', '2026-11-25.draft.6'
);
COMMIT;
