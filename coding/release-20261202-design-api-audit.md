# 2026-12-02 发布子审计：设计 API、授权与流程展示

核查时间：2026-12-02 00:33（Asia/Shanghai）。核查起点 HEAD：`6c0c9709bf8a64c3896c3b3b228b679e58d1a9e9`；工作区含本会话多项未提交改动，结论以本次读取的工作区文件为准，不代表该提交或生物所已包含这些功能。后续修复应补复验结果，不把本审计快照当作最终发布状态。

用户已授权本会话全部功能的测试、修复和生物所更新。本子任务起初只读审计；第8节后经主代理授权实施 F06/F07，结果在第9节。未启动共享数据库、操作生产或控制浏览器/鼠标。本报告不替代主报告的准确公开提交、制品与线上验证。

## 1. 审查口径与关系网

依据 `wiki/index.md`、`wiki/development/crop-model-development-standard.md`、`docs/research-relationship-review.md`、`docs/development-workflow.md`、`docs/release-verification.md`。区分目录可设计、取数可用、实际资料就绪、准确制品可执行、工程测试和农业效果。流程展示及方法原理不能增加真实执行节点，也不能修改冻结研究或授予运行资格。

| 链路 | 权威入口与关系 | 本轮核查边界 |
| --- | --- | --- |
| 授权→企业/主体→研究 | `business_workspace.py`、`runtime/workspace.py`、`collection_workspace.py` → RLS/原业务主体 | API Key 兑换、失效、企业切换、个人空间隔离及单研究票续签 |
| 模板/自定义→检查→保存→回读 | `routes.py`、`DesignSave` → `ResearchDesigns.save_reference` → 草稿/回执 | 保存重验、准确字段、422定位、幂等、同主体读回 |
| 方案→组件端口→输入/来源→流程 | `inspection.py` + 准确组件合同 → `flow-overview.js` → `research-flow.js` | 恢复划分/检验、接入卡、标题来源、历史/异步降级 |
| 准确方法→原理说明→两处UI | `method_presentations.py` → research-methods / inspection → 共享SVG模块 | 科学说明与实际计算分离，准确摘要绑定、未来合同、安全降级 |
| 输入→采集项→计划/任务→回执→数据集→训练 | 本轮沿用原权威实现与采集专项 | 新间隔/全天规则会影响 design-saves 输入，必须更新业务示例；原理图与流程卡不得回写此链 |

复用现有方案、版本、来源、组件和测试是首选。没有理由删除旧研究重新创建；新写入合同与历史读取兼容分别验收。

## 2. API Key、企业工作区与过期/404

### 已实现事实

- 侧栏公共 shell 经 `portal.js → business-authorization.js` 显示业务授权入口。`POST /api/v1/workspace/business-session` 用 `X-Modarchitect-Api-Key`、`X-Workspace-Request: 1` 与 `provider_name/company_id` 换取 HttpOnly 业务会话；GET 查询，DELETE 退出。
- 企业会话有效期一小时，绑定当前服务 Key 摘要和会话 ID。签名伪造、过期、Key 轮换后返回 401，不静默退回个人主体；显式退出才恢复原个人空间。企业编号允许十进制字符串，避免浏览器大整数精度损失。
- 单研究 ticket 有效期 120 秒，兑换后的页面会话一小时。新业务页面票绑定业务会话，切换企业/退出后不能沿用。Key 不进入 URL、localStorage/sessionStorage 或后续普通请求。
- `collection-page.js`：无有效单研究会话时尝试当前工作区 `/research-applications/studies/{study_id}/open?view=...` 续签。原研究不属于当前工作区时 404；这不是证据已删除。原归属主体能重新开票后仍可读数据。
- 业务 Key 不能恢复另一个个人 Cookie 空间创建的研究；API key 模式的企业主体是 `business_api`，不能把历史委托用户、个人用户与之混为一个主体。

### 最有力既有测试

| 文件与准确测试名 | 能证明的行为 |
| --- | --- |
| `tests/test_business_workspace.py::test_business_identity_is_shared_between_browsers_and_logout_restores_personal` | 两浏览器同企业同主体，退出恢复原个人空间 |
| 同文件 `test_invalid_login_does_not_replace_existing_identity` | 错Key/非法范围/缺同源头不替换已有身份 |
| 同文件 `test_company_identifiers_keep_full_integer_precision`、`test_browser_cache_identity_includes_company_scope` | 大整数、企业缓存分隔 |
| 同文件 `test_proxy_prefix_and_delegation_mode_do_not_expand_cookie_scope` | 代理路径、委托模式不扩大范围 |
| 同文件 `test_invalid_business_session_cannot_fall_back_to_personal` | 伪造、过期、轮换拒绝 |
| 同文件 `test_page_session_is_invalid_after_scope_switch_and_logout` | 单研究票在切换、退出后失效 |
| 同文件 `test_business_api_saved_plan_is_visible_in_ui_only_in_same_company` | 真实PG：API保存→企业UI列表/方案→无个人来源标记的实例→训练票→换企业拒绝 |
| `tests/test_workspace_access.py::test_default_workspace_keeps_browsers_separate`、`test_session_replaces_invalid_cookie_without_reusing_its_workspace` | 默认个人空间隔离、坏个人Cookie更换不会取得原身份 |
| `tests/test_study_collection_loop.py::test_collection_page_sessions_are_scoped_and_read_only_by_default` | 单实例默认只读、跨实例拒绝 |
| `tests/test_business_authorization.mjs` 四项 | 入口、单次Key、错误修正、取消未完成兑换、清空、退出、过期展示 |

可复用 fixture：`test_business_workspace.app`（不依赖PG的会话测试）、`test_design_api.live_design_api`（真实低权限PG）、`test_collection_tasks_api.maize`、`test_research_application_portal.portal`、`test_direct_business_application.direct`。

### 缺口与需补场景

- 未找到直接导入真实 `collection-page.js` 的完整续签行为测试。应覆盖：`session=401 → workspace session → open → exchange → session → training` 成功，以及 open=404、业务会话到期、ticket过期、网络失败、不重试环、不丢原错误。现有后端会话测试与单模块授权DOM测试不能替代这条入口链。
- 切换企业时已经打开/正在加载的训练页必须不显示上一企业迟到响应；现有服务端权限测试充分，但没有看到此完整页面竞态的明确回归。
- 生产验证使用已授权企业测试范围；不得靠新个人Cookie或UUID猜测证明旧研究不存在。错误页应区分“权限到期”和“当前范围不可见”，不要求重建研究。

## 3. design-saves 422：合同与真实写入

### 当前合同

`POST /api/v1/research/design-saves` 正式提交完整 `configuration`。新建不带更新身份；修改必须同时提供 `design_id/expected_revision`。企业范围成对且与认证/请求一致；请求键为原UUID。成功只回 `design_id/revision/configuration_sha256`，然后按同主体读草稿或准确发布版本。

`ResearchDesigns.save_reference` 先识别已成功旧请求，再依次执行 `validate_submission`、业务上下文绑定、`prepare_draft(...require_collection_plan=True)`、采用资格核验；最后在短事务内锁请求、重查回执并保存配置和回执。重放不能重新迁移旧请求，正式保存不能依赖此前浏览器检查结果绕过校验。

`api._domain_error` 将合同错误映射为 422 `detail` 字符串和可选 `issues`，path/rule/node/port用于定位；404是不可见，409是版本或幂等冲突，503是依赖不可用，不能全部当“参数错误”。当前材料未找到用户最初那次422的完整原始请求及返回，因此不能把某一历史规则猜成那次唯一根因。

本轮规则新增的重要422边界：人工项逐项固定 `interval_days`，1..366严格整数；缺省/兼容interval可用，event/inherit不得新写；持续天数为空按1，严格整数且不能大于间隔；停用人工项仍校验频率/窗口，但不强制人员；自动来源不采用人工项门禁。历史读取/冻结重放不得被新写入规则破坏。

### 已有准确测试

- `tests/test_design_api.py::test_modarchitect_key_openapi_and_trusted_company_save`：真实业务Key、企业范围、不同Content-Type、跨来源/企业404、缺范围/范围冲突422、轮换与OpenAPI。
- `tests/test_api_design_loop.py::test_check_save_query_and_graph_references_share_one_validated_definition`：普通与未来模型两参数化场景；检查与保存同规则，非法无回执/新记录，保存重放、查询复原图。
- `tests/test_api_design_loop.py::test_invalid_indicator_and_parameter_issues_locate_the_original_fields`：准确字段/参数错误路径。
- `tests/test_design_api.py::test_business_save_receipt_survives_later_edits_and_association_retry`、`test_business_save_concurrency_conflicts_and_owner_isolation`：原回执不被后改覆盖、同键并发/异内容409、主体隔离。
- `tests/test_design_api.py::test_real_curl_and_business_reference_failure_recover_without_duplicate_design`：真正cURL、业务引用失败后恢复；不声称跨库分布式原子提交。
- `tests/test_manual_completion_window_api.py::test_fixed_interval_save_boundaries_and_invalid_requests_leave_no_records`：业务/工作区入口、合法3/空/1/3、17类非法输入拒绝且不落草稿/回执；旧数据与幂等。
- `tests/test_draft_lifecycle.py` 三项：已发布只读、显式开新草稿、DB禁止闭合草稿改写/重开、跨企业拒绝。

### 确认的材料冲突与新增验收

**R-DESIGN-01：旧升级示例会继续诱发422。** `docs/business-integration-upgrade-v0.4.2-to-v0.5.22.md` §4.2 仍使用 `collection_timing.manual_interval_days:3`、`frequency_mode:"inherit"`、`local_time:"09:00"` 并说明人工继承间隔。它是旧线上版本的记录，但不能作为本次新发布推荐正文。新发布文档、cURL/JSON、SQL镜像说明、ZIP及manifest须同步，并明确旧文件是历史合同，不覆盖原历史附件。

需要补“交付示例即测试输入”：逐个解析本次将交付的新建/修改示例，走正式 configurations/check→design-saves→回读；新稿不含旧模式/统一人工间隔/人工时刻；用户输入类型与持续≤间隔遵守同一权威规则。另测表单收到422能按issues定位且保留用户输入，不能吞成保存成功或自动换幂等键。

## 4. 三节点、五节点与六节点；标题究竟来自哪里

### 源码事实

1. 旧三节点问题的已修部分：`flowDataset/flowOverview` 按准确训练能力、features/targets用途、状态与预测合同识别单表时间划分，不再仅依赖旧 `research_model.kind`。当前自带模块普通时间留出流程为 **五卡五边**：资料→训练与验证数据→训练→成果→预测效果检验，并保留留出实测支路。
2. 用户要求的“数据如何进入”由 `docs/examples/expand-research-data-entry.mjs` 对业务ViewModel插入 `data_entry`，成为 **六卡六边**。目前未发现该适配被自带 `research-flow.js` 正式引入；它是交付给独立业务前端的参考代码。业务端此前反馈已对接一版，不等于本仓库已部署该端源码。
3. **R-FLOW-01：流程标题由平台API返回的要求尚未实现。** `flow-overview.js` 直接包含“训练与验证数据”“预测效果检验”；`ResearchInspection` 无 `data_flow/display_titles`，仅实际计算节点的 `name/method_name`、参数、用途与方法presentation等。`docs/business-frontend-research-flow-upgrade-20261130.md` 也明确这两个标题来自JS。方法原理图API并不能替代流程标题API。
4. 准确旧v0.4.2六环节中包含原多路输入/NDVI/配对的实际处理；不能为了六张卡恢复已由来源目录承担的计算，或把数据接入展示卡写入 `composition.nodes`。分析、预测、串并联、非时间评价不能强行套六卡。

### 既有测试与本轮结果

`tests/test_flow_contracts.mjs` 六项已明确验证：当前真实新版合同无数据仍五卡；其它标准方法同合同；真实日期与封存截止；未知/不相容/预测不伪造训练分支；历史六/五卡保持；真实DOM五卡和留出实测边。它们不证明当前API直接返回六卡。

`tests/test_designer_audit.mjs` 已有“分析方案只有实际资料、分析和成果，不追加训练、数据划分或评价”“历史目录缺少研究表单元数据仍保留实际节点和依赖”“历史土壤气象卫星方案保留三路资料汇合和原始计算步骤”“成果卡只关联同次运行且包含该步骤状态的已保存模型”。

本轮执行 `node docs/examples/run-research-flow-example.mjs` 成功：base_stages=5，expanded_stages=6，expanded_edges=6，input_immutable/idempotent/validation_branch均true，六个标题符合交付文案。这是参考适配行为证据，不是生物所独立业务画布验收。

### 建议的最小修复及需补正反例

- 在平台只读展示合同中统一流程阶段的稳定code、标题、说明及关系，或提供独立版本化显示文案合同；沿已有inspect/保存详情共用权威模块。前端按稳定code消费，禁止算法名称或中文标题判断。新文案不回写历史研究定义及摘要。
- 明确本次交付是只统一标题，还是同时把数据接入投影收口到平台；二者要独立验收。不要继续只发布另一套JS后宣称独立业务前端自动更新。
- 补 API→自带UI/业务参考适配一致测试：服务端改一个标题，两端无代码改动即显示；未知标题安全文本；缺新字段的旧API有明确兼容；future schema降级；无数据不能显示0/完成；重复投影不增节点；定义/组件/版本摘要不变。
- 六节点完整链要覆盖新建未保存、保存回读、准确发布只读、历史三/五/六环节、组件迟到/失败/重试、当前运行与旧模型不串成果。非训练反例必须保留真实图。

## 5. 19种方法原理：API、UI与运行资格

### 已实现事实与数量口径

- 普通数值表格可选方法 **19种**；当前全局 **22种**（另含历史日期逻辑斯蒂、Gompertz、Richards）。准确采用声明 **27个组件修订**；展示资源 **23份、92步**，当前22种对应88步。每份模板实际范围来自准确模板方法关系，不保证任意19/22种都可用于每份模板。
- `presentation_for` 绑定准确 `code/revision/contract_sha256`，独立展示资源不改原组件合同。`GET /api/v1/model-center/research-methods` 的 `items[].presentation` 与 `/api/v1/research/definitions/inspect`、`/designer/validate` 的 `inspection.nodes[].presentation` 共用读取。
- `schema_version=1.0/kind=method_principle`；中文title/summary/steps/boundaries/固定notice；只允许有界dot/line/box/text，禁止脚本/URL/HTML。只解释原理，不冒充当前数据或真实结果。
- `create.html → startup.js?v=principles1 → studio.js?v=principles1 → method-picker.js/inspection-view.js?v=principles1 → method-principle.js?v=principles1`；同HTML引用method-principle.css。选择详情与03主区域共享渲染。旧API无presentation仍可配置，未知schema/坏图文本降级；方案变化或检查失败清旧图。
- WOFOST/APSIM为planned，不能计入已实现；API design_only与图解存在不矛盾。真实制品及DolphinScheduler验收另按准确修订，不把曾验证的旧4种扩展为当前19种线上全部通过。

### 已有准确行为测试

| 文件/用例 | 核查内容 |
| --- | --- |
| `tests/test_method_presentations.py::test_installed_presentations_cover_exact_methods_without_changing_eligibility` | 27准确引用/23说明/22当前方法、旧摘要、执行资格不变、未知/非训练返回空 |
| 同文件 `test_directory_and_inspection_http_share_read_only_presentation` | 三个正式HTTP消费点同说明、不写入草稿、design_only |
| 同文件 `test_malformed_or_executable_presentations_are_rejected`、`test_step_count_is_bounded`、`test_mark_count_is_bounded` | 类型、数量、坐标、角色、可执行字段拒绝 |
| 同文件 `test_strict_package_rejects_bad_bindings_but_runtime_downgrades`、`test_missing_resource_does_not_block_inspection` | 坏包严格验收、运行时不阻断研究 |
| `tests/test_method_principle.mjs` | 四类SVG、安全文本、独立ID、未来合同、坏图分步降级、长中文字不缩小、23份92步全部真实资源绘制 |
| `tests/test_inspection_view.mjs`“真实目录的原理图随方法选择和实施同步进入03步骤，不写入方案” | RF→线性→RF选择与实际采用；延迟inspect前清空、两入口同说明、采集义务不变 |
| 同文件“新增表格方法均可从真实选择器采用并保留原采集义务” | 15个新增方法真实DOM选择，变量/采集义务不变；validate使用测试响应，不等同PG保存 |
| 同文件“方案变更和请求乱序不会复用上次通过结果，失败后清空旧资料” | 迟到训练结果不覆盖当前分析，失败清图、可重试 |
| `tests/test_research_inspection.py::test_saved_readback_adds_inspection_without_changing_configuration` | 保存回读带inspection，原配置不变 |
| `tests/test_research_methods.py::test_reviewed_method_publishes_without_dates_and_reuses_the_trained_model` | 既有方法实际发布/训练/独立预测；准确参数范围看其参数化，不称全19种 |
| `tests/test_growth_research_catalog.py::test_template_method_scope_is_enforced_in_picker_projection_save_and_publish` | 模板范围在选择/投影/保存/发布共用 |

### 仍需本次发布验证

- 19种×本次将公开的准确模板范围，至少每种有“选择→合法check→正式保存→回读同一component与presentation→原理不写入definition”的证据；现有全资源绘制和15种选择不足以单独证明完整持久化链。
- 方法目录请求在关闭/重开、模板切换、保存回读后乱序返回，必须不采用旧目录；当前picker有request代数防护，但本轮未发现专门覆盖完整目录竞态的测试。补网络失败可恢复且不覆盖原方案的案例。
- 真实制品内容逐文件核对展示JSON、Python合同/查询、HTML/CSS与动态依赖，不能只有JS。生物所按实际API响应核对22或对应模板子集，并检查准确组件合同摘要及execution状态。
- 桌面/375px真实像素检查此前未完成；本子任务不操作浏览器。后续视觉检查由主任务按其最新授权边界安排；DOM及几何检查不能改写为目视通过。

## 6. 多入口状态矩阵与待补清单

| 状态/入口 | 已有可复用证据 | 本次应补或复验 |
| --- | --- | --- |
| 新建未保存 | test_modeling“完整页面从引导入口载入、编辑并保存同一方案”；test_designer_audit“创建流程按单一横向步骤导航…” | 用实际全量合同验证空稿不造流程完成状态，首次保存采用逐项频率 |
| 正式保存回读 | test_api_design_loop正式保存链；test_study_library“独立研究方案可保存重开…”；test_research_inspection保存回读 | 同API企业与UI企业一致；各准确方法、流程标题与持久definition一致 |
| 已发布只读→新草稿 | test_draft_lifecycle.py/mjs | 只读查看新展示不改变旧配置摘要；显式开稿后新写规则才生效 |
| 历史缺元数据/缺图/缺数量 | test_flow_contracts历史案例；test_method_principle旧API；test_study_library“历史运行缺少分段原始记录…” | API新标题缺字段fallback，旧3/5/6环节不丢实际节点与样本 |
| 组件/目录加载失败 | test_study_library“入口模块加载失败…”、“方案目录失败…”、“旧页面导入的参数入口继续兼容…” | 业务真实构建依赖链、缺新资源不永久loading，失败不替换原稿 |
| inspection异步失败/乱序 | test_inspection_view明确乱序用例 | 进一步覆盖方法目录及企业切换，不能串方法/企业旧结果 |
| 保存422/409与网络响应丢失 | test_api_design_loop、test_design_api回执/并发/cURL；test_research_portal实施超时重放 | 业务BFF保留detail/issues、原键查回执、不自动重建、失败保留表单 |
| 平台默认/特殊/自动固定项 | test_modeling逐项频率/取消/disabled；test_manual_completion_window_api | 新文档示例与UI/业务/工作区写入同时验收，自动项不能继承人工设置 |

建议主报告追踪：R-AUTH-01（真实页面续签/企业切换竞态）、R-DESIGN-01（旧保存示例冲突）、R-FLOW-01（API标题合同缺失）、R-FLOW-02（六节点正式消费边界）、R-METHOD-01（19种保存回读及目录竞态）、R-RELEASE-01（准确包/缓存/线上与视觉边界）。这些是验收项或静态发现，未复现为失败的项目不得直接标成产品缺陷。

完整历史数据/训练追溯另见 `coding/research-version-training-lineage-20261201.md`；其中已确认的D05展示摘要和D06 Worker结果绑定必须由主任务修复并去掉相应严格xfail后复验，不能因本子报告35项通过而忽略。

## 7. 本轮执行与交接

已执行（后台、无DB、无浏览器）：

```powershell
node --test tests/test_business_authorization.mjs tests/test_flow_contracts.mjs tests/test_method_principle.mjs tests/test_inspection_view.mjs tests/test_draft_lifecycle.mjs
node docs/examples/run-research-flow-example.mjs
```

第一条 **35通过、0失败、0跳过，37.58秒**；第二条五卡扩展六卡六边、输入不变、幂等、留出支路全部成立。本轮未重跑Python/PG、19种真实算法、DolphinScheduler或线上业务端；既有 `coding/business-ui-authorization.md`、`coding/method-principles-presentation-20261201.md` 中的历史通过数量只作证据索引，不能作为本次发布的新全量结果。

主代理集中隔离PG复验建议集合：`tests/test_business_workspace.py`、`test_workspace_access.py`、`test_design_api.py`、`test_api_design_loop.py`、`test_draft_lifecycle.py`、`test_research_inspection.py`、`test_research_methods.py`、`test_method_presentations.py`、`test_manual_completion_window_api.py`，加指定模板方法范围案例与上述新增用例。前端最终跑package.json的完整npm test并逐真实入口核对，不重复启动共享库。

本文件为审计清单，不包含真实凭据或生产研究身份；没有修改旧研究、扩大授权、删除数据或宣称独立业务前端已更新。

## 8. F06/F07 最小修复设计（主代理已授权）

只在 `ResearchInspection` 增加可选 `flow_presentation`：`schema_version:"1.0"`、`kind:"research_flow"`、`definition_sha256`、`stages:[{code,kind,title,description?,input_code?}]`。code沿现有ViewModel稳定身份，数据接入使用`data-entry:{准确输入端口}`；它不是执行DAG。摘要对应本次inspect接收的准确definition，不含新增投影。已有sources/operations/input_usages不重复放进新合同，数量、状态及来源细节仍从现有事实计算。

单一后端投影生成中文标题和必要接入说明。前端共享consumer只覆盖匹配code/kind的显示字段；只在准确观测来源→partition已有边且该输入得到API明确声明时插入数据接入卡。保留原留出实测边，非训练、预测、串并联及缺合同不会被强制改成六节点。旧API无字段或future schema沿用已有投影；有效新API标题优先，不回写方案。

内置studio把已防乱序的inspection与对应definition匹配后传给流程；旧运行使用其冻结definition的单独检查，不能吃当前编辑结果。业务`expandDataEntry`仅包装共享consumer，参考fixture由当前平台inspect更新，增加API文案变化两端同步、XSS、缺字段、future schema、摘要/定义不变及异步错用回归。必要缓存链一并更新。

独占产品文件：`contracts/research/inspection.py`、`inspection.py`、`web/designer/flow-overview.js`、`studio.js`及本功能必要查询版本链。测试：新增`test_flow_presentation.py`，扩展`test_flow_contracts.mjs`和必要既有inspection/页面测试。交付：流程说明、参考适配/fixture/运行器及新版本参考包；不改方法原理图、不修旧采样文档（由主代理后续统一）。本节以后是获授权实施，前述只读核查结论仍保留为修复前基线。

## 9. F06/F07 实施与本子任务验收

已实现第8节的最小合同。API只发布可关联的标题、必要描述和准确输入引用；仍不发布重复的状态、数量和卡片 JSON。`definition_sha256` 使用平台已有 `identity_sha256/canonical_json`；前端不自行用普通 `JSON.stringify` 仿造服务端摘要，而是按当前定义指纹、请求代次及同响应 inspection 绑定。共享 consumer 接受可选可信 expected 摘要并拒绝不匹配。

内置 studio 当前编辑使用 `mountInspection` 的准确检查；旧运行用其 `/plan` 封存定义单独检查。迟到结果不能覆盖别的运行或新编辑，检查期间清除旧文案/接入卡。新旧业务函数与内置流程共用 `applyFlowPresentation`，未来 schema/缺字段只保留原结构。实际依赖、来源尺度、运行状态与执行资格不变，方案没有新增执行节点或展示附件。

### 本功能精确文件清单

- 领域/合同：`modarchitect/contracts/research/inspection.py`、`modarchitect/inspection.py`。
- 前端行为：`modarchitect/web/designer/flow-overview.js`、`studio.js`。
- 必要缓存链（只改对应 import/script 版本）：`research-flow.js`、`study-library.js`、`research.js`、`wizard.js`、`startup.js`、`create.html`、`portal-page.js`、`index.html`、`templates.html`、`applications.html`。
- 测试：新增 `tests/test_flow_presentation.py`；扩展 `tests/test_research_inspection.py`（新增顶层字段）、`tests/test_flow_contracts.mjs`、`tests/test_modeling.mjs`（只追加本功能整页用例，不覆盖本会话其它采样测试）。
- 文档/交付：本报告；新增 `docs/business-frontend-research-flow-api-20261202.md`；`docs/research-inspection-api.md`；旧 `docs/business-frontend-research-flow-upgrade-20261130.md` 只加顶部更新指路；`docs/examples/expand-research-data-entry.mjs`、`research-flow-data-entry.fixture.json`、`run-research-flow-example.mjs`；新增 `docs/business-frontend-research-flow-upgrade-20261202.zip`。未覆盖旧 ZIP 或其它历史升级大包。

### 缓存与真实入口

`create.html → startup.js?v=flow-api1 → studio.js?v=flow-api1 → study-library.js?v=flow-api1 → research-flow.js?v=flow-api1 → flow-overview.js?v=flow-api1`。

`studio → research/wizard?v=flow-api1 → study-library?v=flow-api1`；`index/templates/applications.html → portal-page.js?v=flow-api1 → study-library?v=flow-api1`。方法原理图子模块仍沿既有 `principles1`，本功能不更改其合同。`collection-page.js` 导入 portal-page 的必要一行版本由主代理同步（本子任务未修改该共享文件）；该链的外部 HTML 由主代理统一发布验收。

### 执行证据

```powershell
node --test tests/test_flow_contracts.mjs tests/test_modeling.mjs
node docs/examples/run-research-flow-example.mjs
.\.venv\Scripts\python.exe -m pytest -q tests/test_flow_presentation.py -k 'not shared_by_http' --tb=short
.\.venv\Scripts\python.exe -m ruff check modarchitect/contracts/research/inspection.py modarchitect/inspection.py tests/test_flow_presentation.py tests/test_research_inspection.py
.\.venv\Scripts\python.exe E:/CodexData/home/skills/python-project-standards/scripts/check_python_headers.py modarchitect/contracts/research/inspection.py modarchitect/inspection.py tests/test_flow_presentation.py tests/test_research_inspection.py
```

- 两份 Node 文件 **71通过、0失败、0跳过**；覆盖真实标准合同、旧图、非训练/预测、未来 schema、摘要不符、API改文案两端一致、XSS安全文本、无数据不造完成、重复消费和整页迟到回包。
- Python非HTTP **2通过、1未选**；覆盖错误/非时间/不兼容用途不造接入、准确计算节点名/摘要、原方案不变。完整HTTP用例按真实三入口比较待主任务隔离验收。本沙箱 TestClient 曾无输出等待，第二次会话已停止；不将未完成HTTP宣称通过。
- Ruff通过；文件头检查 **4文件、0失败、0扫描错误**。
- 工作树示例和独立解压示例均通过：旧基础5，新内置/业务6，6边，输入不变、幂等、留出支路、共享consumer、API文案、错摘要拒绝均true。
- 新 ZIP 共17项（9个传递依赖 JS、3个示例文件、3份说明、最小module package、MANIFEST），16个内容摘要逐项核对通过；发布链接复核后大小87714字节，SHA-256 `473d7e4961bdb93bbf1f357eac3a1193fdfe85293c5c8bf45dcf3d85dda2c8f9`。独立解压至 `.ops/flow-api-package-20261202`，不需要 npm 安装即可运行参考测试。

发布剩余由主任务统一处理：完整HTTP/PG及npm验收、公开准确提交与制品映射、实际部署API回读、真实页面/窄屏检查。此处不能替代生物所已上线或独立业务前端已更新的证据。

发布文档链接补验：流程参考包的三处未随包收录的历史资料链接已明确改为包外参考纯文字，MANIFEST 记录该转换；源文档与九个 JS 模块未改。重验全部包内 Markdown 相对链接、16 个内容摘要以及独立解压运行参考示例，不把此前模块运行通过当作文档链接闭包证明。

## 当前采集交付清单刷新

发布前发现采集目录两层 manifest 仍记录部分旧文档字节摘要。最小修复先刷新 loop/manifest，再刷新根 manifest；根文件索引纳入本轮日期升级 SQL。保留原 contract_version、accepted_at、目录计数和 acceptance.json 内容，追加 current_contract_release=0.5.23 与历史验收适用范围，避免把 2026-11-27 的验收计数冒充本轮测试。公开基线与本轮候选文件的字节共同构成索引，不重新纳入内部部署差异。

当前总包已收录 MySQL schema、词典及日期升级 SQL，本次仅补入当前采集 API 与按项 Excel 说明；完整 OpenAPI 指向包内准确 0.5.23 规范。旧参考响应和旧目录 acceptance 不嵌入新包，也不覆盖 2026-11-27 归档 ZIP。沿既有 package/verify_package 入口核验成员、摘要及所有相对文档链接；不调整产品，不执行业务数据库 SQL。

文档回归补充：历史 loop OpenAPI 不再要求全部 schemas 等于新增合同后的当前 OpenAPI，而是逐条校验全部九个有正文的历史样例仍满足原规范和当前兼容输入；旧 ZIP 固定原文件摘要、原 manifest 和 acceptance 字节，当前目录按新版两层索引独立验收。新增总包用例核当前完整规范、十二个当前请求、准确定义回读、固定间隔合法边界及十个非法项、日期协议三项拒绝；不放宽实际 API 请求链。真实 TCP/cURL 用例按操作系统选择原生 curl，避免 WSL 误选 Windows curl.exe；数据库/API 链、漏填拒绝、幂等和回读断言保持不变。

本次严格 OpenAPI 请求检查发现业务会话示例的 company_id 曾写成字符串，虽被 Pydantic 转换接受，仍不符合公开整数类型；已同步生成器与样例为整数 17。无数据库三例验收通过（4.30 秒），包括原文档合同、历史/当前双重样例规范及新版总包；三个自有 Python 文件 Ruff 与文件头检查通过。真实 TCP/cURL 用例及独立 HTTP 校验例由统一 Linux 环境复跑；本地 Windows TestClient 无输出阻塞已停止，未将其声明通过。

两层清单当前分别覆盖 46 与 119 个文件，无遗漏；两份 acceptance 原字节与 2026-11-27 归档 ZIP 摘要保持。当前总包为 32 项、152194 bytes、35 个包内相对文档链接，SHA256 `67008983e46c36e393176ae83d73a8c0cf22fa2b62d031beefc2ea6b6900f9f6`；新包不包含旧响应/验收文件或嵌套 ZIP。哈希与链接检查不表示已执行业务 MySQL 迁移。
