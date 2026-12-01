# 业务 UI 授权设置

2026-11-30。用户明确选择业务 API Key 配合企业范围访问业务研究，不采用个人工作区恢复 Key。

## 入口、合同与复用

侧栏“个人研究工作区”处增加“业务授权”按钮。输入 `X-Modarchitect-Api-Key`、`provider_name` 和正整数 `company_id`，沿用 `routes.require_key` 与 `BusinessScope` 核验。核验成功后签发一小时 HttpOnly 浏览器会话，后续工作区路由使用与正式业务 API 相同的企业和 `business_api` 主体。Key 只用于本次兑换，不进入浏览器存储、URL、页面持久状态或会话载荷。

现有入口链：`portal.js` 公共 shell → 工作区 API → `runtime.workspace.owner` → 原服务与数据库 RLS。新增 `business_workspace.py` 负责会话兑换、查询、退出和验证；工作区 owner/session 复用该已核验身份。签名复用单研究 UI 的版本化签名工具，增加独立用途及服务 Key 摘要绑定；Key 轮换或授权到期时拒绝请求，不静默回退个人身份。前端独立授权弹框由公共 shell 挂载，不复制训练或采集规则。

业务实施入口沿用 business_direct 合同，浏览器业务会话无须再次索取原个人工作区的企业应用票据。正式 API 创建但没有 `application_origin` 的企业实例也应在业务 UI 中可列出、打开；不能因为缺少个人来源标记而遗漏。个人历史实例仍按原工作区隔离。

## 状态与兼容

- 保留原个人 Cookie。登录业务范围、切换企业和退出时清理旧企业应用票。单研究 Cookie 由于路径隔离，不会发往授权设置接口；新业务页面票绑定当前业务会话的准确随机身份，切换/退出后拒绝沿用。已有个人页面票在业务会话有效时也要比对当前主体，不能沿用上个范围的权限。
- 业务会话有效时页脚显示业务来源和企业编号；退出恢复原个人空间。错误 Key、缺字段、伪造票、过期和 Key 轮换均拒绝，现有身份不被错误提交覆盖。
- 会话签名载荷一小时到期；Cookie 的一年保留期只用于保留失效标记，使服务器明确返回授权到期，而不是浏览器删票后静默转个人空间。过期载荷没有访问权，UI 仍可退出或重新授权。
- 服务 Key 原合同允许受信调用方选择企业范围，本 UI 不新增企业权限推断。个人工作区研究不会被业务 Key 自动接管；此前用户查看的个人研究不迁移、不改归属。
- 本次仅改变身份入口与授权后可见对象，不改变科学指标、方案、采样尺度、表单、任务、数据集、训练、历史制品或调度。不需要数据库迁移。
- UI 允许粘贴和密码管理器，密码输入默认遮盖；验证错误可读，成功后重新加载当前页面，关闭弹框清空输入。弹框支持键盘、焦点恢复和窄屏。

## 验收

1. 持正确 Key 的两个独立浏览器进入同一企业后，读取同一业务 API 保存方案；企业切换与个人空间不能读取该方案。
2. 无 Key、错误 Key、无同源头、伪造/过期会话、Key 轮换及委托模式不能获得业务 UI 权限。
3. 清理旧页面票，退出恢复个人身份，不改数据库记录。业务直接实施、普通业务实例的列表与训练入口在原 RLS 范围核验。
4. DOM 行为测试验证入口、字段、单次 Key 请求、错误保留、成功重载、关闭清空；相关既有 UI 回归和 Python 文件头检查通过。真实浏览器验证桌面与窄屏另记结果。

当前仅本地实现与隔离验收，不自动推送或部署。现有其他任务对 `tests/test_milestone_acceptance.py` 的修改保持原样。

## 研究关系与安全审查

已有能力为业务 Key 验证、BusinessScope、`business_api` 主体、RLS、正式保存、准确方案版本、研究实例及单研究页面票。比较了个人恢复 Key 与业务 Key 两种方案；用户明确采用业务 Key，因此复用现有业务范围，补浏览器会话和普通业务实例到列表的关系，不新增模板、指标或研究资格。

关系链继续为准确方案 → 原组件合同 → 指标/来源/单位/尺度/作物 → 已登记表单与采集项 → 原计划/任务 → 验收回执 → 数据集 → 原执行。新增入口只在该链之前建立可信业务主体，后续沿既有 ResearchApplications、ResearchStudies、StudyCollectionLoop 与 RLS；本次没有改变任何节点的科学身份、采样单元或验证门槛。通用关系规则见 `docs/research-relationship-review.md`；纯工程变更按知识库标准第 5 节验证入口与展示语义，不产生农业效果声明。

浏览器缓存身份按业务来源、企业编号和主体生成稳定摘要，避免不同企业共用前端草稿或重试缓存；持久化主体仍是原 `business_api`，不迁移历史记录。签名会话 Cookie 限定当前部署代理前缀。真实业务 API 保存、UI 列表回读、无个人来源标记的实例打开及切换企业后的拒绝已在低权限隔离 PostgreSQL 验证。

## 验收结果

- `npm test`：224 项通过；补齐业务直接实施的前端入口后，`node --test tests/test_business_authorization.mjs tests/test_research_portal.mjs`：30 项通过。包含密码输入、单次 Key 请求、关闭清空、取消后无重载、错误修正、企业显示、过期和退出。
- `.venv/Scripts/python.exe -m pytest -q --tb=short tests/test_business_workspace.py tests/test_workspace_access.py -k 'not saved_plan and not reopens_definition'`：最终 23 项通过；验证大整数企业编号、企业缓存身份、代理路径、委托模式拒绝、过期/轮换、不同浏览器身份以及退出。
- `.venv/Scripts/python.exe -X utf8 .ops/business-ui-authorization-20261130/run_tests.py -q --tb=short tests/test_business_workspace.py tests/test_workspace_access.py tests/test_research_application_portal.py tests/test_direct_business_application.py`：首批 68 项通过、1 项新测试失败。失败原因是测试误用历史 `research_plan` 文件直接保存，修正为经 `draft_file` 生成的正式保存合同后，针对该项真实数据库闭环复跑通过；最后一次为 1 passed，2.69 秒，无跳过。既有 55 项回归通过，新授权 16 项分批通过，共 71 个不同相关用例。已有 Starlette 弃用提示保留，不新增依赖掩盖提示。
- 两次数据库闭环均在本轮独占 WSL Ubuntu PostgreSQL 18.4、低权限应用角色中完成。测试执行器持有独立 WSL 前台会话，结束已清理本轮容器，未使用生产库或用户预览库。
- Ruff 及文件头检查：10 个本次自有 Python 文件通过，含两个私有验收/预览脚本；`git diff --check` 通过。既有其他任务的文件未纳入修改或清理。
- 已在 `http://127.0.0.1:1123/designer/templates.html` 启动无数据库的本地界面预览，仅用于审阅授权入口和弹框。模板持久化/目录依赖错误不代表授权兑换失败；该预览没有生产数据。浏览器面板打开请求返回 queued，CUA 仅暴露无页签的 MCP Apps，未冒称完成桌面/窄屏像素验收。源码补齐了原移动样式隐藏工作区页脚的规则，移动端授权入口保留可见，触控高度 40px；真实目视验收仍待可用浏览器。

未提交、推送、部署或升级数据库；正式版本仍为当前 0.5.19。证据保留在 `.ops/business-ui-authorization-20261130/`，不包含真实业务 Key。
