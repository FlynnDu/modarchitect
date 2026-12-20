# Research 2.0 PostgreSQL 18.2 采集明细与构表审查

## 目标和关系审查

沿用 [正式采集设计及模板审查](unified-collection-storage-20261217.md) 和现有训练合同。遵循 wiki/index、作物建模开发标准、GLOSSARY、research-relationship-review、工程规范及 DBA 执行计划检查。在本机用同一正式原件复测，保留生产库和原联验库。不得以跳过原件校验、替换授权主体、预填摘要或减少有效输入换取时间。

- 模板 tomato-microclimate-fruit-set。单个番茄季次的 P01 点位输入为 PPFD、CO₂、10 cm 根区温度和基质体积含水率的日均。采集项 manual_tomato_micro_environment 对应真实四列。样株坐果数来自 manual_tomato_plant_growth_survey，按实测日和样株对齐。25 天中前 20 天训练、后 5 天开发验证，不纳入独立测试。沿用原方案、组件、规则版本和输入摘要，未扩展模型和来源资格。
- 采集、采用、字段引用、类型列、原件顺序与 SHA-256 依次校验。T6 在原成员范围里读取，按业务规则组织宽表并产生可冻结材料和小摘要。训练提交单独复核该代。明细表无明文研究 ID，必须由可见采用和字段引用决定读取范围。
- 已有 (result_id, reading_no) 主键适合批次精确定位和顺序读取。16.9 原查询丢掉已取得的 observation_id 和 capture_id，再分组恢复这两列，实际发生 25 次外部排序。优先把字段引用中的三元组直接传到原查询，逐对匹配，保留缺行、错属、断号、数值、顺序、长度、摘要、单值兼容和行级授权检查。比较执行计划再决定是否需要额外索引。行顺序不能依赖索引的偶然返回顺序。
- 本项 SQL 优化不改数据库结构或全局 work_mem，不引入汇总表、旁路授权、第二套数据集构建器或缓存。采集读端共用原有校验器。回退可直接恢复读端原查询，无数据回退。正反例及性能实测见下文。

## 全新部署决定

按用户新要求，以 18.2 空库为目标，旧库不原地覆盖。基准样本在对照库和单独的验收库运行。0054 用前置空库迁移重放现有 DDL，后续项目只使用一种物理命名，不留别名视图或双写路径。

- 主体及研究设计、运行、训练、数据集、共享事实、计划、来源、报告、模板分别按前缀分组。已有 research_shared_* 和 research_obs_* 精确路由保留，前者为当前共享采集结果，后者为版本归档、自动来源和审查结构。目录置于 collection_catalog，未签资格不因建库自动获得批准。
- 日历和运行 kind 改原生枚举，日历、运行和来源状态按有限状态集合声明。队列与各自主表复用同一枚举。移除只重复枚举的集合约束。保留防止串研究、任务类别混用及错误状态关系的检查。Worker 继续用原字符串协议。更改前后分别验证正常和非法值。
- 日历执行中循环解析的窗口结束日期改为 DATE，使用生成列避免两套写法。按计划筛选的 spec 改 JSONB，保留原件、模型、冻结精度合同及摘要值不动。计划窗口不改变观测日期、频率和采样尺度。新日历排序按 study_id、scheduled_at、event_id，保留另两条按业务日及类型的不同查询路径。

## 全库第二轮设计与关系审查

空库脚本实际登记 78 个版本。组件身份由编码、修订号及 SHA-256 锁定。模板方法引用准确版本，方案节点引用定义 ID。四个逻辑斯蒂版本在输入与输出中都使用 fitted，方向必须进入唯一键。现有 277 个端口均含语义、版本、形状、单位和对齐粒度。217 个原生形参都有名称和是否必填。采用版本主表、按方向及位置排列的端口表、原生参数表，保留历史缺字段和显式空值差异。已有组件不增加研究、作物、采集项或训练授权。按准确合同保留运行制品、字段来源、对齐方式和尺度，拒绝缺列、乱序、重复代码、未知字段及摘要漂移。可变算法请求模式继续由原合同校验。固定标识、操作和采样单位单独存储，端口不写重复 JSON。版本发布与绑定回读共用复原与摘要校验，子表批量读取。

后续一起检查业务 SQL 中直接从 JSON 筛选的工作区、规则及训练范围，避免在读取冻结宽表时反复解码；投递主体、队列和到期查询按实际读写路径归并。对研究和取数分别检查派发、撤权、事务回滚、复用及训练冻结，不能为了缩短读取去掉跨企业隔离或复用错误版本。历史脚本原样保留，最终使用新建独立实例验证。

## dataset 独立模式

研究快照、冻结摘要及已发布概览独立到 dataset。逐日清洗结果由宽表身份、列定义、样本行组成，训练候选和独立测试分区存储。按研究与规范摘要复用同份材料。地块、季次、作物、日期、点位、样方或样株、品种为独立类型列，每一行的有限数值按列序号存放，可由 SQL 读取。保留原始来源上下文及有变体的证据，存储不重复写入观测矩阵。分组统计与截止日按原 dataset_summary。发布与冻结沿用原租约、同代、角色、摘要和事务规则。验证列长度、乱序、空值、跨研究引用、不同企业查询、授权过期及回滚，拒绝用改名绕过强制 RLS。

## 气象与干物质双表的隔离审查

库存中的 photoperiod-et0-biomass 已退出采用，新建 API 实际拒绝。采用仍开放的 soil-weather-biomass 及 multivariate_linear_training 第 3 修订。核验 maize、准确模板摘要、原变量、采集要求和组件合同。日均温、太阳辐射、降水按研究内同地块种植季及数据日期对齐。两个静态土壤输入保留参考性质，实测目标只取同对象同日期有样方原件的 agb_kg_ha。引用已登记样方表单和已绑定的第三方快照，继续核验回执、类型列、来源摘要、采用范围、独立分区和输入代次。人工记录来自历史直归档任务，当前新派工仍走共享作业，不能复制同一份观测进行两次训练。

默认仍拒绝混合来源。只在已登记研究同时配置准确模板摘要时启用该合同，默认空值，隔离测试不授予部署环境权限。模板名冒用、变量或来源改变、训练范围错误都应拒绝。现有 input_acquisitions 状态和结果变更已推进修订。逐条验收回执时按真实表合批，保留任务、回执、研究三元组归属及重建校验。

## 12 月 17 日双表实测

### 结论和样本边界

本机 PostgreSQL 18.2，构建版本 Ubuntu 18.2-1.pgdg22.04+1，x86_64。WSL 宿主发行版为 Ubuntu 24.04，数据库缓冲 128 MB，关闭 JIT。仅用隔离数据。正式关系由迁移创建，两个观测表均为普通持久表，启用并强制 RLS。构建和训练过程中未使用临时表、压测专用表或预填的清洗结果。

| public 下的观测表 | 其他企业的合成背景 | 研究范围内 | 其他日期对照 | 表内总数 |
|---|---:|---:|---:|---:|
| research_obs_weather | 5,000,000 | 360 | 180 | 5,000,540 |
| research_obs_aboveground_dry_biomass | 5,000,000 | 120 | 60 | 5,000,180 |

- 千万行用于考察带多作物、地块、日期历史的物理表按研究取数。5 种作物为玉米、小麦、马铃薯、水稻、大豆，每表每种背景 100 万行，共 5 万个地块标识，每个 100 日。背景日期在 2019 至 2024 年，后台登记在独立企业。背景气象列为日照时长。为批量装入未逐单重放的合成数据，仅在隔离库背景写入事务内临时停用了两表的 validate_archive，恢复后检查均已启用。背景回执和外部证据不完整，不能送训或用来计算正常写入吞吐。千万行全部属于同一研究时的有效数据读取成本、同企业大量相邻作业的检索成本仍未验证。
- 实际用于构表的观测执行了回执、归属、原件、摘要和版本校验。准备样本时在独立进程模拟外部授权、品种、气象、土壤供应方，恢复历史直归档路由。当前工作计划新派工默认写 research_shared_*，本次按指定的 research_obs_* 口径验收历史人工表及正式自动表。计时进程没有替换读端、归档路由或算法。没有把同一观测同时写入两种路由。
- 使用仍可采用的 soil-weather-biomass 玉米方案及第 3 修订多元线性训练组件。一个方案包含 4 个地块实施，范围为 2026-06-01 至 06-30。每个地块每日 3 条气象观测和一条实测样方干物质。额外使用 8 条静态土壤参考，按模板保留 pH 和容重，不虚构逐日土壤实测。已撤出的 photoperiod-et0-biomass 在创建时被拒绝。
- 先按获准成员取来源快照与回执，再按作物、地块、季次、日期对齐。样方及采样点继续保留。日均温、辐射、降水、土壤两项为输入，干物质为目标。宽表 120 组、6 列，前 20 天 80 组训练，后 10 天 40 组开发验证，独立测试 0，未对齐 0。没有独立测试精度结论。2025 日期对照得到 60 组训练和 0 组开发验证，未达到训练条件。

### 可比较的前后结果

同一研究 01a2833b-4c7a-7023-bbad-63a07f891f10，同一批持久数据，同一应用角色，直接计时 build_overview，各 5 次，不含海豚等待、领取和写入发布。结果 SHA-256 前后均为 `b8a9253f6696bb8448588d7dbb79aeb258e6c74457578353276d9c197d9f70ae`。

| 指标 | 优化前 | 优化后 |
|---|---:|---:|
| 核心构表中位数 | 3,283.80 ms | 1,315.03 ms |
| 全部 SQL 语句 | 227 | 95 |
| 干物质归档查询 | 120 | 4 |
| 气象归档查询 | 8 | 4 |
| 土壤归档查询 | 8 | 4 |

#### [WARNING] 逐个回执读取和重复读取来源

**Location** `modarchitect/persistence/collection_archive_store.py` 中的 read_manual_archives 及 `modarchitect/training_scope.py` 中的 scope_readiness。

**Current** 每次处理一份回执。以下为筛选键的等价 SQL。

```sql
SELECT submission_id, task_id, study_id, record_index, record_context, agb_kg_ha_quadrat
FROM public.research_obs_aboveground_dry_biomass
WHERE submission_id = $1
ORDER BY record_index;
```

**Problem** 单次研究需要 120 次人工表查询。各地块来源已核验，联合训练组织材料时又读一遍同一份不可变来源。

**Fix** 按物理表合并同成员的回执，按原顺序还原，逐份检查任务、研究、回执三元组及数量、序号、值、签名。来源仅在当前授权主体和同一次范围核验内复用。冻结时另做实时复核。

```sql
SELECT submission_id, task_id, study_id, record_index, record_context, agb_kg_ha_quadrat
FROM public.research_obs_aboveground_dry_biomass
WHERE submission_id = ANY($1::uuid[])
ORDER BY submission_id, record_index;
```

**Impact** 核心构表中位耗时下降 59.95%。应用角色下 EXPLAIN ANALYZE 单次气象 90 条 6.693 ms，干物质 30 条 5.539 ms。分别命中已有 (snapshot_id, record_index) 和 (submission_id, record_index) 唯一索引，未额外建立低选择性的作物索引。单次计划耗时不代表包括传输和校验的完整时延。

### 海豚、已发布摘要及实际训练

本机隔离 DolphinScheduler 3.4.1 实际定时触发，经本地测试转发至 Worker。首次 17:07，复核 17:11，复核轮换同四块地中的锚点，研究 ID 为 01a2833b-afb7-7cb2-8949-180b9eb1d2e0，范围身份随之变化。两列均为改造后实测，不能用两列之差推算优化幅度。

| 环节 | 首次 | 连续复核 |
|---|---:|---:|
| 海豚定时实例 | SUCCESS | SUCCESS |
| T6 含核验、构表、写入和发布 | 5,023.92 ms | 3,351.03 ms |
| Worker 本次调用，已含 T6 | 5,486.28 ms | 3,517.78 ms |
| 单行摘要 P50 / P95，31 次 | 1.378 / 2.848 ms | 0.972 / 1.692 ms |
| Research HTTP 摘要 P50 / P95，31 次 | 77.344 / 100.684 ms | 68.862 / 82.821 ms |
| 同代复核、冻结和排队 | 1,167.12 ms | 1,068.68 ms |
| 领取、计算、诊断和回写 | 4,714.36 ms | 5,096.18 ms |

单行查询在已打开的应用事务内。HTTP 请求含授权与范围核实，共 18 条 SQL，只读一条发布摘要，没有查询观测原表、宽表行列或写业务数据。未包括 SONO、AgentP、网关及公网时延。冻结请求返回 202，错误代次和重复提交均为 409。每次成功训练只有一份快照和一条训练任务，冻结与发布指向相同 material_id。复核轮冻结仍检查 4 份气象和 4 份土壤来源，读取宽表行列各 3 次，无人工归档查询。后续可继续核对这几次宽表读取的授权及事务边界。

首次计时脚本曾错误地要求冻结阶段完全不读来源。提交入队后断言中断，恢复时只领取原任务，没有再发起训练。复核轮完整连续执行，冻结后逐组回查 120/120 相符，multivariate_linear_training 和 research_training_diagnostics 均执行，回写 succeeded。使用仓库 ScientificRunner 本地执行算法，未验证生产镜像和远程容器编排。17:13 输入未变再次触发，1,087.32 ms 返回 idle，未读取观测或宽表明细，没有新增快照和训练。测试调度实例已移除。

### 原 29.16 秒问题单列

#### [WARNING] 同组时序读数外部排序

**Location** `modarchitect/persistence/shared_readings.py` 和 `modarchitect/persistence/shared_observation_reader.py` 的原始序列校验。

**Current** 16.9 的 29.16 秒来自单个番茄研究 25 组各 40 万条原始读数。原查询按结果 ID 取回后再次分组。下列仅示意分组变化，生产查询保留有序摘要。

```sql
SELECT result_id, observation_id, capture_id, count(*)
FROM public.research_shared_micro_environment
WHERE result_id = $1
GROUP BY result_id, observation_id, capture_id;
```

**Problem** 已掌握的归属键先丢弃再恢复，组内排序和有序聚合付出额外开销。读取、串行化与全量签名校验均随实际命中行数增长，不能据此推断发布摘要慢。查询计划中的磁盘排序也不等于创建临时业务表。

**Fix** 将已授权的三个标识按位置成组传入，沿既有主键读取并保留顺序和摘要验证。

```sql
SELECT r.result_id, r.observation_id, r.capture_id, s.n
FROM unnest($1::uuid[], $2::uuid[], $3::uuid[]) AS r(result_id, observation_id, capture_id)
CROSS JOIN LATERAL (
    SELECT count(*) AS n FROM public.research_shared_micro_environment v
    WHERE (v.result_id, v.observation_id, v.capture_id) = (r.result_id, r.observation_id, r.capture_id)
) s;
```

**Impact** 18.2 同批千万条读数 ABBAAB 交替对照，完整 SQL 各 3 次的中位数 11.905 → 7.070 秒，下降 40.6%，结果相同。早期同版本前后两次全流程，读校验 12.090 → 8.045 秒，T6 13.991 → 9.319 秒。0056 在同时进行大表统计及维护期间另一次 T6 22.633 秒，读校验 19.260 秒，保留原始结果，不纳入交替测量。不同机器、版本、并发和负载间不能直接做百分比。这一组仅用于定位此前的性能问题。

## 结构清单及取舍

| 范围 | 18.2 空库实查 |
|---|---|
| 表 | 184 张，其中 public 143、collection_catalog 35、dataset 6 |
| 字段 | 4,258 个，其中 jsonb 148、json 33、JSONB 域 3 |
| 表约束 | 4,856 项，包括非空 2,656、检查 1,312、外键 516、唯一 185、主键 184、约束触发器 3，未验证 0 |
| 索引 | 449 个，精确重复 0，前缀重叠候选 15，337 个外键在子表缺少完整前导索引 |
| 其他 | 257 个用户触发器，140 个策略，137 张强制 RLS 表，8 个域检查 |

- 约束主要在写入、更新和父记录改删时产生成本。主键与唯一索引占用空间并增加写放大，外键需要查找，复杂检查及逐行触发器消耗 CPU。普通 SELECT 不会逐条重新执行这些检查，RLS 仍参与查询。保留并发下不能靠应用预查保证的唯一性、跨对象归属、不可变性、必填及基本取值检查。流程判定、用户提示、可随版本变化的业务规则由应用处理。避免保留与枚举完全同义的检查。未逐表进行写入压测，不主张批量撤销约束。
- 是否追加外键索引取决于反向查询和父行改删。已有覆盖索引、部分索引或唯一键的用途要先核实。前缀重叠也可能是不同排序或谓词。15 和 337 是待复核数量。目录、签名、供应商原件、历史规则、可变参数仍有 JSON。5 处 owner_json 涉及授权及投递，继续拆分需联合验证。全库已做目录级盘点，保留这些待测点。
- 0054 调整功能前缀、枚举、计划日期和查询索引。0055 组件版本、端口、参数分表，实查 78 个版本、277 个端口、217 个参数，重组摘要一致。0056 在 dataset 中统一发布概览、快照、摘要、宽表身份、列和样本行。动态值用 double precision[] 配合 wide_columns.position 读取，固定维度有独立列。独立测试与训练分区分开，原始测量精度保留。记录 training_scope_id 和 request_key 生成列，业务查询使用类型列。
- 实现入口还包括 `modarchitect/study_overviews.py`、`modarchitect/persistence/overview_store.py`、`modarchitect/persistence/dataset_store.py`、`modarchitect/persistence/wide_table.py`、`modarchitect/persistence/component_catalog_v1.py`、`modarchitect/persistence/migrations/versions/0054_research_schema.py`、`0055_component_catalog.py`、`0056_dataset.py`、`coding/deployments/examples/app-grants.sql`。

### 验证和部署边界

在独立空库加载经过审查的采集目录 SQL，顺序为 `crop-collection-business-forms-20261124.sql`、`crop-collection-item-catalog-20261124.sql`、`manual-observation-scopes-20261125.sql`、`crop-collection-environment-expansion-20261125.sql`、`crop-harvest-indicator-mappings-20261125.sql`、`collection-indicator-labels-20261125.sql`、`milestone-collection-form-fixes-20261125.sql`。使用迁移连接执行 `python -m modarchitect.persistence.migrate`，再按最小权限应用授权脚本，核对目录和归档注册。空库保留 staged 状态，未给新模板或采集项签署资格。已在独立副本验证升级、回到 0053、再升级及元数据检查。无旧数据迁移承诺。

```powershell
python -m pytest -q tests/test_dataset_relations.py tests/test_collection_archive_storage.py tests/test_current_overview.py tests/test_published_overview.py tests/test_study_updates.py tests/test_summary_read_models.py tests/test_training_submission_feedback.py tests/test_dataset_snapshot_prebuild.py
python -m pytest -q tests/test_collection_safety_api.py::test_stored_dataset_corruption_blocks_read_and_training tests/test_dataset_snapshot_prebuild.py::test_default_same_day_tolerance_ready_with_pending_jobs_checks_and_trains
python -m pytest -q tests/test_shared_readings.py tests/test_cross_frequency_alignment.py::test_daily_tomato_candidate_uses_the_same_point_and_plant_alignment
```

第一组在未获签空库配置下 84 条通过，番茄用例在采集资格环节收到 422。改用既有获签隔离副本时 Worker 首次领到旧队列任务。在事务内锁住前序测试留下的两条待领记录，沿用原调度的 SKIP LOCKED 后，第二组 2 条均通过，包括该番茄用例和快照损坏拦截。未改运行队列领取规则。第三组 3 条通过。补充同日多采样点、错属与缺行合批回归后，单独重跑 test_batch_manual_read_matches_receipts_without_per_task_sql 和 test_dataset_relations.py 共 4 条通过，与前述用例有重叠。测试需要对应的本机低权限测试连接，数据库损坏注入只允许在专用测试库执行。未运行全部仓库测试。

仅修改 Research 及本地验收材料。若另行批准部署，先建新的 Research PostgreSQL 及最小授权，再切同版本 API、dispatcher、Worker，最后接上独立海豚调度。混合来源须由部署明确配置 MODARCHITECT_OVERVIEW_BIOMASS_SHA256 与准确模板一致，并满足原有范围授权。默认拒绝。无 AgentP 和 SONO 协议改动，未接触生产或发布。
