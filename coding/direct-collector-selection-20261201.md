# 人工采集项直接指定采集人员

## 需求与采用决定

移除研究设计器中的“负责人 / 分配规则”下拉框，人工采集项直接显示“指定采集人员 ID”。编辑保存时必须填写非空人员引用，只保存当前项。频率、持续天数、观察周期、生育阶段及准确表单关系沿用现有功能。未填人员的配置允许保留为未完成草稿，界面确认计划前要求所有启用的人工项明确人员；自动项不增加人员输入。

复用已有 `PlannedCollectionItem.assignment/collector_ref` 合同，不新增分配表或人员目录、不迁移数据。界面不再保存可变的“选择项”，而是固定写入 `assignment: "specified_collector"` 与 `collector_ref`。该枚举是兼容协议字段：直接省略会恢复 `field_manager` 默认，再与非空 collector_ref 冲突而返回 422。删除枚举或改变默认还会改变旧计划的解释、序列化和摘要。因此 API 保留原两种模式用于旧客户端与历史回读；本次不是废除历史接口能力。

打开或取消不改旧配置；原 `field_manager` 草稿在用户明确填写人员并保存该项后转换。新归组草稿在人员未确定前保留当前合同可表达的未指定配置，界面标为“待指定采集人员”并禁止确认，不伪造人员 ID，不把未完成草稿当作人员已确定。已有发布版本和任务仍按封存人员解释。

## 已有链路与关系影响

`collection-settings.js` → `PlannedCollectionItem` / `ResearchPlan` → 保存 API / `ResearchDesigns` / JSON 配置 → `_freeze_rules` → 实施预检与 `CalendarBinding` → 任务 scope → 采集组和录入回执。

| 关系 | 盘点与采用 | 验收及拒绝边界 |
| --- | --- | --- |
| 研究用途→组件→指标→作物→表单 | 沿用上一轮人工频率与持续窗口关系矩阵；不新增或修改指标、单位、位置尺度、配对和计算制品 | 只调整人员输入；不扩大目录执行资格，不影响训练数据语义 |
| 表单→采集项→计划 | 现有准确采集项支持指定人员，字段与默认分配互斥 | 编辑项保存固定指定模式；空白拒绝；另一人工项和自动项不变 |
| 计划→API→存储 | 现有合同要求 specified_collector 当且仅当 collector_ref 非空；配置由版本化 JSON 保存 | 完整保存回读保留人员；只传 ID 缺模式、模式缺 ID 的错误仍拒绝；旧计划不改摘要 |
| 实施→人员授权→任务 | 计划人员表达分配意图，实施时按企业授权及具体地块/位置重新核验；业务直接实施有独立位置人员绑定 | 不把设计器手填 ID 当成授权，不将它强制覆盖实例的准确人员映射；记录优先级与验证依据 |
| 任务→采集组→录入 | 真实人员进入任务冻结 scope，采集组身份含人员；回执按原授权和对象校验 | 错人员/未获授权拒绝，下达重放幂等，不改已实施人员 |
| 数据集→训练 | 人员是来源追溯，不是特征或标签 | 不合并不同人员或独立子样，不改采样日和数据集配对 |

采用作物建模标准第 2、5 条：保留来源、对象和回执追溯；本次是界面与保存意图的简化，不改变科学尺度或模型结论。

## 实现与验证计划

产品只改 `collection-settings.js` 的人工人员输入、保存及确认状态，复用现有后端协议和授权。前端真实 create.html / mountWizard 测试覆盖初始未填、已存回读、空值/空白、取消、逐项互不覆盖、自动项只读。隔离数据库通过现有工作区 API 验证指定人员保存回读、正式版本/任务、错人员拒绝及历史兼容。补充业务直接实施位置绑定用例，验证其既有优先级。使用 WSL 独立临时测试库，不写预览业务数据。

本轮仅本地修改及验收；不推送、不部署、不删除历史字段或数据库记录。浏览器验收使用单独标签页，避免覆盖用户未保存输入。

## 进一步核对的兼容边界

直接业务实施的 `collection_locations[].collectors` 优先于方案默认人员；`study_calendar.expand_calendar` 仅在非 `business_binding` 路径硬锁计划人员，已有 `test_plan_person_is_a_default_and_direct_implementation_can_explicitly_reassign` 验证本次替换与原方案不变。保留该分工，界面明确“默认采集人员；实施时按实际位置核对或调整”。旧 `field_manager` 并没有自动查询地块负责人逻辑，本质上将人员留到实施绑定，不能承诺自动找到负责人。

方案字段历史上限为 2000，但实施 `BusinessName` 上限为 128；本次界面按可执行合同限制为 128，不更改历史 API 数据。`collector_ref` 是任务归属和分组字段，实际录入权限来自可信企业主体/研究管理会话，不能仅靠手填此 ID 获取访问权。

## 2026-12-01 验收结果

- `npm test`：233 passed，0 failed（39.61 秒）；随后新增“第二个人工项独立指定 429、第一项 428 保持不变、全部补齐后可确认”断言及 128 字符控件约束，执行 `node --test --test-name-pattern="单项可先编辑|采样编辑去掉计划时刻" tests/test_modeling.mjs tests/test_collection_calendar.mjs`：3 passed。覆盖无统一周期也可编辑、空/空白人员拒绝、取消不改旧配置、保存重新打开回显、自动项没有人员输入，以及频率/持续天数兼容。
- `.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_research_application_portal.py tests/test_collection_implementation_preview.py`：16 passed，1 条既有 Starlette/httpx 弃用提示，41.76 秒。使用 WSL 独立临时 PostgreSQL 18.4，结束清理专用测试容器；首次沙箱禁止 WSL，获自动审核允许后运行，未改用预览库。
- 新增 `test_explicit_plan_collector_survives_save_and_constrains_authorized_application`：固定指定模式及人员保存/回读一致；缺模式、缺 ID、空 ID、空白 ID 均 422 且没有新增草稿；非直接业务路径另一名虽已获地块授权但与方案人员冲突时拒绝，且无新实例；正确人员下达后日历一致；旧方案摘要不变。
- `test_collection_implementation_preview.py` 继续证明直接业务实例可显式按位置替换方案默认人员，位置绑定不全、错人员和同项不同方法人员冲突拒绝；实际冻结任务/详情使用本次选择，原方案不改。
- `.venv/Scripts/python.exe -m ruff check tests/test_research_application_portal.py` 通过；同文件执行 `python-project-standards/scripts/check_python_headers.py`：checked=1、failed=0、scan_errors=0。明确改动文件 `git diff --check` 通过。
- 19:30 北京时间，1121 返回的 `collection-settings.js` 与源码逐字节一致，旧分配控件已移除，直接人员控件存在，工作区方案列表可读。证据为本机 `.ops/full-project-wsl-20261201/direct-collector-*.log` 和 `direct-collector-http.json`。这些 HTTP/JSDOM 证据不替代浏览器布局检查；桌面/窄屏待实际观察。
- 没有修改产品 Python、数据库结构、历史配置或权限模型；未发布上线。
