# 实施确认快速回执与可靠后台下发设计

日期：2026-12-10。基线：v0.5.31 / 82b60ec。状态：本地实现、迁移、真PG行为与性能验收完成，交Antigravity独立复核；未推送、未部署。

## 1. 问题与改造归属

本系统后端负责主要修复：实施确认在数据库提交后仍同步逐条生成手工采集任务，延迟返回已保存的回执。业务后端负责保存幂等键与回执映射，网络超时后对账；业务前端可显示下发进度。提高调用方超时只能作为临时措施。

现场只读证据：一个两地块批次已保存成功，249 + 166 = 415 条研究任务最终全部下发；逐条任务生成跨度为 57.398 秒；从记录的事务创建时间到最后任务创建约 64.271 秒。调用连接提前关闭，Nginx 记录 499。415 是研究任务数，不是共享去重作业数、已采集数或训练样本数。精确对象和私有日志见本地 `coding/deployments/private-implementation-timeout-20261210.md`，不纳入公开发布证据。

不能用事务时间戳推算准确提交时刻，也不能仅凭 499 断言业务端具体哪一层设置了多少秒超时。

## 2. 已有能力、缺口与选择

| 位置 | 当前行为 | 采用决定 |
| --- | --- | --- |
| `batch_implementation.py:BatchImplementations.confirm` | 全量预检；全批事务保存成员、日历和固定回执；事务后逐成员 `materialize(limit=500)` 才返回 | 保留预检和全批原子提交，移除回执发送前的全量逐条下发等待 |
| `research_applications.py:activate`、`study_loop.py:activate` | 单地块新实施、旧请求重放也可能同步全量物化 | 一并采用可靠的后台待下发入口，避免只有批量修好 |
| `StudyLoopStore.activate` | 同事务保存日历、注册共享需求成员和 execution_index；自动项才设置初始派发字段 | 在此同事务保存手工待下发信号，沿用已有索引，不新建独立调度系统 |
| `claim_initial_dispatch` / `finish_initial_dispatch` | 短事务、SKIP LOCKED、两分钟租期、租期条件更新防迟到清理 | 复用领取与恢复模式，手工信号与自动项截止日分别表达 |
| `StudyCollectionLoop.dispatch_initial` | 只调用自动取数 `enqueue_due` | 不能直接当作手工任务的可靠替代 |
| `runtime/scheduler.py:main` | 初始派发调用位于 source_workflow 已配置且来源环境准备成功的分支 | 手工派发必须独立于自动取数配置和依赖可用性；自动取数及计算仍沿既有 DolphinScheduler 链路 |
| `advance`、`confirm_stage` | 会调用物化；阶段确认当前会扫描物化研究 | 保留统一资格规则；阶段确认唤醒待下发，不在普通 HTTP 请求里遍历整个研究 |
| `BatchReceipt` / 批次 GET | 固定 `implemented` 回执；GET 返回逐成员应用状态 | 固定回执不改写；GET 只读追加实时下发进度 |

纯手工研究当前没有初始自动派发信号。直接删除同步物化可能使任务长期不生成；依赖用户刷新页面或一次定时推进也不能代替可靠投递。

## 3. 目标流程与原子性

```mermaid
flowchart TD
    A[确认请求与原幂等键] --> B[授权、准确版本和全批预检]
    B --> C[单事务保存实施、日历、共享需求成员、待下发信号和固定回执]
    C --> D[提交后立即返回原协议成功回执]
    C --> E[已有 dispatcher 领取持久待下发工作]
    E --> F[恢复原主体并重新核验执行资格]
    F --> G[小批物化、关联任务与幂等共享采用]
    G --> H{仍有可执行未下发项?}
    H -->|是| E
    H -->|否| I[清除本轮待下发信号]
    D --> J[业务端按 status_url 只读回查进度]
```

一次实施的原子边界是“完整合法的计划、实例、共享需求成员、固定回执及后续执行意图一起保存”。任一成员保存失败，整批回滚，不生成成功回执或遗留待下发标记。大量任务物化可恢复地逐步完成，不能把它冒充一个跨网络的全局事务。

保持现有确认 HTTP 201、`status=implemented`、batch_id、study_id 和固定回执字段兼容。`implemented` 表示实施已保存，不代表每条任务已下发或完成。此处异步可见性是业务行为变化，须更新契约和即时查询任务的调用方及测试，不能宣称所有时序行为零改变。

## 4. 后台物化的最小可靠机制

1. 优先扩展 `research_collection_execution_index`，分别保存手工下发的下次可领取时间、重试次数与脱敏错误码。时间字段沿现有模式兼作领取租期；不覆盖 `initial_collection_until`，后者继续保持实施时自动取数截止语义。确切列名和迁移号在实现时核对当前 head 后确定，本设计不宣称零迁移。
2. 标记与实施同事务写入。通知仅用于唤醒；即使通知丢失、API 在提交后立即退出，dispatcher 仍能从数据库发现工作。不能仅使用内存队列、FastAPI BackgroundTasks 或 `create_task` 保证最终下发。
3. dispatcher 的手工领取不依赖 `source_workflow`、自动取数环境准备成功或自动训练开关。领取短事务使用 SKIP LOCKED，恢复持久 owner 后在受权事务核验研究归属及 active 状态，再执行。
4. 每次限制任务数和软耗时预算，初始建议每批 10–20 条、软预算约 3 秒，再由隔离真库压测调整；单条慢操作另测。不能把现有 500 条循环原样搬到一个 20 秒超时的内部 HTTP 调用中。
5. 任务创建和日历关联之间中断时，重试仍沿原任务请求身份找到同一任务。多 dispatcher、租期到期重领和迟到 ACK 不得产生重复任务或清除新租期。语义是可重复投递加幂等恢复，不声称消息天然恰好执行一次。
6. 临时错误保留持久待处理项，退避重试并暴露脱敏错误；权限失效、停止实施等状态重新核验，不能继续执行。一个研究受阻不得饿死其他研究。
7. 阶段证据未满足属于等待，不是派发错误，也不能为了清空队列绕过物候门禁。当前可执行项下发完可结束本轮；阶段确认需同事务重新置待下发信号，作为后续唤醒入口。

## 5. 关系网与农业科学边界

依据 `wiki/development/crop-model-development-standard.md`、`docs/research-relationship-review.md` 和 `GLOSSARY.md`：本次改变执行时机，沿用准确指标、单位、作物、表单、尺度和构表规则，不新增测量或建模方法。

| 关系 | 必须保持的不变量 | 验证方式 |
| --- | --- | --- |
| 研究用途 → 组件端口 → 指标来源/尺度 | 准确方案版本和既有输入资格预检仍在确认前完成 | 非法来源、缺端口、错作物/尺度整批拒绝 |
| 指标 → 表单 → 采集项 → 日历 | 原频率、业务日期、采集窗口、方法和封存字段不变 | 比较同步基准与后台完成后的完整日历身份、任务合同 |
| 日历 → 人员/点位/样本 → 共享作业 | 保持企业资源域、采集员、物理合同与样本身份；不能仅凭同点合并不同子样 | 同采集员合法共享、不同采集员分待办、破坏性逐日样本/稳定样本正反例 |
| 共享需求成员 → 任务物化 → 采用 | 先完整注册成员；新任务物化时对已有合格观测补 adoption；未全员满足不得提前 completed | 先录入再物化另一成员、跨研究隔离与并发重领 |
| 任务 → 验收观测 → 构表 → 训练 | issued 不当 completed；采集数量不当有效行数；不更改跨频率同日交集或独立测试隔离 | 后台下发完成后继续用原训练就绪和独立测试回归验收 |

## 6. 回读与业务系统配合

保留 `GET /api/v1/research/study-batches/{batch_id}` 的 `receipt` 和 `entries[].application`。建议每成员只读追加 `dispatch`，聚合查询整批日历，避免为每条任务补查询。最小字段为下发状态、手工计划项总数、已下发数、可执行待下发数、待阶段证据数和脱敏错误信息；口径排除已 superseded 项，其他终态单列，不把未适用项当派发失败。实际字段合同在实现前固定。

展示示例：“实施成功，采集任务下发中：已下发 120 / 415”。全部下发后显示“415 / 415 已下发”，仍与“已采集”“已采用”“可训练”区分。所有 GET 只读，不因查看进度触发物化或训练。

业务后端在第一次调用前保存原请求与幂等键，拿到回执后保存 `client_item_id -> study_id` 和 batch_id。若超时且尚未拿到 batch_id，不能要求它凭空调用 status_url：应沿原请求、原键重放，恢复原固定回执；载荷有变化仍冲突，不换键自动新建。业务端显示“结果待确认”并对账，不能将网络错误直接当数据库失败。是否需要额外的“按请求键查回执”GET，可另按实际集成需要评估，本设计不默认增加入口。

前端不需要重组实施数据。若原来立即查询任务并把空列表当失败，需等待下发状态并轮询回读。调用方超时配置应覆盖正常快速确认及网络开销，但延长超时不是验收主标准。

## 7. 性能与验收计划（尚未执行）

先分别计时授权/预检、日历展开、事务内共享注册、提交到响应、后台物化，统计 SQL 和连接池等待。现场约 64 秒不能全部归因于同一个循环；移出逐条下发后仍须测量预检和共享注册成本。必要时沿权威登记函数批量读写，不绕过约束或共享锁顺序。

| 用例 | 必须观察到的结果 |
| --- | --- |
| 现场同规模纯手工两地块 415 项 | POST 不等待逐条生成；回执后后台最终完成 249/166；任务与共享采用身份正确 |
| 纯手工且未配置自动来源 workflow；自动来源环境不可用 | 手工任务仍下发；不误触发来源或训练 |
| 单地块、批量、直接激活、准确请求重放 | 共用可靠信号；同键同回执、无重复实例；冲突载荷拒绝 |
| 第二成员预检或事务保存失败 | 全批零成功写入、无下发信号和成功回执 |
| 提交后发送响应前进程退出 | 原键能恢复回执，后台仍能找到并完成工作 |
| task 已创建、日历尚未 link 时退出 | 重领后复用原 task，无重复 job/观测/采用 |
| 多领取者、租期过期、迟到 ACK | 不重复下发；旧 ACK 不清除新租期；研究间公平推进 |
| 指定生育期、尚无阶段证据 | 显示待阶段确认；不伪造阶段、不空转占队；合法确认后恢复下发 |
| 共享作业已有合格观测、新成员延迟物化 | 自动补 adoption；完整成员状态正确，不提前 completed |
| 跨企业、不同私有 subject、人员或应用资格失效 | 越权查询/派发拒绝，索引身份不替代 RLS |
| 旧无新信号字段数据、暂停/结束实施 | 历史可读；只对授权 active 且确有未下发项的研究受控恢复；不重发已完成任务 |
| 回执、日历、工作计划、实际录入及训练就绪对照 | 任务状态与有效观测行、三组训练数据统计各自正确 |

性能目标应在实现时与全链超时预算核定；建议 415 项场景确认 P95 争取不超过 5 秒，并记录并发度、硬件和 SQL 数。该数字是待验证目标，当前未达成压测结论。另覆盖合同允许的最多 100 地块及长周期高任务量，检查内存、事务耗时和后台公平性，不能仅测两地块。

实施后运行相关真 PG 行为回归，重点包含 `test_batch_implementation.py`、`test_initial_collection_dispatch.py`、`test_study_collection_loop.py`、共享采集、跨频率和独立测试套件；若扩展索引，执行空库到 head、既有 head 升级、Alembic check、低权限列授权和运行角色核验。完成 Ruff、自有 Python 文件头检查及涉及页面的真实浏览器验收，再考虑发布。

## 8. 本轮交付边界

用户随后正式批准开发。本轮实现仅在当前工作树和本地15457隔离测试实例进行；原预览库、原验收库和生产数据均保留。当前线上已成功的批次仍应恢复原回执，不重新实施。本节以下为实施证据，最终回归汇总完成后补齐。

## 9. 实现与热点测量

实际新增0044，增加 `manual_dispatch_after`、`manual_dispatch_attempts`、`manual_dispatch_error` 和可领取部分索引。自动取数截止字段不变；新实施与手工信号原子提交。迁移只为active且确有未下发手工项的旧研究恢复信号。运行角色仅获得新增状态列的UPDATE权限，身份字段保持禁止更新，启动时核验。

独立内部入口为 `POST /internal/v1/collection-calendar/manual-dispatch`，由现有dispatcher通过Worker密钥调用；公开请求不能传入owner、study或日期。`runtime/manual_dispatch.py` 在dispatcher进程内以独立线程和独立HTTP客户端执行轻量轮询，空载一秒、有工作连续推进，每次最多20条。自动来源准备或海豚投递长时间阻塞主循环，也不会阻塞手工轮询。此线程仅推动领域任务落库，不执行取数或数值训练；持久可靠性仍来自PG信号及租期，不依赖线程内存。关停时设置停止信号、释放客户端并等待有界退出。SKIP LOCKED、30秒租期、令牌条件更新、5–300秒失败退避；实际执行仍核权。阶段确认替换待下发令牌，使旧扫描ACK不能清除新阶段唤醒。

`CollectionTaskStore.create_task` 与批量 `create_tasks` 共用持久化校验；后台一次读取研究和冻结规则，每批读取既有任务、日历及破坏性样本身份，批量插入任务、共享关联并用一条UPDATE FROM VALUES关联日历。旧“task先创建但calendar未link”可复用原task恢复；新批次的task与link本身同事务提交。

共享关联先按原稳定键顺序加锁，再批量检查是否存在采集/复用事实。没有事实时不逐任务执行完整采用查询；有事实时仍使用原采用验证器，不能跳过血缘或阶段校验。共享登记增加有明确前提的批量路径：仅物理桶全新且批内窗口不相交时一次插入jobs/members；存在可共享候选或窗口相交时仍走原登记决策，保留准确共享行为。SQL显式多VALUES分块，避免驱动executemany实际上逐行发送。

以下为同一415项（249/166、微环境7天/坐果3天）模拟工程验收场景，不是田间效果或生产服务器性能证据。基线先在0043独立克隆库测量，再升级该库测试：

| 阶段 | 优化前耗时/SQL | 已完成初测耗时/SQL |
| --- | --- | --- |
| 确认全路径 | 78.8398秒 / 16,297 | 2.2288秒 / 87；另一轮2.2576秒 / 87 |
| 全量预检 | 0.5669秒 / 21 | 0.5038秒 / 21 |
| 两成员事务激活合计 | 17.5265秒 / 1,692 | 1.4449秒 / 30 |
| 任务物化/后台完整下发 | 同步60.4455秒 / 14,539 | 后台7.3744秒 / 676；含领取/完成、末轮空扫描 |

10条和14条批量物化均为24条SQL；进度为1次聚合数据查询加1次受权事务GUC设置，共2条SELECT，不随任务数增加。100地块/2,400任务边界已完成一轮：需求获取+预览+确认合计54.7741秒，后台62.6040秒，逐地块均24条全部下发。这个大批次计时包含100次准备请求，不能冒充单次确认耗时；415场景P95待单独重复测量后补录。

业务对接合同见 [实施回执与下发进度](../docs/implementation-dispatch-api.md)。固定201回执不变；GET批次 `entries[].dispatch` 与GET单研究应用顶层 `dispatch` 同源只读。计数明确含终态排除项并满足四类之和等于total，手工0项与自动取数进度分开解释。

## 10. 验收环境与回归说明

私有配置在仓库外 `C:/Users/dufei/.codex/test-environments/modarchitect-manual-dispatch-20261210/`，凭据不进入本文或公开代码。测试沿WSL Ubuntu独立Docker Engine，前台会话在验收期间保活。

- v3：`modarchitect_batch_shared_test_dispatch_cc02cd69`，从旧v3验收库复制，0043→0044，Alembic check无差异，运行角色通过。
- v2：`modarchitect_batch_shared_test_dispatch_d5f9de8d`，从旧v2验收库复制并升级0044。初轮发现旧夹具累计数据已超过分页100条，导致一项列表增量断言失败；只清理这份可清理v2回归克隆库的研究事实后重跑，原v2和预览库未改动。
- `test_manual_dispatch_migration.py` 在另建的本地克隆库实际退到0043模式后升级0044，已测恢复1个有待下发工作的研究；23,486个历史task、2,561个共享观测、3,054个adoption数量及自动取数截止字段均保持，Alembic check无差异。
- 早期核心v3 66项、v2日历/初始派发23项通过后，在全部最终产品代码上重新执行了相关全量；最终数量见第13节，不把中间失败轮次算作通过。

旧行为测试的适配只是在测试调用方明确推进真实物化服务后再断言任务/录入；没有让GET执行写入，也没有在生产HTTP恢复同步下发。阶段确认响应的新时序明确断言planned且尚无task，后台推进后才有task。此前测试替身缺少新增dispatcher分支、迁移克隆时测试夹具占用空闲连接等问题已修正并复跑。

## 11. 最终性能复测

基于最终产品代码，在本地同一v3克隆库独立重复五轮，每轮新建准确方案和两地块（249/166项）；采集项为7天与3天，不改变默认同日交集政策。研究/任务数据在验收期间累计增长，因此下列最终五轮与第9节早期单轮分别保留，不能只选最小耗时交付。

负载条件：并发度1，单确认请求、单派发序列；Windows主机16逻辑处理器、约15.9GiB物理内存，WSL可见16CPU，PostgreSQL 16.16（Debian 16.16-1.pgdg13+1）。本机还有其他Docker服务，属于共享开发机而非独占压测。结束时本任务v3库有36,840条研究task、38,529条共享需求成员及33,512条物理job。版本与总量由迁移角色在只读事务回查；低权限运行角色的RLS及精确列权限另独立核验。

| 轮次 | 确认秒数 | 后台全部下发秒数 | 确认SQL | 后台SQL |
| --- | ---: | ---: | ---: | ---: |
| 1 | 2.6359 | 14.2356 | 87 | 676 |
| 2 | 2.4888 | 14.2726 | 87 | 676 |
| 3 | 3.2535 | 14.5855 | 87 | 676 |
| 4 | 2.3799 | 14.4316 | 87 | 676 |
| 5 | 2.8299 | 15.0406 | 87 | 676 |

中位数：确认2.6359秒，后台14.4316秒。P95采用nearest-rank，5轮的P95即最大值：确认3.2535秒，后台15.0406秒。确认达到本地415项场景P95小于5秒的目标；后台从原同步60.4455秒缩短到十余秒。更早的五轮为确认P95 2.7205秒、后台P95 11.6130秒，原始输出同样保留；最终相关全量之后测试数据继续累计，本表采用最后一组，不选择更早更小的耗时。后台仍存在随存量增长而增加的数据库开销，未宣称在当前大数据量下达到个位数秒。五轮样本量有限，不将其当成生产SLA或承诺生物所具有相同耗时。

SQL口径为SQLAlchemy `before_cursor_execute` 客户端语句数，包含授权GUC设置；不冒充PG触发器/函数内部语句总数。后台计时包含真实低权PG、内部API调用、领取和ACK、末轮空扫描；通过TestClient驱动派发，不含生产网络和最多一秒的空载发现等待。独立轮询线程及主线程被阻塞时仍可推进，另用实际线程/独立HTTP客户端与传输替身验收。

最后一轮还将待物化分页限制为本次有界批量，并只锁选中event_id；前一页全为awaiting_stage时继续沿游标扫描后页，新增专门反例，防止提前清空信号。创建任务、旧task恢复、日历关联和阶段核验继续在同一权威路径。

性能原始输出：`.scratch/manual-dispatch-20261210/final-performance-and-response-loss.log`；前一组为 `final-manual.log`；汇总为同目录 `performance.json`。功能用例中曾有旧退避信号恰好到期干扰领取次序的测试隔离问题，已增加只在本地专用测试库暂缓旧信号并原值恢复的夹具；不删除历史任务、不改owner、不改变生产队列规则。修复后的恢复用例已独立复跑12项通过，之后又完成128项v3全量。轮询器对已认领的失败/停用项立即尝试下一研究，仅真正空载或HTTP依赖失败时等待，避免多失败研究逐项叠加空载等待。

## 12. 可复跑命令与交付文件

命令工作目录均为当前worktree。私有配置只通过仓库外路径采用，不把连接串或凭据写进命令行：

```powershell
$env:MODARCHITECT_DECOUPLING_TEST_CONFIG='C:/Users/dufei/.codex/test-environments/modarchitect-manual-dispatch-20261210'
$py='E:/python/modarchitect/.venv/Scripts/python.exe'

# v3：最终相关全量，性能五轮单独计时；包括100地块上限与两类迁移验收
& $py .scratch/batch-shared/run_tests.py tests/test_batch_implementation.py tests/test_shared_collection_jobs.py tests/test_shared_remediation_api.py tests/test_cross_frequency_alignment.py tests/test_independent_test_pipeline.py tests/test_manual_dispatch.py tests/test_manual_dispatch_migration.py tests/test_batch_shared_migration.py tests/test_shared_collection_database.py tests/test_shared_collection_datasets.py tests/test_shared_collection_concurrency.py tests/test_dataset_snapshot_prebuild.py tests/test_shared_readiness_performance.py tests/test_collection_decoupling.py -k 'not profile_415' -q --tb=short --maxfail=1

# v2：保持既有目录、旧请求和每日训练行为
& $py .scratch/batch-shared/run_tests.py --database-v2 tests/test_design_api.py tests/test_collection_tasks_api.py tests/test_training_scope.py tests/test_daily_training.py tests/test_initial_collection_dispatch.py tests/test_study_collection_loop.py -q --tb=short --maxfail=1

# 最终五轮415项性能与提交后响应丢失故障注入
& $py .scratch/batch-shared/run_tests.py tests/test_manual_dispatch.py -k 'profile_415 or lost_response' -q -s --tb=short --maxfail=1

# 最终独立轮询、来源故障隔离及失败研究的公平性
& $py .scratch/batch-shared/run_tests.py tests/test_manual_dispatch.py -k 'failed_claim or poller_advances or dispatcher_runs' -q --tb=short

# 18个现有前端文件，必须显式使用项目虚拟环境生成真实Python合同夹具
$env:MODARCHITECT_TEST_PYTHON='E:/python/modarchitect/.venv/Scripts/python.exe'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$suites=@(rg --files tests | Where-Object { $_ -match 'test_.*\.mjs$' })
node --test @suites

& $py -m ruff check modarchitect tests
git diff --check
```

Python文件头检查使用技能的 `scripts/check_python_headers.py`，参数是 `git diff --name-only -- '*.py'` 与以下7个新增公开Python文件、2个本轮私有环境工具；不是扫描第三方/整个.scratch。已测31文件、0失败、0扫描错误，最终交付时再次核对。

生产源码/迁移（16个Python文件）：

- `modarchitect/batch_implementation.py`、`research_applications.py`、`study_loop.py`、`study_loop_routes.py`、`collection_tasks.py`。
- `modarchitect/persistence/collection_tables.py`、`collection_task_store.py`、`design_store.py`、`shared_collection_locks.py`、`shared_collection_registration.py`、`study_loop_store.py`。
- 新增 `modarchitect/persistence/bulk_insert.py`、`manual_dispatch_store.py`、`migrations/versions/0044_manual_collection_dispatch.py`。
- `modarchitect/runtime/scheduler.py` 与新增 `modarchitect/runtime/manual_dispatch.py`。

测试（13个Python文件）：新增 `tests/test_manual_dispatch.py`、`tests/test_manual_dispatch_migration.py`、`tests/manual_dispatch_fixtures.py`；调整 `conftest.py`、`test_batch_shared_migration.py`、`test_collection_decoupling.py`、`test_cross_frequency_alignment.py`、`test_daily_training.py`、`test_dataset_snapshot_prebuild.py`、`test_independent_test_pipeline.py`、`test_initial_collection_dispatch.py`、`test_shared_collection_jobs.py`、`test_study_collection_loop.py`。

授权与文档：`coding/deployments/examples/app-grants.sql`、本文、`docs/implementation-dispatch-api.md`。版本号保持开发基线0.5.31，本轮没有提交、推送、tag、镜像构建或线上部署。

私有工具只有 `.scratch/manual-dispatch-20261210/prepare.py`、`migrate.py`；配置保存在仓库外。原始日志、数据库克隆与临时工作区均不属于公开交付文件。

后续正式发布的切换边界：0044虽允许旧代码省略新增可空列，但旧确认请求不会产生新手工信号。需在发布窗口排空旧确认写入后迁移/切换，或在全部旧写入结束后对active且仍未下发的日历做获准的幂等补信号对账；不能假设一次迁移回填会覆盖迁移后才提交的旧版本事务。本轮不执行任何线上切换或生产补信号操作。

## 13. 最终验收结果

| 验收组 | 最终结果 | 本地原始证据（`.scratch/manual-dispatch-20261210/`） |
| --- | --- | --- |
| v3相关全量（含100地块、存量及空库迁移） | 128通过、0失败、0跳过；5个性能参数用例明确排除并单独执行 | `final-v3.log`，984.51秒 |
| v2原请求、直接任务、训练范围、日训练及日历全量 | 79通过、0失败、0跳过 | `final-v2-confirmed.log`，152.86秒 |
| 五轮415项性能 + 提交后响应丢失及原键恢复 | 6通过、0失败、0跳过 | `final-performance-and-response-loss.log`，102.29秒 |
| 独立轮询/来源不可用/失败公平性收口 | 4通过、0失败、0跳过 | `final-poller-fairness.log`，3.81秒 |
| 18个Node测试文件 | 334通过、0失败、0跳过 | `node-final.log` |
| Ruff全部modarchitect/tests；git diff --check | 通过 | 实际命令见第12节 |
| 自有Python文件头（29公开Python + 2私有工具） | 31检查、0失败、0扫描错误 | 技能check_python_headers.py实际执行 |

最后四批Python执行共217次，扣除3个重复复核的轮询用例，对应214个不同用例。以收集清单及各JUnit XML逐个核对，214/214最新结果均通过，无缺项；`coverage-latest.json`、`case-evidence.json`保存逐项证据。deselected为分组选择，不当作已通过或跳过；这些参数/用例在其他组实际执行。测试依赖有既有Starlette TestClient弃用提示，不影响本轮行为结果，未为消除提示改依赖。

最终再次回读head=0044，低权限运行角色核验通过。运行角色按现有最小权限不能读取alembic_version，因此版本回查使用迁移角色只读完成，没有为查看版本扩大运行角色权限。

十二类核心场景全部有对应证据：415项性能；纯手工无source_workflow及来源环境故障；单地块/批量/重放；第二成员失败全回滚；提交成功但HTTP返回前中断后按原键恢复；旧task已创建未link时复用task_id；并发领取、过期重领与迟到ACK；阶段等待、确认唤醒与不丢后页；新物化成员自动采用既有观测；跨企业/权限失效/停用拒绝；0043历史信号和数据兼容；日历、采集、构表、三分区及训练历史闭环。

本轮仅本地开发与隔离真库验收，未调用生产写接口，未修改原预览库、未推送、未打tag、未构建或部署镜像。生产响应时延、实际DolphinScheduler/Nomad切换及线上业务端轮询对接，留给获准发布阶段单独验收；本轮没有用模拟边界代替这类线上证据。

## 14. 2026-12-11：存量增长下的SQL热点收口

用户要求继续将415项后台下发压到个位数秒。完整诊断、采用决定、命令与证据见 [手工派发SQL热点优化](manual-dispatch-sql-hotspots-20261211.md)。另建保留全部存量的独立v3/v2克隆库，未修改原验收库、预览库或线上；初始与其他验收并行的污染数据不计入性能基线。

定位到两个随历史job数量增长的内部扫描：task_links关联触发器读取单member时，其RLS构建全部可见job集合；既有观测复用探针的来源/目标授权也各构建一遍历史job集合。单成员PK读取36,550条job，20项空复用探针读取74,856条job。新增0045迁移只将5个相关策略改成等价父表PK关联EXISTS；原父表强制RLS、企业/采集员/私有subject限制、研究读取隔离、科学触发器、列授权和业务事实不变。旧0044不重写。

同一诊断路径修改前415项18.2119秒，修改后五轮4.1983、4.3848、4.0330、4.0050、4.1839秒，中位4.1839秒、P95（5点nearest-rank）4.3848秒，SQL均683条。确认回执2.4805–2.8303秒。五轮历史job从39,421增至41,081，历史task从41,155增至42,815，没有清空存量；每轮最终只读核对249/166任务均已下发。上一节14秒/676 SQL是旧存量时点和先直接物化20项的另一探针路径，不混作同路径基线。

22批task_links INSERT SQL合计12.8969秒→中位0.6615秒，既有事实探针1.1938秒→中位0.0285秒；成员PK读取36,550→1条job、30.989→0.052毫秒，空复用探针74,856→0条job、57.312→0.100毫秒。正式防退化测试检查实际扫描行数，不依赖CI墙钟。

迁移对照在真实低权角色下检查9种身份、7类关系表，0044/0045的可见集合及非法关联写入拒绝结果完全一致；历史事实摘要、强制RLS、策略角色/命令、表列授权、研究根授权与全部科学触发器原文一致。空库0001→0045、Alembic check零差异与运行角色已验证。旧0043恢复测试补齐“先独立验0044恢复、再升0045执行head检查”，避免旧head假设失效。

本轮只新增0045生产迁移，新增2份RLS执行计划/授权对照测试，更新2份迁移测试和两份设计记录；应用/API契约保持上一轮实现。最终相关真库回归、Node、Ruff及34文件头汇总见新增诊断记录。本轮版本仍0.5.31，没有提交、推送、打tag、构建镜像或部署。

最终逐例回归：v3 139/139与v2 79/79，合计218个不同公开用例全部通过、0缺项、0失败、0跳过。v3首批87通过后发现旧迁移测试仍在0044执行head检查，修正为先验0044信号再升0045后，余下52通过；首次失败保留，按各JUnit最新结果与重新collect清单核对。加强“包含过滤掉的行”计划断言后又单独复核2项通过，不重复加数。18个Node文件334通过；Ruff、git diff --check、自有Python文件头34项通过。最终只读回查0045，check零差异与运行角色验证通过。原始计时、执行计划、日志、逐项覆盖清单和最终库状态位于私有 `.scratch/manual-dispatch-20261211/`，准确命令及文件范围见专项报告。

## 15. v0.5.32发布范围

2026-12-11获准发布上述已验收实现，发布版本为0.5.32，数据库升级链为0043→0044→0045。公开变更限定应用、迁移、测试、精确列授权示例、两份设计记录、下发进度对接文档及版本声明，共37文件；私有运维配置、dump、原始日志和无关未跟踪资料排除。发布制品须从同一公开提交构建并核对Git/本地/wheel/运行安装文件全集字节一致。

切换验收继续采用既有真实业务记录：批次和单研究dispatch四分类计数守恒、旧版本全部排空后的待下发信号幂等补齐、后台完成情况、四worker及独立手工轮询线程、历史D01三组统计。生产备份、迁移窗口与精确镜像/Job身份单独保存在私有发布记录，不写入公开配置或样例。以下载dump或版本号代替业务验收均不算完成。
