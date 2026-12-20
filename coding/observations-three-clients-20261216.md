# 无日历绑定、观测修订和发布摘要接入

沿用 [输入版本与冻结盘点](t25-input-generation-20261216.md)，按 [研究关系审查](../docs/research-relationship-review.md) 复核既有玉米人工合同。保持硝态氮和 LAI 点位、单位、表单校验、训练分区、角色和时点语义。版本、农业地块、季次、品种、样方仍须经原核验。仅在明确配置的版本上接入单地块绑定。最小对象复用 DirectStudyStart、StudyStore 和既有幂等键，不建应用、计划、日历、派工索引或占位任务。未建立独立观测采用关系前只展示待接入，不套用有日历的原件。

已有受权研究的更正和作废沿用不可变回执、观测原件和递增版本。在业务端展示可修订的已采用记录，读写均以当前范围核权，停用与错属阻断。只传数值、原因及准确身份，拒绝客户端替换单位或人员。AgentP 按既有留存和意图记录转接，旧模式不隐式切换。SONO 以实施和身份为界按需读已发布摘要，读不到显示状态，不触发同步、构表、采集或训练。A–E 和 Q1–Q6 仍按原交接待签，未开新批次、自动来源、旧资料迁移或跨渠道自动匹配。

## 核对结果

- `POST /api/v1/research/studies/bind` 接受显式版本、用途和业务工作区，以 `MODARCHITECT_BIND_VERSIONS` 逐项限制固定版本。已有 StudyStore 负责同键重放和冲突。相同请求返回原对象，复用原键改变工作区或用途均返回 409。检查五类表，采集计划、任务、事件、应用和派发索引均无新增，旧的计划入口也拒绝执行。
- 对已在 `MODARCHITECT_OVERVIEW_STUDIES` 登记并采用当前范围的历史人工研究，`GET /{study_id}/observation-revisions` 按原件每页最多 50 个提交，显示当前修订和作废值。写入复用采用范围、单份原件校验和设计锁。页面提交的 scope_id 与当前采用不符时返回冲突。只处理 LAI 和 0–20 cm 土壤硝态氮的既有获准字段，不新增尺度或由空白推断数值。
- `GET /{study_id}/published-overview?view=overview` 复用同一代发布物。要求准备度和成长摘要开关同时开启，当前结果包含锚点、成员、采用、版本、代次和时点。暂缺时无旧数据兜底。摘要不授予训练权限。按 [输入版本与冻结](t25-input-generation-20261216.md) 的独立调度和发布顺序核验。仅绑定观测的对象尚未建立可采用原件，不纳入上述历史试点。

隔离 PostgreSQL 16 复跑 `python -m pytest tests/test_study_updates.py tests/test_current_overview.py tests/test_published_overview.py tests/test_training_scope.py tests/test_shared_readiness_performance.py tests/test_shared_collection_datasets.py tests/test_independent_test_pipeline.py -rs`，72 项通过，有一条 TestClient 依赖弃用警告。相关 27 个 Python 文件通过 Ruff 和文件头检查。未修改数据库版本，未操作生产。实际试点范围、业务对象映射、独立观测来源和权限签字仍待确认。
