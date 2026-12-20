# 采集进度投影落库与共享作业批量读取设计（2026-12-18）

## 1. 编码前关系与安全审查

沿用 `docs/research-relationship-review.md`、`GLOSSARY.md` 与 `AGENTS.md`。本次改造仅优化采集进度读投影与共享作业列表批量读取性能，**不新增或修改任何研究模板、组件端口、科学单位、观测尺度、表单合同或历史冻结回执**。

| 维度 | 已有能力与缺口 | 方案比较 | 本次采用决定与边界 |
| --- | --- | --- | --- |
| 批次/单研究采集派发进度 | `ManualDispatchStore.progress()` 每次实时聚合 `research_collection_calendar` 并 `json_agg` 拉入 Python 逐条算 `planned_growth_stage` | A. 维持实时聚合（事件增多后线性变慢）<br>B. 落库 `research_collection_progress_summaries` 并在有限写点同事务维护 | 采用 **B**：新增受强制 RLS 约束的 `research_collection_progress_summaries`，在 `activate` / `link` / `confirm_stages` / `create_tasks` / `submit_many` 及可见采用提交同事务更新；读取端 O(1) 主键直查，旧未回填行保留回退路径 |
| 跨研究共享作业日历列表 | `SharedCollection.list()` 循环对每条作业调 `_view_in` -> `job_observations()`，每页产生 N+1 SQL 往返 | A. 新增可漂移的作业状态列（违反“履约从采用与原字段推导”科学原则）<br>B. 新增 `job_observations_batch()` 批量读取当前页观测、复用授权与类型化值 | 采用 **B**：保留 100% 原始字段与 SHA256 核验逻辑，零可漂移状态列，仅将观测读取从 N+1 压为常量批次 SQL |
| 安全与权限边界 | 低权运行角色强制走 RLS | — | `research_collection_progress_summaries` 启用 `ENABLE/FORCE ROW LEVEL SECURITY`，策略与 `research_collection_applications` 一致（`study_id IN (SELECT study_id FROM public.research_studies)`），仅授予 `SELECT, INSERT, UPDATE`（禁 `DELETE, TRUNCATE`），并提供 `verify_progress_summary_runtime_role()` 校验；跨主体共享提交仅同步当前事务 RLS 可见的研究，绝不绕过 RLS |

## 2. 验收计划

1. Python 文件头检查与 `pytest` 回归（覆盖 `test_manual_dispatch*`、`test_shared_collection*` 及新增投影一致性与批量查询测试）。
2. 如存在可用隔离 PostgreSQL，执行 Alembic 迁移升级/降级与低权限 RLS 校验；如无隔离 PostgreSQL 连接，明确记录待验收项，不以跳过测试代替真库通过。
