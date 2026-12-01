# 发布前运行与历史追溯复核

2026-12-02。本次独立审查范围为当前工作区相对 HEAD 的 `runtime/result_lineage.py`、`runtime/store.py` 成功落库/登记调用、`study_loop.py`、`daily_training.py`，以及 F20 共享只读路由和持久化查询。依据 D05/D06、F20 设计及项目科学、关系网和后端规范；不改生产、不启动数据库，也不改变原始输出文件 SHA 的含义。

## 规范轴

运行校验只有一个权威纯函数，由成功 complete 和首次 save_model 复用；依据运行封存输入，不读取最新目录资格。complete 先核准确 attempt、终态精确摘要重放及有效租约，再验证 input SHA 和成果关系，异常发生在写成功/更新队列之前。已有模型登记重放在新规则前返回，历史只读不重校或重写 JSON。未发现本次改动新增的事务/授权阻断问题。

receipt 输出是原文件字节 SHA；解析后的 JSON 不能重新证明丢弃的原字节。本轮仍只核对准确方案、操作、profiles/order、状态节点/端口和能复算的外部输入/图边/诊断引用。不能据此宣称已独立复算 Worker 数值、全量 metrics 或农业效果。共享 executor 的槽位解析保持计算边界一致；未引入以算法名称分支的第二套执行语义。

F20 对外字段采用白名单：不返回内部 owner、幂等请求键或派发凭据。单研究 viewer 仅挂 lineage GET，不扩大成训练或模型写入口。冻结方案按 design_version_id；运行方案先 read_run（含训练范围成员授权）再检查 input SHA；source 双重限定 study；submission 在同一受权事务按 study+submission 联查并验证原 records/window SHA。跨事务读不承担修改操作，引用内容由原不可变机制保护；不以最新草稿代替失败读取。

## 需求轴及旧每日摘要边界

D05 新 readiness 摘要包含封存必有的 study_id，首次及每日保存后使用实际 content_sha256。每日 fallback 只把“同实施、准确候选内容 SHA 与旧已成功/无新资料周期一致”判为无需重复训练，不迁移或覆写旧摘要。

发现一个必须保留的历史语义边界：旧无 collection_timing 的人工数据集包含 collection_through_date，跨日候选内容可能仅因截止日改变而不同。因此准确候选摘要兼容不等于所有“观测值没有增加”都不重训。不能简单剔除 cutoff：时间边界可能改变训练/留出成员。按本轮确认范围保留旧策略；新版已有 training_input_sha256 分支。本次不扩大为历史去重策略迁移。

补 `tests/test_daily_training.py::test_legacy_candidate_digest_skips_unchanged_candidate_with_real_daily_cycle`：先走真实保存/实施/采集回执/每日训练/Worker/模型及 PostgreSQL 周期，再只将周期的 dataset_sha256 写成旧版真实候选摘要（缺 study_id），保留原 dataset/run/model。第二日仅在 readiness 边界提供与上一周期完全相同的准确候选内容，验证 fallback 产生 no_new_data、无第二个运行/快照、旧证据不变及同日重放。该 seam 专门隔离摘要格式兼容，不冒充真实跨日组表或海豚联验；真实跨日行为沿原有集成测试验收。

## 本次执行证据与待验证项

新增测试位于 `tests/test_daily_training.py:118`，nodeid 为 `tests/test_daily_training.py::test_legacy_candidate_digest_skips_unchanged_candidate_with_real_daily_cycle`。它需要现有 maize/live_design_api 的独立 PostgreSQL，由主代理集中执行，本代理没有启动数据库。

```powershell
.venv/Scripts/python.exe -m pytest tests/test_worker_result_lineage.py tests/test_daily_training.py -q --tb=short
.venv/Scripts/python.exe -m ruff check tests/test_daily_training.py
.venv/Scripts/python.exe E:/CodexData/home/skills/python-project-standards/scripts/check_python_headers.py tests/test_daily_training.py
```

实际结果：43 passed、3 skipped（全部为需真实 PG 的每日训练场景，含新例），17.09 秒；现有 Starlette/httpx 弃用告警 1 项；Ruff 通过；文件头 checked=1、failed=0、scan_errors=0。保留原测试文件头，未改任何产品 Python。该结果只证明纯校验行为及静态一致性，不把跳过用例、真实租约/事务、跨企业 RLS 或生产联验称为通过。

审查结论：规范轴未发现新增阻断问题；需求轴发现并明确记录 1 项旧 cutoff/摘要去重语义边界，本轮不迁移旧策略。D06 原始输出字节证明限制继续保留。真实 PG 新旧每日用例及既有安全回归的最终证据由主代理补充。
