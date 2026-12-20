# 2.0 人工采集物理存储与高密度点位读数

2026-12-17。按 GLOSSARY、wiki/index、作物建模标准、research-relationship-review 和工程规范审查。承接 single-study-daily、daily-dataset-summary、既有 0038 共享作业与授权采用、0042 既有观测采用及 0050/0051 输入版本。只在本机 15457 的隔离库实施。先在独立测试克隆验证迁移。原始数据、旧回执、已发布历史和旧目录合同不得覆盖。

## 读写边界

- 目录从 business_collection_draft 读准确版本、字段和资格，原 manual_obs_* 表只承载旧合同。过去的 research_obs_* 手工归档按原回执回读，独立自动来源保留原快照协议。新人工采集项从受管 profile 导向 research_shared_*，表单、作业、旧任务和 Excel 复用同一共享提交与采用，丢失共享关联时拒绝回退老表。不要改历史 profile 签名或复制旧证据。旧表不做破坏性物理合并。
- 番茄 tomato-microclimate-fruit-set 使用同一研究地块、季次、品种与 P01 点位。manual_tomato_micro_environment 的冠层 PPFD、CO₂、10 cm 根区温度、基质体积含水率按原单位和日均规则输入。manual_tomato_plant_growth_survey 在同日同点固定样株上采集坐果数，目标不参与高频聚合。研究原有模板、组件、尺度、配对、质量和 5,000 组模型行限制不变。
- 原采集项仅表达一批最多 200 个独立观测，无法表达一次仪器观测的有序读数。扩展原作业提交接口，一个点位实测日的序列使用一个稳定观测头和一次不可变回执，数值逐行写进同一 research_shared_micro_environment 表。结果批次及读数序号确定原始行。普通结果序号为 0。只接受已授权的 point、原位微环境全列、同日 mean。单位、范围、实际日期、输入摘要和使用资格均校验。无预先汇总的替代行，不复制每个读数的身份到四条冗余 JSON 中。
- 数据库复用现有数值约束、强制行级权限、只追加、作业与采用关联。对批量写入按整条 SQL 验证作业、读数连续性及归属。后台在原采用读取口聚合正式明细，按数值摘要及完整序列摘要核验。授权失效、输入修订和错代冻结继续拒绝。新模式启用前先升所有读端，出现问题停收新批次，保留已入库事实。

## 验收

用正式 HTTP 入口写 1,000 万个有序读数和独立目标，按研究反查实际结果表，原始表计数不含目标和历史研究。隔离压测不上线业务资格。海豚真实触发只调用 Worker，无导入或预处理代理业务。计时分开记录入库、后台构表、摘要和冻结，核对样本、SQL、血缘、校验和、错误与重复。禁用在摘要或冻结请求里重扫原始值。测单研究同代重放和历史兼容。

## 实施与兼容

0052 为微环境结果增加 reading_no，主键为 (result_id, reading_no)。部署先迁移 Research PostgreSQL，按 coding/deployments/examples/app-grants.sql 校验低权角色，再升级 Research API、构表与训练读端，最后允许仪器客户端使用作业提交的可选新格式。已有采集客户端继续用 observations。保留共享作业关联、冻结原单位、持续采集与证据核验。0053 只修改当前准确采集项的 storage_relation。历史归档登记、既有原件、自动来源以及目录旧版本保持可读。新登记的合同使用正式表。已有审查证据只用于核对原登记，不给新项追加资格。

- POST /api/v1/research/collection-jobs/{id}/submission 复用原本人作业、修订校验与幂等。point_readings_v1 接受一份每日同点原件，2 至 500,000 行，读数字段不超过 8,000,000 字符。四个数字列顺序由 point_readings.CODES 固定，必须显式声明列与单位。只接受原位微环境完整连续数值列的 mean 合同。没有各条的独立时间戳，不能把序列拆解为不同观测日期或独立样株。复用时仍检查每个成员的日聚合规则。
- 采集路径走 shared_collection，核对全部行格式和极值、单位、日期、数值域，保存顺序摘要、字段摘要及原值。shared_observation_reader 负责批量读取，逐观测头复核采用和完整性。生产数据库脚本不含压测逻辑。单份、批量、既有采用和作业详情共用同一校验。新式数据一旦存在不得降级回旧主键，回退时关闭序列入口并保留支持新行格式的读取服务。
- 原有 manual_obs_*、research_obs_* 历史表留在原位置，按原引用回查。本次未调整 SONO、AgentP 的协议或部署。新仪器协议只在 Research 作业接口验证，尚未验证经网关的批量传输和限额。

## 2026-12-17 隔离验证结果

- 低权真实库正例为单研究 01a282d3-22a5-7419-ab59-f297440f66dc。25 个微环境实测日乘 400,000 个有序读数，另 25 个实测日的样株坐果数目标。首次运行前独立录入 50 份作业原件，HTTP 约 299.603 秒。由 0052 上的实际作业入口直接写正式数值列，原始序列不在回调内导入。品种登记用隔离服务，研究、作业、采用、数据库和调度为真实代码。
- 上海 15:14 和 15:16 两个独立真实海豚日计划均为 SCHEDULER / SUCCESS。首轮工作流 36 秒，Worker 30.833 秒，含 T6 全量构表与发布 30.650 秒，其中微环境明细单条查询聚合与摘要复核 29.155 秒。31 次摘要投影 P50/P95 为 0.584/1.203 ms，带授权 Research HTTP 为 25.396/30.734 ms。冻结及入队 212.772 ms，错代及重复均返回 409，重放读取明细 0 行，未生成新快照。各阶段包含下级耗时。
- 0053 在独立克隆验证升级、退回 0052、再升级。190 个当前人工项对应 27 张表，另外 94 个历史或来源条目不变。两版已登记档案复核新增项和新增映射均为零。独立低权限 SQL 在目录升级前后核对 25 天、10,000,000 条明细和 125 个冻结值全部一致。最终读端在只读事务再次复核 50 份采用和 25 份序列。20 组训练、5 组开发验证、0 组独立测试，未触发实际训练。
- 反例包含错误单位、错误列顺序、实测日越界、非数字、超限水分、错人、同键改值、单行误用序列、类型行缺失与同代防重。压测范围没有涵盖千万独立回执、全模板和多研究并发。时延未设通过预算。

### 回归指令

在专用克隆执行，人工派发单独使用 dispatch 测试库。禁止把迁移、损坏注入或派发回归指向保留千万读数的库。通过应用角色、迁移角色、归档回滚测试角色分别提供隔离连接。三组分别 157、104、24 项通过。

```powershell
python -m pytest -q tests/test_daily_scheduler.py tests/test_cross_frequency_alignment.py::test_daily_tomato_candidate_uses_the_same_point_and_plant_alignment tests/test_study_updates.py tests/test_current_overview.py tests/test_published_overview.py tests/test_training_submission_feedback.py tests/test_collection_timing_policy.py tests/test_dataset_snapshot_prebuild.py::test_real_queue_failure_rolls_back_snapshot_run_queue_and_initial_binding tests/test_growth_scope.py tests/test_training_scope.py tests/test_independent_test_pipeline.py tests/test_collection_worker.py
python -m pytest -q tests/test_batch_shared_migration.py tests/test_shared_readings.py tests/test_curated_templates_and_collection_v3.py tests/test_collection_archive_catalog.py tests/test_collection_archive_storage.py tests/test_shared_legacy_entries.py tests/test_shared_collection_jobs.py tests/test_shared_collection_datasets.py tests/test_shared_existing_observation.py tests/test_shared_late_study_reuse.py -rs tests/test_shared_collection_database.py
python -m pytest -q tests/test_manual_dispatch.py
```

合并单回执与批量读取分支后，再跑关联 44 项均通过，另加 4 项 SQL 次数、回执等价和摘要损坏回归通过。44 项已包含于前三组，合计 289 项不重复测试。20 个 Python 文件头检查和变更空白检查通过。

```powershell
python -m pytest -q tests/test_shared_readings.py tests/test_shared_collection_database.py tests/test_shared_legacy_entries.py tests/test_shared_collection_jobs.py tests/test_shared_collection_datasets.py tests/test_shared_existing_observation.py tests/test_shared_late_study_reuse.py tests/test_cross_frequency_alignment.py::test_daily_tomato_candidate_uses_the_same_point_and_plant_alignment tests/test_study_updates.py tests/test_dataset_snapshot_prebuild.py::test_real_queue_failure_rolls_back_snapshot_run_queue_and_initial_binding
python -m pytest -q tests/test_shared_readiness_performance.py -k "accepted_shared_receipts or tomato_three_profiles or batch_reader_preserves"
```
