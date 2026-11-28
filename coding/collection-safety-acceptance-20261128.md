# 采集周期、配对与数据安全专项验收

日期：2026-11-28。用户指出上轮验收未覆盖跨采集项频率关系。本轮重新审查“计划看似可执行”到“数据真正可训练”的全部连接，不以单项测试通过代替完整链验收。

## 测试边界与方法

按用户已明确要求的采集计划、任务、表单、组件验证、数据集和训练边界执行，不另扩大到生产数据变更。应用 `karpathy-guidelines`、`python-project-standards` 与 `tdd`：先列可观察结果，缺陷先复现再修；纯日期/配对采用公开领域入口，落库、权限、幂等和训练采用真实API及隔离PostgreSQL。只模拟未提供的MLGrowth、业务授权、提供方HTTP和调度运输边界，不能mock掉被验收的校验或存储。

采用依据：`wiki/development/crop-model-development-standard.md`、`wiki/concepts/observations-and-calibration.md`、`wiki/concepts/sensitivity-and-validation.md`、`docs/research-relationship-review.md` 和 `GLOSSARY.md`。预计可配对、记录已验收、来源就绪、训练可启动、田间精度分别判断。

已有能力：年度窗口及品种阶段交集、实际日历展开器、逐任务必填/样本校验、同日构表、来源摘要与RLS、不可变数据集、首轮训练幂等、分页预览及覆盖日历。主要待核是这些能力组合后的不变量，优先补关系和测试，不新增算法或重复校验层。

## 不变量与验收口径

1. 同一个准确方案、对象、品种阶段快照和任务绑定，在预览、下达、录入范围检查中得到同一组业务日；分页或客户端时区不改变成员。
2. 日期能配对时，按相同冻结任务生成且全部合格的资料，真实构表的行身份和数量应与预览一致；不能仅比较总数。
3. 缺列、错日、错地块/季/品种/位置/子样不能静默拼接；修复合法缺口后才能继续。没有单日指标到周期指标的隐式转换。
4. 记录和快照引用必须先经过权限、研究归属、状态和摘要检查，再按本轮观测选择；无关证据不能提升来源资格。
5. 一次错误请求无成功回执、无已验收资料、无可训练数据集；同一合法请求重试不增行、并发不重复生效；冲突载荷拒绝。
6. 旧数据集按原ID可重复读取，新增资料形成新内容和新ID；旧来源、旧模型及旧计划不被更新覆盖。
7. 训练只消费已封存的完整资料，不能因任务完成、预计行数足够或高频协变量而绕过质量、划分、实际独立单位和最低数量要求。

## 详细用例矩阵

每组记录：固定前提 → 操作/变化 → 必须看到的结果。执行记录在文末补充；未运行项不得标通过。

|编号|前提与操作|预期与禁止行为|主要验收边界|
|---|---|---|---|
|CAL-01|人工5日、气象2日，共同起点|4个目标日只有2个完整；逐日缺3个气象列；真实构表等待补齐|预览+构表|
|CAL-02|人工5日、气象每日；或精确补齐缺日|仅目标日期形成行，高频资料不虚增标签|构表+快照|
|CAL-03|相同频率，起点错1日|不得按“频率相同”判定覆盖|日期+预览|
|CAL-04|年度跨年、多窗口间隙、相邻窗口|日期不越界/重复，窗口间隙不生成任务，按既定相位执行|排程+API|
|CAL-05|闰日单日、闰日作为长窗口边界、非闰年|只统计实际存在且属于月日范围的日期，不丢失整个合法月份|排程|
|CAL-06|阶段交集在窗口前、后或只重叠一天|无交集明确拒绝，有交集准确计数|品种+排程|
|CAL-07|零天起始事件、不同阶段参考时长、多生产周期|不把预计物候当实测；缺锚点拒绝|品种+API|
|CAL-08|上游超时/404、缺天数、错作物/品种/版本/摘要|不生成假周期，不退回全周期|MLGrowth适配+API|
|CAL-09|气象次日06:00获取、人工当天09:00|按business_date配对；自动单事件只取该业务日|日历+采集|
|CAL-10|截止日当天未结束、未来任务、迟到观测|不提前训练；已结束日与未来成员分开|训练就绪API|
|PAIR-01|同日跨地块、跨种植季、跨作物/品种|不能填补缺失列或标签|构表+来源封存|
|PAIR-02|同地块不同采样单元、同单元不同子样|不因位置相近混合；父级背景只沿准确合同配对|配对+任务API|
|PAIR-03|两个目标异频或身份不一|缺任一目标不能成功，多目标不重复计样本|预览/构表一致性|
|PAIR-04|仅报告指标异频、未完成或缺失|报告单独展示，不增加特征、标签或训练必需列|完整链|
|PAIR-05|同日重复观测，无/有明确聚合|无规则拒绝；有规则按同一样本统计，回执均可追溯|采集日值|
|PAIR-06|任务顺序、来源顺序、分页大小改变|预计行身份和缺口不改变，非页面筛选决定数据|领域+UI/API|
|PAIR-07|四作物合法器官和尺度，多个采样位置|马铃薯、甜菜、玉米、番茄分别经准确指标/表单/任务构表|四作物完整链|
|QUALITY-01|要求地上生物量和冠层，只交其中一项|422且无成功回执/已验收资料；补全后成功|提交API|
|QUALITY-02|空值、布尔、NaN/Infinity、单位错误、超值域|拒绝非法记录，不参与训练|合同+提交API|
|QUALITY-03|样方面积0、鲜干重逆序、缺代表样身份|拒绝不可信派生值，不允许直接填结果绕过称量证据|表单+提交API|
|QUALITY-04|时间戳与业务日不符、日期在间隙/频率之外|拒绝任务日期替换，不计入合法观测|任务API|
|SNAP-01|每日多个快照，只有部分日期有目标|授权先核验；只封存实际采用来源；原始快照保留|构表+真实持久化|
|SNAP-02|未采用的来源与本次来源混入别的研究/企业|不能通过筛选绕过授权或归属检查|来源API/RLS|
|SNAP-03|重叠来源、改值、改单位、改来源绑定或摘要|不得自动挑选一个或成功封存|快照+封存|
|SNAP-04|合法相同内容重复构建；补录后再次构建|相同内容复用ID；新内容新ID；旧ID内容与摘要不变|数据集API|
|SNAP-05|篡改数据集内容，或跨企业/研究引用ID|拒绝读取/运行，不能只凭UUID拿到资料|数据集API/RLS|
|STATE-01|同幂等键相同提交/下达，多次和并发|只有一个回执/任务集合，唯一身份不漂移|真实API/PG|
|STATE-02|同幂等键不同载荷、同任务不同键提交|409，原回执保留且行数不变|真实API/PG|
|STATE-03|提供方失败、取消、状态未知及显式重试|只有确认失败可重试，原记录保留，迟到结果不覆盖新证据|调度/来源API|
|STATE-04|预览后版本/人员/位置/阶段资料改变|旧确认摘要拒绝；已实施重放仍沿冻结版本|实施API|
|TRAIN-01|全部已安排任务完成，但日期缺口仍在|waiting_data，无训练运行或模型|训练API|
|TRAIN-02|完整行不足、没有留出、特征不可辨识|不能仅凭任务数或行数宣称可训练|训练资格|
|TRAIN-03|训练反复/并发触发，随后保存模型和预测|同一首轮运行不重复创建；模型来源指向准确数据集|训练完整链|
|LIMIT-01|事件、观测行、来源数、分页边界|合法上限可处理；超限明确拒绝，不截断后假称完整|API+公开合同|
|HISTORY-01|旧绝对日期计划与新年度计划、旧准确来源版本|历史可读，既有摘要不静默改变，不混用两种日期语义|发布+回归|
|UI-01|日历切换、手机、外部指标名称、分页变化|数量可见、缺口可定位、防HTML注入、失败不开放错误确认|前端+浏览器|

## 发现与修复

1. CAL-05：非闰年遇到02-29边界会跳过整个窗口。新增5例，修复前3 failed/2 passed；修正后仅排除不存在的闰日，保留区间内合法日期。单独02-29仍不在非闰年生成任务。旧实例使用已冻结execution_windows，不重新改其日期成员。
2. 旧首页烟测仍把 `/designer/` 当创建画布。当前用户已要求“我的研究”和创建流程分开，调整测试同时检查列表首页及 `/designer/create.html` 的画布，不改回旧产品流程，也不删除后续合同、导入和篡改拒绝断言。
3. 组件回溯资料审查发现，持续报告从任意配置中读取第一个 `window_days`，会受孤立字段及配方顺序影响；改为准确消费节点合同解析、窗口并集及连续覆盖核验，背景需求随数据集封存。纯天气采集项筛选还误触发“作物不存在”，已修复作物目录身份与采集项适用范围的核验顺序。完整依据、实现边界和原生资料缺口见[组件资料需求改造](component-data-requirements-20261128.md)。

## 用例与代码证据对应

下表中的用例采用真实领域入口；带API的测试在本轮一次性PostgreSQL中执行。具体节点、参数化实例及状态以JUnit明细为准。

|矩阵编号|测试文件与关键行为|
|---|---|
|CAL-01～03、09；PAIR-03～04；TRAIN-01|`tests/test_collection_frequency_alignment.py`：5/2错频、同频错相位、逐日补齐、单事件业务日、全部任务完成仍缺输入、双目标和报告项；预计完整数与缺列逐日核对。|
|CAL-04～08；HISTORY-01|`tests/test_annual_collection_schedule.py`、`tests/test_annual_collection_application.py`、`tests/test_crop_varieties.py`：年度/阶段/品种身份与摘要、多周期零日事件、旧绝对日期及冻结阶段离线重放。|
|CAL-05；PAIR-01～02、06～07|新增 `tests/test_collection_safety_matrix.py`：闰日边界5例、逐日成员规格8例、四作物×5种资料变化20例；成功构表逐行比对对象/日期/样本身份和数值，错品种/缺项必须拒绝。|
|CAL-10；SNAP-02、04～05；STATE-01|新增 `tests/test_collection_safety_api.py`：北京时间日界线与截止日、三路并发构表复用ID、待录入任务阻塞、补录新ID且旧内容不变、跨研究/企业/同事拒绝、未采用来源先核归属、孤立库模拟存储损坏后拒绝读取和运行。|
|QUALITY-01～04；PAIR-05；STATE-01～02|`tests/test_collection_tasks_api.py`、`tests/test_collection_sample_contracts.py`：任务必填及同样本完整性、错误日期/点/品种/单位、并发相同回执/冲突拒绝、同日按样本聚合、原始称量和面积证据。|
|QUALITY-02～03；PAIR-07|`tests/test_collection_form_matrix.py`、`tests/test_collection_form_constraints.py`：逐条人工字段映射的正常与缺字段、空/布尔/字符串/非有限数/错误单位/值域/派生绕过反例，以及数据库角色不可绕过的约束。|
|PAIR-01～02；SNAP-01、03、05|`tests/test_sampling_scope_review.py`、`tests/test_research_datasets.py`、`tests/test_input_acquisition.py`、`tests/test_runtime_adversarial.py`：同单元不同子样、地块背景、重叠来源、改值/单位、来源性质替换、快照与第二份客户端资料冲突、跨空间授权。|
|STATE-03～04；UI-01|`tests/test_study_collection_loop.py`、`tests/test_collection_implementation_preview.py`、`tests/test_direct_business_application.py`：失败/取消/迟到及并发重试、只读预览与真实日历一致、版本和人员位置改变后拒绝旧确认摘要、授权会话；前端日历/门户测试覆盖分页、手机布局及外部名称转义。|
|TRAIN-02～03；PAIR-07|`tests/test_training_readiness.py`、`tests/test_study_collection_loop.py`、`tests/test_four_crop_acceptance.py`、`tests/test_extended_tabular_integration.py`：训练/留出最低数据与退化输入，三路首轮训练触发，四作物真实回执构表及组件训练/保存/复用预测。数值来自明确模拟资料。|
|LIMIT-01|新增容量用例验证20000日历事件、5000观测行、1800来源引用的合法上限与超限拒绝；预览和日历API按不同分页大小检查完整成员。单次读取回执另有1000任务预算，超限要求缩小窗口；不能据此承诺任意大计划可一次构表。|

本轮把跨频率对照、预览与构表成员一致性、筛选前鉴权、补录快照及并发训练加入 `docs/research-relationship-review.md`，作为以后涉及该关系网改动的默认前置验收。

## 执行结果与边界

环境：Windows项目 `.venv`，WSL Ubuntu独立Docker Engine，PostgreSQL18.4一次性隔离库，低权限应用身份，迁移及业务表单SQL真实执行。每批结束停止并自动移除本轮专用容器；保留预览数据库。未启动Docker Desktop。

|批次|结果|证据|
|---|---|---|
|核心：周期/频率/快照、研究闭环、报告、浏览器|137 passed，无跳过|`.ops/collection-safety-20261128/core.xml`|
|质量：资料需求、目录、录入、样本、表单DB约束、来源、数据集、运行反例、训练就绪及报告|171 passed，无跳过|`quality.xml`、`quality-accepted.log`（同目录）|
|前端全部8个测试文件，串行执行|190 passed，无跳过|`frontend-serial.log`（同目录）|
|数值算法：原生库对照、留出隔离、模型状态/单位/尺度拒绝、资源预算、曲线与训练诊断、窗口极端日期|125 passed；4个需数据库的天气完整链在集成批次执行|`numeric.xml`（同目录）|
|真实Chrome页面与隔离HTTP/PG|24个页面状态，1440/768/375/812宽度，运行错误0，无溢出|`.ops/study-loop-20261127/portal-browser-results.json`；已计入核心批次|
|本轮自有Python静态检查|Ruff通过；12个文件头全部通过；git diff --check通过|最终版本再次核验通过|
|四作物全适配模板/方法、4种天气实际取数、实施预览/人员/品种|105 passed，无跳过；28分58秒|`integration.xml`、`integration-accepted.log`（同目录）|

上述后端批次有重复用例，不直接相加。剔除后来扩为参数化的旧单用例身份后，共476个不同用例通过，明细与摘要保存于[独立验收证据](collection-safety-evidence-20261128.json)。所有提供方/业务/MLGrowth测试资料均标为模拟；算法、构表、事务和权限使用真实实现。数据库批次有既有Starlette/httpx弃用警告1条；数值批次另有10条、集成批次另有69条LightGBM特征名提示，原生库数值对照与状态校验均通过。

四作物完整组合均完成保存发布、预检、实际训练和评价、保存模型、独立预测：

|作物|实际适用模板数|通过组合数|
|---|---:|---:|
|马铃薯|24|458|
|甜菜|20|382|
|玉米|20|382|
|番茄|1|19|
|合计（组合）|按作物分别计范围|1241|

以上组合包含在四个参数化集成用例中，不能再与476个用例数相加。模板范围按准确目录关系选择，不把作物器官或原生数据合同不兼容的组合强行列为可执行。独立证据JSON保留每个模板摘要、方法、四段验收结果和实际预测组件。

可复跑命令（每次创建清洁隔离库，不复用预览库）：

```powershell
.venv/Scripts/python.exe -X utf8 .ops/collection-safety-20261128/run_variety_ui_tests.py -q -x -p no:faulthandler --junitxml=.ops/collection-safety-20261128/core.xml tests/test_collection_safety_api.py tests/test_collection_safety_matrix.py tests/test_component_data_requirements.py tests/test_designer_demo.py tests/test_collection_frequency_alignment.py tests/test_annual_collection_schedule.py tests/test_annual_collection_application.py tests/test_study_collection_loop.py tests/test_report_tasks.py .ops/study-loop-20261127/test_portal_browser.py
.venv/Scripts/python.exe -X utf8 .ops/collection-safety-20261128/run_variety_ui_tests.py -q -x -p no:faulthandler --junitxml=.ops/collection-safety-20261128/quality.xml tests/test_component_data_requirements.py tests/test_collection_catalog_api.py tests/test_collection_tasks_api.py tests/test_collection_sample_contracts.py tests/test_collection_form_matrix.py tests/test_collection_form_constraints.py tests/test_sampling_scope_review.py tests/test_research_datasets.py tests/test_input_acquisition.py tests/test_runtime_adversarial.py tests/test_training_readiness.py tests/test_report_tasks.py
.venv/Scripts/python.exe -X utf8 .ops/collection-safety-20261128/run_variety_ui_tests.py -q -x -p no:faulthandler --junitxml=.ops/collection-safety-20261128/integration.xml tests/test_component_data_requirements.py tests/test_four_crop_acceptance.py tests/test_collection_implementation_preview.py tests/test_direct_business_application.py tests/test_crop_varieties.py
node --test --test-concurrency=1 tests/test_modeling.mjs tests/test_study_library.mjs tests/test_continuous_research.mjs tests/test_designer_audit.mjs tests/test_inspection_view.mjs tests/test_draft_lifecycle.mjs tests/test_collection_calendar.mjs tests/test_research_portal.mjs
.venv/Scripts/python.exe -X utf8 -m pytest -q -p no:faulthandler --junitxml=.ops/collection-safety-20261128/numeric.xml tests/test_extended_tabular.py tests/test_sigmoid_curves.py tests/test_training_diagnostics.py tests/test_component_data_requirements.py -k 'not daily_report_acquires'
```

核心/质量记录是各批次当时已收集的用例数；后续增加4种天气规则参数化完整链会改变重跑数量，以对应JUnit为准。新天气测试已补足批次终态验证，避免自身遗留轮询任务影响共享隔离库的后续调度测试。

本轮早期全量后端和并行前端遇到本机提交内存不足、WSL重启及Node内存分配失败；不能将中断部分记作全量通过。用户释放内存后改为单个隔离库分批后端、串行前端，保留中断日志 `full-interrupted.log`、`extra-interrupted.log`、`frontend.log`。本次结论是专项范围和列明回归通过，不声称仓库全部测试或线上生产验收通过。

真实DolphinScheduler联验、真实企业在线表单、第三方实采和田间模型精度没有因此视为通过。WOFOST/APSIM及原生序列的新适配状态另见组件盘点；没有修改用户保存方案、既有任务或生产数据，未推送或部署。

局域网预览已从本工作区重新启动；`127.0.0.1:1121`与`127.0.0.1:1121`上的`/designer/`、`/designer/create.html`、`/openapi.json`均回读200。安装包版本仍为0.4.2，本次未作发布升级。预览持久库和私有会话配置保留。
