# 历史研究方案与证据追溯入口

2026-12-02，F20。补齐 [版本与训练追溯审查](research-version-training-lineage-20261201.md) 中已有封存数据缺少准确查询/展示入口的问题。用户已授权修复及发布；数据库与生产由主代理统一验收。

## 关系与已有能力

现有研究实例固定 `design_version_id`，版本服务校验发布合同与组件摘要；运行固定 input/plan/dataset；数据集封存来源快照与采集回执 ID；SourceStore 已有按 study 限定的 resolve 和 read_snapshot；人工回执保存原 records 和 request_sha256。新增只读入口复用上述权威关系，不读取最新草稿，不重取第三方数据，不修改旧 JSON 或数据库结构。

关系链为：受权主体 → 准确研究实例 → 冻结版本/实际运行合同 → 数据集 → 原来源快照或采集回执 → 原任务对象与位置。多实施训练的实际合同可能采用兼容新组件，运行方案必须先通过 `ResearchStudies.read_run` 的数据集成员授权，再取 `RuntimeStore.run_plan`，不能把锚点研究原方案冒充运行使用的合同。

采用知识库与作物建模标准中的准确版本、来源与实际样本可追溯规则。计划业务日、实际采集日期/时刻、原采样单元都按历史记录分别保存；本功能仅说明出处，不增加独立重复、因果、训练成功或田间有效性的声明。

## API 与授权

新增 `lineage_actions(owner_dependency)`，仅 GET，business/workspace 与单研究 viewer 共用。viewer 使用现有 `viewer_owner` 并只挂这组只读入口，不挂完整 study_actions 的创建/训练等写入口；现有集合权限、单 study 会话及 RLS 不放宽。

| 相对 study 路径 | 返回及权威依据 |
| --- | --- |
| `/plan` | 实例身份和观察日期；version 白名单含名称、修订、发布日、准确合同摘要及完整冻结 definition，方案仅从 `version.definition.research_plan` 读取，不重复返回；source_origin 仅保留 source_design_id/source_version_id/source_sha256/source_name/source_version_name/evidence_kind |
| `/runs/{run_id}/plan` | 先 read_run 验同 study、RLS、训练范围成员，再 run_plan 验封存 input 摘要；返回运行身份/日期/状态、design_version_id、dataset_snapshot_id、input_sha256、准确 plan 及 plan_sha256 |
| `/collection-submissions/{submission_id}` | 同一受权事务以 study_id+submission_id 联合查询原回执和任务，校验 `identity_sha256(records)==request_sha256` 及任务原 window_sha256，返回 records、sha256、created_at、task_id/rule_code/计划日/原位置，不返回 request_key、submitted_by、owner 或内部凭据 |
| `/input-snapshots/{snapshot_id}/evidence` | 先读受权 study，再 `sources.resolve(...study_id=)` 与 `read_snapshot(...study_ids=(study_id,))`，返回准确 snapshot 和 sha256；同企业另一 study 的快照也拒绝 |

source_origin 不直接返回 application_origin 全对象，不泄露 workspace 身份或 field_assignments。原 source version 若来自已采用的个人工作区，只展示冻结的来源身份，不授予访问原工作区的资格。源 snapshot 为既有受权 evidence 合同，保持原 JSON，不混入 acquisition 的内部 owner、dispatch_token 或请求密钥。

scope 数据集已有严格成员授权；单研究 viewer 若无其他成员权限，run plan/data 查询仍按既有规则拒绝。证据路径只认当前 study，不因数据集含其他成员 ID 自动扩大查询范围。界面可显示成员身份，但无权打开的证据明确显示不可读取，不跳转到另一 study 规避限制。

既有 `/datasets/{dataset_id}` GET 从 study_actions 移至 lineage_actions，business/workspace 路径与实现不变，viewer 仅增加同一读操作；没有复制构表、训练或保存模型的写路由。

## 页面最小闭环

新增 `research-lineage.js`，提供 `researchLineagePanel({api, runId?})` 和 `researchEvidencePanel({api, kind, id})`。仅展开时按准确相对路径加载；使用 textContent/DOM 构建文字，下载已获授权的准确 JSON，不生成任意外部链接或 HTML。默认面板显示固定版本名称、发布日期/观察期、准确摘要、指标名称/单位/来源和组件代码/修订。运行模式显示本次实际合同和数据集引用，可继续查询原来源和采集回执。

请求失败保留错误与重试入口，不显示上一研究的数据；不在未展开时访问或下载完整记录。后续已由主代理委派本子任务接入实际日历/训练页；仅改共享模块和页面缓存，不操作用户鼠标。

## 验收

先最小 API 正反例：准确版本回读且后续草稿/发布不漂移；同主体不同 study 的 run/submission/source 均拒绝；跨工作区/企业拒绝；viewer 正确单研究可读、其他 study 不可读且未增加写路由。原 records SHA 与原 snapshot SHA 保持，篡改持久内容拒绝，不泄露 owner/key。多实施 run plan 采用实际冻结合同，成员授权撤销沿原规则拒绝。

UI 测试：惰性加载、准确路径、版本/方法/单位、可下载冻结 JSON、恶意标题作为文字、错误重试、不误用 latest/draft；只读面板无 POST。运行后的实际算法效果、真实业务授权网关和上线浏览器效果由整体验收单列。无数据库单测和静态检查由子任务执行，真实隔离 PostgreSQL 由主代理集中运行。

## 实施与本机证据

已实现：`studies.py` 四个共享只读方法；`CollectionTaskStore.submission` 同事务读取及原记录/任务位置摘要校验；`study_routes.lineage_actions` 共享路由；`api.py` 仅追加 viewer 的 lineage GET；共享 `research-lineage.js` 面板及 Python/Node 回归。

页面接入接口为 `researchLineagePanel({api, runId = null})`、`researchEvidencePanel({api, kind: "submission" | "source", id})`，返回可直接 append 的 DOM；不展开不请求，不读取 latest/draft。多实施数据集只为当前 study 的原始证据提供按钮，其他成员明确需要对应实施授权入口。使用 DOM/textContent，无 innerHTML；下载的是本次已授权读取的原 JSON，不把网页排版内容冒充原始证据。

实际执行：

```powershell
.venv/Scripts/python.exe -m pytest tests/test_research_lineage_views.py -q --tb=short
node --test tests/test_research_lineage_views.mjs
.venv/Scripts/python.exe -m ruff check modarchitect/studies.py modarchitect/study_routes.py modarchitect/persistence/collection_task_store.py modarchitect/api.py tests/test_research_lineage_views.py
.venv/Scripts/python.exe E:/CodexData/home/skills/python-project-standards/scripts/check_python_headers.py modarchitect/studies.py modarchitect/study_routes.py modarchitect/persistence/collection_task_store.py modarchitect/api.py tests/test_research_lineage_views.py
```

初步结果：无库 Python 1 passed、4 skipped（真实 PG 由主代理集中运行，未使用数据库替身声称通过）；当时 Node 3 passed；Ruff 通过；5 个自有 Python 文件头 checked=5、failed=0、scan_errors=0。新增测试真实 CreationTime 为 2026/12/2 00:58，已有文件保留原头信息。子任务未改 study_loop.py 或运行/来源核心持久化。

后续实际入口接线完成：`collection-calendar.js` 页首折叠冻结方案，训练页每日 run 的短按钮在日历网格外展开准确运行详情；自动来源 snapshot 去重展示原证据。`collection-form-dialog.js` 在已完成成员的只读判断前及新成功提交后提供准确 submission 证据。`collection-page.js`、三张实际 HTML 缓存、portal 的 flow-api1 和 package.json 总测试入口同步。真实 HTML+页面模块 jsdom 验证代理路径、惰性 GET、完成态无编辑表单、精确历史 run 及新成功回执，新增面板文件合计 6 项。

接线验收：`npm test` 为 282 passed，日志 `.ops/research-lineage-ui-20261202.log`；`node --test tests/test_research_lineage_views.mjs tests/test_collection_calendar.mjs tests/test_collection_entry.mjs` 为 34 passed，日志 `.ops/research-lineage-ui-targeted-20261202.log`。不把 jsdom 当成像素布局验收，桌面/窄屏和生产由主代理另行检查。发布前共享 API 与授权链的静态复核见 [发布前运行与历史追溯复核](pre-release-lineage-review-20261202.md)，未发现新增跨研究权限通道。
