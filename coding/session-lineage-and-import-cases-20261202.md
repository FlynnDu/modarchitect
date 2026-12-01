# F16–F20 多维业务验收案例索引

2026-12-02。对应[本次发布验收矩阵](session-release-acceptance-20261202.md)中的 F16–F20。以下按当前测试源码逐项记录准备步骤与关键断言，是**覆盖清单，不是本轮通过报告**。主代理仍在执行集中回归，最终是否通过以对应准确 nodeid 的本轮日志/JUnit 为准，不用历史通过数量代替当前结果。本代理本次只读测试并编写索引，没有启动数据库、浏览器或生产操作。

## 证据分层与真实关系

| 类型 | 实际验证范围 | 不代表什么 |
| --- | --- | --- |
| 隔离 API/PG | 真实请求解析、领域校验、事务、RLS、任务/回执/数据集/版本/运行/模型持久化。`live_design_api`、`maize`、`direct`、`runtime_clients` 复用已确认的隔离环境 | 业务授权 gateway、目录批准夹具及提供方 HTTP 存在明确替身，不等于企业生产授权或外部平台实测 |
| `ScientificRunner` | 调用仓库真实算法，经内部 dispatch/claim/complete 接口产生实际模型状态、结果和回执 | 容器传输、真实 DolphinScheduler、生产镜像和真实田间效果 |
| 纯领域/Excel 测试 | 准确合同、样本身份、日期、工作簿解析、输入边界与分组规则 | 替身 store 的多表单案例不能证明生产已登记所有表单 |
| jsdom | 实际页面 HTML/JS 入口及事件、异步响应、权限显示、下载对象、安全文字 | 浏览器布局、鼠标/键盘真实行为和真实后端写入 |
| 独立 headless / 线上 canary | 脚本分别准备真实隔离 HTTP 页面提交、正式 HTTPS→DS→Worker 链 | 在脚本未实际成功前不能计入业务通过；合成数据只证明工程关系 |

权威数据关系为：准确方案版本 → 研究实施/地块 → 准确采集项及表单修订 → 同次采集与独立采样单元/子样 → 任务与实际日期回执 → 内容寻址数据集 → 封存运行合同/组件制品 → 模型 → 独立预测。计划日只定位任务，`observed_on` 决定新协议日值归属；新版本、补录和 scope 调整均不能倒写旧证据。

## F16：多采样单元选择与异步状态

| 文件与测试函数/名称 | 数据与操作 | 关键断言 |
| --- | --- | --- |
| `tests/test_collection_sampling_options.py::test_sampling_options_keep_independent_samples_and_read_all_pages` | 纯领域 store 替身构造超过 500 个候选；同点另有独立子样/人员，另加异项、异表单版本、异地块、异日期/窗口 | 查询 offset 为 `[0,500]`，504 个准确采集组；同点保留三个不同 sample_ref；异安排被排除；有未完成成员的组仍 pending；不改变原提交 event_ids |
| 同文件 `test_group_form_api_returns_sampling_options` | 真实联合表单 API | 同次联合组只列一个候选；采集组、点位、pending 身份准确，不混入其他日期 |
| 同文件 `test_two_points_switch_real_groups_and_submit_without_cross_writes` | 正常实施入口下达两个真实不同点组；把第一点 event_ids 发给第二点，再分别合法提交 | 串点提交 422；两个 event_ids 集合互斥；第一点完成后第二点仍 pending/can_submit；选择器回读已完成状态，第二点能够独立验收 |
| `tests/test_collection_entry.mjs`：`服务端候选可列出同点不同子样人员，脏输入确认后切换真实事件并清空字段` | 实际对话框模块、jsdom 两份表单 | 未保存输入先确认；继续填写保留值，放弃后新点字段为空；POST 路径、event_ids、measurements 均只属于新点；请求仅有 observed_on，无时刻/补充字段 |
| 同文件：`快速切换忽略旧表单响应，关闭后的返回也不会复活旧内容` | 故意倒序完成两次读取 | 最后选中点保持不变，旧响应不覆盖字段；关闭后迟到响应不重新建对话框 |
| 同文件：`选点时授权失效清空旧表单，不能沿旧字段继续提交` | 下一点读取报授权到期 | 清空 form，显示并聚焦错误；不能带旧字段继续提交 |
| 同文件：`保存期间禁切点禁关闭，验收成功后的刷新失败不会伪装成提交失败` | POST 挂起后尝试切换、关闭、cancel，成功后刷新报错 | 保存中控件禁用、没有额外请求；验收成功与刷新失败分别显示；完成状态保留 |
| 同文件：`放弃切换确认未处理时提交原表单，旧确认按钮不能在保存中或保存后切走` | 有旧未保存确认时直接提交原组，再触发旧按钮 | 取消旧 pendingAction；提交仍指向原组；保存中及完成后均不能执行过期切换 |
| 同文件：`点位切换按实时表单权限与剩余成员展示：read/completed/not_issued/partial` | 四种实时状态 | 只读/完成态可查看其他点但无录入表单；未下达不可提交；部分已完成只提供剩余项 |

独立 headless 增强脚本位于私有验收目录：准确选第二点 event_id、填写窗口第 2 天、通过页面提交、API 回读日期/任务/点/样本/指标并确认第一点仍 pending，再重新打开完成组原回执。脚本已准备静态检查，当前执行结果由主代理回填；不能用原先仅打开页面的截图替代这个增强闭环。

## F17：实际日期、新写字段与历史证据

| 文件与测试函数 | 数据与操作 | 关键断言 |
| --- | --- | --- |
| `tests/test_collection_date_entry.py::test_date_record_preserves_actual_day_and_no_fake_time` | 新 DateTaskObservation | 输出保留真实日，无伪造 observed_at；日值按实际日而非计划日 |
| 同文件 `test_date_outside_completion_window_is_rejected`、`test_future_date_is_rejected_even_inside_window`、`test_one_occurrence_does_not_mix_dates_and_blank_duration_is_one_day` | 窗口外、未来、同次混日、空持续天数 | 窗口外/未来/混日拒绝；空持续天数仅计划当天 |
| 同文件 `test_actual_date_selects_its_frozen_growth_stage` | 计划日与实际日位于不同阶段 | 阶段校验采用实际采样日与准确冻结阶段，不沿用计划日推断 |
| 同文件 `test_date_contract_rejects_missing_coerced_or_truncated_time`、`test_date_contract_has_no_supplementary_record_or_timestamp`、`test_date_contract_requires_explicit_result_protocol` | 缺日期、时间戳/数字等强转、额外 observed_at/evidence_refs、旧原始字段协议 | 新日期协议不截断时刻凑日期，不接受补充字段，也不借旧原始测量协议规避新最终值合同 |
| `tests/test_manual_completion_window_api.py::test_all_day_application_actual_date_calendar_and_replay` | 真实 API/PG；持续 `None/1/3` × `json/date/excel` × 旧/每项 timing；跨月窗口，后续任务接续 | 保存回读无 frequency_mode；午夜全天计划；前窗口结束小于下一任务开始；窗口外提交 422；合法记录只在实际日构表，原计划日不泄漏晚到值；实际 DB JSON 有 observed_on 无 observed_at/evidence_refs；窗口所有展示共用完成状态；精确重试同回执，改记录 409 |
| 同文件 `test_historical_window_without_protocol_keeps_timestamp_receipt_and_hash` | 仅创建历史夹具时移除新 entry_protocol，恢复当前代码后提交/回读/重放 | 旧冻结规则仍无新标记；原 records 保留 observed_at、evidence_refs，无 observed_on；原 sha、任务计划与完整回执重复回读不变 |
| `tests/test_collection_date_entry.py::test_old_timestamp_serialization_and_digest_remain_exact`、`test_frozen_date_protocol_rejects_legacy_but_unmarked_window_keeps_digest` | 历史时刻 JSON 与当前明确日期协议分别处理 | 旧序列化与 identity SHA 不漂移；新冻结日期协议拒绝旧时刻入口，未标记旧协议保留兼容 |
| 同文件 `test_v3_workbook_has_date_only_and_backfill_date_is_blank`、`test_v3_export_defaults_today_only_within_its_own_window`、`test_excel_date_parser_rejects_missing_or_ambiguous_dates` | 默认 v3 单规则工作簿 | 只有 observed_on；历史窗口日期留空；仅北京今天在窗口内才默认；缺日期和歧义日期拒绝 |

业务镜像 SQL 位于 `docs/collection-integration/mysql-schema.sql`、`loop/mysql-schema.sql` 及 `upgrade-observed-on-20261201.sql`。这里仅有交付/生成一致性与 SQL 静态证据，没有本报告已执行的业务 MySQL 升级或运行用例。不能据此声称外部业务库迁移已完成。新写字段移除不等于删历史 JSON 或旧证据列。

## F18：准确表单选择、导入、并发与整批原子性

| 文件与测试函数/名称 | 数据与操作 | 关键断言 |
| --- | --- | --- |
| `tests/test_collection_import_items.py::test_item_selection_isolates_conflicting_forms_and_unissued_tasks` | 纯领域：不同采集项同字段名、不同单位；另一项未下达 | 目录分别计 pending/ready；不选或不完整四元组拒绝；选本项仅导出本项列与准确单位，不被外项冲突阻断 |
| 同文件 `test_item_template_keeps_all_ready_rule_members_and_skips_unissued_groups` | 同项两规则、另日未下达、未来任务 | 同项规则联合一行且 manifest 含两准确 event_ids；未下达/未来不伪造可填任务；日期留空 |
| 同文件 `test_exact_form_revision_separates_choices_and_today_is_only_a_window_default` | 同项不同 form_version | 下拉候选按准确修订分开；下载只含选定版本；只有今天在窗口内才默认日期 |
| `tests/test_collection_entry.mjs`：`按准确四元组下载动态模板，上传不受下载选择约束并展示文件识别项` | 实际下载/上传页面模块，HTTP 替身 | 下载发送 item_code/item_version/form_code/form_version；上传按文件元数据识别，不能被先前下拉选择错误限制；显示返回 items |
| `tests/test_collection_groups.py::test_reference_stage_group_atomic_submission_and_replay`、`test_invalid_group_never_partially_accepts` | 真实联合 JSON 入口；缺指标、错成员等负例 | 同次适用成员整体完成；精确重放；任一非法成员或字段不会产生部分成功 |
| 同文件 `test_group_excel_auto_dates_columns_and_whole_batch_rollback` | 真实下载 v3，三次联合采集，第二行非法后修复 | 固定列/准确表单/日期窗口齐全；非法第二行 422，全部仍 pending；preview 零回执且不写库；确认产生完整回执；重传相同；完成后 items 清空 |
| 同文件 `test_group_excel_rejects_tampered_or_incomplete_rows` | `date/identity/sample/form_version/window/missing/negative/formula/foreign_member/repeat_group/date_missing/metadata` | 每种 422 且所有组仍 pending；隐藏 manifest 与展示表头都不是可信授权来源 |
| 同文件 `test_partial_legacy_group_only_completes_remaining_members` | 旧接口先提交一个成员，再联合补剩余 | 第二次仅产生剩余回执；旧成员原 submission_id 不被覆盖 |
| 同文件 `test_previous_group_excel_contracts_keep_exact_replay` | v1 原始字段与 v2 最终指标；历史时刻及证据 | 保留旧表头、observed_at/evidence_refs 与原协议；均可上传并精确重放，不转成 v3 重算摘要 |
| `tests/test_collection_date_entry.py::test_old_workbooks_keep_headers_and_observation_payload`、`test_v3_cannot_relabel_itself_as_an_old_workbook` | 单规则旧版本兼容/新文件伪装旧版 | 旧载荷形态保留；v3 篡改版本标记不能绕过日期合同 |
| `tests/test_collection_spreadsheets.py::test_preview_commit_and_replay_are_atomic`、`test_concurrent_confirmation_reuses_exact_receipts` | 三任务单规则 Excel；两线程同时确认同文件 | preview 不写；首次完整回执，重复与并发返回同一套回执 |
| 同文件 `test_bad_excel_rejects_whole_batch`、`test_blank_measurements_skip_and_conflicting_receipt_rolls_back` | 缺项/错类型/负值/错日/未来/错点作物品种人员/未知任务/表头合同/公式/重复；空白行与旧回执冲突 | 质量/身份错误整批拒绝；空白任务仍待补；已有首行冲突不使后两任务部分成功 |
| 同文件 `test_scope_and_no_matching_tasks_are_rejected`、`test_untrusted_excel_is_bounded`；联合文件 `test_group_api_preserves_authorization` | 伪造规则/范围、缺自定义请求头、无会话；宏/外链/实体/超大文件及 XML 复杂度 | 403/401/404/422 按边界拒绝；不扩大到别的研究数据；工作簿格式输入有边界 |

多表单同码异合同主要是明确构造的冻结事件/服务测试；真正上传落库的联合/单规则链另有 API/PG 测试。二者分别证明分组规则和事务，不能合称“每个生产采集表单都已真数据联验”。

## F19：方案、数据集、模型与联合训练身份

| 文件与测试函数 | 数据与操作 | 关键断言 |
| --- | --- | --- |
| `tests/test_version_lineage_integrity.py::test_unpublished_edits_and_new_publication_preserve_old_field_snapshots` | V1 实施到两地块，开草稿改名称和因素，再发布 V2 | 草稿尚未发布时两个实施仍准确 V1；V2 ID/SHA 改变；旧版正文/SHA 不变；原版仍能显式再次实施 |
| 同文件 `test_runtime_role_cannot_update_or_delete_frozen_version_or_study`、`test_frozen_trigger_rejects_admin_update_or_delete_in_isolated_database` | version/study × update/delete；分别普通运行角色与隔离库管理员 | RLS/权限与冻结触发器分别拒绝修改/删除；管理员测试不等于生产执行过破坏性 SQL |
| `tests/test_versioned_studies.py::test_two_applied_versions_train_and_reopen_independent_models` | 两准确版本分别封存、训练、保存与预测 | 旧/新实例和模型独立；旧模型继续按原因素预测；跨版本数据/模型误用拒绝 |
| `tests/test_model_dataset_lineage.py::test_later_observations_create_new_model_without_rewriting_original_lineage` | 明确合成：40 行→补到 60 行，两次训练同名模型，再发布 V2 | dataset/run/model ID 与数据/input SHA 分别改变；名称不是身份；重存旧 run 不改旧模型；旧 dataset/run/model/plan 全文回读不变；异实例/版本/工作区读取或使用 404/422 |
| `tests/test_collection_safety_api.py::test_concurrent_freezing_and_late_receipts_preserve_dataset_identity` | 真实任务回执先 4 日、三线程同内容封存，再补到 8 日 | 并发同一 dataset ID；原 snapshot 四行/四回执，新八行/八回执；旧 ID/SHA/内容保持；越研究/企业/同企业他人读拒绝；他研究训练引用旧数据 409 |
| 同文件 `test_irrelevant_source_is_authorized_before_dataset_selection`、`test_stored_dataset_corruption_blocks_read_and_training` | 无关来源仍跨研究；隔离测试篡改存储内容 | 来源筛选前先核归属；即使不进入模型也不能越权；摘要损坏阻止回读和训练 |
| `tests/test_training_scope.py::test_explicit_scope_joins_authorized_studies_and_runs_new_contract` | 显式同版两实施+准确线性 @3；同 scope 通过多个训练入口；修改 scope | 未授权 viewer 不能越成员；重放同 scope、训练/initial/manual 多入口同 run；合并数据保留两地块；实际运行方法取 scope.definition；scope 改变产生新数据/run，旧 snapshot 保留原 scope；预测不覆盖训练 dashboard |
| 同文件 `test_collection_session_joint_scope_requires_verified_workspace`、`test_scope_merge_rejects_conflicts_before_training`、`test_scope_members_require_exact_research_and_workspace` | 无/错workspace；重复对象/来源、错单位、synthetic；错版本/design/workspace/遗漏anchor | 拒绝越权、歧义合并和伪造输入；单研究会话不是企业全范围授权 |

## F20：两项缺陷、Worker 精确绑定和只读历史入口

| 文件与测试函数/名称 | 数据与操作 | 关键断言 |
| --- | --- | --- |
| `tests/test_training_lineage_gaps.py::test_initial_training_exposes_the_sealed_dataset_digest` | 正常任务→回执→就绪→初始训练→真实算法→模型→dashboard | run.dataset_snapshot_id、application.dataset_id 与精确数据集一致；数据集含 collection_submission_ids；training.dataset_sha256 必须等于该 dataset.sha256。当前测试无 xfail 豁免 |
| `tests/test_daily_training.py::test_daily_training_waits_then_freezes_one_concurrent_run` | 旧/新策略；首日缺资料、补录、并发 tick/initial-training | 缺资料不运行；并发只一个 train run；已保存周期与 dashboard 的 dataset_sha256 都等于封存 SHA；新策略保留配对证据与 training_input_sha256；跨企业读取拒绝 |
| 同文件 `test_legacy_candidate_digest_skips_unchanged_candidate_with_real_daily_cycle` | 先真实周期/模型，再构造旧 candidate 摘要；仅就绪边界返回完全相同 candidate | 次日 no_new_data；旧 cycle JSON、dataset/run/model 身份不改；无第二次 run/dataset；同日重放不增周期。只证明**准确候选恒等的旧摘要兼容** |
| `tests/test_training_lineage_gaps.py::test_worker_completion_rejects_pipeline_from_different_plan` | 真实 dispatch/claim 合法租约，实际算法结果仅替换训练因素 | complete 返回 409/422，不能登记为成功；若错误接受会抛明确缺陷异常，不能藏成预期失败；异工作区不能读 run |
| 同文件 `test_model_registration_rejects_legacy_success_with_wrong_pipeline`（新增待集中执行） | 正常创建/领取/真实计算，只在历史 complete 的测试边界临时禁用新 lineage 检查，以准确模拟旧版 succeeded 坏 pipeline；立即恢复当前规则 | 公开 save_model 拒绝 pipeline.plan，受权 PG 中该 run 的 model 数量为零；另一工作区404；旧运行/结果 SHA 不变，准确旧终态 complete 重放仍兼容；不改数据库权限或触发器 |
| `tests/test_worker_result_lineage.py::test_frozen_identity_and_state_relationships_cannot_be_replaced`、`test_independent_receipt_identity_tampering_is_rejected` | 独立篡改 operation/data_kind/sources/template/order/profile/state/port/cutoff/input列/last_input/receipt/outputs；receipt 的 inputs/outputs/image/component/node | 每个入口分别抛 Worker result lineage 错误，不能只比模型名称 |
| 同文件 `test_accurate_training_result_remains_unchanged`、`test_legacy_queued_input_remains_bound_without_inventing_sources` | 正确结果、旧缺可选字段的 queued 输入 | 校验不改原 payload/result；旧格式可执行但不得附加虚假训练来源 |
| 同文件 `test_prediction_reuses_exact_pipeline_and_current_prediction_sources`、`test_training_diagnostic_receipt_is_bound_to_its_training_node` | 独立无标签预测，训练来源/预测来源不同；诊断模型输入 SHA 篡改 | 预测调用无 training，原 states/profiles/cutoffs/训练来源不能被替换；预测来源不能冒充训练来源；诊断准确绑定训练节点和模型 |
| 同文件 `test_actual_multi_node_and_analysis_results`、`test_all_independent_model_states_are_required`、`test_native_simulation_preserves_artifact_edges_and_reference_outputs`、`test_non_training_operation_can_keep_declared_stateless_preparation`、`test_malformed_worker_result_is_a_validation_error` | 多节点、纯分析、多状态、原生模拟、simulate/calibrate及坏响应形状 | 校验尊重准确 operation，分析不强造模型；拓扑边/状态/成果完整；非法形状是可处理的验证错误 |
| 同文件 `test_raw_file_digest_is_not_replaced_by_canonical_json_digest` | 合法输出文件改用带空白 JSON | 原字节 SHA 与 canonical JSON SHA 不同仍可合法通过；不伪称能够从解析结果重建原输出字节 |
| `tests/test_research_runtime.py::test_saved_study_trains_reopens_and_predicts_without_refitting`、`test_pre_upgrade_queued_input_keeps_legacy_model_prediction` | 正常成功回传精确重放、改内容冲突；旧 queued 输入训练保存预测 | 重放 result SHA 不变，改结果409；独立预测复用状态；旧协议模型仍能使用 |
| `tests/test_research_lineage_views.py::test_single_study_lineage_routes_only_extend_read_access` | 检查实际 OpenAPI | viewer 新入口仅 GET；没有新增 runs/models/predictions 写入口 |
| 同文件 `test_frozen_plan_survives_new_draft_and_publication_and_filters_origin` | 实施固定 V1，改草稿/发布 V2；源采用上下文含内部字段 | `/plan` 完整前后相等；准确合同 SHA；source_origin 白名单，无内部工作区/幂等键；其他工作区404 |
| 同文件 `test_run_plan_reads_sealed_input_and_rejects_other_study` | 真实运行后按 run ID 读取准确合同 | plan SHA、input SHA、dataset/version ID准确；同主体另一研究和另一工作区均404 |
| 同文件 `test_original_submission_is_scoped_and_read_only_for_viewer` | 真实任务回执；签发正常只读票据 | records SHA、任务/对象/计划日准确；不泄露 owner/request_key；企业/跨研究拒绝；viewer原样只读，POST405，越研究会话拒绝 |
| 同文件 `test_source_evidence_keeps_exact_snapshot_and_rejects_cross_study` | 真实采集协议执行提供方 HTTP 替身并封存 | snapshot与SHA准确，响应仅三字段；别研究/企业拒绝；合法viewer与业务读取一致 |
| `tests/test_research_lineage_views.mjs`：`历史方案仅展开后读取冻结版本，恶意文字安全且下载保留准确对象`、`运行详情读取本次实际方案，再按需查询数据集与同研究原始证据` | 实际模块/jsdom | 懒加载只请求准确资源；恶意文本不生成 script；下载 JSON 原样；联合 scope 其他成员证据不套用本研究URL |
| 同文件：`权限或读取失败显示错误并可重试，不回退最新草稿或其他研究`、`真实calendar/training页面入口沿单研究会话接通历史方案与证据`、`新验收成功后即可查看准确回执，三张实际页面缓存与前端总入口一致` | 真实 HTML/JS 入口，HTTP 替身，失败重试/完成采集 | 不回退 latest；页面连接准确历史 run、dataset、source、submission；完成后可展开新原回执，资源入口缓存一致 |

## 必须保留的限制与待补结果

1. 当前这份索引不宣布集中 PG 总回归通过；失败、跳过和最终重跑结果必须按 nodeid 回填，不能只引用测试总数。
2. 新日期/多表单/追溯模块的 PostgreSQL 集成与外部业务 MySQL 镜像是两条链；后者尚不能由这里的 PG 测试代替。
3. 旧每日候选摘要包含旧 cutoff 时，跨日即使观测值不增也可能不同；不能把 fallback 用例写成“全部历史策略无新观测均不重训”。cutoff 可能改变训练/留出成员，不应为去重擅自忽略。
4. Worker complete 已有公开 API 负例；首次 save_model 原先只有共享 validator 覆盖及静态审查。本次已为该入口单独补旧 succeeded 坏 pipeline 的隔离负例，等待主代理集中执行；在其通过前仍不能宣布两个入口均已独立实测通过。
5. 原输出文件字节 SHA、科学数值正确性、真实容器、DS、真实农业效果是不同证明层。这里的 lineage 验证不能独立证明无法重算的原字节或全量数值；准确部署容器与上线 canary 结果分别引用[容器验收](ordinary-method-container-verification-20261202.md)和[独立合成线上验收](online-synthetic-ds-canary-20261202.md)。
6. 浏览器增强脚本涉及真实键盘焦点、窄屏完整图解卡片、第二点第 2 天提交和完成态回执。须等本轮实际执行/截图审阅，不能把 jsdom 或旧“打开页面”截图计为这组验证。

相关审查：[发布前追溯复核](pre-release-lineage-review-20261202.md)、[历史入口设计](research-lineage-views-20261202.md)、[日期与多表单设计](collection-entry-and-item-import-20261201.md)。均保留原证据边界，不在公开报告中加入内部主机、真实业务资源 ID 或秘密。
