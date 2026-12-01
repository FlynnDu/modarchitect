# 2026-12-02 发布采集链审查

本报告针对本会话采集改造。先只读核对合同、入口、调用、存储和测试，再按主代理授权修复停用项人员校验并补正式资格日期录入验收。本文不代表已部署或本轮已执行生产数据库审核；数据库与生物所回读由主代理统一完成。用户要求不控制鼠标，本任务未操作 UI。

## 研究关系与采用决定

采用 `docs/research-relationship-review.md`，以及知识库开发标准第 2、4、5 条。研究目的仍是用准确作物、指标、单位、对象、实际采样日期与回执形成训练资料；本轮不增加农业指标、测量方法、表单、作物、算法或执行资格。

复用现有版本化方案、正式采集目录、任务/日历、不可变回执和数据集。逐条关系如下：

| 关系 | 当前权威实现与边界 | 验收重点 |
|---|---|---|
| 研究用途 → 组件端口 → 指标 | 原 `collection_requirements`/准确来源；本轮不改 X/Y、报告项与方法 | 任务完成不等于模型数据就绪；不同频率、截止边界仍按实际数据配对 |
| 指标 → 作物/表单 | `collection_catalog.resolve_collection_items` 按准确来源、单位、尺度匹配；`freeze_form` 固定随包表单版本 | 错作物/来源/单位/多候选歧义拒绝；测试批准不能冒充正式清单 |
| 表单 → 采集项 → 保存 | `check_plan_items` 在准确目录确认人工后调用 `validate_fixed_schedule` | 每项固定间隔，持续天数不大于间隔，停用项也检查频率；自动项不套人工门禁 |
| 计划 → 实施 → 人员 | 方案指定人员表达默认意图；业务直接实施的准确位置人员可显式替换，普通企业路径仍核对计划指定人员 | 未授权/位置不全/同项同点不同方法人员冲突拒绝；手填 ID 不是授权 |
| 计划 → 日历/窗口 | `collection_schedule` 与 `study_calendar` 共用准确范围、起算日与阶段 | 全天完成窗口只完成一次；跨月、闰日、周期空档/末尾截断；自动日值与静态一次不变 |
| 日历 → 点/子样选择 | `CollectionGroups` 用研究、item/form 准确版本、计划日/窗口、地块、位置、人员和独立子样归组 | 同点不同子样不合并；切换真实 event ID 后重新读字段；提交不能伪造其他点 |
| 录入 → 回执 → 日值 | `DateTaskObservation`/`_validate_records`/`record_business_date`；records JSONB 不可变 | 真日期入库，不补午夜；缺项/错单位/未来/超窗/混日拒绝；原子验收和准确重放 |
| Excel → 授权任务 → 数据集 | 文件隐藏合同和服务端事件决定身份；下载按准确四元组筛选，上传独立识别 | 多项不拼宽表；旧文件兼容；任一行错不部分成功；自动来源不能人工替代 |

不新增快照表，不迁移历史 JSON；新增日期记录沿原持久化合同保存。实施完成后再检查样本量、配对、留出与科学适配，不能用任务数代替独立样本数。

## 现存目录的准确统计

2026-12-02 仅由当前随包资源及 `input_catalog()` 在本机只读复算，未查询线上数据库：

| 口径 | 数量及含义 |
|---|---|
| 系统输入总目录 | 173 条准确身份：人工 111、第三方 32、平台分析 21、IoT 9 |
| 当前同时可采用且有执行合同的输入 | 人工 107、第三方 30，共 137；不代表任一研究已取到资料 |
| 人工差额 | 4 个旧 `@1.0.0` 身份：agb_kg_ha、canopy_cover、lai、tuber_dm_kg_ha；保留历史，非新采用 |
| 第三方差额 | 2 个 Sentinel-2 red/nir 内部波段；非独立研究输入 |
| 当前人工表单/采集项 | 29 作物，各 1 份人工表单、1 个人工采集项；另有 soil/weather/satellite 共 3 个自动项 |
| 采集映射总登记 | 413 条：人工 381、气象 13、土壤 11、卫星 8；映射条数不是独立指标种数 |
| 正式资格清单 | 379 条：人工 349、第三方 30，覆盖 137 个当前指标与 1219 个作物/指标组合；其余 34 条保持历史/内部用途 |

`modarchitect/contracts/manual-collection-forms-v1.json` 与 `docs/collection-integration/forms.json` 内容相同，版本 `2026-11-25.draft.6`。马铃薯仍为 `manual_obs_potato@2026-11-24.draft.1`，表单 `manual_obs_potato@2026-11-25.draft.6`，名称“马铃薯植株与块茎干物质”。不同指标尺度/规则不是多份表单。

底层可容纳同作物多个已登记采集项/表单，但目前没有自助建表单 API；新表单仍需随包冻结合同、映射及正式审核。多表单同码不同合同的测试采用明确合成事件，不能宣称已有多张生产马铃薯表单。交付 `collection-items.json` 中 32 个项仍标 `draft`，这是登记资料，不是线上批准状态；必须由正式资格接口/数据库回读判断实际资格。

## 本轮功能与协议边界

| 功能 | API/持久化 | UI 与已有回归 |
|---|---|---|
| 删除统一人工间隔 | `CollectionTiming 2.0` 禁止全局间隔，保留自动调度策略；1.0 留作历史解释 | `observation-windows.js` 只管理共同日期；单项可先编辑，保存日期不覆盖单项。`test_collection_timing_policy.py`、`test_modeling.mjs` |
| 直接指定人员 | 保留 assignment 两枚举；UI 保存人工项固定指定模式及非空 collector_ref；旧 field_manager 不静默迁移 | portal API 完整回读/缺模式/空 ID/冲突人员拒绝；直接业务位置绑定优先级已有实施预览测试 |
| 固定间隔与持续天数 | 人工新保存必须显式整数间隔 1..366，持续为空或 1..interval；event/inherit 新写拒绝，历史解释保留 | 新 UI 无模式/事件选择；缩短间隔不自动改持续天数；旧 event 打开/取消不变 |
| 全天与真日期 | UI 保存 `completion_window`、`local_time:null`；日期协议仅 `observed_on`，不接 observed_at/evidence_refs | 历史窗口日期留空，今天在窗内才默认；同次多日入口共用完成状态，实测 11-12 只入 11-12 |
| 多采样点/子样 | form 额外返回 sampling_options，保持完整真实组身份 | 重新 GET 所选 event，清空旧值、脏输入确认、提交锁定、忽略乱序响应；双点真实 API 正反例已有 |
| 去掉补充记录 | 新日期记录与 Excel v3 无 evidence_refs；record_ref、必要 context、物候/资格/旧原始证据保持 | 不删除旧 JSON 或摘要；旧时间戳和原始协议仍有证据字段 |
| 多项补录 | items 列表/四参数 group-template；v3 仅一准确项且一行一真实组；上传独立识别 items | 只有一个待补项可自动选；同项多规则联合、其他项冲突不阻断、本项未下达跳过；旧 v1/v2 原格式重放 |

关键源码：`collection_settings.py:37-109`、`collection_catalog.py:223-255`、`designs.py:130-156`、`collection_tasks.py:73-136,282-358,447-491`、`collection_schedule.py:15-27,116-140`、`collection_groups.py:28-67,105-177`、`collection_group_spreadsheets.py:123-186,298-358`、`study_loop_routes.py:59-88`。准确行号以本轮工作区为准，发布后用对应提交回查。

新 UI 简化不等于所有旧 API 字段禁止新提交：当前通用模型仍接受 `assignment=field_manager`、无 completion_window 的旧 local_time、1.0 timing，以及时刻版最终值/原始值记录。这是旧客户端和历史准确重放的兼容范围；新接口文档必须指定 2.0、显式间隔、completion_window、指定人员和 observed_on，不应说“后端已删除全部旧字段”。event/inherit 与超长窗口则已有独立新写入门禁，不能用反序列化兼容绕过保存校验。

自动项带人工 completion_window 在 `study_calendar.automatic_rules` 拒绝；不要让前端自行判断 item_code 字符串代替准确 `is_automatic`。新 API 设计草稿可以保留未完成人员配置，实际任务人员仍须在实施授权路径确认。

## 数据库与旧业务镜像

平台 PostgreSQL 使用冻结方案 JSON、任务 scope JSON 和回执 records JSONB；本轮无新增迁移，旧回执/版本/模型不清洗。`collection_task_store.submit_many` 事务内先核对全部旧回执和摘要，再批量写入；0017 迁移保持人工计划/任务/回执不可变触发器。

外部业务若采用交付 MySQL `mc_observation`，新建 DDL/生成器已改为 `observed_on DATE NULL`、旧 `observed_at` 可空且恰有一个值。`docs/collection-integration/upgrade-observed-on-20261201.sql` 仅是参考存量升级，本会话未在业务 MySQL 执行或验收。不能通过平台上线声称外部业务镜像已升级；也不要把日期记录补为午夜绕过旧 NOT NULL。

## 已有证据及本轮新增缺口

1. `coding/collection-entry-and-item-import-20261201.md` 与私有 `.ops/collection-entry-20261201/verification-summary.json` 记载按当时准确清单去重 132 个隔离 API/数据库用例通过、60 个纯行为、270 个前端用例通过。这些是 12 月 1 日已有结果，不能直接等同 12 月 2 日最终代码验收。
2. 固定间隔/持续天数此前有参数边界、两种保存 API 无落地反例、历史重放、自动源 v1/v2 双地块 2 静态+246 日值任务的证据；详见 fixed-interval/per-item/manual-window 三份设计。失败夹具修正及复跑记录已保留，不累加重复测试数。
3. **F12-18 补漏一：停用编辑仍被强制人员。** 当前 `collection-settings.js` 的编辑表单无条件对人工项设置 who.required，虽然确认门禁仅检查启用项。新项尚未填人员时，打开后取消启用仍不能保存；与“停用项不强制人员”的设计不一致。复用现有合同修复：启用时必填；停用时可留空，空值保存为既有 field_manager/null 未分配状态，有 ID 则保留 specified_collector；重新启用恢复必填。不得改另一项或打开/取消时迁移。
4. 对该缺口新增真实编辑行为：未分配启用项 → 停用无人员保存；已指定项停用保持人员；停用清空人员后重新启用拒绝空/空白，填正确 ID 后可保存；停用仍拒绝非法间隔/窗口；自动项和邻项不变。文件为 `tests/test_modeling.mjs`，先保留失败证据再最小修复产品。
5. **F12-18 补漏二：新日期协议与正式资格尚缺同一条 API 链。** 全目录 `test_collection_execution_qualification.py` 使用真实资格登记，但主要载荷为 1.0/observed_at；新全天 observed_on API 测试主要用工程审核夹具。新增 `tests/test_qualified_collection_date_entry.py`：复用真实 qualified_catalog，不用 `_approved_for_test`、不改变目录合同；真实保存 2.0+固定间隔3+完成窗口3+准确人员，实施/下达/日期录入/回读日值与快照；越窗漏项拒绝且无部分写入；未审关系通过真实隔离库降为待审后拒绝下达，恢复原状态。仅隔离库执行，根代理串行统筹。
6. 多表单冲突/准确版本选择已有领域测试，当前生产目录仅一作物一表单；不能为了验收伪造生产目录。桌面/窄屏实际视觉验收未完成，JSDOM/HTTP/资源摘要不能替代；用户已要求不控制鼠标。
7. **审查发现并补齐新任务仍可提交旧时刻/补充记录的缺口。** 修改前 Observation 是旧/新 union，`_validate_records` 按日期/窗口核验，但不根据冻结任务限制协议；`DateTaskObservation` 的额外字段拒绝仅阻止混合日期和旧字段，完全只传 observed_at/evidence_refs 仍走旧分支。原全天 API 回归的 channel=json 正是在含 completion_window 的新任务接受旧时刻载荷。根代理确认后已按下段方案增加明确冻结协议，纯行为测试通过，隔离 API 待根代理集中验证。不能直接以 completion_window 存在判新，因为此前已实施的全天任务也有该字段，且其原有效回执/已下载工作簿必须可准确重放。

## 正式审核证据与发布回读要求

### 本轮补齐：新冻结任务的纯日期协议

根代理已授权修补上一节第 7 项。仅在本次及以后从含 `completion_window` 的人工计划新冻结规则时，增加服务端 `entry_protocol: "date_results_v1"`。规则随原计划/日历 spec/任务回读传递；不让请求方通过切换入口或 Excel 元数据指定任务协议。`CollectionPlanRule` 新字段为可选，缺字段序列化不补 null，已存方案、任务和摘要不迁移。共用 `_validate_records` 在字段数值处理前要求该标记任务同时使用 `indicator_results_v1` 和 `DateTaskObservation`；纯旧时刻载荷、附加 evidence_refs、旧原始协议全部拒绝，单任务、联合表单和 Excel 通过同一权威入口校验。

历史规则（包括已经存在 completion_window 但没有新标记的全天任务）保持原 union、原始测量及最终值协议、原时间戳与证据数组和回执摘要。回归必须分别证明“新规则拒绝旧请求”“旧规则精确重传”；不能为兼容旧测试从新规则删标记。仅专门历史夹具在冻结之前构造旧无标记规则并真实保存、回读、重放，不更新冻结数据库行。新用例继续核对真实正式资格、越窗/漏项拒绝、日值及封存数据集。无需数据库迁移；旧 MySQL 镜像运行验收独立由根代理执行。

随包 `collection-execution-qualification-v1.json` 的准确摘要仍为 `55f9d53841447bfbd9151a5976ef575b801471b595c3f2ee702ec905e33340f4`。`qualify_collection` 事务锁目录后先核对全部来源/字段/单位/尺度/表单摘要，再批准清单，漂移整批拒绝，普通应用角色无审批权限。

既有 2026-11-29 生产证据已只读检查：`.ops/lai-qualification-20261129/production-full-qualification.json` 为首次 qualified=379/promoted=370、重放 promoted=0、approved=379、other_mapping_count=34、unchanged_contracts=413；`production-catalog-acceptance.json` 记录 29 作物、1219 当前组合。它证明当时正式批准，不证明本次发布后数据库未漂移。生物所更新前后应重新核对 379 条/准确摘要及原研究可读，保持既有资格；若发现漂移先拒绝，不能盲批所有行。

## 可执行测试清单（由主代理运行）

纯行为与 UI：

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_manual_completion_window.py tests/test_collection_timing_policy.py tests/test_annual_collection_schedule.py tests/test_collection_date_entry.py tests/test_collection_import_items.py tests/test_collection_frequency_alignment.py
node --test tests/test_modeling.mjs tests/test_collection_calendar.mjs tests/test_collection_entry.mjs
```

隔离数据库主批（使用独立 WSL 回归库，禁止预览库和并发跑库）：

```powershell
.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_manual_completion_window_api.py tests/test_collection_schedule_replay.py tests/test_research_application_portal.py tests/test_collection_implementation_preview.py tests/test_collection_groups.py tests/test_collection_spreadsheets.py tests/test_collection_result_entry.py tests/test_collection_sampling_options.py tests/test_study_collection_loop.py tests/test_annual_collection_application.py tests/test_collection_variety_validation.py
```

真实资格与新日期协议独立批（会短暂修改隔离目录并恢复，不与其它测试并发）：

```powershell
.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_collection_execution_qualification.py tests/test_qualified_collection_date_entry.py
```

发布关系扩展：`tests/test_collection_catalog_api.py`、`tests/test_collection_adversarial.py`、`tests/test_collection_safety_api.py`、`tests/test_collection_safety_matrix.py`、`tests/test_four_crop_acceptance.py`、`tests/test_collection_integration_documentation.py`、`tests/test_collection_loop_documentation.py`。正式资格批不能被仅有模拟批准的集成测试替代。完整最终回归按根代理合并节点去重记录，不把多轮复验相加。

## 本轮执行结果

停用编辑先复现 2 条失败（停用后人员仍 required），最小修复后同范围 10 条通过；完整 `node --test tests/test_modeling.mjs` 为 **61 passed，0 failed**。修复只调整编辑状态和空人员序列化，确认门禁、自动项、旧人员协议、邻项不变。回归包含真实 input/change/click 事件，不通过直接调用内部保存函数绕过浏览器校验。

新 `tests/test_qualified_collection_date_entry.py` Ruff、文件头（checked=1/failed=0）和本轮 diff 空白检查通过，无库 `pytest --collect-only -q` 收集 2 条：`test_qualified_date_entry_preserves_actual_day_and_exact_dataset` 与 `test_unreviewed_date_plan_cannot_freeze_or_issue_tasks`。前者核对两地块、两轮相隔 3 天任务及 3 天窗口，真实审核表单版本、非法提交无部分写入、日期原存、8 条日值及 4 行准确封存样本；后者在准确隔离目录关系暂降待审后拒绝首次冻结/实施，核对无计划/应用/任务，并在 finally 恢复原状态后继续实施。无库收集不等同数据库行为通过。

正式资格新日期协议的隔离 API 结果、最终发布回读由根代理集中执行后补入；本子任务未启动共享数据库、未更新生物所。

纯日期冻结协议补齐后，`.venv/Scripts/python.exe -m pytest -q tests/test_collection_date_entry.py tests/test_manual_completion_window.py --basetemp .ops/release-20261202/pytest-date-unit` 为 **61 passed**。新增 4 组正反例覆盖旧原始/最终值协议及空/非空证据，明确新标记拒绝而无标记旧窗口的记录与摘要完全相同。现有新窗口 API JSON 分支已改用 observed_on；独立历史 API 例 `test_historical_window_without_protocol_keeps_timestamp_receipt_and_hash` 在冻结之前构造旧规则，实施后恢复当前实现，比较真实存储回执 records/sha256、计划及重放结果。正式资格正向例另拒绝完整 observed_at/evidence_refs 载荷，不能只靠混合字段反例。

本次修改的 `collection_tasks.py`、`test_collection_date_entry.py`、`test_manual_completion_window_api.py`、`test_qualified_collection_date_entry.py` Ruff 与文件头检查均通过（checked=4/failed=0）。两个 API 文件无库收集 **23 条**，包括 18 个新窗口组合、1 个历史窗口协议例、2 个固定间隔保存入口、2 个正式资格日期例；真实结果以根代理隔离执行为准。无需修改联合表单/Excel 的权威提交路径或数据库迁移。

## F17/F18 交付同步与隔离 MySQL 验收设计

根代理授权同步当前四份接入文档，明确新冻结 `date_results_v1` 是服务端规则、完整旧时间戳也会拒绝，历史无标记规则继续原合同，旧 Excel 兼容不等于可向新任务降级写入。同时核对固定间隔、逐项指定人员、停用项无人员的明确保存方式，修正旧 API 主要示例仍使用定时及负责人分配的歧义。版本化历史请求样例保留原文并标注用途，不整体重新生成目录或历史证据。

MySQL 只验收交付镜像 DDL，不改变平台 PostgreSQL 或业务方数据库。脚本位于 `.ops/session-release-20261202/verify_mysql.py`，仅启动 WSL Ubuntu 独立 Docker Engine 中自有一次性 `mysql:8.4` 容器，绑定回环端口 15480；不启动 Docker Desktop，不接收外部数据库地址。随机口令经私有临时环境文件传入，不打印或进入命令参数。创建两个隔离库：一个运行当前完整 DDL，另一个运行确切历史交付 DDL、写入旧观测与回执摘要后执行升级 SQL。验证旧记录/原始 JSON/摘要及任务身份不变、新日期与旧时刻分别可写、两者同时填写或同时缺失及非法日期均拒绝、失败没有多余行。SQL 严格模式和约束保持启用；不通过关闭外键或 CHECK 绕过失败。finally 只清理自有容器及自有临时文件，并记录是否完成清理。

验收输出记录 MySQL 实际版本、输入 SQL 摘要、旧记录前后摘要与逐项正反例结果。无论隔离结果如何，均不得称业务系统已经迁移；真实业务表结构和上线安排仍须业务方按交付合同核对。

交付同步已完成：四份接入文档明确固定间隔/指定人员/停用项、新冻结日期协议与旧文件适用范围；同时修正生成器及 MySQL 词典中的旧“原始称重代算”说明，补上词典遗漏的日期互斥约束。SQL 仅同步“实施实例”注释，未增加结构。临时目录生成 `mysql-schema.sql` 和 `mysql-dictionary.md` 后与交付文件全文一致，没有整体覆盖目录/历史样例。生成器和隔离脚本 Ruff、文件头检查通过。

本子代理的只读 WSL 命令返回 `Wsl/E_ACCESSDENIED`，未启动容器。根代理随后通过已获准通道运行 MySQL 8.4.13；首跑在脚本列名校验处失败（`payload_sha256` 含数字，而白名单误只允许字母/下划线），finally 已清理。白名单已修为安全标识符 `[a-z_][a-z0-9_]*`，无库构造 7 条种子 INSERT 通过且含分号表名仍被拒绝；不把这项静态检查称为 SQL 通过。真实复跑待根代理记录，结果文件 `.ops/session-release-20261202/mysql-verification.json`。

正式资格日期链的隔离首跑发现一个测试表达错误：调度时刻返回 `2025-03-31T16:00:00Z` 与北京时间 04-01 零点是同一瞬时，不能用字符串后缀要求 `+08:00`。已改为 `datetime.fromisoformat(...).astimezone(ZoneInfo("Asia/Shanghai"))`，核对当地日期等于计划日、时分秒微秒全零。其余日期断言均为合同中的纯日期，不存在同类时区格式假设；Ruff/文件头通过，根代理集中复跑该用例。

根代理真实复跑已通过：MySQL **8.4.13**，两个独立库各创建 **39 表**，各 **7 项**日期/时刻正反例通过；同填、都空、非法日历日期、零日期和非法旧时刻均拒绝且没有多余行。旧记录连同父身份、JSON、微秒时刻及摘要在升级前后均为 `9d4f5fcb6d41cf5436a3455f00c217b2147745e25ed1c01f2629b601e647efcc`。当前 DDL 摘要 `aea95e400a15b2cbab10438bd10597b089261a888136979e19e92f018bc08509`，升级 SQL 摘要 `b9147283efa429ba045ec23da6eeefb9bcfe7baa94ed4dfd853cbf0065eed20d`，旧 DDL 来自公开提交 `2f920849cced0c6814d01af70ec811674541acb3`。UTC 执行窗口 2026-12-01 17:14:27—17:15:14，`cleanup_complete=true`、`business_database_changed=false`。准确结果见上述私有 JSON；本次证据仅为隔离 MySQL 验收，业务方未迁移。

正式资格正向用例在时区断言修正后由根代理实际复跑通过，合入 `lineage-final` 批次 **23 通过**。最终去重总数与上线回读由根代理总报告记录，不把本报告各批重复次数相加。

## F08—F14 精确用例索引

本表对应总清单的功能编号，给出可定位的现有行为断言。它是验收范围索引，不代表再次执行全部用例；最终候选代码的去重结果由发布总记录集中填写。自动项、历史解释和新写入三个边界分别验证，不能把旧协议可读解释为新请求可以绕过校验。

| 功能 | 精确用例入口 | 核对的成功、拒绝与历史边界 |
| --- | --- | --- |
| F08 全天人工采集 | [test_manual_completion_window.py](../tests/test_manual_completion_window.py)：`test_optional_duration_and_legacy_roundtrip`；[test_collection_calendar.mjs](../tests/test_collection_calendar.mjs)：`采样编辑去掉计划时刻，持续天数留空或3天均保存为全天且打开不改旧规则`；[test_manual_completion_window_api.py](../tests/test_manual_completion_window_api.py)：`test_all_day_application_actual_date_calendar_and_replay`、`test_historical_window_without_protocol_keeps_timestamp_receipt_and_hash` | 打开历史项不改原 06:00；显式保存后全天且无计划时刻；新字段与旧时刻同填拒绝；三种当前录入入口均使用新日期协议；无标记历史窗口的原记录和摘要可准确重放。自动采集继续按来源合同执行，不套人工窗口。 |
| F09 可选持续天数 | [test_manual_completion_window.py](../tests/test_manual_completion_window.py)：`test_invalid_duration`、`test_cross_boundary_and_clipped_window`、`test_blank_duration_allows_backfill_of_that_day_only`；[test_collection_calendar.mjs](../tests/test_collection_calendar.mjs)：`三天细条的各日入口保留同一任务和所点击日期，跨周跨月仍显示` | 空值仅当天，1 天与 3 天均合法；含首尾、跨年/闰日/观察结束边界截断；0、负数、367、布尔、浮点和数字字符串拒绝；不同日入口仍对应同一次任务，完成状态共用。 |
| F10 实际日与计划日 | [test_collection_date_entry.py](../tests/test_collection_date_entry.py)：`test_date_record_preserves_actual_day_and_no_fake_time`、`test_date_outside_completion_window_is_rejected`、`test_future_date_is_rejected_even_inside_window`、`test_actual_date_selects_its_frozen_growth_stage`、`test_v3_export_defaults_today_only_within_its_own_window`；[test_qualified_collection_date_entry.py](../tests/test_qualified_collection_date_entry.py)：`test_qualified_date_entry_preserves_actual_day_and_exact_dataset` | 10 日任务在 12 日实际采样，日值归 12 日，后续计划仍按固定间隔；今日只有处于本窗口内才可默认；过期留空要求真实日期，未来/超窗/同次混合不同日拒绝；实际日决定准确冻结物候；真实审核目录链连接日值与封存样本。 |
| F11 本地 WSL 完整项目 | 环境与真实入口验收，不用单个纯函数用例替代。此前已有完整项目在 Ubuntu Engine 的运行记录；本轮 `test_real_browser_current_collection_and_model_diagrams` 经真实 HTTP 和独立隔离研究运行，浏览器验收批为 1 通过。 | 保留预览数据库，不启动 Docker Desktop；本轮桌面与窄屏实际浏览器证据和 API/前端行为结果分别记录。该结果证明本地入口行为，不表示生物所已部署，也不表示独立业务前端已更新。 |
| F12 去统一间隔与编辑阻塞 | [test_collection_timing_policy.py](../tests/test_collection_timing_policy.py)：`test_item_policy_keeps_independent_dates_and_legacy_serialization`、`test_collection_policy_rejects_missing_or_hidden_global_interval`、`test_per_item_draft_can_precede_shared_dates_and_legacy_event_is_explicit`；[test_modeling.mjs](../tests/test_modeling.mjs)：`保存共同周期不改旧频率，跨日规则保存依据且不会自动开启`、`单项可先编辑且互不覆盖，平台频率只读，兼容旧继承` | 两个人工项分别按 3/5 天排期，公共观察周期不覆盖各项；无须先保存统一规则即可编辑；2.0 不能隐藏全局默认值；旧 1.0 读取原样，显式修改只改目标项，自动来源频率只读。 |
| F13 直接指定采集人 | [test_research_application_portal.py](../tests/test_research_application_portal.py)：`test_explicit_plan_collector_survives_save_and_constrains_authorized_application`；[test_collection_implementation_preview.py](../tests/test_collection_implementation_preview.py)：`test_plan_person_is_a_default_and_direct_implementation_can_explicitly_reassign`；[test_modeling.mjs](../tests/test_modeling.mjs)：`编辑中停用人工项无需补人员，重新启用恢复必填且不改邻项` | 指定模式与人员准确保存回读；缺模式、缺 ID、空/空白 ID 拒绝且无新记录；非直接业务路径拒绝与计划冲突的人员；直接业务实施保留按位置显式重新指派的授权边界，原方案不改。停用可未分配，重新启用恢复必填，不能仅手填 ID 获得授权。 |
| F14 固定间隔及窗口关系 | [test_manual_completion_window.py](../tests/test_manual_completion_window.py)：`test_new_fixed_schedule_has_no_overlap_and_uses_actual_day`、`test_old_schedules_remain_readable_but_cannot_be_newly_saved`；[test_manual_completion_window_api.py](../tests/test_manual_completion_window_api.py)：`test_fixed_interval_save_boundaries_and_invalid_requests_leave_no_records`；[test_collection_schedule_replay.py](../tests/test_collection_schedule_replay.py)：`test_historical_draft_replay_preserves_initial_identity_and_owner`；[test_modeling.mjs](../tests/test_modeling.mjs)：`停用人工项仍核对固定采样规则，自动项和停用项人员要求不变` | 工作区与业务两个保存入口均验证空/1/3 天窗口、幂等回读；持续超过间隔、缺间隔、event/inherit 新写、0/负数/越界/布尔/浮点/字符串均拒绝且不落库；停用不能绕过频率校验，自动项不补人工字段；旧记录精确重放不改摘要，不将重放例外授予新写入。 |

F13 的后端准确边界仍是 `assignment` 与 `collector_ref` 成对校验以及实施授权；通用历史合同没有被删去，也没有把所有旧 `field_manager` 请求统一判错。F14 的新写固定间隔校验是权威业务门禁；仅给目录项身份而未确认人工间隔的测试夹具已按当前合同补齐，不放宽产品以迁就旧测试。

## 全回归中模板读取断言的更正

`tests/test_design_api.py::test_platform_template_reads_use_service_key_without_company_scope` 原来把“补入默认作物后的历史响应”与当前响应做整个 JSON 等价比较。新增流程显示合同后，唯一差异是 `inspection.flow_presentation.definition_sha256`：当前采用定义有默认作物，准确历史定义无此字段，两者本来就应各自绑定不同的定义摘要。纯函数递归比较已核对唯一差异，模板本身的 `sha256` 保持相同，历史 `crop_code` 仍缺省。

测试现分别断言两个流程摘要严格等于各自返回定义的 `identity_sha256`，并断言两者不同；仅归一化这一展示字段及原有默认作物投影后，继续比较其余整个响应。服务 Key、无企业范围、错误 Key、OpenAPI、历史准确摘要和不存在摘要拒绝断言全部保留，产品代码未改。使用独立 Linux Python 子进程、清除该子进程的数据库配置运行本条 HTTP 用例：**1 passed，7.68 秒**；未启动容器、未连接预览或共享测试库。自有文件 Ruff、文件头、diff 空白检查通过，已同步公开候选目录，未单独暂存或提交。
