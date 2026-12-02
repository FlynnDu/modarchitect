-- 采集作业归档：仅结构审阅快照，不是独立安装或升级脚本。
-- 版本：2026-12-02.1；合同SHA-256：3d00aafab703bd2a2fdfec782283eb932a93b2241e75c0b9fcdd09aeb9bc3dc6。
-- 生成入口：python scripts/build_collection_archives.py；校验：加 --check。
-- 来源：modarchitect.persistence.collection_archive_store.archive_tables() 的同一实际SQLAlchemy metadata。
-- 范围：53个人工活动观测表、3个自动来源观测表，共56表；不包含任何观测数据。
-- 外键前置基表：public.research_studies、public.research_collection_tasks、public.research_collection_submissions、
--              public.input_acquisitions、public.input_source_snapshots；本文件不会创建这些基表。
-- 正式安装必须执行 Alembic 0033；该迁移另行安装来源快照marker、资格表、强制RLS、
-- 原始证据核验guard、不可变trigger和最小grants。这些保护不能用本SQL替代。
-- 不得仅执行这些CREATE TABLE便开放采集或业务写入；本快照不是生产资格批准。
-- 五来源列为真实业务ID；site_id不是point_ref，整地块观测不伪造采样点。
-- 结果列允许本次未选子集为NULL；精确必填、单位、范围与配对仍依冻结任务合同。
SET search_path = public, pg_catalog;

-- research_obs_aboveground_dry_biomass
CREATE TABLE research_obs_aboveground_dry_biomass (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	agb_kg_ha_quadrat NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (agb_kg_ha_quadrat > '-Infinity'::numeric AND agb_kg_ha_quadrat < 'Infinity'::numeric AND agb_kg_ha_quadrat >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_aboveground_dry_biomass IS '样方地上干物质测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_aboveground_dry_biomass.agb_kg_ha_quadrat IS '地上生物量 / kg_ha';

-- research_obs_bulb_dimensions
CREATE TABLE research_obs_bulb_dimensions (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	bulb_diameter_mm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (bulb_diameter_mm > '-Infinity'::numeric AND bulb_diameter_mm < 'Infinity'::numeric AND bulb_diameter_mm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_bulb_dimensions IS '单株鳞茎尺寸测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_bulb_dimensions.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_bulb_dimensions.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_bulb_dimensions.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_bulb_dimensions.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_bulb_dimensions.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_bulb_dimensions.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_bulb_dimensions.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_bulb_dimensions.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_bulb_dimensions.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_bulb_dimensions.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_bulb_dimensions.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_bulb_dimensions.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_bulb_dimensions.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_bulb_dimensions.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_bulb_dimensions.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_bulb_dimensions.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_bulb_dimensions.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_bulb_dimensions.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_bulb_dimensions.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_bulb_dimensions.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_bulb_dimensions.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_bulb_dimensions.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_bulb_dimensions.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_bulb_dimensions.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_bulb_dimensions.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_bulb_dimensions.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_bulb_dimensions.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_bulb_dimensions.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_bulb_dimensions.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_bulb_dimensions.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_bulb_dimensions.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_bulb_dimensions.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_bulb_dimensions.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_bulb_dimensions.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_bulb_dimensions.bulb_diameter_mm IS '鳞茎横径 / mm';

-- research_obs_bulb_fresh
CREATE TABLE research_obs_bulb_fresh (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	bulb_fresh_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (bulb_fresh_mass_kg > '-Infinity'::numeric AND bulb_fresh_mass_kg < 'Infinity'::numeric AND bulb_fresh_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_bulb_fresh IS '样方鳞茎采收称鲜；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_bulb_fresh.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_bulb_fresh.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_bulb_fresh.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_bulb_fresh.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_bulb_fresh.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_bulb_fresh.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_bulb_fresh.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_bulb_fresh.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_bulb_fresh.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_bulb_fresh.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_bulb_fresh.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_bulb_fresh.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_bulb_fresh.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_bulb_fresh.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_bulb_fresh.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_bulb_fresh.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_bulb_fresh.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_bulb_fresh.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_bulb_fresh.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_bulb_fresh.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_bulb_fresh.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_bulb_fresh.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_bulb_fresh.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_bulb_fresh.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_bulb_fresh.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_bulb_fresh.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_bulb_fresh.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_bulb_fresh.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_bulb_fresh.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_bulb_fresh.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_bulb_fresh.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_bulb_fresh.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_bulb_fresh.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_bulb_fresh.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_bulb_fresh.bulb_fresh_mass_kg IS '鳞茎鲜重 / kg';

-- research_obs_canopy_co2
CREATE TABLE research_obs_canopy_co2 (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	canopy_air_co2_ppm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (canopy_air_co2_ppm > '-Infinity'::numeric AND canopy_air_co2_ppm < 'Infinity'::numeric AND canopy_air_co2_ppm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_canopy_co2 IS '冠层CO2测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_canopy_co2.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_canopy_co2.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_canopy_co2.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_canopy_co2.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_canopy_co2.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_canopy_co2.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_canopy_co2.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_canopy_co2.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_canopy_co2.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_canopy_co2.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_canopy_co2.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_canopy_co2.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_canopy_co2.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_canopy_co2.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_canopy_co2.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_canopy_co2.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_canopy_co2.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_canopy_co2.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_canopy_co2.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_canopy_co2.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_canopy_co2.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_canopy_co2.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_canopy_co2.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_canopy_co2.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_canopy_co2.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_canopy_co2.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_canopy_co2.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_canopy_co2.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_canopy_co2.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_canopy_co2.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_canopy_co2.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_canopy_co2.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_canopy_co2.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_canopy_co2.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_canopy_co2.canopy_air_co2_ppm IS '冠层空气 CO₂ 浓度 / ppm';

-- research_obs_canopy_cover
CREATE TABLE research_obs_canopy_cover (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	canopy_cover_point NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (canopy_cover_point > '-Infinity'::numeric AND canopy_cover_point < 'Infinity'::numeric AND canopy_cover_point >= 0 AND canopy_cover_point <= 1),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_canopy_cover IS '冠层覆盖观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_canopy_cover.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_canopy_cover.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_canopy_cover.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_canopy_cover.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_canopy_cover.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_canopy_cover.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_canopy_cover.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_canopy_cover.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_canopy_cover.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_canopy_cover.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_canopy_cover.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_canopy_cover.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_canopy_cover.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_canopy_cover.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_canopy_cover.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_canopy_cover.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_canopy_cover.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_canopy_cover.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_canopy_cover.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_canopy_cover.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_canopy_cover.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_canopy_cover.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_canopy_cover.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_canopy_cover.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_canopy_cover.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_canopy_cover.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_canopy_cover.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_canopy_cover.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_canopy_cover.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_canopy_cover.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_canopy_cover.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_canopy_cover.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_canopy_cover.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_canopy_cover.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_canopy_cover.canopy_cover_point IS '冠层覆盖度 / fraction';

-- research_obs_canopy_ppfd
CREATE TABLE research_obs_canopy_ppfd (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	canopy_ppfd_observed NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (canopy_ppfd_observed > '-Infinity'::numeric AND canopy_ppfd_observed < 'Infinity'::numeric AND canopy_ppfd_observed >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_canopy_ppfd IS '冠层瞬时PPFD测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_canopy_ppfd.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_canopy_ppfd.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_canopy_ppfd.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_canopy_ppfd.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_canopy_ppfd.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_canopy_ppfd.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_canopy_ppfd.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_canopy_ppfd.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_canopy_ppfd.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_canopy_ppfd.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_canopy_ppfd.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_canopy_ppfd.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_canopy_ppfd.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_canopy_ppfd.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_canopy_ppfd.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_canopy_ppfd.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_canopy_ppfd.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_canopy_ppfd.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_canopy_ppfd.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_canopy_ppfd.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_canopy_ppfd.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_canopy_ppfd.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_canopy_ppfd.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_canopy_ppfd.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_canopy_ppfd.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_canopy_ppfd.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_canopy_ppfd.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_canopy_ppfd.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_canopy_ppfd.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_canopy_ppfd.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_canopy_ppfd.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_canopy_ppfd.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_canopy_ppfd.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_canopy_ppfd.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_canopy_ppfd.canopy_ppfd_observed IS '冠层光合光子通量密度（PPFD） / umol_m2_s';

-- research_obs_cotton_ginning
CREATE TABLE research_obs_cotton_ginning (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	lint_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (lint_mass_kg > '-Infinity'::numeric AND lint_mass_kg < 'Infinity'::numeric AND lint_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_cotton_ginning IS '轧花后皮棉称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_cotton_ginning.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_cotton_ginning.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_cotton_ginning.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_cotton_ginning.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_cotton_ginning.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_cotton_ginning.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_cotton_ginning.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_cotton_ginning.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_cotton_ginning.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_cotton_ginning.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_cotton_ginning.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_cotton_ginning.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_cotton_ginning.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_cotton_ginning.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_cotton_ginning.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_cotton_ginning.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_cotton_ginning.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_cotton_ginning.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_cotton_ginning.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_cotton_ginning.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_cotton_ginning.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_cotton_ginning.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_cotton_ginning.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_cotton_ginning.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_cotton_ginning.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_cotton_ginning.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_cotton_ginning.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_cotton_ginning.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_cotton_ginning.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_cotton_ginning.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_cotton_ginning.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_cotton_ginning.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_cotton_ginning.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_cotton_ginning.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_cotton_ginning.lint_mass_kg IS '皮棉重 / kg';

-- research_obs_cotton_harvest
CREATE TABLE research_obs_cotton_harvest (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	seed_cotton_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (seed_cotton_mass_kg > '-Infinity'::numeric AND seed_cotton_mass_kg < 'Infinity'::numeric AND seed_cotton_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_cotton_harvest IS '籽棉采收称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_cotton_harvest.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_cotton_harvest.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_cotton_harvest.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_cotton_harvest.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_cotton_harvest.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_cotton_harvest.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_cotton_harvest.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_cotton_harvest.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_cotton_harvest.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_cotton_harvest.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_cotton_harvest.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_cotton_harvest.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_cotton_harvest.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_cotton_harvest.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_cotton_harvest.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_cotton_harvest.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_cotton_harvest.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_cotton_harvest.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_cotton_harvest.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_cotton_harvest.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_cotton_harvest.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_cotton_harvest.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_cotton_harvest.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_cotton_harvest.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_cotton_harvest.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_cotton_harvest.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_cotton_harvest.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_cotton_harvest.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_cotton_harvest.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_cotton_harvest.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_cotton_harvest.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_cotton_harvest.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_cotton_harvest.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_cotton_harvest.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_cotton_harvest.seed_cotton_mass_kg IS '籽棉重 / kg';

-- research_obs_cotton_plant_reproduction
CREATE TABLE research_obs_cotton_plant_reproduction (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	boll_count NUMERIC,
	fruiting_branch_count NUMERIC,
	open_boll_fraction NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (boll_count > '-Infinity'::numeric AND boll_count < 'Infinity'::numeric AND boll_count = trunc(boll_count) AND boll_count >= 0),
	CHECK (fruiting_branch_count > '-Infinity'::numeric AND fruiting_branch_count < 'Infinity'::numeric AND fruiting_branch_count = trunc(fruiting_branch_count) AND fruiting_branch_count >= 0),
	CHECK (open_boll_fraction > '-Infinity'::numeric AND open_boll_fraction < 'Infinity'::numeric AND open_boll_fraction >= 0 AND open_boll_fraction <= 1),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_cotton_plant_reproduction IS '单株棉花果枝棉铃状态观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.boll_count IS '棉铃数 / count';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.fruiting_branch_count IS '果枝数 / count';
COMMENT ON COLUMN research_obs_cotton_plant_reproduction.open_boll_fraction IS '吐絮率 / fraction';

-- research_obs_ear_position
CREATE TABLE research_obs_ear_position (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	ear_height_cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (ear_height_cm > '-Infinity'::numeric AND ear_height_cm < 'Infinity'::numeric AND ear_height_cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_ear_position IS '单株穗位高观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_ear_position.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_ear_position.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_ear_position.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_ear_position.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_ear_position.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_ear_position.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_ear_position.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_ear_position.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_ear_position.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_ear_position.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_ear_position.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_ear_position.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_ear_position.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_ear_position.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_ear_position.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_ear_position.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_ear_position.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_ear_position.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_ear_position.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_ear_position.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_ear_position.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_ear_position.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_ear_position.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_ear_position.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_ear_position.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_ear_position.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_ear_position.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_ear_position.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_ear_position.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_ear_position.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_ear_position.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_ear_position.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_ear_position.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_ear_position.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_ear_position.ear_height_cm IS '穗位高 / cm';

-- research_obs_forage_sample_chain
CREATE TABLE research_obs_forage_sample_chain (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	cut_dry_mass_kg NUMERIC,
	cut_fresh_mass_kg NUMERIC,
	dry_matter_fraction NUMERIC,
	dry_matter_yield_kg_ha NUMERIC,
	stubble_height_cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (cut_dry_mass_kg > '-Infinity'::numeric AND cut_dry_mass_kg < 'Infinity'::numeric AND cut_dry_mass_kg >= 0),
	CHECK (cut_fresh_mass_kg > '-Infinity'::numeric AND cut_fresh_mass_kg < 'Infinity'::numeric AND cut_fresh_mass_kg >= 0),
	CHECK (dry_matter_fraction > '-Infinity'::numeric AND dry_matter_fraction < 'Infinity'::numeric AND dry_matter_fraction >= 0 AND dry_matter_fraction <= 1),
	CHECK (dry_matter_yield_kg_ha > '-Infinity'::numeric AND dry_matter_yield_kg_ha < 'Infinity'::numeric AND dry_matter_yield_kg_ha >= 0),
	CHECK (stubble_height_cm > '-Infinity'::numeric AND stubble_height_cm < 'Infinity'::numeric AND stubble_height_cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_forage_sample_chain IS '同次刈割样本鲜干重与干物质结果；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_forage_sample_chain.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_forage_sample_chain.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_forage_sample_chain.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_forage_sample_chain.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_forage_sample_chain.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_forage_sample_chain.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_forage_sample_chain.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_forage_sample_chain.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_forage_sample_chain.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_forage_sample_chain.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_forage_sample_chain.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_forage_sample_chain.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_forage_sample_chain.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_forage_sample_chain.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_forage_sample_chain.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_forage_sample_chain.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_forage_sample_chain.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_forage_sample_chain.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_forage_sample_chain.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_forage_sample_chain.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_forage_sample_chain.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_forage_sample_chain.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_forage_sample_chain.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_forage_sample_chain.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_forage_sample_chain.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_forage_sample_chain.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_forage_sample_chain.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_forage_sample_chain.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_forage_sample_chain.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_forage_sample_chain.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_forage_sample_chain.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_forage_sample_chain.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_forage_sample_chain.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_forage_sample_chain.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_forage_sample_chain.cut_dry_mass_kg IS '刈割茎叶干重 / kg';
COMMENT ON COLUMN research_obs_forage_sample_chain.cut_fresh_mass_kg IS '刈割茎叶鲜重 / kg';
COMMENT ON COLUMN research_obs_forage_sample_chain.dry_matter_fraction IS '茎叶干物质质量分数 / fraction';
COMMENT ON COLUMN research_obs_forage_sample_chain.dry_matter_yield_kg_ha IS '干物质产量 / kg_ha';
COMMENT ON COLUMN research_obs_forage_sample_chain.stubble_height_cm IS '留茬高度 / cm';

-- research_obs_fresh_pod_harvest
CREATE TABLE research_obs_fresh_pod_harvest (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	marketable_pod_count NUMERIC,
	marketable_pod_fresh_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (marketable_pod_count > '-Infinity'::numeric AND marketable_pod_count < 'Infinity'::numeric AND marketable_pod_count = trunc(marketable_pod_count) AND marketable_pod_count >= 0),
	CHECK (marketable_pod_fresh_mass_kg > '-Infinity'::numeric AND marketable_pod_fresh_mass_kg < 'Infinity'::numeric AND marketable_pod_fresh_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_fresh_pod_harvest IS '商品鲜荚采收称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.marketable_pod_count IS '商品鲜荚数 / count';
COMMENT ON COLUMN research_obs_fresh_pod_harvest.marketable_pod_fresh_mass_kg IS '商品鲜荚重 / kg';

-- research_obs_fresh_seed_harvest
CREATE TABLE research_obs_fresh_seed_harvest (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	seed_fresh_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (seed_fresh_mass_kg > '-Infinity'::numeric AND seed_fresh_mass_kg < 'Infinity'::numeric AND seed_fresh_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_fresh_seed_harvest IS '鲜籽粒剥荚称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_fresh_seed_harvest.seed_fresh_mass_kg IS '籽粒鲜重 / kg';

-- research_obs_fruit_harvest
CREATE TABLE research_obs_fruit_harvest (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	marketable_fruit_count NUMERIC,
	marketable_fruit_fresh_mass_kg NUMERIC,
	ripe_fruit_fresh_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (marketable_fruit_count > '-Infinity'::numeric AND marketable_fruit_count < 'Infinity'::numeric AND marketable_fruit_count = trunc(marketable_fruit_count) AND marketable_fruit_count >= 0),
	CHECK (marketable_fruit_fresh_mass_kg > '-Infinity'::numeric AND marketable_fruit_fresh_mass_kg < 'Infinity'::numeric AND marketable_fruit_fresh_mass_kg >= 0),
	CHECK (ripe_fruit_fresh_mass_kg > '-Infinity'::numeric AND ripe_fruit_fresh_mass_kg < 'Infinity'::numeric AND ripe_fruit_fresh_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_fruit_harvest IS '样方果实批次采收称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_fruit_harvest.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_fruit_harvest.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_fruit_harvest.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_fruit_harvest.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_fruit_harvest.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_fruit_harvest.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_fruit_harvest.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_fruit_harvest.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_fruit_harvest.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_fruit_harvest.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_fruit_harvest.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_fruit_harvest.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_fruit_harvest.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_fruit_harvest.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_fruit_harvest.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_fruit_harvest.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_fruit_harvest.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_fruit_harvest.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_fruit_harvest.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_fruit_harvest.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_fruit_harvest.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_fruit_harvest.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_fruit_harvest.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_fruit_harvest.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_fruit_harvest.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_fruit_harvest.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_fruit_harvest.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_fruit_harvest.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_fruit_harvest.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_fruit_harvest.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_fruit_harvest.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_fruit_harvest.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_fruit_harvest.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_fruit_harvest.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_fruit_harvest.marketable_fruit_count IS '商品果数 / count';
COMMENT ON COLUMN research_obs_fruit_harvest.marketable_fruit_fresh_mass_kg IS '商品果鲜重 / kg';
COMMENT ON COLUMN research_obs_fruit_harvest.ripe_fruit_fresh_mass_kg IS '成熟果实鲜重 / kg';

-- research_obs_fruit_period_yield
CREATE TABLE research_obs_fruit_period_yield (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	marketable_fruit_yield NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (marketable_fruit_yield > '-Infinity'::numeric AND marketable_fruit_yield < 'Infinity'::numeric AND marketable_fruit_yield >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_fruit_period_yield IS '明确统计期商品果产量登记；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_fruit_period_yield.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_fruit_period_yield.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_fruit_period_yield.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_fruit_period_yield.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_fruit_period_yield.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_fruit_period_yield.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_fruit_period_yield.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_fruit_period_yield.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_fruit_period_yield.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_fruit_period_yield.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_fruit_period_yield.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_fruit_period_yield.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_fruit_period_yield.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_fruit_period_yield.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_fruit_period_yield.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_fruit_period_yield.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_fruit_period_yield.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_fruit_period_yield.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_fruit_period_yield.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_fruit_period_yield.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_fruit_period_yield.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_fruit_period_yield.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_fruit_period_yield.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_fruit_period_yield.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_fruit_period_yield.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_fruit_period_yield.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_fruit_period_yield.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_fruit_period_yield.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_fruit_period_yield.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_fruit_period_yield.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_fruit_period_yield.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_fruit_period_yield.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_fruit_period_yield.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_fruit_period_yield.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_fruit_period_yield.marketable_fruit_yield IS '商品果产量 / kg_m2';

-- research_obs_grain_count_mass
CREATE TABLE research_obs_grain_count_mass (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	hundred_seed_mass_g NUMERIC,
	thousand_grain_mass_g NUMERIC,
	thousand_seed_mass_g NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (hundred_seed_mass_g > '-Infinity'::numeric AND hundred_seed_mass_g < 'Infinity'::numeric AND hundred_seed_mass_g >= 0),
	CHECK (thousand_grain_mass_g > '-Infinity'::numeric AND thousand_grain_mass_g < 'Infinity'::numeric AND thousand_grain_mass_g >= 0),
	CHECK (thousand_seed_mass_g > '-Infinity'::numeric AND thousand_seed_mass_g < 'Infinity'::numeric AND thousand_seed_mass_g >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_grain_count_mass IS '百粒千粒质量测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_grain_count_mass.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_grain_count_mass.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_grain_count_mass.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_grain_count_mass.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_grain_count_mass.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_grain_count_mass.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_grain_count_mass.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_grain_count_mass.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_grain_count_mass.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_grain_count_mass.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_grain_count_mass.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_grain_count_mass.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_grain_count_mass.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_grain_count_mass.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_grain_count_mass.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_grain_count_mass.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_grain_count_mass.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_grain_count_mass.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_grain_count_mass.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_grain_count_mass.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_grain_count_mass.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_grain_count_mass.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_grain_count_mass.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_grain_count_mass.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_grain_count_mass.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_grain_count_mass.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_grain_count_mass.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_grain_count_mass.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_grain_count_mass.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_grain_count_mass.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_grain_count_mass.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_grain_count_mass.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_grain_count_mass.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_grain_count_mass.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_grain_count_mass.hundred_seed_mass_g IS '百粒重 / g';
COMMENT ON COLUMN research_obs_grain_count_mass.thousand_grain_mass_g IS '千粒重 / g';
COMMENT ON COLUMN research_obs_grain_count_mass.thousand_seed_mass_g IS '千粒重 / g';

-- research_obs_grain_filling
CREATE TABLE research_obs_grain_filling (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	filled_achene_fraction NUMERIC,
	filled_grain_fraction NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (filled_achene_fraction > '-Infinity'::numeric AND filled_achene_fraction < 'Infinity'::numeric AND filled_achene_fraction >= 0 AND filled_achene_fraction <= 1),
	CHECK (filled_grain_fraction > '-Infinity'::numeric AND filled_grain_fraction < 'Infinity'::numeric AND filled_grain_fraction >= 0 AND filled_grain_fraction <= 1),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_grain_filling IS '籽粒充实率检测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_grain_filling.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_grain_filling.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_grain_filling.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_grain_filling.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_grain_filling.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_grain_filling.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_grain_filling.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_grain_filling.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_grain_filling.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_grain_filling.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_grain_filling.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_grain_filling.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_grain_filling.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_grain_filling.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_grain_filling.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_grain_filling.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_grain_filling.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_grain_filling.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_grain_filling.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_grain_filling.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_grain_filling.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_grain_filling.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_grain_filling.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_grain_filling.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_grain_filling.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_grain_filling.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_grain_filling.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_grain_filling.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_grain_filling.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_grain_filling.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_grain_filling.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_grain_filling.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_grain_filling.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_grain_filling.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_grain_filling.filled_achene_fraction IS '瘦果充实率 / fraction';
COMMENT ON COLUMN research_obs_grain_filling.filled_grain_fraction IS '籽粒充实率 / fraction';

-- research_obs_grain_mass_processing
CREATE TABLE research_obs_grain_mass_processing (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	grain_mass_kg NUMERIC,
	seed_dry_mass_kg NUMERIC,
	threshed_achene_mass_kg NUMERIC,
	threshed_grain_mass_kg NUMERIC,
	threshed_seed_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (grain_mass_kg > '-Infinity'::numeric AND grain_mass_kg < 'Infinity'::numeric AND grain_mass_kg >= 0),
	CHECK (seed_dry_mass_kg > '-Infinity'::numeric AND seed_dry_mass_kg < 'Infinity'::numeric AND seed_dry_mass_kg >= 0),
	CHECK (threshed_achene_mass_kg > '-Infinity'::numeric AND threshed_achene_mass_kg < 'Infinity'::numeric AND threshed_achene_mass_kg >= 0),
	CHECK (threshed_grain_mass_kg > '-Infinity'::numeric AND threshed_grain_mass_kg < 'Infinity'::numeric AND threshed_grain_mass_kg >= 0),
	CHECK (threshed_seed_mass_kg > '-Infinity'::numeric AND threshed_seed_mass_kg < 'Infinity'::numeric AND threshed_seed_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_grain_mass_processing IS '籽粒脱粒或干燥称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_grain_mass_processing.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_grain_mass_processing.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_grain_mass_processing.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_grain_mass_processing.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_grain_mass_processing.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_grain_mass_processing.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_grain_mass_processing.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_grain_mass_processing.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_grain_mass_processing.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_grain_mass_processing.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_grain_mass_processing.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_grain_mass_processing.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_grain_mass_processing.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_grain_mass_processing.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_grain_mass_processing.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_grain_mass_processing.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_grain_mass_processing.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_grain_mass_processing.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_grain_mass_processing.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_grain_mass_processing.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_grain_mass_processing.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_grain_mass_processing.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_grain_mass_processing.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_grain_mass_processing.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_grain_mass_processing.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_grain_mass_processing.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_grain_mass_processing.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_grain_mass_processing.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_grain_mass_processing.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_grain_mass_processing.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_grain_mass_processing.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_grain_mass_processing.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_grain_mass_processing.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_grain_mass_processing.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_grain_mass_processing.grain_mass_kg IS '籽粒重 / kg';
COMMENT ON COLUMN research_obs_grain_mass_processing.seed_dry_mass_kg IS '籽粒干重 / kg';
COMMENT ON COLUMN research_obs_grain_mass_processing.threshed_achene_mass_kg IS '脱盘瘦果重 / kg';
COMMENT ON COLUMN research_obs_grain_mass_processing.threshed_grain_mass_kg IS '脱粒籽粒重 / kg';
COMMENT ON COLUMN research_obs_grain_mass_processing.threshed_seed_mass_kg IS '脱壳或脱粒种子重 / kg';

-- research_obs_grain_moisture
CREATE TABLE research_obs_grain_moisture (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	achene_moisture_fraction NUMERIC,
	grain_moisture_fraction NUMERIC,
	seed_moisture_fraction NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (achene_moisture_fraction > '-Infinity'::numeric AND achene_moisture_fraction < 'Infinity'::numeric AND achene_moisture_fraction >= 0 AND achene_moisture_fraction <= 1),
	CHECK (grain_moisture_fraction > '-Infinity'::numeric AND grain_moisture_fraction < 'Infinity'::numeric AND grain_moisture_fraction >= 0 AND grain_moisture_fraction <= 1),
	CHECK (seed_moisture_fraction > '-Infinity'::numeric AND seed_moisture_fraction < 'Infinity'::numeric AND seed_moisture_fraction >= 0 AND seed_moisture_fraction <= 1),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_grain_moisture IS '籽粒含水率检测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_grain_moisture.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_grain_moisture.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_grain_moisture.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_grain_moisture.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_grain_moisture.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_grain_moisture.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_grain_moisture.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_grain_moisture.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_grain_moisture.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_grain_moisture.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_grain_moisture.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_grain_moisture.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_grain_moisture.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_grain_moisture.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_grain_moisture.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_grain_moisture.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_grain_moisture.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_grain_moisture.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_grain_moisture.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_grain_moisture.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_grain_moisture.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_grain_moisture.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_grain_moisture.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_grain_moisture.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_grain_moisture.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_grain_moisture.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_grain_moisture.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_grain_moisture.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_grain_moisture.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_grain_moisture.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_grain_moisture.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_grain_moisture.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_grain_moisture.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_grain_moisture.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_grain_moisture.achene_moisture_fraction IS '瘦果含水质量分数 / fraction';
COMMENT ON COLUMN research_obs_grain_moisture.grain_moisture_fraction IS '籽粒含水质量分数 / fraction';
COMMENT ON COLUMN research_obs_grain_moisture.seed_moisture_fraction IS '籽实含水质量分数 / fraction';

-- research_obs_groundnut_pod_count
CREATE TABLE research_obs_groundnut_pod_count (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	mature_pod_count NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (mature_pod_count > '-Infinity'::numeric AND mature_pod_count < 'Infinity'::numeric AND mature_pod_count = trunc(mature_pod_count) AND mature_pod_count >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_groundnut_pod_count IS '样方花生成熟荚果计数；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_groundnut_pod_count.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_groundnut_pod_count.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_groundnut_pod_count.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_groundnut_pod_count.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_groundnut_pod_count.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_groundnut_pod_count.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_groundnut_pod_count.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_groundnut_pod_count.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_groundnut_pod_count.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_groundnut_pod_count.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_groundnut_pod_count.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_groundnut_pod_count.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_groundnut_pod_count.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_groundnut_pod_count.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_groundnut_pod_count.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_groundnut_pod_count.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_groundnut_pod_count.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_groundnut_pod_count.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_groundnut_pod_count.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_groundnut_pod_count.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_groundnut_pod_count.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_groundnut_pod_count.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_groundnut_pod_count.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_groundnut_pod_count.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_groundnut_pod_count.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_groundnut_pod_count.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_groundnut_pod_count.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_groundnut_pod_count.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_groundnut_pod_count.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_groundnut_pod_count.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_groundnut_pod_count.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_groundnut_pod_count.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_groundnut_pod_count.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_groundnut_pod_count.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_groundnut_pod_count.mature_pod_count IS '成熟荚果数 / count';

-- research_obs_groundnut_processed_sample
CREATE TABLE research_obs_groundnut_processed_sample (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	dry_pod_mass_kg NUMERIC,
	pod_yield_kg_ha NUMERIC,
	shelled_kernel_mass_kg NUMERIC,
	shelling_fraction NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (dry_pod_mass_kg > '-Infinity'::numeric AND dry_pod_mass_kg < 'Infinity'::numeric AND dry_pod_mass_kg >= 0),
	CHECK (pod_yield_kg_ha > '-Infinity'::numeric AND pod_yield_kg_ha < 'Infinity'::numeric AND pod_yield_kg_ha >= 0),
	CHECK (shelled_kernel_mass_kg > '-Infinity'::numeric AND shelled_kernel_mass_kg < 'Infinity'::numeric AND shelled_kernel_mass_kg >= 0),
	CHECK (shelling_fraction > '-Infinity'::numeric AND shelling_fraction < 'Infinity'::numeric AND shelling_fraction >= 0 AND shelling_fraction <= 1),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_groundnut_processed_sample IS '同批花生荚果干重脱壳与出仁结果；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.dry_pod_mass_kg IS '荚果干重 / kg';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.pod_yield_kg_ha IS '荚果产量 / kg_ha';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.shelled_kernel_mass_kg IS '籽仁重 / kg';
COMMENT ON COLUMN research_obs_groundnut_processed_sample.shelling_fraction IS '出仁率 / fraction';

-- research_obs_head_dimensions
CREATE TABLE research_obs_head_dimensions (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	head_diameter_cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (head_diameter_cm > '-Infinity'::numeric AND head_diameter_cm < 'Infinity'::numeric AND head_diameter_cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_head_dimensions IS '单株花盘尺寸观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_head_dimensions.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_head_dimensions.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_head_dimensions.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_head_dimensions.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_head_dimensions.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_head_dimensions.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_head_dimensions.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_head_dimensions.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_head_dimensions.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_head_dimensions.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_head_dimensions.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_head_dimensions.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_head_dimensions.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_head_dimensions.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_head_dimensions.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_head_dimensions.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_head_dimensions.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_head_dimensions.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_head_dimensions.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_head_dimensions.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_head_dimensions.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_head_dimensions.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_head_dimensions.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_head_dimensions.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_head_dimensions.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_head_dimensions.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_head_dimensions.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_head_dimensions.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_head_dimensions.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_head_dimensions.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_head_dimensions.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_head_dimensions.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_head_dimensions.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_head_dimensions.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_head_dimensions.head_diameter_cm IS '花盘直径 / cm';

-- research_obs_irrigation_daily
CREATE TABLE research_obs_irrigation_daily (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	irrigation_depth_daily NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (irrigation_depth_daily > '-Infinity'::numeric AND irrigation_depth_daily < 'Infinity'::numeric AND irrigation_depth_daily >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_irrigation_daily IS '整地块日灌溉记录；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_irrigation_daily.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_irrigation_daily.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_irrigation_daily.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_irrigation_daily.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_irrigation_daily.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_irrigation_daily.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_irrigation_daily.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_irrigation_daily.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_irrigation_daily.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_irrigation_daily.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_irrigation_daily.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_irrigation_daily.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_irrigation_daily.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_irrigation_daily.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_irrigation_daily.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_irrigation_daily.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_irrigation_daily.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_irrigation_daily.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_irrigation_daily.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_irrigation_daily.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_irrigation_daily.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_irrigation_daily.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_irrigation_daily.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_irrigation_daily.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_irrigation_daily.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_irrigation_daily.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_irrigation_daily.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_irrigation_daily.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_irrigation_daily.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_irrigation_daily.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_irrigation_daily.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_irrigation_daily.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_irrigation_daily.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_irrigation_daily.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_irrigation_daily.irrigation_depth_daily IS '日灌溉深度 / mm';

-- research_obs_leaf_area_index
CREATE TABLE research_obs_leaf_area_index (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	lai_point NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (lai_point > '-Infinity'::numeric AND lai_point < 'Infinity'::numeric AND lai_point >= 0 AND lai_point <= 15),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_leaf_area_index IS '叶面积指数测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_leaf_area_index.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_leaf_area_index.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_leaf_area_index.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_leaf_area_index.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_leaf_area_index.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_leaf_area_index.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_leaf_area_index.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_leaf_area_index.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_leaf_area_index.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_leaf_area_index.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_leaf_area_index.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_leaf_area_index.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_leaf_area_index.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_leaf_area_index.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_leaf_area_index.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_leaf_area_index.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_leaf_area_index.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_leaf_area_index.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_leaf_area_index.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_leaf_area_index.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_leaf_area_index.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_leaf_area_index.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_leaf_area_index.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_leaf_area_index.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_leaf_area_index.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_leaf_area_index.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_leaf_area_index.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_leaf_area_index.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_leaf_area_index.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_leaf_area_index.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_leaf_area_index.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_leaf_area_index.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_leaf_area_index.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_leaf_area_index.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_leaf_area_index.lai_point IS '叶面积指数 / m2_m2';

-- research_obs_leafy_harvest
CREATE TABLE research_obs_leafy_harvest (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	marketable_fresh_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (marketable_fresh_mass_kg > '-Infinity'::numeric AND marketable_fresh_mass_kg < 'Infinity'::numeric AND marketable_fresh_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_leafy_harvest IS '样方商品叶菜采收称鲜；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_leafy_harvest.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_leafy_harvest.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_leafy_harvest.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_leafy_harvest.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_leafy_harvest.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_leafy_harvest.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_leafy_harvest.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_leafy_harvest.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_leafy_harvest.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_leafy_harvest.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_leafy_harvest.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_leafy_harvest.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_leafy_harvest.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_leafy_harvest.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_leafy_harvest.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_leafy_harvest.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_leafy_harvest.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_leafy_harvest.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_leafy_harvest.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_leafy_harvest.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_leafy_harvest.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_leafy_harvest.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_leafy_harvest.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_leafy_harvest.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_leafy_harvest.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_leafy_harvest.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_leafy_harvest.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_leafy_harvest.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_leafy_harvest.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_leafy_harvest.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_leafy_harvest.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_leafy_harvest.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_leafy_harvest.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_leafy_harvest.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_leafy_harvest.marketable_fresh_mass_kg IS '商品部位鲜重 / kg';

-- research_obs_location_height
CREATE TABLE research_obs_location_height (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	height_cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (height_cm > '-Infinity'::numeric AND height_cm < 'Infinity'::numeric AND height_cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_location_height IS '采样位置株高观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_location_height.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_location_height.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_location_height.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_location_height.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_location_height.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_location_height.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_location_height.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_location_height.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_location_height.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_location_height.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_location_height.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_location_height.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_location_height.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_location_height.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_location_height.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_location_height.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_location_height.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_location_height.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_location_height.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_location_height.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_location_height.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_location_height.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_location_height.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_location_height.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_location_height.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_location_height.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_location_height.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_location_height.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_location_height.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_location_height.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_location_height.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_location_height.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_location_height.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_location_height.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_location_height.height_cm IS '株高 / cm';

-- research_obs_medicinal_dry
CREATE TABLE research_obs_medicinal_dry (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	organ_dry_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (organ_dry_mass_kg > '-Infinity'::numeric AND organ_dry_mass_kg < 'Infinity'::numeric AND organ_dry_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_medicinal_dry IS '指定药用器官干燥称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_medicinal_dry.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_medicinal_dry.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_medicinal_dry.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_medicinal_dry.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_medicinal_dry.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_medicinal_dry.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_medicinal_dry.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_medicinal_dry.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_medicinal_dry.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_medicinal_dry.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_medicinal_dry.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_medicinal_dry.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_medicinal_dry.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_medicinal_dry.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_medicinal_dry.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_medicinal_dry.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_medicinal_dry.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_medicinal_dry.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_medicinal_dry.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_medicinal_dry.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_medicinal_dry.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_medicinal_dry.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_medicinal_dry.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_medicinal_dry.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_medicinal_dry.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_medicinal_dry.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_medicinal_dry.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_medicinal_dry.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_medicinal_dry.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_medicinal_dry.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_medicinal_dry.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_medicinal_dry.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_medicinal_dry.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_medicinal_dry.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_medicinal_dry.organ_dry_mass_kg IS '药用器官干重 / kg';

-- research_obs_medicinal_fresh
CREATE TABLE research_obs_medicinal_fresh (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	organ_fresh_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (organ_fresh_mass_kg > '-Infinity'::numeric AND organ_fresh_mass_kg < 'Infinity'::numeric AND organ_fresh_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_medicinal_fresh IS '指定药用器官采收称鲜；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_medicinal_fresh.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_medicinal_fresh.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_medicinal_fresh.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_medicinal_fresh.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_medicinal_fresh.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_medicinal_fresh.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_medicinal_fresh.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_medicinal_fresh.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_medicinal_fresh.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_medicinal_fresh.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_medicinal_fresh.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_medicinal_fresh.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_medicinal_fresh.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_medicinal_fresh.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_medicinal_fresh.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_medicinal_fresh.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_medicinal_fresh.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_medicinal_fresh.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_medicinal_fresh.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_medicinal_fresh.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_medicinal_fresh.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_medicinal_fresh.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_medicinal_fresh.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_medicinal_fresh.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_medicinal_fresh.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_medicinal_fresh.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_medicinal_fresh.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_medicinal_fresh.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_medicinal_fresh.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_medicinal_fresh.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_medicinal_fresh.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_medicinal_fresh.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_medicinal_fresh.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_medicinal_fresh.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_medicinal_fresh.organ_fresh_mass_kg IS '药用器官鲜重 / kg';

-- research_obs_plant_fresh_biomass
CREATE TABLE research_obs_plant_fresh_biomass (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	leaf_fresh_mass NUMERIC,
	stem_fresh_mass NUMERIC,
	stem_leaf_fresh_mass NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (leaf_fresh_mass > '-Infinity'::numeric AND leaf_fresh_mass < 'Infinity'::numeric AND leaf_fresh_mass >= 0),
	CHECK (stem_fresh_mass > '-Infinity'::numeric AND stem_fresh_mass < 'Infinity'::numeric AND stem_fresh_mass >= 0),
	CHECK (stem_leaf_fresh_mass > '-Infinity'::numeric AND stem_leaf_fresh_mass < 'Infinity'::numeric AND stem_leaf_fresh_mass >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_plant_fresh_biomass IS '单株茎叶鲜重测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.leaf_fresh_mass IS '叶鲜重 / g_plant';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.stem_fresh_mass IS '茎鲜重 / g_plant';
COMMENT ON COLUMN research_obs_plant_fresh_biomass.stem_leaf_fresh_mass IS '茎叶总鲜重 / g_plant';

-- research_obs_plant_fruit_set
CREATE TABLE research_obs_plant_fruit_set (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	fruit_count_per_plant NUMERIC,
	fruit_set_count NUMERIC,
	fruit_truss_count NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (fruit_count_per_plant > '-Infinity'::numeric AND fruit_count_per_plant < 'Infinity'::numeric AND fruit_count_per_plant = trunc(fruit_count_per_plant) AND fruit_count_per_plant >= 0),
	CHECK (fruit_set_count > '-Infinity'::numeric AND fruit_set_count < 'Infinity'::numeric AND fruit_set_count = trunc(fruit_set_count) AND fruit_set_count >= 0),
	CHECK (fruit_truss_count > '-Infinity'::numeric AND fruit_truss_count < 'Infinity'::numeric AND fruit_truss_count = trunc(fruit_truss_count) AND fruit_truss_count >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_plant_fruit_set IS '单株果穗坐果观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_plant_fruit_set.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_plant_fruit_set.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_plant_fruit_set.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_plant_fruit_set.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_plant_fruit_set.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_plant_fruit_set.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_plant_fruit_set.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_plant_fruit_set.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_plant_fruit_set.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_plant_fruit_set.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_plant_fruit_set.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_plant_fruit_set.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_plant_fruit_set.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_plant_fruit_set.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_plant_fruit_set.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_plant_fruit_set.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_plant_fruit_set.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_plant_fruit_set.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_plant_fruit_set.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_plant_fruit_set.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_plant_fruit_set.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_plant_fruit_set.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_plant_fruit_set.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_plant_fruit_set.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_plant_fruit_set.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_plant_fruit_set.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_plant_fruit_set.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_plant_fruit_set.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_plant_fruit_set.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_plant_fruit_set.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_plant_fruit_set.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_plant_fruit_set.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_plant_fruit_set.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_plant_fruit_set.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_plant_fruit_set.fruit_count_per_plant IS '果实数 / count';
COMMENT ON COLUMN research_obs_plant_fruit_set.fruit_set_count IS '坐果数 / count';
COMMENT ON COLUMN research_obs_plant_fruit_set.fruit_truss_count IS '果穗数 / count';

-- research_obs_plant_leaf_area
CREATE TABLE research_obs_plant_leaf_area (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	plant_leaf_area NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (plant_leaf_area > '-Infinity'::numeric AND plant_leaf_area < 'Infinity'::numeric AND plant_leaf_area >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_plant_leaf_area IS '单株总叶面积测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_plant_leaf_area.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_plant_leaf_area.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_plant_leaf_area.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_plant_leaf_area.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_plant_leaf_area.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_plant_leaf_area.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_plant_leaf_area.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_plant_leaf_area.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_plant_leaf_area.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_plant_leaf_area.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_plant_leaf_area.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_plant_leaf_area.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_plant_leaf_area.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_plant_leaf_area.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_plant_leaf_area.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_plant_leaf_area.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_plant_leaf_area.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_plant_leaf_area.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_plant_leaf_area.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_plant_leaf_area.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_plant_leaf_area.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_plant_leaf_area.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_plant_leaf_area.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_plant_leaf_area.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_plant_leaf_area.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_plant_leaf_area.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_plant_leaf_area.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_plant_leaf_area.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_plant_leaf_area.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_plant_leaf_area.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_plant_leaf_area.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_plant_leaf_area.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_plant_leaf_area.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_plant_leaf_area.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_plant_leaf_area.plant_leaf_area IS '总叶面积 / cm2_plant';

-- research_obs_plant_leaf_morphology
CREATE TABLE research_obs_plant_leaf_morphology (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	leaf_count NUMERIC,
	leaf_length NUMERIC,
	leaf_position NUMERIC,
	leaf_width NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (leaf_count > '-Infinity'::numeric AND leaf_count < 'Infinity'::numeric AND leaf_count = trunc(leaf_count) AND leaf_count >= 0),
	CHECK (leaf_length > '-Infinity'::numeric AND leaf_length < 'Infinity'::numeric AND leaf_length >= 0),
	CHECK (leaf_position > '-Infinity'::numeric AND leaf_position < 'Infinity'::numeric AND leaf_position = trunc(leaf_position) AND leaf_position >= 0),
	CHECK (leaf_width > '-Infinity'::numeric AND leaf_width < 'Infinity'::numeric AND leaf_width >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_plant_leaf_morphology IS '固定样株叶位与叶片形态观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.leaf_count IS '叶片数 / count';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.leaf_length IS '叶片长度 / cm';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.leaf_position IS '叶位序号 / count';
COMMENT ON COLUMN research_obs_plant_leaf_morphology.leaf_width IS '叶片宽度 / cm';

-- research_obs_plant_pod_count
CREATE TABLE research_obs_plant_pod_count (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	mature_pods_per_plant NUMERIC,
	pods_per_plant NUMERIC,
	silique_count NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (mature_pods_per_plant > '-Infinity'::numeric AND mature_pods_per_plant < 'Infinity'::numeric AND mature_pods_per_plant = trunc(mature_pods_per_plant) AND mature_pods_per_plant >= 0),
	CHECK (pods_per_plant > '-Infinity'::numeric AND pods_per_plant < 'Infinity'::numeric AND pods_per_plant = trunc(pods_per_plant) AND pods_per_plant >= 0),
	CHECK (silique_count > '-Infinity'::numeric AND silique_count < 'Infinity'::numeric AND silique_count = trunc(silique_count) AND silique_count >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_plant_pod_count IS '单株结荚结实状态观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_plant_pod_count.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_plant_pod_count.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_plant_pod_count.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_plant_pod_count.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_plant_pod_count.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_plant_pod_count.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_plant_pod_count.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_plant_pod_count.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_plant_pod_count.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_plant_pod_count.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_plant_pod_count.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_plant_pod_count.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_plant_pod_count.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_plant_pod_count.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_plant_pod_count.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_plant_pod_count.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_plant_pod_count.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_plant_pod_count.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_plant_pod_count.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_plant_pod_count.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_plant_pod_count.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_plant_pod_count.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_plant_pod_count.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_plant_pod_count.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_plant_pod_count.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_plant_pod_count.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_plant_pod_count.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_plant_pod_count.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_plant_pod_count.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_plant_pod_count.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_plant_pod_count.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_plant_pod_count.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_plant_pod_count.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_plant_pod_count.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_plant_pod_count.mature_pods_per_plant IS '成熟荚数 / count';
COMMENT ON COLUMN research_obs_plant_pod_count.pods_per_plant IS '结荚数 / count';
COMMENT ON COLUMN research_obs_plant_pod_count.silique_count IS '角果数 / count';

-- research_obs_plant_stem_dimensions
CREATE TABLE research_obs_plant_stem_dimensions (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	internode_length NUMERIC,
	main_vine_length_cm NUMERIC,
	plant_height NUMERIC,
	stem_diameter NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (internode_length > '-Infinity'::numeric AND internode_length < 'Infinity'::numeric AND internode_length >= 0),
	CHECK (main_vine_length_cm > '-Infinity'::numeric AND main_vine_length_cm < 'Infinity'::numeric AND main_vine_length_cm >= 0),
	CHECK (plant_height > '-Infinity'::numeric AND plant_height < 'Infinity'::numeric AND plant_height >= 0),
	CHECK (stem_diameter > '-Infinity'::numeric AND stem_diameter < 'Infinity'::numeric AND stem_diameter >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_plant_stem_dimensions IS '固定样株茎蔓尺寸观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.internode_length IS '节间长 / cm';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.main_vine_length_cm IS '主蔓长度 / cm';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.plant_height IS '株高 / cm';
COMMENT ON COLUMN research_obs_plant_stem_dimensions.stem_diameter IS '茎粗 / mm';

-- research_obs_pod_seed_count
CREATE TABLE research_obs_pod_seed_count (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	seeds_per_pod NUMERIC,
	seeds_per_silique NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (seeds_per_pod > '-Infinity'::numeric AND seeds_per_pod < 'Infinity'::numeric AND seeds_per_pod = trunc(seeds_per_pod) AND seeds_per_pod >= 0),
	CHECK (seeds_per_silique > '-Infinity'::numeric AND seeds_per_silique < 'Infinity'::numeric AND seeds_per_silique = trunc(seeds_per_silique) AND seeds_per_silique >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_pod_seed_count IS '单株指定荚籽粒测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_pod_seed_count.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_pod_seed_count.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_pod_seed_count.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_pod_seed_count.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_pod_seed_count.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_pod_seed_count.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_pod_seed_count.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_pod_seed_count.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_pod_seed_count.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_pod_seed_count.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_pod_seed_count.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_pod_seed_count.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_pod_seed_count.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_pod_seed_count.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_pod_seed_count.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_pod_seed_count.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_pod_seed_count.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_pod_seed_count.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_pod_seed_count.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_pod_seed_count.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_pod_seed_count.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_pod_seed_count.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_pod_seed_count.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_pod_seed_count.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_pod_seed_count.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_pod_seed_count.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_pod_seed_count.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_pod_seed_count.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_pod_seed_count.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_pod_seed_count.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_pod_seed_count.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_pod_seed_count.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_pod_seed_count.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_pod_seed_count.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_pod_seed_count.seeds_per_pod IS '每荚籽粒数 / count';
COMMENT ON COLUMN research_obs_pod_seed_count.seeds_per_silique IS '每角粒数 / count';

-- research_obs_quadrat_reproductive_count
CREATE TABLE research_obs_quadrat_reproductive_count (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	capsule_count NUMERIC,
	ear_count NUMERIC,
	fertile_panicle_count NUMERIC,
	fertile_spikes_per_m2 NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (capsule_count > '-Infinity'::numeric AND capsule_count < 'Infinity'::numeric AND capsule_count = trunc(capsule_count) AND capsule_count >= 0),
	CHECK (ear_count > '-Infinity'::numeric AND ear_count < 'Infinity'::numeric AND ear_count = trunc(ear_count) AND ear_count >= 0),
	CHECK (fertile_panicle_count > '-Infinity'::numeric AND fertile_panicle_count < 'Infinity'::numeric AND fertile_panicle_count = trunc(fertile_panicle_count) AND fertile_panicle_count >= 0),
	CHECK (fertile_spikes_per_m2 > '-Infinity'::numeric AND fertile_spikes_per_m2 < 'Infinity'::numeric AND fertile_spikes_per_m2 >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_quadrat_reproductive_count IS '样方生殖器官计数；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.capsule_count IS '蒴果数 / count';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.ear_count IS '穗数 / count';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.fertile_panicle_count IS '有效穗数 / count';
COMMENT ON COLUMN research_obs_quadrat_reproductive_count.fertile_spikes_per_m2 IS '有效穗密度 / count_m2';

-- research_obs_raceme_order
CREATE TABLE research_obs_raceme_order (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	raceme_order NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (raceme_order > '-Infinity'::numeric AND raceme_order < 'Infinity'::numeric AND raceme_order = trunc(raceme_order) AND raceme_order >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_raceme_order IS '单株果序级次观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_raceme_order.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_raceme_order.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_raceme_order.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_raceme_order.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_raceme_order.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_raceme_order.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_raceme_order.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_raceme_order.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_raceme_order.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_raceme_order.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_raceme_order.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_raceme_order.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_raceme_order.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_raceme_order.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_raceme_order.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_raceme_order.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_raceme_order.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_raceme_order.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_raceme_order.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_raceme_order.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_raceme_order.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_raceme_order.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_raceme_order.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_raceme_order.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_raceme_order.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_raceme_order.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_raceme_order.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_raceme_order.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_raceme_order.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_raceme_order.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_raceme_order.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_raceme_order.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_raceme_order.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_raceme_order.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_raceme_order.raceme_order IS '果序级次 / count';

-- research_obs_rhizome_dry
CREATE TABLE research_obs_rhizome_dry (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	rhizome_dry_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (rhizome_dry_mass_kg > '-Infinity'::numeric AND rhizome_dry_mass_kg < 'Infinity'::numeric AND rhizome_dry_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_rhizome_dry IS '药用根茎干燥称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_rhizome_dry.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_rhizome_dry.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_rhizome_dry.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_rhizome_dry.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_rhizome_dry.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_rhizome_dry.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_rhizome_dry.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_rhizome_dry.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_rhizome_dry.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_rhizome_dry.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_rhizome_dry.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_rhizome_dry.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_rhizome_dry.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_rhizome_dry.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_rhizome_dry.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_rhizome_dry.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_rhizome_dry.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_rhizome_dry.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_rhizome_dry.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_rhizome_dry.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_rhizome_dry.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_rhizome_dry.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_rhizome_dry.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_rhizome_dry.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_rhizome_dry.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_rhizome_dry.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_rhizome_dry.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_rhizome_dry.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_rhizome_dry.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_rhizome_dry.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_rhizome_dry.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_rhizome_dry.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_rhizome_dry.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_rhizome_dry.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_rhizome_dry.rhizome_dry_mass_kg IS '根茎干重 / kg';

-- research_obs_rhizome_fresh
CREATE TABLE research_obs_rhizome_fresh (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	rhizome_fresh_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (rhizome_fresh_mass_kg > '-Infinity'::numeric AND rhizome_fresh_mass_kg < 'Infinity'::numeric AND rhizome_fresh_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_rhizome_fresh IS '药用根茎采收称鲜；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_rhizome_fresh.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_rhizome_fresh.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_rhizome_fresh.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_rhizome_fresh.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_rhizome_fresh.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_rhizome_fresh.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_rhizome_fresh.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_rhizome_fresh.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_rhizome_fresh.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_rhizome_fresh.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_rhizome_fresh.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_rhizome_fresh.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_rhizome_fresh.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_rhizome_fresh.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_rhizome_fresh.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_rhizome_fresh.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_rhizome_fresh.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_rhizome_fresh.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_rhizome_fresh.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_rhizome_fresh.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_rhizome_fresh.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_rhizome_fresh.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_rhizome_fresh.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_rhizome_fresh.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_rhizome_fresh.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_rhizome_fresh.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_rhizome_fresh.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_rhizome_fresh.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_rhizome_fresh.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_rhizome_fresh.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_rhizome_fresh.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_rhizome_fresh.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_rhizome_fresh.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_rhizome_fresh.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_rhizome_fresh.rhizome_fresh_mass_kg IS '根茎鲜重 / kg';

-- research_obs_root_harvest_sample
CREATE TABLE research_obs_root_harvest_sample (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	marketable_storage_root_count NUMERIC,
	marketable_storage_root_fresh_mass_kg NUMERIC,
	other_storage_root_count NUMERIC,
	other_storage_root_fresh_mass_kg NUMERIC,
	storage_root_count NUMERIC,
	storage_root_dry_mass_kg NUMERIC,
	storage_root_fresh_mass_kg NUMERIC,
	storage_root_yield_kg_ha NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (marketable_storage_root_count > '-Infinity'::numeric AND marketable_storage_root_count < 'Infinity'::numeric AND marketable_storage_root_count = trunc(marketable_storage_root_count) AND marketable_storage_root_count >= 0),
	CHECK (marketable_storage_root_fresh_mass_kg > '-Infinity'::numeric AND marketable_storage_root_fresh_mass_kg < 'Infinity'::numeric AND marketable_storage_root_fresh_mass_kg >= 0),
	CHECK (other_storage_root_count > '-Infinity'::numeric AND other_storage_root_count < 'Infinity'::numeric AND other_storage_root_count = trunc(other_storage_root_count) AND other_storage_root_count >= 0),
	CHECK (other_storage_root_fresh_mass_kg > '-Infinity'::numeric AND other_storage_root_fresh_mass_kg < 'Infinity'::numeric AND other_storage_root_fresh_mass_kg >= 0),
	CHECK (storage_root_count > '-Infinity'::numeric AND storage_root_count < 'Infinity'::numeric AND storage_root_count = trunc(storage_root_count) AND storage_root_count >= 0),
	CHECK (storage_root_dry_mass_kg > '-Infinity'::numeric AND storage_root_dry_mass_kg < 'Infinity'::numeric AND storage_root_dry_mass_kg >= 0),
	CHECK (storage_root_fresh_mass_kg > '-Infinity'::numeric AND storage_root_fresh_mass_kg < 'Infinity'::numeric AND storage_root_fresh_mass_kg >= 0),
	CHECK (storage_root_yield_kg_ha > '-Infinity'::numeric AND storage_root_yield_kg_ha < 'Infinity'::numeric AND storage_root_yield_kg_ha >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_root_harvest_sample IS '同次储藏根采收分级与总样鲜干重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_root_harvest_sample.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_root_harvest_sample.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_root_harvest_sample.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_root_harvest_sample.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_root_harvest_sample.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_root_harvest_sample.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_root_harvest_sample.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_root_harvest_sample.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_root_harvest_sample.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_root_harvest_sample.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_root_harvest_sample.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_root_harvest_sample.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_root_harvest_sample.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_root_harvest_sample.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_root_harvest_sample.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_root_harvest_sample.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_root_harvest_sample.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_root_harvest_sample.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_root_harvest_sample.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_root_harvest_sample.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_root_harvest_sample.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_root_harvest_sample.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_root_harvest_sample.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_root_harvest_sample.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_root_harvest_sample.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_root_harvest_sample.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_root_harvest_sample.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_root_harvest_sample.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_root_harvest_sample.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_root_harvest_sample.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_root_harvest_sample.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_root_harvest_sample.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_root_harvest_sample.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_root_harvest_sample.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_root_harvest_sample.marketable_storage_root_count IS '商品块根数 / count';
COMMENT ON COLUMN research_obs_root_harvest_sample.marketable_storage_root_fresh_mass_kg IS '商品块根鲜重 / kg';
COMMENT ON COLUMN research_obs_root_harvest_sample.other_storage_root_count IS '非商品块根数 / count';
COMMENT ON COLUMN research_obs_root_harvest_sample.other_storage_root_fresh_mass_kg IS '非商品块根鲜重 / kg';
COMMENT ON COLUMN research_obs_root_harvest_sample.storage_root_count IS '块根数 / count';
COMMENT ON COLUMN research_obs_root_harvest_sample.storage_root_dry_mass_kg IS '块根干重 / kg';
COMMENT ON COLUMN research_obs_root_harvest_sample.storage_root_fresh_mass_kg IS '块根鲜重 / kg';
COMMENT ON COLUMN research_obs_root_harvest_sample.storage_root_yield_kg_ha IS '块根鲜产量 / kg_ha';

-- research_obs_root_representative_sample
CREATE TABLE research_obs_root_representative_sample (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	dry_matter_fraction NUMERIC,
	root_sample_dry_mass_g NUMERIC,
	root_sample_dry_matter_fraction NUMERIC,
	root_sample_fresh_mass_g NUMERIC,
	storage_root_dry_matter_fraction NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (dry_matter_fraction > '-Infinity'::numeric AND dry_matter_fraction < 'Infinity'::numeric AND dry_matter_fraction >= 0 AND dry_matter_fraction <= 1),
	CHECK (root_sample_dry_mass_g > '-Infinity'::numeric AND root_sample_dry_mass_g < 'Infinity'::numeric AND root_sample_dry_mass_g >= 0),
	CHECK (root_sample_dry_matter_fraction > '-Infinity'::numeric AND root_sample_dry_matter_fraction < 'Infinity'::numeric AND root_sample_dry_matter_fraction >= 0 AND root_sample_dry_matter_fraction <= 1),
	CHECK (root_sample_fresh_mass_g > '-Infinity'::numeric AND root_sample_fresh_mass_g < 'Infinity'::numeric AND root_sample_fresh_mass_g > 0),
	CHECK (storage_root_dry_matter_fraction > '-Infinity'::numeric AND storage_root_dry_matter_fraction < 'Infinity'::numeric AND storage_root_dry_matter_fraction >= 0 AND storage_root_dry_matter_fraction <= 1),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_root_representative_sample IS '同一储藏根代表样鲜干重与干物质比例；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_root_representative_sample.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_root_representative_sample.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_root_representative_sample.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_root_representative_sample.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_root_representative_sample.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_root_representative_sample.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_root_representative_sample.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_root_representative_sample.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_root_representative_sample.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_root_representative_sample.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_root_representative_sample.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_root_representative_sample.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_root_representative_sample.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_root_representative_sample.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_root_representative_sample.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_root_representative_sample.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_root_representative_sample.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_root_representative_sample.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_root_representative_sample.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_root_representative_sample.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_root_representative_sample.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_root_representative_sample.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_root_representative_sample.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_root_representative_sample.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_root_representative_sample.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_root_representative_sample.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_root_representative_sample.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_root_representative_sample.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_root_representative_sample.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_root_representative_sample.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_root_representative_sample.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_root_representative_sample.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_root_representative_sample.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_root_representative_sample.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_root_representative_sample.dry_matter_fraction IS '块根干物质质量分数 / fraction';
COMMENT ON COLUMN research_obs_root_representative_sample.root_sample_dry_mass_g IS '块根样品烘干重 / g';
COMMENT ON COLUMN research_obs_root_representative_sample.root_sample_dry_matter_fraction IS '块根干物质质量分数 / fraction';
COMMENT ON COLUMN research_obs_root_representative_sample.root_sample_fresh_mass_g IS '块根样品鲜重 / g';
COMMENT ON COLUMN research_obs_root_representative_sample.storage_root_dry_matter_fraction IS '块根干物质质量分数 / fraction';

-- research_obs_root_soluble_solids
CREATE TABLE research_obs_root_soluble_solids (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	soluble_solids_brix NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (soluble_solids_brix > '-Infinity'::numeric AND soluble_solids_brix < 'Infinity'::numeric AND soluble_solids_brix >= 0 AND soluble_solids_brix <= 100),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_root_soluble_solids IS '储藏根根汁可溶性固形物检测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_root_soluble_solids.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_root_soluble_solids.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_root_soluble_solids.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_root_soluble_solids.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_root_soluble_solids.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_root_soluble_solids.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_root_soluble_solids.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_root_soluble_solids.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_root_soluble_solids.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_root_soluble_solids.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_root_soluble_solids.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_root_soluble_solids.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_root_soluble_solids.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_root_soluble_solids.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_root_soluble_solids.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_root_soluble_solids.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_root_soluble_solids.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_root_soluble_solids.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_root_soluble_solids.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_root_soluble_solids.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_root_soluble_solids.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_root_soluble_solids.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_root_soluble_solids.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_root_soluble_solids.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_root_soluble_solids.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_root_soluble_solids.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_root_soluble_solids.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_root_soluble_solids.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_root_soluble_solids.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_root_soluble_solids.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_root_soluble_solids.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_root_soluble_solids.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_root_soluble_solids.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_root_soluble_solids.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_root_soluble_solids.soluble_solids_brix IS '可溶性固形物含量 / brix';

-- research_obs_root_zone_temperature
CREATE TABLE research_obs_root_zone_temperature (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	root_zone_temperature_10cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (root_zone_temperature_10cm > '-Infinity'::numeric AND root_zone_temperature_10cm < 'Infinity'::numeric AND root_zone_temperature_10cm >= -40 AND root_zone_temperature_10cm <= 90),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_root_zone_temperature IS '根区温度测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_root_zone_temperature.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_root_zone_temperature.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_root_zone_temperature.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_root_zone_temperature.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_root_zone_temperature.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_root_zone_temperature.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_root_zone_temperature.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_root_zone_temperature.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_root_zone_temperature.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_root_zone_temperature.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_root_zone_temperature.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_root_zone_temperature.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_root_zone_temperature.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_root_zone_temperature.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_root_zone_temperature.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_root_zone_temperature.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_root_zone_temperature.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_root_zone_temperature.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_root_zone_temperature.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_root_zone_temperature.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_root_zone_temperature.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_root_zone_temperature.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_root_zone_temperature.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_root_zone_temperature.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_root_zone_temperature.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_root_zone_temperature.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_root_zone_temperature.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_root_zone_temperature.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_root_zone_temperature.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_root_zone_temperature.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_root_zone_temperature.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_root_zone_temperature.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_root_zone_temperature.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_root_zone_temperature.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_root_zone_temperature.root_zone_temperature_10cm IS '根区温度（10 cm） / celsius';

-- research_obs_satellite
CREATE TABLE research_obs_satellite (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	sentinel2_evi2_neighborhood NUMERIC,
	sentinel2_gndvi_neighborhood NUMERIC,
	sentinel2_ndmi_neighborhood NUMERIC,
	sentinel2_ndre_neighborhood NUMERIC,
	sentinel2_ndvi_neighborhood NUMERIC,
	sentinel2_savi_neighborhood NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (sentinel2_evi2_neighborhood > '-Infinity'::numeric AND sentinel2_evi2_neighborhood < 'Infinity'::numeric AND sentinel2_evi2_neighborhood >= -2.5 AND sentinel2_evi2_neighborhood <= 2.5),
	CHECK (sentinel2_gndvi_neighborhood > '-Infinity'::numeric AND sentinel2_gndvi_neighborhood < 'Infinity'::numeric AND sentinel2_gndvi_neighborhood >= -1 AND sentinel2_gndvi_neighborhood <= 1),
	CHECK (sentinel2_ndmi_neighborhood > '-Infinity'::numeric AND sentinel2_ndmi_neighborhood < 'Infinity'::numeric AND sentinel2_ndmi_neighborhood >= -1 AND sentinel2_ndmi_neighborhood <= 1),
	CHECK (sentinel2_ndre_neighborhood > '-Infinity'::numeric AND sentinel2_ndre_neighborhood < 'Infinity'::numeric AND sentinel2_ndre_neighborhood >= -1 AND sentinel2_ndre_neighborhood <= 1),
	CHECK (sentinel2_ndvi_neighborhood > '-Infinity'::numeric AND sentinel2_ndvi_neighborhood < 'Infinity'::numeric AND sentinel2_ndvi_neighborhood >= -1 AND sentinel2_ndvi_neighborhood <= 1),
	CHECK (sentinel2_savi_neighborhood > '-Infinity'::numeric AND sentinel2_savi_neighborhood < 'Infinity'::numeric AND sentinel2_savi_neighborhood >= -1.5 AND sentinel2_savi_neighborhood <= 1.5),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_satellite IS '卫星自动资料；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_satellite.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_satellite.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_satellite.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_satellite.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_satellite.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_satellite.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_satellite.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_satellite.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_satellite.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_satellite.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_satellite.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_satellite.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_satellite.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_satellite.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_satellite.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_satellite.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_satellite.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_satellite.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_satellite.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_satellite.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_satellite.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_satellite.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_satellite.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_satellite.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_satellite.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_satellite.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_satellite.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_satellite.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_satellite.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_satellite.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_satellite.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_satellite.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_satellite.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_satellite.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_satellite.sentinel2_evi2_neighborhood IS '双波段增强植被指数（EVI2） / dimensionless';
COMMENT ON COLUMN research_obs_satellite.sentinel2_gndvi_neighborhood IS '绿光归一化植被指数（GNDVI） / dimensionless';
COMMENT ON COLUMN research_obs_satellite.sentinel2_ndmi_neighborhood IS '归一化水分指数（NDMI） / dimensionless';
COMMENT ON COLUMN research_obs_satellite.sentinel2_ndre_neighborhood IS '红边归一化植被指数（NDRE） / dimensionless';
COMMENT ON COLUMN research_obs_satellite.sentinel2_ndvi_neighborhood IS '归一化植被指数（NDVI） / dimensionless';
COMMENT ON COLUMN research_obs_satellite.sentinel2_savi_neighborhood IS '土壤调节植被指数（SAVI） / dimensionless';

-- research_obs_selected_fruit_dimensions
CREATE TABLE research_obs_selected_fruit_dimensions (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	fruit_length_cm NUMERIC,
	pod_length_cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (fruit_length_cm > '-Infinity'::numeric AND fruit_length_cm < 'Infinity'::numeric AND fruit_length_cm >= 0),
	CHECK (pod_length_cm > '-Infinity'::numeric AND pod_length_cm < 'Infinity'::numeric AND pod_length_cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_selected_fruit_dimensions IS '单株指定荚果尺寸测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.fruit_length_cm IS '果实纵径 / cm';
COMMENT ON COLUMN research_obs_selected_fruit_dimensions.pod_length_cm IS '荚长 / cm';

-- research_obs_soil
CREATE TABLE research_obs_soil (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	soil_bdod NUMERIC,
	soil_cec NUMERIC,
	soil_cfvo NUMERIC,
	soil_clay NUMERIC,
	soil_phh2o NUMERIC,
	soil_sand NUMERIC,
	soil_silt NUMERIC,
	soil_soc NUMERIC,
	soil_wv0010 NUMERIC,
	soil_wv0033 NUMERIC,
	soil_wv1500 NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (soil_bdod > '-Infinity'::numeric AND soil_bdod < 'Infinity'::numeric),
	CHECK (soil_cec > '-Infinity'::numeric AND soil_cec < 'Infinity'::numeric),
	CHECK (soil_cfvo > '-Infinity'::numeric AND soil_cfvo < 'Infinity'::numeric),
	CHECK (soil_clay > '-Infinity'::numeric AND soil_clay < 'Infinity'::numeric),
	CHECK (soil_phh2o > '-Infinity'::numeric AND soil_phh2o < 'Infinity'::numeric),
	CHECK (soil_sand > '-Infinity'::numeric AND soil_sand < 'Infinity'::numeric),
	CHECK (soil_silt > '-Infinity'::numeric AND soil_silt < 'Infinity'::numeric),
	CHECK (soil_soc > '-Infinity'::numeric AND soil_soc < 'Infinity'::numeric),
	CHECK (soil_wv0010 > '-Infinity'::numeric AND soil_wv0010 < 'Infinity'::numeric),
	CHECK (soil_wv0033 > '-Infinity'::numeric AND soil_wv0033 < 'Infinity'::numeric),
	CHECK (soil_wv1500 > '-Infinity'::numeric AND soil_wv1500 < 'Infinity'::numeric),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_soil IS '土壤自动资料；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_soil.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_soil.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_soil.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_soil.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_soil.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_soil.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_soil.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_soil.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_soil.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_soil.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_soil.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_soil.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_soil.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_soil.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_soil.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_soil.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_soil.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_soil.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_soil.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_soil.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_soil.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_soil.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_soil.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_soil.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_soil.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_soil.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_soil.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_soil.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_soil.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_soil.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_soil.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_soil.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_soil.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_soil.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_soil.soil_bdod IS '土壤容重 / kg_dm3';
COMMENT ON COLUMN research_obs_soil.soil_cec IS '土壤阳离子交换量 / cmol_kg';
COMMENT ON COLUMN research_obs_soil.soil_cfvo IS '土壤粗碎片体积分数 / percent';
COMMENT ON COLUMN research_obs_soil.soil_clay IS '土壤黏粒含量 / percent';
COMMENT ON COLUMN research_obs_soil.soil_phh2o IS '土壤pH（水提） / dimensionless';
COMMENT ON COLUMN research_obs_soil.soil_sand IS '土壤砂粒含量 / percent';
COMMENT ON COLUMN research_obs_soil.soil_silt IS '土壤粉粒含量 / percent';
COMMENT ON COLUMN research_obs_soil.soil_soc IS '土壤有机碳 / g_kg';
COMMENT ON COLUMN research_obs_soil.soil_wv0010 IS '土壤10kPa持水量 / fraction';
COMMENT ON COLUMN research_obs_soil.soil_wv0033 IS '土壤33kPa持水量 / fraction';
COMMENT ON COLUMN research_obs_soil.soil_wv1500 IS '土壤1500kPa持水量 / fraction';

-- research_obs_soil_exchangeable_k
CREATE TABLE research_obs_soil_exchangeable_k (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	soil_exchangeable_k_0_20cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (soil_exchangeable_k_0_20cm > '-Infinity'::numeric AND soil_exchangeable_k_0_20cm < 'Infinity'::numeric AND soil_exchangeable_k_0_20cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_soil_exchangeable_k IS '土样交换性钾检测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_soil_exchangeable_k.soil_exchangeable_k_0_20cm IS '0–20 cm 土样交换性钾 / mg_kg';

-- research_obs_soil_nitrate
CREATE TABLE research_obs_soil_nitrate (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	soil_nitrate_n_0_20cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (soil_nitrate_n_0_20cm > '-Infinity'::numeric AND soil_nitrate_n_0_20cm < 'Infinity'::numeric AND soil_nitrate_n_0_20cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_soil_nitrate IS '土样硝态氮检测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_soil_nitrate.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_soil_nitrate.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_soil_nitrate.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_soil_nitrate.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_soil_nitrate.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_soil_nitrate.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_soil_nitrate.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_soil_nitrate.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_soil_nitrate.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_soil_nitrate.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_soil_nitrate.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_soil_nitrate.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_soil_nitrate.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_soil_nitrate.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_soil_nitrate.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_soil_nitrate.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_soil_nitrate.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_soil_nitrate.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_soil_nitrate.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_soil_nitrate.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_soil_nitrate.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_soil_nitrate.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_soil_nitrate.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_soil_nitrate.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_soil_nitrate.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_soil_nitrate.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_soil_nitrate.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_soil_nitrate.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_soil_nitrate.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_soil_nitrate.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_soil_nitrate.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_soil_nitrate.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_soil_nitrate.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_soil_nitrate.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_soil_nitrate.soil_nitrate_n_0_20cm IS '0–20 cm 土样硝态氮 / mg_kg';

-- research_obs_soil_olsen_p
CREATE TABLE research_obs_soil_olsen_p (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	soil_olsen_p_0_20cm NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (soil_olsen_p_0_20cm > '-Infinity'::numeric AND soil_olsen_p_0_20cm < 'Infinity'::numeric AND soil_olsen_p_0_20cm >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_soil_olsen_p IS '土样Olsen有效磷检测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_soil_olsen_p.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_soil_olsen_p.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_soil_olsen_p.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_soil_olsen_p.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_soil_olsen_p.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_soil_olsen_p.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_soil_olsen_p.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_soil_olsen_p.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_soil_olsen_p.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_soil_olsen_p.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_soil_olsen_p.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_soil_olsen_p.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_soil_olsen_p.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_soil_olsen_p.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_soil_olsen_p.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_soil_olsen_p.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_soil_olsen_p.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_soil_olsen_p.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_soil_olsen_p.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_soil_olsen_p.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_soil_olsen_p.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_soil_olsen_p.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_soil_olsen_p.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_soil_olsen_p.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_soil_olsen_p.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_soil_olsen_p.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_soil_olsen_p.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_soil_olsen_p.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_soil_olsen_p.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_soil_olsen_p.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_soil_olsen_p.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_soil_olsen_p.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_soil_olsen_p.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_soil_olsen_p.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_soil_olsen_p.soil_olsen_p_0_20cm IS '0–20 cm 土样 Olsen 有效磷 / mg_kg';

-- research_obs_spike_grain_count
CREATE TABLE research_obs_spike_grain_count (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	grains_per_panicle NUMERIC,
	grains_per_spike NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (grains_per_panicle > '-Infinity'::numeric AND grains_per_panicle < 'Infinity'::numeric AND grains_per_panicle = trunc(grains_per_panicle) AND grains_per_panicle >= 0),
	CHECK (grains_per_spike > '-Infinity'::numeric AND grains_per_spike < 'Infinity'::numeric AND grains_per_spike = trunc(grains_per_spike) AND grains_per_spike >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_spike_grain_count IS '单株指定穗粒数测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_spike_grain_count.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_spike_grain_count.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_spike_grain_count.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_spike_grain_count.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_spike_grain_count.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_spike_grain_count.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_spike_grain_count.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_spike_grain_count.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_spike_grain_count.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_spike_grain_count.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_spike_grain_count.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_spike_grain_count.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_spike_grain_count.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_spike_grain_count.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_spike_grain_count.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_spike_grain_count.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_spike_grain_count.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_spike_grain_count.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_spike_grain_count.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_spike_grain_count.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_spike_grain_count.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_spike_grain_count.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_spike_grain_count.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_spike_grain_count.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_spike_grain_count.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_spike_grain_count.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_spike_grain_count.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_spike_grain_count.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_spike_grain_count.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_spike_grain_count.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_spike_grain_count.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_spike_grain_count.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_spike_grain_count.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_spike_grain_count.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_spike_grain_count.grains_per_panicle IS '每穗粒数 / count';
COMMENT ON COLUMN research_obs_spike_grain_count.grains_per_spike IS '每穗粒数 / count';

-- research_obs_substrate_water
CREATE TABLE research_obs_substrate_water (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	substrate_water_content_observed NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (substrate_water_content_observed > '-Infinity'::numeric AND substrate_water_content_observed < 'Infinity'::numeric AND substrate_water_content_observed >= 0 AND substrate_water_content_observed <= 1),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_substrate_water IS '基质含水率测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_substrate_water.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_substrate_water.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_substrate_water.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_substrate_water.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_substrate_water.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_substrate_water.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_substrate_water.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_substrate_water.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_substrate_water.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_substrate_water.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_substrate_water.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_substrate_water.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_substrate_water.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_substrate_water.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_substrate_water.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_substrate_water.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_substrate_water.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_substrate_water.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_substrate_water.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_substrate_water.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_substrate_water.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_substrate_water.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_substrate_water.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_substrate_water.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_substrate_water.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_substrate_water.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_substrate_water.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_substrate_water.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_substrate_water.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_substrate_water.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_substrate_water.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_substrate_water.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_substrate_water.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_substrate_water.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_substrate_water.substrate_water_content_observed IS '基质体积含水率 / fraction';

-- research_obs_tobacco_curing
CREATE TABLE research_obs_tobacco_curing (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	cured_leaf_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (cured_leaf_mass_kg > '-Infinity'::numeric AND cured_leaf_mass_kg < 'Infinity'::numeric AND cured_leaf_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_tobacco_curing IS '烟叶烤调后称重；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_tobacco_curing.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_tobacco_curing.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_tobacco_curing.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_tobacco_curing.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_tobacco_curing.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_tobacco_curing.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_tobacco_curing.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_tobacco_curing.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_tobacco_curing.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_tobacco_curing.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_tobacco_curing.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_tobacco_curing.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_tobacco_curing.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_tobacco_curing.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_tobacco_curing.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_tobacco_curing.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_tobacco_curing.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_tobacco_curing.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_tobacco_curing.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_tobacco_curing.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_tobacco_curing.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_tobacco_curing.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_tobacco_curing.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_tobacco_curing.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_tobacco_curing.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_tobacco_curing.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_tobacco_curing.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_tobacco_curing.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_tobacco_curing.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_tobacco_curing.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_tobacco_curing.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_tobacco_curing.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_tobacco_curing.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_tobacco_curing.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_tobacco_curing.cured_leaf_mass_kg IS '烤后叶重 / kg';

-- research_obs_tuber_sample_chain
CREATE TABLE research_obs_tuber_sample_chain (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	tuber_count NUMERIC,
	tuber_dm_kg_ha_quadrat NUMERIC,
	tuber_fresh_mass_kg NUMERIC,
	tuber_sample_dry_mass_g NUMERIC,
	tuber_sample_fresh_mass_g NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (tuber_count > '-Infinity'::numeric AND tuber_count < 'Infinity'::numeric AND tuber_count = trunc(tuber_count) AND tuber_count >= 0),
	CHECK (tuber_dm_kg_ha_quadrat > '-Infinity'::numeric AND tuber_dm_kg_ha_quadrat < 'Infinity'::numeric AND tuber_dm_kg_ha_quadrat >= 0),
	CHECK (tuber_fresh_mass_kg > '-Infinity'::numeric AND tuber_fresh_mass_kg < 'Infinity'::numeric AND tuber_fresh_mass_kg >= 0),
	CHECK (tuber_sample_dry_mass_g > '-Infinity'::numeric AND tuber_sample_dry_mass_g < 'Infinity'::numeric AND tuber_sample_dry_mass_g >= 0),
	CHECK (tuber_sample_fresh_mass_g > '-Infinity'::numeric AND tuber_sample_fresh_mass_g < 'Infinity'::numeric AND tuber_sample_fresh_mass_g > 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_tuber_sample_chain IS '同次块茎采收与代表样干物质结果；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_tuber_sample_chain.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_tuber_sample_chain.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_tuber_sample_chain.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_tuber_sample_chain.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_tuber_sample_chain.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_tuber_sample_chain.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_tuber_sample_chain.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_tuber_sample_chain.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_tuber_sample_chain.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_tuber_sample_chain.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_tuber_sample_chain.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_tuber_sample_chain.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_tuber_sample_chain.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_tuber_sample_chain.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_tuber_sample_chain.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_tuber_sample_chain.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_tuber_sample_chain.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_tuber_sample_chain.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_tuber_sample_chain.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_tuber_sample_chain.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_tuber_sample_chain.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_tuber_sample_chain.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_tuber_sample_chain.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_tuber_sample_chain.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_tuber_sample_chain.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_tuber_sample_chain.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_tuber_sample_chain.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_tuber_sample_chain.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_tuber_sample_chain.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_tuber_sample_chain.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_tuber_sample_chain.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_tuber_sample_chain.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_tuber_sample_chain.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_tuber_sample_chain.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_tuber_sample_chain.tuber_count IS '块茎数 / count';
COMMENT ON COLUMN research_obs_tuber_sample_chain.tuber_dm_kg_ha_quadrat IS '块茎干物质 / kg_ha';
COMMENT ON COLUMN research_obs_tuber_sample_chain.tuber_fresh_mass_kg IS '块茎鲜重 / kg';
COMMENT ON COLUMN research_obs_tuber_sample_chain.tuber_sample_dry_mass_g IS '块茎样品烘干重 / g';
COMMENT ON COLUMN research_obs_tuber_sample_chain.tuber_sample_fresh_mass_g IS '块茎样品鲜重 / g';

-- research_obs_tuber_total_dry_mass
CREATE TABLE research_obs_tuber_total_dry_mass (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	tuber_dry_mass_kg NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (tuber_dry_mass_kg > '-Infinity'::numeric AND tuber_dry_mass_kg < 'Infinity'::numeric AND tuber_dry_mass_kg >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_tuber_total_dry_mass IS '样方茎块茎总干重测定；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_tuber_total_dry_mass.tuber_dry_mass_kg IS '块茎干重 / kg';

-- research_obs_vine_node_position
CREATE TABLE research_obs_vine_node_position (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	node_position NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (node_position > '-Infinity'::numeric AND node_position < 'Infinity'::numeric AND node_position = trunc(node_position) AND node_position >= 0),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_vine_node_position IS '单株主蔓节位观测；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_vine_node_position.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_vine_node_position.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_vine_node_position.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_vine_node_position.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_vine_node_position.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_vine_node_position.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_vine_node_position.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_vine_node_position.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_vine_node_position.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_vine_node_position.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_vine_node_position.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_vine_node_position.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_vine_node_position.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_vine_node_position.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_vine_node_position.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_vine_node_position.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_vine_node_position.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_vine_node_position.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_vine_node_position.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_vine_node_position.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_vine_node_position.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_vine_node_position.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_vine_node_position.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_vine_node_position.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_vine_node_position.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_vine_node_position.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_vine_node_position.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_vine_node_position.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_vine_node_position.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_vine_node_position.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_vine_node_position.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_vine_node_position.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_vine_node_position.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_vine_node_position.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_vine_node_position.node_position IS '节位序号 / count';

-- research_obs_weather
CREATE TABLE research_obs_weather (
	archive_id UUID NOT NULL,
	study_id UUID NOT NULL,
	provider_name TEXT NOT NULL,
	company_id BIGINT NOT NULL,
	entity_id BIGINT NOT NULL,
	entity_info_id BIGINT NOT NULL,
	site_id BIGINT NOT NULL,
	crop_variety_no TEXT NOT NULL,
	evidence_kind TEXT NOT NULL,
	source_kind VARCHAR(16) NOT NULL,
	profile_code TEXT NOT NULL,
	archive_contract_sha256 VARCHAR(64) NOT NULL,
	item_code TEXT NOT NULL,
	item_version TEXT NOT NULL,
	form_code TEXT NOT NULL,
	form_version TEXT NOT NULL,
	task_id UUID,
	submission_id UUID,
	acquisition_id UUID,
	snapshot_id UUID,
	record_index INTEGER NOT NULL,
	record_ref TEXT NOT NULL,
	field_ref TEXT NOT NULL,
	season_ref TEXT NOT NULL,
	crop_code TEXT NOT NULL,
	point_ref TEXT,
	sample_ref TEXT,
	unit_kind VARCHAR(16) NOT NULL,
	collector_ref TEXT,
	planned_date DATE,
	observed_on DATE,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	record_context JSONB NOT NULL,
	reference_windows JSONB NOT NULL,
	daylight_duration_daily NUMERIC,
	precipitation_daily NUMERIC,
	reference_et0_daily NUMERIC,
	relative_humidity_mean_daily NUMERIC,
	soil_moisture_7_28cm_daily NUMERIC,
	soil_temperature_0_7cm_daily NUMERIC,
	solar_radiation_daily NUMERIC,
	temperature_maximum_daily NUMERIC,
	temperature_mean_daily NUMERIC,
	temperature_minimum_daily NUMERIC,
	vapour_pressure_daily NUMERIC,
	vpd_maximum_daily NUMERIC,
	wind_speed_2m_daily NUMERIC,
	PRIMARY KEY (archive_id),
	CHECK (daylight_duration_daily > '-Infinity'::numeric AND daylight_duration_daily < 'Infinity'::numeric AND daylight_duration_daily >= 0 AND daylight_duration_daily <= 24),
	CHECK (precipitation_daily > '-Infinity'::numeric AND precipitation_daily < 'Infinity'::numeric),
	CHECK (reference_et0_daily > '-Infinity'::numeric AND reference_et0_daily < 'Infinity'::numeric AND reference_et0_daily >= 0),
	CHECK (relative_humidity_mean_daily > '-Infinity'::numeric AND relative_humidity_mean_daily < 'Infinity'::numeric AND relative_humidity_mean_daily >= 0 AND relative_humidity_mean_daily <= 100),
	CHECK (soil_moisture_7_28cm_daily > '-Infinity'::numeric AND soil_moisture_7_28cm_daily < 'Infinity'::numeric AND soil_moisture_7_28cm_daily >= 0 AND soil_moisture_7_28cm_daily <= 1),
	CHECK (soil_temperature_0_7cm_daily > '-Infinity'::numeric AND soil_temperature_0_7cm_daily < 'Infinity'::numeric AND soil_temperature_0_7cm_daily >= -95 AND soil_temperature_0_7cm_daily <= 65),
	CHECK (solar_radiation_daily > '-Infinity'::numeric AND solar_radiation_daily < 'Infinity'::numeric),
	CHECK (temperature_maximum_daily > '-Infinity'::numeric AND temperature_maximum_daily < 'Infinity'::numeric),
	CHECK (temperature_mean_daily > '-Infinity'::numeric AND temperature_mean_daily < 'Infinity'::numeric),
	CHECK (temperature_minimum_daily > '-Infinity'::numeric AND temperature_minimum_daily < 'Infinity'::numeric),
	CHECK (vapour_pressure_daily > '-Infinity'::numeric AND vapour_pressure_daily < 'Infinity'::numeric),
	CHECK (vpd_maximum_daily > '-Infinity'::numeric AND vpd_maximum_daily < 'Infinity'::numeric AND vpd_maximum_daily >= 0),
	CHECK (wind_speed_2m_daily > '-Infinity'::numeric AND wind_speed_2m_daily < 'Infinity'::numeric),
	CHECK (company_id > 0 AND entity_id >= 0 AND entity_info_id >= 0 AND site_id >= 0),
	CHECK (record_index >= 0 AND btrim(provider_name) <> '' AND btrim(crop_variety_no) <> ''),
	CHECK (source_kind IN ('manual','third_party') AND unit_kind IN ('point','plant','quadrat','field_season')),
	CHECK ((unit_kind = 'field_season') = (point_ref IS NULL)),
	CHECK ((unit_kind IN ('plant','quadrat')) = (sample_ref IS NOT NULL)),
	CHECK ((source_kind='manual' AND task_id IS NOT NULL AND submission_id IS NOT NULL AND snapshot_id IS NULL AND acquisition_id IS NULL AND observed_on IS NOT NULL AND planned_date IS NOT NULL) OR (source_kind='third_party' AND task_id IS NULL AND submission_id IS NULL AND snapshot_id IS NOT NULL AND acquisition_id IS NOT NULL)),
	UNIQUE (submission_id, record_index),
	UNIQUE (snapshot_id, record_index),
	FOREIGN KEY(study_id) REFERENCES research_studies (study_id),
	FOREIGN KEY(task_id) REFERENCES research_collection_tasks (task_id),
	FOREIGN KEY(submission_id) REFERENCES research_collection_submissions (submission_id),
	FOREIGN KEY(acquisition_id) REFERENCES input_acquisitions (acquisition_id),
	FOREIGN KEY(snapshot_id) REFERENCES input_source_snapshots (snapshot_id)
);
COMMENT ON TABLE research_obs_weather IS '气象自动资料；不可变已验收观测的结构化归档。';
COMMENT ON COLUMN research_obs_weather.archive_id IS '不可变结构化归档身份';
COMMENT ON COLUMN research_obs_weather.study_id IS '准确研究实例';
COMMENT ON COLUMN research_obs_weather.provider_name IS '企业来源，不能省略后仅按company_id配对';
COMMENT ON COLUMN research_obs_weather.company_id IS '原始企业编号';
COMMENT ON COLUMN research_obs_weather.entity_id IS '原始业务entity编号，不推测主档语义';
COMMENT ON COLUMN research_obs_weather.entity_info_id IS '原始业务entity_info编号';
COMMENT ON COLUMN research_obs_weather.site_id IS '原始业务site编号，不等同point_ref';
COMMENT ON COLUMN research_obs_weather.crop_variety_no IS '准确MLGrowth品种编号';
COMMENT ON COLUMN research_obs_weather.evidence_kind IS '真实或工程模拟等来源性质，保留原标签';
COMMENT ON COLUMN research_obs_weather.source_kind IS '人工或第三方准确来源类别';
COMMENT ON COLUMN research_obs_weather.profile_code IS '已登记活动身份';
COMMENT ON COLUMN research_obs_weather.archive_contract_sha256 IS '准确版本归档合同摘要，防止同名活动重新解释已存值';
COMMENT ON COLUMN research_obs_weather.item_code IS '准确采集项目录代码';
COMMENT ON COLUMN research_obs_weather.item_version IS '准确采集项版本';
COMMENT ON COLUMN research_obs_weather.form_code IS '原科学表单代码';
COMMENT ON COLUMN research_obs_weather.form_version IS '准确科学表单版本';
COMMENT ON COLUMN research_obs_weather.task_id IS '人工冻结任务';
COMMENT ON COLUMN research_obs_weather.submission_id IS '原人工成功回执';
COMMENT ON COLUMN research_obs_weather.acquisition_id IS '第三方准确取数身份';
COMMENT ON COLUMN research_obs_weather.snapshot_id IS '第三方不可变来源快照';
COMMENT ON COLUMN research_obs_weather.record_index IS '原回执或快照内准确行序号';
COMMENT ON COLUMN research_obs_weather.record_ref IS '原记录引用，不能用来替代业务五列';
COMMENT ON COLUMN research_obs_weather.field_ref IS '准确地块引用';
COMMENT ON COLUMN research_obs_weather.season_ref IS '准确种植季引用';
COMMENT ON COLUMN research_obs_weather.crop_code IS '实际作物代码';
COMMENT ON COLUMN research_obs_weather.point_ref IS '授权采样单元引用，整地块为NULL';
COMMENT ON COLUMN research_obs_weather.sample_ref IS '真实独立样株或样方引用';
COMMENT ON COLUMN research_obs_weather.unit_kind IS '准确科学尺度';
COMMENT ON COLUMN research_obs_weather.collector_ref IS '最终提交责任人，自动来源不伪造人员';
COMMENT ON COLUMN research_obs_weather.planned_date IS '人工任务计划日期';
COMMENT ON COLUMN research_obs_weather.observed_on IS '真实采样日期，不等同结果录入日期';
COMMENT ON COLUMN research_obs_weather.recorded_at IS '平台记录接收时间';
COMMENT ON COLUMN research_obs_weather.record_context IS '原记录上下文，用于回读一致性而非唯一数值存储';
COMMENT ON COLUMN research_obs_weather.reference_windows IS '第三方资料准确有效时间窗；静态资料不伪造每日独立观测';
COMMENT ON COLUMN research_obs_weather.daylight_duration_daily IS '天文日长 / hour';
COMMENT ON COLUMN research_obs_weather.precipitation_daily IS '日降水量 / mm';
COMMENT ON COLUMN research_obs_weather.reference_et0_daily IS '日参考蒸散量（ET₀） / mm';
COMMENT ON COLUMN research_obs_weather.relative_humidity_mean_daily IS '日均空气相对湿度 / percent';
COMMENT ON COLUMN research_obs_weather.soil_moisture_7_28cm_daily IS '7–28 cm 日均土壤体积含水率 / fraction';
COMMENT ON COLUMN research_obs_weather.soil_temperature_0_7cm_daily IS '0–7 cm 表土日均温 / celsius';
COMMENT ON COLUMN research_obs_weather.solar_radiation_daily IS '日太阳辐射 / kj_m2';
COMMENT ON COLUMN research_obs_weather.temperature_maximum_daily IS '日最高气温 / celsius';
COMMENT ON COLUMN research_obs_weather.temperature_mean_daily IS '日平均气温 / celsius';
COMMENT ON COLUMN research_obs_weather.temperature_minimum_daily IS '日最低气温 / celsius';
COMMENT ON COLUMN research_obs_weather.vapour_pressure_daily IS '日露点换算水汽压 / kpa';
COMMENT ON COLUMN research_obs_weather.vpd_maximum_daily IS '日最大水汽压亏缺（VPD） / kpa';
COMMENT ON COLUMN research_obs_weather.wind_speed_2m_daily IS '2米日风速 / m_s';
