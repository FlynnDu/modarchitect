# 共享采样与训练停止

基线 7780dc1。按研究关系审查与作物建模标准，目标是扩充既有训练样本，不改变预测时点、标签、组件、模板、作物资格、来源或试验单元。对照为同一研究仅自有任务的封存。逐指标以冻结 research_plan 的 collection_requirements、变量来源和端口为准，沿原表单、计划、采集任务、验收、daily_model_table、datasets.prepare 核对方法、单位和尺度。共享只采用受权的已验收行，拒绝直接传值、资产授权和跨企业读取；按对象、日期、实际样本去重，不用点位代替子样，不跨日补列，不扩大报告列。封存记录规则与来源，历史可读，新运行再验权。验证同源正例、错范围、失效、重复与历史。

训练取消与 claim、dispatch_result、complete 共用运行行锁。未领取关闭队列；已领取保留容量，心跳通知 Worker 中断容器，清理确认后再终结，失联不能声称已释放。首个终态胜，取消人独立于训练人。验证迟到回执、权限、重试及运行中停止。

## 验收记录

使用隔离 PostgreSQL 16，迁移 0047→0048，应用角色 modarchitect_app。工程夹具使用模拟玉米品种和审核关系，不授予实际目录资格。两项均走 FastAPI 及低权 RLS 事务。

- B-SN-12：沿用 multivariate_linear_training 修订 2 的 observations 端口。2025-04-01 至 04-09 隔日采样，前两日共享、后三日自有。height_cm（cm，点）配 canopy_cover（点）、ear_height_cm（cm，单株）、agb_kg_ha（kg/ha，样方），使用各自冻结目录版本和任务表单。两个点或同点两个子样各产生十行；点和样方走实际算法，单株用于取消。错团队、跨企业、错任务、错字段、过期、缺授权拒绝，原快照仍可读。原数据集回归覆盖历史血缘。
- B-AD-29：并发取消排队训练、已领取心跳撤销、无清理确认拒绝、清理确认后迟到成功和调度回执不覆盖、错误研究/企业、缺管理员及已成功运行拒绝。另用本机 Docker Engine 和 busybox 的 40 秒 sleep 隔离负载调用 ContainerRunner，等待心跳撤销，2.47 秒后容器与两个匿名卷分别查询均为 404。未连接真实 DolphinScheduler 或线上授权服务。
- 命令：`python -m pytest tests/test_shared_sampling_cancel.py tests/test_shared_collection_datasets.py tests/test_research_runtime.py -q --tb=short`，18 通过。对接协议见 [共享采样与训练取消](../docs/共享采样与训练取消.md)。
