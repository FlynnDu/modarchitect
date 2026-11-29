-- MySQL 8：平台确认成功后镜像；不可变范围，不覆盖历史。
CREATE TABLE `mc_training_scope` (
  `provider_name` VARCHAR(128) NOT NULL,
  `company_id` BIGINT NOT NULL,
  `study_id` CHAR(36) NOT NULL,
  `scope_id` CHAR(36) NOT NULL,
  `scope_sha256` CHAR(64) NOT NULL,
  `scope_json` JSON NOT NULL COMMENT '平台完整范围响应，包含准确成员和方法',
  `created_at` DATETIME(6) NOT NULL COMMENT 'UTC',
  PRIMARY KEY (`provider_name`,`company_id`,`scope_id`),
  UNIQUE (`provider_name`,`company_id`,`study_id`,`scope_sha256`),
  FOREIGN KEY (`provider_name`,`company_id`,`study_id`)
    REFERENCES `mc_collection_application` (`provider_name`,`company_id`,`study_id`),
  CHECK (`company_id` > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
