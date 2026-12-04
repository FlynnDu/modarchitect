# 采集对象空间范围、样本身份与构表配对漏洞修复设计（基于 v0.5.27）

- **日期**：2026-12-04
- **基准版本**：`v0.5.27`（公开提交 `0c1c9e679060c965f78be1431fdaa84a26addddc`，归档目录 `2026-12-03.1`）
- **遵循规范**：[研究关系与数据安全审查规范](../docs/research-relationship-review.md)、[作物建模开发标准](../wiki/development/crop-model-development-standard.md)、[GLOSSARY](../GLOSSARY.md)
- **目标范围**：针对已审计确认的 6 类“地块级 / 采样单元 / 独立样本 / 构表配对”逻辑漏洞，给出最小可验收的修复方案、历史兼容边界、验收测试矩阵与业务对接口径。本文为编码前设计评审件，待确认取舍项后再基于 `v0.5.27` 基线分支实施。

---

## 1. 现状盘点与影响范围核对

### 1.1 已有权威模块与合同（不另建第二套规则）

| 职责环节 | 权威源码位置（`v0.5.27`） | 已有约束 | 实证缺口 |
|---|---|---|---|
| 空间范围与几何 | `modarchitect/contracts/research/business_context.py` (`DirectStudyStart.valid_scope`) | 地块 `Polygon`/`MultiPolygon` 正面积；采样单元 `Point`/`Polygon` 完整落在地块内（`boundary.covers`）；`sampling_points` 与 `collection_locations` 双向闭环；逐点人员一一对应 | 不检查不同 `point_ref` 的几何重合或样方多边形重叠（**漏洞 3A**） |
| 指标与采集项尺度 | `modarchitect/collection_catalog.py` (`validate_collection_locations`, `resolve_collection_items`)<br>`modarchitect/contracts/research/plans.py` (`sampling_points_required`) | `point`/`plant`/`quadrat` 必选采样单元，`field_season` 禁选采样单元；v3 归档中 27 类人工项内部 `unit_kind` 纯一；封堵马铃薯 `1.0.0` 整地块汇总 | 只逐项检查“至少 1 个点”，不核对跨项配对交集（**漏洞 2**），也不核对方案 `minimum_independent_units`（**漏洞 5**） |
| 归档作业影响声明 | `modarchitect/collection_archives.py`<br>`modarchitect/contracts/collection-activity-archives-v3.json` | 27 类人工归档全部声明了 `sampling_impact`（共 10 类） | 仅做只读展示，**无任何执行校验消费 `sampling_impact`**（**漏洞 1**） |
| 日历展开与样本绑定 | `modarchitect/study_calendar.py` (`expand_calendar`)<br>`modarchitect/web/designer/collection-bindings.js` (`samplingEditor`) | `plant`/`quadrat` 必填 `sample_refs` 或 `samples_by_date`（互斥）；`field_season`/`point` 禁填 `sample_ref` | 破坏性采样允许跨多日期复用同一 `sample_ref`；`quadrat`+`Polygon` 默认折叠跳过确认（**漏洞 1**）；未前置检查 `point`↔`quadrat` 对齐条件（**漏洞 4**）；前端文案误称“表单记录有效采收面积”（**漏洞 3B**） |
| 预览与实施下达 | `modarchitect/collection_task_preview.py` (`preview_collection`)<br>`modarchitect/collection_coverage.py` (`planned_model_coverage`)<br>`modarchitect/research_applications.py` (`activate`) | `preview_collection` 已完整计算 `model_data_coverage`（`status`、`planned_rows`、`complete_rows`、`incomplete_rows`） | `activate` 仅校 `preview_sha256`，**不阻断 `complete_rows == 0` / `unsupported` / `no_samples`**（**漏洞 2**） |
| 表单录入与构表 | `modarchitect/collection_forms.py` (`entry_form`)<br>`modarchitect/sample_datasets.py` (`sample_input_identity`, `sample_model_table`) | 强制 `date_results_v1` / `indicator_results_v1` 最终值录入；禁止点观测进入整地块表；禁止跨子样广播目标 | `indicator_results_v1` 已剥离面积分母字段为纯文本提示（**漏洞 3B**）；`point` 目标配 `quadrat` 输入隐式硬要求 `sample_ref == point_ref`（**漏洞 4**） |

### 1.2 全量 27 类人工归档 `sampling_impact` 科学分级盘点（决定漏洞 1 边界）

为避免“一刀切”误伤多期分批采收作物，对 `v0.5.27` 全部 27 类人工归档逐一按农学事实分类：

| 分类 | `sampling_impact` 原值 | 涉及 Profile（`unit_kind`） | 同一物理样本跨多日期可否复用 `sample_ref`？ | 依据 |
|---|---|---|---|---|
| **A. 强破坏性单次取样（8 类）** | `destructive`（3 类） | `aboveground_dry_biomass` (`quadrat`)、`bulb_fresh` (`quadrat`)、`plant_fresh_biomass` (`plant`) | **禁止跨日复用**（若计划日期 $>1$，必须逐日指定新 `sample_ref`） | 整株/整样方割除或挖取鳞茎，取样后物理样本不复存在 |
| **A. 强破坏性单次取样（续）** | `retain_exact_harvest_sample_and_subsample_pairing` 中的 5 类 | `tuber_harvest` (`quadrat`)、`storage_root_harvest` (`quadrat`)、`rhizome_harvest` (`quadrat`)、`groundnut_harvest` (`quadrat`)、`medicinal_harvest` (`quadrat`) | **禁止跨日复用**（若计划日期 $>1$，必须逐日指定新 `sample_ref`） | 挖取地下块茎/储藏根/根茎/花生荚果/药用器官，破坏原样方植株 |
| **B. 明确豁免的多期采收（1 类）** | `retain_exact_harvest_sample_and_subsample_pairing` 中的 1 类 | `forage_sample_chain` (`quadrat`，如紫花苜蓿刈割) | **允许同 `sample_ref` 跨日复用** | 多年生牧草刈割后再生，允许同一样方按茬次多期刈割 |
| **C. 分批采收/分期登记（8 类）** | `harvest`（5 类）、`period_aggregation`（1 类）、`harvest_processing`（2 类） | `fruit_harvest`、`fruit_period_yield`、`cotton_harvest`、`fresh_pod_harvest`、`fresh_seed_harvest`、`leafy_harvest`、`cotton_ginning`、`tobacco_curing` | **允许跨日复用**（注：`leafy_harvest` 视叶菜采收方式保留允许并给 UI 提示） | 番茄/西瓜/棉花/鲜荚等天然按熟期对同一样方分批采收 |
| **D. 非破坏/方法相关/取土/取子样（10 类）** | `non_destructive`、`not_a_sample_removal`、`method_dependent`、`soil_core_removal`、`subsample_extraction` | `micro_environment`、`irrigation_daily`、`canopy_survey`、`plant_growth_survey`、`plant_leaf_area`、`grain_sample_testing`、`quadrat_reproductive_count`、`soil_testing`、`pod_seed_count`、`spike_grain_count` | **允许跨日复用**（其中 `point`/`field_season` 本身无 `sample_ref`） | 原位重复观测、灌溉记录或非整株移除调查 |

> **关键设计结论**：不能简单判断 `sampling_impact != "non_destructive"`，也不能把 `retain_exact_harvest_sample_and_subsample_pairing` 整组封禁（会误伤 `forage_sample_chain` 紫花苜蓿多茬刈割）。必须以**显式受控的 8 个单次破坏性 Profile 集合**为准，单次采收（`len(days) == 1`）完全放行，多期采收（`len(days) > 1`）强制逐日独立样本。

---

## 2. 关系闭合视图（修复后全链路门禁）

```mermaid
flowchart LR
    S0["方案设计 (v0.5.27)<br/>固化 unit_kind / requires_sampling_points"]
    S1["实施 Step1: /preview<br/>① boundary.covers(point)<br/>② 禁重合点/重叠样方 [修3A]"]
    S2["实施 Step2: 绑定 sample_ref<br/>③ 单次破坏性多日禁复用 [修1]<br/>④ point↔quadrat 1:1 前置校验 [修4]"]
    S3["实施 Step3: /collection-preview & /activate<br/>⑤ 训练/拟合/评价零覆盖硬阻断 [修2]<br/>⑥ 透出方案门槛对照提示 [修5]"]
    S4["现场录入 & 构表训练<br/>⑦ 修正面积提示文案 [修3B]<br/>⑧ 冻结身份进入 sample_datasets"]

    S0 --> S1 --> S2 --> S3 --> S4
```

---

## 3. 逐项最小可验收改造方案

### 改造项 1（P0 · 漏洞 1）：单次破坏性采样禁止多日期复用同一 `sample_ref`

- **复用策略**：不新增表、不修改已有归档版本 SHA-256；在权威模块 `modarchitect/collection_archives.py` 定义受控常量集合 `SINGLE_HARVEST_SAMPLE_PROFILES`（上述 8 个 Profile），提供纯函数 `requires_unique_sample_per_date(rule: dict) -> bool`（从 `rule.get("archive", {}).get("profile_code")` 判定；无 `archive` 的历史旧规则返回 `False`，保持完全向后兼容）。
- **后端硬校验**（`modarchitect/study_calendar.py` `expand_calendar`）：
  1. 当 `requires_unique_sample_per_date(rule)` 为 `True` 且 `len(days) > 1` 时：
     - 若提交了 `binding.sample_refs`（固定复用列表）→ 抛 `ValueError`（HTTP 422）：“破坏性采收在多个采集日不能复用同一样本编号，请按采集日期分别指定独立样本（`samples_by_date`）”。
     - 若提交了 `binding.samples_by_date`，展开全部日期的 `sample_ref` 列表，若存在跨日期重名（`len(all_refs) != len(set(all_refs))`）→ 抛 `ValueError`（HTTP 422）：“破坏性采收的不同采集日不能重复使用同一样本编号”。
  2. 当 `len(days) == 1`（例如整个生育期只收获一次马铃薯块茎）时：保持原行为，允许 `sample_refs = [point_ref]` 或 `sample_refs = ["Q1"]`。
- **规则摘要透出**（`modarchitect/collection_tasks.py` `_freeze_rules` 或 `study_loop.py` `rules_for`）：
  - 前端已有 `rule.archive.profile_code` 和 `rule.execution_windows / window_start / window_end / interval_days`；可在 `rules_for` 返回的只读 `manual_rules` 视图中直接附带 `requires_unique_sample_per_date: bool`（不改变冻结规则 `rule_code` 哈希！），前端无需硬编码 Profile 列表。
- **前端交互同步**（`modarchitect/web/designer/collection-bindings.js` `samplingEditor`）：
  - 当 `rule.requires_unique_sample_per_date` 为 `true` 且该规则预计产生多于 1 个采集日时：
    - 隐藏/禁用 `"location"`（已绑定区域即样方）与 `"samples"`（固定重复样本）选项，默认展开 `<details open>` 并锁定 `"dated"` 模式，文案明确提示“该项为破坏性取样且含多个采集日，每个日期须填写不同样本编号”；
    - 若仅 1 个采集日，保留原 `"location"` 快捷模式。
- **历史兼容检查**：
  - 既有已实施研究记录不重算、不迁移、继续可读可补录。
  - 现有测试中若存在使用 `aboveground_dry_biomass` 等新归档项构造多日 `sample_refs: ["Q1"]` 的夹具（需重点复核 `test_collection_archive_catalog.py`、`test_direct_business_application.py`、`test_collection_sampling_options.py`），逐一核实其用的是旧玉米表单（无 `archive`）还是 v3 破坏性项；对确实测试多日破坏性采收的用例升级为 `samples_by_date`。

---

### 改造项 2（P0 · 漏洞 2）：训练/拟合/评价类研究在 `activate` 前阻断“零可配对覆盖”

- **复用策略**：直接消费 `collection_task_preview.py` 已经计算好的 `checked["model_data_coverage"]`，不在 `activate` 另写第二套配对逻辑。
- **后端硬校验**（`modarchitect/research_applications.py` `activate` 与 `modarchitect/study_loop.py` `activate`）：
  - 定义统一判定函数 `require_activatable_coverage(definition: dict, coverage: dict) -> None`（放在 `modarchitect/collection_coverage.py`）：
    1. 仅对需要构表的用途生效：`definition["purpose"] in {"train", "fit", "evaluate"}` 且 `definition["input_recipes"]` 中存在 `kind == "observations"`。
    2. **硬阻断（HTTP 422）**：
       - `coverage["status"] == "no_samples"` 或 `coverage["complete_rows"] == 0`（计划中没有任何 1 行能凑齐模型所需指标，例如 `canopy_cover` 绑在 `P01` 而 `tuber_dm_kg_ha` 绑在 `P02`）；
       - 注：`coverage["status"] == "unsupported"`（例如 T3 精选模板 `plant` 输入配 `quadrat` 目标，尚未配置跨尺度聚合组件）保留预览告警而不阻断采集下达（`can_activate: true`），避免破坏既有精选模板田间采集。
    3. **部分缺口（`coverage["status"] == "gaps"` 且 `coverage["complete_rows"] > 0`）**：
       - 若方案 `incomplete_policy == "reject"`（默认严格策略，未显式声明允许丢弃不完整行），同样建议在 `activate` 时**阻断或给出明确缺失点位提示**；
       - 若方案显式配置了 `observation_alignment.incomplete_rows == "exclude"`，则在 `complete_rows > 0` 时允许放行，并在预览显著标示完整行与将被排除的缺口行数量。
  - **错误可读性增强**：在 `planned_model_coverage` 中附带 `unpaired_locations` 摘要（列出每个缺配对变量的未覆盖 `point_ref` 集合），使 422 报错能直接告诉用户“目标指标绑在 `P02`，但输入指标 `canopy_cover` 仅绑在 `P01`，无共同采样位置”。
- **前端交互同步**（`modarchitect/web/designer/collection-task-preview.js`）：
  - 当 `model_data_coverage.status in {"unsupported", "no_samples"}` 或 `complete_rows === 0`（或严格模式下 `status === "gaps"`）时，禁用“确认并下达任务”按钮，顶部展示红色阻断提示与缺口点位清单，引导用户点击“返回修改研究对象”。
- **待确认取舍 #1**：部分缺口（`status == "gaps"` 且 `complete_rows > 0`，且 `incomplete_policy == "reject"`）是否一并硬阻断？
  - **推荐**：**硬阻断**。理由：`sample_datasets.py:125` 在 `incomplete_policy == "reject"` 时，只要存在任意一个不完整的目标锚点行，就会整表报错拒绝构表！放行实施只会导致后期必然报错。只有当缺口来自“非目标输入多采了几个额外点”（此时锚点全完整，`complete_rows == planned_rows`，`status == "covered"`）时本来就不会被阻断！

---

### 改造项 3（P1 · 漏洞 3）：采样位置几何防重合/防重叠 + 样方面积口径统一

#### 3A. 空间几何防重合与防内部重叠（后端硬校验）

- **权威落点**：`modarchitect/contracts/research/business_context.py`（`DirectStudyStart.valid_scope`）及历史业务路径 `modarchitect/studies.py`（若历史入口同样传 `sampling_points`）。
- **精确规则**（对 `self.sampling_points` 两两比对，最多 100 个点，最多 4950 次 Shapely 判定，耗时 `< 10ms`）：
  1. **禁止完全重合**：任意 `i < j`，若 `geom_i.equals(geom_j)`（包括两个坐标完全相同的 `Point` 或完全重合的 `Polygon`）→ 抛 `ValueError`（HTTP 422）：“不同采样位置编号不能使用完全相同的几何位置”。
  2. **禁止多边形内部面积重叠**：任意两个 `Polygon` 类型采样位置 `i < j`，若 `geom_i.intersection(geom_j).area > 1e-12`（即存在内部面积交集；共享公共边或顶点的相邻样方 `touches` 面积为 0，**明确允许**）→ 抛 `ValueError`（HTTP 422）：“不同采样区域（Polygon）之间存在面积重叠，请调整为互不重叠的独立采样区域”。
  3. **保留合法混合**：允许一个 `Point` 落在另一个 `Polygon` 内部吗？
     - **分析**：原则上同一采样区域如果既测 `point` 又测 `quadrat`，应该**共用同一个 `point_ref`**（传一个 `Polygon` 供两项共用），而不是拆成两个编号（拆成两个编号反而在 `sample_datasets.py` 里无法按同 `point_ref` 配对！）。但若存在独立用途的监测点（如土壤点 vs 大样方），暂时可先仅硬阻断“同几何重合”与“多边形间面积重叠”，不对 `Point` 落入 `Polygon` 做硬拦截，避免误伤特殊布点。

#### 3B. `quadrat` 有效采收面积口径统一（两方案对比，需拍板）

| 选项 | 改动内容 | 对已交付业务 MySQL SQL（v0.5.27）的影响 | 优缺点 |
|---|---|---|---|
| **方案 A（推荐 · 本期最小落地）** | 1. 修正 `collection-bindings.js:36` 与 [GLOSSARY.md](../GLOSSARY.md) 描述：明确区分“**最终值协议 `indicator_results_v1`（当前默认）**只录折算后结果，原始称重与有效采收面积由采集端/外业台账留存” vs “**历史原始协议 `legacy_raw_v1`**在表单内显式记录面积并由平台换算”。<br>2. 当 `quadrat` 项绑定了 `Point` 几何时，前端卡片明确标注“该点仅作样方定位坐标，不代表样方面积”。 | **零影响**（完全兼容已发给后端同事的 27 张 `biz_collection_*` 表结构） | 消除文案与协议的事实矛盾，风险最小、可立即随小版本发布 |
| **方案 B（中长期增强）** | 为 `quadrat` 采收类归档表增加可选的 `sampled_area_m2`（有效采收面积，`NUMERIC > 0`）审计元字段，并在 `date_results_v1` 协议中允许/要求回传。 | **需要升级**：归档目录升 `v4` + PG Alembic 迁移 + 更新业务 MySQL SQL（涉及 10+ 张样方采收表） | 支持平台端审计采收面积，但会触发业务端表结构再次同步 |

---

### 改造项 4（P1 · 漏洞 4）：`point` ↔ `quadrat` 跨尺度配对前置校验

- **问题根因**：`sample_datasets.py:69-72` 规定：
  - 目标为 `point`、输入为 `quadrat` 时，只按 `sample_ref == point_ref` 查找；
  - 双目标同时含 `point` 与 `quadrat` 时，一旦 `quadrat` 存在 `sample_ref != point_ref` 即抛 `A target cannot be broadcast from another sampling scale or subsample`。
- **最小修复**（权威落点：`modarchitect/collection_coverage.py` 与 `modarchitect/study_calendar.py`）：
  1. 提取纯函数 `requires_location_matched_quadrat(definition: dict) -> bool`：当目标集含 `point` 且存在 `quadrat` 观测变量（无论作为目标还是输入）时返回 `True`。
  2. 在 `expand_calendar`（或 `activate` 之前的统一规则检查）中：若 `requires_location_matched_quadrat(definition)` 为 `True`，则对所有 `unit_kind == "quadrat"` 规则的绑定，检查其所有 `sample_refs` / `samples_by_date` 值必须严格等于 `binding.point_ref`；否则在 `collection-preview` 与 `activate` 阶段即刻抛 422 中文提示（不拖到训练构表阶段）。
  3. 同步说明：若该 `quadrat` 规则同时属于**改造项 1 的单次破坏性多日采收**，那么 `sample_ref == point_ref`（单样本）与“多日必须不同样本”在物理上天然冲突——这恰好正确暴露出科学矛盾（不可能在同一块破坏性小样方上反复多日挖取后与同点位指标配对），系统直接阻断并建议拆分为单次收获或独立样方设计。

---

### 改造项 5（P2 · 漏洞 5）：`minimum_independent_units` 与 `minimum_observations_per_unit` 实施预检对照

- **为什么不做硬阻断**：`DirectStudyStart` 是单地块实施，而科研方案的 `minimum_independent_units`（例如至少 5 个独立地块或 10 个独立样方）经常需要通过**跨多个地块实施实例**共同凑齐；若在单地块实施时硬拦截，会导致单地块永远无法下达。
- **最小修复**（只读诊断增强，零破坏）：
  - 在 `planned_model_coverage` 返回对象中新增 `threshold_summary` 数组（按每个模型必需观测变量列出：`variable_code`、`unit_kind`、`planned_independent_units`、`required_independent_units`、`min_planned_obs_per_unit`、`required_obs_per_unit`、`met_by_this_study: bool`）。
  - 在前端 `collection-task-preview.js` 以中性提示展示：“本次单地块实施预计提供 X 个单元 / 每单元 Y 次，方案总门槛为 M 个单元 / N 次（未达总门槛时需通过其他地块实施补齐方可进入训练）”。

---

### 改造项 6（P2 · 漏洞 6）：业务对接字段规范与界面命名消歧

- **API 字段名向后兼容**：保持 `sampling_points`、`point_ref`、`sample_refs`、`samples_by_date` 字段名不变，避免破坏已有业务后端对接代码。
- **前端界面消歧**：在 `collection-locations.js`、`direct-binding.js`、`collection-bindings.js` 将容易误解的“采集点”文案统一规范为“**采样位置（点或区域）**”，并为 `third_party` 自动项补充一句明确提示：“按整地块边界统一拉取，建模时自动关联至地块内全部采样单元”。
- **业务后端对接规范（可直接同步给后端同事）**：
  1. **整地块 vs 地块内采样单元**：
     - `requires_sampling_points = false`（全部自动源 + 人工 `irrigation_daily`）：`collection_locations` 中该项传 `point_refs: []`，`collectors` 中 `point_ref: null`（自动项不传 `collectors`）。
     - `requires_sampling_points = true`（其余全部 26 类人工采集项）：必传 `sampling_points`（`geometry` 支持 `Point` 或 `Polygon`，必须完全落在地块 `geometry` 内，不同 `point_ref` 不得重合或面积重叠）。
  2. **`point_ref` 与 `sample_ref` 填报矩阵**：
     - `field_season`：`point_ref = null`，`sample_ref = null`；
     - `point`：`point_ref` 必填，`sample_ref = null`（禁传）；
     - `plant`：`point_ref` 必填，`sample_ref` 必填（具体样株编号，如 `P01-S1`）；
     - `quadrat`：`point_ref` 必填，`sample_ref` 必填（单次采收或非破坏性多批采收且区域即样方时可填 `sample_ref = point_ref`；多期破坏性采收必须按日传不同 `sample_ref`）。
  3. **入库归属**：业务侧采集表（如 `biz_collection_*`）回传给平台时，只需按平台冻结任务下发的 `event_id` / `collection_group_id` 对应 `point_ref` 与 `sample_ref` 提交实测值，禁止业务侧自行修改或跨点回填。

---

## 4. 拟改动文件清单（最小改动范围）

| 文件路径 | 改动内容 | 对应项 |
|---|---|---|
| `modarchitect/collection_archives.py` | 新增 `SINGLE_HARVEST_SAMPLE_PROFILES` 与 `requires_unique_sample_per_date(rule)` | 项 1 |
| `modarchitect/contracts/research/business_context.py` | `DirectStudyStart.valid_scope` 增加重合点/重叠多边形校验 | 项 3A |
| `modarchitect/study_calendar.py` | `expand_calendar` 增加破坏性多日 `sample_ref` 唯一校验；补充 `point`↔`quadrat` 对齐前置校验 | 项 1、项 4 |
| `modarchitect/study_loop.py` | `rules_for` / `requirements` 为 `manual_rules` 视图透出 `requires_unique_sample_per_date`；`activate` 统一接入覆盖阻断 | 项 1、项 2 |
| `modarchitect/collection_coverage.py` | 新增 `require_activatable_coverage`、`unpaired_locations` 诊断、`threshold_summary` 门槛对照 | 项 2、项 4、项 5 |
| `modarchitect/research_applications.py` | `activate` 调用 `require_activatable_coverage(plan, checked["model_data_coverage"])` | 项 2 |
| `modarchitect/web/designer/collection-bindings.js` | 破坏性多日规则默认展开并锁定 `dated` 模式；修正样方面积提示文案（方案 A） | 项 1、项 3B |
| `modarchitect/web/designer/collection-locations.js` & `direct-binding.js` | 统一“采样位置（点或区域）”与整地块自动源共享提示文案 | 项 3B、项 6 |
| `modarchitect/web/designer/collection-task-preview.js` | 零覆盖/严格缺口阻断确认按钮并展示 `unpaired_locations` 与 `threshold_summary` | 项 2、项 5 |
| `GLOSSARY.md` | 同步 `indicator_results_v1` 与 `legacy_raw_v1` 下样方面积记录口径说明 | 项 3B |
| `tests/test_sampling_scope_hardening.py`（新增）及前端 `.mjs` 回归 | 覆盖全部正反例、破坏性/豁免矩阵、历史兼容 | 全部 |

---

## 5. 验收测试矩阵（正例 + 反例 + 历史兼容）

| 编号 | 验收场景 | 预期结果 | 对应改造项 |
|---|---|---|---|
| **T1-P1** | 马铃薯 `tuber_harvest`（破坏性）单次采收（1 个采集日），使用 `Polygon` 且 `sample_refs = ["P01"]` | **通过（200）**，生成 1 条任务 | 项 1 正例 |
| **T1-P2** | 马铃薯 `tuber_harvest` 或番茄 `plant_fresh_biomass` 多日采收（3 个采集日），通过 `samples_by_date` 每日分配不重名样本（`Q1-D1`, `Q1-D2`, `Q1-D3`） | **通过（200）**，3 日任务各自独立 `sample_ref` | 项 1 正例 |
| **T1-P3** | 紫花苜蓿 `forage_sample_chain` 与番茄 `fruit_harvest` 多日采收，复用 `sample_refs = ["Q01"]` | **通过（200）**（明确豁免，不误伤多茬刈割与分批采果） | 项 1 豁免正例 |
| **T1-N1** | 马铃薯 `tuber_harvest` / 小麦 `aboveground_dry_biomass` / 番茄 `plant_fresh_biomass` 多日采收（$\ge 2$ 日），传 `sample_refs = ["Q01"]` | **拒绝（422）**，无任何任务或研究实例落库 | 项 1 反例 |
| **T1-N2** | 破坏性多日采收传 `samples_by_date`，但第 1 天与第 3 天重名使用 `"Q01"` | **拒绝（422）** | 项 1 反例 |
| **T2-P1** | 冠层（`point`）与块茎（`quadrat`）均绑在 `P01`，`complete_rows > 0` 且无缺口 | **通过（200）**，正常实施下达 | 项 2 正例 |
| **T2-P2** | 方案显式设置 `incomplete_rows = "exclude"`，目标绑在 `P01, P02`、输入仅绑在 `P01`（`complete_rows > 0`, `status == "gaps"`） | **通过（200）**，预览标示完整行与排除行 | 项 2 正例 |
| **T2-N1** | 冠层绑在 `P01`、块茎目标绑在 `P02`（无交集，`complete_rows == 0`）调用 `/activate` 或 `/implement` | **拒绝（422）**，返回缺失点位清单，数据库零残留 | 项 2 反例 |
| **T2-N2** | 默认严格模式（`incomplete_policy == "reject"`）下，目标绑 `P01, P02` 而必选人工输入仅绑 `P01`（`status == "gaps"`） | **拒绝（422）**（若确认采用推荐策略） | 项 2 反例 |
| **T3-P1** | 两个相邻但共享边界的 `Polygon` 样方 `Q01`、`Q02`（`touches == True`, `intersection.area == 0`） | **通过（200）** | 项 3A 正例 |
| **T3-N1** | 两个不同 `point_ref`（`P01`, `P02`）传入相同坐标 `Point` 或相同 `Polygon` | **拒绝（422）** | 项 3A 反例 |
| **T3-N2** | 两个不同 `point_ref`（`Q01`, `Q02`）传入内部面积重叠的 `Polygon` | **拒绝（422）** | 项 3A 反例 |
| **T4-P1** | 目标为 `point` + 输入为 `quadrat`，`quadrat` 绑定 `sample_refs = [point_ref]` | **通过（200）**，后续构表成功 | 项 4 正例 |
| **T4-N1** | 目标为 `point` + 输入为 `quadrat`（或双目标 `point`+`quadrat`），`quadrat` 传入 `sample_refs = ["SUB-1"]`（`!= point_ref`） | 在 `/collection-preview` 与 `/activate` 即刻**拒绝（422）**，不拖到训练阶段 | 项 4 反例 |
| **T5-P1** | 单地块实施仅绑 1 个点，而方案 `minimum_independent_units = 5` | **通过（200）**，且 `model_data_coverage.threshold_summary` 准确标出 `met_by_this_study: false` | 项 5 正例 |
| **T6-H1** | 历史已落库的旧实施研究（含旧破坏性多日同 `sample_ref`、无 `archive` 的旧规则、历史回执）读取日历、补录待填任务、重跑原数据集 | **100% 兼容可读**，不静默迁移历史数据 | 历史兼容 |

### 计划验收命令（编码完成后执行）
1. Python 行为与历史回归测试（使用项目 `.venv`）：
   - `pytest tests/test_sampling_scope_hardening.py tests/test_collection_implementation_preview.py tests/test_collection_sampling_options.py tests/test_direct_business_application.py tests/test_study_collection_loop.py tests/test_collection_archive_catalog.py tests/test_collection_safety_matrix.py`
2. 前端交互单测（Node test runner）：
   - `node --test tests/test_collection_entry.mjs tests/test_collection_work_groups.mjs` 及新增绑定编辑测试
3. 工程与文件头检查：核对本次新增/修改 Python 文件编码头、职责边界与真实浏览器桌面/窄屏渲染。

---

## 6. 已确认的关键取舍与实施基线

1. **取舍 #1（漏洞 1 · 破坏性多日复用）**：**一步到位** — 本期直接在 `31B`（`collection-preview`）与 `31C`（`implement` / `activate`）开启 **422 硬阻断**，同时透出 `requires_unique_sample_per_date: bool` 供自研前端适配；上线时同步输出自研前端增量对接说明。
2. **取舍 #2（漏洞 2 · 严格模式部分缺口）**：**一并硬阻断** — 训练/拟合/评价类研究在 `complete_rows == 0` / `no_samples` 硬阻断外，在默认严格模式（`incomplete_policy == "reject"`）下只要存在必然构表失败的缺口行（`status == "gaps"`）同样阻断；仅显式配置 `incomplete_rows == "exclude"` 且 `complete_rows > 0` 时放行。**重要科学细化**：对 `status == "unsupported"`（如精选生产模板 T3 `tomato-truss-morph-fruit-harvest` 的 `plant` 输入与 `quadrat` 目标跨尺度配对，尚无显式 `plant → quadrat` 聚合算子），保留预览告警与 `can_activate: true`，不阻断其田间采集下达，避免既有精选模板回归。
3. **取舍 #3（漏洞 3B · 样方采收面积口径）**：**采用方案 A（最合理）** — 坚持 `date_results_v1` / `indicator_results_v1` 最终值协议原则，**零 PG 迁移、零 MySQL 27 张采集表改动**，修正前端 `collection-bindings.js` 与 `GLOSSARY.md` 误导文案，并在 `quadrat` 绑定 `Point` 几何时于 UI 明确标注仅作定位坐标。
4. **干净实施基线**：已基于生产 `v0.5.27` 提交 `0c1c9e679060c965f78be1431fdaa84a26addddc` 建立独立工作树 `E:\python\modarchitect\.ops\sampling-scope-hardening-20261204\worktree`（分支 `codex/sampling-scope-hardening-20261204`）。

---

## 7. 实施与验收实测证据（2026-12-04）

### 7.1 实际改动文件与规模（分支 `codex/sampling-scope-hardening-20261204`）

基于 `v0.5.27`（`0c1c9e679060c965f78be1431fdaa84a26addddc`），`git diff --stat` 为 **12 files changed, 243 insertions(+), 54 deletions(-)**，另新增 2 个测试文件与本设计验收文档：

- 后端权威模块（7 个文件）：
  - `modarchitect/collection_archives.py`（+16）：`SINGLE_HARVEST_SAMPLE_PROFILES`（8 类单次破坏性 Profile）与 `requires_unique_sample_per_date(rule)`
  - `modarchitect/contracts/research/business_context.py`（+9/-?）：`DirectStudyStart.valid_scope` 增加重合 `Point`/`Polygon` 与多边形内部面积重叠（`intersection.area > 1e-12`）阻断，明确允许共享边界的相邻样方（`area == 0`）
  - `modarchitect/collection_coverage.py`（+112/-?）：`requires_location_matched_quadrat`、`activation_block_reason`、`require_activatable_coverage`、`_threshold_summary`、`unpaired_locations`（严格区分“真缺失点位”与“日期/窗口/样本号未对齐”）、`can_activate`
  - `modarchitect/study_calendar.py`（+27/-?）：`RULE_VIEW_ONLY_KEYS` 剥离、`expand_calendar(..., definition=...)` 实施破坏性多日 `sample_ref` 唯一校验及 `point`↔`quadrat` 强对齐预检
  - `modarchitect/collection_task_preview.py`（+4/-?）：透传 `definition=definition` 到 `expand_calendar`
  - `modarchitect/research_applications.py`（+9/-?）：`activate` 在建研究前调用 `require_activatable_coverage` 并透传 `definition=plan`
  - `modarchitect/study_loop.py`（+27/-?）：`_present_manual_rules` 仅在只读响应中附加 `requires_unique_sample_per_date` 与 `planned_dates`（不改变 `rule_code` 哈希），`activate` 统一调用 `require_activatable_coverage` 并剥离只读视图键
- 平台内置前端与术语表（4 个文件）：
  - `modarchitect/web/designer/collection-bindings.js`（+21/-?）：多日破坏性规则锁定 `dated` 模式并展开提示；按方案 A 修正 `quadrat` 面积说明；`quadrat` + `Point` 几何补充定位提示
  - `modarchitect/web/designer/collection-locations.js`（+8/-?）：标题与指引消歧为“采样位置（点或区域）”并说明不重叠及整地块自动拉取规则（保留原按钮文案 `"添加采集点"` 以兼容既有 DOM）
  - `modarchitect/web/designer/collection-task-preview.js`（+21/-?）：渲染 `unpaired_locations`、折叠式 `threshold_summary`、`activation_block_reason`，在 `can_activate === false` 时禁用“确认下达采集任务”
  - `GLOSSARY.md`（+2/-?）：同步单次破坏性样本唯一性与方案 A 样方面积协议说明
- 自动化测试（3 个文件）：
  - `tests/test_sampling_scope_hardening.py`（新增，19 条用例：覆盖 T1–T5 全部正反例、豁免项、历史无 `archive` 兼容及真实 v3 PG + FastAPI HTTP `31A`/`31B`/`31C` 闭环）
  - `tests/test_curated_10_templates_production_e2e.py`（+41/-?：修复原夹具中 `P01`/`P02` 同坐标、跨项点位错配、破坏性多日复用 `sample_refs` 及 `organ_growth` 生育期未对齐问题）
  - `tests/test_sampling_scope_ui.mjs`（新增，2 条 jsdom 交互测试）

### 7.2 实测验证命令与结果汇总

所有测试均在隔离测试环境执行（WSL Ubuntu `modarchitect-test-pg-20261203`，端口 `127.0.0.1:15441`，未触碰预览库 `15432` 或生产库）：

| 验收套件 | 目标环境 | 实测命令摘要 | 实测结果 |
|---|---|---|---|
| **本次加固专项 + 精选 10 模板生产闭环（马铃薯 5 + 番茄 5 + 可选收获日重放）** | v3 PG (`modarchitect_v3_test`, schema `0036`, 目录 `2026-12-03.1`) | `MODARCHITECT_TEST_V3_DATABASE_URL=... pytest tests/test_sampling_scope_hardening.py tests/test_curated_10_templates_production_e2e.py -v` | **30 passed, 0 failed**（78.98s） |
| **安全矩阵（四作物预览与真实构表一致）** | v2 PG (`modarchitect_test`, schema `0036`) | `MODARCHITECT_TEST_DATABASE_URL=... MODARCHITECT_TEST_COLLECTION_DATABASE_URL=... pytest tests/test_collection_safety_matrix.py -q` | **35 passed, 0 failed**（8.53s） |
| **采集闭环回归 (`test_study_collection_loop.py`)** | v2 PG (`modarchitect_test`) | `pytest tests/test_study_collection_loop.py -q` | **18 passed, 0 failed**（124.48s） |
| **实施预览回归 (`test_collection_implementation_preview.py`)** | v2 PG (`modarchitect_test`) | `pytest tests/test_collection_implementation_preview.py -q` | **9 passed, 0 failed**（29.84s） |
| **业务直连/采样选项/归档目录/工作组/门户/频次对齐** | v2 PG (`modarchitect_test`) | `pytest tests/test_direct_business_application.py tests/test_collection_sampling_options.py tests/test_collection_archive_catalog.py tests/test_collection_groups.py tests/test_research_application_portal.py tests/test_collection_frequency_alignment.py -q` | **109 passed**；1 条无关环境失败（`test_explicit_historical_variety_scope_is_preserved` 请求未 mock 的本地 MLGrowth 品种 `"different"` 返回 503） |
| **全部平台前端单测（18 个 `tests/test_*.mjs` 含新增 `test_sampling_scope_ui.mjs`）** | Node.js + jsdom | `PYTHONPATH=. MODARCHITECT_TEST_PYTHON=E:\python\modarchitect\.venv\Scripts\python.exe node --test tests/test_*.mjs` | **315 passed, 0 failed** |
| **Python 文件头与工程规范检查** | 本次修改/新增全部 9 个 `.py` | `python scripts/check_python_headers.py <9 files>` | **checked=9, failed=0, scan_errors=0** |

### 7.3 实测中发现的两项重要农学/建模边界

1. **精选模板 T5（`tomato-morphology-fresh-mass`）同株破坏性配对**：`plant_morphology`（非破坏性 `plant`）与 `plant_fresh_biomass`（破坏性 `plant`）在多日采样时，两者必须通过 `samples_by_date` 在同一天绑定**相同**的样株编号（例如第 1 天先测 `P01-D1` 形态再破坏性收获 `P01-D1` 测鲜重，第 2 天换新株 `P01-D2`）。若仅对鲜重按日换号而形态仍沿用 `sample_refs=["P01"]`，构表将无法配对（`complete_rows == 0`），本次加固的 `31B`/`31C` 门禁会第一时间精准拦截并提示。
2. **精选模板 T3（`tomato-truss-morph-fruit-harvest`）跨尺度配对待跟进**：T3 的模型输入为 `plant`（茎粗、花序数、坐果数），目标为 `quadrat`（商品果数与鲜重），底层 `validate_sampling_pairing` 明确拒绝隐式 `plant → quadrat` 广播（返回 `status: "unsupported"`）。本期将其保留为预览告警而不阻断采集，以确保田间数据可正常先采后聚；若后续要让 T3 支持自动化构表训练，需在组件链中补齐显式 `plant → quadrat` 聚合算子。
