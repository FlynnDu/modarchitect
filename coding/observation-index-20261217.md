# PostgreSQL 18.2 观测归档来源索引与定时构表联验

## 关系与数据安全审查

按 GLOSSARY、作物建模开发标准及 research-relationship-review，复查 soil-weather-biomass、训练组件第 3 修订、输入快照、人工回执、归档和 T6 的读取逻辑。玉米地块日均温、辐射、降水来自已授权自动快照，静态土壤只按其有效参考范围采用。样方地上干物质是目标，人工任务按采集项、表单、修订及种植季核验，逐条保留采样单元和回执顺序。构表按地块、季次和日期对齐。独立测试与训练隔离，不因索引调整改变指标、作物、单位、审批和采样范围。研究只能使用完整回执和准确来源。

当前每张表为 submission_id 和 snapshot_id 各维护一个与 record_index 配对的唯一约束。表级 CHECK 已要求两者恰有一项非空。按回执批量读取和按来源快照读取分别以相应 ID 等值、IN 或 ANY 定位。先核对原库和重建库的列、记录分布、页数和执行计划。比较原样重建、仅保留当前来源以及按非空来源建立唯一索引。仅删除另一种来源索引会使以后同表两类合法记录的约束不完整。选择保留两类非空来源的唯一性，不增加宽复合索引或更改取数顺序。迁移不能绕过已批准的结构指纹。

用 0059 物理副本及同批正式表核对相同锚点、四个成员与先后日期、数据摘要、训练和开发验证数、错代拒绝、重复冻结拒绝。两轮均由本地独立海豚的实际定时实例触发。发布、摘要和冻结分别记录。回退仅在隔离库演练。

## 双表空间和全链路结果

本机 PostgreSQL 18.2、DolphinScheduler 3.4.1 standalone，2026-12-17 上海时间。0059 使用 `modarchitect_test_index59`，0060 使用 `modarchitect_test_fields18`。从 0059 正式表以 PostgreSQL 模板物理复制对照库，两个库均在 E 盘。升级前在实例目录的 `.old/0059-before-index` 留存两份完整备份，已用 pg_restore 读取全档核验。

| 索引范围 | 0056 字符串原库 | 0059 数字编码重建后 | 0060 非空索引 |
|---|---:|---:|---:|
| 气象表的 submission_id 与干物质表的 snapshot_id | 62.95 MiB | 301.30 MiB | 0.016 MiB |
| 气象表的 snapshot_id 与干物质表的 submission_id | 452.54 MiB | 387.36 MiB | 387.36 MiB |
| 两个主键 | 300.86 MiB | 300.88 MiB | 300.88 MiB |
| 索引总计 | 816.35 MiB | 989.53 MiB | 688.25 MiB |

0059 至 0060 共减少 301.28 MiB 索引，下降 30.45%。相比 0056 少 128.10 MiB。两张表的主体都是 3721.07 MiB，含索引和辅助文件的实测总量从 4711.70 降至 4410.41 MiB。全表行数、归档 ID 哈希汇总前后一致。

| 指标 | A 组 0059 | A 组 0060 | B 组 0059 | B 组 0060 |
|---|---:|---:|---:|---:|
| 海豚实例及计划时间 | 1，18:38 | 3，18:44 | 2，18:41 | 4，18:45 |
| 海豚任务耗时，秒级时间戳 | 6 s | 5 s | 5 s | 5 s |
| Worker 处理定时回调 | 4412 ms | 4030 ms | 4044 ms | 4019 ms |
| T6 领取、构表并发布 | 4241 ms | 3836 ms | 3877 ms | 3850 ms |
| 摘要取一条 P50 / P95 | 1.139 / 1.723 ms | 0.747 / 1.361 ms | 0.851 / 1.458 ms | 1.062 / 1.903 ms |
| Research HTTP P50 / P95 | 81.14 / 96.66 ms | 83.21 / 102.93 ms | 84.09 / 118.34 ms | 76.46 / 86.05 ms |
| 提交、同代复核、冻结入队 | 997.80 ms | 1074.73 ms | 1041.05 ms | 1044.04 ms |
| 训练、诊断及回写 | 6236 ms¹ | 5393 ms | 4944 ms | 5988 ms |

¹ A 组 0059 已成功冻结，联验配置在领取时覆盖了临时 Worker 身份，脚本未取得 job。核实原任务仍为 queued 后单独领取并完成，没有重提训练。该项仅为恢复领取至回写的计时。其余三次均连续完成。以 B 组作为连续链路主对照。每个海豚实例是 SCHEDULER 自动触发且 SUCCESS。海豚调度的是后台构表，摘要及训练随后分别通过真实本地 Research HTTP 请求触发。阶段有嵌套，不应相加。各组摘要分别测 31 次，其余每格一轮。

- A 组使用第 3 个地块为锚点，B 组使用第 4 个。每组前后均为同一研究、同四个地块、同一批正式表记录和 2026 年 6 月整月。同批气象 5,000,540 行和地上干物质 5,000,180 行，合计 10,000,720 行。千万行中有 1000 万条多作物合成背景记录。按授权、日期、原始回执选用 360 条气象、120 条样方干物质和另表 8 条静态土壤参考。此结论只适用于大表中按研究选数，不能外推到单个研究采用全部千万条有效记录。
- 120 组中训练 80、开发验证 40、未对齐 0、独立测试 0。每对的 120 行、6 列、来源引用和训练范围成员逐项相等，四次宽表 SHA-256 均为 `11dad6efdf962ec1b90375ca0bf492ddd5d84f551fc1948323bc6fe6f537b919`。两库分别分配训练范围和材料 ID，因此含范围 ID 的整份快照哈希在跨库比较时不同。各自库内的发布摘要与训练请求结果一致，错代、重复提交均返回 409，未额外入队。
- 每次 T6 共 205 条 SQL，气象、干物质和土壤各 4 次。HTTP 摘要一次有 18 条 SQL，其中已发布摘要查询仅 1 条，没有读观测明细、宽表或写操作。冻结 131 条 SQL，核对 4 次气象和 4 次土壤，未重复读取人工表。18:48 第 5 个海豚实例在输入未变时返回 idle，T6 用时 924 ms，观测及宽表明细查询均为 0，快照、材料及训练数量未增加。
- 训练经项目 ScientificRunner 执行多元线性训练和诊断，结果均回写 succeeded。上游授权、品种和采集供应商沿用本机隔离样本。未覆盖 AgentP、SONO、生产镜像及远程编排。空间收益确定。摘要、训练冻结和训练耗时有波动，不能据此声明全链路提速。

## DBA 发现

#### [WARNING] 全表唯一索引保存了另一种来源的空键

**Location**: `modarchitect/persistence/collection_archive_store.py` 第 77 行及 `modarchitect/persistence/migrations/versions/0060_archive_indexes.py`。

**Current**:

```sql
SELECT count(*), count(submission_id), count(snapshot_id)
FROM public.research_obs_weather;
SELECT count(*), count(submission_id), count(snapshot_id)
FROM public.research_obs_aboveground_dry_biomass;
```

**Problem**: 气象表 5,000,540 行的 submission_id 均为空，干物质表 5,000,180 行的 snapshot_id 均为空。原普通唯一约束仍为大量 (NULL, record_index) 保存条目。整数改造列没有进入这六个索引。用 pageinspect、pgstattuple 分别检查三个版本。0056 的两条空来源索引各有 4000 个叶页，每条抽样 49 个叶页都发现了合并行位置的条目，单个条目最多 221 个位置。0059 两条各约 1.92 万个叶页，各抽样 49 页，未见合并条目。

在 0056 不修改任何字段的情况下，于可回滚事务单独重建这两个唯一索引。气象由 31.477 升至 150.656 MiB，干物质由 31.477 升至 150.641 MiB，复现了 0059 的占用和页样本。回滚后大小精确还原。两条增加约 238.34 MiB，另两条有效来源索引叶页平均密度由约 77% 提高到 90%，节省约 65.18 MiB，主键变化约 0.02 MiB，净增约 173.18 MiB。唯一索引不能依赖始终获得相同的物理压缩效果。参见 [PostgreSQL 18 B 树去重](https://www.postgresql.org/docs/18/btree.html#BTREE-DEDUPLICATION)。

**Fix**: 在同一事务中先建 [部分唯一索引](https://www.postgresql.org/docs/18/indexes-partial.html)，再撤去同列的原全表约束。以下是气象表示意，部署由迁移统一管理。

```sql
CREATE UNIQUE INDEX ix_research_obs_weather_submission_id
ON public.research_obs_weather (submission_id, record_index)
WHERE submission_id IS NOT NULL;

CREATE UNIQUE INDEX ix_research_obs_weather_snapshot_id
ON public.research_obs_weather (snapshot_id, record_index)
WHERE snapshot_id IS NOT NULL;
```

**Impact**: 原来就有的来源互斥 CHECK 与外键保持不变。同回执或同快照重复序号仍会触发 23505，空来源索引仅占一个页。全库 67 张表保留 134 个有效部分唯一索引，67 张表均强制 RLS。当前写入无 ON CONFLICT 依赖原唯一约束名，未发现引用这两个组合键的外键。原来登记指纹只读取 pg_constraint，现在增加一次批量索引检查，核对键顺序、唯一性、有效性和非空条件，缺失即拒绝登记。

#### [INFO] 研究按来源 ID 获取明细，摘要查询不走归档索引

**Location**: `modarchitect/persistence/collection_archive_store.py` 的回执和来源读取，以及 `modarchitect/persistence/overview_store.py` 的 projection。

**Current**:

```sql
SELECT submission_id, record_index, study_id, agb_kg_ha_quadrat
FROM public.research_obs_aboveground_dry_biomass
WHERE submission_id = ANY($1::uuid[])
ORDER BY submission_id, record_index;
```

**Problem**: 有效来源的查询范围没有变化，不能用索引节省比例计算全链路时延改善。

**Fix**: 保留既有按 ID 批量取数的逻辑。在强制 RLS 的应用账号下使用 11 次执行计划核验。以下是使用已有快照 ID 的等价测量。

```sql
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)
SELECT snapshot_id, record_index, study_id, temperature_mean_daily,
       precipitation_daily, solar_radiation_daily
FROM public.research_obs_weather
WHERE snapshot_id = ANY($1::uuid[])
ORDER BY snapshot_id, record_index;
```

**Impact**: 气象 90 条的执行中位数由 12.212 至 11.700 ms，干物质 30 条由 11.422 至 10.737 ms。前后均使用相应来源索引，未给作物、日期或摘要增加无关索引。以上是单成员取数的数据库执行时间。

## 实施与验证

- 迁移脚本从现有表元数据读取索引列，覆盖已有表及早期迁移直接创建新结构的场景。终端执行真实 PostgreSQL 的 Alembic upgrade、check、0059 回退和重新升级，空库安装及 check 通过。升级时锁表并临时占用新旧索引空间，采用本地隔离库验证。正式部署建议按新库安装或维护窗口操作。回退会重建全表唯一约束。
- 本地仅对已核实为 staged、无证据、无批准时间且清单签名一致的记录重新核对结构指纹，复跑登记没有插入任何新关系。未修改正式资格。空库未执行上级来源资格流程时直接登记按预期拒绝，随后使用仓库原有隔离事务夹具核对完整路径，17 项通过。
- 两组 PostgreSQL 测试分别通过 30 项和 50 项，含共用测试。8 个自有 Python 文件的文件头及语法检查、git diff --check 均通过。复核脚本仅选择本地受控测试库，配置 FIELD_ANCHOR 为 2 和 3，FIELD_PHASE 为 confirm，最后在 0060 上用 renew。海豚计划均在核对完成后下线，一次性容器已清理。

```powershell
python -m pytest -q tests/test_potato_lai_qualification.py tests/test_collection_execution_qualification.py::test_qualification_contract_drift_rolls_back_the_entire_batch tests/test_platform_codes.py tests/test_collection_form_constraints.py tests/test_collection_archive_registration.py tests/test_collection_catalog_api.py::test_catalog_lists_cangshu_units_ranges_and_standards tests/test_collection_catalog_api.py::test_collection_directory_lists_all_items_and_filters_by_crop
python -m pytest -q tests/test_collection_archive_storage.py tests/test_dataset_relations.py tests/test_dataset_snapshot_prebuild.py::test_joint_check_freeze_train_and_independent_score_are_one_pipeline tests/test_current_overview.py::test_background_publication_serves_both_views_without_rebuilding tests/test_collection_safety_api.py::test_stored_dataset_corruption_blocks_read_and_training tests/test_platform_codes.py tests/test_shared_readings.py::test_exact_manual_storage_routes
python -m pytest -q tests/test_collection_archive_registration.py
python -m pytest -q "$dir/mixed_check.py::test_chain"
```

- 独立上线顺序为 Research PostgreSQL 迁移与授权复核、同版 Research API、dispatcher 和 worker。海豚原工作流、AgentP 与 SONO 无需协议调整。本次只在本地执行，无线上变更。
