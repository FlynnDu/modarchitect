# 番茄坐果估测的批读和样本构表复验

2026-12-17。依照 wiki 作物建模开发标准、GLOSSARY、研究关系与数据安全审查，复核 dataset-snapshot-prebuild-design-20261210 和 sampling-scope-and-pairing-hardening-20261204。当前工作树含未提交的批读、修订和 T6，基线以改动前文件摘要为准。

## 目的和路径

tomato-microclimate-fruit-set 是温室番茄同日已知环境条件下的单株坐果估测。random_forest_training 的 observations 端口接收 research_observation_table，回归配置固定以下 X 和 Y。使用既有 manual_obs_tomato 2026-11-25.draft.6，按研究已采用的字段读取。数字为合成压力测试资料，不评价农业效果。

| 用途 | 指标与原表字段 | 原单位与尺度 | 采集项、任务和拒绝边界 |
| --- | --- | --- | --- |
| X | canopy_ppfd_observed | µmol/(m²·s) 点位 | manual_tomato_micro_environment 2026-12-03.1，同日同对象父点，缺列不能补 |
| X | canopy_air_co2_ppm | ppm 点位 | 同上，错点拒绝 |
| X | root_zone_temperature_10cm | °C 点位 | 同上，不换深度 |
| X | substrate_water_content_observed | m³/m³ 点位 | 同上，不换单位 |
| Y | fruit_set_count | 个，单株 | manual_tomato_plant_growth_survey 2026-12-02.2，按样株、品种、点、地块、季次、日期定位，不能广播 |

经授权成员及采集任务 → accepted → adoption_records_batch → 原始字段与摘要核验 → 截止时修订 → collection_products → daily_model_table → sample_model_table → 既有冻结和发布。计划、任务、录入质量、截止日、来源采用和角色资格均不变。对全作物共用类型表只改取数的索引路径，不改归档合同。对全部采样模板保持原目标与输入配对、显式聚合、缺失策略及回执顺序。

## 决定和验收

- 先复用字段引用中的 result_id 主键，按原 profile、结果、观测、采集回执组合取值，字段与采用两级摘要继续核验。保留强制行安全和当前事务。不加索引，不改作物、采集项及版本字符串。
- 在构造完整目标行时同时记录来源，去除对结果列表的逐值回扫。旧回扫未比较点位和品种，遇同名样株可能指向错误来源。无歧义时比较宽表、回执、来源联合摘要，存在歧义时以准确身份验证。既有冻结产物不改写。
- 先保存基线，再以隔离库各千万行类型表复测实际批读、日聚合和生成宽表，另以千万条真实参与配对的模板合成输入分批构表，核对行数、内容及来源。分开报告，不推算单次 T6 发布或上线承诺。覆盖错属、错摘要、共享、修订、跨频率、缺值及隔离。独立 AgentP 检索不在 Research 构表调用链内。

## 任务窗口

`accepted` 的单次明细查询和构表原先共用 1,000 条任务限制，实测 500 个点位和样株对已经用尽窗口。保持前台明细查询上限。构表沿用已批准日历最多 20,000 项的现有硬边界，按同一有序任务查询每 1,000 项取值一次，所有成员仍统一取截止时修订，再按原始有效观测日一次聚合、跨频率配对。不得逐块发布或把先后两次读取组装为新代次。运行合同 ObservationTable 单表 5,000 行不变。超过上限显式拒绝。授权、独立测试、训练前冻结复核和概览读取路径保持不变。

## 复验结果

- 同一工作树，改前保存批读、聚合、样本配对三个模块并校验摘要。8 进程分别完整执行一次，合成 500 万条点位记录和 500 万条植株记录。50 万个独立 10 日窗口全部执行上述构表逻辑，合计 500 万行，包含输入生成、校验与 CSV 落盘的实际时间 297.666 → 149.253 秒。两版 1,000 个分片逐字节一致，2,500 万条指标来源和回执的联合摘要一致。未计取库和后台发布。进程池只用于压测。
- PostgreSQL 16.9 两张结果表各 1,000 万物理行，结果表强制 RLS，头和回执只准备授权候选。各预热一次再测三次，25、100、500 行窗口的中位时间分别为 1,366.503 → 11.490 ms、1,663.154 → 58.758 ms、4,146.289 → 222.665 ms。每次批读均为 4 条 SQL，按主键命中，保持全部精确归属和摘要核验。与全量测试分别计时。
- 单研究 2,000 项任务跨两批生成 1,000 行，验证边界两条修订、4 种拒绝以及前台上限。未测 20,000 项满载，不推算单研究全量时延。角色隔离、撤权、跨频率、修订、发布和冻结另走研究集成测试。无迁移、无接口字段变更。回退可恢复对应读取、配对和任务限制的改前实现，既有快照不变，超过旧限制的窗口需缩小。
- 本地完整数据、脚本与限制见总控工作区 `docs/2.0-验证/20261217/番茄千万行复验/复验记录.md`。集成测试使用专用隔离数据库，与压测库分开。首次执行 224 通过、4 个旧夹具未提供 overview_studies、12 个依赖正式模板夹具的用例跳过。补齐测试配置并在有模板的隔离库分组复跑后，去重 240 项通过。以下命令排除 2 个需要专用迁移账户的触发器测试。已在压测库独立校验摘要不符时拒绝读取。

```powershell
python -m pytest -q tests/test_collection_timing_policy.py tests/test_collection_frequency_alignment.py tests/test_shared_readiness_performance.py tests/test_cross_frequency_alignment.py tests/test_shared_collection_datasets.py tests/test_study_updates.py tests/test_published_overview.py tests/test_current_overview.py tests/test_independent_test_pipeline.py tests/test_potato_growth.py tests/test_relationship_graph_fixes.py tests/test_collection_safety_matrix.py -k "not test_batch_reader_preserves_checksum_rejection_in_real_rls_transaction"
python -m pytest -q tests/test_collection_timing_policy.py tests/test_collection_frequency_alignment.py
python -m pytest -q tests/test_cross_frequency_alignment.py tests/test_shared_readiness_performance.py::test_tomato_three_profiles_are_read_once_each_and_match_all_legacy_receipts tests/test_collection_timing_policy.py
python -m pytest -q tests/test_relationship_graph_fixes.py
```
