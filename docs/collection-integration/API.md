# 采集表单、计划与任务 API

当前合同：v0.5.23。新写入、日期录入与按项 Excel 的完整调用链见[当前业务集成指南](../business-integration-upgrade-v0.5.23.md)。本目录历史请求/响应及验收记录保留原日期和适用范围，不表示已重新完成本轮业务联验；带 `date_results_v1` 的新冻结任务不得沿用旧时间戳载荷。

## 公共约定

```sh
export API='http://127.0.0.1:1121'
export KEY='业务服务Key'
export PROVIDER='业务来源代码'
export COMPANY_ID='1'
export SCOPE="provider_name=$PROVIDER&company_id=$COMPANY_ID"
```

|项|规则|
|---|---|
|调用方|业务后端先核验登录人、任务分配、品种归属和凭证访问权限；不得向浏览器暴露服务 Key|
|认证|`X-Modarchitect-Api-Key: $KEY`；API-Key 模式业务接口查询必须传 `provider_name/company_id`，企业范围从已登录业务身份取得|
|历史委托模式|额外传 `X-Enterprise-Delegation`；由部署配置决定，不能用用户自报企业替代委托|
|写入|`Content-Type: application/json`；未声明字段禁止，JSON 字段区分大小写|
|重试键|要求时传 `Idempotency-Key`；1–128 字符。本文统一用 UUID。相同操作准确重放，不擅自换键重建|
|日期|`YYYY-MM-DD`；首尾均包含；业务日为 Asia/Shanghai|
|时间|新最终值使用 `observed_on` 实际日期，必须在任务窗口内且不晚于北京时间今天；旧 `observed_at` 含时区协议兼容|
|空间|整地块 / 地块内指定采样单元（点或圈定区域）；`point_ref` 表示后者引用，几何不替代实测采收面积|
|测量对象|`unit_kind` 由准确指标固定。`point/plant/quadrat` 均需采样单元；plant/quadrat 另需 `sample_ref`|
|版本|保留完整 `source_binding`、表单/采集项版本、`rule_code`、`form_contract.sha256`；客户端不可改造合同|
|数据资格|`selectable_keys` 是设计可选集；`pending_review/field_missing` 不授予任务执行资格；缺来源、审核或字段时拒绝执行|

当前完整字段类型及响应模型见 [v0.5.23 OpenAPI](../business-integration-v0.5.23/openapi.json)，可直接导入 Apifox。本目录旧 `openapi.json` 与下列 JSON 请求/响应是历史基线资料，示例 UUID 必须替换为当前资源 ID；不能把旧响应字段代替当前冻结任务合同。

## 01 查询作物与生育阶段

**GET `/api/v1/model-center/crop-types`**

```sh
curl --fail-with-body -sS "$API/api/v1/model-center/crop-types" -o crops.json
```

Response 200：[crop-types.json](crop-types.json)。使用 `items[].crop_code`，不得以中文名称关联。

**GET `/api/v1/model-center/crop-types/{crop_code}/growth-stages`**

```sh
curl --fail-with-body -sS "$API/api/v1/model-center/crop-types/maize/growth-stages" -o stages.json
```

|Response 字段|规则|
|---|---|
|crop_code|与第一步所选作物相同|
|status|`approved / pending_evidence / unavailable`；只有 approved 可采用阶段子集|
|template_version / template_sha256|作物模板准确版本和摘要，选择子集时保留摘要|
|items[]|`code/name/bbch_code`，可含 `kind/basis/source_ref/applicability`|
|potato_tuber_formation_codes|仅马铃薯按已采用规程给出的可采块茎阶段代码|

完整响应：[玉米](examples/maize-growth-stages-response.json)、[马铃薯](examples/potato-growth-stages-response.json)、[甜菜](examples/sugarbeet-growth-stages-response.json)、[番茄](examples/tomato-growth-stages-response.json)；状态和版本以实时接口为准。

作物模板给出阶段集合；品种参考天数不等于实际物候。任务选择阶段时必须给该地块、该日真实观察的证据引用，不按天数自动猜阶段。

## 02 查询采集表单目录

**GET `/api/v1/model-center/collection-items?crop_code=maize`**

```sh
curl --fail-with-body -sS "$API/api/v1/model-center/collection-items?crop_code=maize" -o items.json
```

Response 200：完整结构 [collection-items.json](collection-items.json)（该附件为不筛作物的全目录）。

|字段|规则|
|---|---|
|items[]|采集项首层，不是一指标一任务|
|item_code / item_version|准确采集项身份|
|collection_kind|manual / weather / soil / satellite|
|is_automatic|仅第三方为 true；不表示调度已接通|
|crop_code|人工作物范围；通用第三方可空|
|form_code / form_version|真实表单身份|
|state|draft / published|
|indicators[]|field_code/name/unit_code/unit_label/observation_scales/read_only/validation_schema/standard_status/standards|
|standards[]|准确 key、测量对象、采样单元要求、方法、有效范围和当前采用资格|
|form_validation_rules[]|条件必填和配对检查|

该接口是指标目录。完整作物表单含面积/证据等支持字段，见 [forms.json](forms.json)；任务界面只按该任务 `rule.form_contract` 展开本次必填闭包，不强迫填全部表单字段。

**GET `/api/v1/model-center/crop-types/{crop_code}/collection-indicators`**

```sh
curl --fail-with-body -sS "$API/api/v1/model-center/crop-types/maize/collection-indicators"
```

Response 200：[玉米完整响应](examples/maize-collection-indicators-response.json)，字段为 crop_code、keys、selectable_keys。keys 含历史；新研究采用 selectable_keys。29 作物实际关系见 [indicator-bindings.json](indicator-bindings.json)。

**GET `/api/v1/model-center/research-inputs`**

```sh
curl --fail-with-body -sS "$API/api/v1/model-center/research-inputs" -o inputs.json
```

Response 200：[research-inputs.json](research-inputs.json)。`items[]` 包含 key、category、variable、unit_kind、requires_sampling_points、selectable、status、source.binding、source.method、source.selection_schema；`selection_schema.required/properties` 定义第三方必选属性及枚举。新方案只采用 selectable=true 项；准确 source.binding 由当前选择生成后完整保留。

## 03 按研究指标解析采集项

**POST `/api/v1/model-center/collection-items/resolve`**

```sh
curl --fail-with-body -sS -X POST "$API/api/v1/model-center/collection-items/resolve" \
  -H 'Content-Type: application/json' --data-binary @resolve-request.json
```

Request：

```json
{
  "crop_code": "maize",
  "indicators": [
    {"key": "sampling_indicator:canopy_cover@1.1.0"},
    {"key": "sampling_indicator:lai@1.1.0"}
  ]
}
```

|Request 字段|必填|规则|
|---|---|---|
|crop_code|是|所选作物|
|indicators|是|1–100 项|
|indicators[].key|是|准确版本 key|
|selectors / source_binding|条件|二者按来源一致选择，不得冲突；已保存方案用准确 source_binding。新选择参考 research-inputs 的 selection_schema|

Response 200：`categories[]`、`unresolved[]`、`source_categories[]`。完整命中项见 [indicator-bindings.json](indicator-bindings.json)。

|Response 字段|规则|
|---|---|
|categories[].items[]|本次命中的采集项，不含未选字段|
|items[].requires_sampling_points|只根据本次指标，true 时实施实例逐地块选择采样单元|
|items[].indicators[]|key/code/name/unit/unit_kind/source_binding/field_code/mapping_kind/planning_status/source_channel_available|
|unresolved[].reason|unknown_indicator / unsupported_category / conflicting_source_selectors / missing_source_selectors / invalid_source_selectors / source_binding_changed / no_mapping_for_crop / no_exact_mapping / ambiguous_mapping|
|unresolved[].missing_selectors|缺少的来源属性，不能擅自用上传数值代替|

200 可能包含 unresolved；不等于全部成功。卫星 `spatial_aggregation`、土壤 `depth/statistic` 必须按准确来源填写。附件关系选择了合同内首个合法枚举用于盘点，不是全系统默认取数配置。

## 04 保存采集计划配置

采样配置属于研究方案 `collection_plan[]`，随既有研究配置接口保存/发布；没有独立“修改冻结计划”的 PUT 接口。本对接从已发布的 `design_version_id` 开始实施。字段合同：

```json
{
  "item_code": "manual_obs_maize",
  "item_version": "从resolve返回读取",
  "enabled": true,
  "interval_days": 3,
  "local_time": null,
  "completion_window": {"duration_days": 3},
  "assignment": "specified_collector",
  "collector_ref": "428",
  "growth_stages": {"mode": "all"}
}
```

|字段|规则|
|---|---|
|item_code/item_version|必须等于本研究所选指标 resolve 的准确采集项集合；禁用项仍保留|
|interval_days|新人工项必填严格整数 1–366；逐项固定间隔，不再显示 frequency_mode 选择；新保存拒绝 event/inherit|
|local_time|新全天人工项为 null；旧无完成窗口的 HH:mm 配置保留原含义，不自动改写|
|completion_window|新全天人工项使用对象；duration_days 为空表示当天，非空严格整数且不大于 interval_days；自动来源禁止提供|
|assignment/collector_ref|启用人工项直接指定人员，发送 specified_collector 和非空字符串ID；停用且无人员时发送 field_manager/null；不展示模式选择，旧枚举保留兼容|
|execution_window|可空；非空 start_date≤end_date；冻结规则采用它与实例/种植季的交集，并对齐频率|
|growth_stages|all 或 selected；selected 必须提供 template_sha256 和1–100个唯一 stage_codes|

新计划使用 `collection_timing:{"version":"2.0"}` 和共享 `observation_windows`，不携带全局 manual_interval_days；单项可以先编辑，不要求先保存共同周期。停用项可清空人员，重新启用恢复必填，但停用仍须通过间隔/持续天数校验。旧策略/旧时间/旧分配字段不在读取时迁移；方案人员只是默认值，直接业务实施按 `collection_locations[].collectors` 的具体位置人员及授权冻结，不能凭人员ID取得权限。详见[完整配置与历史兼容](../manual-collection-completion-window-20261201.md)。

阶段子集：

```json
{"mode":"selected","template_sha256":"当前作物阶段目录64位摘要","stage_codes":["实际可选阶段代码"]}
```

马铃薯块茎干物质不能采用播种期或无限制 all；必须采用已审核、允许形成块茎的阶段子集，任务携带实测阶段证据。

## 05 将已发布研究实施到实际对象

**POST `/api/v1/research/studies`**，Idempotency-Key 必填。

```sh
jq --arg v "$DESIGN_VERSION_ID" '.design_version_id=$v' examples/study-request.json > study-request.json
curl --fail-with-body -sS -X POST "$API/api/v1/research/studies?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $STUDY_REQUEST_ID" \
  -H 'Content-Type: application/json' --data-binary @study-request.json -o study.json
export STUDY_ID=$(jq -r .study_id study.json)
```

Request：[完整示例](examples/study-request.json)。Response 201：[完整示例](examples/study-response.json)。

|Request 字段|规则|
|---|---|
|design_version_id|已发布固定版本 UUID|
|observation_start/end|实例研究日期，首尾包含；结束−开始为0–730天，且在授权种植季内|
|fields.selection|geometry、crop_code、season_start、season_end；检索已有授权地块，不创建地块或授权|
|fields.field_refs|1–100个唯一真实地块引用|
|point_refs|最多1000个真实采样单元引用；需要时逐地块至少一个，不能仅覆盖其中一块|

Response：study_id/design_version_id/observation_start/observation_end/objects/sampling_points。sampling_points 可附可信业务端返回的 geometry。平台重新查询业务授权，不接受客户端伪造采样单元几何。品种在任务中固定，由业务端核验作物/种植季归属。

业务端需提供的反向授权 Request/Response 见 [地块与采样单元授权合同](business-field-gateway.md)。

**GET `/api/v1/research/studies/{study_id}`**

```sh
curl --fail-with-body -sS "$API/api/v1/research/studies/$STUDY_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
```

Response 200 同实例结构。当前地块、单元或授权证据变化时，新下单/录入/运行会重新核验。

## 06 确认并冻结人工采集计划

**POST `/api/v1/research/studies/{study_id}/collection-plan`**，无请求体，无 Idempotency-Key。

```sh
curl --fail-with-body -sS -X POST "$API/api/v1/research/studies/$STUDY_ID/collection-plan?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -o plan.json
```

Response 200：[完整冻结计划](examples/plan-response.json)。重复调用回读首次冻结计划，不重写版本。

|Response 字段|规则|
|---|---|
|study_id/design_id/design_version_id/created_at|完整来源身份|
|rules[]|同表单、测量对象、日历及用途归组；一个采集项可产生多条规则|
|rule_code|下发任务必须原样使用|
|item_code/item_version/form_code/form_version|准确采集与表单版本|
|unit_kind|固定测量对象|
|window_start/window_end/interval_days|实际可执行日期及频率，任务日必须落在该日历|
|entry_protocol|新冻结全天人工规则为 date_results_v1，只接受显式最终值协议和 observed_on；无字段历史规则保持原协议，客户端不能补字段|
|growth_stages|存在时任务需 growth_stage 实测证据|
|indicators[]|本次要求的指标、来源、单位、规程和单字段校验|
|form_contract.fields|保留的历史原始测量合同；当前录入采用任务响应entry_form，不展开未选原始依赖|
|form_contract.calculations|由平台计算的只读字段，客户端不得提交|
|form_contract.validation_rules/sha256|冻结跨字段规则与摘要|

人工任务只冻结来源 manual；weather/soil/satellite 走第11节。没有人工指标时不调用该确认接口。

例如冠层覆盖度为 point、地上生物量为 quadrat，同一作物表单会产生不同规则任务；业务端可在同一采集页面展示两条待办，但必须分别提交。缺任一必需模型任务，整体数据集不能封存，不能以一条 completed 代表整个计划完成。

**GET 同路径**：无请求体，200同结构；未确认返回404。

```sh
curl --fail-with-body -sS "$API/api/v1/research/studies/$STUDY_ID/collection-plan?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
```

## 07 下发某日采集任务

**POST `/api/v1/research/studies/{study_id}/collection-tasks`**，无 Idempotency-Key。

Request：[完整示例](examples/task-request.json)。Response 201：[完整示例](examples/task-response.json)。

```sh
jq --arg r "$(jq -r '.rules[0].rule_code' plan.json)" '.rule_code=$r' examples/task-request.json > task-request.json
curl --fail-with-body -sS -X POST "$API/api/v1/research/studies/$STUDY_ID/collection-tasks?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -H 'Content-Type: application/json' \
  --data-binary @task-request.json -o task.json
export TASK_ID=$(jq -r .task_id task.json)
```

|Request 字段|必填|规则|
|---|---|---|
|rule_code|是|本实例冻结规则|
|field_ref|是|本实例授权地块|
|point_ref|条件|point/plant/quadrat 必填，且属于该地块已选单元；field_season 禁止提供|
|sample_ref|条件|plant/quadrat 必填；样方本身就是选定区域时等于 point_ref，区域内独立子样使用自己的真实编号；point/field_season 禁止额外提供|
|variety_no|是|真实业务品种编号；本任务后续不可替换|
|business_date|是|冻结范围及频率允许的日期|
|growth_stage|条件|规则有阶段子集时必填 `{"code":"允许代码","evidence_ref":"实测阶段记录引用"}`|

Response：task_id/study_id/business_date/object/point_ref/可选sample_ref/variety_no/rule/entry_form/status/submission，阶段存在时附 growth_stage。pending 表示未验收；completed 必须有 submission。

同实例、规则、对象、单元、样本和日期自动去重；重复201返回原任务。相同身份换品种/阶段等冻结作用域返回409。

## 08 查询任务

**GET `/api/v1/research/studies/{study_id}/collection-tasks/{task_id}`**

```sh
curl --fail-with-body -sS "$API/api/v1/research/studies/$STUDY_ID/collection-tasks/$TASK_ID?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -o task.json
```

Response 200 同第07节任务结构。完成时 submission 为 `{"submission_id":"UUID","submitted_at":"含时区时间"}`。目前没有任务列表/分页或修改冻结任务接口；业务端保存 task_id 关联待办。

## 09 提交采集并验收入库

**POST `/api/v1/research/studies/{study_id}/collection-tasks/{task_id}/submission`**，Idempotency-Key 必填。

当前最终值协议：传`entry_format: "indicator_results_v1"`，严格按任务响应`entry_form.fields`提交全部指标值；无需原始称重、面积及代表样编号，除非它们本身就是任务选中的指标。新记录使用`observed_on: "2026-11-12"`，不传`observed_at`或`evidence_refs`；`context`通常省略。任务 `rule.entry_protocol="date_results_v1"` 时，完整改用旧时刻载荷也会422，不能省略entry_format或降级为legacy_raw_v1。无标记历史规则（包括已有completion_window）继续原协议和回执摘要。方法/换算参考见`entry_form.fields.<code>.guidance`。多采样单元及按项补录见[当前对接说明](../collection-entry-and-item-import.md)。

下列存量示例仅用于**无新协议标记的历史任务**，为`legacy_raw_v1`兼容协议；单任务请求省略entry_format仍按旧协议解释，因此不适用于date_results_v1任务。新调用方必须显式传最终值协议，不能依据历史目录read_only自行增加或移除任务字段。联合表单和新Excel默认最终值，见[当前录入协议](loop/excel-backfill.md)。

```sh
curl --fail-with-body -sS -X POST "$API/api/v1/research/studies/$STUDY_ID/collection-tasks/$TASK_ID/submission?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $SUBMIT_REQUEST_ID" \
  -H 'Content-Type: application/json' --data-binary @examples/submission-request.json -o receipt.json
```

Request：

```json
{
  "object":{"field_ref":"field-a","crop_code":"maize","season_ref":"season"},
  "point_ref":"field-a-point",
  "variety_no":"maize-demo-variety",
  "observations":[{
    "record_ref":"business-maize-record-01",
    "observed_at":"2025-04-01T09:30:00+08:00",
    "evidence_refs":["business-maize-evidence-01"],
    "measurements":{
      "canopy_cover_point":{"value":0.6,"unit":"fraction"},
      "lai_point":{"value":2.4,"unit":"m2_m2"}
    }
  }]
}
```

|Request 字段|规则|
|---|---|
|object/point_ref/sample_ref/variety_no|与任务冻结范围准确相同；有 sample_ref 的任务必须原样提交|
|observations|1–200条；每条必须独立完整，禁止两条各填一半拼成一条|
|record_ref|1–2000字符且非空白；本批唯一|
|observed_at|含时区，非未来，按北京时间属于任务日|
|evidence_refs|最多20个非空引用；方法 evidence_required=true 时至少一个|
|measurements|1–100字段；key 为原始表单字段，不能使用变量名猜字段|
|measurements.*.value|有限 JSON 数值；禁止 null、布尔、数值字符串、NaN/Infinity；整数控件按其冻结schema验证|
|measurements.*.unit|与 form_contract.fields 中单位完全相同，不隐式转换|
|context|可选对象，最多100项；文本、样品编号、日期等无科学单位的必填支持字段放这里，不放 measurements|

**字段集合规则**：

```text
expected = keys(rule.form_contract.fields) - keys(rule.form_contract.calculations)
numeric  = expected 中 unit != null 的字段
textual  = expected - numeric
keys(measurements) 必须等于 numeric
keys(context)      必须等于 textual
```

旧原始协议按同一记录的鲜干重、面积及编号换算并执行相应约束；最终值协议直接保存已测定/核算结果，只执行本次指标及任务范围校验。未知科学阈值不编造。引用字段仅保存文本，不核验附件存在或内容真实性。最终值回执records增加entry_format与entry_contract_sha256，旧回执不重写。

Response 200：[完整回执](examples/submission-response.json)。

```json
{"submission_id":"01a2187f-55c3-7a06-b499-9861513405be","task_id":"01a2187f-551b-7257-823e-59dd55965967","accepted_records":1,"status":"completed"}
```

缺 LAI 的 Response 422：

```json
{"detail":"Collection form raw fields differ; missing: lai_point; unexpected: "}
```

任何记录失败：整批不产生成功回执，任务仍 pending，不能进入已验收日值。失败后补齐可重试；首次未入库的请求键未被占用。成功后同键同规范化记录复用原回执；换键或换有效内容返回409，禁止覆盖。

业务落库顺序：先在 `mc_submission_attempt` 保存原请求/键和 pending → 调平台验收 → 成功后在业务事务写 receipt、observation、对应作物表并将 attempt 记 saved；失败只记 rejected。超时保留 pending，先查任务再按原键原正文重放。业务事务失败时恢复原回执关联，禁止重建另一任务。

## 10 读取验收数据并封存数据集

**GET `/api/v1/research/studies/{study_id}/collection-data`**

可选 `start_date/end_date` 必须在实例日期范围内。

```sh
curl --fail-with-body -sS "$API/api/v1/research/studies/$STUDY_ID/collection-data?$SCOPE&start_date=2025-04-01&end_date=2025-04-10" \
  -H "X-Modarchitect-Api-Key: $KEY" -o daily.json
```

Response 200：[完整日值](examples/daily-response.json)。

|字段|规则|
|---|---|
|daily[]|object/point_ref/可选sample_ref/unit_kind/variety_no/business_date/variable_code/unit/value/aggregation/record_refs/submission_ids|
|report_summaries[]|仅报告项汇总，保留来源和样本身份，不进入模型特征/标签|
|issues[]|同日重复但未确定聚合等问题，不填补、不擅自取均值|
|missing_report_indicators[]|报告项缺测清单|

**POST `/api/v1/research/studies/{study_id}/datasets`**

```sh
curl --fail-with-body -sS -X POST "$API/api/v1/research/studies/$STUDY_ID/datasets?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -H 'Content-Type: application/json' \
  --data '{"source_snapshot_ids":[],"data_kind":"user_supplied","use_collection_tasks":true}' -o dataset.json
```

混合第三方时 source_snapshot_ids 填同实例已成功采集的快照 UUID。禁止同时上传 observations 或设置 synthetic 冒充任务数据。

Response 200：`{"dataset_snapshot_id":"UUID"}`。当前窗口内已下发的必需模型任务有任意待验收时422；仅报告任务缺失提示。完整性检查只覆盖查询快照可见的已下发任务，业务端仍须按实际计划下齐任务，不能把尚未下发对象当成已完成。

**GET `/api/v1/research/studies/{study_id}/datasets/{dataset_id}`**

```sh
export DATASET_ID=$(jq -r .dataset_snapshot_id dataset.json)
curl --fail-with-body -sS "$API/api/v1/research/studies/$STUDY_ID/datasets/$DATASET_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
```

Response 200：[完整快照](examples/dataset-detail-response.json)。观察记录、回执及来源快照均固定。按准确对象、日期、品种、单元和样本配对，不跨点补标签。point与quadrat双目标只有样方就是同一选定单元时配对；整地块标签不得复制成多个单元标签。

## 11 第三方采集

自动来源字段、单位及当前采用资格见 [第三方表单字典](third-party-fields.md)。数值由平台来源快照持久化，业务 MySQL 保存快照引用及状态，不通过人工表单再次提交这些数值。

**POST `/api/v1/research/studies/{study_id}/input-acquisitions`**，Idempotency-Key 必填。

```sh
curl --fail-with-body -sS -X POST "$API/api/v1/research/studies/$STUDY_ID/input-acquisitions?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $ACQUISITION_REQUEST_ID" \
  -H 'Content-Type: application/json' \
  --data '{"object":{"field_ref":"field-a","crop_code":"maize","season_ref":"season"},"requirements":["precipitation_daily"],"start_date":"2025-04-01","end_date":"2025-04-10"}'
```

requirements 是已发布方案中 collection_requirements 的 **code**，不是 catalog key；最多256个唯一代码，空列表采用方案全部第三方需求。单次范围含首尾为1–366天，须满足实例、准确来源及该采集项执行窗口。参考位置/geometry 从可信实例绑定，不在此伪造。

Response 202：`{"acquisition_id":"UUID","status":"queued","snapshot_ids":[],"error":null}`。重复准确请求返回同一采集当前状态；新登记 queued 不等于真实取数成功。

**GET `/api/v1/research/studies/{study_id}/input-acquisitions/{acquisition_id}`**

```sh
curl --fail-with-body -sS "$API/api/v1/research/studies/$STUDY_ID/input-acquisitions/$ACQUISITION_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
```

Response 200：`{"acquisition_id":"UUID","status":"queued","snapshot_ids":[],"error":null}`。状态为 queued/dispatching/submitted/running/succeeded/failed/uncertain/cancelled；只有实际成功快照可用于构表。第三方来源属性与单位见 research-inputs.json。NDVI 为已登记自动卫星指标，B04/B08 是内部取数变量；约60m×60m参考窗口不能称整地块均值或点位实测。

## 错误处理

|HTTP|含义|业务处理|
|---|---|---|
|401|Key/委托无效|修复服务认证|
|403/404|无权限或资源不可见/不存在|不跨企业回退查询|
|409|幂等、已验收或冻结作用域冲突|回读已有资源，不覆盖|
|413|请求超限|缩小批量|
|422|字段、来源、对象、日期、阶段、单位、质量或数据就绪错误|显示 detail/可选issues，补正后按对应重试规则提交|
|503|目录、数据库、授权/来源等依赖不可用|保留原请求，恢复后重试，不标成功|

错误响应为 `{"detail":"说明"}`，合同解析还可能有 `issues[]`；保留原结构与字段路径。未提供的业务在线表单、真实品种核验和生产调度仍需外部项目联验。
