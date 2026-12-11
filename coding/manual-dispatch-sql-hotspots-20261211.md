# 手工派发随存量增长的SQL热点优化

日期：2026-12-11。基线：82b60ec加本地已验收的快速回执/0044改造，未提交。仅本地开发、隔离真库验证，不推送、不部署。

## 问题与边界

上一轮在累计约3.7万研究task、3.9万成员、3.4万job的本地v3库中，415项后台下发中位14.4316秒、P95 15.0406秒，客户端SQL固定676条。目标为同规模个位数秒，同时保持强制RLS、运行角色、锁顺序、回执幂等、租期恢复、阶段门禁、破坏性样本及已有观测采用语义。

采用AGENTS、wiki开发标准、研究关系审查及工程规范。研究版本→指标/表单→日历→task/job→原观测与adoption→数据集的科学合同沿用上一轮设计，本轮不改变测量、采样尺度、窗口、训练门槛和数据分区。若需修改SQL/索引/策略执行形状，先给出计划及等价性证据；不得关闭RLS、扩大角色权限或改历史事实来提速。

## 诊断流程

复用 `test_manual_dispatch.py` 的真实415项番茄7/3天场景，使用原低权PG和HTTP路径，按每条语句执行耗时、COMMIT、Python CPU分别计时。原始凭据只从仓库外配置读入，不保存SQL参数、认证头或连接串。

依次证伪：RLS嵌套子查询的历史扫描；逐行触发器重复查询；无关历史任务读取；提交/网络等待。先建立可重复的慢路径，再用有授权上下文的执行计划定位。初次全路径后缩到20项一批；只对测量证实的热点做最小修改。

## 验收计划

1. 同一存量库415项至少五轮，报告确认和下发的中位/P95、客户端SQL与主要语句/触发器耗时；不清空历史数据换取数字。
2. 对热点执行计划保留真实角色/RLS，验证历史行数增长不再引发同样的全量扫描；用与耗时无关的计划/读取行数证据防回退。
3. 回归跨企业/私有subject/采集人、非法关联/归属、破坏性样本、阶段等待与唤醒、已有事实延迟采用、重复请求/并发领取/迟到ACK/中断恢复。
4. 若有迁移，验证空库与既有head升级、Alembic check及低权运行角色；既有事实数量、摘要与权限保持。
5. 运行相关真库回归、Ruff、自有Python文件头；将实际命令与结果写回本记录及上一轮主设计。所有未验证项明确列明。

## 已定位根因与采用决定

首次探针发现另一组验收同时使用旧测试库，108批混入额外任务与48秒设计锁等待；该111秒数据保留但不作为415项基线。通过pg_dump只读一致性快照复制全部存量到本轮独立库 `modarchitect_batch_shared_test_dispatch_hotspot_45c1a2b7`，原库/其他验收不动。

独立415项基线18.2119秒，SQL执行16.8092秒；22次job_tasks批量INSERT合计12.8969秒，COMMIT 177次合计仅0.2311秒。单批20项EXPLAIN ANALYZE中，shared_task_assignment触发器532.863毫秒/20次，整个INSERT583.98毫秒。成员主键SELECT实际扫描36,550条job、耗时30.989毫秒；新真库执行计划回归已红（期望只查所关联的1个job）。

原因是成员RLS的 `job_id IN (SELECT job_id FROM jobs)` 在主键查询里仍构建全部可见作业集合，且被逐行关系触发器重复执行。不是通过加大每批数量或跳过校验解决。

新增0045前向迁移，等价改写四个策略的关联查找：成员SELECT、task_links SELECT、task_links INSERT及adoptions INSERT。`IN (SELECT parent_pk)` 改成 `EXISTS (SELECT 1 FROM parent WHERE parent_pk=当前行外键)`，所有PK/外键均非空；可见父行存在的充要条件相同。task_links原研究归属条件保持，adoption原研究读取策略保持，jobs的企业/private subject/采集员策略原文不改。同步改写依赖成员可见性的策略，防止读全部成员集合时退化为逐成员扫描。

不增加GRANT，不将触发器改成SECURITY DEFINER，不关闭RLS/触发器，不改冻结事实、索引或科学合同。0044已在隔离库应用，故不回写旧迁移；0045支持恢复原策略执行形状的downgrade，不触碰业务数据。迁移前后对真实低权角色的可见行集合及越权插入拒绝做对照，再看415项收益。

首次四策略改写后同一路径415项6.3016秒，成员主键计划不再扫描历史作业。第二热点确认为既有观测复用授权查询：即使本批无复用记录，两个不相关IN子计划各扫描约37,428条历史job，共74,856条（红测试，57.312毫秒）。因此0045再等价改写reuse_grants的来源与目标两端授权为主键EXISTS；两端仍各自经过原强制RLS，不增SELECT资格。captures原策略实际子计划未执行，不扩散改造范围。

## 最终性能实测

WSL Ubuntu独立Docker Engine，本地PG端口15457；本轮v3库完整复制原验收存量，v2另复制到 `modarchitect_batch_shared_test_dispatch_hotspot_d4a4a1be`。配置只在仓库外的 `modarchitect-manual-dispatch-20261211` 目录。两份旧来源库、预览库和线上均未修改。初始并行污染的111秒探针不计入性能基线。

同一路径、同一独立存量库，完整从持久队列领取到两地块249/166项全部issued，之后只读确认dispatch均为completed；每个用例新建研究，不复用已下发任务取巧。五轮前的历史job数由39,421增至41,081，历史task数由41,155增至42,815；通过本批之前的created_at边界只读计数，未清空任何存量。

| 轮次 | 实施确认HTTP响应/秒 | 415项后台全部下发/秒 | 客户端SQL |
| --- | ---: | ---: | ---: |
| 1 | 2.4805 | 4.1983 | 683 |
| 2 | 2.7861 | 4.3848 | 683 |
| 3 | 2.8303 | 4.0330 | 683 |
| 4 | 2.6535 | 4.0050 | 683 |
| 5 | 2.7134 | 4.1839 | 683 |
| 中位 | 2.7134 | 4.1839 | 683 |
| P95（5点nearest-rank，即最大值） | 2.8303 | 4.3848 | 683 |

同一诊断路径修改前18.2119秒/683 SQL，修改后中位4.1839秒，约4.35倍提速、耗时减少77.0%。上一轮14.4316秒为不同存量时点与先直接物化20项的676 SQL路径，单独保留，不冒充本轮完全相同基线。SQL条数保持不变，收益来自每次SQL内部不再反复扫描历史集合。

| 热点 | 修改前 | 修改后 | 证据 |
| --- | ---: | ---: | --- |
| 22批task_links INSERT合计SQL耗时 | 12.8969秒 | 五轮中位0.6615秒 | 真实before/after_cursor_execute，不包含参数 |
| 22次既有事实/复用探针合计 | 1.1938秒 | 五轮中位0.0285秒 | 同一真实下发路径 |
| 单成员PK查询实际读取job行数 | 36,550 | 1 | EXPLAIN ANALYZE，强制RLS、同一低权角色 |
| 单成员PK查询 | 30.989毫秒 | 0.052毫秒 | 根计划共享命中2790→7 |
| 本批无复用事实的20项探针 | 读取74,856条job/57.312毫秒 | 读取0条job/0.100毫秒 | 两端仍必须获准；当前批无匹配复用记录 |

没有放宽415项统计为采集完成：本次completed只表示任务已下发，观测、采用、构表与训练资格仍各自按原协议计算。所有数值为本地部署等价流程的模拟业务验收数据，不是生产响应保证或农业效果结论。

## 授权等价与防回退

`test_manual_dispatch_rls_migration.py` 在同一隔离库、同一批事实下真正执行0045→0044→0045，对照9种身份（企业A/B研究员、全企业业务后端、C1/C2/未知采集员、跨企业、未知来源、两个私有subject）的7类关系表集合和非法关联写入的SQLSTATE。覆盖同人跨研究共享、异人隔离、A看不到B研究/adoption、来源与目标复用事实可见、私有subject仅见自身。

迁移前后历史job/member/task_link/capture/observation/adoption/reuse事实数量及逐行摘要一致；表/列授权、FORCE RLS标志、策略角色/命令/宽严类型、jobs/研究根授权以及全部触发器与函数原文一致。合法共享录入与显式采用复用事实经真实HTTP产生，不靠虚构PK或管理员插入绕过科学验证。仅迁移使用管理员，行为与可见集合始终用应用低权限角色。

`test_manual_dispatch_rls_performance.py` 不以机器墙钟作为公共回归硬阈值：成员主键计划实际检查job≤1；本批20项空复用探针job检查≤40。计数包括Actual Rows、Rows Removed by Filter与Rows Removed by Index Recheck并乘Actual Loops，防止“全表扫描后只输出一行”的退化也通过。上表保留初次红/绿探针的Actual Rows原始值，旧形状另有被过滤行，故真实检查量至少为表中数值。两个用例在旧执行形状下已红，改写后通过；它们防止恢复历史集合扫描。五轮本地性能探针另断言<9秒，并核对249/166条任务全部下发。

## 真实命令及证据路径

Python固定为 `E:/python/modarchitect/.venv/Scripts/python.exe`，工作树为本文所在仓库；下列`$py`代表该解释器。测试进程显式设置：

```powershell
$env:MODARCHITECT_DECOUPLING_TEST_CONFIG='C:/Users/dufei/.codex/test-environments/modarchitect-manual-dispatch-20261211'
$py='E:/python/modarchitect/.venv/Scripts/python.exe'

# 已先红后绿；诊断脚本只在本地.scratch留证，不进入公开源码。
& $py .scratch/batch-shared/run_tests.py tests/test_manual_dispatch_rls_performance.py -k existing_fact -q -s --tb=short
& $py .scratch/batch-shared/run_tests.py .scratch/manual-dispatch-20261211/test_hotspot.py -k profile_hotspot -q -s --tb=short

# v3：相关完整回归，含全部5个既有性能参数用例、共享采用和新RLS迁移对照。
& $py .scratch/batch-shared/run_tests.py tests/test_batch_implementation.py tests/test_shared_collection_jobs.py tests/test_shared_remediation_api.py tests/test_cross_frequency_alignment.py tests/test_independent_test_pipeline.py tests/test_manual_dispatch.py tests/test_manual_dispatch_migration.py tests/test_batch_shared_migration.py tests/test_shared_collection_database.py tests/test_shared_collection_datasets.py tests/test_shared_collection_concurrency.py tests/test_dataset_snapshot_prebuild.py tests/test_shared_readiness_performance.py tests/test_collection_decoupling.py tests/test_shared_existing_observation.py tests/test_manual_dispatch_rls_performance.py tests/test_manual_dispatch_rls_migration.py -q --tb=short --maxfail=1

# 首批87通过后，旧迁移测试在0044执行check被新head检查拒绝；保留恢复断言并补升0045后，重跑该文件及未执行部分。
& $py .scratch/batch-shared/run_tests.py tests/test_manual_dispatch_migration.py tests/test_batch_shared_migration.py tests/test_shared_collection_database.py tests/test_shared_collection_datasets.py tests/test_shared_collection_concurrency.py tests/test_dataset_snapshot_prebuild.py tests/test_shared_readiness_performance.py tests/test_collection_decoupling.py tests/test_shared_existing_observation.py tests/test_manual_dispatch_rls_performance.py tests/test_manual_dispatch_rls_migration.py -q --tb=short --maxfail=1

# v2：本轮独立v2克隆库，保留原数据。
& $py .scratch/batch-shared/run_tests.py --database-v2 tests/test_design_api.py tests/test_collection_tasks_api.py tests/test_training_scope.py tests/test_daily_training.py tests/test_initial_collection_dispatch.py tests/test_study_collection_loop.py -q --tb=short --maxfail=1

$env:MODARCHITECT_TEST_PYTHON=$py
$env:OMP_NUM_THREADS='1'
$env:OPENBLAS_NUM_THREADS='1'
$suites=@(rg --files tests | Where-Object {$_ -match 'test_.*\.mjs$'})
node --test @suites
& $py -m ruff check modarchitect tests .scratch/manual-dispatch-20261211/test_hotspot.py .scratch/manual-dispatch-20261211/prepare_hotspot.py
git diff --check
```

文件头实际读取 `git diff --name-only -- '*.py'` 与 `git ls-files --others --exclude-standard modarchitect tests` 中的所有自有Python，另加本轮2个私有Python工具，传入技能 `scripts/check_python_headers.py`，共34文件、0失败、0扫描错误。文件清单保存在私有`header-files.json`。

本地原始证据统一在 `.scratch/manual-dispatch-20261211/`：`isolated-baseline.json`、`link-plan.json`、`member-plan.json`、`capture-plan.json`为改前诊断，`plan-red.log`/`reuse-plan-red.log`为红用例；`rls-equivalence.log`为授权对照；`hotspot-0.json`至`hotspot-4.json`、`performance-summary.json`、`historical-scale.json`和`five-rounds.log`为最终五轮；`regression-v3.log`保留首次中止结果，`regression-v3-remaining.log`为修正迁移测试后的余下组；`regression-v2.log`、`node.log`、`ruff.log`、`headers.log`为其他最终回归。凭据、dump及临时证据不纳入公开提交。

## 本轮文件范围

生产代码只新增 `modarchitect/persistence/migrations/versions/0045_shared_relationship_lookup.py`。新增两份真库测试 `tests/test_manual_dispatch_rls_performance.py` 与 `tests/test_manual_dispatch_rls_migration.py`，更新 `tests/test_batch_shared_migration.py` 的head预期0045；`tests/test_manual_dispatch_migration.py`继续独立断言0043→0044恢复信号，再升到0045执行check与运行角色验证。本记录及前一轮实施设计同步记录结果。原有0044、应用/派发代码与API字段不因本轮提速改变；版本仍0.5.31，未提交、推送、打tag或部署。

## 最终验收结果

| 验收 | 实际结果 | 本地证据 |
| --- | --- | --- |
| 415项完整派发5轮 | 5通过；4.0050–4.3848秒，每轮249/166已下发 | `five-rounds.log`、5份`hotspot-*.json` |
| v3相关全量逐例核对 | 139/139最新结果通过、0缺项、0失败、0跳过 | 首批87通过；修正旧迁移head假设后余下52通过（789.93秒）；`coverage-latest.json` |
| v2旧协议/直接任务/训练范围/每日训练/日历 | 79通过、0失败、0跳过，190.41秒 | `regression-v2.log` |
| 强化执行计划断言后再次运行 | 2通过、8.38秒，成员检查1行/7共享命中/0.056毫秒，空复用探针检查0行/0.114毫秒 | `rls-final-plans.log` |
| 空库0001→0045 | 通过；check零差异、低权运行角色通过 | `fresh-0045.log`及v3空库用例 |
| 0043→0044恢复→0045 | 待下发信号恢复、原自动截止与历史事实数量保留、check及运行角色通过 | v3余下组迁移用例 |
| RLS授权等价/不可变事实/科学合同 | 9身份×7关系表、非法关联拒绝及事实摘要/触发器/授权全部一致 | `rls-equivalence.log`及v3最后用例 |
| 18个Node前端文件 | 334通过、0失败、0跳过 | `node.log` |
| Ruff、git diff --check | 通过 | `ruff.log`及真实命令 |
| 自有Python文件头 | 34文件、0失败、0扫描错误 | `headers.log`、`header-files.json` |

两批v3和v2合计218个不同公开用例；最后2个强化计划用例是重复复核，不重复加数。通过各JUnit XML按完整nodeid取最新结果，与重新collect的139个v3用例逐项比对，缺项[]、非通过{}。首次中止的迁移测试失败完整保留；修正的是测试仍在0044执行head检查的旧假设，未删恢复断言或放宽产品门禁。所有最终结果与源代码相符，既有TestClient弃用提示单独保留，未为消提示改依赖。

最后只读回查隔离v3库head=0045，再执行Alembic check零差异与DesignStore.verify_runtime_role通过（含共享及手工派发低权验证），见 `final-state.json`。主库、预览库及生产无本轮写入。当前仅本地开发与验证，不推送、不部署。

## 发布采用

2026-12-11用户随后授权纳入v0.5.32正式发布，采用本记录已验收的0045及前一轮0044，不变更本地测试结论和科学门禁。公开提交及制品按仓库发布规范核对；生产运行和备份、迁移、切换对账证据另存私有发布记录。前述“只本地”指该阶段授权边界，本节记录后续授权变化。
