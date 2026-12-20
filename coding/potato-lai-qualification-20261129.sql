-- 精确审核马铃薯 LAI；完整行漂移拒绝，重放幂等，不改变研究或任务。
BEGIN;
SET LOCAL lock_timeout='5s';
LOCK TABLE collection_catalog.collection_item_indicators, collection_catalog.collection_item_versions IN SHARE ROW EXCLUSIVE MODE;
DO $audit$ DECLARE actual jsonb; changed integer; BEGIN
SELECT to_jsonb(q) INTO STRICT actual FROM (
    SELECT i.item_code, i.item_version, i.display_name, i.collection_kind, i.crop_code,
           i.form_code, i.form_version, i.state, i.validation_rules,
           b.catalog_key, b.source_kind, b.source_code, b.source_version, b.source_sha256,
           b.unit_kind, b.field_code, b.proposed_field_code, b.mapping_kind, b.binding_state,
           b.eligible_for_new_plan, b.field_label, b.observation_scales, b.read_only,
           b.unit_code, b.unit_label, b.validation_schema
    FROM collection_catalog.collection_item_versions i
    LEFT JOIN collection_catalog.collection_item_catalog_view b
        ON b.item_code = i.item_code AND b.item_version = i.item_version
        AND b.field_role IN (SELECT code FROM platform_classifications
                              WHERE family='COLLECTION_FIELD_ROLE' AND symbol IN ('OBSERVATION', 'DERIVED'))
    WHERE i.state <> 'retired'
    ORDER BY i.item_code, i.item_version, b.catalog_key, b.field_code
) q WHERE item_code=41000276 AND item_version=1 AND catalog_key='sampling_indicator:lai@1.1.0';
IF actual = $accepted${"item_code": 41000276, "item_version": 1, "display_name": "马铃薯植株与块茎干物质", "collection_kind": 1, "crop_code": 30000018, "form_code": 40000018, "form_version": 3, "state": "published", "validation_rules": [{"when": {"any_present": ["tuber_sample_dry_mass_g"]}, "require": ["tuber_sample_ref", "tuber_sample_fresh_mass_g"]}, {"left": "tuber_sample_dry_mass_g", "rule": "lte", "right": "tuber_sample_fresh_mass_g", "when_present": true}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}, {"when": {"any_present": ["tuber_dm_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}], "catalog_key": "sampling_indicator:lai@1.1.0", "source_kind": 401, "source_code": "lai", "source_version": "1.1.0", "source_sha256": "94f99b1e335308d23ccc5671696ec2a419c5576b7c33bd4281f0b6dff73f33dd", "unit_kind": 101, "field_code": "lai_point", "proposed_field_code": null, "mapping_kind": 601, "binding_state": "approved", "eligible_for_new_plan": true, "field_label": "叶面积指数", "observation_scales": [101], "read_only": false, "unit_code": 51000023, "unit_label": "m²/m²", "validation_schema": {"type": "number", "maximum": 15, "minimum": 0}}$accepted$::jsonb THEN RETURN; END IF;
IF actual IS DISTINCT FROM $expected${"item_code": 41000276, "item_version": 1, "display_name": "马铃薯植株与块茎干物质", "collection_kind": 1, "crop_code": 30000018, "form_code": 40000018, "form_version": 3, "state": "published", "validation_rules": [{"when": {"any_present": ["tuber_sample_dry_mass_g"]}, "require": ["tuber_sample_ref", "tuber_sample_fresh_mass_g"]}, {"left": "tuber_sample_dry_mass_g", "rule": "lte", "right": "tuber_sample_fresh_mass_g", "when_present": true}, {"when": {"any_present": ["agb_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}, {"when": {"any_present": ["tuber_dm_kg_ha_quadrat"]}, "require": ["sampled_area_m2"]}], "catalog_key": "sampling_indicator:lai@1.1.0", "source_kind": 401, "source_code": "lai", "source_version": "1.1.0", "source_sha256": "94f99b1e335308d23ccc5671696ec2a419c5576b7c33bd4281f0b6dff73f33dd", "unit_kind": 101, "field_code": "lai_point", "proposed_field_code": null, "mapping_kind": 601, "binding_state": "source_matched", "eligible_for_new_plan": false, "field_label": "叶面积指数", "observation_scales": [101], "read_only": false, "unit_code": 51000023, "unit_label": "m²/m²", "validation_schema": {"type": "number", "maximum": 15, "minimum": 0}}$expected$::jsonb THEN RAISE EXCEPTION 'Exact potato LAI mapping changed; qualification refused'; END IF;
UPDATE collection_catalog.collection_item_indicators
SET binding_state='approved', review_note='Exact mapping accepted: potato-lai-qualification-20261129.json; test_potato_lai_qualification.py'
WHERE item_code=41000276 AND item_version=1 AND catalog_key='sampling_indicator:lai@1.1.0' AND binding_state='source_matched';
GET DIAGNOSTICS changed=ROW_COUNT;
IF changed <> 1 THEN RAISE EXCEPTION 'Unexpected potato LAI mapping count'; END IF;
END $audit$;
COMMIT;
