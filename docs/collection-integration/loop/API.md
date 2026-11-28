# 研究实施、采集日历与首轮训练

Base：`/api/v1/research/studies/{study_id}`。认证、企业范围与原采集接口相同，见[公共约定](../API.md)。[OpenAPI](openapi.json) 可导入 Apifox；[完整实际 Request / Response](examples.md)。

历史人工任务Excel下载、预检、原子入库及自动历史补齐见[补录接口](excel-backfill.md)。全周期实施同样必须核验MLGrowth品种所属作物；错误旧绑定只能读取，不能继续执行。

## 调用顺序与职责

|顺序|平台 API / 行为|业务系统负责|
|---|---|---|
|1|保存、发布准确研究方案；创建实例，验证地块和已选采样单元|按登录企业查询授权地块；要求每块需点位的地选择具体点/GeoJSON区域；核验品种归属|
|2|requirements 返回准确规则；application 一次固定全部绑定并生成所有日历安排|提供实际品种、负责人、样本编号；成功后镜像 MySQL，禁止自行增加指标或改尺度|
|3|人工任务下达；阶段受限项先等待实测阶段证据|日历翻页拉取全部项；展示待阶段/待采/执行/失败/完成；阶段凭据来自真实观察|
|4|第三方到期后由海豚驱动，来源 Worker 取得快照；source-data 返回只读结果|查询并镜像自动结果，不提交人工数值替代自动来源|
|5|人工 submission 验证本任务全部必填字段、单位、范围、原始依赖、对象及日期；全部成功才返回回执|先保存发送意图与幂等键；成功后同一事务保存回执、原始观测和作物表；超时按原键原请求重试|
|6|达到当前完整样本及组件门槛后封存首轮数据集，海豚运行、评价并保存模型|显示等待原因、真实运行状态、训练拟合与留出表现，按平台身份镜像|

原始研究方案的创建/发布/实例接口沿用现有 OpenAPI。新的日历只实施到**尚无任务/自动采集证据的新实例**。旧实例仍可读、沿原接口执行；不会被静默接管。需使用新日历时，以同一发布版本创建新实例。

## 接口

|方法|相对路径|Request|成功 Response / 规则|
|---|---|---|---|
|GET|`/collection-application/requirements`|无|200；manual_rules、automatic_rules、objects、sampling_points、growth_stage_templates|
|POST|`/collection-application`|ActivateCollection，见下表|201；study_id、status、settings_json、dataset_id、run_id、model_id、training_json、created_at、updated_at。相同请求重放；变更返回409|
|GET|`/collection-application`|无|200；完整冻结实施；未实施404|
|GET|`/collection-calendar`|start_date/end_date必需；offset默认0；limit默认100、1–200；kind可选manual/automatic|200；items、next_offset。取到null才结束。范围≤93天，在实例起日至结束日+1之内|
|POST|`/collection-calendar/{event_id}/observed-stage`|`{"code":"tuber_formation","evidence_ref":"实际阶段证据引用"}`|200；同地块同业务日全部相关项原子确认；适用项下达，不适用项留证。拒绝未来/错版本/覆盖证据|
|GET|`/collection-calendar/{event_id}/source-data`|无|200；event_id/status/forms。未成功forms=[]；成功含snapshot_id/binding/observations/quality|
|POST|`/collection-calendar/{event_id}/retry`|`{"previous_acquisition_id":"前次UUID"}`|202；event_id、previous_acquisition_id、acquisition。只允许失败/取消；相同前次身份返回同一新尝试；结果未知先对账|
|POST|`/collection-application/advance`|无|200；恢复人工下达和训练状态。不能替代海豚自动采集时钟|
|GET|`/training-readiness`|through_date可选，须为实例内已结束业务日|200；status/message/through_date，以及blocked或rows/nodes。只读，不建运行|
|POST|`/initial-training`|无|202；完整实施摘要；未就绪run_id=null。202不代表已经训练。一个实例只产生一个首轮运行|
|GET|`/training`|无|200；name/purpose/period/application/training；存在运行后增加run/observations/results。results含metrics、training_diagnostics及计算收据|
|GET|`/collection-scheduler`|无|200；在线准确计划或unavailable/message；环境变量存在不等于实际在线|
|POST|`/viewer-sessions`|`{"access":"read"}` 或manage|200；ticket及页面入口。默认只读；仅业务后端签发，响应no-store|

### ActivateCollection

|字段|类型/必填|规则|
|---|---|---|
|auto_train|boolean；默认true|非train研究须false|
|bindings|array；必填，≤5000|每个manual rule ×地块×所需已选采样单元恰好一次；纯自动研究为[]|
|bindings[].rule_code|string|requirements原值|
|field_ref|string|已绑定地块|
|point_ref|string或null|整地块null；点/区域必须是此地块已选单元|
|variety_no|string|实际品种；同地块种植季跨规则一致，业务后端核验MLGrowth归属|
|collector_ref|string|实际负责人；若方案固定人员须一致|
|local_time|HH:mm或null|计划已定时可省略；否则必填；北京时间，不得覆盖计划时刻|
|sample_refs|array，可选，≤100|plant/quadrat的实际独立样本；本区域本身就是样方时使用其真实引用，禁止生成占位样本|
|samples_by_date|日期→array，可选，≤731日期|每次破坏性取样不同时使用；与sample_refs互斥；完整覆盖全部计划日期|
|event_dates|日期array，可选|事件型计划显式给出全部日期；固定频率计划不可另改日程|

最多20000项安排；超限在写入前拒绝。实施冻结后更改对象、日期、样本、人员须创建新实例，不覆盖已执行证据。旧单任务接口不能绕过新日历或阶段确认。

### 日历 Response 字段

|字段|规则|
|---|---|
|event_id/study_id/kind|准确平台身份；kind=manual/automatic|
|business_date|观测归属日期|
|scheduled_at/calendar_date|真实执行时刻及北京时间执行日；历史日值通常次日执行，不把次日日期当成观测日期|
|rule|准确指标、use=model/report、表单/来源合同、冻结计划与质量规则|
|object/field_ref/point_ref/sample_ref/variety_no/collector_ref|实际执行对象；人工项提供任务请求字段；自动项沿来源对象范围|
|task_id/submission|人工任务下达后有task_id；只有真实成功回执才completed|
|acquisition|自动项入队后有实际status/snapshot_ids/error；重试后表示最新尝试，旧尝试保留|
|stage_json|已确认实测阶段证据；未确认null|
|status|planned、awaiting_stage、not_applicable、pending、queued、dispatching、submitted、running、failed、uncertain、cancelled、completed|

### 数据就绪与表现

默认截止北京时间昨天；未来安排不阻塞当前训练。截止内模型用途任务都需完成或有阶段不适用证据，仅报告项不进入特征且不阻塞训练。

本轮首轮实施门槛：每个训练节点至少8条训练行、2条留出行；多元线性至少max(8,特征数+2)且满秩；Gompertz/Richards还需8个不同驱动值。该门槛只控制运行启动，不能视为独立重复数、统计功效或田间精度合格。最终仍执行准确算法校验。

`training_diagnostics[node]`提供fitted_values、holdout_values、training_metrics、holdout_metrics、baseline.metrics、training_cutoff和overfitting_assessment。按完整对象/样本身份配对；训练拟合与留出评价分别显示RMSE/R²及实际覆盖、日期、独立单元数。基线为训练目标均值。单次日期留出不能证明或排除过拟合，不给出伪“已通过过拟合检查”。

### cURL

```sh
export API='http://127.0.0.1:1121'
export STUDY='实际研究实例UUID'
export KEY='由业务后端安全注入'
export PROVIDER='业务来源'
export COMPANY_ID='实际企业ID'
export SCOPE="provider_name=$PROVIDER&company_id=$COMPANY_ID"
export BASE="$API/api/v1/research/studies/$STUDY"

curl --fail-with-body "$BASE/collection-application/requirements?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body -X POST "$BASE/collection-application?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" -H 'Content-Type: application/json' --data-binary @application-request.json
curl --fail-with-body "$BASE/collection-calendar?$SCOPE&start_date=2026-11-01&end_date=2026-11-30&offset=0&limit=200" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body -X POST "$BASE/collection-calendar/$EVENT/observed-stage?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" -H 'Content-Type: application/json' --data-binary @stage-request.json
curl --fail-with-body "$BASE/collection-calendar/$EVENT/source-data?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body -X POST "$BASE/collection-calendar/$EVENT/retry?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" -H 'Content-Type: application/json' --data-binary @retry-request.json
curl --fail-with-body -X POST "$BASE/collection-tasks/$TASK/submission?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $REQUEST_ID" -H 'Content-Type: application/json' --data-binary @submission-request.json
curl --fail-with-body "$BASE/training-readiness?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body -X POST "$BASE/initial-training?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body "$BASE/training?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
```

`EVENT/TASK/REQUEST_ID`取实际响应及已持久化幂等键；文件内容见[真实样例](examples.md)及[人工提交文档](../API.md)。历史委托认证按原公共约定增加委托头。

错误体统一`{"detail": ...}`：401未认证/会话过期；403缺授权或写保护头；404资源不在主体范围；409冻结设置/幂等冲突；422合同、必填、范围、阶段或数据质量错误；503外部授权/来源/调度不可用。失败不产生成功回执，不落部分合格观测。

### 打开平台日历页面

业务后端签发`viewer-sessions`，响应字段为`study_id/ticket/expires_in/viewer_path`。向已授权用户返回以下地址（两个参数必须URL编码）：

```text
{平台公开Base}{viewer_path}#study={study_id}&ticket={ticket}
```

浏览器POST`/api/v1/collection-workspace/sessions`，头`X-Collection-Request: 1`，body=`{"ticket":"短票"}`；200响应`{"study_id":"UUID","access":"read或manage","expires_in":3600}`并设置HttpOnly cookie。后续页面请求以`/api/v1/collection-workspace/studies/{study_id}`替换业务Base，沿同样的日历接口；写入仍需该请求头及manage权限。短票不保存到MySQL、localStorage或日志，页面立即清理URL片段。该cookie不能调用其他研究，也不授予业务API服务权限。
