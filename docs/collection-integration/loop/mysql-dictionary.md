# MySQL 表词典

MySQL 8.4；业务端接入建议结构。模型中心仍使用 PostgreSQL。
所有业务关联含 provider_name/company_id；标识符区分大小写。时间保存 UTC，业务日期按 Asia/Shanghai。
表单宽表可选列均允许 NULL；冻结任务的必填项、原始依赖、单位及跨字段规则在平台提交接口验证。
回执和观测在同一业务事务写入；未收到成功回执只保存 mc_submission_attempt，不写已验收表。
字段全目录见 [form-fields.md](../form-fields.md)。DDL：[mysql-schema.sql](mysql-schema.sql)。

## mc_dataset_snapshot

不可变训练数据集镜像

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台研究实例 UUID|
|dataset_id|CHAR(36)|否|平台数据集 UUID|
|dataset_json|JSON|否|完整数据集和输入来源证据|

约束：

- `PRIMARY KEY(provider_name,company_id,dataset_id)`
- `UNIQUE(provider_name,company_id,study_id,dataset_id)`
- `FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)`

## mc_training_run

实际训练运行状态和结果

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台研究实例 UUID|
|run_id|CHAR(36)|否|平台运行 UUID|
|dataset_id|CHAR(36)|否|本轮封存数据集|
|status|VARCHAR(24)|否|原运行状态；不根据页面进度推断|
|run_json|JSON|否|原运行详情、海豚实例、结果和诊断证据；去除内部密钥|

约束：

- `PRIMARY KEY(provider_name,company_id,run_id)`
- `UNIQUE(provider_name,company_id,study_id,run_id)`
- `UNIQUE(provider_name,company_id,study_id,run_id,dataset_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id)`
- `CHECK(status IN ('queued','dispatching','submitted','running','succeeded','failed','uncertain','cancelled'))`

## mc_trained_model

可复用模型身份镜像

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台研究实例 UUID|
|model_id|CHAR(36)|否|平台模型 UUID|
|run_id|CHAR(36)|否|成功运行 UUID|
|model_json|JSON|否|模型接口完整响应；业务端不自行反序列化执行|

约束：

- `PRIMARY KEY(provider_name,company_id,model_id)`
- `UNIQUE(provider_name,company_id,study_id,model_id,run_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,run_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id)`

## mc_collection_application

冻结实施设置与首轮训练关联

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台研究实例 UUID|
|application_json|JSON|否|完整实施响应，settings_json 不允许业务端改写|
|dataset_id|CHAR(36)|是|首轮数据集；未就绪为空|
|run_id|CHAR(36)|是|首轮实际运行|
|model_id|CHAR(36)|是|成功保存的模型|

约束：

- `PRIMARY KEY(provider_name,company_id,study_id)`
- `FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,run_id,dataset_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id,dataset_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,model_id,run_id) REFERENCES mc_trained_model(provider_name,company_id,study_id,model_id,run_id)`
- `CHECK(run_id IS NULL OR dataset_id IS NOT NULL)`
- `CHECK(model_id IS NULL OR run_id IS NOT NULL)`

## mc_daily_training

每日训练检查、快照及准确运行关联

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台研究实例 UUID|
|scheduled_date|DATE|否|北京时间逻辑检查日期；与研究共同唯一|
|training_json|JSON|否|真实检查状态、数据截止日、等待原因和样本证据|
|dataset_id|CHAR(36)|是|数据就绪后封存的快照|
|run_id|CHAR(36)|是|同日只绑定一个训练运行|
|model_id|CHAR(36)|是|成功训练后保存的模型|

约束：

- `PRIMARY KEY(provider_name,company_id,study_id,scheduled_date)`
- `FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,run_id,dataset_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id,dataset_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,model_id,run_id) REFERENCES mc_trained_model(provider_name,company_id,study_id,model_id,run_id)`
- `CHECK(run_id IS NULL OR dataset_id IS NOT NULL)`
- `CHECK(model_id IS NULL OR run_id IS NOT NULL)`

## mc_collection_calendar

日历安排与真实任务/自动采集关联

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台研究实例 UUID|
|event_id|CHAR(36)|否|平台日历 UUID，业务日历主键|
|kind|VARCHAR(16)|否|manual/automatic|
|business_date|DATE|否|观测归属业务日|
|scheduled_at|DATETIME(6)|否|执行时刻，ISO8601 转 UTC 保存|
|task_id|CHAR(36)|是|人工任务 UUID；等待阶段时可空|
|acquisition_id|CHAR(36)|是|当前实际自动采集尝试，重试后更新；旧值保留重试表|
|event_json|JSON|否|完整原日历项含实际状态、对象、阶段、规则及回执|

约束：

- `PRIMARY KEY(provider_name,company_id,event_id)`
- `UNIQUE(provider_name,company_id,study_id,event_id)`
- `FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_collection_application(provider_name,company_id,study_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,task_id) REFERENCES mc_collection_task(provider_name,company_id,study_id,task_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id)`
- `CHECK(kind IN ('manual','automatic'))`
- `CHECK((task_id IS NULL OR kind='manual') AND (acquisition_id IS NULL OR kind='automatic'))`

## mc_collection_source_retry

失败重试追加记录，不删除前次证据

|字段|MySQL类型|可空|来源/规则|
|---|---|---|---|
|provider_name|VARCHAR(128)|否|企业来源，业务后端认证范围|
|company_id|BIGINT|否|企业 ID，正整数|
|study_id|CHAR(36)|否|平台研究实例 UUID|
|event_id|CHAR(36)|否|对应日历项|
|previous_acquisition_id|CHAR(36)|否|前次已失败/已取消采集|
|acquisition_id|CHAR(36)|否|新采集 UUID|
|response_json|JSON|否|原重试接口响应|

约束：

- `PRIMARY KEY(provider_name,company_id,event_id,previous_acquisition_id)`
- `UNIQUE(provider_name,company_id,acquisition_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,event_id) REFERENCES mc_collection_calendar(provider_name,company_id,study_id,event_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,previous_acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id)`
- `FOREIGN KEY(provider_name,company_id,study_id,acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id)`
- `CHECK(acquisition_id<>previous_acquisition_id)`

## 动态检查及数据库边界

- 先核对可信企业、任务/实例及地块/作物/种植季/品种/单元；再核对冻结原始字段集合、类型、单位、范围、面积和配对证据。
- 任一记录不合法，整批拒绝；HTTP200 completed 后才能写 receipt/observation/作物表。HTTP409 不覆盖旧记录。
- 只读派生列禁止由客户端填写；原始称量和面积交平台计算，业务宽表派生列只从已验收平台结果镜像。
- MySQL CHECK 不跨表检查任务 JSON；业务服务必须执行上述流程。外键只保证企业及记录归属，不能替代字段必填/授权/质量规则。
- 表单缓存同时保留准确历史字段；当前是否可采用以 API selectable_keys 和 planning_status 为准。种子 SQL 不批准待审核关系。
- company/用户/地块/采样区域/品种表复用业务系统；其真实主键未知，本交付不伪造外键。

MySQL 行为依据：[CHECK](https://dev.mysql.com/doc/refman/8.4/en/create-table-check-constraints.html)、[JSON](https://dev.mysql.com/doc/refman/8.4/en/json.html)。

先执行上级39表DDL，再执行本目录增量DDL；本目录7表，总计46表。训练镜像按数据集、运行、模型、实施及每日周期关联顺序在业务事务内保存。
