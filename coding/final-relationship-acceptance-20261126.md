# 最终关系验收与业务采集对接交付

## 范围与通过条件

按用户最终确认重审“研究准确版本—组件端口与用途—指标来源/尺度—作物/品种—表单字段/原始依赖—采集项—计划—授权实例—任务—录入验收—日值/快照—训练/预测”。空间仅整地块及地块内指定采样单元，测量对象和独立子样另保留身份。依据 `docs/research-relationship-review.md` 与知识库开发标准。

1. 在全新 WSL PostgreSQL 18.4、低权限应用身份上执行全部非真实供应商测试；包括全部获准模板/方法与四重点作物任务和训练链，禁止因长耗时跳过已请求内容。
2. 前端、Ruff、Python 文件头、差异检查及独立组件制品证据核对。真实外部边界仍按用户授权模拟；未提供业务表单项目不声称实联验。
3. 审查实际 API、合同、SQL 约束和调用方；发现缺陷先记录触发/影响，再以最小修复及行为反例闭合。保留准确历史及不可变回执。
4. 单独交付 `docs/collection-integration/`：简明 API 文档、可导入 OpenAPI、完整 Request/Response 与 cURL 样例、MySQL 8 表词典/DDL、29 作物实际字段/映射目录。数据由当前合同导出，不手写另一套科学阈值。

## 对接边界

当前模型中心持久化实现为 PostgreSQL；MySQL 交付面向业务端目录缓存、任务关联与待提交/回执存储，不将其冒充平台数据库迁移。采集验收由模型中心正式接口执行，业务端不得把未验收数据直接标成合格或直接写入平台表。MySQL 只约束本地持久化不变量，动态必填、范围和跨字段规则以冻结计划/任务合同为准。

## 验收记录

|关系/不变量|最终检查入口|
|---|---|
|模板准确版本、作物范围、全部获准算法及不相容拒绝|test_milestone_acceptance / test_four_crop_acceptance / test_extended_tabular_integration|
|组件端口、参数、模型状态、独立预测、资源与制品边界|test_extended_tabular / test_sigmoid_curves / test_model_lifecycle_contracts；34个独立镜像复验|
|29作物器官、指标准确来源/单位/固定测量对象及表单字段|test_collection_catalog / test_collection_form_matrix / test_sampling_scope_review|
|三方气象/土壤/卫星、准确选择属性、NDVI内部波段及来源性质|test_input_acquisition / test_sentinel_inputs / test_system_inputs / test_field_research|
|采集项归组、日期频率、北京时区、启停、阶段目录及任务阶段证据|test_collection_tasks_api / test_crop_growth_stages|
|可复用模板延迟绑定、逐地块强制选择单元、Point/Polygon、几何归属及撤权|test_design_api / test_sampling_scope_review / test_collection_adversarial|
|多字段完整、类型/单位/范围、鲜干重/面积、文本证据、派生只读|test_collection_form_matrix / test_collection_sample_contracts / test_collection_integration_documentation|
|原子拒绝、幂等冲突/并发、失败补正、租户隔离、冻结合同不可替换|test_collection_adversarial / test_collection_tasks_api / test_workspace_access|
|任务回执到日值、必需待办阻止封存、同单元配对和跨子样拒绝|test_collection_sample_contracts / test_sampling_scope_review / test_research_datasets|
|仅报告用途不进入特征、样本身份展示、X/Y与单位/切分边界|test_report_tasks / test_research_runtime / test_runtime_adversarial；npm完整行为测试|
|历史来源/表单/模板/模型准确回读与增量迁移往返|test_versioned_studies / test_study_templates / test_milestone_acceptance|
|业务对接正文、实际cURL、OpenAPI模型、MySQL跨租户/作物/回执完整性|test_collection_integration_documentation；verify_mysql.py|

最终完成：670 个不同测试用例的最终状态均通过，无未解决失败、无跳过；真实供应商实采4项按约定不执行。全量批次668通过/2失败，发现私人实测采样数据保存资格缺口，修复后167项关联回归全部通过。重叠批次不相加为一次全量结果。前端171项、MySQL 8.4.13中39张表/1219条映射的导入及质量拒绝、真实cURL与文档合同检查均通过。

首轮全量发现 `tests/test_design_api.py::test_point_authorization_is_checked_for_each_field_and_rechecked_at_publish` 仍断言无显式绑定的可复用草稿应拒绝，与已确认规则及 `business.check_sampling` 不一致。仅修正旧断言为 201，后续显式绑定缺点/摘要错/撤权等断言完整保留；复测通过。生产规则未放宽。

对接架构复核中，纯第三方采集不能依赖人工计划存在，因此 MySQL 采用公共 `mc_study_binding` 承接实例，人工计划与第三方采集分别关联实例。任务—记录—作物宽表通过企业、任务、测量对象及固定 crop_code 复合外键闭合；请求回执同时关联准确请求和任务，防止串企业、串作物或借用另一任务的请求。模型中心 PostgreSQL 未改结构。

全量为668 passed / 2 failed / 4 deselected。两个失败来自同一实际缺陷：私人带数据保存仅调用 `input_data`，在模板保存不再提前要求选地后，声明 user_supplied 的采样数据可被保存为草稿数据；预检/运行已有实际研究资格检查会拒绝，但保存阶段不一致。保存入口改用现有 `workspace_execution_data`，与预检/运行共用同一资格边界；不在 API 增加分支，不恢复无数据模板的提前绑定，不更改采集实例操作。修复后定向复测全部关联保存/预检/运行、合法合成、历史、任务链及文档样例：167 passed，1条已有Starlette弃用提示。算法矩阵全部使用明确合成资料或无观测保存，改动对这些路径与原 `input_data` 等价；数值代码和合同未变，复用已完成的477+1241个算法执行证据。

## 最终命令和交付

```text
.venv/Scripts/python.exe -X utf8 .ops/final-acceptance-20261126/run_tests.py -q -m "not provider_live" -p no:faulthandler --tb=short --junitxml=.ops/final-acceptance-20261126/junit.xml
668 passed / 2 failed / 4 deselected in 4625.64s

.venv/Scripts/python.exe -X utf8 .ops/collection-docs-20261126/run_tests.py -q tests/test_runtime_adversarial.py tests/test_api_design_loop.py tests/test_calendar_axis.py tests/test_growth_research_catalog.py tests/test_research_runtime.py tests/test_research_methods.py tests/test_model_lifecycle_contracts.py tests/test_collection_sample_contracts.py tests/test_sampling_scope_review.py tests/test_collection_integration_documentation.py --tb=short -p no:faulthandler --junitxml=.ops/final-acceptance-20261126/save-fix-regression.xml
167 passed in 182.16s

npm test
171 passed, 0 failed, 0 skipped

.venv/Scripts/python.exe -X utf8 .ops/final-acceptance-20261126/verify_mysql.py
passed: MySQL8.4.13; 39 tables; 1219 mappings; default/NO_BACKSLASH_ESCAPES complete JSON readback; isolation/quality/rollback checks
```

首次Windows批次在faulthandler线程诊断时出现访问冲突，未计为通过；失败日志保留，关闭诊断后完成上述全量。136条全量提示来自已有Starlette弃用和LightGBM数组特征名提示，无新增失败或跳过。74个当前自有Python改动/工具的Ruff、文件头和`git diff --check`通过。

- 25模板×22全局方法共550候选：477完成实际算法链、61按准确注册范围拒绝、12按合同拒绝；3366次逐作物配置检查。当前154个模板/作物关系。
- 四重点作物1241个获准组合全部实际训练/评价/保存模型/独立预测：马铃薯458、甜菜382、玉米382、番茄19。
- 29作物1219条指标/来源/表单映射，0019→0027→0019→0027迁移往返通过。
- 15种新增表格方法的30个镜像、Gompertz/Richards的4个镜像，以生产ContainerRunner无网络/非root分别训练和独立预测；错单位、伪实测等反例拒绝。
- MySQL字典：39表，其中29作物独立测量宽表；426人工字段及3类自动来源32字段分别导出。采集项目录、准确来源及规则保留当前审核状态。JSON初始化用UTF-8十六进制表达，避免SQL模式改变正则和反斜杠。
- 本地预览已加载最终修复，真实HTTP核对25个当前模板、30个历史范围、22个全局方法；没有更改生产调度资格。

独立业务资料入口：[README](../docs/collection-integration/README.md)。API文档含cURL、完整Request/Response、规则、错误及授权回调；OpenAPI可导入Apifox。MySQL表词典、DDL、目录种子及全部字段/映射随包交付。

可移交压缩包：[collection-business-integration-20261126.zip](collection-business-integration-20261126.zip)。完整逐成员/逐组合、依赖版本、SQL和源码摘要及批次计数见[最终机器验收记录](final-relationship-acceptance-20261126.json)。压缩包仅含对接资料，不含用户原始论文、凭据或内部运维文件。

外部边界：真实业务表单/品种授权/凭证内容核验、生产DolphinScheduler及田间精度按用户约定未做实联验；缺失边界采用明确模拟，目录中待审核项保持待审核。本次未推送或部署生产。
