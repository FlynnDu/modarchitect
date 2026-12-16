# 共享采样与训练停止

基线 7780dc1。按研究关系审查与作物建模标准，目标是扩充既有训练样本，不改变预测时点、标签、组件、模板、作物资格、来源或试验单元。对照为同一研究仅自有任务的封存。逐指标以冻结 research_plan 的 collection_requirements、变量来源和端口为准，沿原表单、计划、采集任务、验收、daily_model_table、datasets.prepare 核对方法、单位和尺度。共享只采用受权的已验收行，拒绝直接传值、资产授权和跨企业读取；按对象、日期、实际样本去重，不用点位代替子样，不跨日补列，不扩大报告列。封存记录规则与来源，历史可读，新运行再验权。验证同源正例、错范围、失效、重复与历史。

训练取消与 claim、dispatch_result、complete 共用运行行锁。未领取关闭队列；已领取保留容量，心跳通知 Worker 中断容器，清理确认后再终结，失联不能声称已释放。首个终态胜，取消人独立于训练人。验证迟到回执、权限、重试及运行中停止。

## 验收记录

联验补充：AgentP 的 entity_info_id 是团队 SubjectID，直接实施的 season_ref 由它参与派生，不能把相同字符串作为跨团队同季要求，也不能删除全局季次身份中的团队。仅在共享投影中核验双方已封存业务绑定：企业、实体、地块、作物、品种、播收、几何和实际点相同，团队分别匹配规则；在副本上使用目标对象，原对象写入来源血缘。历史在线选择仍按原对象严格匹配，不与直接绑定混用。

使用隔离 PostgreSQL 16，迁移 0047→0048，应用角色 modarchitect_app。工程夹具使用模拟玉米品种和审核关系，不授予实际目录资格。两项均走 FastAPI 及低权 RLS 事务。

- B-SN-12：沿用 multivariate_linear_training 修订 2 的 observations 端口。2025-04-01 至 04-09 隔日采样，前两日共享、后三日自有。height_cm（cm，点）配 canopy_cover（点）、ear_height_cm（cm，单株）、agb_kg_ha（kg/ha，样方），使用各自冻结目录版本和任务表单。两个点或同点两个子样各产生十行；点和样方走实际算法，单株用于取消。错团队、跨企业、错任务、错字段、过期、缺授权拒绝，原快照仍可读。原数据集回归覆盖历史血缘。
- B-AD-29：并发取消排队训练、已领取心跳撤销、无清理确认拒绝、清理确认后迟到成功和调度回执不覆盖、错误研究/企业、缺管理员及已成功运行拒绝。另用本机 Docker Engine 和 busybox 的 40 秒 sleep 隔离负载调用 ContainerRunner，等待心跳撤销，2.47 秒后容器与两个匿名卷分别查询均为 404。未连接真实 DolphinScheduler 或线上授权服务。
- 命令：`python -m pytest tests/test_shared_sampling_cancel.py tests/test_shared_collection_datasets.py tests/test_research_runtime.py -q --tb=short`，18 通过。对接协议见 [共享采样与训练取消](../docs/共享采样与训练取消.md)。

## 首轮退修及隔离双端联验

- 共享与普通构表共用 required_model_rules。目标有已下达未验收的必需任务时，严格模式返回 422，允许排除缺行时仍可封存；即使没有目标投影也检查。取消按运行锁保存每个后续键的请求摘要，运行中和终态同键改内容均 409，首次意图不变。
- 修订后上述三文件同次合跑 **19 通过**（35.56 秒）。首轮独立合跑的唯一失败是 test_two_studies_use_same_originals_but_keep_independent_datasets_and_models 在 publish 阶段收到 Verified principal is expired or not yet valid。API Key 主体当场签发、有效期十分钟；本机将 UTC 签发时间交给另一线程随即读取，实测第 83151 次差值为 −2.234416 秒，复现了时钟回拨导致生效前拒绝。未放宽鉴权时间窗。
- 隔离 AgentP 与真实 HTTP 引擎，外部品种和目录资格为工程夹具。规则 6，业务团队 21→22，地块 101，点 agri-quadrat-31，2025-04-01 至 04-09，快照 01a27f37-73b5-75b4-b0d5-743a724daadf，10 行（共享 4、自有 6）。训练 01a27f37-7450-77cc-9a20-ba6e6ccfd1e2 入队，AgentP 确认撤权拒绝新增且历史可读。异季来源 01a27f37-d24d-7f8f-b675-d0379cd68b92 播种 03-28 而非 04-01，AgentP 拒绝且未发封存请求；直接请求引擎也返回 422。替换实际来源或目标团队均 403。
- 排队 01a27f33-e5f9-7b75-858d-ffd16aab1603 和已领取 01a27f33-e5bf-766a-85e9-af75a175912b 在首版取消逻辑实测，后者 running→cancelling→cancelled。Worker 运行真实 Docker 40 秒工程负载，停止后容器 41c686fce869 和两个匿名卷均不存在；两条队列及运行均 cancelled、租约和结果为空，操作者 216，AgentP 确认重复取消只记一次业务审计。修订后对同一已取消运行以另一个键重试返回 200、仍为 216，再用该键改原因返回 409。未经过真实 DolphinScheduler，未用线上训练镜像。
