# 训练前检查、冻结并训练一体化及快照历史

2026-12-10；基线v0.5.30 / ece8eea。当前范围以本文件为准：取消独立前置冻结与外部快照训练；仅本地编码、隔离PostgreSQL验收，不推送、不打tag、不部署。

## 前置关系与复用

已核对AGENTS.md、wiki/index.md、作物建模开发标准、关系与数据安全审查、GLOSSARY和Python项目/Karpathy规范。研究版本 → 实施/采样单元 → 真实回执/来源 → 完整观测 → 权威readiness → 同事务冻结/运行/队列 → Worker → 独立评分 → 训练快照历史。保留单位、方法、样本、日期、血缘、RLS及独立地块/原始事实零交集；不插值或降低采样、可辨识性、训练/留出门槛。

沿用study_loop.readiness / training_scope.scope_readiness判断及构表；失败诊断复用完整行提取，独立分区按已采用independent_test_study_ids。默认同日容错的raw blocked不能推翻ready，仅权威waiting_collection列阻断明细。

### 关系盘点与采用决定

| 原有能力/缺口 | 本轮决定与调用方 |
| --- | --- |
| 单实施readiness、联合scope_readiness已有资格和构表规则，但等待状态缺三组数 | 保留状态机，在dataset_snapshots.describe_readiness统一补充只读诊断；内部_member_only仍供联合构表，不先误杀单成员小样本 |
| dataset_partitions已有截止日、分区摘要与原始记录零交集检查 | 检查、冻结结果、四个详情共用dataset_summary；只读诊断允许未知截止日，不把诊断内容送入训练 |
| DatasetStore.save / RuntimeStore.enqueue支持共享事务，但首轮/日周期绑定在事务外 | 同一授权事务覆盖保存、运行、数据库待投递队列、绑定；复用原幂等身份，运行查重前不插新快照 |
| 同表混存训练、预测与评分输入 | 新预测显式标用途；历史索引只纳入有train引用且无非训练标记的快照，兼容无标记预测；不迁移、不改写历史 |
| 版本与成长路线分别读元数据 | snapshot_history两次批量RLS查询，统一编号后过滤；内部计算读version默认不附历史，避免循环与额外查询 |

本轮不新增组件、模板或农业输入，不改变科学变量和原取数/录入合同。直接检查当前归档manifest/profile所得的验收关系如下；表单字段始终由归档准确映射解析，不在新模块硬编码表单或单位。

| 用途/作物 | 准确指标来源 | 采集项及版本 | 尺度/单位 | 进入构表与验收 |
| --- | --- | --- | --- | --- |
| 玉米因素X | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_maize_soil_testing@2026-12-02.2 | point / mg_kg，0–20cm方法身份保留 | 原表单回执→同点同日observations特征→multivariate_linear_training r2 |
| 玉米目标Y | sampling_indicator:lai@1.1.0 | manual_maize_canopy_survey@2026-12-02.2 | point / m2_m2 | 原表单回执→同点同日目标；5行/空/缺采不降低8训练+2留出门槛 |
| 番茄因素X | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_tomato_micro_environment@2026-12-03.1 | point / umol_m2_s | 原位点位背景，仅沿既有点位-样株关系配对，不跨日补值 |
| 番茄因素X | sampling_indicator:canopy_air_co2_ppm@1.0.0 | 同上 | point / ppm | 同上；瞬时环境值不假定缓变 |
| 番茄因素X | sampling_indicator:root_zone_temperature_10cm@1.0.0 | 同上 | point / celsius，10cm身份保留 | 同上 |
| 番茄因素X | sampling_indicator:substrate_water_content_observed@1.0.0 | 同上 | point / fraction | 同上 |
| 番茄目标Y | sampling_indicator:fruit_set_count@1.0.0 | manual_tomato_plant_growth_survey@2026-12-02.2 | plant / count，非破坏性稳定样株 | 三株×五个完整同日重合日=15行；保留原样株独立单元与采样门槛，不能称15个独立生物重复 |

不同地块的测试分区按独立物理边界和原始观测/提交/来源零交集守门；开发验证为时间留出，不能拿来标称独立地块测试。工程测试的数值均明确SIMULATED，不作为番茄或玉米生产精度证据；外部品种登记/目录批准使用隔离替身，采集、RLS、PG事务、组件计算与内部Worker HTTP走真实实现。

## 接口收口

- 移除POST studies/{id}/dataset-snapshots及DatasetSnapshotBuild；GET保留，写请求405。
- scope-training / initial-training只接受省略、null或空对象；非空字段（含dataset_snapshot_id）422。删除相应领域分支和独立冻结方法。
- GET training-readiness纯只读；成功保留全部原证据，追加三组数、门槛、dataset_summary、组织粒度与划分依据；失败保留原状态/问题，返回valid_rows、available三组及顶层统一三组、blocked前50、门槛及中文原因。
- POST检查失败不写快照、运行或首轮等待状态。scope直接返回诊断；initial保留原view字段，training_json及新增training_status/readiness体现诊断，顶层追加数量/message。独立测试发起方保留原HTTP422并返回结构化诊断。
- initial成功保留view字段（status仍为实施状态），顶层追加snapshot_code/dataset_snapshot_id/三组数/summary；scope追加相同元数据。重放读取实际绑定快照，不能用实时资料改写历史统计。

## 事务与幂等

复用DatasetStore.save、RuntimeStore.enqueue的共享DesignTransaction；扩展快照读、运行replay和首轮/日周期绑定的共享事务支持，验证同存储/同RLS主体。方案锁内复核当前范围，先查已有幂等运行；没有时才插快照、提交运行/队列并绑定首轮/日周期。任一步失败整笔回滚，禁止可见的新孤立快照。并发只产生一套快照/运行。

保留原初次/范围/每日幂等身份；相同实际训练输入复用原运行及其快照，不因截止元数据变化先插无运行D02。范围变更按新范围检查训练。每日时钟/等待重评保持；旧已封存未绑定运行的恢复继续校验后绑定，不改历史内容。

## 历史与用途隔离

GrowthPipelineStore两次批量查询，只索引关联kind=train运行的快照，按设计分配D号后再过滤版本/实施。普通预测和独立评分输入不进入D号/最新训练卡；训练快照后来用于预测仍保留。旧未训练通用输入保留存储/原读取入口，不冒充新训练历史；不移除其他用途的原数据接口。

追加v0.5.31候选热修：predict仅在本次新建输入（未指定已有dataset_snapshot_id）时写prediction_input=true；记录索引显式排除prediction_input/independent_validation标记。旧无标记记录通过训练运行关联筛选排除prediction-only；同时被train和predict引用的原训练快照仍保留。单日期历史摘要ValueError只读兜底继续保留，不靠异常吞掉来掩盖用途错选。补新/旧预测、复用训练输入与四入口/实施历史联合回归；不修改生产历史。

三个版本详情与growth-pipeline返回同一历史。旧缺summary只读计算；日期不足保持未知划分；v0.5.28无快照运行不补造D号。growth-pipeline按当前范围的只读检查判断是否能发起新训练，历史冻结/模型仍只读；不再推荐引用旧快照ID。新范围资料就绪时允许冻结新版本，不用旧快照资格阻断新范围训练。

## 验收计划

1. 写快照405、外部快照字段422、空体兼容。
2. 单实施/联合独立分区检查准确三组/门槛且不落库；5行、空、严格缺采、普通地块选独立测试均有正确诊断。
3. 番茄7天/3天有待采但完整行达门槛，检查和训练一致放行，age_days=0。
4. 一次训练返回D01、三组数，四个详情同号；真实Worker训练/独立评分，重放/并发不生孤立快照。
5. 真PG队列故障验证快照/运行/队列/首轮绑定一起回滚；RLS、范围变更、历史运行兼容。
6. 训练后预测/独立评分不改变训练D号与统计。
7. 指定v3/v2相关回归（并含每日训练）、Ruff、文件头、diff；记录真实命令与结果。

## 实施与证据

旧设计和原验收记录已备份到私有.scratch/batch-shared/prebuild-design-before-integration-20261210.md，不能当作本轮验收结果。本轮取消独立写快照、外部快照请求模型及无调用方的created返回分支；内部frozen_readiness仅用于恢复旧首轮已绑定输入，不作为新公开训练分支。

### 改动文件

- 权威编排/历史：modarchitect/dataset_snapshots.py、dataset_snapshot_history.py、study_loop.py、training_scope.py、daily_training.py。
- 执行/统计：modarchitect/studies.py、dataset_partitions.py、growth_pipeline.py、runtime/training_readiness.py。
- 共享事务/查询：modarchitect/persistence/dataset_store.py、study_loop_store.py、growth_pipeline_store.py、modarchitect/runtime/store.py。
- API：modarchitect/study_loop_routes.py、designs.py、routes.py；协议见docs/dataset-snapshots-api.md。
- 测试：tests/test_dataset_snapshot_prebuild.py、test_independent_test_pipeline.py、test_training_scope.py、test_design_api.py。

### 真库与可复跑命令

使用E:/python/modarchitect/.venv/Scripts/python.exe（下方记为$py），WSL Ubuntu独立Docker Engine、本机127.0.0.1:15457隔离PG；未使用Docker Desktop或生产/预览库。v3、v2分别从已有独立验收种子克隆并迁至0043，原种子、预览与生产数据保持原样。私有连接配置存仓库外，命令只选配置目录，不打印URL/密码；本轮无新迁移/依赖。

实际运行的包装器.scratch/batch-shared/run_tests.py验证本机端口与数据库名前缀，注入低权限应用连接和仅验收DDL所需管理员连接，设置PYTHONPATH为本工作树。以下为实际命令（私有环境目录、低权RLS核验及源码/JUnit摘要记录在.scratch/batch-shared/integrated-final-evidence.json，不含连接密码）：

```powershell
$py = 'E:/python/modarchitect/.venv/Scripts/python.exe'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
# MODARCHITECT_DECOUPLING_TEST_CONFIG选择仓库外的本轮独立配置目录
& $py -B -X utf8 .scratch/batch-shared/run_tests.py -xq tests/test_dataset_snapshot_prebuild.py --tb=short
& $py -B -X utf8 .scratch/batch-shared/run_tests.py -xq tests/test_cross_frequency_alignment.py tests/test_independent_test_pipeline.py tests/test_design_api.py tests/test_research_datasets.py tests/test_model_dataset_lineage.py --tb=short
& $py -B -X utf8 .scratch/batch-shared/run_tests.py --database-v2 -xq tests/test_study_collection_loop.py tests/test_training_scope.py tests/test_daily_training.py --tb=short
& $py -B -m ruff check modarchitect tests/test_dataset_snapshot_prebuild.py tests/test_independent_test_pipeline.py tests/test_training_scope.py tests/test_design_api.py
$changed = @(git diff --name-only -- '*.py') + @('modarchitect/dataset_snapshots.py','modarchitect/dataset_snapshot_history.py','tests/test_dataset_snapshot_prebuild.py')
& $py -B -X utf8 E:/CodexData/home/skills/python-project-standards/scripts/check_python_headers.py @changed
git diff --check
```

本轮真实重跑遇到并已记录的适配：training_scope调度替身透传新增transaction/lock参数，保留实际PG读取；旧“未训练通用输入显示D号”用例改为先断言不编号，再经真实旧运行入口建立训练关联并完成Worker，以继续验证缺summary历史统计/晚到观测不改历史。该用例明确设8训练/2开发，未放松门槛。新增范围变更用例须按原CAS合同传expected_scope_id，409保护保留。

### 当前验证结果

| 组别 | 结果 | 本地证据 |
| --- | --- | --- |
| 新增收口/热修闭环 | 14通过，0失败/错误/跳过；266.13秒 | .scratch/batch-shared/integrated-final.log及-result.json指向的JUnit |
| v3跨频率18、独立分区26、方案API15、来源构表1、模型血缘1 | 61通过，0失败/错误/跳过；197.61秒 | .scratch/batch-shared/integrated-regression-v3-r2.log及-result.json指向的JUnit |
| v2采集闭环18、联合范围12、每日训练8 | 38通过，0失败/错误/跳过；146.71秒 | .scratch/batch-shared/integrated-regression-v2-r2.log及-result.json指向的JUnit |
| Ruff | All checks passed | 上述完整命令，覆盖modarchitect及本轮测试 |
| 文件头 | checked=20 failed=0 scan_errors=0 | 上述$changed列出17个已跟踪Python改动和3个新增Python文件 |
| diff | git diff --check退出0 | 无空白错误 |

最终共113项通过，0失败、0错误、0跳过，已逐组解析JUnit核对完整收集清单。新增14项覆盖单地块9/3/0与联合18/6/12、5条/空/缺采诊断、普通train地块选入独立分区、番茄7/3天15行同日有效观测、首轮和范围双入口并发、真PG队列故障完整回滚后D01重试、范围变更D02且D01统计不变、新旧单日预测及训练快照被预测复用。事故链路验证四个详情及实施历史全部200、只保留真实D01与准确9/3/12，另直接验证单日只读摘要cutoff=null兜底；跨企业历史返回404。

低权限应用连接复核rolsuper=false、rolbypassrls=false，research_dataset_snapshots/research_runs的RLS开启，数据库均为0043。两条队列故障用例的临时触发器/函数finally清理后数量均为0；验收库保留，可复核原始结果。此前最后一个测试漏传CAS范围号导致409，按原合同补齐后完整14项重跑通过；不把此前13/14当最终结果。各回归仅有既有Starlette TestClient/httpx弃用提示；未改动测试框架依赖。

迁移号使用隔离迁移角色只读回查；应用角色不能读取alembic_version，未为此扩大权限。验收结束已核对PID/命令行并释放本次独立WSL前台保活进程；未停止或删除测试容器、验收库及原数据。最终证据JSON记录20个Python文件与三份JUnit的SHA256，可用于复核本次验收对应源码。

只验本地代码/数据库/内部Worker计算链路；未声称生产热修已生效、真实DolphinScheduler或浏览器联验已完成。本轮不提交、不推送、不打tag、不部署，也未修改正式安装包版本。静态预览与前端代码未改动。

## 追加性能整改：共享采用批量读取与成长路线轻量检查

用户已明确验收边界：CollectionTaskStore.accepted与HTTP training-readiness的SQLAlchemy查询计数、原单条读取逐字节对照，以及growth-pipeline避免无变化时重复构表。沿用Python项目规范、Karpathy及TDD，先复现查询随任务数线性增长，再实施最小改造；不以耗时阈值替代常数查询数和内容一致性断言。

事实：accepted对每条共享任务调用adopted_task；StudyLoopStore日历上下文也逐条调用该方法，training-readiness会经过该路径。因此两个调用方都必须批量化。旧人工归档读取入口保持原行为，不把旧数据迁成共享数据；原单条读取保留为兼容入口和对照。

设计：同一RLS事务中按task_ids批取采用、按manifest引用批取可见原观测、批取动态字段，并按profile分别批取类型表。索引同时包含profile/result_id/observation_id/capture_id，保持原精确归属核验；复用原数字表示、单位、字段摘要、采用字段白名单、记录顺序及回执整体摘要校验。批量结果仅在本次事务局部复用，不建跨请求授权缓存。空输入零查询；缺原观测、缺类型行、错capture、字段摘要或采用摘要错误仍拒绝。关系矩阵与农业科学边界沿上节，不改变任何指标/单位/时间/样本/分区。

成长路线采用保守轻量路径：仅最新训练与冻结卡对应同一快照、无新观测且当前范围/成员上下文及已结束采集范围不变时，使用封存资料的原资格检查，避免重新读取全部采集任务并重构观察表。业务日推进带来新任务、范围或权限/绑定变化、自动来源或缺少历史证据时回退实时检查。不能只凭has_newer_observations=false断言ready；不保存前端ready缓存、不降低任何门槛。

验收：真实低权PG创建至少24个共享任务及更大同类样本，对比旧单条回执和新批量结果（含顺序/完整血缘/摘要），用before_cursor_execute断言accepted与HTTP检查SQL数量不随N增长；跨主体与缺类型行/摘要漂移等负例继续通过。成长路线无变化、补录、新任务日、范围变更均与强制实时结果完全一致；无变化断言不调用实时readiness。完成后重跑上一轮113项及共享采集相关回归，更新本节真实结果。

### 实现边界与本轮证据

- shared_observation_reader新增observation_values_batch/adopted_tasks；原adopted_task单条路径保留，批量预取使用同一数字/单位/摘要和adoption_records组装逻辑。类型缓存以profile/result_id/observation_id/capture_id四元组定位；返回值拷贝避免跨采用共享可变字典。只更换读查询，不改记录、SQL权限、表结构或公开字段。
- accepted按原任务日期/UUID顺序回填批量采用；hydrate_events的共享回执也批取，避免另一日历入口留下同类N+1。
- unchanged_snapshot_readiness只在上述不变条件且没有自动来源时采用；每次仍复查RLS成员、上下文摘要、实际关闭范围、品种与必需任务状态，再复用frozen_readiness的准确准备/门槛规则。不可靠的历史/配置或资格变化回退原入口，不把has_newer_observations=false直接等同于ready。
- 时间推进需要单独守门：没有新回执，也可能刚有一个应完成日进入范围。真库用例确认此时等待采集，不能用旧ready掩盖；补录后重新ready，旧D01统计不变。scope变化同理。

用户提供的SR850线上1644条SQL/4.7秒是旧版现场证据；本轮未在线上执行性能修改或压测。下表为本地隔离PG的真实SQLAlchemy before_cursor_execute计数，包含实际RLS查询（采用函数列在已绑定tx内单独计数），不以本地耗时推断线上延迟：

| 场景 | 原路径 | 新路径 | 内容/语义核对 |
| --- | --- | --- | --- |
| accepted，22/24个已完成任务、2个profile | 92/100条SQL，线性增长（失败用例） | 9/9条SQL | 原值、UUID、记录顺序、源字段血缘、回执摘要逐字节相同 |
| HTTP training-readiness，22/24任务 | 旧逐项读取由上行和现场剖析确认 | 34/34条SQL | 11/12有效行、9训练、2/3开发、0独立，均ready |
| 番茄生长调查/总叶面积/鲜重，27任务、3个profile | 原单条逐个回读作为独立对照 | 6条共享SQL：采用/观测/字段各1，3类型表各1 | 9株同日三项，原破坏性/非破坏性合同不变，全部回执逐字节相同 |
| growth-pipeline，单实施无变化 | 实时readiness被调用1次，66条SQL（失败用例） | 不调用实时构表，50条SQL | 与强制实时公开响应完全相同 |
| growth-pipeline，显式单成员范围无变化 | 强制实时入口作为对照 | 不调用实时构表，79条SQL | 与强制实时公开响应完全相同 |

9项新增真库性能/兼容用例已通过（116.94秒，0失败/错误/跳过）：含空输入零SQL、重复ID去重、跨企业返回空、三profile单次读取、字段摘要/采用摘要漂移拒绝。另将原真库缺类型行用例扩为单条/批量双入口，继续验证绝不回退回执JSON。漂移与缺类型行只在可回滚隔离事务临时禁用对应防改写触发器，随后恢复原事实；不更新生产或历史快照。

本轮私有环境配置目录为仓库外modarchitect-readiness-performance-20261210及modarchitect-performance-regression-20261210，均在127.0.0.1:15457独立PG、0043；本次启动并持有独立WSL前台保活，容器恢复健康后才克隆/验收，首次连接启动超时未计为业务测试失败。未启动Docker Desktop。命令仍用上文$py与run_tests.py：

```powershell
# 性能专项
& $py -B -X utf8 .scratch/batch-shared/run_tests.py -xqs tests/test_shared_readiness_performance.py --tb=short
# v3及完整共享采集调用方
& $py -B -X utf8 .scratch/batch-shared/run_tests.py -xq tests/test_dataset_snapshot_prebuild.py tests/test_cross_frequency_alignment.py tests/test_independent_test_pipeline.py tests/test_design_api.py tests/test_research_datasets.py tests/test_model_dataset_lineage.py tests/test_shared_collection_jobs.py tests/test_shared_collection_datasets.py tests/test_shared_collection_database.py tests/test_shared_collection_concurrency.py tests/test_collection_decoupling.py --tb=short
# v2历史与每日调度
& $py -B -X utf8 .scratch/batch-shared/run_tests.py --database-v2 -xq tests/test_study_collection_loop.py tests/test_training_scope.py tests/test_daily_training.py --tb=short
```

性能最终日志performance-final.log，v3/v2日志performance-regression-v3.log、performance-regression-v2.log；各-result.json指向独立JUnit。全部结果如下，均已解析JUnit核对文件清单和0跳过，不能与上一轮独立113项重复累加：

| 本轮组别 | 通过数 | 失败/错误/跳过 | 耗时 |
| --- | --- | --- | --- |
| 性能专项 | 9 | 0/0/0 | 116.94秒 |
| v3核心75项及共享采集30项 | 105 | 0/0/0 | 539.99秒 |
| v2历史、联合范围、每日训练 | 38 | 0/0/0 | 134.06秒 |
| 合计 | 152 | 0/0/0 | 各独立库分组运行 |

v3共享回归包括jobs 9、datasets 3、database 9、concurrency 5、decoupling 4；原14项快照收口/预测热修、18项跨频率、26项独立分区、15项方案API和2项来源/血缘均重新通过。当前SQL计数、三份JUnit摘要、24个源码SHA256及私有环境目录见.scratch/batch-shared/performance-final-evidence.json；不含连接密码。低权角色再次确认非superuser/非bypassrls，快照/采用/原观测/动态字段均强制RLS，防改写触发器禁用残留0。测试库均0043，未新增迁移。

Ruff命令覆盖modarchitect以及本轮6个改动测试文件，All checks passed；文件头命令按上文$changed追加tests/test_shared_readiness_performance.py后检查24个自有Python文件，failed=0、scan_errors=0；git diff --check退出0。归档后再次核对24个源码摘要全部一致，核验PID/命令行后释放本次WSL保活，保留容器、验收库和原数据。Nomad多worker、发布版本、远程和部署配置本轮均未调整。

## v0.5.31 正式发布授权与公开范围

2026-12-10用户正式授权双端发布和生物所部署，上文“不推送/不部署”仅描述此前开发验收阶段。正式版本为0.5.31；本次无数据库迁移，沿用0043，27类采集合同与表定义不变。公开提交仅含24个已验收Python文件、pyproject.toml、本设计、2.0性能规划和docs/dataset-snapshots-api.md（共28文件），不含旧轮次未跟踪文档、.scratch、私有环境、凭据或内部部署日志。

安装包从准确公开Git对象构建，整包核对路径集合和字节摘要后在候选镜像验证OpenAPI版本、独立写快照入口移除、只读入口保留及静态依赖链。双端提交/tag、Harbor digest、生产容量与连接预算、Nomad资源/worker配置、回退身份和线上只读业务/耗时证据保存在仓库外发布流程使用的私有.scratch/release-0.5.31记录并交接，不将内部日志加入公开历史。不得以版本号或HTTP200代替三组计数、单日预测隔离与性能实际回读。

## 2026-12-21 成长详情查询复核

模型详情首次加载并发请求训练详情、实施概览和预测记录。设计成长查询在已有三次冻结训练时又进入 scope_readiness，对六个成员分别从资产池重建清洗宽表。单次请求执行 99 条 SQL。浏览器三次测得 1693、1643、1591 毫秒。

本次只调整 growth_pipeline.py 的只读就绪判定。沿用 uses_cleaning_pipeline 识别资产池方案，通过当前受权发布读取核验采用范围、输入代次、有效期和内容摘要。待刷新或未发布时保留历史快照、运行和独立验证，禁止以历史资格代替当前就绪，不发起构表、刷新、训练或评分。后台 build_overview 继续使用本轮 prepared 结果，保留原显式名单限制和旧人工方案资格检查。

按研究关系审查核对方案、成员与作物归属、冻结训练和独立验证分区、业务日截止、采集来源和数据集证据。沿用原组件、指标、单位、尺度、地块角色、表单、计划及清洗规则，无新增采用资格或迁移。页面只展示已核验的历史指标与当前就绪提示，训练提交仍校验准确代次、授权和重复运行。

先用 tests/test_shared_readiness_performance.py 覆盖有效发布、待刷新和停用，确保只读入口不调用 readiness。再验证历史、越权、跨版本、后台构建与浏览器并发时延，并核对 2.0 就绪变化以外的响应字段。

首轮调整后 57 条 SQL 中仍有 13 条逐成员查询。成长卡片、数据集、运行和当前概览均经 training_scope.validate_members。普通受权 GET 通过 StudyStore 在同一 RLS 事务取齐成员，ResearchStudies 按相同版本只装配一次冻结定义，逐成员执行原有上下文、绑定、品种和分区校验。仅在该请求内按主体和完整成员集合复用。采集委托、写事务及关闭复用开关时保持原逐个读取。用真实隔离库核对多成员读取次数、下一请求重新授权、关停对照和跨企业拒绝。

验收结果如下。

- 新增五种资产池状态测试在旧逻辑均触发实时构表，修改后全部通过。隔离 PostgreSQL 18.4 三成员运行回读由 3 条实施查询降至 1 条，每个新请求重新读取，禁用复用时内容一致，跨企业访问仍拒绝。自有 Python 文件头检查 6 个通过。
- 同一预览数据的成长查询 SQL 从 99 条降至 37 条。无版本、按版本和按实施三种方式在后台发布有效后返回内容均一致。过期期间仅就绪布尔值和提示变化。预览按单个已采用范围刷新概览，无新增模型运行。发布前应确认概览调度和 readiness 直读已启用。
- 相关 7 个 pytest 文件共 74 项通过、7 项失败。隔离库复跑相关 8 项，修改前后均为 2 通过、6 失败。失败涉及采集项解析、已发布资料读取、未调度方案权限和冻结后新增观测断言。时间相关断言在不同轮次有波动。未执行生产迁移或线上压测。
