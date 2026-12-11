# 实施成功回执与采集任务下发进度

本合同适用于0044迁移后的快速确认功能；尚未上线。实施请求的结构、幂等键、确认前全量校验和原回执字段沿用原协议。

## 实施与下发分开显示

`POST /api/v1/research/study-batches` 返回原 HTTP 201 固定回执，`status="implemented"` 表示整批实施和日历已成功保存。各条目仍通过 `client_item_id -> study_id` 对应业务地块。大量手工任务由本系统可靠后台分批生成，不再阻塞该响应。

单地块实施及 `POST /api/v1/research/studies/{study_id}/collection-application` 保持原 HTTP 201 和原响应结构；应用原状态仍为 `active`，不会为它杜撰新的 `implemented` 顶层字段。

拿到201后任务列表可能暂未齐全。业务端应保存回执并轮询下发进度，不能把空任务列表判为实施失败，也不能据此重新创建实施。

## 两个只读回查入口

- 批次：`GET /api/v1/research/study-batches/{batch_id}`，读取 `entries[].dispatch`。原 `receipt` 不随下发过程改变。
- 单实施：`GET /api/v1/research/studies/{study_id}/collection-application`，读取顶层 `dispatch`。

企业范围和认证沿原协议，包括 `company_id`、`provider_name` 和已有可信凭据。两入口采用同一进度计算，只读查询不会物化任务或发起训练。

```json
{
  "status": "dispatching",
  "total_manual_events": 249,
  "issued_count": 120,
  "pending_executable_count": 129,
  "awaiting_stage_count": 0,
  "terminal_excluded_count": 0,
  "last_error": null
}
```

| 字段 | 准确含义 |
| --- | --- |
| `status` | 手工任务下发状态，见下表 |
| `total_manual_events` | 此实施的全部手工日历事件数，包含终态排除项，不含自动取数项 |
| `issued_count` | 已有 task_id 且未被排除的事件数；不等于采集完成数或共享去重job数 |
| `pending_executable_count` | 尚无task_id、未被排除且阶段门禁已满足的事件数；仍须执行时重新核权 |
| `awaiting_stage_count` | 尚无task_id且缺少合法阶段依据的事件数；参考日程与实测阶段按原权威规则判断 |
| `terminal_excluded_count` | `superseded` 或 `not_applicable` 的事件数，即使历史上已有task，也不重复计入issued |
| `last_error` | 无错为null；否则为脱敏的 `{code, message}`，不包含上游凭据或数据库异常原文 |

恒等式：`total_manual_events = issued_count + pending_executable_count + awaiting_stage_count + terminal_excluded_count`。

| 状态 | 页面建议与后续动作 |
| --- | --- |
| `pending` | “实施成功，等待任务下发”；继续回查 |
| `dispatching` | “任务下发中，已下发120/249”；继续回查，已有任务可正常查询和录入 |
| `completed` | “采集任务已全部下发”；结束本轮下发轮询。终态排除项单列，不强求issued等于total |
| `waiting_stage` | 当前可执行项已处理，其余等待阶段依据；已下发任务仍可采集。提示待确认数量，阶段确认后恢复回查，避免永久秒级空轮询 |
| `failed` | 展示脱敏错误提示；后台对可恢复错误退避重试。实施停用时停止下发，不能由前端强制越过资格 |

存在可执行未下发项时，失败状态优先于派发中/等待；仅剩阶段等待项时为waiting_stage。仅自动采集的实施手工计数全为0、此字段为completed，自动取数状态仍从原日历/来源接口查询。

## 业务端保存和异常恢复

1. 调用前保存原请求及 `Idempotency-Key`；拿到201后保存batch_id、status_url、逐地块study_id。
2. 建议初始每1–2秒回查一次，持续等待时逐步延长间隔。切换页面后可按持久batch_id恢复；不以浏览器单次等待时长决定是否重新实施。
3. 如果POST网络超时且尚未拿到batch_id，显示“提交结果待确认”。使用原请求、原幂等键重放以恢复原固定回执；不能要求调用方凭空知道status_url，也不能自动换新键创建另一批实施。
4. 修改请求内容需要重新预览与明确的业务操作；同键不同载荷仍按原协议冲突拒绝。
5. 轮询期间即可增量同步已有task_id/共享job_id，按原唯一ID幂等保存；人员日历仍按唯一job_id去重，不能把研究侧issued_count当唯一待办数。暂未物化的日历保留event_id和等待状态，不当作漏单，也不伪造task_id。不能等全部completed后才开放已有任务，否则混有待阶段确认项的研究可能长期无法开展采集。
6. completed表示本轮下发已结束，可以停止快速轮询；waiting_stage保留阶段确认入口并在确认后恢复回查。下发完成不代表观测验收、构表或训练就绪；录入和训练继续使用原合同，未下发任务不能用于历史补录。

兼容说明：原字段和201语义保留；“201之后全部task立即可见”的时序假设需要调整为回查dispatch。已保存的历史任务、原观测、采用和训练快照不改身份。
