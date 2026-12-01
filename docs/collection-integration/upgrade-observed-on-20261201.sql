-- 仅供已采用本目录 MySQL mc_observation 表的业务系统升级。
-- 当前平台 PostgreSQL 的 records JSONB 不需要此DDL；本文件未在业务数据库执行。
-- 先确认现网表与本目录旧DDL一致、完成备份，再执行一次；不要重跑 CREATE TABLE。
-- 保留全部旧 observed_at/observation_json/回执摘要，不做回填或删除。
ALTER TABLE mc_observation
  ADD COLUMN observed_on DATE NULL COMMENT '新最终值协议的实际采集日期；不伪造时刻' AFTER crop_code,
  MODIFY COLUMN observed_at DATETIME(6) NULL COMMENT '旧时刻协议转 UTC 保存；与 observed_on 必须且只能填写一个',
  MODIFY COLUMN observation_json JSON NOT NULL COMMENT '保持成功观测原文；新日期协议不含补充记录，旧回执不重写',
  ADD CONSTRAINT mc_observation_actual_date_ck
    CHECK((observed_on IS NOT NULL AND observed_at IS NULL)
       OR (observed_on IS NULL AND observed_at IS NOT NULL));
