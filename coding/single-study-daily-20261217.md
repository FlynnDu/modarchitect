# 单研究每日构表与冻结复验

2026-12-17。承接 daily-dataset-summary-20261217 与 tomato-wide-benchmark-20261217。依据项目导览、wiki/index、GLOSSARY、作物建模开发标准和研究关系审查，沿用登记范围与当代冻结。只在本地独立海豚项目、隔离 PostgreSQL 克隆运行。保留正式默认上海 03:00，调度计划和实例回查共用一个精确到分钟的部署配置，禁止手动实例、跨日、错时、错版本和保留参数覆盖。无需修改外部 HTTP 合同、数据库版本、运行算法和表单目录。

## 关系与规模

只取 tomato-microclimate-fruit-set 固定版本的一个研究，一个地块季次和品种。P01 微环境原位观测按表单版本保留冠层 PPFD、CO₂、10 cm 根区温度、基质体积含水率四个点位输入及原单位。同日 P01 固定样株的坐果数是目标。要求逐日同点配对，保留样株、训练与开发验证分区，不构造独立测试。按既有采集安排和日均规则确认。该密度只测工程容量，无农学代表性或新增采集授权。

一张回执最多 200 条，日历最多 20,000 个事件。单研究 1,000 万条不能直接当作逐条人工回执。隔离试验从真实物理行起算，原始记录关联到当次研究和对应作业，按同点、同日、等大小分组，保留来源和数量核对。只对四个允许 mean 的字段聚合，严禁平均坐果数。经过正式作业验收后进入既有日聚合、配对和构表。原始层仅归验收夹具，不修改运行表或放宽上限。单列原始扫描、回执采用、后台发布、摘要和同代冻结成本，禁止只报最后一段。

## 验收

检查时区、动态时分及默认配置边界，海豚回查实际 SCHEDULER 实例，输出一次工作流结果和服务分段计时。以 SQL 跟踪摘要只读，核对响应代次、训练门槛、落库快照内容和独立计算的输入，旧代与重复提交应拒绝。回滚时下线独立计划并恢复默认配置。其他采集和维护计划不随之改变。

## 2026-12-17 隔离结果

独立 PostgreSQL 16、DolphinScheduler 3.4.1，真实 HTTP Worker 和 API。首次 13:59 与回归并行时机器内存紧张、执行中断，未计入成绩。在新隔离克隆串行复测。14:08 工作流 192570606373696 v1，实例 1 由 SCHEDULER 触发并成功。14:10 独立复核工作流 192570739899200 v1，实例 2 成功，返回 idle。两个测试日程均已下线。默认上海 03:00 的生产日程没有部署。

研究 01a2829b-ba13-71ce-947c-9fbef3c23e1e。隔离原始表 10,000,000 行、一个研究、25 天。按作业等分 250 组并带入原始记录序号范围，另有 25 条样株坐果数。经过 50 张正式回执验收，原 T6 处理 275 条观测，训练 20 组、开发验证 5 组、独立测试 0。SQL 另从千万行直接按天聚合，25 天与正式采用及冻结材料一致。外部品种服务用测试夹具。此结果不代表原生支持千万条独立回执、大窗口训练或生产日程验收。

| 本地计时 | 结果 |
| --- | --- |
| 1 次海豚工作流及其中后台处理 | 海豚秒级记录约 31 秒。从原始读取到 Worker 全部分页完成 25.676 秒，含原始 SQL 聚合 8.288 秒、作业验收 16.202 秒和 Worker 1.185 秒。Worker 内首研究 T6 构表发布 1.047 秒。 |
| 31 次摘要读取 | 一条已授权摘要行 P50/P95 为 0.56/0.90 ms，Research GET 为 22.83/28.59 ms，2,347 字节。无现场构表、材料读取或写入。 |
| 1 次冻结入队 | POST scope-training 421.30 ms，代次 1，返回 202。错代和重复各返回 409。快照 01a2829d-dd57-7edb-ba67-2e054f4cf700，队列与运行各 1 条，未执行拟合。 |
| 1 次无变化复核 | Worker 全分页 1.280 秒，未再扫描明细、构表或冻结，代次、发布时间和材料摘要不变。 |

隔离库回归 157 项通过，1 条 Starlette 测试客户端依赖弃用警告。命令在本仓使用项目虚拟环境，数据库使用各测试专用环境变量。完整逐次计时、只读核数 SQL 和临时海豚驱动保留在总控本机 docs/2.0-验证/20261217/单研究海豚千万行。生产接入和回退参见 [部署配置](../docs/collection-integration/loop/deployment.md)。

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_daily_scheduler.py tests/test_cross_frequency_alignment.py::test_daily_tomato_candidate_uses_the_same_point_and_plant_alignment tests/test_study_updates.py tests/test_current_overview.py tests/test_published_overview.py tests/test_training_submission_feedback.py tests/test_collection_timing_policy.py tests/test_dataset_snapshot_prebuild.py::test_real_queue_failure_rolls_back_snapshot_run_queue_and_initial_binding tests/test_growth_scope.py tests/test_training_scope.py tests/test_independent_test_pipeline.py tests/test_collection_worker.py -rs
```
