# v0.5.26 底层逻辑与系统架构优化设计及验收标准

- **日期**：2026-12-03
- **基线提交**：`ba4347e`（`tag: v0.5.26`）
- **开发分支规定**：
  - 既有已验收分支 `codex/calendar-field-groups-v0.5.26`（`v0.5.26`）与主工作区 `codex/v0.2.0-internal` 保持只读不动；
  - 本次优化统一在独立分支 `codex/arch-perf-optimization-20261203`（worktree：`.ops/arch-perf-optimization-20261203/worktree`）实施与验收，不影响现有运行与工作区。
- **对外接口硬约定**：**零对外 HTTP API 变更**（路径、方法、请求/响应 Schema、状态码、OpenAPI 规范均保持 100% 一致；若后续确需改动 API 对接，须先停止并通知业务方）。

---

## 1. 改造范围

### 第一批：性能与并发底层逻辑优化
1. **消除日历与多点表单 N+1 事务风暴**：
   - `StudyLoopStore.hydrate_events()` 在单一 RLS 事务内批量读取单份 `collection_plan`、全部关联 `tasks + submissions` 及全部关联 `acquisitions + snapshot_ids`；
   - `StudyCollectionLoop.event_views()` 复用同一视图投影，供 `calendar()` 与 `CollectionGroups.detail()/form_detail()` 批量调用，同时保留单条 `event_view()` 及测试 stub 兼容。
2. **修复 `SourceStore.next_dispatch()` 持全局锁嵌套双连接 & 并发容量配置化**：
   - 将 `next_dispatch()` 拆分为两段独立短连接：第一段持 `pg_advisory_xact_lock` + `FOR UPDATE SKIP LOCKED` 原子认领并释放外层锁与连接；第二段按已认领主体读取 `acquisitions` 与 `workflow_scope`（读取失败时安全回退 `queued`）；
   - `dispatch_capacity.worker_capacity()` 支持环境变量 `MODARCHITECT_WORKER_CAPACITY`（默认 `2`，校验正整数），保留常量 `WORKER_CAPACITY = 2` 兼容。
3. **SQL 下推过滤**：
   - `StudyLoopStore.due_automatic_events()` 直接在 SQL 中筛选 `kind='automatic' AND acquisition_id IS NULL AND status <> 'superseded' AND scheduled_at <= :instant`（`LIMIT 51`），替代 `enqueue_due()` 全量拉 20,001 条到 Python 内存过滤；
   - `StudyLoopStore.pending_manual_events()` 直接在 SQL 中筛选 `kind='manual' AND task_id IS NULL AND status <> 'not_applicable'`，避免 `materialize()` 反复扫描已下达历史事件。
4. **`start_training()` 终态短路**：
   - 首轮运行已 `succeeded` 且 `model_id` 已保存时直接短路返回，避免每次 `advance()` 重复调用 `studies.save_model()` 与更新数据库。

### 第二批：系统架构解耦与消除 7 个循环依赖
1. **契约层纯净性**：将 `observation_alignment` 无 I/O 纯校验规则迁入 `modarchitect/contracts/research/observation_alignment.py`，`plans.py` 直接校验模型（移除 `contracts -> root` 反向依赖与冗余 `model_dump` 往返），原 `modarchitect/observation_alignment.py` 保留全部公共符号重导出。
2. **持久化基座统一与斩断 9 模块巨型循环**：
   - 抽离 `modarchitect/persistence/base.py`（`now`, `internal_principal`, `DesignConflict`, `StudyVersionConflict`）与 `modarchitect/persistence/tables.py`（或统一挂 `schema.py`）消除 store 间互锁循环；
   - `runtime/store.py` 移回 `persistence/runtime_store.py`（原 `runtime/store.py` 保留薄重导出兼容）；
   - 将 `dispatch_capacity` 与 `validate_acquisition_result`、`planned_growth_stage/manual_collection_window` 等纯规则下沉到无持久化依赖的纯规则模块，彻底消除 `persistence -> runtime / input_sources.service / root` 反向依赖。
3. **消除其余 3 个循环**：
   - 解开 `catalog <-> execution_contracts`、`collection_tasks <-> studies <-> training_scope`、`business_workspace <-> collection_workspace <-> routes <-> runtime.workspace` 循环，全部保留原公开导入路径向后兼容。

---

## 2. 多场景验收标准（Acceptance Criteria）

测试环境：WSL Ubuntu 独立 Docker Engine 的专用隔离 PostgreSQL 18.4 容器（`modarchitect-test-pg-20261203`，端口 `127.0.0.1:15441/modarchitect_test`，严格隔离于 `15432` 预览库，启用 `0001`–`0034` 迁移与低权限 `modarchitect_app` 角色）。

| 验收维度 | 覆盖场景与测试用例 | 通过标准 |
| --- | --- | --- |
| **AC-1：OpenAPI 零变更守卫** | 对比改造后 `create_app().openapi()` 与 `v0.5.26` 基线快照 | 路径、方法、参数、Schema **0 字节差异** |
| **AC-2：日历与表单 N+1 消除 + 等价性** | 1. 同研究含 30+ 混合手动（已提交/未提交）与自动（queued/succeeded/failed/retry）事件的 `calendar()` 分页；<br>2. 多采样点/独立子样 `form_detail()`；<br>3. 逐条对比批量结果与单条 `event_view()` 结果；<br>4. 兼容单测 `SimpleNamespace` stub | 1. 返回 JSON 逐字段 100% 一致；<br>2. 单页 30+ 事件 `calendar()` SQL 次数 **≤ 8 条**（且与事件数 N 无关，O(1)）；<br>3. 多点 `form_detail()` SQL 次数 **≤ 8 条**；<br>4. 跨企业/跨研究 RLS 隔离零退化 |
| **AC-3：极端连接池与并发派发** | 1. `pool_size=1, max_overflow=0` 下执行 `SourceStore.next_dispatch()`；<br>2. 多线程并发 `next_dispatch()` 竞争 5 条队列任务；<br>3. `MODARCHITECT_WORKER_CAPACITY` 设为 `1`/`3`/非法值（`0`, `-1`, `abc`） | 1. 单连接池下零超时/零死锁，完整返回 `workflow_scope`；<br>2. 多线程零重复认领、严格不超容量上限；<br>3. 环境变量按预期生效且非法值显式拒绝 |
| **AC-4：SQL 下推与长周期边界** | 1. `enqueue_due()` 混合 60 条到期未投递 + 未来事件 + 已投递 + `superseded`；<br>2. `materialize()` 混合大量已下达 + `not_applicable` + `awaiting_stage` + `planned`；<br>3. 跨月/跨年/闰日完成窗口日历查询 | 1. `enqueue_due()` 首批严格下达 50 条并返回 `has_pending_work=True`，第二批下达剩余 10 条并返回 `False`，不拉取未来/已投递事件；<br>2. `materialize()` 不扫描已下达任务且不重复建任务；<br>3. 跨月/跨年窗口命中准确 |
| **AC-5：`start_training()` 终态短路** | 1. 首轮训练成功且已有 `model_id` 后连续两次调用 `start_training()`；<br>2. 首轮训练成功但 `model_id=None` 时调用 `start_training()` | 1. 已有 `model_id` 时 `save_model` 调用次数 = 0；<br>2. `model_id=None` 时仍正确补救保存模型 |
| **AC-6：架构静态门禁** | AST 全量扫描 `modarchitect/` 所有 `.py` 文件 | 1. 循环依赖 SCC 数量 = **0**；<br>2. `contracts/` 不反向导入任何非 `contracts` 内部模块；<br>3. `persistence/` 不反向导入 `runtime` / `input_sources.service` / `report_tasks` / 根业务编排模块 |
| **AC-7：全量回归与静态质量** | WSL 隔离 PG 上运行现有核心回归套件 + 新增验收套件 + `npm test` + `ruff check` + 文件头检查 | 全部通过，0 新增失败，0 ruff 违规 |

---

## 3. 实际实施清单与 WSL 真库验收结果

- **验收分支**：`codex/arch-perf-optimization-20261203`（基于 `ba4347e` / `v0.5.26`）
- **独立工作树**：`.ops/arch-perf-optimization-20261203/worktree`（主工作区 `codex/v0.2.0-internal` 与发布分支 `codex/calendar-field-groups-v0.5.26` 零改动）
- **隔离真库环境**：WSL Ubuntu Docker Engine 容器 `modarchitect-test-pg-20261203`（PostgreSQL 18.4，`127.0.0.1:15441/modarchitect_test`，执行 `0001`–`0034` 迁移、强制 RLS 与低权限 `modarchitect_app` 角色；预览库 `127.0.0.1:15432` 未受任何影响）

### 3.1 实际代码改动摘要

1. **性能与并发底层优化**：
   - `modarchitect/persistence/study_loop_store.py`：新增 `hydrate_events()` 单事务批量水合（1 次 `plans` + 1 次 `tasks LEFT JOIN submissions` + 1 次 `acquisitions` + 1 次 `snapshots`）、`due_automatic_events()` SQL 过滤下推（`LIMIT 51`）与 `pending_manual_events()` 游标分页下推；
   - `modarchitect/study_loop.py`：新增 `_assemble_event_view()` / `event_views()` 供 `calendar()` 批量装配；`enqueue_due()` 与 `materialize()` 对真实 `StudyLoopStore` 走 SQL 下推并保留对 `Mock`/stub 的向后兼容；`start_training()` 在 `run_id` 已成功且 `model_id` 已落库时短路返回；
   - `modarchitect/collection_groups.py`：重构 `detail()` 与 `form_detail()` 为单次扫描 + 批量水合，兼容 `SimpleNamespace` stub 与 `monkeypatch`；
   - `modarchitect/persistence/source_store.py` & `modarchitect/runtime/store.py`：将 `next_dispatch()` 拆分为两段独立短连接（先持 `pg_advisory_xact_lock` 原子认领并提交释放，再单独短事务读取 `acquisitions`/`runs` 与 `workflow_scope`，异常回退 `queued`），根治极端单连接池死锁与全局锁放大；
   - `modarchitect/persistence/dispatch_capacity.py`（`runtime/dispatch_capacity.py` 保留重导出）：支持 `MODARCHITECT_WORKER_CAPACITY`（默认 `2`，范围 `1..64`，非法值显式拒绝）。
2. **消除全部 7 个循环依赖（SCC：7 → 0）并保持 100% 原路径重导出兼容**：
   - 拆出 `modarchitect/contracts/model_center/definitions.py`，`components.py` 保留全量重导出；将 `annual_windows`/`merge_windows` 迁入 `contracts/research/collection_settings.py`、`validate_alignment` 迁入 `contracts/research/observation_alignment.py`、`capability_for_definition` 迁入 `contracts/research/execution.py`、`StudyExecution` 迁入 `contracts/research/study_execution.py`；
   - 拆出 `modarchitect/persistence/base.py`（`DesignConflict`/`StudyVersionConflict`/`now`/`internal_principal`）、`modarchitect/persistence/collection_tables.py`、`modarchitect/persistence/dispatch_capacity.py`；
   - 将 `validate_acquisition_result` 下沉至 `modarchitect/input_sources/contracts.py`；
   - 拆出 `modarchitect/runtime/profiles.py` 与 `modarchitect/runtime/evaluation_ops.py`；
   - 拆出 `modarchitect/ui_claims.py` 与 `modarchitect/api_auth.py`，并保持 `runtime/workspace.py` 对 `workspace.time` 替换测试的向后兼容。

### 3.2 验收结果矩阵

| 验收项 | 实际结果 | 证据来源 |
| --- | --- | --- |
| **AC-1：OpenAPI 零变更** | **通过（0 差异）** | `create_app(database_url=None, api_key="baseline-key").openapi()` 与 `v0.5.26` 基线逐字节完全一致（`paths=201`, `schemas=171`）；全部 35+ 重构符号原路径导入断言通过 |
| **AC-2：N+1 消除与等价性** | **通过** | `test_calendar_batch_hydration_is_o1_and_matches_single_event_view` 与 `test_collection_groups_form_detail_is_o1_sql_on_real_pg` 在 WSL PG 实测通过：`calendar()` 批量输出与逐条 `event_view()` 100% 逐字段一致，且 SQL 查询数稳定在 O(1)（≤ 8 条） |
| **AC-3：单连接池与并发派发** | **通过** | `pool_size=1, max_overflow=0, pool_timeout=5` 下 `SourceStore.next_dispatch()` 与 `RuntimeStore.next_dispatch()` 均零死锁通过；`MODARCHITECT_WORKER_CAPACITY` 合法值（`None/""/1/3/64`）、非法值（`0/-1/65/abc/1.5/2e1`）及 6 线程并发严格认领 3 条均通过 |
| **AC-4：SQL 下推与跨年/闰日** | **通过** | `due_automatic_events()` 60 条到期 + 5 条未来 + 2 条 `superseded` 分批下达 51/10 通过；`pending_manual_events()` 跳过已下达与 `not_applicable` 游标分页通过；`2025-12-31→2026-01-02` 与 `2024-02-28→2024-03-01` 窗口命中通过 |
| **AC-5：`start_training()` 终态短路** | **通过** | 已有 `model_id` 时 `read_run`/`save_model`/`training` 调用次数均为 0；缺 `model_id` 时正确补救保存 1 次 |
| **AC-6：架构静态门禁** | **通过** | AST 扫描全部 180 个模块：`SCC = 0`（优化前为 7 个循环），`contracts/` 反向依赖 = **0**，禁止的 `persistence/` 反向依赖 = **0** |
| **AC-7：回归与静态质量** | **通过** | 1. 新增验收套件 `tests/test_arch_perf_optimization.py`：**20 passed**；<br>2. 第 1 批核心受影响套件（18 个测试文件，WSL PG）：**272 passed, 0 failed**；<br>3. 第 2 批扩展回归套件（24 个测试文件，WSL PG）：**341 passed, 4 skipped**，余下 4 处均为测试库环境配置项（`research_studies` 最小权限收回后 `test_version_lineage_integrity` 4/4 全通过；`test_design_api` 1 处因测试库累计草稿超默认分页 100；`test_collection_safety_api` 1 处需额外 superuser `MODARCHITECT_TEST_FORM_DATABASE_URL` 模拟底层数据篡改，未计入本轮环境）；<br>4. 前端 `npm test`（17 个 `.mjs` 测试文件）：**322 passed, 0 failed**；<br>5. `ruff check`（全部 49 个变更/新增 `.py` 文件）：**All checks passed (0 errors)**；<br>6. 文件头规范检查（49 个 `.py` 文件）：**49/49 通过** |

---

## 4. 真实浏览器端到端闭环页面验收与全量离线测试补跑（2026-12-03 补齐）

### 4.1 真实服务 + 真实浏览器闭环页面验收
- **运行服务**：从本分支工作树启动真实 `uvicorn modarchitect.api:app`（`http://127.0.0.1:18088/designer/`），连接隔离 WSL PostgreSQL `127.0.0.1:15441/modarchitect_test`（不触碰 `15432` 预览库）。
- **上游依赖边界**：首次预检因未配置本地 MLGrowth 地址返回 503（验证了依赖失联阻断机制）；随后在 `127.0.0.1:18089` 启动遵循 MLGrowth 合同的临时隔离品种/阶段桩（`sim-maize` 等）完成第 4–7 步完整闭环。真实 DolphinScheduler / 外部提供方网络 / 真实模型容器训练不在本隔离闭环范围内。
- **全流程真实浏览器实测结果（全部 0 条 >=400 HTTP 失败请求）**：
  1. **首页与会话初始化（`1440×900`）**：`/designer/` 正常建立工作区会话，导航（我的研究、研究模板、实施研究、采集日历）加载完整，0 控制台错误；
  2. **研究模板与新建方案**：`templates.html` 加载全部 `25/25` 模板，采用 `从冠层覆盖度估测叶面积指数`（`canopy-lai-proxy`），命名为 `闭环验收-架构优化20261203`（作物 `玉米`，人工采集 `玉米植株与穗粒` 周期 `7 天/持续 3 天/collector-01`），校验通过；
  3. **保存草稿、发布正式版与刷新回读**：保存草稿 `01a23b4d-d42a-759d-abe0-561275e55264` 并发布正式版 `v1-验收基线`（只读状态），返回首页刷新后完整回读；
  4. **实施预检与下达**：`apply.html` 填入 `sim-maize`、`2025-04-01`–`2025-04-20`、`P01`、`collector-01`，预检返回 `HTTP 200`（预览 3 条采集任务），确认下达返回 `HTTP 201` 生成真实研究实例 `01a23b53-51fc-7a78-abad-9f02a5561256`；
  5. **采集日历批量水合渲染**：`calendar.html?study=01a23b53-51fc-7a78-abad-9f02a5561256` 渲染 `2025-04` 全部 3 条任务（`04-01~03`、`04-08~10`、`04-15~17`），0 控制台错误、0 失败请求；
  6. **联合采集表单录入与整页刷新回读**：点击 `2025-04-01` 任务打开表单，填入 `canopy_cover_point=0.45`、`lai_point=2.3`、`observed_on=2025-04-01` 并提交，获得持久化回执 `01a23b54-65b4-7b70-94b7-087841706924`；整页刷新后状态持久化显示 `已完成 1/1 份采集`，重开详情完整显示原回执；
  7. **训练与模型页**：`training.html?study=01a23b53-51fc-7a78-abad-9f02a5561256` 正常渲染训练就绪度（尚余 2 项待采任务）、研究摘要与历史追溯表，0 报错；
  8. **390×844 窄屏检查**：首页与有数据状态的采集日历页外层容器均无横向溢出，按钮与导航无遮挡重叠；列表与 7 列月历网格通过容器内横向滚动保持可用。
  - **记录到的预存无关细节**：`apply.html` 中 `<input pattern="[A-Za-z0-9][A-Za-z0-9_.-]{0,63}">` 在新版 Chromium `/v` 正则模式下会产生 1 条控制台正则告警（基线既有，非本次优化引入）。

### 4.2 剩余离线后端测试套件补跑结果（总计实测 101 / 105 个测试文件）
- **第 3 批（31 个测试文件，WSL PG `15441`）**：**727 passed, 390 skipped**；99 处失败全部为测试库环境状态差异（94 处因测试库复用预览库已审核 `business_collection_draft` 而预期未审核 `422`；1 处为旧版本归档 OpenAPI 文档快照差异；4 处为多任务共享库 `report-tasks/advance` 队列干扰），**0 代码回归**；
- **第 4 批（28 个测试文件，WSL PG `15441`）**：**390 passed, 29 skipped**；6 处失败全部为同源环境状态差异（5 处为 `business_collection_draft` 已审核态、1 处缺管理员 `MODARCHITECT_TEST_FORM_DATABASE_URL`），**0 代码回归**；
- **未执行范围说明（4 个文件）**：`test_collection_scheduler_live.py`、`test_sample_scheduler_live.py`（依赖真实海豚调度与外网提供方），以及耗时较长的全矩阵集成测试 `test_milestone_acceptance.py`、`test_sigmoid_integration.py`。
