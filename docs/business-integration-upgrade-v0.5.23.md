# 业务系统 v0.5.23 集成指南

2026-12-02，Asia/Shanghai。本文是本会话功能的当前接入入口，保留原业务 API 01—26 编号；本页新增编号 U01—U24 只用于说明，不替换原编号。适用业务后端、独立设计器前端和联调人员。

**采用版本：0.5.23。** 此文描述随代码交付的合同；生产是否已切换及准确提交、Worker/Dispatcher/数据库版本，以本次发布验收记录为准，不能用本文生成日期代替线上核验。完整可导入规范为 [openapi.json](business-integration-v0.5.23/openapi.json)，实际路径数、方法数、安装包版本和生成时刻在 [validation.json](business-integration-v0.5.23/validation.json)。不要导入旧采集包里的局部 OpenAPI 代替它。

## 1. 本次必须同步的变化

| 环节 | 当前合同与前端动作 | 历史边界 |
| --- | --- | --- |
| 人工频率 | 每项填写 `interval_days`，移除统一间隔和频率模式下拉 | `inherit/event` 只读兼容，不可作为新保存输入 |
| 全天窗口 | 每项 `completion_window:{duration_days:null或整数}`；1—366且不超过间隔 | 不读时自动补字段；旧定时规则和旧任务不迁移 |
| 采集人员 | 启用人工项直接选人员；保存 `assignment:"specified_collector"` 与 `collector_ref` | 不能只删除 assignment；自动项不增加人工人员 |
| 实际日期 | 新冻结 `entry_protocol=date_results_v1` 只收最终值与严格 `observed_on` | 无标记旧任务继续原时刻/原始测量协议；不是由窗口字段猜协议 |
| 日历选点 | `/form.sampling_options` 跨分页提供合法点/子样候选；切换 event_id 重新取表单 | 不把上一点输入拷到下一点，已完成点只读 |
| Excel | 先选准确采集项，四元组下载v3；上传按文件合同识别 | v1/v2仅保留无新标记历史任务；不允许新任务降级 |
| 流程图 | `inspection.flow_presentation` 提供平台标题与接入说明 | 不改计算DAG，不删除旧方案重建；业务JS需接一次新附件 |
| 算法原理 | 方法目录和 inspection 共用 `presentation` | 示意图不是本次结果；缺字段降级，不开放未接通执行能力 |
| 追溯 | 实施冻结方案、真实运行方案、数据集、人工回执与来源证据均可按准确ID查 | 原始JSON及摘要不重写；联合训练实际方案以run/plan为准 |

旧 v0.5.22 指南和 ZIP 保留历史；其中统一间隔、继承模式、固定人工时刻和“标题只在JS”的示例不可用于本版本新写入。具体全天与日期协议见 [采集配置](manual-collection-completion-window-20261201.md) 和 [录入与补录](collection-entry-and-item-import.md)。

## 2. 调用准备、身份与成功回执

业务浏览器调用自己的 BFF；BFF从登录态取得企业范围，注入服务Key。下列 cURL 在受信后端执行。环境变量由配置或上一接口成功回执提供，不使用示例UUID访问生产。

```sh
API='https://api.sumfen.com/modarchitect'
# KEY/PROVIDER/COMPANY_ID 从业务后端安全配置/登录态取得，不写入文件、URL或日志。
SCOPE="provider_name=$PROVIDER&company_id=$COMPANY_ID"
R="$API/api/v1/research"
E='docs/business-integration-v0.5.23/examples'
```

`KEY` 不进普通网页存储。历史委托环境按原鉴权合同附委托头，不由客户端切换模式。JSON业务公司ID仍为严格正整数；只有 business-session 兑换另支持十进制字符串。超出JavaScript安全整数由BFF精确序列化。

| 身份 | 从哪里取得及作用 |
| --- | --- |
| template_id + sha256；component.code + revision | 目录准确版本，缓存不能只按中文名 |
| design_id / draft_id / revision | 保存回执和草稿详情；更新带expected_revision |
| design_version_id | 发布响应；实施及历史模型固定引用 |
| study_id | implement成功响应study；不是设计方案ID |
| event_id / collection_group_id / task_id | 日历、表单及成员；不同点/子样不合并身份 |
| submission_id / snapshot_id | 人工验收与来源快照成功回执 |
| dataset_snapshot_id / run_id / model_id | 不可变数据集、准确运行、可复用模型，各自独立 |

需要 `Idempotency-Key` 的写入先在业务库保存原请求与键。未知结果用原正文、原键重试；修改正文不复用旧键。200/201后再镜像成功状态；202只表示受理。401/403处理身份/权限，404表示当前范围不可见，409表示版本/重复意图冲突，422显示`detail`和`issues`准确路径，503表示依赖未就绪。不要统一转成200或自动重建研究。各接口状态码同时列于[操作索引](business-integration-v0.5.23/operations.json)。

## 3. U01—U06：目录、方案保存与发布

先读准确模板、作物、指标和方法；采用新指标后按采集目录 resolve 确认准确项。模板可设计、来源通道可用、实际资料就绪和可执行分别判断，不能以目录数量放行。

```sh
# U01：目录/准确模板；模板历史回读可增加 sha256 查询参数。
curl --fail-with-body "$R/study-templates/soil-weather-lai" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body "$API/api/v1/model-center/crop-types"
curl --fail-with-body "$API/api/v1/model-center/research-inputs"
curl --fail-with-body "$API/api/v1/model-center/research-methods?template_id=$TEMPLATE_ID&template_sha256=$TEMPLATE_SHA"
curl --fail-with-body "$API/api/v1/model-center/collection-items/resolve" \
  -H 'Content-Type: application/json' --data-binary "@$E/resolve.request.json"
# U02：只读检查当前定义，正文直接是definition，无外层包装。
curl --fail-with-body "$R/definitions/inspect" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/definition.json"
# U03：生成配置/检查完整配置。示例configuration已由当前draft_file生成。
curl --fail-with-body "$R/configurations/draft" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/definition.json"
curl --fail-with-body "$R/configurations/check" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/configuration.json"
# U04：正式保存。先替换示例企业范围和业务人员；正文完整，不是片段。
curl --fail-with-body "$R/design-saves" -H "X-Modarchitect-Api-Key: $KEY" \
  -H "Idempotency-Key: $SAVE_KEY" -H 'Content-Type: application/json' --data-binary "@$E/design-save.request.json"
# U05：DESIGN_ID来自成功回执，保存后回读，不继续用保存前内存副本。
curl --fail-with-body "$R/design-drafts/$DESIGN_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
# U06：expected_revision取U05当前值；发布后要编辑先开新草稿，后一个请求无正文。
curl --fail-with-body "$R/design-drafts/$DESIGN_ID/publish?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/publish.request.json"
curl --fail-with-body -X POST "$R/design-versions/$VERSION_ID/drafts?$SCOPE" \
  -H "X-Modarchitect-Api-Key: $KEY" -H "Idempotency-Key: $DRAFT_KEY"
```

Request：U04的`configuration`为完整文件，企业范围成对提供；更新必须同时有`design_id/expected_revision`。外层业务六项一旦采用，必须完整且与鉴权范围一致。U06版本名按原合同；不能拿旧revision覆盖并发保存。

Response：检查返回配置/操作/执行三类结果，执行常为`not_checked`，不代表可训练。U04返回`design_id/revision/configuration_sha256`；U05返回`configuration.definition`及`inspection`；发布返回准确版本ID。开新草稿后重新GET详情再编辑。已发布配置拒绝直接修改，旧版本只读。

### 人工项必须保存的字段

以下是definition字段节选，完整可检查正文在附件；不单独提交片段。

```json
{
  "collection_timing":{"version":"2.0"},
  "observation_windows":[{"start_month_day":"04-01","end_month_day":"09-30"}],
  "collection_plan":[{
    "item_code":"manual_obs_maize","item_version":"2026-11-24.draft.1","enabled":true,
    "interval_days":3,"local_time":null,"completion_window":{"duration_days":3},
    "assignment":"specified_collector","collector_ref":"example-collector"
  }]
}
```

| 字段 | 类型/新写入规则 | 前端/业务保存 |
| --- | --- | --- |
| interval_days | 人工项必填严格整数1—366 | 不接受字符串、浮点、bool、0；各项独立 |
| completion_window | 新全天显式给对象；duration_days可缺省或null | 留空按1天；填值严格1—366且≤interval_days；不自动裁剪 |
| frequency_mode | 新载荷省略；固定interval旧值兼容 | 拒绝event/inherit及缺间隔；停用项同样校验 |
| local_time | 新全天null/省略 | 移除人工时刻控件，不能与completion_window并用 |
| assignment/collector_ref | 启用人工项指定人员 | 非空trim字符串，人员最终受实施范围校验；省略assignment会落旧默认并可能422 |
| 停用人工项 | 可没有人员 | 空人员保存field_manager/null；有人员保持specified_collector；重新启用必填 |
| 自动项 | 保留准确来源的日值/静态安排 | 不复制人工间隔/完成窗/采集人员；不另写业务cron |

共享观察周期仍保存，单项编辑不要求先保存共享周期。频率锚点、阶段过滤与窗口截断由平台处理。间隔3天、10-11开始、持续3天时窗口10-11—13，下一轮10-14；持续4天返回422且无新草稿/回执。已有旧模式、旧重叠窗口及已下达任务不在读取时改写。准确历史幂等回放与新修改请求分别判断；不要靠重新创建旧载荷绕过新规则。

未填人员可保留未完成草稿；界面确认启用人工项时要求选择人员。API保留历史assignment字段不代表已经确定人员或拥有录入权限，实际下达仍必须满足完整位置人员绑定。

## 4. U07—U09：准确版本预检、日历预览、一次实施

Request文件里的UUID、品种、地块GeoJSON、采样位置、人员是明确示意，必须替换为业务事实及前一步返回值。作物来自方案，真实品种/播种收获日期属于实施；不要给每份研究默认示例品种。

```sh
# U07：完整DirectStudyStart。所有启用项各一条collection_locations。
curl --fail-with-body "$R/studies/collection-requirements?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/study.request.json"
# U08：按U07规则、对象、位置生成collection.bindings，不猜rule_code/field_ref。
curl --fail-with-body "$R/studies/collection-preview?$SCOPE&offset=0&limit=200" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/preview.request.json"
# U09：沿用同一study/collection，填U08的preview_sha256，原意图原键。
curl --fail-with-body "$R/studies/implement?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H "Idempotency-Key: $IMPLEMENT_KEY" -H 'Content-Type: application/json' --data-binary "@$E/implement.request.json"
```

U07 200返回`manual_rules/automatic_rules/objects/collection_locations/business_binding`；U08 200返回任务列表、分页和`preview_sha256`。不只展示第一页；多日任务跨月仍按同一event显示。`sampling_dates_flexible/date_note`表示覆盖只是计划日估计，实际配对以真实日期为准。U09 201返回`study`与冻结`application`，登记study/version及所有原回执。422无交集/越界/错误人员等拒绝，409说明预览或意图冲突，503不能假装实施完成。

人工规则每个所需位置都绑定；plant/quadrat独立子样用真实`sample_refs`或`samples_by_date`，不能凭同点合并。`collection_locations[].collectors`是实施具体位置的人员，方案collector只是默认值。新全天bindings不传`local_time/event_dates`，也不覆盖方案频率。自动整地块项`point_refs=[]`且无collectors。所有这些仍由服务端按原授权和准确来源验收。

## 5. U10—U13：日历、不同采集点与日期录入

```sh
S="$R/studies/$STUDY_ID"
# U10：START/END为YYYY-MM-DD，继续读取后续分页。
curl --fail-with-body "$S/collection-calendar?$SCOPE&start_date=$START&end_date=$END&offset=0&limit=200" -H "X-Modarchitect-Api-Key: $KEY"
# U11：点候选来自该表单响应，不从当前月缓存猜测。
curl --fail-with-body "$S/collection-calendar/$EVENT_ID/form?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
# U12：准确待填成员event_ids来自U11；提交成功后再刷新日历。
curl --fail-with-body "$S/collection-calendar/$EVENT_ID/submission?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H "Idempotency-Key: $ENTRY_KEY" -H 'Content-Type: application/json' --data-binary "@$E/group-submission.request.json"
# U13：自动来源只读，不用人工表单代填第三方数据。
curl --fail-with-body "$S/collection-calendar/$EVENT_ID/source-data?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
```

U11 200字段：`event_ids/collection_group_id/form/members/entry_format/can_submit/sampling_options`。实际字段以冻结表单为准，读取单位/范围/必填/质量规则，不用全目录列当必填。sampling_options包含准确事件、组、点、子样、品种、人员及状态；同项同版本同计划日同窗口同地块候选跨分页取全。换点重新GET新event表单，清空旧值；有脏输入先确认放弃；保存期间禁切换/关闭；迟到响应不能回填新点。已完成组只读，部分完成只录剩余成员。旧API缺候选时只展示当前点。

U12完整示例为最终值协议：`entry_format=indicator_results_v1`、`event_ids`、`observations:[{record_ref,observed_on,measurements:{字段:{value,unit}}}]`。新规则`entry_protocol=date_results_v1`时，禁止observed_at、evidence_refs、legacy_raw_v1以及完全旧时间戳载荷；JSON/单任务/联合/Excel共用验收。日期必须严格YYYY-MM-DD、在窗口内且不晚于北京时间今天；同次只能一个实际日。

| 用户情境 | 保存的实际日期/数据归属 |
| --- | --- |
| 11-10开始、3天窗，11-12实采 | observed_on=11-12，数据归11-12 |
| 11-12补录11-10实采 | observed_on=11-10，数据归11-10 |
| 未填持续天数 | 仅计划当天全天，过后可以补录当天真实数据 |
| 历史窗口已结束 | UI日期留空，由用户填真实日；不默认提交当天 |

成功200返回同一组验收结果；同窗口各日入口共同完成，不能拆成每天一项。提交成功但刷新失败要说明“已保存、刷新失败”，不得让用户误以为没提交。错误单位、漏字段、串点、未来/窗外日422；错研究/未授权404或403；已完成冲突409，原请求重放复用回执。无新entry_protocol标记的旧冻结任务保留原协议和摘要，禁止客户端补标记迁移。

## 6. U14—U16：先选采集项下载，按文件识别上传

```sh
# U14：取得四元组及可下载数量。
curl --fail-with-body "$S/collection-import/items?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
# U15：四个值全部取自U14，--data-urlencode保证版本、名称不会破坏查询。
curl --fail-with-body --get "$S/collection-import/group-template" -H "X-Modarchitect-Api-Key: $KEY" \
  --data-urlencode "provider_name=$PROVIDER" --data-urlencode "company_id=$COMPANY_ID" \
  --data-urlencode "item_code=$ITEM_CODE" --data-urlencode "item_version=$ITEM_VERSION" \
  --data-urlencode "form_code=$FORM_CODE" --data-urlencode "form_version=$FORM_VERSION" -o collection.xlsx
# U16：二进制，不是multipart；先预检，确认后同一字节文件入库。
curl --fail-with-body "$S/collection-import/groups?$SCOPE&preview=true" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' --data-binary @collection.xlsx
curl --fail-with-body "$S/collection-import/groups?$SCOPE&preview=false" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' --data-binary @collection.xlsx
```

U14 200为`{items:[{item_code,item_version,form_code,form_version,display_name,pending_groups,ready_groups}]}`。pending不等于可下载数；同项未下达组跳过，其他项不阻断。多项不传选择或四参数不完整422；仅一个待补项允许省略四参数。

U15 200为xlsx二进制，v3含“采集填报/填写说明/_合同”；一行一个真实组，计划日/位置/人员带入，**实际日期及最终指标由用户填写**。不改隐藏合同，不编造任意工作簿。U16默认preview=true，200为`preview/tasks/records/blank_rows/receipts/items`；items是文件识别的准确项，旧全研究文件可能多项。上传不传页面选择，不能用文件名决定归属。整批原子验收，任一错误不入库，空白行仍待补，重传相同内容复用回执，不覆盖已有完成记录。

限制4MB、500组、120列。v1/v2只对无新标记历史任务兼容，不能向date_results_v1任务降级。当前29作物各一人工表/项加3自动项；底层支持多准确项不代表每种作物已登记多人工表，不提供自助新建表单API，也不提供全研究多填报Sheet导出。

业务MySQL镜像新增nullable DATE observed_on并令observed_at可空，二者恰有一个；不伪造午夜或清空旧数据。新建DDL及存量SQL见[镜像DDL](collection-integration/mysql-schema.sql)、[日期升级SQL](collection-integration/upgrade-observed-on-20261201.sql)，字段含义见[MySQL词典](collection-integration/mysql-dictionary.md)。当前[采集API](collection-integration/API.md)与[按项Excel补录说明](collection-integration/loop/excel-backfill.md)一并随总包提供。SQL只是交付参考，尚未在业务数据库执行；平台JSONB记录无需为此迁移历史内容。采集目录 manifest 中 current_contract_release 标注当前文档维护版本，acceptance 仍是其原记录日期的证据，不代表本轮验收。

## 7. U17：流程标题与算法原理统一从API读取

使用U02或U05同一准确定义对应的inspection：

- `flow_presentation`：schema_version=1.0、kind=research_flow、definition_sha256、stages(code/kind/title/description/input_code)。稳定code关联阶段；平台标题优先，不能再次用旧硬编码覆盖。“训练与验证数据”“预测效果检验”“数据接入与样本构建”由此提供。
- `nodes[].presentation`与方法目录`items[].presentation`：schema_version=1.0、kind=method_principle、code/revision/title/summary/notice/steps/boundaries。每步图形采用有限dot/line/box/text及中文alt/legend。两处共用渲染器，禁innerHTML/远端资源；图形坏或未知版本降级文字，不阻断配置。

普通19种表格方法之外还有3种日期曲线方法；准确模板范围、修订及execution状态依目录，不按22固定数量决定资格。WOFOST/APSIM planned不能计入可执行方法。原理图无本次模型数值，不能把散点或曲线当训练结果。

只对有准确观测/时间划分链的普通单模型训练展开六环节，保留验证实测支路；分析、预测、串并联不造节点。所有展示附件不进definition和数据库保存。API定义摘要不是配置/数据集摘要；不可直接用普通JSON.stringify哈希代替平台canonical_json。按同响应定义、版本、请求代次绑定，切换/失败清旧结果；旧运行用自己的封存plan检查。

本总包不重复嵌套流程ZIP；对应独立共享consumer包为`business-frontend-research-flow-upgrade-20261202.zip`。完整算法展示说明已收录：[方法原理图](calculation-method-presentations.md)。真实业务前端仍需更新构建与所有动态依赖缓存链。

## 8. U18—U20：构表、训练、模型及不可变历史

```sh
# U18：采用当前实例的真实来源快照和已验收人工任务，新资料形成新dataset。
curl --fail-with-body "$S/datasets?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/dataset.request.json"
# U19：DATASET_ID来自U18；首次/后续训练均明确引用准确dataset。
curl --fail-with-body "$S/runs?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H "Idempotency-Key: $RUN_KEY" -H 'Content-Type: application/json' --data-binary "@$E/run.request.json"
curl --fail-with-body "$S/runs/$RUN_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
# U20：仅终态成功并有可复用状态后保存；model名称不是身份。
curl --fail-with-body "$S/models?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H 'Content-Type: application/json' --data-binary "@$E/model.request.json"
curl --fail-with-body "$R/models/$MODEL_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
# 沿用原独立预测接口；数据集是本次预测因素，不会覆盖训练运行。
curl --fail-with-body "$S/predictions?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY" \
  -H "Idempotency-Key: $PREDICT_KEY" -H 'Content-Type: application/json' --data-binary "@$E/prediction.request.json"
```

U18 200返回dataset_snapshot_id/sha256等封存信息；来源必须属于当前study。示例`use_collection_tasks=true`采用已验收回执，不上传值冒充第三方。U19 202返回run，按GET查询succeeded/failed/uncertain；样本、配对、单位、方法和制品不足应等待/拒绝。U20 200返回模型稳定身份与准确来源，相同运行重复保存不会因改name覆盖原模型。

独立预测202返回新run；模型必须属于准确方案版本，预测dataset必须属于当前实施并满足模型因素/来源合同。仅传dataset引用时不再混传observations、source_snapshot_ids或data_kind。预测成果单独保存，不能替换训练报告或旧模型。

`POST $S/initial-training?$SCOPE`无正文、202，仍是首轮合同；补录不会自动重训旧模型。显式dataset/run、配置好的每日训练或明确training_scope才产生后续运行。scope成员、准确方法和范围必须显式采用，不能将企业所有地块自动合并。实际时钟仍由DolphinScheduler执行；业务端不直接模拟internal接口。

## 9. U21—U24：从旧实施或模型回查准确内容

```sh
# U21：当前实施冻结版本，区别于当前设计草稿。
curl --fail-with-body "$S/plan?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
# U22：本次真实运行方案及原数据集。
curl --fail-with-body "$S/runs/$RUN_ID/plan?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body "$S/datasets/$DATASET_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
# U23/U24：ID从数据集引用读取，不凭前端猜来源。
curl --fail-with-body "$S/collection-submissions/$SUBMISSION_ID?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
curl --fail-with-body "$S/input-snapshots/$SNAPSHOT_ID/evidence?$SCOPE" -H "X-Modarchitect-Api-Key: $KEY"
```

以上GET均200 JSON，无请求体；继承原企业授权。工作区和单研究会话分别也有 `/api/v1/workspace/studies/{study_id}`、`/api/v1/collection-workspace/studies/{study_id}` 下同一只读后缀。单研究viewer只增GET，不新增执行/写权限。同企业另一study的model/run/dataset/source/submission也不能串用；404不泄漏其他研究存在性。

| 响应 | 准确内容与使用 |
| --- | --- |
| U21 | `study`、`version.{design_id,design_version_id,version_name,revision,contract_sha256,published_at,definition}`、白名单source_origin；原研究定义在`version.definition.research_plan`，不另造top-level plan |
| U22 run/plan | run_id/study_id/design_id/design_version_id/dataset_snapshot_id/kind/status/input_sha256/created_at/plan/plan_sha256；服务端核封存输入摘要 |
| U22 dataset | dataset_snapshot_id/sha256/observations/source_snapshot_ids/collection_submission_ids/training_scope等；具体不存在字段按真实旧回执处理 |
| U23 | submission_id/study_id/records/sha256/created_at及白名单task身份；不公开submitted_by/request_key |
| U24 | snapshot_id/sha256/snapshot；先核study授权及准确引用 |

从模型先读model的run/study/version/dataset，再按上述链追溯。联合训练实际方法可能不同于原实施，必须看run/plan和dataset.training_scope，不能只看design_version_id。数据集全部观测不等于全部用于拟合，训练/检验切分要结合准确参数与诊断。

新追加/补录→新数据集→新运行→新模型；旧版本、快照、run、模型内容和摘要保持。训练摘要已引用实际封存数据集摘要；Worker新回传与模型新登记校验方案、来源、组件制品与状态身份，错误内容拒绝。历史终态精确重放和既有模型回读不被迁移改写。原始制品字节摘要不能从解析JSON自行还原，不要虚报逐字节核验。

## 10. 网页授权、422定位与交付验收

业务端直接BFF转接仍推荐沿原身份。平台侧栏业务授权使用`POST /api/v1/workspace/business-session`，头`X-Modarchitect-Api-Key`和`X-Workspace-Request:1`，正文见`business-session.request.json`；GET查状态，DELETE带同源头退出。兑换为HttpOnly会话，一小时有效；短票仍两分钟签发/一小时页面会话。切换企业/退出使旧单研究会话失效，错Key不能替换原授权。Key不是恢复其他个人Cookie研究的万能钥匙。页面404/授权到期先核原主体、企业与study，不删除数据重建。

```sh
# 仅平台网页授权入口；普通业务BFF无需为了每次请求先兑换Cookie。
curl --fail-with-body "$API/api/v1/workspace/business-session" -c business.cookies \
  -H "X-Modarchitect-Api-Key: $KEY" -H 'X-Workspace-Request: 1' -H 'Content-Type: application/json' \
  --data-binary "@$E/business-session.request.json"
curl --fail-with-body "$API/api/v1/workspace/business-session" -b business.cookies
curl --fail-with-body -X DELETE "$API/api/v1/workspace/business-session" -b business.cookies -H 'X-Workspace-Request: 1'
```

会话响应200；Cookie文件也是敏感会话，只用于受信环境联调，不提交代码或发给他人。401拒绝过期/错误身份，不静默回退个人空间；503说明当前部署认证模式或服务未配置，不能绕过。

design-saves 422必须把`detail/issues`透传到业务界面；优先检查完整配置封装、两侧版本、interval严格类型/范围、duration≤interval、旧event/inherit、collector与assignment是否匹配、作物和准确采集项。OpenAPI保留历史union字段不等于新写入允许所有旧模式，领域校验仍需执行。

验收至少覆盖：新建未保存→检查→保存回读→发布；修改当前草稿不影响旧实施；每人工项独立间隔/取消/停用/自动项；持续天数空/1/等于间隔与超出拒绝；真实日期与计划日不同、未来/窗外日拒绝；点切换/脏输入/保存竞态；多项模板下载和文件自识别；原请求幂等；新旧API缺字段及迟到检查；API改标题；旧模型/dataset摘要不变；跨企业及同企业跨study拒绝。

交付包为`business-integration-upgrade-v0.5.23-20261202.zip`，无旧ZIP嵌套。查看 [示例说明](business-integration-v0.5.23/examples/README.md)、[验证记录](business-integration-v0.5.23/validation.json) 和包内MANIFEST。`export_package.py`可在本仓库重生成，也可用`--verify-package 包路径`离线核对全部文件摘要及所有Markdown相对链接。示例没有生产资源和凭据；结构/本地合同检查不等于真实企业、数据库、外部来源及DolphinScheduler联验，尚须替换真实身份并按发布验收执行。
