-- 在已有业务采集草案库中增补现场测量字段和精确指标映射。
-- 先执行 2026-11-24 业务表单和采集项目录两个初始化脚本。
-- 历史地块字段、已发布表单和既有观测记录保留原口径。

BEGIN;
SET LOCAL search_path = business_collection_draft, pg_catalog;

DO $manual_scopes$
DECLARE
    binding record;
    scope_check text;
BEGIN
    FOR binding IN
        SELECT i.item_code, i.item_version, i.storage_relation,
               f.unit_code, f.unit_label, f.validation_schema,
               v.*, v.code || '_' || v.unit_kind AS new_field
        FROM collection_item_versions i
        JOIN collection_item_fields f USING (item_code, item_version)
        JOIN collection_item_indicators b USING (item_code, item_version, field_code)
        JOIN (VALUES
            ('canopy_cover', 'point', '冠层覆盖度（采集点）', 'fraction_value', 1, '034c6f45134a156cc77d71fcf6526abfc44ec88b00e35aabacdf95dfb37fd449'),
            ('lai', 'point', '叶面积指数（采集点）', 'nonnegative_value', 15, '94f99b1e335308d23ccc5671696ec2a419c5576b7c33bd4281f0b6dff73f33dd'),
            ('agb_kg_ha', 'quadrat', '地上生物量（样方）', 'nonnegative_value', NULL, '0b90efe2f6510d553ce7741e1b7811c276f1f77c18f3a1baec133f095d3f6c61'),
            ('tuber_dm_kg_ha', 'quadrat', '块茎干物质（样方）', 'nonnegative_value', NULL, 'f2d2395320e215b8cb6cdab636af8f47f19110e27bf7e950e9a851f55f51a22d')
        ) v(code, unit_kind, label, value_domain, valid_max, source_sha)
            ON b.catalog_key = 'sampling_indicator:' || v.code || '@1.0.0'
        WHERE i.collection_kind = 'manual' AND i.state = 'draft' AND b.unit_kind = 'field_season'
    LOOP
        scope_check := format('sample_kind = %L', binding.unit_kind);
        IF binding.valid_max IS NOT NULL THEN
            scope_check := scope_check || format(' AND %I <= %L::numeric', binding.new_field, binding.valid_max);
        END IF;
        IF binding.unit_kind = 'quadrat' THEN
            EXECUTE format('ALTER TABLE %s ADD COLUMN IF NOT EXISTS sampled_area_m2 positive_value', binding.storage_relation);
            INSERT INTO collection_item_fields (
                item_code, item_version, field_code, field_role, field_label, storage_column,
                observation_scales, read_only, unit_code, unit_label, validation_schema
            ) VALUES (
                binding.item_code, binding.item_version, 'sampled_area_m2', 'evidence', '有效采样面积', 'sampled_area_m2',
                ARRAY['quadrat'], false, 'm2', 'm²', '{"type":"number","exclusiveMinimum":0}'::jsonb
            ) ON CONFLICT (item_code, item_version, field_code) DO NOTHING;
            scope_check := scope_check || ' AND sampled_area_m2 IS NOT NULL';
            UPDATE collection_item_versions
            SET validation_rules = validation_rules || jsonb_build_array(jsonb_build_object(
                'when', jsonb_build_object('any_present', jsonb_build_array(binding.new_field)),
                'require', jsonb_build_array('sampled_area_m2')
            ))
            WHERE item_code = binding.item_code AND item_version = binding.item_version
              AND NOT (validation_rules @> jsonb_build_array(jsonb_build_object(
                  'when', jsonb_build_object('any_present', jsonb_build_array(binding.new_field))
              )));
        END IF;

        EXECUTE format('ALTER TABLE %s ADD COLUMN IF NOT EXISTS %I %I CHECK (%I IS NULL OR (%s))',
                       binding.storage_relation, binding.new_field, binding.value_domain, binding.new_field, scope_check);
        EXECUTE format('COMMENT ON COLUMN %s.%I IS %L', binding.storage_relation, binding.new_field, binding.label);
        UPDATE collection_item_versions SET form_version = '2026-11-25.draft.3'
        WHERE item_code = binding.item_code AND item_version = binding.item_version AND form_version = '2026-11-24.draft.2';

        INSERT INTO collection_item_fields (
            item_code, item_version, field_code, field_role, field_label, storage_column,
            observation_scales, read_only, unit_code, unit_label, validation_schema
        ) VALUES (
            binding.item_code, binding.item_version, binding.new_field, 'observation', binding.label, binding.new_field,
            ARRAY[binding.unit_kind], false, binding.unit_code, binding.unit_label,
            binding.validation_schema || jsonb_strip_nulls(jsonb_build_object('maximum', binding.valid_max))
        ) ON CONFLICT (item_code, item_version, field_code) DO NOTHING;

        INSERT INTO collection_item_indicators (
            item_code, item_version, catalog_key, source_kind, source_code, source_version, source_sha256,
            unit_kind, field_code, mapping_kind, binding_state, review_note
        ) VALUES (
            binding.item_code, binding.item_version, 'sampling_indicator:' || binding.code || '@1.1.0',
            'sampling_indicator', binding.code, '1.1.0', binding.source_sha,
            binding.unit_kind, binding.new_field, 'direct', 'source_matched', '现场观测尺度按新指标版本核对，发布前核验业务表单和采集规程'
        ) ON CONFLICT DO NOTHING;
    END LOOP;
END;
$manual_scopes$;

COMMIT;
