# 采集点录入与按采集项补录

2026-12-02 更新。业务API前缀为 `/api/v1/research/studies/{study_id}`；研究会话前缀为 `/api/v1/collection-workspace/studies/{study_id}`，两者使用同一领域服务，授权方式分别保持原约定。无需删除旧研究或重新实施计划；具体上线版本以发布验收记录为准。

## 已有关系与此次变化

同一研究可以包含多个采集项、多个表单。每项按自己的计划、日期和采样单元生成事件；一次业务采集涉及的多个指标规则由 `collection_group_id` 联合。不同采集项、日期、点/区域、独立子样、人员和准确表单版本仍分别验收。

当前内置目录实际为29种作物、每种作物一份人工表单及一个人工采集项，另有土壤、气象、卫星3个自动项。马铃薯当前只显示“马铃薯植株与块茎干物质”符合目录配置；多个尺度或日期规则不等于多个表单。扩展同作物的新表单需登记准确字段、来源映射、随包冻结合同和审核资格，当前没有自助新建表单API；同一指标的歧义映射会被拒绝。本次多项行为验收使用明确模拟的冻结事件，未向目录增加虚构的生产表单。

此前下载全研究待补宽表，兼容字段并列，冲突字段拒绝。本次改为先选择准确采集项，再生成对应字段和任务行。一个采集项的多个底层规则仍包含在同一业务表单，不使用旧 `rule_code` 下载入口拆分它们。

## 日历与采集点选择

`GET /collection-calendar/{event_id}/form` 继续返回 `event_ids`、`entry_format`、`form`、`members`、`can_submit`，新增 `sampling_options`。候选为同研究、采集项及表单准确版本、计划开始日、完成窗口和地块下的真实采集组，跨分页读取完整。选项包含其 `event_id`、`collection_group_id`、位置、独立子样、品种、采集人员及状态。

切换时以选项的 `event_id` 重新GET表单，采用最新字段和待填成员；不能只改旧表单的 `point_ref`，不能把上一点数值复制到下一点。已完成组只读；部分完成仅录剩余指标。保存期间禁切换，已有输入先明确放弃才切换；异步返回只更新最后选中的任务。

提交至 `POST /collection-calendar/{event_id}/submission`，带 `Idempotency-Key`：

```json
{
  "entry_format": "indicator_results_v1",
  "event_ids": ["GET表单返回的准确待填成员UUID"],
  "observations": [{
    "record_ref": "业务观测稳定唯一编号",
    "observed_on": "2026-11-12",
    "measurements": {"lai_point": {"value": 2.3, "unit": "m2_m2"}}
  }]
}
```

指标代码和单位仅展示结构，必须使用本次表单的准确字段。新冻结的全天人工规则带 `entry_protocol:"date_results_v1"`，见任务 `rule` 或日历 `members[].rule`。这类任务只接收显式 `entry_format:"indicator_results_v1"` 和 `observed_on`：同时带 `observed_at/evidence_refs`，或者完全改用旧时间戳和补充记录，都返回 422。客户端不得删掉或自设规则标记来切换协议；单任务、联合表单及 Excel 共用校验。

既有冻结规则没有该标记时继续旧合同，包含已经有 `completion_window` 的旧全天任务；旧时间戳、旧原始测量及回执保持原格式和摘要。不能只凭完成窗口或页面是否展示时刻判断协议，也不要对旧规则补标记。新页面统一使用上述日期载荷。

人工项使用逐项固定 `interval_days`，持续天数不得超过间隔；启用人工项直接指定 `collector_ref` 并保存 `assignment:"specified_collector"`，不提供分配规则选择。停用项允许不分配人员，此时明确保存 `assignment:"field_manager", collector_ref:null`；已有人员可保留，重新启用必须填写。方案人员是默认值，实际任务仍按实施冻结的采样位置人员及授权验收，自动项不增加人工人员。完整配置见[全天与持续天数](manual-collection-completion-window-20261201.md)。

北京时间今天在窗口内时日期默认今天，可改为窗口内已发生的日期；历史窗口已结束时留空，用户填写真实采样日。11-10开始、持续3天，可填11-10/11-11/11-12；11-12实采归入11-12数据，与提交日期、计划日分别保存。同轮不得混合多个实际日；不能把未来日、超窗口日或下一轮任务的数据录入本轮。持续天数留空只允许计划当天，过后可补录该日资料。

## 下载选择与上传识别

1. `GET /collection-import/items` → `{ "items": [...] }`。每项含 `item_code`、`item_version`、`form_code`、`form_version`、`display_name`、`pending_groups`、`ready_groups`。数量是业务采集次数，不是指标数或训练样本数。
2. 选择一项，四个身份参数完整传给 `GET /collection-import/group-template?item_code=...&item_version=...&form_code=...&form_version=...`，按URL规则编码。只有一个待补项可省略参数；多个项必须选择。不存在或不完整的身份拒绝。未下达、未来、已完成的组不写入新模板。
3. 新 `manual-group-excel-v3` 保留“采集填报”“填写说明”“_合同”三个Sheet；一行对应一个真实采集组。可见地块、点/区域、独立子样、品种、准确表单版本、计划日和允许日期，实际日期与最终指标由用户填写。不含补充记录列。不要手工更改身份、表头或隐藏合同。
4. 上传仍用 `POST /collection-import/groups?preview=true`，二进制xlsx、正确Content-Type。系统根据文件合同与服务端授权任务识别，不传下载选择，不依赖文件名，也不会猜测任意自制Excel。响应 `items` 列出识别到的准确项（旧全研究模板可能多项）。界面显示该结果供用户核对。
5. 确认后同字节发 `preview=false`。整批重新核验，任一错误全部不入库；空白测量行保留待补；相同内容重传复用旧回执。导入不会覆盖已完成记录。入库后另行检查配对、训练截止、样本量及模型条件。

旧v1原始测量和v2时刻工作簿仅向无新协议标记的历史任务按原表头/合同/证据规则验收及重放；它们不能让 `date_results_v1` 任务降级接收旧时刻。新任务请重新下载 v3 并明确填写真实日期，不能手工修改版本标记或把时刻自动截成日期。当前限制保持4MB、500业务采集组、120列。不提供一次下载所有项的多填报Sheet文件。

## 数据保存与业务镜像

平台采集回执已使用不可变 `records JSONB`，新日期记录直接保存 `observed_on`，日值和数据集按实际日期读取；本次无需迁移平台表，也不修改历史JSON和摘要。`record_ref`、原始协议必需测量证据、物候依据及执行资格证据具有独立用途，继续保留。

如果业务系统采用交付的MySQL镜像表，需新增可空DATE `observed_on`，将旧 `observed_at` 改为可空，并约束二者恰有一个值；不要给日期记录补午夜。新建DDL和生成器已同步，存量升级参考 [SQL](collection-integration/upgrade-observed-on-20261201.sql)。此SQL未在业务数据库执行，先核对实际表结构并备份；旧记录无需回填或清空。
