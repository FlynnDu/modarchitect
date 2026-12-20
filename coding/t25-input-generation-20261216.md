# T2 / T5 / T6 既有人工观测试点

基线 7780dc1 加本机 T7、T6。研究关系沿用 [T7 盘点](t7-authorized-reads-20261215.md)和 [T6 对照](t6-current-overview-20261216.md)。按 [研究关系审查](../docs/research-relationship-review.md)检查本次差异。

- 复用已发布玉米方案及 multivariate_linear_training 修订 2。X 为 soil_nitrate_n_0_20cm@1.0.0，mg_kg，point，Y 为 lai@1.1.0，m2_m2，point。原人工表单及采集项、冻结的录入规则、点位任务、真实回执、类型表原值、来源及日值配对一路沿用。不改品种、方法、制品、训练阈值、独立地块隔离和时间留出。只核工程合同。
- 实施、工作区、明确采用的训练和独立成员、研究版本、企业行权限、业务绑定与活动状态已有真源。复用 validate_members 和已冻结范围；AgentP 发起训练或修改范围前按实际工作区成员重查地块权限。服务端明确登记的试点才进入当前模式，不根据旧日历是否为空推断资格。后台从登记的执行索引恢复企业，只在受权事务访问事实。索引只负责唤醒，不能证明成员归属。
- 旧任务、共享采用、原始数值一经验收不可覆盖。只给已核对稳定原件、单项最终值的人工采用追加更正或作废。复用原录入校验，保留原件、修订、修订值摘要及原因。按可用时刻先选最新再判作废。训练和独立测试均保持原始观测身份，禁止以更正绕过分区或替换历史。未核清的多来源、跨渠道、采收、自动来源和旧缺失身份入口不开放更正。
- 以实际成员输入变化和准确范围驱动代次，已发布结果仍由原领取和条件发布逻辑管理。训练在原设计锁及原冻结事务内复核授权、当前输入版本和已发布材料。缺发布、输入变化、撤销、旧任务晚到必须阻断，失败不留孤立数据集或队列命令。训练与独立评分保持不同指纹。
- 实际事件仅在本机隔离库验证。Q1、Q4、Q5、Q6 未签，不补造季次、日历或外部许可。未接通的无日历新绑定、跨渠道身份、真实农业服务及正式调度不据此签收。


## 实际接入与兼容

1. API 按 `MODARCHITECT_OVERVIEW_STUDIES` 的实施 UUID 白名单选择试点。只有业务主体明确采用或幂等重放范围才登记执行索引。真实权限仍由企业行隔离、已实施对象、工作区、版本、角色、地块分区和活动状态决定。当前限玉米人工采集。独立测试成员进入输入复核和全量摘要，不进入拟合指纹。
2. 已登记范围的业务服务可调用 `POST /api/v1/research/studies/{study_id}/observation-revisions`。正文须明确成员 study_id、submission_id、observation_id、field_code、从 2 递增的 revision、value 和 reason。数值沿用任务单位及冻结校验，显式 null 作废。仅接受带稳定来源的单条日期最终值采用，限已核的硝态氮和 LAI。修订只改变本次采用，原回执按原样返回。当前没有给浏览器或单研究会话增加写权限。
3. 0050 把采用、提交、修订、训练范围、活动状态和运行变化与版本推进放进同一事务。直接变动唤醒锚点，其他成员的变化由版本向量立即阻断旧读，轮询按 30 秒重新检查成员和业务日。该间隔只是本地实现选择，队列繁忙时会等待。API 和 dispatcher 均需显式打开 `MODARCHITECT_READINESS_REFRESH=1`。dispatcher 复用既有独立线程和受信工作请求，调用 `POST /internal/v1/collection-calendar/overview-dispatch`。后台沿用 0049 的短事务领取、租约和同代发布，不在概览中刷新。两个 GET 视图仍独立受 `MODARCHITECT_READINESS_DIRECT`、`MODARCHITECT_GROWTH_DIRECT` 控制。
4. AgentP 提交前读取实时 training-scope。旧合同缺少 overview_generation，保留原请求。新合同空值表示暂不能提交。正整数由 AgentP 带入 expected_generation。Research 在方案锁和原冻结事务中核对当前成员版本、有效期、就绪状态、摘要及候选内容，只有一致才复用原快照、运行和队列逻辑。快照的 overview 留存 generation、input_sha256 及 scope_sha256。每日调度额外核对截止日。停刷或移出配置不会允许原训练入口绕开登记。未新增 AgentP 观测更正权限或浏览器对 Research 的调用。
5. 部署建议依次为兼容的 AgentP、独立 Research PostgreSQL 0049 和 0050、Research API、Research dispatcher。全部就绪再登记获准范围和打开开关。没有执行旧 0048、示例授权或任何发布操作。已有修订时禁止直接降级删除审计记录。需要停用时先停刷新和新提交，保留数据库，不能将已经登记的研究切回无需代次的旧训练。

## 实现位置

- AgentP 在 `internal/logic/model/study_research.go` 复用现有地块权限、请求前置检查和原文留存。回归见 `internal/integration/research_exchange_test.go`，兼容说明见该仓运行与接入及上游数据本地留存。
- Research 的登记和输入事件见 `persistence/training_scope_store.py`、`persistence/collection_tables.py`、`persistence/migrations/versions/0050_study_inputs.py`。修订、批量取值及血缘见 `observation_revisions.py`、`persistence/collection_task_store.py`、`observation_products.py`、`datasets.py`。
- 调度与发布复用 `overview_refresh.py`、`published_overview.py`、`persistence/overview_store.py`、`runtime/manual_dispatch.py` 和 `runtime/scheduler.py`。受权解析、装配及接口在 `study_overviews.py`、`runtime/service.py`、`api.py`、`study_loop_routes.py`。训练共用 `study_loop.py`、`daily_training.py`、`training_scope.py`、`dataset_snapshots.py`、`persistence/dataset_store.py`、`runtime/store.py`、`studies.py`。


## 2026-12-16 本地验证

- AgentP 在独立 MySQL 8.4 上执行 `go test -count=1 ./internal/logic/model ./internal/config` 及 `go test -count=1 ./internal/integration -run '^TestMySQL(TrainingScopeChecksCurrentPlotAndGeneration|ModArchitect533.*|ResearchTrainingRun.*|TrainingWorkerProjectsJournaledTerminalRun.*|Research.*(Exchange|Scope).*)$' -v`。两个包和 6 项集成测试通过。旧代码在模拟撤销独立地块后仍向上游发出 1 次训练请求，新代码为 0 次。待刷新为 0 次，代次 7 冲突时只发 1 次，数据库恰有 1 条带代次和原回执的拒绝记录。上游 HTTP、地块访问依赖采用测试替身。
- Research 隔离 PostgreSQL 16.9，从 0049 空修订状态执行 0050 升级、降级、再升级，另在 0047 副本顺序升级 0049 和 0050。对照 Alembic 元数据，当前结果、执行索引和修订表无差异。专用低权限测试账号只在复验副本补齐原每日调度需要的 last_tick 更新权限，不能修改 owner_json 或更新、删除、清空修订。未运行示例授权脚本。
- 执行 `python -m pytest tests/test_study_updates.py tests/test_daily_training.py tests/test_training_submission_feedback.py tests/test_current_overview.py tests/test_training_scope.py tests/test_published_overview.py tests/test_dataset_snapshot_prebuild.py tests/test_shared_readiness_performance.py tests/test_independent_test_pipeline.py tests/test_summary_read_models.py tests/test_research_lineage_views.py tests/test_training_readiness.py tests/test_growth_scope.py -q -rs`。113 项通过，队列失败回滚的两项因端口与数据库名前缀组合不满足隔离断言而中止。换到 15457 专用 dispatch 测试副本，运行 `python -m pytest tests/test_dataset_snapshot_prebuild.py::test_real_queue_failure_rolls_back_snapshot_run_queue_and_initial_binding tests/test_study_updates.py -q -rs`，5 项通过，其中 3 项复验。另执行 `python -m pytest tests/test_manual_dispatch.py -q -rs`，24 项通过。各批去重共 139 项通过。保留 TestClient 依赖弃用警告。早期测试遗留排队运行会影响后续领取，已让用例消费本次运行并在新副本复验。
- 新增 3 项联验覆盖真实业务 HTTP、强制行隔离、投递、训练队列及本地计算替身。未发布、缺代次和错代次均无快照、运行或队列写入。正确代次一次提交各有 1 条，提交时再次构表 0 次。修订后冻结详情和原始回执不变。构表途中更正，旧发布被拒，重新发布为第 3 代。按两个可用时点分别读到 5、7，作废后不能回退。独立区更改不改变训练指纹，训练区同值修订改变指纹。跨企业、暂停成员、关闭刷新、退出名单、用旧运行入口直接派训均保留负例。调度测试覆盖真实轮询线程及启停，内部 HTTP 与 PostgreSQL 联验单独执行。
- Ruff 和 Python 文件头检查覆盖本次 25 个文件，两个子仓的 `git diff --check` 通过。当前测试对应 A18、A21、A22、N06、N07、V14 的部分工程场景。外部农业授权、无日历绑定、跨渠道同一原件、自动来源、正式调度集群及预算验收仍待联验。没有将这些结果用作 2.0 业务签收。
