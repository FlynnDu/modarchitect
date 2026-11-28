# 全面测试与验收：关系、质量和运行边界

2026-11-26。用户要求在当前改造基础上全面测试，并针对多种情况补充 test case。执行知识库开发标准及 `docs/research-relationship-review.md`，先复核既有目录、组件、采集和运行测试，再补充具有实际风险且未覆盖的行为。

## 范围与基线

当前 25 套模板、37 个对外组件版本与 3 个隐藏历史版本；上一轮 362 项 Python、167 项前端通过，29 作物 1,249 条映射核对及 125 个模板/方法组合均有记录。该记录是基线，本轮验证以当前源码和新的执行结果为准。

本轮不新增模板或算法，不改科学建模步骤。已有组件、表单、作物及来源合同继续复用。在线业务表单未提供，外部身份/审核/缺失资料按用户授权使用明确模拟夹具；数据库事务、服务端质量检查、构表和算法实际执行。测试仅在专用 WSL 一次性 PostgreSQL，预览库不得作回归库。

## 验收矩阵

| 关系与边界 | 既有依据 | 本轮重点 |
| --- | --- | --- |
| 模板—组件—作物—指标—表单 | template、growth catalog、milestone、collection catalog/form matrix | 准确版本、全部适用作物、方法替换、歧义/缺映射、历史兼容 |
| 采集项—计划—任务 | collection tasks、crop stages | 日期范围/时区、生育阶段、启停、授权地块和真实点/株/样方身份 |
| 录入—回执—落地 | collection forms/constraints、tomato tasks | 缺必填、空值/布尔/非数值、错单位、值域、鲜干重/面积、整批原子失败 |
| 回执—日值—数据集 | collection sample contracts、datasets | 同日重复、冲突幂等、跨研究/租户、父点配对、缺整条样本、来源快照绑定 |
| 数据集—组件—成果 | runtime、scientific acceptance、versioned studies | 预检/运行一致、模拟与实测、窗口、成员、训练标签/预测因素、保存后复用 |
| 接口与页面 | 全部现有前端行为测试 | 切作物/阶段、只报告指标、错误定位、保存重开和历史准确版本 |

新增用例先复现当前行为再决定修复。失败必须证明没有部分回执/日值/数据集，也不改变已封存内容。涉及相同身份的重试验证冲突载荷与并发；合法补正应继续完成。通用质量规则只在权威模块实现一次。

## 结果

审查发现的具体缺口（先用例复现，再修复）：

1. 工作区显式模拟单株资料的预检/启动已经允许，但带资料保存仍执行旧的业务地块选择检查；实际页面先保存再运行会受阻。保存应先解析可信数据集性质，再决定是否核验业务选择；未提供数据的草稿行为及真实资料检查继续保持。覆盖 inline、冻结 snapshot、跨空间 snapshot、性质伪造与实际标签限制。
2. 单株/样方的仅报告指标虽按完整样本分组，汇总结果遗漏样本编号和尺度，导致同一点两株结果难以区分。输出需保留已经存在的样本、尺度及阶段上下文；历史不具备的字段不编造。覆盖 plant/quadrat 同点双样本与各自回执。
3. 全部人工字段原有矩阵只检查缺项、单位和下界；扩展到 null、布尔、字符串、NaN/Infinity、整数小数、已登记上界及排除下界、空白证据、客户端提交派生值和未约定字段，逐映射记录拒绝场景数。
4. 整窗构表仅查询已验收回执，导致已下发但未验收的模型任务整行消失。数据集封存需在一次 SQL 查询中同时检查该窗口的必需任务和回执；存在未完成模型任务明确拒绝，补齐后正常封存。必需任务按准确方案的观察输入端口和规则指标关联确定，不依赖历史可缺省的用途标签；只报告任务缺失保留提示。普通资料查看仍可返回已完成记录。完整性表示该查询快照可见的已下发任务，不覆盖其后并发新发任务、未来任务和尚未下发的抽样对象，不宣称与数据集写入提交时刻全局串行一致。
5. 地块任务人为携带 `sample_ref`，旧代码索引不存在的任务键，KeyError 被异常处理器误转为 404。按冻结作用域比较时明确拒绝额外身份并返回 422，任务保持待完成。

实现复用原有 `ResearchRuntime.save_plan`、`collection_products`、`ResearchStudies.dataset` 与 `CollectionTaskStore.accepted`；API 不新增另一套规则、数据库不新增结构、组件合同不变。页面报告同时展示单株/样方及原编号，使用 textContent，不解释输入中的 HTML。

新增测试来源：`tests/test_collection_adversarial.py` 25 场景，`tests/test_runtime_adversarial.py` 9 场景；`tests/test_collection_form_matrix.py` 扩展 380 条可执行人工映射的原始字段反例，1 条历史地块块茎映射继续明确拒绝；`tests/test_modeling.mjs` 新增同点多样本展示及 HTML 文本安全场景。所有场景复用真实合同与正式入口，测试夹具仅替换外部授权/审核和执行传输。

## 具体场景及验收标准

| 场景 | 通过条件 | 用例入口 |
| --- | --- | --- |
| 任务要求地上生物量和冠层覆盖度，只填写其中一项 | 422；无成功回执，无已验收日值；补齐后接受 | `test_collection_tasks_api.py::test_biomass_and_cover_task_requires_both_indicators_before_acceptance` |
| 同批两条录入，第二条缺值/空值/布尔/字符串/负值/错单位/无证据/重复编号/错日期 | 9 类均整批拒绝；第一条不单独落成成功记录；同幂等键补正可重试 | `test_collection_adversarial.py::test_invalid_second_record_rolls_back_the_entire_submission` |
| UTC 时间落在北京业务日午夜前后 | 北京当天首尾边界接受，相邻日期拒绝，共 4 例 | `test_collection_adversarial.py::test_collection_business_day_uses_beijing_midnight` |
| 相同幂等身份并发提交两个不同合法载荷 | 恰一成功、一冲突；原回执与数值不被覆盖 | `test_collection_adversarial.py::test_conflicting_concurrent_requests_keep_only_one_immutable_receipt` |
| 跨研究读取/提交，任务下发后授权撤销或授权摘要被替换 | 拒绝访问或拒绝继续验收；无新成功记录 | `test_collection_adversarial.py` 的研究/授权用例 |
| 地块任务额外指定样株身份 | 422；保留待完成，不能把地块记录改成样株记录 | `test_collection_adversarial.py::test_field_task_rejects_an_unexpected_sample_reference` |
| 计划封存后目录发生变化 | 按原准确字段、单位和合同完成；不重新解释为新目录 | `test_collection_adversarial.py::test_frozen_collection_rules_survive_later_catalog_changes` |
| 已下发模型任务仍待收；仅报告任务待收；旧规则无用途标签 | 当前/历史格式各覆盖模型/报告 2 种用途；必需任务待收阻止封存，补齐成功；报告缺测提示但不进入模型必需条件 | `test_collection_adversarial.py::test_dataset_does_not_silently_drop_an_issued_model_task` |
| 同一点两株或两个样方的报告汇总 | 各自值与回执独立，保留尺度和样本编号；编号内 HTML 只作文本 | `test_collection_adversarial.py::test_report_only_summaries_retain_each_sample_identity`、`test_modeling.mjs` |
| 所有可执行人工字段的非法原始测量、上下文、派生值及额外字段 | 按准确表单合同拒绝；仅对合同已有上限/排除下限断言，不编造科学阈值 | `test_collection_form_matrix.py`，逐映射记录子检查数 |
| 显式模拟样本 inline 创建/更新、冻结快照更新 | 预检、保存、重开、启动一致通过，实际算法执行且保持 synthetic 标记 | `test_runtime_adversarial.py::test_synthetic_sample_preflight_save_and_run_use_the_same_qualification` |
| 实测样本冒充工作区录入，跨空间快照，冲突数据/性质/来源 | 保存、预检和启动均拒绝；无新运行，原方案及原快照保持不变 | `test_runtime_adversarial.py` 的实际样本/跨空间/冲突用例 |
| 全目录及组件计算 | 按准确模板/方法/作物合同核对；合法组合实际训练和保存复用，不相容组合明确拒绝；历史版本与迁移往返保留 | `test_milestone_acceptance.py`、`test_growth_research_catalog.py`、`test_tomato_paper_templates.py` |
| 预测和评价的科学边界 | 保留实际留出成员；拒绝重复预测、错标签性质/单位和非有限值；极端留出值不改变训练或预处理 | `test_scientific_acceptance.py` |

上述 34 项新增后端参数化场景与逐映射字段子检查分别计数，不能把 380 条映射或循环中的断言数冒充 pytest 测试项数。

## 执行记录

- 初始反例真实复现了 4 处实现缺口：保存资格不一致、报告样本身份遗漏、待收模型任务静默丢行、额外样本身份误报 404。补全后的定向回归 `86 passed`（当时尚未加入旧格式的 2 项参数化场景）。
- 前端：`npm test`，`168 passed, 0 failed, 0 skipped`；包括同点多样本和 HTML 文本安全显示。日志：`.ops/scientific-hardening/ui-comprehensive-20261126.log`。
- 静态检查：当前全部 25 个改动自有 Python 文件 Ruff 与文件头检查通过，`git diff --check` 通过；清单见 `.ops/scientific-hardening/comprehensive-python-files.json`。
- 全目录矩阵：25 套模板 × 5 种候选计算方式共 125 个组合；79 个实际算法训练、评价、保存模型及复用预测通过，44 个由准确模板—方法关系拒绝，2 个因历史逻辑斯蒂节点只支持单目标而拒绝多目标方案。不能将这 46 个预期拒绝写成算法运行成功。
- 作物及表单：29 种作物、1,249 条指标/来源/表单映射核对通过；381 条人工映射中 380 条原始记录验证通过，共执行 4,677 次非法输入子检查，1 条旧地块尺度的 `potato / tuber_dm_kg_ha@1.0.0` 按规则拒绝新任务采用。
- 迁移：清洁隔离库完成 `0019 → 0024 → 0019 → 0024`，保留 144 条历史作物关系、100 条历史方法关系；当前 211 条作物关系、184 条方法关系。三份矩阵重新生成，内容与 `tomato-paper-catalog-acceptance-20261126.json` 中准确记录相同。
- 全量后端命令：`.venv/Scripts/python.exe -X utf8 .ops/scientific-hardening/run_tests.py -q -m 'not provider_live' --tb=short`。本轮 `396 passed, 4 deselected, 1 warning in 617.18s`，0 失败、0 跳过；4 项为下面单列的真实调度联验，1 条为既有 Starlette/httpx 弃用警告。使用 PostgreSQL 18.4 低权限应用身份，运行结束后专用一次性容器已删除。

完整结果及当前 34 个源码/合同/测试文件摘要见 [结构化验收记录](comprehensive-acceptance-20261126.json)；逐人工映射字段反例检查见 [表单质量矩阵](comprehensive-form-quality-20261126.json)。全量日志保存在 `.ops/scientific-hardening/comprehensive-full-396.log`，定向 86 项日志保存在 `.ops/scientific-hardening/comprehensive-targeted-86.log`，日志摘要也写入结构化记录。模板、作物与迁移矩阵本轮重新生成并逐内容核对，复用 [准确矩阵记录](tomato-paper-catalog-acceptance-20261126.json)，避免重复保存相同大表。

## 未验证条件与保留边界

- 业务端在线表单尚未提供，按用户确认采用模拟资料测试正式接口，不宣称已完成业务端 UI、业务数据库写入或回执回传联验。
- `test_sample_scheduler_live.py` 的 4 项参数化用例专门验证真实 DolphinScheduler、Worker 和组件镜像。本轮未配置 `MODARCHITECT_LIVE_SCHEDULER_SETTINGS`，只读查询 WSL 的 `modarchitect-closure-*` 镜像也为空，因此显式排除，不能计入通过。常规回归继续执行真实算法源码、模型序列化及预测，调度传输使用夹具。
- 生育阶段的已登记/待审核/版本不符/服务不可用等合同在受控 HTTP 夹具下验证；不据此声称生产 MLGrowth、真实物候或田间资料已完成验收。
- 未批准的作物/表单映射继续保持原资格，测试中的临时审核替身不写回真实目录。全部“可设计”项不自动获得采集或运行资格。
- 查询快照之后新增的采集任务及尚未下发任务不在该快照完整性断言内。封存数据集保留具体回执成员，后续任务需明确重新构建，不能静默改变已封存数据集。
- 无生产部署、推送或发布；本轮结果不代表田间精度、灌溉效果或真实设备联动。
