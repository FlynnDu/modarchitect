# 直接业务信息与研究实施

当前合同参考 MLGrowth `MonitoringCreate`。不要求反向接通业务系统；正式调用使用原服务 Key 与企业范围，本地页面明确模拟业务请求。完整类型见 [OpenAPI](openapi.json)。

## 1. 方案保存时保留业务基础信息

业务后端：`POST /api/v1/research/design-saves`；本地工作区：`POST /api/v1/workspace/plans`。

|字段|类型与规则|
|---|---|
|name|string，1–128字符，业务对象/实施名称；研究标题仍是 definition.name|
|provider_name|string，1–128字符，业务来源；正式API须与当前企业范围相符|
|company_id|integer，正整数，沿本项目原企业约束；OpenAPI中的0不能作为有效企业默认值|
|site_id / entity_id / entity_info_id|integer，0–2^63−1；保留业务原始关联，不据此创建访问权限|

提交上述关联项时六项必须完整；历史只传 provider_name/company_id 的企业范围请求继续兼容。浏览器数字输入最大2^53−1，避免JavaScript舍入破坏ID。

完整保存 Request：[direct-design-save.request.json](direct-design-save.request.json)；完整 Response：[direct-design-save.response.json](direct-design-save.response.json)。示例来自真实隔离 API 保存。研究固定`crop_code`；实际品种属于业务地块种植周期，在实施请求中填写。业务六项信息位于`business_context`。普通研究无需先选择品种即可保存、发布和实施；准确历史版本若明确限定品种，继续核对该约束。

辅助品种目录：`GET /api/v1/model-center/crop-types/{crop_code}/varieties` → `{"crop_code":"maize","status":"available","evidence_kind":"business","items":[{"variety_no":"TW001","crop_code":"maize","name":"玉米一号"}]}`。上游为`$MODARCHITECT_MLGROWTH_URL/api/crops/varieties?crop_code=...`。查询结果不替代业务地块实际种植周期。正式环境失联返回`status=unavailable,items=[]`；显式本地模拟可返回带`engineering_simulation`说明的模拟项，不代表真实品种或WOFOST资格。

```sh
curl -X POST "$BASE/api/v1/research/design-saves" \
  -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $REQUEST_ID" \
  -H 'Content-Type: application/json' --data-binary @direct-design-save.request.json
```

200 Response：`{"design_id":"UUID","revision":1,"configuration_sha256":"sha256"}`。成功后按原发布接口发布准确修订。

## 2. 实施请求：基础信息与geometry直接传入

**POST `/api/v1/research/studies`**。Request：

```json
{
  "design_id": "22222222-2222-4222-8222-222222222222",
  "design_version_id": "11111111-1111-4111-8111-111111111111",
  "name": "春季地块研究",
  "provider_name": "biology-institute",
  "company_id": 17,
  "site_id": 101,
  "entity_id": 201,
  "entity_info_id": 301,
  "crop_variety_no": "TW001",
  "sowing_date": "2027-03-01",
  "harvest_date": "2027-10-01",
  "geometry": {"type":"Polygon","coordinates":[[[116,39],[116.01,39],[116.01,39.01],[116,39.01],[116,39]]]},
  "sampling_points": [
    {"point_ref":"P01","name":"采样点一","geometry":{"type":"Point","coordinates":[116.003,39.003]}},
    {"point_ref":"P02","name":"采样区域二","geometry":{"type":"Polygon","coordinates":[[[116.005,39.005],[116.007,39.005],[116.007,39.007],[116.005,39.007],[116.005,39.005]]]}}
  ],
  "collection_locations": [
    {"item_code":"manual_obs_maize","item_version":"2026-11-24.draft.1","point_refs":["P01","P02"],"collectors":[{"point_ref":"P01","collector_ref":"worker-01"},{"point_ref":"P02","collector_ref":"worker-02"}]}
  ]
}
```

|字段/规则|要求|
|---|---|
|design_id|必填，已保存研究方案UUID；后端核对访问范围，并读取发布版本补齐研究作物、指标、计算与采集计划|
|design_version_id|可省略；首次解析该方案当前发布版本并封存；也可显式指定本方案准确已发布版本。原请求键重试沿首次版本，不随新发布或草稿变化|
|site_id / crop_variety_no / sowing_date / harvest_date|同一业务地块种植周期的事实，均须填写。crop_variety_no为1–64字符，字母数字开头，仅字母数字及`_.-`；来自业务端周期，不由系统代选。已明确限定品种的历史研究版本仍须匹配|
|sowing_date / harvest_date|实际种植信息，收获晚于播种，跨度≤730天；用于相对日历锚点|
|研究执行范围与频率|新方案读取全局observation_windows与各项interval_days/local_time/growth_stages；旧方案继续读取各项execution_window。实施请求不接受observation_start/end、interval_days等覆盖字段|
|计划与种植周期|新方案按实际种植期展开年度窗口，与指标允许窗口及选定品种阶段求交；每个不连续有效段从首日起按频率执行。旧方案保留原绝对窗口及频率相位。无有效日期按具体指标拒绝，预览展示实际任务日期。播前/收后采集仍需准确来源合同支持|
|geometry|WGS84二维GeoJSON Geometry；Polygon或MultiPolygon，有限经纬度、闭环、非空、拓扑有效，不跨180°经线；不接受Feature代替Geometry|
|sampling_points|本次明确选中的位置，最多100个；point_ref唯一，name必填，geometry是Point/Polygon且完整位于地块内，孔洞也按实际边界判断|
|collection_locations|必填；每个已启用采集项各一条，准确item_code/item_version来自方案详情collection.categories[].items[]；不能漏项、多项、重复项或改版本|
|point_refs|该项明确选中的位置。requires_sampling_points=true时至少一处；false时必须[]，使用地块geometry；不同项可显式共用位置|
|collectors|人工项按该项每个point_ref各指定一名人员；整地块人工项用point_ref=null；自动项不传。若提供，必须完整且无重复，并与collection.bindings中的人员一致。编号1–128字符，不替代正式接口认证或历史授权范围|
|位置完整性|所有point_refs必须存在于sampling_points；每个提交位置至少被一个采集项引用。逐项生成任务，不将全部位置自动套给每个采集项|
|实际样本|株/样方另在绑定中提供sample_refs或逐日samples_by_date；位置不能自动冒充样本|

```sh
curl -X POST "$BASE/api/v1/research/studies" \
  -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $REQUEST_ID" \
  -H 'Content-Type: application/json' --data-binary @direct-study.request.json
```

201完整Response：[direct-study.response.json](direct-study.response.json)；对应完整Request：[direct-study.request.json](direct-study.request.json)。响应含study_id/design_id/design_version_id、实际种植周期crop_variety_no、collection_locations、原计划observation_start/end、business_context、完整geometry、objects、sampling_points及evidence_kind。内部引用用于科学数据配对，不能替代业务ID。示例item/version必须替换为所选方案返回值。

创建实例后沿 [采集闭环接口](API.md) 调用：GET collection-application/requirements → POST collection-application → 分页GET collection-calendar → 人工submission / 自动采集 → training-readiness / initial-training / training。requirements给出准确rule_code，bindings.variety_no须等于本次crop_variety_no，实际位置和样本必须全部覆盖。

## 3. 本地页面直接模拟

部署显式设置 `MODARCHITECT_LOCAL_BUSINESS_SIMULATION=1`，仅真实入口和对端均为私有IP/回环地址时生效，不信任转发头；默认关闭。1121预览另有本地子网限制。本地模拟使用当前workspace自己的方案和实例，不获得请求中所填企业的数据库访问权。界面标注engineering_simulation。

|方法|工作区路径|Request / Response|
|---|---|---|
|GET|`/api/v1/workspace/research-applications/access`|本地开启时authorized=true、mode=local_simulation、evidence_kind=engineering_simulation；正式环境仍沿原会话权限|
|GET|`/api/v1/workspace/research-applications/plans/{design_id}`|准确版本、definition、inspection、collection、requires_sampling_points；研究作物在definition.crop_code。显式本地模拟可附统一implementation_defaults，不绑定方案或版本；访问研究仍核对当前工作区，响应no-store。默认输入不授予实施资格|
|POST|`/api/v1/workspace/research-applications/plans/{design_id}/preview`|上述direct-study请求，body.design_id必须与路径一致；返回design_id/design_version_id、实际周期品种、逐项位置、权威规则及原计划范围；不写实例|
|POST|`/api/v1/workspace/research-applications/plans/{design_id}/collection-preview`|`{"study":完整direct-study请求,"collection":{"bindings":[],"auto_train":false}}`；bindings填实际样本/事件；返回完整展开任务的分页结果与preview_sha256；不写实例、任务或队列|
|POST|`/api/v1/workspace/research-applications/plans/{design_id}/activate`|上述任务预览请求增加preview_sha256；需Idempotency-Key；201返回study/application；摘要变化409拒绝|
|GET|`/api/v1/workspace/research-applications`|自己的实际实例列表，含business_context；不跨workspace|
|POST|`/api/v1/workspace/research-applications/studies/{study_id}/open?view=calendar`|返回单实例页面短票；view可calendar/training，服务Key不进入浏览器|

工作区写入需原Cookie与`X-Workspace-Request: 1`。网络结果未知时保留原body和键重试，修改entity_info_id等关联也属于不同请求，不能覆盖原实例。旧业务网关绑定/短票合同保留历史兼容，新本地流程不使用它们。

页面按采集项动态添加接入行：采集点编号、名称、采集人员编号、单个GeoJSON geometry；区域使用Polygon。页面合成sampling_points数组及逐项collection_locations.collectors，不要求输入整个数组，也不创建业务端采集点。人员默认取该项计划的具体collector_ref，可为本次实施更换；只有“按地块负责人”等分配规则而无具体编号时必须补填，不能拿研究负责人代替。未提供业务人员目录时直接填写实际业务人员编号。同项重复引用、跨项同引用的名称/几何冲突均拒绝；不同项可共用一致位置并分别派人。实际样株/样方编号仍按准确方法绑定，GeoJSON不替代原始样本。

本地预览从私有请求文件带入统一的业务关联、种植周期、完整地块geometry及采集点，所有研究与新发布版本共用同一组页面默认值，可直接编辑。默认输入不含原design_id/design_version_id/collection_locations；提交仍引用当前研究和版本，按当前采集项生成位置关联。所有需采集点的人工项预填统一采集点，整地块项不填点位。人员沿当前计划具体编号或留空，实际样本须补齐。用户地块信息不写入公开源码或交付样例。

## 4. 正式API：预检、任务预览、确认下达

三个接口均用服务Key及原企业范围；不需要反向调用业务系统。请求外层或query若同时声明provider_name/company_id，必须与study中的值一致。正式Key不能读取工作区模拟方案。

|方法与路径|Request|成功Response|写入|
|---|---|---|---|
|POST `/api/v1/research/studies/collection-requirements`|[完整请求](implementation-requirements.request.json)：DirectStudyStart|[完整响应](implementation-requirements.response.json)：准确版本、地块范围、人工/自动规则、逐项位置与人员|无|
|POST `/api/v1/research/studies/collection-preview?offset=0&limit=200`|[完整请求](implementation-preview.request.json)：study + collection|[完整响应](implementation-preview.response.json)：分页任务、总数及preview_sha256|无|
|POST `/api/v1/research/studies/implement`|[完整请求](implementation.request.json)：上述请求 + preview_sha256；Idempotency-Key必填|[完整响应](implementation.response.json)：201，study + application，后续沿日历接口查询|研究实例、封存实施与日历；任务/自动采集沿真实阶段和调度状态推进|

```sh
curl -X POST "$BASE/api/v1/research/studies/collection-requirements" \
  -H "X-Modarchitect-Api-Key: $KEY" -H 'Content-Type: application/json' \
  --data-binary @implementation-requirements.request.json

curl -X POST "$BASE/api/v1/research/studies/collection-preview?offset=0&limit=200" \
  -H "X-Modarchitect-Api-Key: $KEY" -H 'Content-Type: application/json' \
  --data-binary @implementation-preview.request.json

curl -X POST "$BASE/api/v1/research/studies/implement" \
  -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $REQUEST_ID" \
  -H 'Content-Type: application/json' --data-binary @implementation.request.json
```

collection.bindings逐条沿requirements中的rule_code、field_ref、variety_no绑定实际point_ref、collector_ref及sample_refs/samples_by_date；事件型任务须补明确event_dates。人员或样本未补齐，任务预览422拒绝，不自动生成样本。全部绑定规则见[采集闭环API](API.md)。

预览返回：total、manual_count、automatic_count、offset、limit、has_more、items、preview_sha256、evidence_kind、creates_records=false。offset为0–20000，limit为1–1000、默认200；分页不改变摘要。items含采集项/准确版本、指标与单位、表单/版本、业务日期、真实scheduled_at、采集点、人员、样本、阶段限制及spec_sha256。页面读全各页并核对摘要，按北京时间的实际执行日显示月历；可切换月份、筛选人工/自动，点击任务查看详情。业务日期与执行时刻分开，例如日值来源可在次日获取前一天观测。计划未设固定间隔时，仅准确来源合同为daily的自动项按每日解释，其余来源继续要求明确频率。

响应新增 `model_data_coverage`，从全量冻结事件计算，不受分页影响、不写数据库。不同采集频率允许存在，判断依据为实际构表所需的对象、业务日、品种和样本身份，不比较频率数值是否相等。

|字段|类型|规则|
|---|---|---|
|`status`|string|`covered` 计划日期覆盖；`gaps` 存在缺项；`no_samples` 无候选观测行；`unsupported` 当前尺度合同不能估算|
|`basis`|string|固定 `planned_daily_pairing`，计划预计值，非采集质量验收结果|
|`planned_rows`|integer|当前模型构表合同下的候选行数；一个样本的多指标任务不重复计行；unsupported不返回|
|`complete_rows` / `incomplete_rows`|integer|预计全部输入可配对/至少缺一项的候选行数；两者之和等于planned_rows|
|`complete_dates`|integer|至少有一条完整候选行的业务日期数，不代表独立试验单元数|
|`unscheduled_indicators`|array[string]|模型所需但没有安排事件的指标代码；仅报告指标不计入|
|`indicators`|array|本次模型指标的code/name/unit|
|`days`|array|全量业务日汇总：business_date、planned_rows、complete_rows、incomplete_rows、missing|
|`days[].missing`|array|`{"variable_code":"precipitation_daily","rows":1}` 表示该日有1条候选行缺少对应降水输入|
|`reason`|string|unsupported时的限制说明|

示例：人工每5天（1、6、11、16日）、气象每2天（1、3、5…15日）且共同起点，返回planned_rows=4、complete_rows=2、incomplete_rows=2。6日与16日分别列出缺失气象指标。当前严格构表会等待缺项补齐，不会自动丢弃这两行。日历提供“任务执行日历 / 数据覆盖日历”；数据覆盖按business_date归属，不能按次日取数的scheduled_at误判错位。

预计可配对仅在计划任务完成且质量合格时成立，不承诺真实获取成功、独立重复数、训练门槛或精度。该字段为下达前提示，本次没有新增以相同频率为前提的拒绝规则。

训练数据构建时，`use_collection_tasks=true` 的服务端人工观测按完整对象和业务日选择实际参与的已授权来源快照，再执行原来源摘要、重叠和值一致性检查。全部原始快照保留；数据集中的source_snapshot_ids仅引用实际采用的证据。直接指定观测或来源的模式继续严格拒绝冗余快照。封存内容保存于PostgreSQL `research_dataset_snapshots.content_json`，以dataset_id及content_sha256读取和校验；外部使用dataset_snapshot_id引用，不因后续补采更新旧内容。

确认提交同一study/collection及原preview_sha256；版本、计划、映射、人员、位置、样本等导致展开结果改变时409拒绝，须重新预览。旧调用未传摘要仍走完整预检以兼容；当前页面确认必须携带摘要。相同Idempotency-Key网络重试保持原请求，不换键重复下达。

source_matched只表示来源准确匹配，不表示正式审核通过。目录未批准时正式执行继续422拒绝。本地显式模拟只允许随包封存的两条马铃薯准确映射及表单指纹，证据标记engineering_simulation并随规则封存；目录仍为draft，单位、字段、来源、表单或审核状态变更均不放行，不修改正式目录。实际阶段约束仍须物候证据，不因预览而认定已达到采集阶段。

## 5. 任务、回执、数据集和MySQL

平台研究实例 `context_json`封存business_context/business_binding/geometry/sampling_points/collection_locations/crop_variety_no与准确请求摘要。任务scope由实例继承business_context、geometry、该采集项明确绑定的sampling_geometry、collector_ref和品种；单任务入口同样校验逐项范围及人员，不能借全局存在其它点越项下单。日历项、任务详情、成功录入回执、数据集读回同一关联；company/site/entity字段不进入特征或实测数值列。

MySQL沿用原45表：`mc_study_binding.study_json`保存完整研究实例；`mc_collection_task.task_json`保存完整任务；回执沿原提交表关联task_id；日历、实施、数据集各保存完整平台JSON。业务端先平台验收成功再保存镜像，不另造计划、不改尺度。不新增重复调度表。历史未携带基础信息的记录按原快照保留。

422拒绝：基础信息不完整、非法几何、越界/重复/缺少必需采样位置、计划窗口缺失、具体指标没有有效采集日期、修改执行范围、绑定品种/样本不符或录入漏项/错单位/越界。401/403/404沿原服务认证和工作区/企业隔离；409为原键内容变化或冻结身份冲突。

## 6. 统一年度观察周期与品种预计阶段

保存方案的`definition`增加如下字段。`collection_plan`各项保留原准确身份、频率、时刻、人员、阶段和启停，正式版本不能再包含`execution_window`。草稿可暂存待修改配置；混用日期语义在完整检查、发布和实施时拒绝。

```json
{
  "observation_windows": [
    {"start_month_day":"03-01","end_month_day":"05-24"},
    {"start_month_day":"07-18","end_month_day":"09-28"},
    {"start_month_day":"12-01","end_month_day":"02-28"}
  ]
}
```

|字段/规则|要求|
|---|---|
|observation_windows|1–12个窗口，全部采集项共用。MM-DD，不带年份，首尾包含；开始大于结束表示跨年，相等为一天|
|重复与重叠|含跨年重叠在完整检查/发布时422。相邻有效日期合为连续段，不重复下单|
|02-29|仅实际存在该边界日期的年份展开该窗口；不改成02-28|
|growth_stages.mode=all或未设置|在年度窗口与指标范围内执行；不要求品种参考时长|
|growth_stages.mode=selected|必须传准确template_sha256与stage_codes；实施时从品种登记回读同版本模板与阶段时长，禁止客户端自行传天数|
|品种阶段推算|从实际sowing_date累计参考天数，交集后各连续段首日执行，此后每interval_days天；阶段为预计，不替代实际物候证据|
|时刻|人工沿local_time（北京时间）；历史日值自动来源次日按local_time获取对应业务日数据，响应分别给business_date和scheduled_at|
|无交集|422，零实例、零任务写入；不能默默丢掉某个必须采集的指标|
|上游不可用|503，detail提示无法读取MLGrowth品种阶段时长。即使开启本地模拟，也不会自动编造天数|
|不匹配|作物、品种、模板摘要、阶段、天数或合计不符返回422；多生产周期缺各自起始日期时明确拒绝|
|历史版本|不含observation_windows的版本继续原规则。页面只有明确保存统一周期才删除当前草稿各项旧日期；已发布版本及实施实例不变|

后端从`$MODARCHITECT_MLGROWTH_URL/api/crops/varieties/{crop_variety_no}`读取登记，再从`/api/crops/{crop_code}/variety-template?template_version=...`读取准确模板（登记有profile_code则一并传入）。`MODARCHITECT_MLGROWTH_BUSINESS_KEY`作为`X-MLGrowth-Business-Key`服务端请求头；两项配置放API所在Nomad job，不传浏览器、不进任务快照。Worker消费已冻结范围，无需为本功能重复查询品种目录。

当前支持旧`stage_durations_days`登记，以及有明确播种/种植起点的单周期`reference_cycles`登记。多年生/再生等多个独立周期不能共用一次播种日期自动推算；需补齐周期锚点合同后开放。参考天数不构成WOFOST参数校准或模型运行资格。

requirements响应增加`variety_stage_schedule`（只在选阶段时提供），`manual_rules`和`automatic_rules`增加`execution_windows`。示例字段片段（仅说明形状）：

```json
{
  "variety_stage_schedule": {
    "crop_code":"potato", "variety_no":"example-variety",
    "basis":"variety_reference_days", "sowing_date":"2026-11-27",
    "template_version":"2026-11-26.1",
    "template_sha256":"准确模板摘要", "durations_sha256":"准确时长摘要",
    "stages":[{"code":"tuber_initiation","name":"块茎形成期","duration_days":10,"start_date":"2026-12-27","end_date":"2027-01-05"}]
  },
  "execution_windows":[{"start_date":"2026-12-27","end_date":"2027-01-05"}]
}
```

上述天数和日期仅为工程示例，执行使用MLGrowth实际登记。任务预览items可增加`expected_stages:[{"code":"tuber_initiation","name":"块茎形成期"}]`；`requires_stage_confirmation`继续表明是否需要实测阶段确认。品种时长或模板变化会改变预览摘要，确认时409要求重新预览；已成功实施后同键原请求重试使用冻结快照，不重新计算日期。

MySQL镜像沿原JSON字段保存全量新增字段；`window_start/window_end`只是包络，不得据此填补`execution_windows`之间的间隙。业务端调用原requirements→collection-preview→implement接口，不自行排程。
