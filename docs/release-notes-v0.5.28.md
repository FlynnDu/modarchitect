# v0.5.28

1. **单次破坏性采样多日禁止复用样本编号**：在 `modarchitect/collection_archives.py` 定义受控 8 类单次破坏性采收 Profile（`tuber_harvest`、`plant_fresh_biomass`、`aboveground_dry_biomass`、`bulb_fresh`、`storage_root_harvest`、`rhizome_harvest`、`groundnut_harvest`、`medicinal_harvest`），多于 1 个采集日时于 `31B`/`31C` 强制按日分配不同 `sample_ref`（`samples_by_date`），显式豁免单日采收、历史无 `archive` 规则及 `forage_sample_chain`/`fruit_harvest` 等多批采收；`31A` 响应 `manual_rules[]` 新增只读字段 `requires_unique_sample_per_date` 与 `planned_dates`（不改变 `rule_code` 哈希）。
2. **训练/拟合/评价类实施覆盖硬阻断与诊断增强**：`31C`（`/implement`、`/activate`）对需要观测构表的研究在 `no_samples`、`complete_rows == 0` 或默认严格模式（`incomplete_policy == "reject"`）存在 `gaps` 时直接返回 `422` 且数据库零残留；显式配置 `incomplete_rows == "exclude"` 且 `complete_rows > 0` 时放行；保留 `status == "unsupported"` 仅作预览告警（保护 T3 精选模板田间采集）。`31B` 响应 `model_data_coverage` 新增只读字段 `can_activate`、`activation_block_reason`、`unpaired_locations` 与 `threshold_summary`。
3. **采样位置几何防重合/防面积重叠与跨尺度前置校验**：`DirectStudyStart` 拒绝不同 `point_ref` 使用完全相同的 `Point`/`Polygon` 以及内部面积重叠的 `Polygon`（允许共享公共边/顶点的相邻样方，`intersection.area == 0`）；当目标含 `point` 且存在 `quadrat` 观测变量时，于 `31B`/`31C` 前置要求 `quadrat` 的 `sample_ref == point_ref`。
4. **样方面积协议口径统一（方案 A）与平台前端消歧**：保持 `date_results_v1` / `indicator_results_v1` 最终值协议，**零 PostgreSQL 迁移（仍为 `0036`）、零业务 MySQL 27 张 `biz_collection_*` 采集表改动**；修正 `collection-bindings.js`、`collection-locations.js`、`collection-task-preview.js` 及 `GLOSSARY.md` 文案与交互阻断，并提供基于 OpenAPI 机器核验的 `v0.5.26 → v0.5.28` 精确参数白名单对接说明。

设计与本地验收见[采集对象空间范围、样本身份与构表配对加固验收](../coding/sampling-scope-and-pairing-hardening-20261204.md)。
