# 静态土壤与训练范围（0.5.16）

## 固定规则

| 对象 | 规则 |
| --- | --- |
| 准确来源声明 `temporal_support=static` 的土壤 | 同实施、同地块、同来源参数的一次采集；保存单值及明确采用窗口。深度、统计方式、来源版本不同不混用。 |
| 气象、动态土温/土湿 | 保留逐日采集。不能仅凭“土壤”分类当作静态。 |
| 静态日历项 | `rule.acquisition_mode=static_reference_v2`；实施时获取一次。`business_date` 是采用起日，`scheduled_at` 是实际安排时刻。历史未下达日历经显式采用后返回 `status=superseded`、`superseded_by=新事件UUID`，原事件及摘要保留。 |
| 静态快照 | `format=static_source_snapshot_v2`，`observations=null`，值在 `static_record`；`request.reference_windows` 指定采用日期。不得改成逐日实测。 |
| 构表 | 在授权实施、地块、采用窗口和准确来源内投影；同列同日重叠来源拒绝，窗口外不填补。 |
| 新版线性回归 | `multivariate_linear_training@3`，仅训练成员决定常量输入。原始列保留；本次常量作为背景，不拟合其独立影响。 |
| 新地块/新资料 | 明确纳入范围后重新训练；有变化的土壤可成为有效特征。旧模型、旧快照不变。 |
| 预测 | 沿用模型封存的有效列和固定背景。固定背景值改变则拒绝，提示补充代表性资料重训。 |
| 验证 | 当前仍按日期留出；不能据此声称已验证对新地块的泛化。 |

## 训练范围 API

业务入口：`/api/v1/research/studies/{study_id}`。沿用主文档认证头，读写逐成员验证授权。单研究页面会话入口：`/api/v1/collection-workspace/studies/{study_id}`；单研究凭证只能采用当前实施。跨实施候选、采用、训练和读取联合成果另需有效的同工作区签名 Cookie，不能凭 UUID 扩权。

```bash
curl "$BASE/api/v1/research/studies/$STUDY/training-scope" \
  -H "X-Modarchitect-Api-Key: $API_KEY" -H "X-Enterprise-Delegation: $DELEGATION"
```

响应 `200`：`scope`（未采用时为 null）、`candidates`（同一准确研究版本且已实施的候选成员）、`methods`（原方案计算方法）。

```bash
curl -X POST "$BASE/api/v1/research/studies/$STUDY/training-scope" \
  -H "X-Modarchitect-Api-Key: $API_KEY" -H "X-Enterprise-Delegation: $DELEGATION" \
  -H 'Content-Type: application/json' \
  -d '{"study_ids":["锚点实施UUID","另一个已授权实施UUID"],"method":{"code":"multivariate_linear_training","revision":3},"expected_scope_id":null}'
```

| request 字段 | 约束 |
| --- | --- |
| `study_ids` | 1–32 个不同 UUID；必须包含路径中的实施；必须同方案、同准确版本、同工作区且每个成员均已实施、授权有效。单成员也可。 |
| `method` | 可省略沿用原方法。仅允许准确模板关系认可的兼容方法；示例为显式采用新版线性回归。 |
| `expected_scope_id` | 首次 null；修改传当前 scope_id。过期修改返回409；相同内容重放不新增范围。 |

响应 `201`：`scope_id`、`scope_sha256`、`scope_json`（成员、准确计算定义、`validation_basis`）、`created_at` 等封存记录。保存范围不启动训练。

```bash
curl -X POST "$BASE/api/v1/research/studies/$STUDY/scope-training" \
  -H "X-Modarchitect-Api-Key: $API_KEY" -H "X-Enterprise-Delegation: $DELEGATION"
```

响应 `202`：就绪时返回 `run_id`、`dataset_snapshot_id`、`training_input_sha256`、`training_scope` 和实际运行 `status`；未就绪时返回 `waiting_collection` / `waiting_data` / `insufficient_data` 及原因，不返回虚假成功。所有已选择成员都参与校验，不会静默丢掉缺数据成员。相同范围及训练输入重放返回同一 run。

```bash
curl "$BASE/api/v1/research/studies/$STUDY/training" \
  -H "X-Modarchitect-Api-Key: $API_KEY" -H "X-Enterprise-Delegation: $DELEGATION"
curl -X POST "$BASE/api/v1/research/studies/$STUDY/scope-training/$RUN/model" \
  -H "X-Modarchitect-Api-Key: $API_KEY" -H "X-Enterprise-Delegation: $DELEGATION"
```

训练成功后才能保存模型，响应 `201` 含 `model_id`。数据集封存成员、原始列、来源快照/人工回执、对象与上下文摘要、计算定义；模型封存特征选择。更换范围后的页面不会沿用旧范围的成功状态。

通用失败：未授权401/403；不可见对象404；范围并发冲突409；不兼容来源/作物/方法、重复对象样本、单位冲突或无变化输入按接口校验返回明确原因。精确请求 schema 见同目录 `openapi.json`。

## MySQL 镜像表（MySQL 8）

追加执行 `static-training.sql`；主平台成功后才镜像。平台 PostgreSQL 是执行权威，MySQL 不自行选特征、拼来源或派发任务。

| 表.字段 | 类型 | 规则 |
| --- | --- | --- |
| `mc_training_scope.provider_name/company_id` | VARCHAR(128)/BIGINT | 企业授权范围，不能由前端任意覆盖 |
| `study_id/scope_id` | CHAR(36) | 锚点实施/不可变范围 UUID |
| `scope_sha256` | CHAR(64) | 平台范围摘要 |
| `scope_json` | JSON | 完整平台响应，含成员与准确计算定义，禁止只保存成员名 |
| `created_at` | DATETIME(6) | 平台时刻转换 UTC |

既有来源镜像 JSON 原样保存静态新协议；不能要求 `observations.rows` 必定存在。既有 dataset/model JSON 保存 `training_scope`、`feature_selection`，不覆盖旧记录。历史逐日成功土壤快照继续可读；旧未下达事件只允许平台维护窗口显式替代，业务端不自行删除。
