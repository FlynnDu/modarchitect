# 马铃薯/番茄精选模板（Phase A）与微环境合项归档 v3（Phase B）验收记录

- 日期：2026-12-03
- 隔离分支：`codex/arch-perf-optimization-20261203`（基线版本 `v0.5.26` / `ba4347e`，承接架构解耦与性能并发优化提交 `0bdfbd9` / `5a4d671`）
- 验收隔离数据库：WSL Ubuntu Docker Engine 容器 `modarchitect-test-pg-20261203`（`127.0.0.1:15441`），采用双隔离测试库：
  - `modarchitect_test`（迁移至 `0036`，保持 pre-archive 原始 `business_collection_draft` 供存量兼容测试与归档登记测试）；
  - `modarchitect_v3_test`（迁移至 `0036`，经 `qualify_collection` 批准父目录 379 项，并按真实升级顺序先后登记与批准 `v2: 2026-12-02.2` 和 `v3: 2026-12-03.1`）。
- 未触碰主工作区、未触碰预览库 `127.0.0.1:15432`、未启动 Docker Desktop、未推送至远端。

---

## 1. 交付范围与科学依据摘要

### Phase A：马铃薯 5 套 + 番茄 5 套精选模板与专业纠错（迁移 `0035`）

1. **现行模板总量**：`25 → 24` 套，所有 24 套模板均通过 `training_template_issues() == ()`、`compile_plan(adopted=True)`，且人工指标 `(crop_code, catalog_key)` 与 `v2`/`v3` 采集目录 100% 闭合，24 套静态 SVG 图标均存在于 `modarchitect/web/designer/study-icons/`。
2. **马铃薯精选 5 套（P1–P5，覆盖遥感气象产量、实测土肥、水热灌溉膨大、生长曲线、红边 LAI）**：
   - P1 `potato-satellite-weather-tuber-yield`：卫星遥感与气象联合估测马铃薯块茎产量（NDVI/EVI2 + 气象 → `tuber_dm_kg_ha`）
   - P2 `potato-soil-npk-tuber-yield`：耕层实测土壤氮磷钾与马铃薯块茎产量关系（实测碱解氮/有效磷/速效钾/有机质/pH → `tuber_dm_kg_ha`）
   - P3 `potato-irrigation-rootzone-tuber-bulking`：灌溉与根区水热条件下的马铃薯结薯与膨大估测（灌溉量 + 10 cm 根区地温 + 土壤含水率 → `tuber_dm_kg_ha`）
   - P4 `potato-canopy-tuber-bulking-curve`：马铃薯冠层覆盖度—块茎干物质膨大关系与曲线（默认 `gompertz_curve_training@1`，开放全部 22 种方法含 Gompertz / Richards 曲线）
   - P5 `sentinel-red-edge-lai`：卫星红边指数与叶面积指数（保留既有准确合同）
3. **番茄精选 5 套（T1–T5，覆盖水热茎粗、光碳微环境坐果、果穗采收、土肥产量、单株鲜重）**：
   - T1 `tomato-rootzone-irrigation-stem-growth`：根际水热与灌溉条件下的番茄茎粗生长监测
   - T2 `tomato-microclimate-fruit-set`：温室光碳与根际微环境下的番茄坐果估测（PPFD + CO₂ + 10 cm 根区地温 + 基质含水率 → `fruit_set_count`）
   - T3 `tomato-truss-morph-fruit-harvest`：番茄茎粗、果穗坐果与商品果批次采收估测
   - T4 `tomato-soil-fertility-fruit-yield`：土壤氮磷钾与灌溉条件下的番茄商品果产量估测
   - T5 `tomato-morphology-fresh-mass`：番茄单株形态与茎叶鲜重估测（保留既有准确合同）
4. **专业纠错与退场归档**：
   - 修复 `[07] satellite-biomass-prediction` 错挂温室番茄论文（卢沐鑫）的问题；
   - 6 个含静态 SoilGrids 变量的模板默认方法升级至 `multivariate_linear_training@3`（单地块自动识别固定背景，避免常数列奇异矩阵退化）；
   - 9 个退场/被替代模板及 14 个改版前旧版本全部完整归档至 `modarchitect/contracts/study-templates-archive-v7.json`（保留原 `(id, sha256)` 历史回读与原范围，新采用明确以 `study_template_withdrawn` 拒绝）；
   - 通用大田模板收拢作物范围（去掉马铃薯冗余挂载），由 `0035_curated_potato_tomato_templates.py` 同步写入数据库模板作物/方法范围并创建日历下推复合索引 `ix_collection_calendar_study_kind_date`。

### Phase B：微环境原位观测合项归档 v3 + 只读工种索引 + 前端正则修复（迁移 `0036`）

1. **采集作业归档 `v3`（`2026-12-03.1`）**：
   - 将同属 `unit_kind='point'`、`process='in_situ_instrument'`、同一父表单 `manual_obs_<crop>@2026-11-25.draft.6` 的 3 个拆分作业类（`canopy_environment`、`root_zone_temperature`、`substrate_water`）合并为 `micro_environment`（`微环境原位观测`）；
   - 人工采集类别由 29 类收敛为 **27 类**，人工采集项收敛为 **190 项**，349 对 `(crop_code, catalog_key)` 100% 闭合不变；
   - 通过 `replaces` 准确指向 v2 原 3 项，保障旧计划按原 `item_refs` 精确回读、同规则 `regroup` 自动合并为 1 项 v3、规则冲突暴露差异不静默覆盖、支持 `keep_separate` 显式保持拆分。
2. **强类型物理归档表（`0036_collection_micro_environment.py`）**：
   - 新增 `public.research_obs_micro_environment`（全版本归档表 `66 → 67` 张），含 5 项非空原始业务身份列与 4 项可空 `NUMERIC` 测量列（`canopy_ppfd_observed`、`canopy_air_co2_ppm`、`root_zone_temperature_10cm`、`substrate_water_content_observed`），启用强制 RLS（`relrowsecurity=true, relforcerowsecurity=true`）与 `immutable_research` / `validate_archive` 触发器；低权限 `modarchitect_app` 仅授 `SELECT, INSERT`（无 `UPDATE/DELETE`）。
3. **只读生产工种索引与农学规程提示（零契约哈希破坏）**：
   - 新增 `modarchitect/contracts/collection-work-domains-v1.json` 与 `modarchitect/collection_work_domains.py`（纯只读索引，不改动 `system-inputs-v1.json` 的 `contract_sha256`），覆盖全部 67 个 v1/v2/v3 profile 的 8 大生产工种归属，提供 NY/T 1121.1/1121.7/889 土壤鲜土/风干土分样规程、GB/T 38757-2020 设施微气候观测规程以及 `height_cm`（样点群落高度）与 `plant_height`（单株株高）的尺度消歧说明。
4. **前端 `direct-binding.js` 缺陷修复**：
   - 修复 `modarchitect/web/designer/direct-binding.js:57` 中 `crop_variety_no` 的 `pattern` 未转义 `-` 导致 Chromium `/v` 模式报 `Invalid regular expression` 的问题。

---

## 2. 自动化与契约验收证据

| 验收项 | 真实执行命令 / 目标 | 结果 |
| --- | --- | --- |
| OpenAPI 0 差异（API 兼容性红线） | 对比 `create_app().openapi()` 与 `v0.5.26` 基线 | **`paths=201, schemas=171, diffs=0`**（无任何未通知 API 变动） |
| 架构零循环依赖（含新增 `collection_work_domains.py`） | `tests/test_arch_perf_optimization.py` | **20 passed, 0 failed**（AST SCC = 0，`contracts/` 反向导入 = 0） |
| Phase A + B 专属真库全链路测试 | `tests/test_curated_templates_and_collection_v3.py`（连接 `modarchitect_test` 与 `modarchitect_v3_test`） | **14 passed, 0 failed**（含 24 套模板、P1–P5/T1–T5、退场拒绝、错误作物拒绝、0035 DB 范围、v3 resolve/regroup/keep_separate、0036 物理表强制 RLS、4 项微环境指标真实落库 `research_obs_micro_environment` + 幂等 + 跨租户隔离、24 套 SVG 图标校验） |
| 核心受影响回归套件（13 个后端测试文件） | `pytest`（`test_curated_templates_and_collection_v3`, `test_arch_perf_optimization`, `test_study_templates`, `test_collection_archive_storage`, `test_collection_archive_registration`, `test_collection_work_groups`, `test_collection_groups`, `test_study_collection_loop`, `test_dispatch_capacity`, `test_sigmoid_integration`, `test_sampling_scope_review`, `test_platform_rules`, `test_agronomic_research`） | **全部通过（0 failed）** |
| 前端全量单测 | `npm test`（17 个 `.mjs` 测试文件） | **313 passed, 0 failed** |
| 代码规范与文件头检查 | `ruff check` + 全部改动/新增 `.py` 文件头检查 | **All checks passed! 19/19 通过** |

---

## 3. 真实浏览器端到端闭环验收与物理表落库核验

- 运行环境：本地隔离 API `http://127.0.0.1:18088`（连接 WSL PG `127.0.0.1:15441/modarchitect_v3_test`）+ 本地隔离 MLGrowth 契约桩 `127.0.0.1:18089`（非真实 DolphinScheduler 调度，自动取数时钟未启用边界已明确展示）。
- **验证路径与真实结果**：
  1. `templates.html`：加载 **24/24** 套研究模板；勾选 **番茄** 精确筛出 **5 套**（`tomato-morphology-fresh-mass`、`tomato-rootzone-irrigation-stem-growth`、`tomato-microclimate-fruit-set`、`tomato-truss-morph-fruit-harvest`、`tomato-soil-fertility-fruit-yield`）；勾选 **马铃薯** 精确筛出 **5 套**（`sentinel-red-edge-lai`、`potato-satellite-weather-tuber-yield`、`potato-soil-npk-tuber-yield`、`potato-irrigation-rootzone-tuber-bulking`、`potato-canopy-tuber-bulking-curve`）。
     - 验收过程中真实浏览器捕获到 `potato-irrigation-rootzone-tuber-bulking` 错引 `shallow-soil-hydrothermal-lai.svg` 导致 HTTP 404，已立即修正为 `soil-weather-lai` 并补充 24 套 SVG 资产防回归自动化断言。
  2. `create.html`：采用番茄 T2（`tomato-microclimate-fruit-set`），第 04 步「观察与采集计划」确认 4 个微环境指标自动收敛为 **1 项** `番茄 · 微环境原位观测`（总人工项仅 2 项）；配置 `04-01` 至 `05-31` 周期、7 天间隔并保存草稿与发布版本 `v3-番茄微环境闭环`（`design_id=01a23b9c-65f9-732d-9d79-175f7090d6b4`、`design_version_id=01a23b9c-e4e2-7982-89cc-69a624376338`），整页刷新回读一致。
  3. `apply.html`：**0 console error**（确认 `direct-binding.js` `/v` 正则问题彻底消除）；填入模拟番茄业务上下文与样株编号后，`preview` / `collection-preview` 返回 **HTTP 200**，`activate` 返回 **HTTP 201**（`study_id=01a23b9e-748d-755b-9604-441f3660622e`，生成 27 项日历安排）。
  4. `calendar.html`：在 `2025-04-01` 的 `番茄 · 微环境原位观测` 任务中提交 4 项实测值，返回 **HTTP 200**（`submission_id=01a23b9e-fb5d-7721-bbc2-a39a166d44ef`），整页刷新回读状态与 4 项实测值完整持久化。
  5. **WSL PostgreSQL 物理表落库核验**：直接查询 `modarchitect_v3_test` 的 `public.research_obs_micro_environment`，确认存在精确 1 行记录：
     - `submission_id = 01a23b9e-fb5d-7721-bbc2-a39a166d44ef`
     - `study_id = 01a23b9e-748d-755b-9604-441f3660622e`
     - `company_id = 1, entity_id = 201, entity_info_id = 301, site_id = 101, crop_variety_no = 'sim-tomato'`
     - `canopy_ppfd_observed = 680.5, canopy_air_co2_ppm = 820.0, root_zone_temperature_10cm = 21.5, substrate_water_content_observed = 0.38`
  6. `training.html` 与 `390×844` 窄屏检查：`training.html` 正常加载（50/50 HTTP 200，0 console error）；`templates.html` 窄屏无横向溢出且无遮挡；既有 `calendar.html` 在 390px 窄屏下按钮文字无遮挡但左侧导航栏未折叠（属既有页面 CSS 布局，本次未改动，留作后续 UI 窄屏专项优化）。

---

## 4. 明确边界与待生产部署事项

1. **当前为隔离分支本地验收**：所有改动位于 `codex/arch-perf-optimization-20261203`，尚未合并或推送。
2. **线上部署升级顺序（如需发布）**：
   - 执行数据库迁移 `0035` 与 `0036`（为 `modarchitect_app` 授予 `public.research_obs_micro_environment` 的 `SELECT, INSERT` 最小权限）；
   - 若环境已登记 `v2`，在具备真实逐项验收证据后通过 `python -m modarchitect.persistence.register_collection_archives --evidence <file>` 登记并批准 `2026-12-03.1`（v3），历史 v2 引用自动保持兼容。
3. **尚未联验范围**：真实业务系统企业网关、真实 MLGrowth 远端服务与真实 DolphinScheduler 自动调度时钟（本次采用本地 MLGrowth 契约桩与隔离 WSL PostgreSQL）。
