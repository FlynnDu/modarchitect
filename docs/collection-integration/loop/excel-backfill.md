# 历史采集补录

Base：`/api/v1/research/studies/{study_id}`。认证沿[公共约定](../API.md)。`study_id` 为实施UUID，不是研究方案UUID。

## 自动联合模板（当前页面）

`GET /collection-import/items` 列出待补采集项。选择后向 `GET /collection-import/group-template` 完整传入 `item_code/item_version/form_code/form_version`；多项时不可省略，单项可自动选择。按本研究截至北京时间今天已下达未验收的人工采集组自动生成；一组一行、指标按列展开。选定阶段与观察窗口决定首日，不从播种日起补造任务。同采集项同位置同次归组，独立子样不合并。

```sh
curl --fail-with-body "$API/api/v1/research/studies/$STUDY_ID/collection-import/group-template?$SCOPE&item_code=$ITEM_CODE&item_version=$ITEM_VERSION&form_code=$FORM_CODE&form_version=$FORM_VERSION" \
  -H "X-Modarchitect-Api-Key: $KEY" -o collection-history.xlsx

curl --fail-with-body -X POST "$API/api/v1/research/studies/$STUDY_ID/collection-import/groups?$SCOPE&preview=true" \
  -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' \
  --data-binary @collection-history.xlsx
```

确认时同一文件改 `preview=false`。响应沿本文回执格式；`tasks` 是本次完整业务采集组数量，`records` 是准确测量成员数，`receipts` 按底层任务返回。任一已填行错误整批不入库；已完成内容不可覆盖，相同内容重放复用回执。

黄色格直接填写所选指标的最终值；灰色身份与阶段不可改。阶段由封存播种日期与品种时长推算。冠层覆盖度填0～1；块茎干物质直接填kg/ha数值，不要求面积、原始称重或代表样编号。方法及参考公式列于“填写说明”。新格式不含补充记录列，实际采样日期须明确核对；平台不复核外部测定及核算过程。完全空白测量行保留待补。

新下载工作簿为`manual-group-excel-v3`（`observed_on`日期，无时刻和补充记录列），使用`indicator_results_v1`验收。规则带`entry_protocol:"date_results_v1"`的任务只接受此日期协议；完整旧时间戳/补充记录载荷也被拒绝。此前下载的v2、v1只在无标记历史任务上分别按原时刻最终值、`legacy_raw_v1`原始字段合同验收及重放，不能让新任务降级。新任务重新下载v3，禁止修改隐藏协议版本或合同摘要。

限制：4 MB，最多500次待补采集、120列；无待补返回422，越权404/401/403，错误日期、单位、范围、缺项、成员篡改返回422，已验收冲突409。JSON、单任务Excel和联合Excel共用质量校验与原子提交。

## 日历联合表单

日历条目增加 `collection_group_id`。按该字段归组显示，组内的 `event_id/task_id` 不合并或删除。

`GET /collection-calendar/{event_id}/form`：返回 `collection_group_id`、`members`、待填 `event_ids`、`can_submit`、`entry_format`、`form`、`planned_growth_stage`及`sampling_options`。点位候选及上传识别详情见[当前对接](../../collection-entry-and-item-import.md)。默认`entry_format=indicator_results_v1`，`form.fields`仅包含所选最终指标（name/unit/schema/guidance），`calculations`为空。方法指导不成为额外必填字段。`members[].rule.entry_protocol` 是服务端冻结的录入限制；显式查询`entry_format=legacy_raw_v1`回读历史原始合同不授予向新标记任务提交旧协议的资格。任一组成员的event_id可定位同一表单。

`POST /collection-calendar/{event_id}/submission`，必需 `Idempotency-Key`（1～128字符）：

```json
{"entry_format":"indicator_results_v1","event_ids":["本次表单返回的全部待填event_id"],"observations":[{"record_ref":"业务观测唯一编号","observed_on":"2026-10-11","measurements":{"canopy_cover_point":{"value":0.5,"unit":"fraction"},"tuber_dm_kg_ha_quadrat":{"value":4000,"unit":"kg_ha"}}}]}
```

此为马铃薯两项指标的结构示例，实际字段必须完整匹配GET返回的全部待填成员与指标。最终值协议不接收未选原始依赖；新日期记录不接收observed_at/evidence_refs，context通常省略。对象、品种、计划日和人员由服务端读取，不由客户端改写；实际采样日由用户提交并按窗口校验。回执内部records记录entry_format及entry_contract_sha256，旧回执不重写。

单任务`POST /collection-tasks/{task_id}/submission`采用最终值时也传`entry_format=indicator_results_v1`，按任务响应`entry_form.fields`填写。为兼容旧调用，省略entry_format仍解析为legacy_raw_v1，但带date_results_v1标记的任务会拒绝该请求。无标记历史规则不自动升级，包括已有全天窗口的任务。目录中的历史read_only/derived映射描述原始方法，不能替代当前任务entry_form的录入合同。

新方案人工项逐项设置固定间隔和完成窗口，持续天数不超过间隔；启用项直接指定采集人员，停用无人员时保存field_manager/null，重新启用必填。Excel只使用已下达任务的准确人员、位置和日期，不提供修改这些计划属性的入口，详见[配置接入](../../manual-collection-completion-window-20261201.md)。

成功200：`{"collection_group_id":"sha256","status":"completed","receipts":[{"submission_id":"uuid","task_id":"uuid","accepted_records":1,"status":"completed"}]}`。字段或成员遗漏422；跨组成员422；越权404；重试冲突409；失败无部分回执。

## 旧单规则模板（兼容接口）

`GET /collection-import/template`

|Query|类型|规则|
|---|---|---|
|rule_code|string，必填|`collection-application/requirements.manual_rules[].rule_code` 原值|
|start_date|date，必填|实例观察范围内|
|end_date|date，必填|≥start_date，不能超过实例结束日或北京时间今天|

新下载格式为manual-task-excel-v3，上传仍兼容原v1/v2文件。只含该规则下已下达、未验收的人工任务，最多500项。无匹配任务返回422；不为自动项、未来日期或未确认阶段创建任务。不同规则分别下载。

```sh
curl --fail-with-body "$API/api/v1/research/studies/$STUDY_ID/collection-import/template?$SCOPE&rule_code=$RULE_CODE&start_date=2025-04-01&end_date=2025-04-20" \
  -H "X-Modarchitect-Api-Key: $KEY" \
  -o collection-tasks.xlsx
```

200：二进制XLSX；`Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`；`Cache-Control: no-store`。

|工作表/列|填写规则|
|---|---|
|采集填报，第1行|机器字段名，不可改|
|采集填报，第2行|中文、单位、必填说明，不可改|
|task_id、business_date、crop_code、field_ref、season_ref|服务端冻结任务身份，不可改|
|point_ref、sample_ref、variety_no、collector_ref|已下达位置、子样、品种、人员，不可改；空值不得猜测补齐|
|record_ref|实际记录编号；同任务不得重复|
|observed_on|新v3实际采样日期YYYY-MM-DD，任务窗口内且不能为未来日期；不得用计划日冒充|
|observed_at|仅旧v1/v2：真实时刻，按原时区与日期合同校验|
|evidence_refs|仅旧文件：v2选填、v1按原证据要求；v3不含此列|
|value:字段编码|新v3及旧v2为本任务所选最终指标；数值列填数字，单位固定。旧v1保留原始字段与换算规则|
|填写说明|字段值域、测定/换算指导及适用的跨字段约束|
|_合同|隐藏的格式、研究、规则和摘要；不可改，不能作为授权凭据|

整行测量为空：跳过并保留待补。填写任一测量：该行全部必填信息必须完整。同任务多条观测：复制任务行，每行使用不同record_ref。不得用相邻日期、其他位置或模拟值补造真实资料。

## 预检与确认

`POST /collection-import?rule_code=...&preview=true`

Request：XLSX二进制正文，**不是JSON或multipart**；最大4 MB。默认`preview=true`。

```sh
curl --fail-with-body -X POST "$API/api/v1/research/studies/$STUDY_ID/collection-import?$SCOPE&rule_code=$RULE_CODE&preview=true" \
  -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' \
  --data-binary @collection-tasks.xlsx
```

200 示例：

```json
{"preview":true,"tasks":3,"records":3,"blank_rows":1,"receipts":[]}
```

预检无回执、无观测写入。用户确认后，同一文件调用`preview=false`；平台再次核验，不相信上一次预检或客户端声明。即使直接请求确认，也必须通过全部校验。

200 示例（UUID为示意）：

```json
{
  "preview":false,"tasks":1,"records":2,"blank_rows":0,
  "receipts":[{
    "submission_id":"00000000-0000-4000-8000-000000000001",
    "task_id":"00000000-0000-4000-8000-000000000002",
    "accepted_records":2,"status":"completed"
  }]
}
```

直接实施的回执还返回原`business_context`。同内容重传复用submission_id；任一任务已有不同回执返回409，**本批其他任务也不写入**。失败请求不会覆盖旧回执。

|状态|规则|
|---|---|
|401/403|认证、企业或页面写权限不成立|
|404|研究或规则不可见/不存在|
|409|任务已完成且内容或幂等身份冲突|
|422|无匹配任务、身份/日期/字段/单位/证据不符、空文件、宏/公式/外链/XML实体/超限；返回detail，行错误包含Excel行号|
|503|旧实例缺身份核验证据且MLGrowth不可用；不能降级放行|

页面接口为`/api/v1/collection-workspace/studies/{study_id}`下的相同路径，使用单研究会话；上传要求manage及`X-Collection-Request: 1`。业务Key不得发给浏览器。

## 自动补齐与训练

1. 历史自动项由已在线的海豚时钟按**原业务日期**逐批提交，每次最多50项；未来自动项到计划触发时刻才提交。页面advance不替代海豚时钟。
2. 自动失败仅沿既有retry接口建立新尝试；未知回执先对账，不盲目重试。不允许Excel代填自动来源。
3. 人工上传成功后调用`POST /collection-application/advance`刷新，或等待海豚时钟；`auto_train=true`才自动检查训练。也可调用`POST /initial-training`。
4. `GET /training-readiness` / `/training`：未齐资料、配对失败、训练/留出不足、不可辨识输入或缺运行制品时返回等待原因；不会创建空训练。
5. 全周期和指定阶段实施均核验MLGrowth品种所属作物。旧错误实例历史可读，返回`binding_issue`及`waiting_binding`；拒绝后续采集、补录、构表、训练和预测。必须以正确实际品种重新实施，不静默修改历史。

## MySQL镜像

不新增Excel专属观测表。沿已有[表词典](../mysql-dictionary.md)的任务、成功回执、原始观测及测量值表保存，主键沿平台task_id/submission_id。业务系统在**平台确认成功之后**镜像；预检不能写成已验收。超时可重传原文件恢复回执，禁止自行覆盖。xlsx文件不是训练数据集；合格任务回执与来源快照配对后，由平台保存不可变数据集及其UUID、摘要和来源身份。
