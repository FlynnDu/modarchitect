# 2.0 双向 Outbox 同步底座、独立农学清洗引擎与实施构表设计审查

- 日期：2026-12-18
- 范围：`research/modarchitect`（与 `backend/service-agentp`、`frontend/tgzn_pc_saas/packages/sono` 联动）
- 参考总设计：[20-研究方案清洗引擎、内外网双向同步与筛选架构设计.md](../../../docs/2.0/20-研究方案清洗引擎、内外网双向同步与筛选架构设计.md)

## 1. 关系与安全审查结论

1. **网络边界与零直连红线**：
   - 线上 MySQL 与生物所内网 PG 均不暴露数据库端口；所有跨网数据同步仅通过受控 HTTPS API（`X-Modarchitect-Api-Key` / `X-Modarchitect-Sync-Key` + `Idempotency-Key`）由双端独立进程完成。
   - 严禁跨库分布式事务回滚，严禁使用 DataX 绕过业务 API 直连数据库。
2. **新增持久化表与 RLS/最小权限**：
   - `public.research_asset_observations`：统一多源农学观测资产表（人工/气象/土壤/卫星），主键 `observation_id`，唯一键 `(company_id, source_system, source_record_id, revision)`，高频检索复合索引 `(company_id, entity_info_id, crop_code, site_id, item_code, observed_on)`；启用 `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`，仅允许当前事务绑定的 `(modarchitect.company_source, modarchitect.company_id)` 读写，不授予 `DELETE/TRUNCATE`。
   - `public.research_delivery_outbox`：内网研究侧向线上回推的 Outbox 队列（`dataset.overview` / `external.observation` / `training.status`），启用 `ENABLE/FORCE ROW LEVEL SECURITY`，租户写入受 `company_id` 约束，独立中继进程通过专用事务会话参数 `modarchitect.relay_role='outbox_relay'` 领取并推进投递状态，不授予 `DELETE/TRUNCATE`。
3. **农学清洗引擎与三档防泄漏红线**：
   - 独立模块 `modarchitect/cleaning/` 维护 6 阶段可复现 ETL DAG（`CleaningPipelineSpec v2`）与算子注册表，解除 `maize + manual + point` 试点硬编码限制，兼容历史 `dataset_policy` 方案。
   - 目标变量 Y、田间管理事件、降雨量严格红线禁用任何插补；连续物理特征 X 仅允许受限插补（`linear_gap`/`ffill_limit`/`satellite_smooth` + `max_gap_days`）并打 `value_origin="imputed"` 血缘标记；机器学习统计插补（`train_median`/`train_mean`/`knn_imputer`）仅在训练切分后的训练集内 `fit` 再 `transform`，严禁切分前跨样本泄漏。
4. **实施构表与研究筛选闭环**：
   - 解除 `study_overviews.py` 对 `overview_studies` 硬编码白名单与固定模板 SHA-256 锁定，具备合法 `cleaning_spec` 或 `dataset_policy` 的研究均可按 `(company_id, entity_info_id, crop_code, site_id, point_ref, item_codes)` 从资产池清洗构表并写入 `dataset.*`，同时通过 `research_delivery_outbox` 异步回推概览镜像至线上 MySQL。

## 2. 验收清单

- Alembic `0069_asset_sync_outbox` 在真实 PG 18.2 升级、回滚、`alembic check` 无漂移。
- 低权角色 `modarchitect_app`（本地 `t7_reader`）通过 `verify_runtime_role()` 校验；跨租户 RLS 隔离测试通过。
- `POST /api/v1/research/asset-observations` 幂等重放返回 200，同 key 不同内容哈希返回 409。
- `python -m modarchitect.runtime.outbox_relay --once` 正确消费 `research_delivery_outbox`、支持 `FOR UPDATE SKIP LOCKED`、退避重试与 4xx 死信。
- `modarchitect/cleaning/` 单元测试覆盖 6 阶段 DAG、红/黄/绿三档护栏、去重与血缘剔除报告。
- Python 文件头规范检查通过，无新增冗余抽象或死代码分支。
