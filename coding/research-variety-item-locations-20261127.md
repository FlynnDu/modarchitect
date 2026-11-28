# 方案品种与逐采集项位置绑定

2026-11-27，接续直接业务请求实施。用户要求品种从方案读取，实施时展示研究/采集/计算资料；每个需要点或区域的采集项必须单独关联，支持动态新增。

最新动态接入行、逐点人员、任务月历预览、用户请求默认填写及验收证据见[实施任务预览设计](implementation-task-preview-20261127.md)。下文数组输入和早期验收是历史记录，已由当前动态表单替代；研究与地块种植周期的职责按下一节最新更正执行。

## 最新职责更正：研究作物与地块种植周期

用户进一步明确：研究选择作物类型；实际品种属于业务地块的种植周期，与地块ID、播种/收获日期一并传入实施。此决定替代下文早期“方案必须冻结品种后才实施”的要求。

第一步移除研究品种选择，实施侧边只显示研究作物。实施表单分为业务关联信息与地块种植周期，后者包含site_id、crop_variety_no、sowing_date、harvest_date；缺少方案品种不再阻断。直接实施API必须传实际周期品种，服务端沿其生成season_ref并封存到任务范围，绑定与录入仍须品种一致。作物类型继续由保存方案UUID及准确版本取得，不能由实施请求更换。

已有准确版本若明确保存过品种约束，保留原约束并给出说明，不静默改写历史；普通方案不再要求该可选字段。既有品种目录API作为独立查询能力保留，不作为业务种植周期事实的替代来源。无新周期表、重复状态或独立调度逻辑。

新增验收：无品种的普通研究可凭实际周期品种实施；请求缺品种拒绝；同研究可用于不同业务周期品种，原幂等键换品种拒绝；历史明确限定品种的版本仍拒绝错配；实例、日历、任务和录入回读同一周期身份。此轮按影响范围复验，早期177项及1241组合记录是前一批次证据，不冒充本次最新结果。

### 本轮更正后的验收结果

- `npm test`：185 passed；覆盖逐项GeoJSON输入、共享引用去重、几何冲突/重复/非数组/缺项拒绝、错误保留与焦点、研究仅选择作物、实际种植周期分组及品种填写/传输。
- WSL清洁PostgreSQL 18.4、低权限应用身份：88 passed，无跳过，209.34秒，1条既有Starlette弃用提示。命令为`.venv/Scripts/python.exe -X utf8 .ops/study-loop-20261127/run_variety_ui_tests.py -q -x -p no:faulthandler tests/test_versioned_studies.py tests/test_workspace_access.py tests/test_direct_business_application.py tests/test_research_application_portal.py tests/test_study_collection_loop.py tests/test_collection_tasks_api.py .ops/study-loop-20261127/test_portal_browser.py`。包括四作物实际采集回执构表训练、直接业务API、准确版本与隔离、当前Chrome完整下达和日历/训练页。
- 组合验收发现全局来源Worker领取测试假定空队列；其它用例的合法待处理任务使其领取了不同任务，不是方案/周期错误。保留生产全局调度逻辑；气象绑定用例通过已有取消API撤销自己生成的取数，全局领取用例在隔离库空队列前提下先运行，再运行其他边界用例。前序组合顺序的失败记录不作为通过证据。
- 真实Chrome验证1440/768/375宽度；右侧显示研究作物，地块种植周期有site_id/crop_variety_no/sowing_date/harvest_date；无全局位置创建入口，逐项JSON数组可预检、下达及日历回读，无运行异常或横向溢出。
- 29个自有仓库Python文件头及Ruff通过，`git diff --check`通过。日志保存`.ops/study-loop-20261127/business-season-json-backend-accepted.log`与`business-season-json-ui.log`。
- 接口文档、OpenAPI、完整真实Request/Response及业务对接ZIP重新导出；规范/制品一致性测试1 passed。ZIP SHA256为`cf5d39b75fec3502aba69fe2c8f310cffdb0c0a45b54d95e73168e5a735396bd`。普通方案示例不含研究品种，实施示例必含实际周期品种和保存方案UUID。
- 1121局域网预览已重启并HTTP 200，持久数据库及工作区密钥保留；本轮一次性隔离容器已自动删除。业务事实与实测仍是模拟验收，不冒充真实业务端联验、真实提供方采集或田间效果。

## 最新交互决定：业务端位置接入

用户明确位置的创建、编号及几何定义由业务系统负责。本系统移除全局位置库及经纬度/区域创建表单；各需要位置的采集项通过文本框接收业务端已有的位置数组，每项包含`point_ref/name/geometry`，其中geometry为GeoJSON Point/Polygon。页面只整理`sampling_points`与`collection_locations`请求，不创建业务位置，不新增API或数据库关系。

同一采集项的引用不得重复；不同采集项共用同一业务引用时，其名称与几何必须一致，否则拒绝组装，不静默覆盖。跨项相同位置只在API全局数组保留一次。需要位置的项不得留空，整地块项继续使用地块geometry。服务端原有准确采集项版本、地块覆盖、重复身份、范围及落地校验保持权威；前端只检查输入结构与关联一致性。

验收：无创建位置入口；逐项展开JSON文本框；Point/Polygon数组原样保留业务身份并正确组装；漏项、非法JSON、非数组、重复引用、跨项几何冲突拒绝；整地块项不生成位置框；沿真实API完成预检、下达、日历回读，保留已封存实例及新合同请求的幂等重试，不代填缺失的实际周期品种。

## 盘点、取舍与关系

当前ResearchPlan只有crop_code，没有品种字段；DirectStudyStart独立接收crop_variety_no。旧UI用一个位置数组统一套给所有采集规则，expand_calendar要求每规则×全体位置，无法表达不同采集项的不同位置。CollectionIndicator/ResolvedCollectionItem已有准确尺度及requires_sampling_points；原规则还保留plant/quadrat实际样本。已有inspection可解释组件和资料，不另建计算说明目录。

采用：
- 直接实施请求必须传已保存方案`design_id`；`design_version_id`可省略，由服务端解析本方案可访问的准确发布版本。显式版本必须属于该方案。草稿未发布、跨工作区/企业或路径UUID不一致拒绝。首次实例保存发布版本与摘要；同幂等键重试先恢复旧版本，不能因之后发布新版而漂移。预检响应返回准确版本，页面下达时固定它，关闭预检和创建之间的版本窗口。
- 研究配置新增可选crop_variety_no，按当前作物从MLGrowth `/api/crops/varieties?crop_code=...`选择。新设置有服务端归属校验；品种进入准确发布版本，实施只读，接口不能覆盖。无品种的旧版本仍可读，但直接实施须补齐品种并发布新版本，不代选、不迁移旧快照。
- DirectStudyStart的品种可省略，由准确版本解析；若兼容调用仍传品种，必须一致。新增collection_locations[{item_code,item_version,point_refs}]，逐项对应已启用准确采集项。需要位置的项至少一个；整地块项绑定geometry，不接受虚假点位。所有引用必须指向本次位置库，不能凭全局存在一个点替代逐项完整性。
- 位置库可动态新增Point/Polygon，可由多个采集项显式共用。提交只保留本次实际引用的位置及逐项映射。位置不是样本，原样株/样方与逐日样本要求继续执行。
- 共享规则读取逐项映射，预检、任务范围、日历展开、确认绑定、数据构表一致使用；不能在单任务入口绕过映射。历史context无此新字段时沿原冻结关系解释，不静默重建任务。新增/改动映射属于不同幂等请求。
- 实施侧边显示准确方案名/版本、作物和品种、研究问题、X与Y、组件计算方法及资料需求、单位/尺度、计划范围/频率/阶段、来源和映射状态。已有检查结果是设计/来源状态，不冒充本次数据已就绪。

权威链：作物→MLGrowth品种→发布方案→指标/尺度→准确采集项→逐项位置→实际样本/计划→任务/质量回执→数据集/组件。业务基础信息仍来自直接请求且沿原scope隔离。

## 上游与历史事实

- 已核对MLGrowth仓库`api/routers/crop.py`与`api/schemas/crop.py`：品种列表实际入口为`GET /api/crops/varieties?crop_code=...`，返回列表，编号`variety_no`、作物`crop_code`。本项目使用同一`MODARCHITECT_MLGROWTH_URL`配置，未新增第二个主机设置。
- 当前1121预览配置指向1122既有阶段服务，其OpenAPI只有`/api/crops/{crop_code}/variety-template`，品种列表404。因此仅显式本地模拟提供标记为`engineering_simulation`的`SIM_<crop>`选项；正式环境不静默降级。真实目录返回空列表时保留空列表，不补模拟项。品种保存不代表WOFOST参数已验收。
- 用户方案`01a21bc8-5d7b-7cb1-9cea-e20929333dc0`原发布版本没有品种；不擅自选择模拟品种、不修改旧发布快照。实施页说明需在研究目标补齐品种并发布新版本。原映射待审核的状态也不擅自批准。
- 无逐项映射的历史实施仍按原context与任务解释；新的字段仅在采用时写入，旧方案序列化不补空品种键。新增品种属于研究范围，参与科学合同摘要；业务基础信息仍不作为模型变量。
- 冻结文献资料/原生案例继续使用原准确模板比较，不因新增品种字段放开原资料、作物或取数范围；普通研究的品种归属校验不替代组件和模板的科学适配检查。

## 验收

1. 品种随作物筛选，换作物清除原品种；保存/发布/重开一致；错作物品种和实施覆盖拒绝，旧无品种版本明确待补。
2. 两个采集项选不同位置，仅各自生成任务；显式共用位置可配对。缺一项、未知/重复/越界位置、虚假整地块点、错误版本、无实际引用均拒绝，单任务入口不能越过逐项关系。
3. 动态增删/编辑Point和Polygon同步到逐项绑定及实际请求；必填项即时提示，保留输入；无全局JSON数组作为普通操作入口。
4. 原日期频率、样本/表单必填、单位、阶段、工作区/企业权限和历史版本回归，隔离HTTP与浏览器联验；测试不把模拟品种和资料说成真实田间验收。

## 实际验证记录

- `npm test`：184 passed。新增品种随作物获取/换作物清空、逐项动态增删位置、引用修改后关系保留、键盘焦点、请求UUID和品种只读行为。
- 独立WSL PostgreSQL 18.4、低权限身份补验：正式API只传方案UUID、源版本错配/无品种阻断、实际人工与气象两类采集项分开绑定、真实HTTP/Chrome联验4 passed。业务品种和字段审核边界明确模拟，原保存、发布、RLS、日历和任务验证执行实际代码。
- 混合采集实例实际生成60项安排：人工规则仅绑定P01，自动气象规则无采样点。完整日值最后一日对应次日执行；按两个实际执行日历窗口回读全部60项，不把最后一日误计为丢任务。
- Chrome检查1440/768/375宽度，包含实施位置卡片、确认、成功、日历与训练页；无横向溢出，无运行异常。截图及结果在`.ops/study-loop-20261127/portal-*`，专项日志`tests-variety-ui.log`。
- 对接文档、OpenAPI、真实Request/Response及ZIP重导出；`tests/test_collection_loop_documentation.py` 1 passed。新旧请求变体分别保留，避免同一路径的历史请求覆盖直接实施示例。归档SHA256：`5b108acf4b083da860c98f76f2186ca79c58474bb8387c8417b709083f70631b`。
- LAN `/designer/`和新实施入口HTTP 200；OpenAPI确认`DirectStudyStart.design_id`必需，版本可省略。预览数据库和工作区密钥保持原配置；品种接口明确返回`engineering_simulation`，未冒充真实上游。

完整隔离批次：177 passed，无跳过，2002.29秒；记录70条Starlette弃用/LightGBM特征名警告。覆盖本次目录与方案UUID、品种、逐项位置正反例，及原任务质量、研究闭环、工作区隔离、准确版本和模板目录回归。命令：

LightGBM警告来自训练期估计器对无列名数值数组的检查；已核对`components/extended_tabular/component.py`，训练按固定features提取，模型封存feature_columns，独立预测按该顺序提取并校验单位/值性质，本轮未更改算法实现或屏蔽警告。Starlette弃用属于既有测试客户端依赖提示。

```powershell
.venv/Scripts/python.exe -X utf8 .ops/study-loop-20261127/run_tests.py -q -x -p no:faulthandler tests/test_crop_varieties.py tests/test_direct_business_application.py tests/test_research_application_portal.py tests/test_study_collection_loop.py tests/test_collection_tasks_api.py tests/test_versioned_studies.py tests/test_workspace_access.py tests/test_design_api.py tests/test_four_crop_acceptance.py tests/test_growth_research_catalog.py
```

其中四作物逐模板/方法实际保存、发布、训练、评价、保存模型及独立预测，共1241个获准组合：

|作物|当前获准模板数|实际运行组合|
|---|---:|---:|
|马铃薯|24|458|
|甜菜|20|382|
|玉米|20|382|
|番茄|1|19|

按各作物真实目录范围验收，不将其它作物模板或禁用方法计作番茄支持。报告为`reports/four-crops-templates-*.json`，数据性质均为`synthetic_engineering_acceptance`；另有实际原始采集表单回执构表训练的四作物测试。完整日志保存为`.ops/study-loop-20261127/variety-location-backend-accepted.log`；补验为独立容器/端口15440的4项，不能与177直接相加作为互不重叠测试数。两个一次性容器均已停止并自动删除，预览库15432保留。全部自有29个仓库Python文件与额外隔离运行器的文件头检查通过，Ruff、`git diff --check`通过。
