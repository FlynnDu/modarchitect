# v0.5.27

1. **架构分层、并发调度与日历查询性能**：消除 7 处模块循环依赖及 `contracts/` 反向导入；日历与表单元数据水化收敛为批量 O(1) 查询；派发队列表 `next_dispatch` 改为非嵌套事务级咨询锁并支持 `MODARCHITECT_WORKER_CAPACITY` 配置；`start_training` 终态短路及数据库侧筛选下推。
2. **马铃薯与番茄精选模板及迁移 `0035`**：交付 5 套马铃薯精选模板与 5 套番茄精选模板（现行模板 24 套，全部覆盖遥感气象、土肥、水热灌溉、生长曲线与红边/表型研究）；修复 `satellite-biomass-prediction` 参考文献错挂并将 6 套含静态土壤背景变量的模板默认方法升级为 `multivariate_linear_training@3`；退场与改版前模板完整归档至 `study-templates-archive-v7.json`，保留历史回读与原范围；新增日历推进复合索引 `ix_collection_calendar_study_kind_date`。
3. **微环境原位观测合项归档 `v3`（`2026-12-03.1`）及迁移 `0036`**：将同属样点仪器原位测定的 `canopy_environment`、`root_zone_temperature`、`substrate_water` 收敛为统一作业 `micro_environment`（27 类默认作业、190 项人工采集项、349 对准确映射 100% 闭合），新增带强制 RLS、不可变触发器与最小权限的物理结果表 `public.research_obs_micro_environment`，补充只读工种与农学规程索引 `collection-work-domains-v1.json`。
4. **业务直接实施支持 `harvest_date` 留空自动推导**：`DirectStudyStart.harvest_date` 改为可选（向后兼容放宽）；未填时严格依据 MLGrowth 品种登记的种植周期与 `sowing_date` 自动推导预计收获日期并与研究观察周期求交集，无登记周期时明确报错拒绝不猜测；同步修复 `direct-binding.js` 品种编号正则在 Chromium `/v` 模式下的校验异常。

设计与本地验收见[架构与性能优化验收](../coding/arch-perf-optimization-acceptance-20261203.md)及[精选模板与微环境归档 v3 验收](../coding/curated-templates-and-collection-v3-acceptance-20261203.md)。
