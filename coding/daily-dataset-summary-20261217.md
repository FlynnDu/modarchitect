# 每日候选数据集与摘要读取

2026-12-17。依照 wiki/index、作物建模开发标准、GLOSSARY、研究关系审查与工程规范，复核 t25-input-generation、daily-research-dolphin-contract、既有 0049/0050 和三端入口。沿用授权范围、有效业务日、来源、成员、修订、分区、门槛和实际训练输入幂等。用户要求由海豚定时构表。页面、兼容查询、训练弹窗和提交都不能代替调度。以已登记范围逐步切换，未获准的科学关系不扩大资格。

## 关系审查

| 研究及组件输入 | 来源、任务与校验 | 采用决定 |
| --- | --- | --- |
| 既有玉米手工研究，observations 表输入 | soil_nitrate_n_0_20cm 与 lai 按准确版本和原采样单元，沿用表单单位、任务、回执、共享采用、修订、作废与质量检查 | 复用 scope_readiness、daily_model_table 和训练校验，不增组件和表单。独立地块仅参与独立验证，原件跨分区仍拒绝。 |
| 马铃薯阶段探索 potato_growth_v1 | 同阶段土检氮磷钾、同一样方块茎干物质和鲜重，按 potato_growth 原先对窗口、采收占用、品种阶段和气象快照的准确限定 | 不放宽原规则。自动来源成功与替换必须可使旧代失效，缺源、错点、跨阶段、未登记或不满足授权不得回落现场算。 |
| 番茄坐果估测 | 见 tomato-wide-benchmark-20261217.md 的点位四项、同日样株坐果数与版本矩阵 | 同模板复用原构表函数和范围校验，新增适用范围单独验证。 |

## 实施与验证

1. 独立海豚实例按上海逻辑日触发，按既有分页协议推进已登记范围。禁用原主动扫描构表。复用平台时区、实例验证、RLS、租约与发布。同批重放不刷新未变化的材料。跨日和迟到任务保守拒绝。
2. 资料与运行分别维护。当前代有效时以轻量摘要驱动界面，查询只取一次结果行，不读全量。当前候选与历史冻结分列。修订要进入变化提示。核验有效输入、授权和同一代后才允许冻结。运行变化不需要重新聚合观测。
3. 只在专用测试库验证迁移。复跑隔离 HTTP、SQL 计数、撤权、并发和旧代拒绝。真实海豚须在隔离服务另验。正式发布须先扩 PostgreSQL 与 Research，再接 AgentP 和 SONO，停用按范围关闭新提交，保留旧证据。

## 12 月 17 日实施记录

- 0051 在隔离库升级。保留强制行隔离、摘要哈希、租约和冻结路径。训练运行不再推进输入代次。来源取得、结果状态及替换关系更新输入版本。同范围换代时只保留一份上次成功摘要供核查。该摘要不能作为当前提交依据。尚无独立调度批次账本。
- Worker 的 `POST /collection-tick` 接收 `purpose=overview` 和海豚内置 `scheduler_instance_id`。复用 `X-Collection-Trigger-Key` 的校验、`/internal/v1/collection-calendar/trigger` 和调度实例回查。配置 `MODARCHITECT_DS_OVERVIEW_WORKFLOW` 和 `MODARCHITECT_DS_OVERVIEW_VERSION`，暂以独立上海时区 03:00 工作流为验收合同。拒绝手动、错误工作流或版本、过期逻辑日。旧轮询停用。部分阻断时其余研究照常推进，整批返回失败。未知结果要先核实。未连接真实海豚。
- 按准确成员、采用范围、修订和有效日期窗口生成输入身份。上一日截止，最后一个地块结束后不因换日单独增加代次。每日复核同代通过才延长有效期，保留构建时间。午夜过期至当日发布或复核通过前只给等待状态。活跃窗口变化、新资料或规则变化仍走全量。规则或算法变化需同步更新日构建输入版本。
- `GET /api/v1/research/studies/{study_id}/published-overview?view=overview` 只投影一次结果行，仍核验授权、业务绑定、成员和输入。提交资格用已核准方案主键和请求身份查询训练状态。摘要不取 content_json。已登记范围的训练只允许消费复核过的同代材料。未登记路径兼容旧协议。
- 复用 validate_members 逐成员授权后的训练和独立测试分区，去掉主研究及独立测试成员的重复读取。构表与冻结各自再核验角色、区划、观测原件及时间边界。
- 核验顺序为 PostgreSQL 隔离迁移、Research API/Worker/dispatcher、AgentP、SONO、海豚隔离联验，最后按范围开启。停用时拒绝旧代训练，保留已有冻结历史与留存。
## 改动和验证入口

| 位置 | 改动及验证 |
| --- | --- |
| `persistence/migrations/versions/0051_daily_overviews.py`、`persistence/overview_store.py`、`persistence/growth_pipeline_store.py` | 版本触发、同范围上次摘要、单次小投影、新修订标志 |
| `collection_scheduler.py`、`contracts/research/collection_settings.py`、`runtime/scheduler.py`、`runtime/worker.py`、`persistence/study_loop_store.py` | 独立工作流与上海 03:00 核验、停旧轮询、范围分页和失败统计 |
| `overview_refresh.py`、`study_overviews.py` | 发布、核验、已结束季次复用、同输入运行资格 |
| `studies.py`、`study_loop.py`、`study_loop_routes.py`、`training_scope.py`、`dataset_snapshots.py`、`growth_pipeline.py` | 关闭用户侧构表入口、复用已核实成员、分区及同代冻结 |
| `tests/test_study_updates.py`、`tests/test_current_overview.py`、`tests/test_collection_worker.py`、`tests/test_collection_timing_policy.py`、`tests/test_growth_scope.py`、`tests/test_cross_frequency_alignment.py` | 运行和输入变化、直接构表拒绝、授权撤销、部分阻断、闭季续期与番茄真实目录联验 |

2026-12-17。独立测试库 0050 → 0051。玉米 24 组样本摘要，预热后各 50 次。已授权单行查询 P50 为 0.68 ms，包含授权和运行核对的应用内 HTTP P50 为 24.78 ms。每请求读取摘要由 2 次降至 1 次。关闭读取时的构表函数并监测 SQL，无大表材料读取及写入。番茄两地模拟数据各 6 组，合并发布 12 组。隔离测量不能代表生产容量。

最终隔离回归 153 项通过，无跳过，1 条警告。复验命令如下，需在新建的专用批量测试库安装 v3 目录并提供对应低权限测试连接及仅供故障注入的迁移连接。

```powershell
python -m pytest -q tests/test_cross_frequency_alignment.py::test_daily_tomato_candidate_uses_the_same_point_and_plant_alignment tests/test_study_updates.py tests/test_current_overview.py tests/test_published_overview.py tests/test_training_submission_feedback.py tests/test_collection_timing_policy.py tests/test_dataset_snapshot_prebuild.py::test_real_queue_failure_rolls_back_snapshot_run_queue_and_initial_binding tests/test_growth_scope.py tests/test_training_scope.py tests/test_independent_test_pipeline.py tests/test_collection_worker.py -rs
```
