# 方案版本、实施快照与模型训练追溯验收

日期：2026-12-01。范围：检查现有实现、补充行为测试并执行；本任务不发布、不操作生产数据、不控制用户鼠标。

## 需求与科学口径

研究目的：同一方案实施到多个地块后，仍能解释每个模型采用的准确方案、参数、组件及训练数据；修改方案不得倒写历史。实现核查分成“底层保留”“API可读”“页面正确定位”三个层面，不能用其中一个代替另外两个。

采用 `wiki/development/crop-model-development-standard.md` 第 1、4、5 条：区分观测对象与独立样本，保持时间划分及来源证据，旧观测、模型和评价不被新版本覆盖。合成样本与替代外部 HTTP 仅证明工程关系及计算协议，不证明农业效果或真实 DolphinScheduler 联验。

## 已有能力与关系审查（编码前）

| 关系 | 权威实现及现状 | 验证方法 |
| --- | --- | --- |
| 草稿 → 发布快照 | DesignStore 追加 design_version_id，发布版本有不可变触发器；新草稿不覆盖旧版 | V1 发布、开新草稿、V2 发布、准确旧版回读 |
| 发布版 → 地块实施 | ResearchStudies.create 固定 design_id/version_id；企业采用另存源版本与目标采用快照 | A/B 同版、C 新版；跨实施数据拒绝 |
| 组件端口 → 指标/作物 → 表单/来源 → 采集计划/任务 | 应用从准确发布版本解析；目录合同与原采样尺度不因草稿修改改变 | 已有任务/来源链测试；历史采集计划比较 |
| 任务回执/来源 → 数据集 | DatasetStore 内容寻址，保存 study_id、观测、来源和回执 ID，旧快照不可更新/删除 | 日期、来源、回执、摘要回读及晚到资料新快照 |
| 数据集/版本 → 运行 | run 保存 study/version/dataset 及完整输入摘要；复合外键限制错配 | 异研究/异版本拒绝、冻结输入回读 |
| 运行 → 模型 → 预测 | model 唯一绑定训练 run，保存模型摘要和 pipeline；预测引用准确模型 | 双版本真实本地计算、旧模型继续预测、重放幂等 |
| 多地块联合训练 | 显式 training_scope 固定成员、版本和成员内容摘要 | 同版多地块通过、错版/重复对象拒绝、旧 scope 快照保留 |
| 用户查看历史 | 精确版本 API 已存在；实施前绑定页“查看原方案”按 design_id 打开当前草稿，已实施列表没有准确快照入口 | 核查 URL 与响应契约，明确展示缺口，不冒称页面已支持 |

方案比较：优先复用已有版本、数据集、运行、模型身份和现有测试；新增独立验收，不新增第二套快照表、不重写历史、不改变采样尺度或执行资格。本轮聚焦审计，发现缺陷先用可复跑测试固定，产品修复单独记录。

## 验收用例计划

| ID | 独立需求/正反例 | 验收标准 |
| --- | --- | --- |
| V01 | V1 实施后新草稿编辑但未发布 | A/B 仍绑定 V1，V1 内容/摘要不变 |
| V02 | V2 发布后旧/新地块并存 | A/B 保留 V1，C 明确采用 V2；旧版仍可回读 |
| V03 | 旧版继续采集/训练/预测 | 使用 V1 因素、参数与模型，不能读 latest 覆盖 |
| V04 | 同版不同地块/异版数据混用 | 准确数据集只属于原实施；越界回读/训练拒绝 |
| V05 | 企业采用及重试 | 源版本、采用版及幂等请求准确绑定 |
| V06 | 版本、实施、数据集、模型持久化不可变 | 非所有者运行角色的更新/删除被数据库拒绝 |
| D01 | 模型 → run → dataset → study/version | 身份与摘要一致，API 可按准确 ID 回读 |
| D02 | 来源与人工采集链 | 保留来源快照/采集回执，不能跨实施替换 |
| D03 | 晚到/补录数据再训练 | 新 dataset/run/model；旧内容、摘要与模型保持不变 |
| D04 | 多地块联合训练 | 同准确版本成员显式封存；范围变更不改历史 |
| D05 | 封存数据摘要展示一致 | training.dataset_sha256 等于封存数据集 sha256；疑似缺陷需实测 |
| D06 | Worker 错误 pipeline 回传 | 有效租约不能将其它方案成果登记为当前模型；疑似缺口需实测 |
| U01 | 历史方案页面定位 | 准确版本链接可用；当前草稿链接不能宣称历史快照 |

测试资源：项目 .venv、独立 WSL Docker PostgreSQL 18.4 回归库，复用 `.ops/manual-window-20261201/run_checks.py`，所有数据库测试由主代理串行执行，不使用 1121 预览数据库。既有核心测试优先复跑，缺失场景新增到独立测试文件；确认缺陷使用严格 xfail 并另行 `--runxfail` 记录真实失败，不能计作通过。

## 执行证据

第一批已有回归 32 项通过，耗时 96.50 秒，真实迁移后的独立 PostgreSQL 18.4，运行角色非 superuser。日志及 JUnit：`.ops/version-lineage-20261201/existing-tests.log`、`existing-tests.xml`。容器已清理。

```powershell
.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_versioned_studies.py tests/test_draft_lifecycle.py tests/test_training_scope.py tests/test_daily_training.py tests/test_collection_safety_api.py tests/test_direct_business_application.py::test_saved_uuid_resolves_version_and_replay_survives_new_publication tests/test_direct_business_application.py::test_business_context_survives_publish_apply_calendar_and_task tests/test_direct_business_application.py::test_direct_binding_keeps_business_context_through_dataset_and_training tests/test_research_application_portal.py::test_private_source_adoption_calendar_and_scoped_viewer_are_idempotent tests/test_input_acquisition.py::test_acquired_source_trains_saves_reopens_and_predicts_with_immutable_origin -o faulthandler_timeout=60 --junitxml=.ops/version-lineage-20261201/existing-tests.xml
```

新增测试三个文件，按需求分别验收：

- `tests/test_version_lineage_integrity.py`：V01/V02 正常流程；V06 四种低权限写入拒绝及四种管理员仍受冻结触发器限制。首次执行发现测试把 UTC 的 `Z` 与 `+00:00` 当成差异，以及误以为普通角色一定能到达触发器；已按实际时间语义及两层权限保护分别修正，没有修改产品或放宽业务行为。
- `tests/test_model_dataset_lineage.py`：D01/D03，同版 40 行合成观测训练模型 1，晚到 20 行训练期观测后以 60 行训练模型 2；两份数据集/运行/模型精确独立；发布新版本后完整旧记录回读相等；模型保存幂等；跨实例/版本/工作区拒绝。
- `tests/test_training_lineage_gaps.py`：D05/D06，以严格 `xfail` 标记已知缺陷，且只接受最终专属异常 `KnownTrainingLineageGap`，不会掩盖准备失败。实际执行 `--runxfail` 已复现两项产品缺口，见 `new-tests-raw.log/xml`；不能把它们算作通过。

```powershell
# 单独真实复现两项产品缺口，预期退出 1；不要用此结果宣称测试全通过。
.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_training_lineage_gaps.py --runxfail
# 正常回归保留两项精确缺口标记，未来修复后 XPASS 会令严格回归失败，要求更新标记。
.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_version_lineage_integrity.py tests/test_model_dataset_lineage.py tests/test_training_lineage_gaps.py -rx -o faulthandler_timeout=60 --junitxml=.ops/version-lineage-20261201/new-tests-final.xml
```

实际首次复现命令同时包含三个新增文件和 `--runxfail`：1 通过、7 失败，其中 5 项为上述测试代码假设错误，2 项为以下已确认产品缺陷。修正测试后的准确结果见本节末尾；原失败日志保留，不用后续通过覆盖历史证据。

## 已确认缺口及影响

### D05：训练摘要与封存数据集摘要不一致

正常首轮采集、封存、训练、保存模型全部完成后，训练 dashboard 的 `training.dataset_sha256` 与同一 `dataset_id` 回读的 `sha256` 不相等。`study_loop.py` 在 readiness 阶段对不含 `study_id` 的候选内容算摘要；`DatasetStore.save()` 加入 `study_id` 后计算真正的封存摘要，首轮保存 training evidence 时仍使用前者。每日训练非 scope 分支也保留同一种写法，本轮独立失败复现针对首轮。

影响：按 ID 仍指向正确数据集，旧快照没有被替换；但调用方不能用训练记录展示的摘要直接核验封存数据集。建议把候选内容摘要与封存摘要明确区分，封存后引用 `content_sha256`，同时复核每日去重比较及历史 waiting/已完成周期，不直接改历史记录。

### D06：异常 Worker 回传缺少方案绑定校验

经真实内部 dispatch/claim 和本地算法得到合法结果，仅改变结果 `pipeline.plan` 的训练因素配置，以原有效 attempt 回传：`complete` 返回 200、状态 succeeded，模型保存也返回 200。运行的冻结方案仍是原方案，而保存模型的 `model_json.plan` 是改过的方案。即：数据库外键正确并不等于 Worker 结果内容与输入一致。

影响范围：有内部 Worker 凭据及有效执行租约的错误/串单回传；普通业务用户没有此能力。本轮为主动构造的隔离负例，不表示线上已有模型被污染。建议在权威运行完成入口及模型登记边界复核冻结 plan、准确组件制品/profile、模型来源与该次输入的一致性，并保留合法历史协议、重复回传、预测及非训练操作回归。不能靠 UI 修复此边界。

### U01：数据存在，但当前页面与业务 API 尚不是完整追溯页

- `application-page.js` 和 `direct-binding.js` 的**实施前绑定页**用 `create.html?study={design_id}` 打开当前草稿；已实施列表仅有日历和训练入口。没有证据说已有“旧实例快照链接”错误跳转，准确表述是缺少明确的历史快照入口。
- 实施列表返回源方案 ID 和版本名称，缺少源准确版本 ID/摘要；dashboard 内部按准确版本读，但响应未专门公开版本身份。应增加“本次实施的方案版本”只读入口，按准确 UUID，草稿编辑入口保持独立。
- 业务 API 可回读模型、run、dataset、version；数据集有 `source_snapshot_ids` / `collection_submission_ids`。按来源 ID 读取完整 evidence 目前在 workspace 路由；业务日历可按事件读取来源数据，但不等价于完整来源快照摘要。人工 task detail 有回执摘要，尚无按 submission ID 读取完整原始 records 的公开接口。
- 旧版新实施的 preview/activate 支持显式版本；选地接口 `fields()` 仍默认当前版，新旧作物不同时可能阻挡旧版选地。这是静态审查发现，当前新增用例只证明直接显式旧版本实施成功，没有把选地 UI 情况计作通过。

## 业务方如何按现有 API 查到准确链路

所有请求使用原企业/工作区授权，不能只凭 UUID 越权读取。

1. `GET /api/v1/research/models/{model_id}`：取 `run_id`、`study_id`、`design_version_id`、`dataset_snapshot_id`、`model_sha256` 和 `model_json`。
2. `GET /api/v1/research/studies/{study_id}`：取实施的准确版本、地块/采样单元与观察周期。
3. `GET /api/v1/research/design-versions/{design_version_id}`：取冻结定义、`contract_sha256`、版本名称及修订；`.../configuration` 可导出配置。不要改用当前 design-draft 内容。
4. `GET /api/v1/research/studies/{study_id}/runs/{run_id}`：核对 run 的实施、版本、数据集、`input_sha256`、结果与结果摘要。
5. `GET /api/v1/research/studies/{study_id}/datasets/{dataset_snapshot_id}`：取准确观测、数据摘要、来源/采集回执引用、配对证据。模型拟合与留出划分还要结合冻结运行/模型合同和诊断，不能把数据集所有行都称为用于拟合的行。

**联合训练额外规则：** 原实施版本描述最初方案；显式采用的 training_scope 可以选择另一个准确计算方式。实际合并训练方案是 `dataset.training_scope.definition`，并应同时记录 scope ID/摘要、成员 study/成员内容摘要及准确方法。不能单凭 `design_version_id` 推断实际联合训练采用的全部参数。workspace 另有 `GET /api/v1/workspace/runs/{run_id}/plan` 回读实际封存运行方案。

普通 `/initial-training` 是首轮训练合同，补录不会自动改写或重训旧模型；显式新建 dataset/run，或使用已配置的 scope/每日训练才会产生新的训练记录。现有模型名称不承担身份，模型 ID 及其 run/data/version 才承担追溯关系。

## 验收范围与待修

本轮只新增测试与审计文档，未修改产品、迁移数据库结构或上线。预览数据库和生产数据未用于测试。真实 DolphinScheduler、线上企业真实数据及鼠标/浏览器视觉验收未执行。待修工作按优先级为：Worker 内容绑定、封存摘要统一、历史快照与完整证据查看入口；不需要删除旧方案重新创建。

## 最终结果

按测试节点去重，以每个节点最后一次执行为准：**44 项，42 通过，2 项已确认产品缺陷（严格 xfail，不计通过），0 项其它未解决失败/执行错误**。其中本轮新增 12 项（9 项版本/写库保护、1 项模型与数据迭代、2 项缺口复现）；复用既有 32 项。

新增批次先得到 9 通过、2 xfail、1 测试比较失败：发布合同会补齐 InputRecipe 可选字段，初次用草稿稀疏 JSON 直接比较造成误判。最终按合同统一序列化形态，并独立检查用户要求的因素变化后，准确重跑该用例通过。原版本全文和摘要比较没有放宽。该项最终命令：

```powershell
.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_version_lineage_integrity.py::test_unpublished_edits_and_new_publication_preserve_old_field_snapshots -o faulthandler_timeout=60 --junitxml=.ops/version-lineage-20261201/version-flow-final.xml
.venv/Scripts/python.exe -m ruff check tests/test_version_lineage_integrity.py tests/test_model_dataset_lineage.py tests/test_training_lineage_gaps.py
.venv/Scripts/python.exe E:/CodexData/home/skills/python-project-standards/scripts/check_python_headers.py tests/test_version_lineage_integrity.py tests/test_model_dataset_lineage.py tests/test_training_lineage_gaps.py
```

最后单项通过耗时 3.54 秒；所有批次临时容器均已清理。Ruff 通过，文件头检查 3/3 通过。汇总清单 `.ops/version-lineage-20261201/verification-summary.json` 的每个节点都指向其准确 JUnit 报告；`known_gaps=2` 不能解释成所有需求通过。

| 需求 | 最终判断 | 主要验证文件 |
| --- | --- | --- |
| 修改草稿/发布新版不改旧实施 | 通过；旧版本仍可显式再实施 | test_version_lineage_integrity.py、test_draft_lifecycle.py |
| 新旧版分别训练、旧模型继续预测 | 通过 | test_versioned_studies.py |
| 运行账号及管理员都不能直接改/删冻结版本和实施 | 8 个写库反例通过，分别验证权限及触发器 | test_version_lineage_integrity.py |
| 多地块数据不能串用，联合训练显式同版成员 | 通过；联合训练采用合同须另查 scope | test_training_scope.py、test_versioned_studies.py |
| 晚到/补录产生新快照和模型，不改旧记录 | 通过；人工回执与合成算法链分开验收 | test_collection_safety_api.py、test_model_dataset_lineage.py |
| 模型、run、dataset、version ID 归属/幂等/越权 | 正常链通过 | test_model_dataset_lineage.py、test_direct_business_application.py |
| 训练展示摘要能核验封存数据 | 不满足，首轮实测复现 | test_training_lineage_gaps.py，D05 |
| 错误 Worker 方案结果必须被拒绝 | 不满足，complete 和模型登记都接受了负例 | test_training_lineage_gaps.py，D06 |
| 业务用户在页面一站查看完整历史证据 | 尚未完整提供；仅静态核查，不计视觉验收 | U01 说明 |
