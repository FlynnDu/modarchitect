-- 先执行上级 mysql-schema.sql；已有39表加以下复合唯一键，再创建本7表。
ALTER TABLE mc_collection_task ADD UNIQUE uq_task_study(provider_name,company_id,study_id,task_id);
ALTER TABLE mc_source_acquisition ADD UNIQUE uq_source_study(provider_name,company_id,study_id,acquisition_id);
-- MySQL 8.4 / InnoDB / utf8mb4，业务端新建独立 schema 后执行。
-- 不修改模型中心 PostgreSQL；无 DROP/DELETE；动态质量以平台冻结合同为准。
SET NAMES utf8mb4;

CREATE TABLE `mc_dataset_snapshot` (
  `provider_name` VARCHAR(128) NOT NULL COMMENT '企业来源，业务后端认证范围',
  `company_id` BIGINT NOT NULL COMMENT '企业 ID，正整数',
  `study_id` CHAR(36) NOT NULL COMMENT '平台研究实例 UUID',
  `dataset_id` CHAR(36) NOT NULL COMMENT '平台数据集 UUID',
  `dataset_json` JSON NOT NULL COMMENT '完整数据集和输入来源证据',
  PRIMARY KEY(provider_name,company_id,dataset_id),
  UNIQUE(provider_name,company_id,study_id,dataset_id),
  FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='不可变训练数据集镜像';

CREATE TABLE `mc_training_run` (
  `provider_name` VARCHAR(128) NOT NULL COMMENT '企业来源，业务后端认证范围',
  `company_id` BIGINT NOT NULL COMMENT '企业 ID，正整数',
  `study_id` CHAR(36) NOT NULL COMMENT '平台研究实例 UUID',
  `run_id` CHAR(36) NOT NULL COMMENT '平台运行 UUID',
  `dataset_id` CHAR(36) NOT NULL COMMENT '本轮封存数据集',
  `status` VARCHAR(24) NOT NULL COMMENT '原运行状态；不根据页面进度推断',
  `run_json` JSON NOT NULL COMMENT '原运行详情、海豚实例、结果和诊断证据；去除内部密钥',
  PRIMARY KEY(provider_name,company_id,run_id),
  UNIQUE(provider_name,company_id,study_id,run_id),
  UNIQUE(provider_name,company_id,study_id,run_id,dataset_id),
  FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id),
  CHECK(status IN ('queued','dispatching','submitted','running','succeeded','failed','uncertain','cancelled'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='实际训练运行状态和结果';

CREATE TABLE `mc_trained_model` (
  `provider_name` VARCHAR(128) NOT NULL COMMENT '企业来源，业务后端认证范围',
  `company_id` BIGINT NOT NULL COMMENT '企业 ID，正整数',
  `study_id` CHAR(36) NOT NULL COMMENT '平台研究实例 UUID',
  `model_id` CHAR(36) NOT NULL COMMENT '平台模型 UUID',
  `run_id` CHAR(36) NOT NULL COMMENT '成功运行 UUID',
  `model_json` JSON NOT NULL COMMENT '模型接口完整响应；业务端不自行反序列化执行',
  PRIMARY KEY(provider_name,company_id,model_id),
  UNIQUE(provider_name,company_id,study_id,model_id,run_id),
  FOREIGN KEY(provider_name,company_id,study_id,run_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='可复用模型身份镜像';

CREATE TABLE `mc_collection_application` (
  `provider_name` VARCHAR(128) NOT NULL COMMENT '企业来源，业务后端认证范围',
  `company_id` BIGINT NOT NULL COMMENT '企业 ID，正整数',
  `study_id` CHAR(36) NOT NULL COMMENT '平台研究实例 UUID',
  `application_json` JSON NOT NULL COMMENT '完整应用响应，settings_json 不允许业务端改写',
  `dataset_id` CHAR(36) NULL COMMENT '首轮数据集；未就绪为空',
  `run_id` CHAR(36) NULL COMMENT '首轮实际运行',
  `model_id` CHAR(36) NULL COMMENT '成功保存的模型',
  PRIMARY KEY(provider_name,company_id,study_id),
  FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id),
  FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id),
  FOREIGN KEY(provider_name,company_id,study_id,run_id,dataset_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id,dataset_id),
  FOREIGN KEY(provider_name,company_id,study_id,model_id,run_id) REFERENCES mc_trained_model(provider_name,company_id,study_id,model_id,run_id),
  CHECK(run_id IS NULL OR dataset_id IS NOT NULL),
  CHECK(model_id IS NULL OR run_id IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='冻结应用设置与首轮训练关联';

CREATE TABLE `mc_daily_training` (
  `provider_name` VARCHAR(128) NOT NULL COMMENT '企业来源，业务后端认证范围',
  `company_id` BIGINT NOT NULL COMMENT '企业 ID，正整数',
  `study_id` CHAR(36) NOT NULL COMMENT '平台研究实例 UUID',
  `scheduled_date` DATE NOT NULL COMMENT '北京时间逻辑检查日期；与研究共同唯一',
  `training_json` JSON NOT NULL COMMENT '真实检查状态、数据截止日、等待原因和样本证据',
  `dataset_id` CHAR(36) NULL COMMENT '数据就绪后封存的快照',
  `run_id` CHAR(36) NULL COMMENT '同日只绑定一个训练运行',
  `model_id` CHAR(36) NULL COMMENT '成功训练后保存的模型',
  PRIMARY KEY(provider_name,company_id,study_id,scheduled_date),
  FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id),
  FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id),
  FOREIGN KEY(provider_name,company_id,study_id,run_id,dataset_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id,dataset_id),
  FOREIGN KEY(provider_name,company_id,study_id,model_id,run_id) REFERENCES mc_trained_model(provider_name,company_id,study_id,model_id,run_id),
  CHECK(run_id IS NULL OR dataset_id IS NOT NULL),
  CHECK(model_id IS NULL OR run_id IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='每日训练检查、快照及准确运行关联';

CREATE TABLE `mc_collection_calendar` (
  `provider_name` VARCHAR(128) NOT NULL COMMENT '企业来源，业务后端认证范围',
  `company_id` BIGINT NOT NULL COMMENT '企业 ID，正整数',
  `study_id` CHAR(36) NOT NULL COMMENT '平台研究实例 UUID',
  `event_id` CHAR(36) NOT NULL COMMENT '平台日历 UUID，业务日历主键',
  `kind` VARCHAR(16) NOT NULL COMMENT 'manual/automatic',
  `business_date` DATE NOT NULL COMMENT '观测归属业务日',
  `scheduled_at` DATETIME(6) NOT NULL COMMENT '执行时刻，ISO8601 转 UTC 保存',
  `task_id` CHAR(36) NULL COMMENT '人工任务 UUID；等待阶段时可空',
  `acquisition_id` CHAR(36) NULL COMMENT '当前实际自动采集尝试，重试后更新；旧值保留重试表',
  `event_json` JSON NOT NULL COMMENT '完整原日历项含实际状态、对象、阶段、规则及回执',
  PRIMARY KEY(provider_name,company_id,event_id),
  UNIQUE(provider_name,company_id,study_id,event_id),
  FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_collection_application(provider_name,company_id,study_id),
  FOREIGN KEY(provider_name,company_id,study_id,task_id) REFERENCES mc_collection_task(provider_name,company_id,study_id,task_id),
  FOREIGN KEY(provider_name,company_id,study_id,acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id),
  CHECK(kind IN ('manual','automatic')),
  CHECK((task_id IS NULL OR kind='manual') AND (acquisition_id IS NULL OR kind='automatic'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='日历安排与真实任务/自动采集关联';

CREATE TABLE `mc_collection_source_retry` (
  `provider_name` VARCHAR(128) NOT NULL COMMENT '企业来源，业务后端认证范围',
  `company_id` BIGINT NOT NULL COMMENT '企业 ID，正整数',
  `study_id` CHAR(36) NOT NULL COMMENT '平台研究实例 UUID',
  `event_id` CHAR(36) NOT NULL COMMENT '对应日历项',
  `previous_acquisition_id` CHAR(36) NOT NULL COMMENT '前次已失败/已取消采集',
  `acquisition_id` CHAR(36) NOT NULL COMMENT '新采集 UUID',
  `response_json` JSON NOT NULL COMMENT '原重试接口响应',
  PRIMARY KEY(provider_name,company_id,event_id,previous_acquisition_id),
  UNIQUE(provider_name,company_id,acquisition_id),
  FOREIGN KEY(provider_name,company_id,study_id,event_id) REFERENCES mc_collection_calendar(provider_name,company_id,study_id,event_id),
  FOREIGN KEY(provider_name,company_id,study_id,previous_acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id),
  FOREIGN KEY(provider_name,company_id,study_id,acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id),
  CHECK(acquisition_id<>previous_acquisition_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='失败重试追加记录，不删除前次证据';
