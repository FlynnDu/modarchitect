# 统一采样与数据配对增量合同

> 历史1.0合同：下文统一间隔与inherit用于解释存量配置，不能直接用于当前新写入。新计划采用逐项interval_days与collection_timing 2.0，见 [v0.5.23总指南](../../business-integration-upgrade-v0.5.23.md) 和 [全天窗口规则](../../manual-collection-completion-window-20261201.md)。读取旧计划不迁移原摘要。

0.5.9 起提供以下合同。通过原方案保存/发布接口提交下列字段；研究实施仍必须引用准确 `design_id`、`design_version_id`，不能在实施时覆盖已发布计划。

## 方案字段

```json
{
  "observation_windows": [
    {"start_month_day": "10-01", "end_month_day": "12-15"}
  ],
  "collection_timing": {"version": "1.0", "manual_interval_days": 3},
  "collection_plan": [
    {
      "item_code": "manual_obs_potato",
      "item_version": "2026-11-24.draft.1",
      "frequency_mode": "inherit",
      "interval_days": null,
      "local_time": "09:00"
    }
  ]
}
```

以上是完整方案的字段片段；采集项准确版本从目录读取，不能把示例版本作为永久常量。

| 字段/行为 | 规则 |
| --- | --- |
| `collection_timing` | 缺省保留旧排期及摘要，不静默迁移旧实施 |
| `manual_interval_days` | 严格整数1—366；启用时必须同时有观察周期 |
| `frequency_mode=inherit` | 继承统一间隔；`interval_days` 必须为空 |
| `frequency_mode=interval` | 明确独立间隔；`interval_days` 必填 |
| `frequency_mode=event` | 按实施时的真实事件日期；`interval_days` 必须为空 |
| 人工起算 | 年度观察窗口与种植期交集的首日；先生成采样网格，再过滤指标/阶段/执行范围，中途实施不重置相位 |
| 自动项 | 新策略统一每天北京时间02:00获取前一业务日，不采用项内的频率与时刻覆盖值 |
| 空交集 | 必需采集项没有允许日期时拒绝预览/实施；不向阶段外添任务 |

同为每3天、分别从10月11日和12日进入允许阶段的两项，若共享窗口从10月1日开始，则都在13、16、19日等网格日期采集。

## 可选回顾性配对

缺省同日完整配对，不插值、不填补目标。仅普通观测表可显式采用：

```json
{
  "observation_alignment": {
    "version": "1.0",
    "purpose": "retrospective",
    "incomplete_rows": "exclude",
    "past_inputs": [
      {
        "variable_code": "canopy_cover",
        "max_age_days": 2,
        "rationale": "示例：研究者须替换为适用方法的时效依据及限制"
      }
    ]
  }
}
```

`2`是协议示例，不是平台认可的冠层变化阈值。启用前由研究者核实适用性。

- 只允许非目标的人工点位或整地块输入；目标、第三方变量、独立植株/样方子样不通过此规则跨日替代。
- 同日优先，否则取允许时效内最近的过去值。企业授权、对象/种植季、品种、位置、真实样本与封存预计阶段均须兼容；缺少阶段依据不跨日配对。
- `reject`：存在缺行则等待；`exclude`：记录原因后仅用完整目标样本。所有行均不完整仍不能构表。
- 不自动识别灌溉、施肥等管理变化；声明为 `treatment_effect` 的处理效果研究禁止过去值规则。其他研究中受这些变化影响且无法证明旧值有效时，应保持同日配对。
- 不提供未来值、插值、遥感近邻替代或原生机理/序列模型适配。采用跨日输入的回顾性模型暂拒绝独立预测，避免丢失逐值日期证据。
- 带过去值规则的训练必须使用本研究任务构建并封存配对证据的数据集；原始上传表不能替代，规则与证据版本不一致也拒绝运行。
- 资料补录日期晚不等于可证明历史起报时已可用。本规则不授予历史提前预测或因果评价资格。

## 预览和快照回读

原 `/collection-preview` 的 `model_data_coverage` 增加：

| 字段 | 含义 |
| --- | --- |
| `same_day_rows` | 预计同日完整行 |
| `past_input_rows` | 预计按显式过去值规则补足输入的行 |
| `complete_rows` | 上两项之和；是计划上限，不是已验收资料数 |
| `object_count` | 涉及地块对象数，不等于独立试验重复数 |
| `incomplete_policy` | `reject` 或 `exclude` |

原研究数据集GET回读增加 `observation_alignment`、`excluded_source_rows`、`collection_through_date`（存在才返回）。`observation_alignment.values` 保存最终纳入的目标身份、指标、原观测日、时间差及提交ID；`excluded_rows`、`unused_targets`、`excluded_source_values` 分别保留人工缺行、未纳入目标和自动来源缺失造成的排除证据。`collection_submission_ids` 仅列最终纳入的人工回执。

快照仍为PostgreSQL不可变JSON内容、UUID和SHA-256。新资料重建产生新内容；旧数据集、旧训练及模型不覆盖。行数满足还需通过原组件最小样本和留出条件。

## 海豚部署与恢复

1. API配置日采集 `MODARCHITECT_DS_COLLECTION_WORKFLOW/VERSION`，cron `0 0 2 * * ?`；另配 `MODARCHITECT_DS_MAINTENANCE_WORKFLOW/VERSION`，cron `0 15 * * * ?`。两个准确工作流必须不同、在线，账户和计划时区均为 `Asia/Shanghai`。
2. 两个SHELL驱动均调用现有 Worker `/collection-tick`，沿用私有 `X-Collection-Trigger-Key`。日采集请求 `purpose=collection`；维护请求 `purpose=maintenance`。实例号使用海豚内置实例ID，不能自行伪造逻辑时间。
3. Worker分页调用内部 `/internal/v1/collection-calendar/trigger`，一次推进一个研究的一批；自动最多50项、人工最多500项，未完保持游标，后续研究不会被前20项截断。
4. 0.5.13 起，实施事务同时保存初始自动补投请求，现有 dispatcher 立即按每批最多50项送入来源队列，无需等待每小时维护。截止固定为实施创建时刻；队列重启、部分入队和重复实施均使用原日历事件幂等身份恢复。旧实施准确重放可补登记原创建时刻前尚未下达的任务。已成功、已提交或明确失败的来源身份不重复首投。未来任务仍每天02:00触发；维护继续每小时恢复人工下达、训练状态及新版欠采。入队、海豚提交和来源成功是不同状态。
5. 日采集只自动重试明确失败、前一天之前结束、最近14天创建的取数尝试，每事件最多10次；失败历史业务日也可补采。取消、未知状态、超限不自动重试，保留原重试API及对账流程。
6. 新版每日训练在约定时间后可重评当天未封存的等待状态；已有数据集/运行不覆盖，同日不因重复回调重复训练。截止仍为前一业务日。新增 `training_input_sha256` 比较实际纳入的值和来源；仅截止日或未纳入记录变化不重复拟合，完整归档仍保留自己的 `dataset_sha256`。
7. 实施配置每日训练后，`POST /initial-training` 也推进同一每日周期，遵守原时刻、截止日和幂等身份；与海豚并发调用不会另外创建“首轮”训练。未配置每日训练的实施沿用原首轮入口。

调用片段（私有curl配置文件沿用原部署方式；全量分页执行的SHELL超时需要覆盖实际研究数量，不能沿用仅够一批的短超时）：

```sh
curl --fail-with-body --config /run/secrets/collection-curl.conf \
  --connect-timeout 10 --max-time 1800 \
  -X POST 'http://受限Worker地址/collection-tick' \
  -H 'Content-Type: application/json' \
  --data '{"scheduler_instance_id":"${system.workflow.instance.id}","purpose":"maintenance"}'
```

旧分钟驱动仍兼容。升级部署前必须盘点仍按00:02等旧计划运行的实施；不能直接停旧时钟或把既有日历改成02:00。旧实施退出后才能停用对应兼容时钟。土壤仍保留静态来源属性，卫星仍保留实际景与质量限制；不把每日检查当作新增独立实测，不承诺每天有新影像。
