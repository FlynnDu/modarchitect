# 历史采集补录

Base：`/api/v1/research/studies/{study_id}`。认证沿[公共约定](../API.md)。`study_id` 为实施UUID，不是研究方案UUID。

## 下载任务模板

`GET /collection-import/template`

|Query|类型|规则|
|---|---|---|
|rule_code|string，必填|`collection-application/requirements.manual_rules[].rule_code` 原值|
|start_date|date，必填|实例观察范围内|
|end_date|date，必填|≥start_date，不能超过实例结束日或北京时间今天|

只含该规则下已下达、未验收的人工任务，最多500项。无匹配任务返回422；不为自动项、未来日期或未确认阶段创建任务。不同规则分别下载。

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
|observed_at|实际时刻，ISO8601；不带时区按北京时间；必须属于本行业务日且不能在未来|
|evidence_refs|需要证据的指标必须填；多个真实引用用换行分隔|
|value:字段编码|本任务全部原始字段；数值列填数字，文本列填文本；单位固定；派生量由平台计算|
|填写说明|本次字段值域、原始依赖和跨字段约束|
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
