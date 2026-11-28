# 实施任务预览、逐点人员与本地映射资格

2026-11-27，用户提供准确方案UUID及实施请求，报冠层覆盖度映射未审核。采用diagnosing-bugs固定复现，按既有关系网与科学标准审查。

默认值的最新要求已调整为所有方案共用，不再绑定方案UUID或发布版本，见[实施表单统一默认值](implementation-form-defaults-20261127.md)。下文准确版本默认值和对应测试为当时历史证据。

## 盘点与决定

- 实际目录：马铃薯冠层point与块茎干物质quadrat字段/单位/来源摘要均已存在，表单版本draft.6，但eligible_for_new_plan=false；此前测试用模拟审核，不表示实际目录发布。保持正式审核门槛。本地显式模拟只采用经记录的准确映射指纹，证据随规则封存，不修改业务目录发布状态；未知或变化映射继续拒绝。
- 用户准确版本气象采样间隔为null，含义为按指标规则；三项来源合同均为daily。由同一来源合同取得每日缺省频率，非daily来源仍须明确频率。计划原文不被重写，实际展开规则固定解释后的间隔。
- 位置仍由业务端创建。逐采集项增加接入行，字段为业务采集点编号、名称、采集人员编号、GeoJSON geometry；支持多行。全局位置数组只含几何身份，人员放在逐采集项/位置关联上，同一位置可由不同采集项分配不同人员。
- 计划collector_ref作为本次直接实施默认人，可显式覆盖并封存；按地块负责人但未提供具体编号时，不把研究负责人冒充地块负责人，必须补实际人员。历史网关授权人员范围继续核对。
- 新旧请求兼容：原未携带逐点人员的请求可通过既有collection.bindings填写；新逐点人员若提供，必须完整、唯一且与下达绑定一致。人员进入真实任务范围，不只显示在页面；已封存实施不随默认人变化。
- 复用expand_calendar作为任务日期、样本、位置、人员及预算的唯一展开规则。补齐样本/事件日期后可预览实际任务，再确认下达。预览无实例、任务、队列写入；摘要绑定版本、对象和全部设置，确认时不匹配则拒绝。
- 工作区与正式服务Key共用需求预检、任务预览和正式实施；正式入口核对可信企业，局域网模拟只对自己的工作区开放。API返回分页明细及总量，不以截断页面冒充全部任务。
- 用户进一步要求任务使用日历展示。预览与已下达日历复用同一月格渲染器；完整读取各页并核对摘要后按北京时间实际执行日排列，支持月份、人工/自动筛选及单任务详情，不使用任务表格或列表。观测业务日与真实执行日分别保留。
- 用户要求其已提交信息默认填入实施表单。本地预览启动器从既有私有请求文件加载默认值；方案详情先按当前工作区核权，仅显式本地模拟、准确方案UUID及发布版本相同时返回implementation_defaults。默认值只是表单输入，不改方案、实例、任务、计划和审核资格，不进入公开源码或交付示例。页面按准确采集项恢复动态行；未提交人员沿具体计划默认值或留空，实际样本不补造。正式环境及其它工作区/版本不得读取该默认数据。

## 关系与验收

方案准确版本→指标/作物/表单映射→本地工程指纹或正式批准→逐采集项位置/人员→样本/事件→统一展开预览→摘要核对→实施/任务→录入质量/数据集。几何位置不替代真实样本，阶段限制仍等待实际物候证据；模拟映射不授予生产资格。

验收包括：用户原请求复现；未批准生产仍阻断；仅已登记本地指纹可运行，错摘要/单位/范围拒绝；逐项人员默认与覆盖、缺失/冲突/跨项分派及任务回读；日值缺省和非日值阻断；预览无写入、分页完整、数量与实际下达一致、篡改后拒绝；UI动态行及真实浏览器；既有版本、质量、隔离和幂等回归。测试事实与真实业务表单/外部来源联验分开。

## 实际验收记录

- WSL独立PostgreSQL 18.4、低权限应用身份：相关API、版本、隔离、目录、采集质量、四作物回执构表训练及Chrome回归117 passed，235.48秒。日志`.ops/implementation-preview-20261127/backend-accepted.log`。此批次之后按用户要求将任务表格改为月历，并补默认填写。
- 最终默认填写/人员/预览/直接实施与真实Chrome补验43 passed，111.84秒；日志`defaults-calendar-backend-accepted.log`。涵盖默认数据准确版本、其它工作区404、关闭本地模拟不返回、no-store、无写入，以及人员冲突、未知/重复点、正式企业范围、完整预览与下达数量一致、预览变更409。两批测试有重叠，不相加冒充独立测试数。均有1条既有Starlette弃用提示。
- `npm test`：187 passed，无跳过；动态行恢复、人员默认及改派、完整分页与摘要、月份筛选、跨日自动任务、详情与确认后下达均通过。日志`ui-accepted.log`。月格函数由预览及实际任务日历共用，不维护第二套日期算法。
- Chrome实际HTTP检查1440/768/375宽度，默认填写、动态行、月历预览/详情、确认下达、实施列表、实际日历及训练页面；无运行异常。手机使用完整七列紧凑月历，点开任务查看人员等详细资料，不撑宽页面。最终截图和报告保存在`.ops/study-loop-20261127/portal-*`。
- 用户指定准确方案、发布版本及原地块请求，使用显式工程占位人员/样本只读复验：450项，人工298、自动152，creates_records=false。没有替用户实施、写任务或调用真实采集；实际人员与样本仍须确认，阶段任务仍需实测物候证据。默认数据从私有请求文件接入当前局域网预览，正式目录审核状态未改。
- 自有Python及本地验证/启动脚本共37个文件头通过，Ruff与`git diff --check`通过。一次性测试容器均已删除；持久预览数据库、原工作区密钥和既有数据保留，未启动Docker Desktop。
- 对接文档、OpenAPI、14组真实隔离协议及45表业务镜像字典重导出；`tests/test_collection_loop_documentation.py` 1 passed，核对请求Schema、完整ZIP与字节摘要。归档SHA256：`d3901ca005c7e767327d21da9193074090afd390c7823f019dbbae9ab2dbcefc`。用户私有请求不参与导出。
- 1121局域网HTTP 200，三个正式实施预检/预览/下达接口在OpenAPI存在；本地启动器已加载本次默认数据。尚未提交或发布本次工作，未宣称真实业务表单、真实员工目录或生产来源联验。

```powershell
.venv/Scripts/python.exe -X utf8 .ops/study-loop-20261127/run_variety_ui_tests.py -q -x -p no:faulthandler tests/test_versioned_studies.py tests/test_workspace_access.py tests/test_collection_implementation_preview.py tests/test_direct_business_application.py tests/test_research_application_portal.py tests/test_study_collection_loop.py tests/test_collection_tasks_api.py tests/test_collection_catalog_api.py .ops/study-loop-20261127/test_portal_browser.py
.venv/Scripts/python.exe -X utf8 .ops/study-loop-20261127/run_variety_ui_tests.py -q -x -p no:faulthandler tests/test_collection_implementation_preview.py tests/test_direct_business_application.py .ops/study-loop-20261127/test_portal_browser.py
npm test
```
