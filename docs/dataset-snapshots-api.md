# 训练前只读检查、冻结并训练与快照历史

本契约适用于 v0.5.31。路径前缀为 `/api/v1/research`，沿用服务 API key 与受信企业/主体授权；单研究页面通过既有会话验权后共用同一协议。业务后端按当前采用范围发起训练，不提交外部快照 ID。

## 调用顺序与接口

1. 采集实际数据；需要联合训练时，先通过 `POST /studies/{study_id}/training-scope` 明确采用训练 `study_ids` 与独立测试 `independent_test_study_ids`。
2. 调用 `GET /studies/{study_id}/training-readiness` 展示三组数量与门槛。检查始终只读，不生成快照或运行。可选 query `through_date=YYYY-MM-DD`；默认上海时区 `min(实施结束日, 昨日)`，显式日期必须是实施范围内已结束业务日。
3. 检查就绪后，调用 `POST /studies/{study_id}/initial-training`（单实施首轮，兼容原自动训练流程）或 `POST /studies/{study_id}/scope-training`（当前已采用范围）。请求体省略、`null` 或 `{}`；后端重新检查当前资料，在一个持久化事务中冻结快照、建立运行与队列并绑定首轮/日周期。检查与提交之间数据或范围变化，以提交时校验为准。
4. 以返回的 `run_id` 查询原训练接口；Worker 成功后保存模型。联合范围存在独立测试分区时，通过原 `POST /studies/{study_id}/scope-training/{run_id}/independent-validation` 评价同一封存测试分区，不再取实时资料。
5. 调用只读历史或方案详情回显训练实际使用的 D01/D02 与三组数量。

`POST /studies/{study_id}/dataset-snapshots` 已移除，返回 HTTP 405；`DatasetSnapshotBuild` 不再出现在 OpenAPI。两个训练入口均拒绝非空请求字段（包括 `dataset_snapshot_id`），返回 HTTP 422，避免静默忽略旧快照参数后启动另一轮训练。既有通用 `/datasets` 输入接口保留原用途，其写入不构成正式训练快照历史。

## training-readiness 返回契约

HTTP 200 返回原有 `status`、`rows`、`nodes`、`sampling_requirements`、`through_date`、`dataset_sha256`、`training_scope` 等字段，并追加以下字段；原本不适用的字段仍可缺省。

| 字段 | 含义 |
| --- | --- |
| total_rows | 有效训练主表与独立测试分区的总行数 |
| training_rows / dev_validation_rows / independent_test_rows | 实际拟合组 / 时间留出开发验证组 / 独立地块测试组；未配置独立测试时为 0 |
| minimum_required_training_rows / minimum_required_dev_validation_rows | 当前组件合同要求，多个节点取最严格门槛；无法可靠确定时为 null，不编造固定值 |
| unmatched_count | 未能组成完整观测行的数量，不计作训练样本 |
| organization_unit / organization_unit_label | 原观察粒度及组织说明，例如按样株 × 数据日期组织 |
| training_cutoff / validation_basis | 组件实际拟合边界与 `temporal_holdout_only` / `independent_fields_and_temporal_holdout` |
| dataset_summary | 与成长路线采用相同权威计算口径的上述样本摘要 |

`status == "ready"` 才能发起训练。`rows` 延续原语义，仅指训练主表，包括训练和开发验证，不包括独立测试；`total_rows` 还包括独立测试，二者不可混用。例如训练地块主表 24 行、独立测试 12 行时：

```json
{
  "status": "ready",
  "rows": 24,
  "total_rows": 36,
  "training_rows": 18,
  "dev_validation_rows": 6,
  "independent_test_rows": 12,
  "minimum_required_training_rows": 8,
  "minimum_required_dev_validation_rows": 2
}
```

检查不通过时保留原状态/节点/问题，并同时返回：`valid_rows`（含两分区的有效总行数）、`available_training_rows`、`available_dev_validation_rows`、`available_independent_test_rows`、顶层统一三组数量、最低门槛、`blocked_count`、`blocked`（前 50 条）及中文 `message`。不能确定历史/当前日期划分时相应数量为 null，不用 0 冒充已知结果。

- `waiting_collection`：权威检查仍要求补齐采集时，提供真实阻断数量/明细与已有有效行数。
- `insufficient_data`：样本、采样规格、可辨识性或划分门槛不满足。例如“当前数据源只有 5 条有效数据（训练 5 组、开发验证 0 组、独立测试 0 组），不够支持发起训练。至少需训练 8 组、开发验证 2 组……”
- `waiting_data` / `waiting_execution` / `collecting_data`：构表、执行资料或已结束业务日尚不具备，数量仍按可验证资料返回。
- `independent_test_only`：该实施仅供独立测试，不能发起拟合；检查返回其独立分区可用数，训练/开发数量为 0。

默认同日容错或显式 exclude 下，`ready` 是唯一准入权威，未完成但已允许排除的采集不能推翻它；可用 `pending_collection_count` 查看待采数。仅 `waiting_collection` 返回阻断明细，其他未就绪状态的 `blocked_count=0`、`blocked=[]`。完整观测数不等于独立试验单元数，后者仍由原采样规格守门。

联合范围始终按已采用的 `independent_test_study_ids` 分区，即使实施时角色为 train，后续被选为独立测试，其观测也不能补足训练或开发验证。时间留出不能冒充独立测试，不默认跨日借值，不降低门槛。

## 冻结并训练的返回与幂等

两个 POST 入口维持原 HTTP 202 协议，等待/不足也返回结构化诊断，不能仅凭 202 当作已排队。独立测试实施直接调用 initial-training 保持 HTTP 422，并附同口径诊断。

- scope-training：原 `status` / `run_id` / readiness 证据保留，成功追加 `snapshot_code`、`dataset_snapshot_id`、三组样本数、`total_rows`、`unmatched_count`、`dataset_summary` 及快照基础元数据。失败直接返回 training-readiness 同口径诊断；无快照、运行或队列落库。
- initial-training：保留原 collection-application view，包括 `status`（实施状态，如 active）、`dataset_id`、`run_id`、`training_json` 等。成功在顶层追加相同快照/三组摘要及 `training_status`（queued/running/succeeded 等）。失败在 `training_json`、`readiness` 和顶层统一输出数量、门槛、`message`、`training_status`；不把诊断等待状态写入实施记录。已采用范围仍沿原范围训练响应，保持旧行为。

快照、运行、队列和首轮/日周期绑定一起提交或回滚。并发和重复提交沿原幂等身份复用真实运行及其快照；不会先产生一个未关联运行的 D02。重放的三组统计来自运行绑定的不可变内容，不能用当前实时数据覆盖。改范围/新资料触发新的实际训练时产生下一快照；无新训练输入时沿旧幂等规则复用。每日自动训练仍沿原时钟/周期规则执行。

## 只读历史与详情

`GET /studies/{study_id}/dataset-snapshots` 返回 `{"items":[...],"total":N}`，没有训练历史时为 `[]`。以下四个入口追加相同口径的 `dataset_snapshots` 数组：

- `GET /api/v1/research/design-versions/{version_id}`
- `GET /api/v1/model-center/designs/{design_id}`（最新发布版本）
- `GET /api/v1/model-center/designs/{design_id}/versions/{revision}`
- `GET /api/v1/research/designs/{design_id}/growth-pipeline`

每条包括 `dataset_snapshot_id`、`snapshot_code`、`design_id`、`design_version_id`、`study_id`、`status="frozen"`、`frozen_at`、`through_date`、`content_sha256`、三组及总行数、`unmatched_count`、组织粒度、`training_cutoff`、`validation_basis`、`training_fields`、`independent_fields`、`run_count`、`latest_run_id`、`latest_run_status`。

两次批量 RLS 查询获取训练快照与训练运行；先在授权设计范围内排序分配 D01/D02，再按版本/实施筛选，第二版本可能从 D03 开始。只纳入被 train 运行引用的快照，已排队即进入历史，随后状态可更新；观测/划分统计不变。历史缺 `dataset_summary` 时只读计算；极端单日旧资料不能推导切分日期时 `cutoff=null`，不回写历史、不抛 422。v0.5.28 没有快照 ID 的旧运行保持原样，不补造编号。

成长路线保持原 `summary` / `dataset_card` / `training_card` / `independent_validation_card` 结构，展示最近真实训练快照；`training_card.can_start_training` 按当前范围资料判断是否可发起下一次训练，不推荐引用外部旧快照。独立测试未配置时仍明确 `not_configured`。

## 单次预测用途隔离

`POST /studies/{study_id}/predictions` 新建输入快照时保存 `prediction_input:true`；指定已有训练快照的预测不添加标记、不改历史内容。`prediction_input` 或 `independent_validation` 为真的输入不进入训练历史、D 编号或最新训练卡。

线上无标记的旧预测输入也被隔离：只被 predict 引用而未被 train 引用的快照不进入训练历史；同时被 train 与 predict 引用的真正训练快照保留。预测执行器、结果与原数据读取协议不变，单行单日预测不能覆盖 D01 或挤占 D02。

无权或不存在的对象按原 HTTP 404；请求合同/非法日期按 HTTP 422；范围并发变更按 HTTP 409。所有数据访问复用主体/企业 RLS，不使用管理员聚合绕过隔离。

## 查询性能与一致性

共享采集采用在同一授权事务内批取原观测、动态字段和各profile类型表，仍逐值核对类型行归属、数值摘要及回执整体摘要；回执顺序、字段白名单、样本/日期及血缘协议不变。查询数取决于涉及的profile类别数，不随共享任务数增加。

成长路线在最新训练与冻结卡对应同一快照、无新观测、当前采用范围/成员授权上下文及已结束采集范围均不变时，以封存资料复核原资格，避免重复实时构表。该复核仍读取当前主体、成员、品种绑定和任务状态，不使用跨请求ready缓存。新增观测、范围变更、业务日推进、自动来源或历史证据不足时继续实时检查，保持原响应字段、数量和资格语义。POST训练入口始终重新检查当前数据，不使用页面轻量结果跳过训练准入。
