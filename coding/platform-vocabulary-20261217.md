# Research 2.0 平台取值与列语义审查

## 范围和决策

本地 PostgreSQL 18.2，起点 0060。按三个业务模式的所有基表与列清点，区分写入方、值域、读取方和约束。目录、API 和签名序列化使用合同标签。数据库用数字外键识别可独立登记的对象，用 PostgreSQL 枚举限定发布时固定的选择，开关用布尔值。正式外部标识、测量值、日期、用户说明、制品入口、签名与原始证据各按原语义处理。不从已有数据去重生成资格，也不因名称相似就使用同一枚举。

按 GLOSSARY、研究关系审查及作物建模标准核对 soil-weather-biomass。玉米地块日气象与静态土壤按真实快照绑定，样方地上干物质经表单、采集项、计划、任务和人工回执归档，按授权的同地块种植季和业务日期对齐。组件输入输出的语义、单位、操作、展示和版本都属于签名。采集途径为人工、气象、土壤、卫星。日历区分人工和自动，归档区分人工回执和第三方快照。采集尺度含地块种植季、采样点、样株和样方。宽表的实际样本不含地块级或土层级。来源类别、证据身份和执行批准各自校验，禁止把自动任务、模拟来源或待审映射当成合格实测。版本号、原件、冻结和独立测试角色不变。

## 方案与验收

优先复用模型、已登记单位和已有枚举。替换重复的单列白名单，保留组合外键、作物与来源、复核状态与审批证据、日期、采样对象、来源互斥和测量范围约束。新安装与独立库升级共用声明。逐项验证非法标签、错误组合、合法回写、历史签名、新旧宽表、发布和冻结。已有批准不自动延续。大表类型变更在备份后于本地执行，禁止连接生产、绕过 RLS 或签发新的业务批准。

## 本地验收结果

2026-12-17 在独立 PostgreSQL 18.2 核对 `modarchitect` 和 `modarchitect_test_fields18`。二者结构一致，均为 `0063_dispatch_attempts`。按每个模式的真实基表、字段、数据类型、生成表达式、约束、表单选项和调用方审查。升级前 187 张表 4,272 列，升级后 4,271 列。public 有 146 张表，collection_catalog 有 35 张表，dataset 有 6 张表。未把视图、系统表或 JSON 子键计为独立列。

| 处理方式 | 数量 | 依据 |
| --- | ---: | --- |
| 文本转枚举 | 316 | 由平台定义的有限状态、来源、采样尺度、端口语义、规程选项等 |
| 文本数组转枚举数组 | 4 | 观测尺度、运行操作、采样单位、组件能力 |
| 文本转整数外键 | 1 | 组件端口单位引用已有 51 号段 |
| 整数转布尔值 | 1 | 报表任务索引启用状态 |
| 删除冗余列 | 1 | 手工派发错误码完全由连续失败次数推导 |
| 保留原类型 | 3,949 | 已经具备合适的类型、外部身份、动态合同、科学测量及证据等 |

当前共有 35 个枚举类型、188 个标签、330 个枚举单列、4 个枚举数组。单列文本从 1,397 减至 1,079。按表统计的 CHECK 由 1,331 降至 1,201。这个数量用来交叉核查，不能单独作为性能结论。最终表结构、约束、声明式选项和取舍已记录在本地验收目录的全库列语义审查表。初始 SQL 是迁移输入，部署必须跑到 Alembic 最新版。

### 数据模型

#### [WARNING] 同一采集方式分散在多张表的文本列中

**Location**: `collection_catalog.collection_item_versions`、29 张人工表、3 张第三方表及 `modarchitect/persistence/vocabulary.py`。

**Current**:

```sql
-- 0060 目录代表性定义。其他表还使用常量、外键或子集检查。
collection_kind text NOT NULL CHECK (collection_kind IN ('manual','weather','soil','satellite'))
```

**Problem**: 原有约束能拒绝部分非法值，但各处独立列举会漂移，且把采集方式、日历任务和归档来源作为相同的文本进行比较时，数据库无法识别语义错用。

**Fix**:

```sql
-- 等价类型示意，由 0061 生成。升级时一并重建受影响的组合关系、视图和生成列。
CREATE TYPE collection_channel AS ENUM ('manual','weather','soil','satellite');
SELECT collection_kind, pg_typeof(collection_kind), pg_column_size(collection_kind), count(*)
FROM collection_catalog.collection_item_versions GROUP BY 1,2,3;
```

**Impact**: 全部 33 列统一，人工表固定为 manual。目录实测人工 219 行，其余三类各 1 行，均为 4 字节。客户端仍显示可读标签。日历 manual/automatic、归档 manual/third_party、证据性质和指标来源各保留专用类型。直接写未知值、给人工表单错误绑定土壤来源、用不同类型的 manual 直接比较均失败。采集方式不授予可执行资格。

#### [WARNING] 控件中的选项比数据库实际接收的值更严格

**Location**: `modarchitect/collection_forms.py`、`manual-collection-forms-v1.json`、`0062_form_choices.py`。

**Current**:

```sql
-- 0060 使用非空白引用域，不能验证表单备选项
production_use collection_catalog.entity_ref
```

**Problem**: 玉米和豇豆的生产用途不相同。仅用全平台通用的枚举也会错误接收其他作物的选项。仅采用枚举数组还可能漏掉数组内的 NULL。

**Fix**:

```sql
-- 等价语义示意，具体清单由原版表单合同生成
CHECK (production_use IN ('grain','fresh_ear'))
CHECK (array_position(observation_scales,NULL) IS NULL)
```

**Impact**: 复用 6 个作物表的用途与玉米含水率口径共 7 个选择控件。仅对值域更窄的作物生成子集检查。玉米 grain 和 wet_mass 写入成功，豇豆 fresh_pod 被玉米表拒绝，未知口径和空尺度成员被拒绝。气象按来源业务日，卫星按上海实际过境日，静态土壤日期为空。为卫星附加气象业务日被数据库拒绝。新增选项须同时评审发布版本和数据库迁移。

#### [WARNING] 组件、观测与任务中的平台值域未统一

**Location**: `component_catalog_v1.py`、`collection_archive_store.py`、`report_store.py`、`manual_dispatch_store.py` 及迁移 0061、0063。

**Current**:

```sql
-- 0060 代表性列
semantic varchar(96), unit text, active integer, manual_dispatch_error varchar(64)
```

**Problem**: 端口的语义、结果视图、组件能力与单位由发布制品约定。报表的启用状态只表示真假。手工派发失败时只允许一个脱敏错误码，重复保存会引入与次数不符的状态。

**Fix**:

```sql
-- 0063 的复核查询，字段值不影响身份授权
SELECT manual_dispatch_attempts,
       CASE WHEN manual_dispatch_attempts > 0 THEN 'manual_dispatch_unavailable' END AS last_error
FROM public.research_collection_execution_index;
```

**Impact**: 端口语义等使用签名清单的取值，单位复用平台整数目录，78 个组件修订均可无损复原并通过签名核对。启动时比对共享枚举和发布清单，发现不一致即拒绝就绪。报表索引使用 boolean。迁移 0063 在锁内检查连续失败次数与错误码，不匹配即失败。非活跃状态按当前申请状态判定。失败退避、成功清零、并发认领与过期回执均有真实数据库测试。

### 保留边界

#### [INFO] 保留外部原件、方案内标识和动态证据

**Location**: `platform_input_versions`、`collection_item_indicators`、`dataset.wide_columns`、`manual_obs_*` 和 `research_obs_*`。

**Current**:

```sql
SELECT catalog_key,source_kind,source_code,source_version,source_sha256
FROM public.platform_input_versions;
```

**Problem**: 同一字符串既可能是固定平台分类，也可能是外部标识、带签名的合同键、私有变量单位或实际规程。把现有数据的去重列表作为准入清单会误收拼写错误，也会阻断未出现过的有效值。

**Fix**:

```sql
-- 查看原件与内部编号的关联。应用启动时另行比对目录。
SELECT indicator_code,variable_code,catalog_key,source_kind,source_code,source_version
FROM public.platform_input_versions;
```

**Impact**: 来源映射按登记的完整组合校验。人工表的 29 个作物文本标识为生成常量，第三方记录保留 MLGrowth 原码及受支持作物检查，归档用整数关联。生育期随模板版本校验。等级、规程、地点、实物样本、私有变量单位等保留原值。184 列 JSON 类数据已按用途归类，包含动态规则、签名原件和取证。未将所有报文内部的键逐个拆列，后续发现稳定且需要检索或关联的子项，应单独定义发布合同与迁移，保留历史签名。

## 同批数据的实际对照

| 指标 | 0060 | 0063 |
| --- | ---: | ---: |
| 气象表行数 | 5,000,540 | 5,000,540 |
| 地上干物质表行数 | 5,000,180 | 5,000,180 |
| 两表主堆合计，MiB | 3,721.07 | 3,403.95 |
| 两表索引合计，MiB | 688.25 | 688.25 |
| 气象工程数据每行来源、尺度、证据合计，字节 | 48 | 12 |
| 地上干物质工程数据同三列，字节 | 38 | 12 |

两表共 10,000,720 行，含 1,000 万工程模拟观测及 720 行业务标记的隔离夹具，另核对 12 行土壤。按来源、尺度、证据种类逐组比对行数、最早与最晚观测日、归档 ID 的哈希和。另逐份比较 4 份冻结记录的研究、数据集 ID、存储内容摘要与矩阵摘要，一致。这里核对已有摘要，未逐行重算历史训练结果。两表主堆减少 317.125 MiB，约 8.52%。堆以 pg_relation_size 计，索引以 pg_indexes_size 计。重写会改变页填充，不能将全部差额都归于字段宽度。本轮未重新计时海豚调度、构表和冻结。

## 回归与部署边界

按用途分别使用基础目录、登记目录和仅供工程正例的派发库。以下各组有重叠，不能将数字相加作为独立测试数。测试命令在 Research 仓库使用虚拟环境并配置本地隔离测试连接，禁止对业务库运行夹具。

```powershell
python -m pytest -q tests/test_potato_lai_qualification.py tests/test_collection_execution_qualification.py::test_qualification_contract_drift_rolls_back_the_entire_batch tests/test_platform_codes.py tests/test_collection_form_constraints.py tests/test_collection_archive_registration.py tests/test_collection_catalog_api.py::test_catalog_lists_cangshu_units_ranges_and_standards tests/test_collection_catalog_api.py::test_collection_directory_lists_all_items_and_filters_by_crop
python -m pytest -q tests/test_collection_archive_storage.py tests/test_dataset_relations.py tests/test_dataset_snapshot_prebuild.py::test_joint_check_freeze_train_and_independent_score_are_one_pipeline tests/test_current_overview.py::test_background_publication_serves_both_views_without_rebuilding tests/test_collection_safety_api.py::test_stored_dataset_corruption_blocks_read_and_training tests/test_shared_readings.py::test_exact_manual_storage_routes tests/test_platform_codes.py tests/test_collection_form_constraints.py
python -m pytest -q tests/test_manual_dispatch.py
python -m pytest -q tests/test_study_collection_loop.py tests/test_report_tasks.py
python -m pytest -q tests/test_batch_shared_migration.py
```

基础目录组 30 项，登记目录组 54 项，派发 24 项，研究采集和报表 27 项，迁移 3 项，均通过。新增第三方日期用例后单跑表单约束文件 4 项全部通过。派发组包含 5 轮各 415 项的番茄计划、100 地块共 2,400 个任务和授权失败重试。工程正例使用专用测试库的仓库内测试凭证。未获准的精确映射会返回 422。两套本地目标库保留 staged，无新增批准。迁移在带表单及不带表单的新库、回退再升级和已有库上核对，Alembic 未发现元数据差异。

仅完成本地验证。迁移 0061 将重写归档表，需预留堆、索引、WAL 及备份空间，先停写和暂停 Research 调度。完成独立 PostgreSQL 迁移与应用角色授权后，复核登记指纹、历史签名、执行资格及 RLS，再启用同版 Research API、dispatcher、worker 并恢复海豚调度。旧批准不能因迁移自动继承。AgentP 和 SONO 的接口字段、标签、请求路径及状态码均不变，无需联动部署。
