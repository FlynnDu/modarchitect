# Research 共享分类与程序状态

## 范围和决策

对照 0063 本地 187 张基表、4,271 个物理列及 35 个枚举，按写入者、消费者、可枚举性和原件属性分组。延用研究关系审查、作物建模标准、GLOSSARY 及 [0063 列审查](platform-vocabulary-20261217.md)。AgentP 的 manual_catalog.go、collection_locations.go、collection_archive.go 及 SONO 的 plans.ts、research-training.ts 按原合同标签消费。改动归属 Research 持久化与 PostgreSQL，保持三端线上协议、签名和主体边界。

平台稳定的业务选择用一张公共字典和 SMALLINT。编号一经分配不重排，保留分类和标识的大写拼写以及中文含义。不同含义的 MANUAL 分开编号。实测样本复用尺度字典并限制子集，宽表行不准出现整地块级样本。已编号的组件、作物、采集项及修订继续按原对象号段及发行清单管理。运行状态、发布状态和审核流转沿用独立 ENUM。具名外部标识、签名、用户私有变量和证据原件不改大小写。

## 关系与验收

玉米 soil-weather-biomass 采用地块种植季气象、静态土壤及样方地上干物质。番茄微环境与坐果数分别按采集点和样株、独立频率与真实业务日绑定。登记目录中的表单字段、采样尺度、来源、任务、凭据、组件端口、单位、操作和矩阵顺序必须能还原同一合同。采集方式不能推定采集资格。保留采收、实物样本、来源互斥、卫星过境、身份授权、冻结与独立测试限制。不得把历史枚举排序号或数据库内已有值当新标准。新库、升级、回退、错分类、未知值、目录漂移、原始数据对账、任务派发、构表与冻结分别验证。只在本地 PostgreSQL 18.2 执行，不改动原时间基线对照库。

## 0064 实施结果

2026-12-17 本地 PostgreSQL 18.2 的 `modarchitect` 和 `modarchitect_test_fields18` 均已升级至 `0064_shared_classes`。对比升级前的全部 187 张表、4,271 个物理字段。新增一张分类表，现有 188 张业务基表、4,275 列。两个库逐列比较名称、类型、生成属性、非空要求及字典内容，结果一致。原有 35 个枚举中，24 个业务类型形成 140 个固定编号，原矩阵样本类型复用尺度字典的三个合法选项。保留 10 个流程枚举，共 45 个取值。

在 111 张表中切换 322 列，其中 public 216 列、collection_catalog 104 列、dataset 2 列。按数据库真实列类型和已验证外键统计。

| 存储形式 | 列数 | 保护方式 |
| --- | ---: | --- |
| SMALLINT 引用 | 289 | 指向 platform_classifications.code，按分类号段检查，保留更窄的组合约束 |
| SMALLINT 生成列 | 29 | 人工作物表按数据库常量生成编号 1，不能由客户端指定 |
| SMALLINT[] | 4 | 尺度、运行操作、采样单位及能力保留原有顺序。字典生成一维数组子集检查，拒绝 NULL 成员和错类编号 |

数组未声明元素级外键，字典新增选项时须同步迁移数组白名单。平台号段为每类保留 1 至 99 的局部编号，编号全局唯一，未分配值不准写入。字典只向应用开放 SELECT。字典内 family 和 symbol 均为大写，名称仅用于展示。历史合同、对外接口和证据原件使用原有大小写。状态值保留原有流转语义。报告任务、审批、目录发布、日历执行、研究运行及取数等流程状态仍是 ENUM。业务质检结果与任务执行状态分开。

### 共享分类

#### [WARNING] 采集方式、来源和观察对象的标签容易混用

**Location**: `modarchitect/contracts/classifications.py`、`modarchitect/persistence/classifications.py`、`0064_shared_classes.py`。

**Current**:

```sql
-- 0063 的三个独立枚举都含 manual
SELECT 'manual'::collection_channel, 'manual'::archive_source, 'manual'::research_collection_kind;
```

**Problem**: 三个相同拼写分别表示采集途径、归档来源和日历任务方式。如果直接把各自的排序号转为整数，跨类错用将难以识别，历史编号也无法稳定复原。

**Fix**:

```sql
SELECT code, family, symbol, display_name
FROM public.platform_classifications
WHERE symbol='MANUAL' ORDER BY code;

SELECT i.item_code, i.collection_kind, pg_column_size(i.collection_kind) AS bytes,
       d.symbol, d.display_name
FROM collection_catalog.collection_item_versions i
JOIN public.platform_classifications d ON d.code=i.collection_kind
ORDER BY i.item_code LIMIT 10;
```

**Impact**: 采集途径 1、人工回执 201、人工日历任务 1101 分开编号。采集途径为 1 MANUAL、2 WEATHER、3 SOIL、4 SATELLITE。库内列实测 2 字节。错类编号 201、未登记编号 99、错作物和非法数组成员被拒绝。应用启动时一次性校验字典值与应用角色写入权限，运行时复用类型绑定和结果解码，目录查询、写入、签名复核不逐行查字典。

### 约束与开销

#### [INFO] 以明确的数据完整性约束换取跨系统一致性

**Location**: `collection_catalog`、`public.research_obs_*`、`dataset.wide_rows` 及 `dataset.wide_columns`。

**Current**:

```sql
SELECT count(*) FROM pg_constraint
WHERE conrelid<>0 AND connamespace::regnamespace::text IN ('public','collection_catalog','dataset')
  AND contype='c';
```

**Problem**: SMALLINT 自身允许取值跨越多个分类。仅有外键只能证明编号存在。原有采集尺度、样本配对、用途子集和证据互斥也不能用一个编号替代。

**Fix**:

```sql
SELECT convalidated, count(*) FROM pg_constraint
WHERE confrelid='public.platform_classifications'::regclass GROUP BY convalidated;
```

**Impact**: 289 个分类外键全部验证通过，三个模式的表级 CHECK 总量由 1,201 增至 1,495。约束增加了写入校验和首次迁移成本。没有为每个低基数分类增设查询索引，两个大表的既有索引体积不变。两表均保持强制 RLS。旧版独立马铃薯 LAI 审核脚本已更新为编号判断，保留整行比对、幂等和拒绝漂移。

## 数据及功能证据

| 同批正式物理表 | 0063 | 0064 |
| --- | ---: | ---: |
| 气象记录 | 5,000,540 | 5,000,540 |
| 地上干物质记录 | 5,000,180 | 5,000,180 |
| 来源、证据、尺度三列每行 | 12 B | 6 B |
| 气象主堆 | 1,627.953 MiB | 1,628.328 MiB |
| 地上干物质主堆 | 1,775.992 MiB | 1,768.984 MiB |
| 两表主堆合计 | 3,403.945 MiB | 3,397.313 MiB |
| 两表索引合计 | 688.250 MiB | 688.250 MiB |

两张正式表共 10,000,720 行，含 1,000 万工程模拟记录和 720 条业务标记的隔离夹具。另核对 12 条静态土壤记录。按分类还原后，各组来源、证据、尺度、行数、日期范围及归档 ID 哈希和均一致。通过原有 restore_matrices 还原四份各 120 行的冻结快照，重算内容及矩阵摘要均与原始记录相同。78 个签名组件修订和 762 条目录查询结果在两个库均通过复核。已登记库状态保持 staged，新增采集项和映射均为 0。表重写后页内填充和行对齐也会改变，实际主堆净减少 6.633 MiB。气象表略增，未据此推断查询提速。本轮未重跑千万行海豚调度计时。

## 回归与发布说明

在独立空白、待审目录和本机专用工程派发库运行，应用账号与迁移账号分开。真实数据库用例根据相应测试环境变量连接。分组间有重叠，不合计为独立用例总数。

```powershell
python -m pytest -q tests/test_collection_archive_storage.py tests/test_dataset_relations.py tests/test_dataset_snapshot_prebuild.py::test_joint_check_freeze_train_and_independent_score_are_one_pipeline tests/test_current_overview.py::test_background_publication_serves_both_views_without_rebuilding tests/test_collection_safety_api.py::test_stored_dataset_corruption_blocks_read_and_training tests/test_shared_readings.py::test_exact_manual_storage_routes tests/test_platform_codes.py tests/test_collection_form_constraints.py
python -m pytest -q tests/test_potato_lai_qualification.py tests/test_collection_execution_qualification.py::test_qualification_contract_drift_rolls_back_the_entire_batch tests/test_platform_codes.py tests/test_collection_form_constraints.py tests/test_collection_archive_registration.py tests/test_collection_catalog_api.py::test_catalog_lists_cangshu_units_ranges_and_standards tests/test_collection_catalog_api.py::test_collection_directory_lists_all_items_and_filters_by_crop
python -m pytest -q tests/test_manual_dispatch.py
python -m pytest -q tests/test_study_collection_loop.py tests/test_report_tasks.py
python -m pytest -q tests/test_batch_shared_migration.py
```

登记目录、归档、摘要和冻结组通过 55 项。派发组通过 24 项，含 5 轮番茄 415 项及 100 地块 2,400 个任务。新库回放与结构比对 3 项通过。一次并发复跑遇到本机内存不足，另一组报表测试读到了复用库的历史任务。在空白隔离库串行重跑报表和受影响的登记用例，15 项均通过。马铃薯叶面积指数精确审核脚本复测通过。23 个变更 Python 文件头检查通过。

仅本地实施，没有推送、发布或连接生产。迁移会重写大表，部署前应备份并在维护窗口暂停 Research 写入和调度。先升级独立 PostgreSQL，按应用角色授权复核字典、登记指纹、冻结摘要和强制 RLS。只有未签证据的待审登记重新计算结构指纹，不自动批准，不替换既有批准证据。已批准环境需按实际变更重新审查。确认后再启用同版 Research API、dispatcher 和 worker。AgentP 和 SONO 的字段、路径、调用方式不变。本地旧版 API 进程须重新加载新代码后再访问新库。
