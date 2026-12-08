-- 0038 initial shared-observation v1 schema; generated from reviewed metadata on 2026-12-07.

CREATE TABLE research_collection_jobs (
	job_id UUID NOT NULL,
	resource_scope_id UUID NOT NULL,
	subject TEXT NOT NULL,
	collector_ref TEXT NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	bucket_sha256 VARCHAR(64) NOT NULL,
	signature_json JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (job_id),
	CHECK (btrim(collector_ref) <> ''),
	CHECK (bucket_sha256 ~ '^[a-f0-9]{64}$'),
	CONSTRAINT ck_shared_job_business_ids CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	FOREIGN KEY(resource_scope_id) REFERENCES resource_scopes (resource_scope_id)
);

CREATE INDEX ix_collection_job_assignee_site ON research_collection_jobs (resource_scope_id, subject, collector_ref, site_id);

CREATE INDEX ix_collection_job_candidates ON research_collection_jobs (resource_scope_id, subject, collector_ref, bucket_sha256);

CREATE TABLE research_collection_job_members (
	member_id UUID NOT NULL,
	job_id UUID NOT NULL,
	study_id UUID NOT NULL,
	event_id UUID,
	rule_code VARCHAR(96) NOT NULL,
	start_date DATE NOT NULL,
	end_date DATE NOT NULL,
	rule_json JSONB NOT NULL,
	PRIMARY KEY (member_id),
	FOREIGN KEY(study_id, event_id) REFERENCES research_collection_calendar (study_id, event_id),
	CHECK (end_date >= start_date),
	UNIQUE (member_id, study_id),
	FOREIGN KEY(job_id) REFERENCES research_collection_jobs (job_id),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	UNIQUE (event_id)
);

CREATE INDEX ix_collection_job_members ON research_collection_job_members (job_id);

CREATE TABLE research_collection_job_tasks (
	task_id UUID NOT NULL,
	member_id UUID NOT NULL,
	study_id UUID NOT NULL,
	PRIMARY KEY (task_id),
	FOREIGN KEY(member_id, study_id) REFERENCES research_collection_job_members (member_id, study_id),
	FOREIGN KEY(study_id, task_id) REFERENCES research_collection_tasks (study_id, task_id),
	UNIQUE (member_id)
);

CREATE TABLE research_collection_captures (
	capture_id UUID NOT NULL,
	job_id UUID NOT NULL,
	request_key VARCHAR(128) NOT NULL,
	request_sha256 VARCHAR(64) NOT NULL,
	manifest_json JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (capture_id),
	UNIQUE (job_id, request_key),
	CHECK (request_sha256 ~ '^[a-f0-9]{64}$'),
	FOREIGN KEY(job_id) REFERENCES research_collection_jobs (job_id)
);

CREATE TABLE research_shared_observations (
	observation_id UUID NOT NULL,
	job_id UUID NOT NULL,
	record_ref TEXT NOT NULL,
	observed_on DATE NOT NULL,
	header_json JSONB NOT NULL,
	PRIMARY KEY (observation_id),
	UNIQUE (job_id, record_ref),
	FOREIGN KEY(job_id) REFERENCES research_collection_jobs (job_id)
);

CREATE TABLE research_shared_observation_fields (
	observation_id UUID NOT NULL,
	field_code VARCHAR(63) NOT NULL,
	result_id UUID NOT NULL,
	profile_code TEXT NOT NULL,
	capture_id UUID NOT NULL,
	value_sha256 VARCHAR(64) NOT NULL,
	number_kind VARCHAR(8) NOT NULL,
	PRIMARY KEY (observation_id, field_code),
	CHECK (number_kind IN ('int','float')),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

CREATE TABLE research_collection_adoptions (
	task_id UUID NOT NULL,
	study_id UUID NOT NULL,
	submission_id UUID NOT NULL,
	member_id UUID NOT NULL,
	request_sha256 VARCHAR(64) NOT NULL,
	manifest_json JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (task_id),
	FOREIGN KEY(study_id, task_id) REFERENCES research_collection_tasks (study_id, task_id),
	FOREIGN KEY(member_id, study_id) REFERENCES research_collection_job_members (member_id, study_id),
	UNIQUE (submission_id),
	UNIQUE (member_id)
);

CREATE TABLE research_collection_specimen_uses (
	resource_scope_id UUID NOT NULL,
	specimen_sha256 VARCHAR(64) NOT NULL,
	job_id UUID,
	task_id UUID,
	PRIMARY KEY (resource_scope_id, specimen_sha256),
	CONSTRAINT ck_specimen_one_origin CHECK ((job_id IS NULL) <> (task_id IS NULL)),
	FOREIGN KEY(resource_scope_id) REFERENCES resource_scopes (resource_scope_id),
	FOREIGN KEY(job_id) REFERENCES research_collection_jobs (job_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id)
);

CREATE TABLE research_shared_aboveground_dry_biomass (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	agb_kg_ha_quadrat NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (agb_kg_ha_quadrat > '-Infinity'::numeric AND agb_kg_ha_quadrat < 'Infinity'::numeric AND agb_kg_ha_quadrat >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_aboveground_dry_biomass.agb_kg_ha_quadrat IS '地上生物量 / kg_ha';

CREATE TABLE research_shared_bulb_fresh (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	bulb_fresh_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (bulb_fresh_mass_kg > '-Infinity'::numeric AND bulb_fresh_mass_kg < 'Infinity'::numeric AND bulb_fresh_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_bulb_fresh.bulb_fresh_mass_kg IS '鳞茎鲜重 / kg';

CREATE TABLE research_shared_canopy_survey (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	canopy_cover_point NUMERIC,
	height_cm NUMERIC,
	lai_point NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (canopy_cover_point > '-Infinity'::numeric AND canopy_cover_point < 'Infinity'::numeric AND canopy_cover_point >= 0 AND canopy_cover_point <= 1),
	CHECK (height_cm > '-Infinity'::numeric AND height_cm < 'Infinity'::numeric AND height_cm >= 0),
	CHECK (lai_point > '-Infinity'::numeric AND lai_point < 'Infinity'::numeric AND lai_point >= 0 AND lai_point <= 15),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_canopy_survey.canopy_cover_point IS '冠层覆盖度 / fraction';

COMMENT ON COLUMN research_shared_canopy_survey.height_cm IS '株高 / cm';

COMMENT ON COLUMN research_shared_canopy_survey.lai_point IS '叶面积指数 / m2_m2';

CREATE TABLE research_shared_cotton_ginning (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	lint_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (lint_mass_kg > '-Infinity'::numeric AND lint_mass_kg < 'Infinity'::numeric AND lint_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_cotton_ginning.lint_mass_kg IS '皮棉重 / kg';

CREATE TABLE research_shared_cotton_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	seed_cotton_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (seed_cotton_mass_kg > '-Infinity'::numeric AND seed_cotton_mass_kg < 'Infinity'::numeric AND seed_cotton_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_cotton_harvest.seed_cotton_mass_kg IS '籽棉重 / kg';

CREATE TABLE research_shared_forage_sample_chain (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	cut_dry_mass_kg NUMERIC,
	cut_fresh_mass_kg NUMERIC,
	dry_matter_fraction NUMERIC,
	dry_matter_yield_kg_ha NUMERIC,
	stubble_height_cm NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (cut_dry_mass_kg > '-Infinity'::numeric AND cut_dry_mass_kg < 'Infinity'::numeric AND cut_dry_mass_kg >= 0),
	CHECK (cut_fresh_mass_kg > '-Infinity'::numeric AND cut_fresh_mass_kg < 'Infinity'::numeric AND cut_fresh_mass_kg >= 0),
	CHECK (dry_matter_fraction > '-Infinity'::numeric AND dry_matter_fraction < 'Infinity'::numeric AND dry_matter_fraction >= 0 AND dry_matter_fraction <= 1),
	CHECK (dry_matter_yield_kg_ha > '-Infinity'::numeric AND dry_matter_yield_kg_ha < 'Infinity'::numeric AND dry_matter_yield_kg_ha >= 0),
	CHECK (stubble_height_cm > '-Infinity'::numeric AND stubble_height_cm < 'Infinity'::numeric AND stubble_height_cm >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_forage_sample_chain.cut_dry_mass_kg IS '刈割茎叶干重 / kg';

COMMENT ON COLUMN research_shared_forage_sample_chain.cut_fresh_mass_kg IS '刈割茎叶鲜重 / kg';

COMMENT ON COLUMN research_shared_forage_sample_chain.dry_matter_fraction IS '茎叶干物质质量分数 / fraction';

COMMENT ON COLUMN research_shared_forage_sample_chain.dry_matter_yield_kg_ha IS '干物质产量 / kg_ha';

COMMENT ON COLUMN research_shared_forage_sample_chain.stubble_height_cm IS '留茬高度 / cm';

CREATE TABLE research_shared_fresh_pod_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	marketable_pod_count NUMERIC,
	marketable_pod_fresh_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (marketable_pod_count > '-Infinity'::numeric AND marketable_pod_count < 'Infinity'::numeric AND marketable_pod_count = trunc(marketable_pod_count) AND marketable_pod_count >= 0),
	CHECK (marketable_pod_fresh_mass_kg > '-Infinity'::numeric AND marketable_pod_fresh_mass_kg < 'Infinity'::numeric AND marketable_pod_fresh_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_fresh_pod_harvest.marketable_pod_count IS '商品鲜荚数 / count';

COMMENT ON COLUMN research_shared_fresh_pod_harvest.marketable_pod_fresh_mass_kg IS '商品鲜荚重 / kg';

CREATE TABLE research_shared_fresh_seed_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	seed_fresh_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (seed_fresh_mass_kg > '-Infinity'::numeric AND seed_fresh_mass_kg < 'Infinity'::numeric AND seed_fresh_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_fresh_seed_harvest.seed_fresh_mass_kg IS '籽粒鲜重 / kg';

CREATE TABLE research_shared_fruit_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	marketable_fruit_count NUMERIC,
	marketable_fruit_fresh_mass_kg NUMERIC,
	ripe_fruit_fresh_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (marketable_fruit_count > '-Infinity'::numeric AND marketable_fruit_count < 'Infinity'::numeric AND marketable_fruit_count = trunc(marketable_fruit_count) AND marketable_fruit_count >= 0),
	CHECK (marketable_fruit_fresh_mass_kg > '-Infinity'::numeric AND marketable_fruit_fresh_mass_kg < 'Infinity'::numeric AND marketable_fruit_fresh_mass_kg >= 0),
	CHECK (ripe_fruit_fresh_mass_kg > '-Infinity'::numeric AND ripe_fruit_fresh_mass_kg < 'Infinity'::numeric AND ripe_fruit_fresh_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_fruit_harvest.marketable_fruit_count IS '商品果数 / count';

COMMENT ON COLUMN research_shared_fruit_harvest.marketable_fruit_fresh_mass_kg IS '商品果鲜重 / kg';

COMMENT ON COLUMN research_shared_fruit_harvest.ripe_fruit_fresh_mass_kg IS '成熟果实鲜重 / kg';

CREATE TABLE research_shared_fruit_period_yield (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	marketable_fruit_yield NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (marketable_fruit_yield > '-Infinity'::numeric AND marketable_fruit_yield < 'Infinity'::numeric AND marketable_fruit_yield >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_fruit_period_yield.marketable_fruit_yield IS '商品果产量 / kg_m2';

CREATE TABLE research_shared_grain_sample_testing (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	achene_moisture_fraction NUMERIC,
	filled_achene_fraction NUMERIC,
	filled_grain_fraction NUMERIC,
	grain_mass_kg NUMERIC,
	grain_moisture_fraction NUMERIC,
	hundred_seed_mass_g NUMERIC,
	seed_dry_mass_kg NUMERIC,
	seed_moisture_fraction NUMERIC,
	thousand_grain_mass_g NUMERIC,
	thousand_seed_mass_g NUMERIC,
	threshed_achene_mass_kg NUMERIC,
	threshed_grain_mass_kg NUMERIC,
	threshed_seed_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (achene_moisture_fraction > '-Infinity'::numeric AND achene_moisture_fraction < 'Infinity'::numeric AND achene_moisture_fraction >= 0 AND achene_moisture_fraction <= 1),
	CHECK (filled_achene_fraction > '-Infinity'::numeric AND filled_achene_fraction < 'Infinity'::numeric AND filled_achene_fraction >= 0 AND filled_achene_fraction <= 1),
	CHECK (filled_grain_fraction > '-Infinity'::numeric AND filled_grain_fraction < 'Infinity'::numeric AND filled_grain_fraction >= 0 AND filled_grain_fraction <= 1),
	CHECK (grain_mass_kg > '-Infinity'::numeric AND grain_mass_kg < 'Infinity'::numeric AND grain_mass_kg >= 0),
	CHECK (grain_moisture_fraction > '-Infinity'::numeric AND grain_moisture_fraction < 'Infinity'::numeric AND grain_moisture_fraction >= 0 AND grain_moisture_fraction <= 1),
	CHECK (hundred_seed_mass_g > '-Infinity'::numeric AND hundred_seed_mass_g < 'Infinity'::numeric AND hundred_seed_mass_g >= 0),
	CHECK (seed_dry_mass_kg > '-Infinity'::numeric AND seed_dry_mass_kg < 'Infinity'::numeric AND seed_dry_mass_kg >= 0),
	CHECK (seed_moisture_fraction > '-Infinity'::numeric AND seed_moisture_fraction < 'Infinity'::numeric AND seed_moisture_fraction >= 0 AND seed_moisture_fraction <= 1),
	CHECK (thousand_grain_mass_g > '-Infinity'::numeric AND thousand_grain_mass_g < 'Infinity'::numeric AND thousand_grain_mass_g >= 0),
	CHECK (thousand_seed_mass_g > '-Infinity'::numeric AND thousand_seed_mass_g < 'Infinity'::numeric AND thousand_seed_mass_g >= 0),
	CHECK (threshed_achene_mass_kg > '-Infinity'::numeric AND threshed_achene_mass_kg < 'Infinity'::numeric AND threshed_achene_mass_kg >= 0),
	CHECK (threshed_grain_mass_kg > '-Infinity'::numeric AND threshed_grain_mass_kg < 'Infinity'::numeric AND threshed_grain_mass_kg >= 0),
	CHECK (threshed_seed_mass_kg > '-Infinity'::numeric AND threshed_seed_mass_kg < 'Infinity'::numeric AND threshed_seed_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_grain_sample_testing.achene_moisture_fraction IS '瘦果含水质量分数 / fraction';

COMMENT ON COLUMN research_shared_grain_sample_testing.filled_achene_fraction IS '瘦果充实率 / fraction';

COMMENT ON COLUMN research_shared_grain_sample_testing.filled_grain_fraction IS '籽粒充实率 / fraction';

COMMENT ON COLUMN research_shared_grain_sample_testing.grain_mass_kg IS '籽粒重 / kg';

COMMENT ON COLUMN research_shared_grain_sample_testing.grain_moisture_fraction IS '籽粒含水质量分数 / fraction';

COMMENT ON COLUMN research_shared_grain_sample_testing.hundred_seed_mass_g IS '百粒重 / g';

COMMENT ON COLUMN research_shared_grain_sample_testing.seed_dry_mass_kg IS '籽粒干重 / kg';

COMMENT ON COLUMN research_shared_grain_sample_testing.seed_moisture_fraction IS '籽实含水质量分数 / fraction';

COMMENT ON COLUMN research_shared_grain_sample_testing.thousand_grain_mass_g IS '千粒重 / g';

COMMENT ON COLUMN research_shared_grain_sample_testing.thousand_seed_mass_g IS '千粒重 / g';

COMMENT ON COLUMN research_shared_grain_sample_testing.threshed_achene_mass_kg IS '脱盘瘦果重 / kg';

COMMENT ON COLUMN research_shared_grain_sample_testing.threshed_grain_mass_kg IS '脱粒籽粒重 / kg';

COMMENT ON COLUMN research_shared_grain_sample_testing.threshed_seed_mass_kg IS '脱壳或脱粒种子重 / kg';

CREATE TABLE research_shared_groundnut_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	dry_pod_mass_kg NUMERIC,
	mature_pod_count NUMERIC,
	pod_yield_kg_ha NUMERIC,
	shelled_kernel_mass_kg NUMERIC,
	shelling_fraction NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (dry_pod_mass_kg > '-Infinity'::numeric AND dry_pod_mass_kg < 'Infinity'::numeric AND dry_pod_mass_kg >= 0),
	CHECK (mature_pod_count > '-Infinity'::numeric AND mature_pod_count < 'Infinity'::numeric AND mature_pod_count = trunc(mature_pod_count) AND mature_pod_count >= 0),
	CHECK (pod_yield_kg_ha > '-Infinity'::numeric AND pod_yield_kg_ha < 'Infinity'::numeric AND pod_yield_kg_ha >= 0),
	CHECK (shelled_kernel_mass_kg > '-Infinity'::numeric AND shelled_kernel_mass_kg < 'Infinity'::numeric AND shelled_kernel_mass_kg >= 0),
	CHECK (shelling_fraction > '-Infinity'::numeric AND shelling_fraction < 'Infinity'::numeric AND shelling_fraction >= 0 AND shelling_fraction <= 1),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_groundnut_harvest.dry_pod_mass_kg IS '荚果干重 / kg';

COMMENT ON COLUMN research_shared_groundnut_harvest.mature_pod_count IS '成熟荚果数 / count';

COMMENT ON COLUMN research_shared_groundnut_harvest.pod_yield_kg_ha IS '荚果产量 / kg_ha';

COMMENT ON COLUMN research_shared_groundnut_harvest.shelled_kernel_mass_kg IS '籽仁重 / kg';

COMMENT ON COLUMN research_shared_groundnut_harvest.shelling_fraction IS '出仁率 / fraction';

CREATE TABLE research_shared_irrigation_daily (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	irrigation_depth_daily NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (irrigation_depth_daily > '-Infinity'::numeric AND irrigation_depth_daily < 'Infinity'::numeric AND irrigation_depth_daily >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_irrigation_daily.irrigation_depth_daily IS '日灌溉深度 / mm';

CREATE TABLE research_shared_leafy_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	marketable_fresh_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (marketable_fresh_mass_kg > '-Infinity'::numeric AND marketable_fresh_mass_kg < 'Infinity'::numeric AND marketable_fresh_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_leafy_harvest.marketable_fresh_mass_kg IS '商品部位鲜重 / kg';

CREATE TABLE research_shared_medicinal_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	organ_dry_mass_kg NUMERIC,
	organ_fresh_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (organ_dry_mass_kg > '-Infinity'::numeric AND organ_dry_mass_kg < 'Infinity'::numeric AND organ_dry_mass_kg >= 0),
	CHECK (organ_fresh_mass_kg > '-Infinity'::numeric AND organ_fresh_mass_kg < 'Infinity'::numeric AND organ_fresh_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_medicinal_harvest.organ_dry_mass_kg IS '药用器官干重 / kg';

COMMENT ON COLUMN research_shared_medicinal_harvest.organ_fresh_mass_kg IS '药用器官鲜重 / kg';

CREATE TABLE research_shared_micro_environment (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	canopy_air_co2_ppm NUMERIC,
	canopy_ppfd_observed NUMERIC,
	root_zone_temperature_10cm NUMERIC,
	substrate_water_content_observed NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (canopy_air_co2_ppm > '-Infinity'::numeric AND canopy_air_co2_ppm < 'Infinity'::numeric AND canopy_air_co2_ppm >= 0),
	CHECK (canopy_ppfd_observed > '-Infinity'::numeric AND canopy_ppfd_observed < 'Infinity'::numeric AND canopy_ppfd_observed >= 0),
	CHECK (root_zone_temperature_10cm > '-Infinity'::numeric AND root_zone_temperature_10cm < 'Infinity'::numeric AND root_zone_temperature_10cm >= -40 AND root_zone_temperature_10cm <= 90),
	CHECK (substrate_water_content_observed > '-Infinity'::numeric AND substrate_water_content_observed < 'Infinity'::numeric AND substrate_water_content_observed >= 0 AND substrate_water_content_observed <= 1),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_micro_environment.canopy_air_co2_ppm IS '冠层空气 CO₂ 浓度 / ppm';

COMMENT ON COLUMN research_shared_micro_environment.canopy_ppfd_observed IS '冠层光合光子通量密度（PPFD） / umol_m2_s';

COMMENT ON COLUMN research_shared_micro_environment.root_zone_temperature_10cm IS '根区温度（10 cm） / celsius';

COMMENT ON COLUMN research_shared_micro_environment.substrate_water_content_observed IS '基质体积含水率 / fraction';

CREATE TABLE research_shared_plant_fresh_biomass (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	leaf_fresh_mass NUMERIC,
	stem_fresh_mass NUMERIC,
	stem_leaf_fresh_mass NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (leaf_fresh_mass > '-Infinity'::numeric AND leaf_fresh_mass < 'Infinity'::numeric AND leaf_fresh_mass >= 0),
	CHECK (stem_fresh_mass > '-Infinity'::numeric AND stem_fresh_mass < 'Infinity'::numeric AND stem_fresh_mass >= 0),
	CHECK (stem_leaf_fresh_mass > '-Infinity'::numeric AND stem_leaf_fresh_mass < 'Infinity'::numeric AND stem_leaf_fresh_mass >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_plant_fresh_biomass.leaf_fresh_mass IS '叶鲜重 / g_plant';

COMMENT ON COLUMN research_shared_plant_fresh_biomass.stem_fresh_mass IS '茎鲜重 / g_plant';

COMMENT ON COLUMN research_shared_plant_fresh_biomass.stem_leaf_fresh_mass IS '茎叶总鲜重 / g_plant';

CREATE TABLE research_shared_plant_growth_survey (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	boll_count NUMERIC,
	bulb_diameter_mm NUMERIC,
	ear_height_cm NUMERIC,
	fruit_count_per_plant NUMERIC,
	fruit_length_cm NUMERIC,
	fruit_set_count NUMERIC,
	fruit_truss_count NUMERIC,
	fruiting_branch_count NUMERIC,
	head_diameter_cm NUMERIC,
	internode_length NUMERIC,
	leaf_count NUMERIC,
	leaf_length NUMERIC,
	leaf_position NUMERIC,
	leaf_width NUMERIC,
	main_vine_length_cm NUMERIC,
	mature_pods_per_plant NUMERIC,
	node_position NUMERIC,
	open_boll_fraction NUMERIC,
	plant_height NUMERIC,
	pod_length_cm NUMERIC,
	pods_per_plant NUMERIC,
	raceme_order NUMERIC,
	silique_count NUMERIC,
	stem_diameter NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (boll_count > '-Infinity'::numeric AND boll_count < 'Infinity'::numeric AND boll_count = trunc(boll_count) AND boll_count >= 0),
	CHECK (bulb_diameter_mm > '-Infinity'::numeric AND bulb_diameter_mm < 'Infinity'::numeric AND bulb_diameter_mm >= 0),
	CHECK (ear_height_cm > '-Infinity'::numeric AND ear_height_cm < 'Infinity'::numeric AND ear_height_cm >= 0),
	CHECK (fruit_count_per_plant > '-Infinity'::numeric AND fruit_count_per_plant < 'Infinity'::numeric AND fruit_count_per_plant = trunc(fruit_count_per_plant) AND fruit_count_per_plant >= 0),
	CHECK (fruit_length_cm > '-Infinity'::numeric AND fruit_length_cm < 'Infinity'::numeric AND fruit_length_cm >= 0),
	CHECK (fruit_set_count > '-Infinity'::numeric AND fruit_set_count < 'Infinity'::numeric AND fruit_set_count = trunc(fruit_set_count) AND fruit_set_count >= 0),
	CHECK (fruit_truss_count > '-Infinity'::numeric AND fruit_truss_count < 'Infinity'::numeric AND fruit_truss_count = trunc(fruit_truss_count) AND fruit_truss_count >= 0),
	CHECK (fruiting_branch_count > '-Infinity'::numeric AND fruiting_branch_count < 'Infinity'::numeric AND fruiting_branch_count = trunc(fruiting_branch_count) AND fruiting_branch_count >= 0),
	CHECK (head_diameter_cm > '-Infinity'::numeric AND head_diameter_cm < 'Infinity'::numeric AND head_diameter_cm >= 0),
	CHECK (internode_length > '-Infinity'::numeric AND internode_length < 'Infinity'::numeric AND internode_length >= 0),
	CHECK (leaf_count > '-Infinity'::numeric AND leaf_count < 'Infinity'::numeric AND leaf_count = trunc(leaf_count) AND leaf_count >= 0),
	CHECK (leaf_length > '-Infinity'::numeric AND leaf_length < 'Infinity'::numeric AND leaf_length >= 0),
	CHECK (leaf_position > '-Infinity'::numeric AND leaf_position < 'Infinity'::numeric AND leaf_position = trunc(leaf_position) AND leaf_position >= 0),
	CHECK (leaf_width > '-Infinity'::numeric AND leaf_width < 'Infinity'::numeric AND leaf_width >= 0),
	CHECK (main_vine_length_cm > '-Infinity'::numeric AND main_vine_length_cm < 'Infinity'::numeric AND main_vine_length_cm >= 0),
	CHECK (mature_pods_per_plant > '-Infinity'::numeric AND mature_pods_per_plant < 'Infinity'::numeric AND mature_pods_per_plant = trunc(mature_pods_per_plant) AND mature_pods_per_plant >= 0),
	CHECK (node_position > '-Infinity'::numeric AND node_position < 'Infinity'::numeric AND node_position = trunc(node_position) AND node_position >= 0),
	CHECK (open_boll_fraction > '-Infinity'::numeric AND open_boll_fraction < 'Infinity'::numeric AND open_boll_fraction >= 0 AND open_boll_fraction <= 1),
	CHECK (plant_height > '-Infinity'::numeric AND plant_height < 'Infinity'::numeric AND plant_height >= 0),
	CHECK (pod_length_cm > '-Infinity'::numeric AND pod_length_cm < 'Infinity'::numeric AND pod_length_cm >= 0),
	CHECK (pods_per_plant > '-Infinity'::numeric AND pods_per_plant < 'Infinity'::numeric AND pods_per_plant = trunc(pods_per_plant) AND pods_per_plant >= 0),
	CHECK (raceme_order > '-Infinity'::numeric AND raceme_order < 'Infinity'::numeric AND raceme_order = trunc(raceme_order) AND raceme_order >= 0),
	CHECK (silique_count > '-Infinity'::numeric AND silique_count < 'Infinity'::numeric AND silique_count = trunc(silique_count) AND silique_count >= 0),
	CHECK (stem_diameter > '-Infinity'::numeric AND stem_diameter < 'Infinity'::numeric AND stem_diameter >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_plant_growth_survey.boll_count IS '棉铃数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.bulb_diameter_mm IS '鳞茎横径 / mm';

COMMENT ON COLUMN research_shared_plant_growth_survey.ear_height_cm IS '穗位高 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.fruit_count_per_plant IS '果实数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.fruit_length_cm IS '果实纵径 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.fruit_set_count IS '坐果数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.fruit_truss_count IS '果穗数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.fruiting_branch_count IS '果枝数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.head_diameter_cm IS '花盘直径 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.internode_length IS '节间长 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.leaf_count IS '叶片数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.leaf_length IS '叶片长度 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.leaf_position IS '叶位序号 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.leaf_width IS '叶片宽度 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.main_vine_length_cm IS '主蔓长度 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.mature_pods_per_plant IS '成熟荚数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.node_position IS '节位序号 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.open_boll_fraction IS '吐絮率 / fraction';

COMMENT ON COLUMN research_shared_plant_growth_survey.plant_height IS '株高 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.pod_length_cm IS '荚长 / cm';

COMMENT ON COLUMN research_shared_plant_growth_survey.pods_per_plant IS '结荚数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.raceme_order IS '果序级次 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.silique_count IS '角果数 / count';

COMMENT ON COLUMN research_shared_plant_growth_survey.stem_diameter IS '茎粗 / mm';

CREATE TABLE research_shared_plant_leaf_area (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	plant_leaf_area NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (plant_leaf_area > '-Infinity'::numeric AND plant_leaf_area < 'Infinity'::numeric AND plant_leaf_area >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_plant_leaf_area.plant_leaf_area IS '总叶面积 / cm2_plant';

CREATE TABLE research_shared_pod_seed_count (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	seeds_per_pod NUMERIC,
	seeds_per_silique NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (seeds_per_pod > '-Infinity'::numeric AND seeds_per_pod < 'Infinity'::numeric AND seeds_per_pod = trunc(seeds_per_pod) AND seeds_per_pod >= 0),
	CHECK (seeds_per_silique > '-Infinity'::numeric AND seeds_per_silique < 'Infinity'::numeric AND seeds_per_silique = trunc(seeds_per_silique) AND seeds_per_silique >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_pod_seed_count.seeds_per_pod IS '每荚籽粒数 / count';

COMMENT ON COLUMN research_shared_pod_seed_count.seeds_per_silique IS '每角粒数 / count';

CREATE TABLE research_shared_quadrat_reproductive_count (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	capsule_count NUMERIC,
	ear_count NUMERIC,
	fertile_panicle_count NUMERIC,
	fertile_spikes_per_m2 NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (capsule_count > '-Infinity'::numeric AND capsule_count < 'Infinity'::numeric AND capsule_count = trunc(capsule_count) AND capsule_count >= 0),
	CHECK (ear_count > '-Infinity'::numeric AND ear_count < 'Infinity'::numeric AND ear_count = trunc(ear_count) AND ear_count >= 0),
	CHECK (fertile_panicle_count > '-Infinity'::numeric AND fertile_panicle_count < 'Infinity'::numeric AND fertile_panicle_count = trunc(fertile_panicle_count) AND fertile_panicle_count >= 0),
	CHECK (fertile_spikes_per_m2 > '-Infinity'::numeric AND fertile_spikes_per_m2 < 'Infinity'::numeric AND fertile_spikes_per_m2 >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_quadrat_reproductive_count.capsule_count IS '蒴果数 / count';

COMMENT ON COLUMN research_shared_quadrat_reproductive_count.ear_count IS '穗数 / count';

COMMENT ON COLUMN research_shared_quadrat_reproductive_count.fertile_panicle_count IS '有效穗数 / count';

COMMENT ON COLUMN research_shared_quadrat_reproductive_count.fertile_spikes_per_m2 IS '有效穗密度 / count_m2';

CREATE TABLE research_shared_rhizome_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	rhizome_dry_mass_kg NUMERIC,
	rhizome_fresh_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (rhizome_dry_mass_kg > '-Infinity'::numeric AND rhizome_dry_mass_kg < 'Infinity'::numeric AND rhizome_dry_mass_kg >= 0),
	CHECK (rhizome_fresh_mass_kg > '-Infinity'::numeric AND rhizome_fresh_mass_kg < 'Infinity'::numeric AND rhizome_fresh_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_rhizome_harvest.rhizome_dry_mass_kg IS '根茎干重 / kg';

COMMENT ON COLUMN research_shared_rhizome_harvest.rhizome_fresh_mass_kg IS '根茎鲜重 / kg';

CREATE TABLE research_shared_soil_testing (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	soil_exchangeable_k_0_20cm NUMERIC,
	soil_nitrate_n_0_20cm NUMERIC,
	soil_olsen_p_0_20cm NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (soil_exchangeable_k_0_20cm > '-Infinity'::numeric AND soil_exchangeable_k_0_20cm < 'Infinity'::numeric AND soil_exchangeable_k_0_20cm >= 0),
	CHECK (soil_nitrate_n_0_20cm > '-Infinity'::numeric AND soil_nitrate_n_0_20cm < 'Infinity'::numeric AND soil_nitrate_n_0_20cm >= 0),
	CHECK (soil_olsen_p_0_20cm > '-Infinity'::numeric AND soil_olsen_p_0_20cm < 'Infinity'::numeric AND soil_olsen_p_0_20cm >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_soil_testing.soil_exchangeable_k_0_20cm IS '0–20 cm 土样交换性钾 / mg_kg';

COMMENT ON COLUMN research_shared_soil_testing.soil_nitrate_n_0_20cm IS '0–20 cm 土样硝态氮 / mg_kg';

COMMENT ON COLUMN research_shared_soil_testing.soil_olsen_p_0_20cm IS '0–20 cm 土样 Olsen 有效磷 / mg_kg';

CREATE TABLE research_shared_spike_grain_count (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	grains_per_panicle NUMERIC,
	grains_per_spike NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (grains_per_panicle > '-Infinity'::numeric AND grains_per_panicle < 'Infinity'::numeric AND grains_per_panicle = trunc(grains_per_panicle) AND grains_per_panicle >= 0),
	CHECK (grains_per_spike > '-Infinity'::numeric AND grains_per_spike < 'Infinity'::numeric AND grains_per_spike = trunc(grains_per_spike) AND grains_per_spike >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_spike_grain_count.grains_per_panicle IS '每穗粒数 / count';

COMMENT ON COLUMN research_shared_spike_grain_count.grains_per_spike IS '每穗粒数 / count';

CREATE TABLE research_shared_storage_root_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	dry_matter_fraction NUMERIC,
	marketable_storage_root_count NUMERIC,
	marketable_storage_root_fresh_mass_kg NUMERIC,
	other_storage_root_count NUMERIC,
	other_storage_root_fresh_mass_kg NUMERIC,
	root_sample_dry_mass_g NUMERIC,
	root_sample_dry_matter_fraction NUMERIC,
	root_sample_fresh_mass_g NUMERIC,
	soluble_solids_brix NUMERIC,
	storage_root_count NUMERIC,
	storage_root_dry_mass_kg NUMERIC,
	storage_root_dry_matter_fraction NUMERIC,
	storage_root_fresh_mass_kg NUMERIC,
	storage_root_yield_kg_ha NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (dry_matter_fraction > '-Infinity'::numeric AND dry_matter_fraction < 'Infinity'::numeric AND dry_matter_fraction >= 0 AND dry_matter_fraction <= 1),
	CHECK (marketable_storage_root_count > '-Infinity'::numeric AND marketable_storage_root_count < 'Infinity'::numeric AND marketable_storage_root_count = trunc(marketable_storage_root_count) AND marketable_storage_root_count >= 0),
	CHECK (marketable_storage_root_fresh_mass_kg > '-Infinity'::numeric AND marketable_storage_root_fresh_mass_kg < 'Infinity'::numeric AND marketable_storage_root_fresh_mass_kg >= 0),
	CHECK (other_storage_root_count > '-Infinity'::numeric AND other_storage_root_count < 'Infinity'::numeric AND other_storage_root_count = trunc(other_storage_root_count) AND other_storage_root_count >= 0),
	CHECK (other_storage_root_fresh_mass_kg > '-Infinity'::numeric AND other_storage_root_fresh_mass_kg < 'Infinity'::numeric AND other_storage_root_fresh_mass_kg >= 0),
	CHECK (root_sample_dry_mass_g > '-Infinity'::numeric AND root_sample_dry_mass_g < 'Infinity'::numeric AND root_sample_dry_mass_g >= 0),
	CHECK (root_sample_dry_matter_fraction > '-Infinity'::numeric AND root_sample_dry_matter_fraction < 'Infinity'::numeric AND root_sample_dry_matter_fraction >= 0 AND root_sample_dry_matter_fraction <= 1),
	CHECK (root_sample_fresh_mass_g > '-Infinity'::numeric AND root_sample_fresh_mass_g < 'Infinity'::numeric AND root_sample_fresh_mass_g > 0),
	CHECK (soluble_solids_brix > '-Infinity'::numeric AND soluble_solids_brix < 'Infinity'::numeric AND soluble_solids_brix >= 0 AND soluble_solids_brix <= 100),
	CHECK (storage_root_count > '-Infinity'::numeric AND storage_root_count < 'Infinity'::numeric AND storage_root_count = trunc(storage_root_count) AND storage_root_count >= 0),
	CHECK (storage_root_dry_mass_kg > '-Infinity'::numeric AND storage_root_dry_mass_kg < 'Infinity'::numeric AND storage_root_dry_mass_kg >= 0),
	CHECK (storage_root_dry_matter_fraction > '-Infinity'::numeric AND storage_root_dry_matter_fraction < 'Infinity'::numeric AND storage_root_dry_matter_fraction >= 0 AND storage_root_dry_matter_fraction <= 1),
	CHECK (storage_root_fresh_mass_kg > '-Infinity'::numeric AND storage_root_fresh_mass_kg < 'Infinity'::numeric AND storage_root_fresh_mass_kg >= 0),
	CHECK (storage_root_yield_kg_ha > '-Infinity'::numeric AND storage_root_yield_kg_ha < 'Infinity'::numeric AND storage_root_yield_kg_ha >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_storage_root_harvest.dry_matter_fraction IS '块根干物质质量分数 / fraction';

COMMENT ON COLUMN research_shared_storage_root_harvest.marketable_storage_root_count IS '商品块根数 / count';

COMMENT ON COLUMN research_shared_storage_root_harvest.marketable_storage_root_fresh_mass_kg IS '商品块根鲜重 / kg';

COMMENT ON COLUMN research_shared_storage_root_harvest.other_storage_root_count IS '非商品块根数 / count';

COMMENT ON COLUMN research_shared_storage_root_harvest.other_storage_root_fresh_mass_kg IS '非商品块根鲜重 / kg';

COMMENT ON COLUMN research_shared_storage_root_harvest.root_sample_dry_mass_g IS '块根样品烘干重 / g';

COMMENT ON COLUMN research_shared_storage_root_harvest.root_sample_dry_matter_fraction IS '块根干物质质量分数 / fraction';

COMMENT ON COLUMN research_shared_storage_root_harvest.root_sample_fresh_mass_g IS '块根样品鲜重 / g';

COMMENT ON COLUMN research_shared_storage_root_harvest.soluble_solids_brix IS '可溶性固形物含量 / brix';

COMMENT ON COLUMN research_shared_storage_root_harvest.storage_root_count IS '块根数 / count';

COMMENT ON COLUMN research_shared_storage_root_harvest.storage_root_dry_mass_kg IS '块根干重 / kg';

COMMENT ON COLUMN research_shared_storage_root_harvest.storage_root_dry_matter_fraction IS '块根干物质质量分数 / fraction';

COMMENT ON COLUMN research_shared_storage_root_harvest.storage_root_fresh_mass_kg IS '块根鲜重 / kg';

COMMENT ON COLUMN research_shared_storage_root_harvest.storage_root_yield_kg_ha IS '块根鲜产量 / kg_ha';

CREATE TABLE research_shared_tobacco_curing (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	cured_leaf_mass_kg NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (cured_leaf_mass_kg > '-Infinity'::numeric AND cured_leaf_mass_kg < 'Infinity'::numeric AND cured_leaf_mass_kg >= 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_tobacco_curing.cured_leaf_mass_kg IS '烤后叶重 / kg';

CREATE TABLE research_shared_tuber_harvest (
	result_id UUID NOT NULL,
	observation_id UUID NOT NULL,
	capture_id UUID NOT NULL,
	tuber_count NUMERIC,
	tuber_dm_kg_ha_quadrat NUMERIC,
	tuber_dry_mass_kg NUMERIC,
	tuber_fresh_mass_kg NUMERIC,
	tuber_sample_dry_mass_g NUMERIC,
	tuber_sample_fresh_mass_g NUMERIC,
	PRIMARY KEY (result_id),
	CHECK (tuber_count > '-Infinity'::numeric AND tuber_count < 'Infinity'::numeric AND tuber_count = trunc(tuber_count) AND tuber_count >= 0),
	CHECK (tuber_dm_kg_ha_quadrat > '-Infinity'::numeric AND tuber_dm_kg_ha_quadrat < 'Infinity'::numeric AND tuber_dm_kg_ha_quadrat >= 0),
	CHECK (tuber_dry_mass_kg > '-Infinity'::numeric AND tuber_dry_mass_kg < 'Infinity'::numeric AND tuber_dry_mass_kg >= 0),
	CHECK (tuber_fresh_mass_kg > '-Infinity'::numeric AND tuber_fresh_mass_kg < 'Infinity'::numeric AND tuber_fresh_mass_kg >= 0),
	CHECK (tuber_sample_dry_mass_g > '-Infinity'::numeric AND tuber_sample_dry_mass_g < 'Infinity'::numeric AND tuber_sample_dry_mass_g >= 0),
	CHECK (tuber_sample_fresh_mass_g > '-Infinity'::numeric AND tuber_sample_fresh_mass_g < 'Infinity'::numeric AND tuber_sample_fresh_mass_g > 0),
	FOREIGN KEY(observation_id) REFERENCES research_shared_observations (observation_id),
	FOREIGN KEY(capture_id) REFERENCES research_collection_captures (capture_id)
);

COMMENT ON COLUMN research_shared_tuber_harvest.tuber_count IS '块茎数 / count';

COMMENT ON COLUMN research_shared_tuber_harvest.tuber_dm_kg_ha_quadrat IS '块茎干物质 / kg_ha';

COMMENT ON COLUMN research_shared_tuber_harvest.tuber_dry_mass_kg IS '块茎干重 / kg';

COMMENT ON COLUMN research_shared_tuber_harvest.tuber_fresh_mass_kg IS '块茎鲜重 / kg';

COMMENT ON COLUMN research_shared_tuber_harvest.tuber_sample_dry_mass_g IS '块茎样品烘干重 / g';

COMMENT ON COLUMN research_shared_tuber_harvest.tuber_sample_fresh_mass_g IS '块茎样品鲜重 / g';
