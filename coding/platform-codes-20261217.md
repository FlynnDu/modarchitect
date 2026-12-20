# Research 2.0 平台编码

## 关系及安全审查

按 GLOSSARY、知识库、作物建模开发标准、组件规则与 research-relationship-review 审查 PostgreSQL 18.2 的 0056 结构。当前库组件 64 个、准确修订 78 个、端口 277 行、参数 217 行。模板方法 1626 行，包含 36 个模板。采集目录有 222 种采集项技术键、32 种表单键和 812 组采集项字段键。外部供应商名称、MLGrowth 作物键、仪器或国际单位符号及算法入口仍有协议用途。

以 soil-weather-biomass 为例，模板选择玉米和准确版本的多变量线性训练组件，模型推理固定 multivariate_linear_predict 及相应修订。日均温、辐射及降水取同地块种植季，土壤为静态参考，干物质来自有回执的同日样方。工作计划经采集项和字段形成任务，录入校验后由 T6 依授权取数。编号不改变作物、版本、采样单元、目标尺度、训练角色、来源、制品或执行资格。端口名可以跨组件重复，同一版本的输入和输出也可能同名，方向及位置继续参与身份。原始来源和冻结结果不从编号推断业务含义。

## 决策

直接对全新部署采用数字编号。参考 [W3C SKOS 记号与标签](https://www.w3.org/TR/skos-reference/#notations) 和 [W3C 持久标识与版本](https://www.w3.org/TR/dwbp/#DataIdentifiers)。8 位十进制、分段和具体号段为 Research 项目自行约定。前两位是命名空间，后六位为显式登记的序号，从 1 起。按整数存储。版本、显示名称、分类调整和科学单位都不得改变编号。技术键为软件执行或外部协议的一部分。数据库内部关联采用编号，HTTP 目录提供 platform_code，签名合同维持自身技术语义。保留版本化合同和按租户、研究、作业、对象校验的强制边界，不增设旧版编号别名、双写或备用查询。

- 10 组件，11 端口名称，12 参数名称，20 研究模板，30 作物。
- 40 表单，41 采集项，42 归档结构，43 采集项内字段。字段以采集项和字段名共同定位。43 的号码不能替代实际物理列名。
- 50 指标来源，按来源种类和定义代码识别，版本和摘要另行核对。51 单位，52 科学变量。局部节点、规则、用户自定列仅在所属方案或数据集有意义，不跨研究合并。
- 比较过按名称推导、按数据库自增分配、显式登记三种方案。选最后一种，避免重装、乱序和重命名导致漂移。以安装包中明确的编号表生成数据库字典和运行映射。新编号只追加，退役编号留空缺，不得改作他用。运行账号只读，登记不授予采用或训练资格。
- 验收要求包括稳定唯一、错域和未知编号拒绝、实际目录覆盖、不同修订共用组件编号、模板和组件合同准确、研究创建与回读、冻结结果可查以及数据库授权检查。

## 采集项与版本

第二轮按全部 code、version、revision 字段审查。32 个直接表单入口又派生出 462 个细分项目。67 张归档表共用一套准确合同，不能让任意字符串搭配生效。采用 41 号段采集项、40 号段表单及各自正整数修订。现有 4 个采集目录批次和 3 个表单批次分别编码，发行标签保留在包内对应关系。日期标签、展示用名称不能充当数据库主键。按准确清单冻结采集项编号、修订、表单编号、表单修订、作物和归档类型的允许组合。关系约束不授予业务采用资格。字段代码必须属于该采集项，来源按种类、变量、外部版本、签名核对。

目录与归档共用数据库边界编码，应用依照原始合同处理字段、单位和制品。归档原件核验继续依据任务和快照。对跨系统的作物、科学单位、外部来源要验证登记，保留供应商返回的原始字段。独立测试仍按成员与研究权限分开，替换采集项版本或错配表单需拒绝。只有重新审查当前数据库物理指纹后才可暂存，旧批准不能自动续签。

## 单位与外部指标

逐项检查 20 个自动指标的技术名称，均能对应原安装包科学变量。第三方目录的 metric_code 使用 52 号段，表单与第三方单位统一引用 51 号段，已有指标、类别、单位三元组外键继续校验。单位符号、外部产品和版本仍原样供签名和接口解析。不存在的单位即使字段允许空也不能转为空。检查依据为随包输入、单位定义和现有采集表单，不新增来源或接入授权。

### 本机验收结果

在本地 PostgreSQL 18.2 的隔离实例上完成。业务库 `modarchitect` 与压测库 `modarchitect_test_fields18` 的版本都是 `0059_metric_codes`。旧版对照为 `modarchitect_test_fields18_0056`。恢复完整备份时忽略了外部表空间映射。旧库由 PostgreSQL 迁移到同一块 E 盘下的独立表空间。默认表空间、WAL 和唯一的自定义表空间都在 Ubuntu 的 Linux 文件系统中。原有 D 盘表空间已删除，本地启动脚本已改为检查实际表空间。

检查了 public 的 146 张表、collection_catalog 的 35 张表和 dataset 的 6 张表。134 张表的列名匹配 code、version、revision 或 catalog_key，共 658 处。两个库的字段清单一致。291 处数字编号、213 处数字修订（包括自生成的前一修订）是改造后现状，包含原本已经采用数字的列。登记 12 个号段的 2269 个键、494 个采集项修订组合和 173 组来源合同。29 张作物表由数据库生成固定作物键。MLGrowth 表单仅接受这 29 个已登记作物键。第三方指标目录目前有 20 个指标，来源类别、变量和单位必须同时匹配。另有 92 处农艺规程、阶段或商品等级字段使用适用标准原值，并未自行设定统一的农艺枚举。局部规则、设计节点、动态宽表列、展示名称及外部来源签名保留原语义。

以番茄微环境原位观测为例，采集项 41000445 修订 4 对应表单 40000027 修订 3，作物 30000027。多变量线性预测组件 10000039 的修订 1 至 3 共用编号。78 个组件修订全部还原和核签通过。暂存采集目录复核无新增条目、无新增映射，未变更任何批准。

| 两张正式表 | 全表行数 | 六列平均字节，旧 → 新 | 行平均字节，旧 → 新 | 首轮筛选中位数，旧 → 新 | 复测中位数，旧 → 新 |
|---|---:|---:|---:|---:|---:|
| 气象 | 5,000,540 | 92.4 → 20 | 434.8 → 370.8 | 1314 → 1074 ms | 1031 → 927 ms |
| 地上干物质 | 5,000,180 | 117.2 → 20 | 462.5 → 377.0 | 1203 → 976 ms | 1263 → 1037 ms |

六列为采集项、采集项修订、表单、表单修订、作物和归档类型，分别用四个 integer 和两个 smallint 存储。逐组比对企业来源、作物、采集项、表单、修订、归档类型、行数、日期范围及归档 ID 哈希汇总，12 组全部相符。应用角色只读复查两个研究锚点，120 行清洗材料全部通过，6 条列定义一致。千万行属于两张表的混合背景数据，该研究没有采用全部千万行。

| 合计空间 | 原库 MiB | 新库 MiB | 变化 MiB |
|---|---:|---:|---:|
| 表主体 | 4476.73 | 3721.07 | −755.66 |
| 索引 | 816.35 | 989.53 | +173.18 |
| 含辅助存储总量 | 5294.39 | 4711.19 | −583.20 |

以上为空间采样时点的值。恢复后重建了主键和回执、快照唯一索引，这几个索引均不含六个改造列。索引实际增加，主要增量位于气象的 submission_id 和干物质的 snapshot_id 索引。两表总量下降约 11.0%。后续自动维护可使文件尺寸小幅变化。

对两个 E 盘库各预查一次，在同一实例禁用并行扫描，按 mixed_fields、玉米、采集项、修订和 2021 年日期区间，轮换先后顺序分别测 4 轮及 6 轮。每表每次命中 166700 行。取 EXPLAIN ANALYZE 的 Execution Time，包含全表筛选，未含客户端取回明细。缓存、恢复后的物理布局及本机负载也会影响实测，不能据此承诺线上加速比例。既有索引不按上述条件建立。这里没有重新触发海豚调度或新训练，历史调度计时不能当成本轮成绩。

#### [WARNING] 采集记录重复存储可变长度合同键

**Location** public.research_obs_weather、public.research_obs_aboveground_dry_biomass 及共用归档定义

**Current** 0056 对照库的采集项和修订依赖文本。

```sql
SELECT pg_typeof(item_code), pg_typeof(item_version),
       pg_column_size(item_code), pg_column_size(item_version)
FROM public.research_obs_weather LIMIT 1;
```

**Problem** 固定字符数只能限制外观。名称重复出现在每条观测，既增加占用，也不能单靠长度约束拒绝未登记的组合。PostgreSQL 的 [char(n) 会补空格](https://www.postgresql.org/docs/18/datatype-character.html)，[integer 和 smallint 分别占 4 和 2 字节](https://www.postgresql.org/docs/18/datatype-numeric.html)。

**Fix** 0057 至 0059 改用平台登记编号及数字修订。目录以组合外键约束已登记修订，归档在写入时复用原始任务及来源校验。以下查询可在新库核对登记关系。

```sql
SELECT v.item_code, v.item_version, v.form_code, v.form_version, i.contract_key,
       pg_column_size(v.item_code), pg_column_size(v.item_version)
FROM collection_catalog.collection_item_versions v
JOIN public.platform_codes i ON i.code = v.item_code
WHERE v.item_code = 41000445;
```

**Impact** 双表同批数据的六列降至每行 20 字节。重写大表需要额外空间，升级前应核实每个表空间、临时目录和 WAL 实际所在的磁盘。不得将采集目录身份等同于业务资格。

## 验证与独立发布

- 两个隔离测试库执行 Alembic 升级及 check，基础目录库从 0059 回退到 0056 再升至 0059。验证改动后的 0059 时另从 0058 重新升级。两个应用库的 Alembic check 均无差异。
- 基础目录库 29 项和已登记目录库 48 项通过。两组都含平台编码测试。检查 Python 文件头 29 个，git diff --check 通过。
- 测试使用本机隔离数据库。基础目录和已登记目录分别使用专用测试连接，以下命令不在业务库执行。

```powershell
python -m pytest -q tests/test_potato_lai_qualification.py tests/test_collection_execution_qualification.py::test_qualification_contract_drift_rolls_back_the_entire_batch tests/test_platform_codes.py tests/test_collection_form_constraints.py tests/test_collection_archive_registration.py tests/test_collection_catalog_api.py::test_catalog_lists_cangshu_units_ranges_and_standards tests/test_collection_catalog_api.py::test_collection_directory_lists_all_items_and_filters_by_crop
python -m pytest -q tests/test_collection_archive_storage.py tests/test_dataset_relations.py tests/test_dataset_snapshot_prebuild.py::test_joint_check_freeze_train_and_independent_score_are_one_pipeline tests/test_current_overview.py::test_background_publication_serves_both_views_without_rebuilding tests/test_collection_safety_api.py::test_stored_dataset_corruption_blocks_read_and_training tests/test_platform_codes.py tests/test_shared_readings.py::test_exact_manual_storage_routes
```

正式切换涉及物理类型变化。新建独立 Research PostgreSQL 库，先安装目录、执行迁移与最小授权，使用匹配代码完成登记和授权复核，再切 Research API、dispatcher 和 worker。旧进程不可共用新库。AgentP 与 SONO 沿用原合同，需要显示新编号时再依次接入新增字段。当前仅本地验证，未发布或连接生产。
