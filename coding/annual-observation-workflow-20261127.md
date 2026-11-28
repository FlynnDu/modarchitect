# 统一创建流程与年度观察周期

## 目标及科学边界

按用户 2026-11-27 最新要求，移除外层五步、内层三步的嵌套导航。创建流程采用单一横向六步：研究目标 → 模型输入与观测口径 → 计算与检验 → 观察与采集计划 → 检查确认 → 保存方案。模板目录是进入创建前的独立入口，不再次占一个配置步骤。每一步分别落实目标/作物/Y、X/来源/聚合、算法/评价、日历/人员、完整关系检查、准确发布版本。

方案使用共享的多个年度月日观察窗口，不保存具体年份；采集项只保留频率、时间、人员、阶段、启停。实施仍必须传准确方案 UUID、地块种植周期、品种和每项实际位置。

依据 [作物建模标准](../wiki/development/crop-model-development-standard.md)第 2、3、4 节、[科学建模流程](../wiki/applications/crop-growth-modeling-workflow.md)及[BBCH 来源页](../wiki/sources/meier-2001-bbch-growth-stages.md)：参考天数用于任务规划，不作为实测物候或校准证据。任务阶段确认、缺指标拒绝、样本身份、来源性质和训练留出规则继续有效。播前/收后来源能力不在本次额外扩展。

## 已有能力盘点与取舍

| 关系 | 现有能力 / 缺口 | 本次处理与验收 |
| --- | --- | --- |
| 研究→组件→X/Y | wizard 三配置页、准确组件端口和验证 | 复用页面与检查，合并导航；不新增空步骤或算法 |
| 作物→阶段→品种 | crop_growth_stages 读类型目录；crop_varieties 尚无登记时长回读 | 消费 MLGrowth `/api/crops/varieties/{variety_no}` 及该登记的准确模板；检查作物、摘要、阶段、整数时长，冻结引用 |
| 指标→表单→采集项 | collection_catalog、freeze_form、人工/自动规则 | 原映射和资格不变，日期采用共同领域计算，保留每个方法/样本身份 |
| 计划→任务 | 每项 execution_window、共享 expand_calendar、scope 校验 | 新共享 observation_windows；人工、自动、预览、实际下达、直接任务和自动取数均验证有效日期，间隙不可绕过 |
| 任务→录入→数据集 | scope、阶段证据、必填与跨字段质量、回执构表 | 保留；预计阶段不能代替实际阶段证据 |
| 历史→新版本 | 旧准确方案和日历已冻结 | 未配置共享窗口保持旧行为及摘要。编辑旧计划须显式保存新共享窗口才替换各项旧窗口；旧发布版本/实例不修改 |

MLGrowth 本地 1122 当前仅提供 2026-11-26.1 作物模板，没有用户品种登记回读；不得填造真实品种时长。用隔离 HTTP 替身测试登记合同，真实品种缺失应明确失败。新上游分周期合同必须核对周期锚点，不能把多年生/再生周期都从同一次播种开始。

## 日期合同与职责

- `ResearchPlan.observation_windows`：可空以保留历史；新模式为 1–12 个 `{start_month_day: "MM-DD", end_month_day: "MM-DD"}`，包含两端。起日大于止日表示跨年；相同表示一天。拒绝重复、相互重叠及无效月日。02-29 作为边界仅在存在该日的年份展开，不暗改 02-28。
- 同一方案禁止共享窗口与任一采集项绝对窗口并存。年度窗口按实际种植期展开，再与指标允许范围及品种选定阶段相交。相邻有效日段合并；每个不连续段第一天采集，此后每 N 天；时刻沿采集项。全周期项不依赖品种阶段时长。
- `collection_schedule.py`：纯日期展开、交集、规则日期验证，人工和自动复用；冻结的多段执行窗口参与规则摘要。旧单段规则保持原格式。
- `crop_varieties.py`：读取并验证上游准确登记/模板，输出带版本/摘要的预计阶段窗口；不建立第二套作物目录。凭据由环境变量配置，不进浏览器或快照。
- `Studies.prepare_context`：在写库前冻结品种阶段；预览与创建采用同一份上下文，避免两次读取不同版本。无交集、上游失败或不兼容时零实例/零日历写入。
- API/数据库复用原合同和 JSON 快照，不新增平行日历表。正式日历及 Worker 消费冻结规则。UI 保存只含月日；实施日历显示具体年、阶段为预计，并保留实际确认要求。

## 验收矩阵

月日合法性、跨年、闰日、多段及间隙、相邻阶段、频率边界、不同年份重用；错作物/品种/阶段摘要/时长、零天与缺阶段、缺参考数据拒绝；人工与自动规则一致、预览零写入、摘要变化拒绝、幂等回放；旧方案摘要和既有任务兼容；马铃薯、甜菜、玉米、番茄采用真实类型目录和模拟品种时长测试。桌面、手机横纵屏、键盘、错误聚焦、草稿保存重开和六步导航测试。

## 本轮验证证据与外部条件

- 25项纯日期及品种登记正反例通过：`.venv/Scripts/python.exe -X utf8 -m pytest -q -p no:faulthandler tests/test_annual_collection_schedule.py`。审查发现并修正阶段与窗口不相交时错误保留倒置区间的问题；补早于、晚于及仅部分窗口命中的反例。
- `npm test`：189 passed，0 skipped。覆盖单层导航、旧哈希入口、共享窗口增删/冲突、显式替换旧日期、保存重开；修正采集归组状态被同名局部变量遮蔽而始终显示加载的问题。
- 真实Chrome、真实HTTP和隔离PostgreSQL页面联验覆盖1440、768、375及812宽度。无页面横向溢出、无运行时异常；新增手机旋转后当前步骤仍可见的断言。截图与结果在`.ops/study-loop-20261127/portal-annual-*.png`、`portal-browser-results.json`，资料明确是模拟。
- 对接制品从实际OpenAPI重新导出，`tests/test_collection_loop_documentation.py`通过：协议请求合法、规范与当前代码一致、文档和ZIP字节摘要一致。API说明为[业务实施对接第6节](../docs/collection-integration/loop/application-portal.md#6-统一年度观察周期与品种预计阶段)。
- 四作物实际读取本地1122接口的`2026-11-26.1`模板并校验完整摘要：马铃薯7阶段、甜菜5阶段、玉米8阶段、番茄8阶段。以每阶段10天的明确模拟品种，验证12-01至02-28跨年窗口、所选阶段与每5天频率求交。结果`.ops/four-crop-annual-evidence.json`。这些天数不是农业推荐值，也不是该用户品种实测或登记结果。
- 本地MLGrowth `/openapi.json`确实没有`/api/crops/varieties/{variety_no}`；用户品种回读HTTP 404。本系统已实现真实登记读取适配，但该用户品种的真实阶段排程仍需上游提供登记API和准确时长。不能把模拟通过称作真实品种已下达。
- 支持旧阶段时长合同与明确播种/种植起点的新版单周期合同；新版0天表示同日起点，旧可选0天按不发生解释。多生产周期缺独立锚点时拒绝，不把多年生或再生阶段全部套在播种日。
- 原始草稿可暂存待完善配置，混用年度与绝对日期在完整检查/发布时拒绝；历史发布版本及已有日历不静默迁移。幂等重放仍核当前访问身份，成功后使用已冻结品种时长，避免上游变化重排任务。

最终隔离数据库回归命令：

```powershell
.venv/Scripts/python.exe -X utf8 .ops/study-loop-20261127/run_variety_ui_tests.py -q -x -p no:faulthandler tests/test_annual_collection_application.py tests/test_research_application_portal.py tests/test_direct_business_application.py tests/test_collection_implementation_preview.py tests/test_study_collection_loop.py tests/test_collection_tasks_api.py .ops/study-loop-20261127/test_portal_browser.py
```

结果 **97 passed，0 skipped，209.13秒**，1条已有Starlette弃用警告。覆盖人工/自动多窗口日历、阶段交集、上游失败零写入、预览与下达一致、幂等重试、撤销授权、旧方案、必填与跨字段质量、采集/训练原闭环及真实浏览器。WSL Ubuntu PostgreSQL18.4临时清洁库已迁移，应用角色非超级用户；专用容器结束后自动删除，预览库未清理。外部数据及企业边界为模拟，不据此宣称真实田间、MLGrowth品种登记或生产海豚联验。

本轮16个Python文件Ruff及文件头检查通过，`git diff --check`通过。局域网预览已重启，`http://127.0.0.1:1121/designer/`；实际HTTP回读六个步骤、无嵌套导航、共享月日控件及`AnnualObservationWindow`规范，证据`.ops/annual-preview-verification.json`。本轮未自动提交、推送或部署生产。
