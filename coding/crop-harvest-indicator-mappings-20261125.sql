-- 按收获器官补齐已有数值字段及准确科学指标映射。
-- 入库前执行既有业务表单、采集目录、现场观测尺度和环境指标扩展 SQL。
-- 仅处理草案表单，保持已发布采集项及已有原始称重字段。
BEGIN;
SET LOCAL search_path = business_collection_draft, pg_catalog;

ALTER TABLE manual_obs_sugarbeet
    ADD COLUMN IF NOT EXISTS storage_root_dry_mass_kg nonnegative_value
        CHECK (storage_root_dry_mass_kg IS NULL OR (sample_kind = 'quadrat'
            AND (storage_root_fresh_mass_kg IS NULL OR storage_root_dry_mass_kg <= storage_root_fresh_mass_kg))),
    ADD COLUMN IF NOT EXISTS root_sample_dry_matter_fraction fraction_value
        GENERATED ALWAYS AS (root_sample_dry_mass_g / NULLIF(root_sample_fresh_mass_g, 0)) STORED;
COMMENT ON COLUMN manual_obs_sugarbeet.storage_root_dry_mass_kg IS '样方整个储藏根收获样烘干总重，kg。';
COMMENT ON COLUMN manual_obs_sugarbeet.root_sample_dry_matter_fraction IS '同编号甜菜代表样干重与鲜重之比，两项称重不齐时留空。';

DO $new_fields$
BEGIN
    IF NOT EXISTS (SELECT FROM collection_item_versions WHERE collection_kind = 'manual' AND state = 'draft' HAVING count(DISTINCT crop_code) = 29) THEN
        RAISE EXCEPTION 'Expected 29 manual draft forms for the harvest audit';
    END IF;
    INSERT INTO collection_item_fields (item_code,item_version,field_code,field_role,field_label,storage_column,
                                        observation_scales,read_only,unit_code,unit_label,validation_schema)
    SELECT i.item_code,i.item_version,n.field_code,n.field_role,n.field_label,n.field_code,
           ARRAY['quadrat'],n.read_only,n.unit_code,n.unit_label,n.schema::jsonb
    FROM collection_item_versions i CROSS JOIN (VALUES
        ('storage_root_dry_mass_kg','observation','样方储藏根总干重',false,'kg','kg','{"type":"number","minimum":0}'),
        ('root_sample_dry_matter_fraction','derived','甜菜代表样干物质质量分数',true,'fraction','比例，0–1','{"type":"number","minimum":0,"maximum":1}')
    ) n(field_code,field_role,field_label,read_only,unit_code,unit_label,schema)
    WHERE i.crop_code = 'sugarbeet' AND i.state = 'draft'
    ON CONFLICT (item_code,item_version,field_code) DO NOTHING;
    UPDATE collection_item_versions
    SET display_name='甜菜植株与储藏根',
        validation_rules=CASE
            WHEN validation_rules @> '[{"rule":"lte","left":"storage_root_dry_mass_kg","right":"storage_root_fresh_mass_kg"}]'::jsonb
            THEN validation_rules
            ELSE validation_rules || '[{"rule":"lte","left":"storage_root_dry_mass_kg","right":"storage_root_fresh_mass_kg","when_present":true}]'::jsonb
        END
    WHERE crop_code='sugarbeet' AND state='draft';
END
$new_fields$;

CREATE TEMP TABLE harvest_indicator_bindings (
    crop_code text, field_code text, catalog_key text, source_code text, source_sha256 text,
    unit_code text, unit_kind text, mapping_kind text, promote boolean
) ON COMMIT DROP;

INSERT INTO harvest_indicator_bindings VALUES
    ('sugarbeet', 'storage_root_fresh_mass_kg', 'sampling_indicator:storage_root_fresh_mass_kg@1.0.0', 'storage_root_fresh_mass_kg', 'fc5fd0fdb42f4d5385bd7c0af8f3582f6d59d7186046feb97da48c29196c1687', 'kg', 'quadrat', 'direct', false),
    ('cassava', 'storage_root_fresh_mass_kg', 'sampling_indicator:storage_root_fresh_mass_kg@1.0.0', 'storage_root_fresh_mass_kg', 'fc5fd0fdb42f4d5385bd7c0af8f3582f6d59d7186046feb97da48c29196c1687', 'kg', 'quadrat', 'direct', false),
    ('sugarbeet', 'storage_root_dry_mass_kg', 'sampling_indicator:storage_root_dry_mass_kg@1.0.0', 'storage_root_dry_mass_kg', '2a36a01cdc4253cb6ef1ca703b42bb6f6aeeb4de0d94b59c72e4eee9800f1492', 'kg', 'quadrat', 'direct', false),
    ('sugarbeet', 'root_sample_fresh_mass_g', 'sampling_indicator:root_sample_fresh_mass_g@1.0.0', 'root_sample_fresh_mass_g', 'e0a322084499e89141c96c44af89f469b4b96869471632d4eb2acab29377e249', 'g', 'quadrat', 'direct', true),
    ('sugarbeet', 'root_sample_dry_mass_g', 'sampling_indicator:root_sample_dry_mass_g@1.0.0', 'root_sample_dry_mass_g', 'f8f9e4f91b249ce131aaa0b4917e0e5e90dfc6cb089db353ecd2ec65216a0539', 'g', 'quadrat', 'direct', true),
    ('sugarbeet', 'root_sample_dry_matter_fraction', 'sampling_indicator:root_sample_dry_matter_fraction@1.0.0', 'root_sample_dry_matter_fraction', '4f5534e13857bfefef60134d84381681e5376aa7e8c76462a3cbdae1f6c0d708', 'fraction', 'quadrat', 'derived', false),
    ('sugarbeet', 'soluble_solids_brix', 'sampling_indicator:soluble_solids_brix@1.0.0', 'soluble_solids_brix', '50660930dba459b2840f0acc2037f8e8d8f569c81fb5c5e5eec6d3405f131ae0', 'brix', 'quadrat', 'direct', false),
    ('cassava', 'storage_root_count', 'sampling_indicator:storage_root_count@1.0.0', 'storage_root_count', '602d31c72c01d7666463e427e4b1c4015cf5ec0ba89ad3440452fb872ed388b1', 'count', 'quadrat', 'direct', false),
    ('cassava', 'dry_matter_fraction', 'sampling_indicator:cassava_storage_root_dm_fraction@1.0.0', 'cassava_storage_root_dm_fraction', '3228106e13f9231bf925d92ef74ce3f7a5e8331761abed2c27cba439706b725d', 'fraction', 'quadrat', 'direct', false),
    ('cassava', 'storage_root_yield_kg_ha', 'sampling_indicator:storage_root_yield_kg_ha@1.0.0', 'storage_root_yield_kg_ha', '402d28b8e9fe0486ffc9fc73fa3508d49f1af1e59567d6823e2b92ff75b39222', 'kg_ha', 'quadrat', 'derived', false),
    ('sweetpotato', 'marketable_storage_root_count', 'sampling_indicator:marketable_storage_root_count@1.0.0', 'marketable_storage_root_count', 'b869e407c900f679b85ca6413e5803f18411eed267dff781b39fa3e7e26f511e', 'count', 'quadrat', 'direct', false),
    ('sweetpotato', 'other_storage_root_count', 'sampling_indicator:other_storage_root_count@1.0.0', 'other_storage_root_count', 'a576b9f9aa6da0d055205187069160e0f9f32037909916141495d560d3a20222', 'count', 'quadrat', 'direct', false),
    ('sweetpotato', 'marketable_storage_root_fresh_mass_kg', 'sampling_indicator:marketable_storage_root_fresh_mass_kg@1.0.0', 'marketable_storage_root_fresh_mass_kg', '9e71d7085d93d7fcfe609bff4926d17522f413cf4a27d5e902af919e96ba7956', 'kg', 'quadrat', 'direct', false),
    ('sweetpotato', 'other_storage_root_fresh_mass_kg', 'sampling_indicator:other_storage_root_fresh_mass_kg@1.0.0', 'other_storage_root_fresh_mass_kg', 'a163c9f4bb3dc081718f8e4202ed0aec6a6f8b7fbf9f7f144eb1961ea20828b5', 'kg', 'quadrat', 'direct', false),
    ('sweetpotato', 'storage_root_dry_matter_fraction', 'sampling_indicator:storage_root_dry_matter_fraction@1.0.0', 'storage_root_dry_matter_fraction', '68daaf63da6bab80e790f51bf2e24f3e24b545d65a9ebaf53b8711b090294b35', 'fraction', 'quadrat', 'direct', false),
    ('potato', 'tuber_count', 'sampling_indicator:tuber_count@1.0.0', 'tuber_count', '574b4def6adc83a624e678d9f892e904d72a3bd2fa0272119709c1385a884a7d', 'count', 'quadrat', 'direct', false),
    ('jerusalem_artichoke', 'tuber_count', 'sampling_indicator:tuber_count@1.0.0', 'tuber_count', '574b4def6adc83a624e678d9f892e904d72a3bd2fa0272119709c1385a884a7d', 'count', 'quadrat', 'direct', false),
    ('potato', 'tuber_fresh_mass_kg', 'sampling_indicator:tuber_fresh_mass_kg@1.0.0', 'tuber_fresh_mass_kg', '61c93649a3c3cbdfbcec4dbf69329b88b3942bc60d5b2d68472f4bfb2849d2d1', 'kg', 'quadrat', 'direct', false),
    ('jerusalem_artichoke', 'tuber_fresh_mass_kg', 'sampling_indicator:tuber_fresh_mass_kg@1.0.0', 'tuber_fresh_mass_kg', '61c93649a3c3cbdfbcec4dbf69329b88b3942bc60d5b2d68472f4bfb2849d2d1', 'kg', 'quadrat', 'direct', false),
    ('jerusalem_artichoke', 'tuber_dry_mass_kg', 'sampling_indicator:tuber_dry_mass_kg@1.0.0', 'tuber_dry_mass_kg', '5c6a9034889b42caeabdfeb247890af2685035e9daf08e379a32b76802004eb6', 'kg', 'quadrat', 'direct', false),
    ('potato', 'tuber_sample_fresh_mass_g', 'sampling_indicator:tuber_sample_fresh_mass_g@1.0.0', 'tuber_sample_fresh_mass_g', '111cd94ace5ff6ca4315a0b610d196c04d8ebe9fbc39c10cf3411da02de214a5', 'g', 'quadrat', 'direct', true),
    ('potato', 'tuber_sample_dry_mass_g', 'sampling_indicator:tuber_sample_dry_mass_g@1.0.0', 'tuber_sample_dry_mass_g', 'a3fb248b05872f943daa40b857436cf6d3c343419fa6abc225e812d8dfc33bd9', 'g', 'quadrat', 'direct', true),
    ('atractylodes', 'rhizome_fresh_mass_kg', 'sampling_indicator:rhizome_fresh_mass_kg@1.0.0', 'rhizome_fresh_mass_kg', 'fe96d588801da3b756f920277509ac5b2ec817a10d20b543f2403a362c7fdcb4', 'kg', 'quadrat', 'direct', false),
    ('atractylodes', 'rhizome_dry_mass_kg', 'sampling_indicator:rhizome_dry_mass_kg@1.0.0', 'rhizome_dry_mass_kg', '5bdfa0c4b76775b2a5b8f197add4fbfd43897b86d876b4fbaddf229778479106', 'kg', 'quadrat', 'direct', false),
    ('seed_onion', 'bulb_diameter_mm', 'sampling_indicator:bulb_diameter_mm@1.0.0', 'bulb_diameter_mm', '58825a8df9912ed3b563c3a896f30a8825d7b65baa9929c35b426ba3e8ed197e', 'mm', 'plant', 'direct', false),
    ('seed_onion', 'bulb_fresh_mass_kg', 'sampling_indicator:bulb_fresh_mass_kg@1.0.0', 'bulb_fresh_mass_kg', 'b2a1ab23923b768911c497d3eb0062705273b1532127d85e0f7eda10b6a343f4', 'kg', 'quadrat', 'direct', false),
    ('seed_onion', 'leaf_count', 'sampling_indicator:leaf_count@1.0.0', 'leaf_count', '3be5ca969db4f805f4aa13a31379654efb1441636435075aa1b84e9ac8b4048d', 'count', 'plant', 'direct', false),
    ('groundnut', 'mature_pod_count', 'sampling_indicator:mature_pod_count@1.0.0', 'mature_pod_count', '57ebdbab29d3a6b476e2c322c8a1709090d782f6e8046cc911b879f1f7887825', 'count', 'quadrat', 'direct', false),
    ('groundnut', 'dry_pod_mass_kg', 'sampling_indicator:dry_pod_mass_kg@1.0.0', 'dry_pod_mass_kg', '351733584038a06edc9531291c48ec051899c793ad747d680f368ec0518468f5', 'kg', 'quadrat', 'direct', false),
    ('groundnut', 'shelled_kernel_mass_kg', 'sampling_indicator:shelled_kernel_mass_kg@1.0.0', 'shelled_kernel_mass_kg', 'e457b298898eca7ecdbd317e354bde203f8cbde271d1fa6cf62118436487728a', 'kg', 'quadrat', 'direct', false),
    ('groundnut', 'pod_yield_kg_ha', 'sampling_indicator:pod_yield_kg_ha@1.0.0', 'pod_yield_kg_ha', '19d2b5053281c76c7e0f7dcfc5f7bb3182a7d469a8ba214841ea593a2a49a3ef', 'kg_ha', 'quadrat', 'derived', false),
    ('groundnut', 'shelling_fraction', 'sampling_indicator:shelling_fraction@1.0.0', 'shelling_fraction', '08d82eb7e8832f1c9d3a8af801295896807d80f01c44ff103bc46e8f7085a028', 'fraction', 'quadrat', 'derived', false),
    ('barley', 'fertile_spikes_per_m2', 'sampling_indicator:fertile_spikes_per_m2@1.0.0', 'fertile_spikes_per_m2', 'a9c5501b35ad37eebb9f2f04f1f7c87f8aba53104c09e48734b62b6343515ec6', 'count_m2', 'quadrat', 'direct', false),
    ('wheat', 'fertile_spikes_per_m2', 'sampling_indicator:fertile_spikes_per_m2@1.0.0', 'fertile_spikes_per_m2', 'a9c5501b35ad37eebb9f2f04f1f7c87f8aba53104c09e48734b62b6343515ec6', 'count_m2', 'quadrat', 'direct', false),
    ('barley', 'grains_per_spike', 'sampling_indicator:grains_per_spike@1.0.0', 'grains_per_spike', 'b0acaba043ede50558957cd7be767d1fde079dca9e32944da31d0ac776b66481', 'count', 'plant', 'direct', false),
    ('wheat', 'grains_per_spike', 'sampling_indicator:grains_per_spike@1.0.0', 'grains_per_spike', 'b0acaba043ede50558957cd7be767d1fde079dca9e32944da31d0ac776b66481', 'count', 'plant', 'direct', false),
    ('barley', 'thousand_grain_mass_g', 'sampling_indicator:thousand_grain_mass_g@1.0.0', 'thousand_grain_mass_g', '1185c16992c683aa7d29ae98a6449dd7f3abe0804dc3b249d14cca6437c7f90c', 'g', 'quadrat', 'direct', false),
    ('wheat', 'thousand_grain_mass_g', 'sampling_indicator:thousand_grain_mass_g@1.0.0', 'thousand_grain_mass_g', '1185c16992c683aa7d29ae98a6449dd7f3abe0804dc3b249d14cca6437c7f90c', 'g', 'quadrat', 'direct', false),
    ('barley', 'grain_moisture_fraction', 'sampling_indicator:grain_moisture_fraction@1.0.0', 'grain_moisture_fraction', '8bc067c4784f2930b5c0afde5877aff545aee1356bbe39054a1b9481f8f7da83', 'fraction', 'quadrat', 'direct', false),
    ('maize', 'grain_moisture_fraction', 'sampling_indicator:grain_moisture_fraction@1.0.0', 'grain_moisture_fraction', '8bc067c4784f2930b5c0afde5877aff545aee1356bbe39054a1b9481f8f7da83', 'fraction', 'quadrat', 'direct', false),
    ('wheat', 'grain_moisture_fraction', 'sampling_indicator:grain_moisture_fraction@1.0.0', 'grain_moisture_fraction', '8bc067c4784f2930b5c0afde5877aff545aee1356bbe39054a1b9481f8f7da83', 'fraction', 'quadrat', 'direct', false),
    ('maize', 'ear_count', 'sampling_indicator:ear_count@1.0.0', 'ear_count', '9610637aca4103e78083725e6dce4318c9fb6102da2c8b8ff9834debf5a3bb43', 'count', 'quadrat', 'direct', false),
    ('maize', 'ear_height_cm', 'sampling_indicator:ear_height_cm@1.0.0', 'ear_height_cm', 'b9623054efac4f3fa856885705ddf0bc69f80bb3ff690567283632dbe01bf037', 'cm', 'plant', 'direct', false),
    ('maize', 'threshed_grain_mass_kg', 'sampling_indicator:threshed_grain_mass_kg@1.0.0', 'threshed_grain_mass_kg', '8d196cbab51c1f389bb226abcb96a3c7d58852c41d16f6b557931eff9fc152be', 'kg', 'quadrat', 'direct', false),
    ('rice', 'fertile_panicle_count', 'sampling_indicator:fertile_panicle_count@1.0.0', 'fertile_panicle_count', 'a2d804ff9461e23865a4c9203e4a6c3bbff268d80599db26154dc08288701228', 'count', 'quadrat', 'direct', false),
    ('rice', 'grains_per_panicle', 'sampling_indicator:grains_per_panicle@1.0.0', 'grains_per_panicle', 'cb14a974780a79aadb970fac35cdd80cc14a0e7b6081b3a482b306c5983a7c9c', 'count', 'plant', 'direct', false),
    ('rice', 'filled_grain_fraction', 'sampling_indicator:filled_grain_fraction@1.0.0', 'filled_grain_fraction', 'a0f8495d0c9d36de6c49fdb6e01589fc9c9eca859ef8fb1b20e259e60e55830c', 'fraction', 'quadrat', 'direct', false),
    ('rice', 'grain_mass_kg', 'sampling_indicator:grain_mass_kg@1.0.0', 'grain_mass_kg', 'c1be7be88c94765f34adffe28f3f9e9dbacb906304390d401d22ca292043e9b0', 'kg', 'quadrat', 'direct', false),
    ('castor', 'raceme_order', 'sampling_indicator:raceme_order@1.0.0', 'raceme_order', '72447d009bc30158aeb29517a6d79b0371dbfc56d6886d683cca62d15a93b31a', 'count', 'plant', 'direct', false),
    ('castor', 'capsule_count', 'sampling_indicator:capsule_count@1.0.0', 'capsule_count', 'e25080789eedb2df42c70801ad681a482d75734acbb00f3089492b0214291a87', 'count', 'quadrat', 'direct', false),
    ('castor', 'seed_moisture_fraction', 'sampling_indicator:seed_moisture_fraction@1.0.0', 'seed_moisture_fraction', '0d2b9a0885f256321a1e579dd5bb409ac2c579b417cad7e0629ee604620a4974', 'fraction', 'quadrat', 'direct', false),
    ('mungbean', 'seed_moisture_fraction', 'sampling_indicator:seed_moisture_fraction@1.0.0', 'seed_moisture_fraction', '0d2b9a0885f256321a1e579dd5bb409ac2c579b417cad7e0629ee604620a4974', 'fraction', 'quadrat', 'direct', false),
    ('rapeseed', 'seed_moisture_fraction', 'sampling_indicator:seed_moisture_fraction@1.0.0', 'seed_moisture_fraction', '0d2b9a0885f256321a1e579dd5bb409ac2c579b417cad7e0629ee604620a4974', 'fraction', 'quadrat', 'direct', false),
    ('soybean', 'seed_moisture_fraction', 'sampling_indicator:seed_moisture_fraction@1.0.0', 'seed_moisture_fraction', '0d2b9a0885f256321a1e579dd5bb409ac2c579b417cad7e0629ee604620a4974', 'fraction', 'quadrat', 'direct', false),
    ('castor', 'threshed_seed_mass_kg', 'sampling_indicator:threshed_seed_mass_kg@1.0.0', 'threshed_seed_mass_kg', '985772414b12c90eda2c22aacb92ca1caa54695d0130c9b7c21baa59062a187c', 'kg', 'quadrat', 'direct', false),
    ('cowpea', 'threshed_seed_mass_kg', 'sampling_indicator:threshed_seed_mass_kg@1.0.0', 'threshed_seed_mass_kg', '985772414b12c90eda2c22aacb92ca1caa54695d0130c9b7c21baa59062a187c', 'kg', 'quadrat', 'direct', false),
    ('cowpea', 'marketable_pod_count', 'sampling_indicator:marketable_pod_count@1.0.0', 'marketable_pod_count', '6fb71576f1cbe8b2816a7fd16bec014ce9891bbf90494ec7531a93cf29fd3d91', 'count', 'quadrat', 'direct', false),
    ('cowpea', 'marketable_pod_fresh_mass_kg', 'sampling_indicator:marketable_pod_fresh_mass_kg@1.0.0', 'marketable_pod_fresh_mass_kg', '025bd93b0a5f3f3ddb010015672e1171fed6617308ee3de18d3563ecf4ddd262', 'kg', 'quadrat', 'direct', false),
    ('cowpea', 'pod_length_cm', 'sampling_indicator:pod_length_cm@1.0.0', 'pod_length_cm', 'b9499f48c10f700798d6e3928624b10bc24349344fa176d64083f2ee6482858a', 'cm', 'plant', 'direct', false),
    ('cowpea', 'seeds_per_pod', 'sampling_indicator:seeds_per_pod@1.0.0', 'seeds_per_pod', '4d7ba9bc28c973e544e3ef588ec7da6e50f28cfb8f95e169643cbb69d7eb7569', 'count', 'plant', 'direct', false),
    ('fababean', 'seeds_per_pod', 'sampling_indicator:seeds_per_pod@1.0.0', 'seeds_per_pod', '4d7ba9bc28c973e544e3ef588ec7da6e50f28cfb8f95e169643cbb69d7eb7569', 'count', 'plant', 'direct', false),
    ('mungbean', 'seeds_per_pod', 'sampling_indicator:seeds_per_pod@1.0.0', 'seeds_per_pod', '4d7ba9bc28c973e544e3ef588ec7da6e50f28cfb8f95e169643cbb69d7eb7569', 'count', 'plant', 'direct', false),
    ('soybean', 'seeds_per_pod', 'sampling_indicator:seeds_per_pod@1.0.0', 'seeds_per_pod', '4d7ba9bc28c973e544e3ef588ec7da6e50f28cfb8f95e169643cbb69d7eb7569', 'count', 'plant', 'direct', false),
    ('fababean', 'pods_per_plant', 'sampling_indicator:pods_per_plant@1.0.0', 'pods_per_plant', 'cae63072b260ca7122625fe6133cf543d309eea01543c8dbb7006afcfe4b2514', 'count', 'plant', 'direct', false),
    ('soybean', 'pods_per_plant', 'sampling_indicator:pods_per_plant@1.0.0', 'pods_per_plant', 'cae63072b260ca7122625fe6133cf543d309eea01543c8dbb7006afcfe4b2514', 'count', 'plant', 'direct', false),
    ('fababean', 'seed_fresh_mass_kg', 'sampling_indicator:seed_fresh_mass_kg@1.0.0', 'seed_fresh_mass_kg', '8feff3b21657e79767f2db1b066960633af610cabd6039bfefbb8fe56f30ad97', 'kg', 'quadrat', 'direct', false),
    ('fababean', 'seed_dry_mass_kg', 'sampling_indicator:seed_dry_mass_kg@1.0.0', 'seed_dry_mass_kg', '499645fd2f5b8999e892f7525317c0ece9f7dfc4ce97c8ea41b255c1362a1453', 'kg', 'quadrat', 'direct', false),
    ('mungbean', 'hundred_seed_mass_g', 'sampling_indicator:hundred_seed_mass_g@1.0.0', 'hundred_seed_mass_g', '8eca07ee374fa00727892d777f38cc1542f7a0def2b7b51bce2a48a22848e26c', 'g', 'quadrat', 'direct', false),
    ('soybean', 'hundred_seed_mass_g', 'sampling_indicator:hundred_seed_mass_g@1.0.0', 'hundred_seed_mass_g', '8eca07ee374fa00727892d777f38cc1542f7a0def2b7b51bce2a48a22848e26c', 'g', 'quadrat', 'direct', false),
    ('mungbean', 'mature_pods_per_plant', 'sampling_indicator:mature_pods_per_plant@1.0.0', 'mature_pods_per_plant', '8f3d9c5e98cb1a20fe53c9b05afefbf01bbbca50df9f7d6258668fc5187ddabe', 'count', 'plant', 'direct', false),
    ('rapeseed', 'silique_count', 'sampling_indicator:silique_count@1.0.0', 'silique_count', '6126daebaeb92bdbb7b9979775fb18d6436bc4556315cdb22f5bd13454ab1fbb', 'count', 'plant', 'direct', false),
    ('rapeseed', 'seeds_per_silique', 'sampling_indicator:seeds_per_silique@1.0.0', 'seeds_per_silique', '48a8f940e99ab328af3065057be4b4eb808c01e442e20829ebab116e58b43d6d', 'count', 'plant', 'direct', false),
    ('rapeseed', 'thousand_seed_mass_g', 'sampling_indicator:thousand_seed_mass_g@1.0.0', 'thousand_seed_mass_g', 'b331778ef094e4ae0b9666f249f00f3d75a6774e7d0ed88d6b60baef1ce39612', 'g', 'quadrat', 'direct', false),
    ('sunflower', 'head_diameter_cm', 'sampling_indicator:head_diameter_cm@1.0.0', 'head_diameter_cm', 'a0ead54c077cee8148141155ef4d7f80c618ce8048aa95ec031bc03e5c78a6bf', 'cm', 'plant', 'direct', false),
    ('sunflower', 'filled_achene_fraction', 'sampling_indicator:filled_achene_fraction@1.0.0', 'filled_achene_fraction', 'd43c2f3a5a9311515922a040eca256bcd43a3b84701f037f2aca2233cdae6842', 'fraction', 'quadrat', 'direct', false),
    ('sunflower', 'threshed_achene_mass_kg', 'sampling_indicator:threshed_achene_mass_kg@1.0.0', 'threshed_achene_mass_kg', 'b37d11d0081694dcc2b41d39c2f135234cf264a1f7f51aa932b39a960f147488', 'kg', 'quadrat', 'direct', false),
    ('sunflower', 'achene_moisture_fraction', 'sampling_indicator:achene_moisture_fraction@1.0.0', 'achene_moisture_fraction', '6add4cb2ebfb006f19fac084d47feee91f8cff1690d0e21f03e79c2900688afa', 'fraction', 'quadrat', 'direct', false),
    ('cotton', 'fruiting_branch_count', 'sampling_indicator:fruiting_branch_count@1.0.0', 'fruiting_branch_count', 'eae207ab91b75f72201ae0f2475292201c4459c2e6c105d4df91e42934f8f523', 'count', 'plant', 'direct', false),
    ('cotton', 'boll_count', 'sampling_indicator:boll_count@1.0.0', 'boll_count', '51190706c1cac94e7462b4c051cba9d01e4c7d4de9d66609bb7deeea0385c413', 'count', 'plant', 'direct', false),
    ('cotton', 'open_boll_fraction', 'sampling_indicator:open_boll_fraction@1.0.0', 'open_boll_fraction', 'f607428ff872fa1eee86c0915c13f4b7e1bcf7d437501bee9f5346e72c528424', 'fraction', 'plant', 'direct', false),
    ('cotton', 'seed_cotton_mass_kg', 'sampling_indicator:seed_cotton_mass_kg@1.0.0', 'seed_cotton_mass_kg', '54263a25be10641a0bea2a1284d8e6b924e4b3fe28c6566fbe00701335079222', 'kg', 'quadrat', 'direct', false),
    ('cotton', 'lint_mass_kg', 'sampling_indicator:lint_mass_kg@1.0.0', 'lint_mass_kg', 'ec2cdb62133ec862b7356ac45bd7beedfd2d6607ef7bdaba1553b8c4e7a7c572', 'kg', 'quadrat', 'direct', false),
    ('cucumber', 'main_vine_length_cm', 'sampling_indicator:main_vine_length_cm@1.0.0', 'main_vine_length_cm', '5ff731599bba0fca9db378f940ef73356e8242c9122da42f90d54620f7dc8834', 'cm', 'plant', 'direct', false),
    ('sweetpotato', 'main_vine_length_cm', 'sampling_indicator:main_vine_length_cm@1.0.0', 'main_vine_length_cm', '5ff731599bba0fca9db378f940ef73356e8242c9122da42f90d54620f7dc8834', 'cm', 'plant', 'direct', false),
    ('cucumber', 'node_position', 'sampling_indicator:node_position@1.0.0', 'node_position', 'be20ace1fe4d58c2662732ff03c10cd3dfa94f4e98a31f2c3c15e292a4321f19', 'count', 'plant', 'direct', false),
    ('cucumber', 'fruit_length_cm', 'sampling_indicator:fruit_length_cm@1.0.0', 'fruit_length_cm', '1e471551aaa0e88c33aab09e6447138859bfd3a4430b17c11d2ae42ba70db4c3', 'cm', 'plant', 'direct', false),
    ('cucumber', 'marketable_fruit_count', 'sampling_indicator:marketable_fruit_count@1.0.0', 'marketable_fruit_count', '05d882015b03d8152279e1e731eb1afca5f1740703f222142ca23b7a7a30b1a3', 'count', 'quadrat', 'direct', false),
    ('tomato', 'marketable_fruit_count', 'sampling_indicator:marketable_fruit_count@1.0.0', 'marketable_fruit_count', '05d882015b03d8152279e1e731eb1afca5f1740703f222142ca23b7a7a30b1a3', 'count', 'quadrat', 'direct', false),
    ('cucumber', 'marketable_fruit_fresh_mass_kg', 'sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0', 'marketable_fruit_fresh_mass_kg', 'e7c6c7cc8e0af117420384da45103a27bf45f69818be3da8e89ed6d5d0f6d277', 'kg', 'quadrat', 'direct', false),
    ('tomato', 'marketable_fruit_fresh_mass_kg', 'sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0', 'marketable_fruit_fresh_mass_kg', 'e7c6c7cc8e0af117420384da45103a27bf45f69818be3da8e89ed6d5d0f6d277', 'kg', 'quadrat', 'direct', false),
    ('tomato', 'fruit_truss_count', 'sampling_indicator:fruit_truss_count@1.0.0', 'fruit_truss_count', '0ec9388690e3bfb6cc82c4518d0d3ad312dbf792003b4e2c86d06dc512d22b68', 'count', 'plant', 'direct', false),
    ('tomato', 'fruit_set_count', 'sampling_indicator:fruit_set_count@1.0.0', 'fruit_set_count', '478dad46b090d6c8311029f70c36be0e21f2d664cf7d7ca7b8ecd81caa75d9de', 'count', 'plant', 'direct', false),
    ('watermelon', 'fruit_count_per_plant', 'sampling_indicator:fruit_count_per_plant@1.0.0', 'fruit_count_per_plant', 'd3876c7dd15c24f6c48a2ff284c026871a49acb526d5b31ff8fdab65209ecf6d', 'count', 'plant', 'direct', false),
    ('watermelon', 'ripe_fruit_fresh_mass_kg', 'sampling_indicator:ripe_fruit_fresh_mass_kg@1.0.0', 'ripe_fruit_fresh_mass_kg', '201f499fd25686fef71d88209690f141d70c48ffee380169327ff3c7ea50fd78', 'kg', 'quadrat', 'direct', false),
    ('leafy_vegetable', 'marketable_fresh_mass_kg', 'sampling_indicator:marketable_leafy_crop_fresh_mass_kg@1.0.0', 'marketable_leafy_crop_fresh_mass_kg', '578cb2493c54ba0309c11f9667be2867bb85a88f82826614e00f5a606b1ea829', 'kg', 'quadrat', 'direct', false),
    ('tobacco', 'leaf_position', 'sampling_indicator:leaf_position@1.0.0', 'leaf_position', 'c817ddb9983b82512d2ac3b5e562de043e665a1ae17d0d5da149aefad4f0f5c4', 'count', 'plant', 'direct', false),
    ('tobacco', 'cured_leaf_mass_kg', 'sampling_indicator:cured_leaf_mass_kg@1.0.0', 'cured_leaf_mass_kg', 'baeb8228f72eb7eb301fc6917cd679d52bc66a3aae4aa383bcf0485dfa354a16', 'kg', 'quadrat', 'direct', false),
    ('alfalfa', 'stubble_height_cm', 'sampling_indicator:stubble_height_cm@1.0.0', 'stubble_height_cm', '0f0f86ea38581b2d1ec6273d001c98d35015d69d461784e21eb356bb8bd90b51', 'cm', 'quadrat', 'direct', false),
    ('alfalfa', 'cut_fresh_mass_kg', 'sampling_indicator:cut_fresh_mass_kg@1.0.0', 'cut_fresh_mass_kg', '7089c1f675522cfcef799eac32aab2b46e51bec26b351b5709e8a0a705c89db2', 'kg', 'quadrat', 'direct', false),
    ('forage', 'cut_fresh_mass_kg', 'sampling_indicator:cut_fresh_mass_kg@1.0.0', 'cut_fresh_mass_kg', '7089c1f675522cfcef799eac32aab2b46e51bec26b351b5709e8a0a705c89db2', 'kg', 'quadrat', 'direct', false),
    ('melilotoides', 'cut_fresh_mass_kg', 'sampling_indicator:cut_fresh_mass_kg@1.0.0', 'cut_fresh_mass_kg', '7089c1f675522cfcef799eac32aab2b46e51bec26b351b5709e8a0a705c89db2', 'kg', 'quadrat', 'direct', false),
    ('forage', 'cut_dry_mass_kg', 'sampling_indicator:cut_dry_mass_kg@1.0.0', 'cut_dry_mass_kg', 'd349ed03bafbbbb69ab72a285bfc48fb0c840a4995268a90ad17999f803fda10', 'kg', 'quadrat', 'direct', false),
    ('melilotoides', 'cut_dry_mass_kg', 'sampling_indicator:cut_dry_mass_kg@1.0.0', 'cut_dry_mass_kg', 'd349ed03bafbbbb69ab72a285bfc48fb0c840a4995268a90ad17999f803fda10', 'kg', 'quadrat', 'direct', false),
    ('alfalfa', 'dry_matter_fraction', 'sampling_indicator:forage_dry_matter_fraction@1.0.0', 'forage_dry_matter_fraction', 'e7ee8bfc16bf6134cb27ce2ceb772633e58b2fb7ca5703c433afca855202d4d4', 'fraction', 'quadrat', 'direct', false),
    ('alfalfa', 'dry_matter_yield_kg_ha', 'sampling_indicator:dry_matter_yield_kg_ha@1.0.0', 'dry_matter_yield_kg_ha', '21fe8932ab6061e73fcf90994079d0942aac0af92dc3edcb1c9ceab923562613', 'kg_ha', 'quadrat', 'derived', false),
    ('medicinal_herb', 'organ_fresh_mass_kg', 'sampling_indicator:organ_fresh_mass_kg@1.0.0', 'organ_fresh_mass_kg', 'd8fe3823286887d1c0e140f6da33b717127571408ef1a8650c22769b468d15c6', 'kg', 'quadrat', 'direct', false),
    ('medicinal_herb', 'organ_dry_mass_kg', 'sampling_indicator:organ_dry_mass_kg@1.0.0', 'organ_dry_mass_kg', 'a0f3bb1d28bfae49c16b7874de5a2d5e0aa44cbd05d3b19c201fe719a640a946', 'kg', 'quadrat', 'direct', false);

DO $validate$
BEGIN
    IF EXISTS (
        SELECT FROM harvest_indicator_bindings b
        LEFT JOIN collection_item_versions i ON i.crop_code = b.crop_code AND i.state = 'draft'
        LEFT JOIN collection_item_fields f ON f.item_code = i.item_code AND f.item_version = i.item_version AND f.field_code = b.field_code
        WHERE f.field_code IS NULL OR f.unit_code IS DISTINCT FROM b.unit_code
           OR NOT (b.unit_kind = ANY(f.observation_scales))
           OR (b.mapping_kind = 'derived') IS DISTINCT FROM f.read_only
           OR (f.field_role = 'evidence' AND NOT b.promote)
    ) THEN
        RAISE EXCEPTION 'Harvest catalog does not match the draft storage, unit, scale or accessibility';
    END IF;
END
$validate$;

UPDATE collection_item_versions SET form_version = '2026-11-25.draft.4'
WHERE state='draft' AND collection_kind='manual';

UPDATE collection_item_fields f SET field_role='observation'
FROM collection_item_versions i, harvest_indicator_bindings b
WHERE i.crop_code=b.crop_code AND i.state='draft' AND b.promote AND i.item_code=f.item_code
  AND i.item_version=f.item_version AND b.field_code=f.field_code AND f.field_role='evidence';

INSERT INTO collection_item_indicators (item_code,item_version,catalog_key,source_kind,source_code,source_version,
                                       source_sha256,unit_kind,field_code,mapping_kind,binding_state,review_note)
SELECT i.item_code, i.item_version, b.catalog_key, 'sampling_indicator', b.source_code, '1.0.0',
       b.source_sha256, b.unit_kind, b.field_code, b.mapping_kind, 'source_matched',
       CASE WHEN b.mapping_kind='derived' THEN '按业务规程生成的只读数值，来源及执行资格独立验收。'
            ELSE '与实测器官、原字段、单位和观测尺度一致，草案可选。' END
FROM harvest_indicator_bindings b JOIN collection_item_versions i ON i.crop_code=b.crop_code AND i.state='draft'
ON CONFLICT DO NOTHING;

COMMIT;
