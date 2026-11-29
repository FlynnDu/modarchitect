# 组件与采集关系审核清单（2026-11-29）

输入组件与采集映射分别计数。当前379条关系已通过逐条规则冻结与录入质量测试，纳入随安装包交付的正式资格清单，覆盖29种作物、1219个作物与指标组合。各部署环境还须执行资格登记并核对API回读；30项未接通来源保留明确阻塞原因。完整清单及登记规则见 [采集目录执行资格](../docs/collection-qualification.md)。

## 工程验收结果

- 当前合格输入137项，对应349条人工关系和30条第三方关系；完整输入目录173项含历史、内部和未接通来源。
- PostgreSQL 18.4隔离库、低权限API身份：分批去重1475项通过；1项专用WSL海豚联验未启用，4项标记`provider_live`的旧调度/镜像联验未执行。前端211项通过。
- 25个模板 × 22种计算方式：477个适用组合实际训练、评价和复用预测通过，12个组合由输入合同拒绝、61个由模板关系拒绝；逐作物配置检查3366次。
- 马铃薯458、甜菜382、玉米382、番茄19个适用模板/方法组合分别实跑通过。以上采用模拟工程资料，不作为田间精度证据。
- 385项专项覆盖正式资格登记、全部准确关系及属性、值域/单位/缺值拒绝、批次原子性、业务账号无审批权，以及双指标任务拒绝漏填、补齐落库和封存数据集。
- 两组空库迁移测试使用不同数据库，升级/回退/重新升级通过；测试前置环境不共享迁移结果。

| 输入指标 | 准确键 | 分类 | 当前可验收映射数 | 关系结论 |
| --- | --- | --- | ---: | --- |
| 冠层覆盖度 | `sampling_indicator:canopy_cover@1.1.0` | manual | 12 | 当前合同逐行验收通过，正式执行清单已收录 |
| 叶面积指数 | `sampling_indicator:lai@1.1.0` | manual | 6 | 当前合同逐行验收通过，正式执行清单已收录 |
| 地上生物量 | `sampling_indicator:agb_kg_ha@1.1.0` | manual | 13 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块茎干物质 | `sampling_indicator:tuber_dm_kg_ha@1.1.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 地上生物量 | `sampling_indicator:agb_kg_ha@1.0.0` | manual | 0 | 历史准确版本保留，不作新采用 |
| 冠层覆盖度 | `sampling_indicator:canopy_cover@1.0.0` | manual | 0 | 历史准确版本保留，不作新采用 |
| 株高 | `sampling_indicator:height_cm@1.0.0` | manual | 9 | 当前合同逐行验收通过，正式执行清单已收录 |
| 叶面积指数 | `sampling_indicator:lai@1.0.0` | manual | 0 | 历史准确版本保留，不作新采用 |
| 块茎干物质 | `sampling_indicator:tuber_dm_kg_ha@1.0.0` | manual | 0 | 历史准确版本保留，不作新采用 |
| 根区温度（10 cm） | `sampling_indicator:root_zone_temperature_10cm@1.0.0` | manual | 29 | 当前合同逐行验收通过，正式执行清单已收录 |
| 冠层光合光子通量密度（PPFD） | `sampling_indicator:canopy_ppfd_observed@1.0.0` | manual | 29 | 当前合同逐行验收通过，正式执行清单已收录 |
| 冠层空气 CO₂ 浓度 | `sampling_indicator:canopy_air_co2_ppm@1.0.0` | manual | 4 | 当前合同逐行验收通过，正式执行清单已收录 |
| 基质体积含水率 | `sampling_indicator:substrate_water_content_observed@1.0.0` | manual | 4 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日灌溉深度 | `sampling_indicator:irrigation_depth_daily@1.0.0` | manual | 29 | 当前合同逐行验收通过，正式执行清单已收录 |
| 0–20 cm 土样硝态氮 | `sampling_indicator:soil_nitrate_n_0_20cm@1.0.0` | manual | 29 | 当前合同逐行验收通过，正式执行清单已收录 |
| 0–20 cm 土样 Olsen 有效磷 | `sampling_indicator:soil_olsen_p_0_20cm@1.0.0` | manual | 29 | 当前合同逐行验收通过，正式执行清单已收录 |
| 0–20 cm 土样交换性钾 | `sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0` | manual | 29 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根鲜重 | `sampling_indicator:storage_root_fresh_mass_kg@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根干重 | `sampling_indicator:storage_root_dry_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根样品鲜重 | `sampling_indicator:root_sample_fresh_mass_g@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根样品烘干重 | `sampling_indicator:root_sample_dry_mass_g@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根干物质质量分数 | `sampling_indicator:root_sample_dry_matter_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 可溶性固形物含量 | `sampling_indicator:soluble_solids_brix@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根数 | `sampling_indicator:storage_root_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根干物质质量分数 | `sampling_indicator:cassava_storage_root_dm_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根鲜产量 | `sampling_indicator:storage_root_yield_kg_ha@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 商品块根数 | `sampling_indicator:marketable_storage_root_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 非商品块根数 | `sampling_indicator:other_storage_root_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 商品块根鲜重 | `sampling_indicator:marketable_storage_root_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 非商品块根鲜重 | `sampling_indicator:other_storage_root_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块根干物质质量分数 | `sampling_indicator:storage_root_dry_matter_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块茎数 | `sampling_indicator:tuber_count@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块茎鲜重 | `sampling_indicator:tuber_fresh_mass_kg@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块茎干重 | `sampling_indicator:tuber_dry_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块茎样品鲜重 | `sampling_indicator:tuber_sample_fresh_mass_g@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 块茎样品烘干重 | `sampling_indicator:tuber_sample_dry_mass_g@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 根茎鲜重 | `sampling_indicator:rhizome_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 根茎干重 | `sampling_indicator:rhizome_dry_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 鳞茎横径 | `sampling_indicator:bulb_diameter_mm@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 鳞茎鲜重 | `sampling_indicator:bulb_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 叶片数 | `sampling_indicator:leaf_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 成熟荚果数 | `sampling_indicator:mature_pod_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 荚果干重 | `sampling_indicator:dry_pod_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽仁重 | `sampling_indicator:shelled_kernel_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 荚果产量 | `sampling_indicator:pod_yield_kg_ha@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 出仁率 | `sampling_indicator:shelling_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 有效穗密度 | `sampling_indicator:fertile_spikes_per_m2@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 每穗粒数 | `sampling_indicator:grains_per_spike@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 千粒重 | `sampling_indicator:thousand_grain_mass_g@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽粒含水质量分数 | `sampling_indicator:grain_moisture_fraction@1.0.0` | manual | 3 | 当前合同逐行验收通过，正式执行清单已收录 |
| 穗数 | `sampling_indicator:ear_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 穗位高 | `sampling_indicator:ear_height_cm@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 脱粒籽粒重 | `sampling_indicator:threshed_grain_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 有效穗数 | `sampling_indicator:fertile_panicle_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 每穗粒数 | `sampling_indicator:grains_per_panicle@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽粒充实率 | `sampling_indicator:filled_grain_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽粒重 | `sampling_indicator:grain_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 果序级次 | `sampling_indicator:raceme_order@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 蒴果数 | `sampling_indicator:capsule_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽实含水质量分数 | `sampling_indicator:seed_moisture_fraction@1.0.0` | manual | 4 | 当前合同逐行验收通过，正式执行清单已收录 |
| 脱壳或脱粒种子重 | `sampling_indicator:threshed_seed_mass_kg@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 商品鲜荚数 | `sampling_indicator:marketable_pod_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 商品鲜荚重 | `sampling_indicator:marketable_pod_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 荚长 | `sampling_indicator:pod_length_cm@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 每荚籽粒数 | `sampling_indicator:seeds_per_pod@1.0.0` | manual | 4 | 当前合同逐行验收通过，正式执行清单已收录 |
| 结荚数 | `sampling_indicator:pods_per_plant@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽粒鲜重 | `sampling_indicator:seed_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽粒干重 | `sampling_indicator:seed_dry_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 百粒重 | `sampling_indicator:hundred_seed_mass_g@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 成熟荚数 | `sampling_indicator:mature_pods_per_plant@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 角果数 | `sampling_indicator:silique_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 每角粒数 | `sampling_indicator:seeds_per_silique@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 千粒重 | `sampling_indicator:thousand_seed_mass_g@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 花盘直径 | `sampling_indicator:head_diameter_cm@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 瘦果充实率 | `sampling_indicator:filled_achene_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 脱盘瘦果重 | `sampling_indicator:threshed_achene_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 瘦果含水质量分数 | `sampling_indicator:achene_moisture_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 果枝数 | `sampling_indicator:fruiting_branch_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 棉铃数 | `sampling_indicator:boll_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 吐絮率 | `sampling_indicator:open_boll_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 籽棉重 | `sampling_indicator:seed_cotton_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 皮棉重 | `sampling_indicator:lint_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 主蔓长度 | `sampling_indicator:main_vine_length_cm@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 节位序号 | `sampling_indicator:node_position@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 果实纵径 | `sampling_indicator:fruit_length_cm@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 商品果数 | `sampling_indicator:marketable_fruit_count@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 商品果鲜重 | `sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 果穗数 | `sampling_indicator:fruit_truss_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 坐果数 | `sampling_indicator:fruit_set_count@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 果实数 | `sampling_indicator:fruit_count_per_plant@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 成熟果实鲜重 | `sampling_indicator:ripe_fruit_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 商品部位鲜重 | `sampling_indicator:marketable_leafy_crop_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 叶位序号 | `sampling_indicator:leaf_position@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 烤后叶重 | `sampling_indicator:cured_leaf_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 留茬高度 | `sampling_indicator:stubble_height_cm@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 刈割茎叶鲜重 | `sampling_indicator:cut_fresh_mass_kg@1.0.0` | manual | 3 | 当前合同逐行验收通过，正式执行清单已收录 |
| 刈割茎叶干重 | `sampling_indicator:cut_dry_mass_kg@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 茎叶干物质质量分数 | `sampling_indicator:forage_dry_matter_fraction@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 干物质产量 | `sampling_indicator:dry_matter_yield_kg_ha@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 药用器官鲜重 | `sampling_indicator:organ_fresh_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 药用器官干重 | `sampling_indicator:organ_dry_mass_kg@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 株高 | `research_variable:plant_height@1.0.0` | manual | 6 | 当前合同逐行验收通过，正式执行清单已收录 |
| 茎粗 | `research_variable:stem_diameter@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 节间长 | `research_variable:internode_length@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 叶片长度 | `research_variable:leaf_length@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 叶片宽度 | `research_variable:leaf_width@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 总叶面积 | `research_variable:plant_leaf_area@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 叶鲜重 | `research_variable:leaf_fresh_mass@1.0.0` | manual | 2 | 当前合同逐行验收通过，正式执行清单已收录 |
| 茎鲜重 | `research_variable:stem_fresh_mass@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 茎叶总鲜重 | `research_variable:stem_leaf_fresh_mass@1.0.0` | manual | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 空气温度 | `research_variable:greenhouse_air_temperature@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 空气相对湿度 | `research_variable:greenhouse_relative_humidity@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 光合有效辐射 | `research_variable:greenhouse_par@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 日净辐射 | `research_variable:greenhouse_net_radiation_daily@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 日地表热通量 | `research_variable:greenhouse_ground_heat_flux_daily@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 根区含水率 | `research_variable:greenhouse_root_zone_water_content@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 小时进液质量 | `research_variable:greenhouse_inflow_mass@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 小时排液质量 | `research_variable:greenhouse_drainage_mass@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 小时称重平台质量变化 | `research_variable:greenhouse_platform_mass_change@1.0.0` | iot_platform | 0 | 尚未登记供应商、设备、点位及同步通道。 |
| 商品果产量 | `research_variable:marketable_fruit_yield@1.0.0` | manual | 3 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日最低气温 | `variable_source:temperature_minimum_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日最高气温 | `variable_source:temperature_maximum_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日平均气温 | `variable_source:temperature_mean_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日降水量 | `variable_source:precipitation_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日太阳辐射 | `variable_source:solar_radiation_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 2米日风速 | `variable_source:wind_speed_2m_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日露点换算水汽压 | `variable_source:vapour_pressure_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤容重 | `variable_source:soil_bdod@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤阳离子交换量 | `variable_source:soil_cec@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤粗碎片体积分数 | `variable_source:soil_cfvo@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤黏粒含量 | `variable_source:soil_clay@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤pH（水提） | `variable_source:soil_phh2o@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤砂粒含量 | `variable_source:soil_sand@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤粉粒含量 | `variable_source:soil_silt@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤有机碳 | `variable_source:soil_soc@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤10kPa持水量 | `variable_source:soil_wv0010@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤33kPa持水量 | `variable_source:soil_wv0033@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤1500kPa持水量 | `variable_source:soil_wv1500@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 哨兵2红光反射率（B04） | `variable_source:sentinel2_red_reflectance@1.0.0` | third_party | 0 | 内部波段，不开放独立采集 |
| 哨兵2近红外反射率（B08） | `variable_source:sentinel2_nir_reflectance@1.0.0` | third_party | 0 | 内部波段，不开放独立采集 |
| 日均空气相对湿度 | `variable_source:relative_humidity_mean_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日最大水汽压亏缺（VPD） | `variable_source:vpd_maximum_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 天文日长 | `variable_source:daylight_duration_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 日参考蒸散量（ET₀） | `variable_source:reference_et0_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 0–7 cm 表土日均温 | `variable_source:soil_temperature_0_7cm_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 7–28 cm 日均土壤体积含水率 | `variable_source:soil_moisture_7_28cm_daily@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 归一化植被指数（NDVI） | `variable_source:sentinel2_ndvi_neighborhood@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 绿光归一化植被指数（GNDVI） | `variable_source:sentinel2_gndvi_neighborhood@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 土壤调节植被指数（SAVI） | `variable_source:sentinel2_savi_neighborhood@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 双波段增强植被指数（EVI2） | `variable_source:sentinel2_evi2_neighborhood@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 红边归一化植被指数（NDRE） | `variable_source:sentinel2_ndre_neighborhood@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| 归一化水分指数（NDMI） | `variable_source:sentinel2_ndmi_neighborhood@1.0.0` | third_party | 1 | 当前合同逐行验收通过，正式执行清单已收录 |
| NDVI 均值 | `research_variable:growth_report_ndvi_mean@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| NDVI 标准差 | `research_variable:growth_report_ndvi_stddev@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| NDVI 最小值 | `research_variable:growth_report_ndvi_min@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| NDVI 最大值 | `research_variable:growth_report_ndvi_max@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| GNDVI 均值 | `research_variable:growth_report_gndvi_mean@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| GNDVI 标准差 | `research_variable:growth_report_gndvi_stddev@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| GNDVI 最小值 | `research_variable:growth_report_gndvi_min@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| GNDVI 最大值 | `research_variable:growth_report_gndvi_max@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| NDRE 均值 | `research_variable:growth_report_ndre_mean@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| NDRE 标准差 | `research_variable:growth_report_ndre_stddev@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| NDRE 最小值 | `research_variable:growth_report_ndre_min@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| NDRE 最大值 | `research_variable:growth_report_ndre_max@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| LCI 均值 | `research_variable:growth_report_lci_mean@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| LCI 标准差 | `research_variable:growth_report_lci_stddev@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| LCI 最小值 | `research_variable:growth_report_lci_min@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| LCI 最大值 | `research_variable:growth_report_lci_max@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| OSAVI 均值 | `research_variable:growth_report_osavi_mean@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| OSAVI 标准差 | `research_variable:growth_report_osavi_stddev@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| OSAVI 最小值 | `research_variable:growth_report_osavi_min@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| OSAVI 最大值 | `research_variable:growth_report_osavi_max@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |
| 归一化植被指数（NDVI） | `research_variable:growth_point_ndvi@1.0.0` | platform_analysis | 0 | 尚未完成报告/影像范围、日期与授权取数绑定，不能作为已接通输入。 |

## 计算组件版本盘点

75个准确计算组件修订。下表仅列设计采用状态；真正执行仍依赖准确制品、原生输入、运行资源和本次数据就绪。普通研究与四类重点作物算法全链路验收另以测试记录为准。

| 计算组件 | 修订 | 设计采用 | 合同摘要 |
| --- | ---: | --- | --- |
| `logistic_growth_curve` | 1 | 历史保留 | `b85c94961badc2203f937a6759222b669ffbc58cae525859630c7524e443a507` |
| `logistic_growth_curve` | 2 | 历史保留 | `13513a0d28c51bd4683b4435d6324a7ba0785c9be54da7fe151d2102e3df27e1` |
| `logistic_growth_curve` | 3 | 历史保留 | `cea4471fde737c04e0ff5506a4cba78b40dba0c42c5b9e81d33b957254c993e6` |
| `logistic_growth_curve` | 4 | 当前可采用 | `3b3d6282585fbbffd04aedd63a1af3368406f43422fd62166d632874101ffcc6` |
| `multivariate_linear_regression` | 1 | 当前可采用 | `7fe9ac0014753f1d6e96c488bb1e3d24b62f02ff77ea11f673251266efac5f80` |
| `historical_logistic_forecast` | 1 | 当前可采用 | `1b1fb14cf32b448c3c40f0c8fee2a48d9cd3b2490cfa5ec00c7aead06675187d` |
| `research_forecast_feature_join` | 1 | 当前可采用 | `9fa07a371fc10e2ceaee345cdb200dd76fc06466d8076a286bdf7cb6c40726ab` |
| `historical_logistic_training` | 1 | 当前可采用 | `97b8c61152f919f11a34ff80899cba00fbaf7d3c75575b30f00c69d93d383882` |
| `historical_logistic_predict` | 1 | 当前可采用 | `8454e0260ffc1a90f22b31f4db80aedf3a6e7ff26aacf1a082470c70cb6b6fef` |
| `multivariate_linear_predict` | 1 | 当前可采用 | `646c598198b34053c42d10773a1ae54ab823e0694de5f59476cc3d0775c798c3` |
| `multivariate_linear_training` | 1 | 当前可采用 | `1f9b0d9d4396d5ca2817df712a8dbb1f57efc31f73d9277b2a18914c1fe4c4d8` |
| `research_descriptive_statistics` | 1 | 当前可采用 | `51dc3de0fb3688f8cbe9d0da660f866502436959caeede2f3bb439a4a4950c3a` |
| `convlstm` | 1 | 当前可采用 | `2264c166e0560d56ae1eb0111177c23985e4ae27fb98a7e6d8b8dc6cc48a3e52` |
| `gaussian_process` | 1 | 当前可采用 | `d3cb67e14bf20fedaf2c67133605ef574fb091c865474694796406a710b8884a` |
| `greenhouse_crop_et_daily_comparison` | 2 | 当前可采用 | `668619c640d52819e293fecb22c09b8e45c2644ba89874793f84cb38ee0a4aad` |
| `greenhouse_reference_et_daily` | 3 | 当前可采用 | `fdbab9a61aff6a9768a090c62b75039eaca57cce01d89ddb64cc1ccdcec45db5` |
| `greenhouse_weighing_water_balance` | 2 | 当前可采用 | `e4aeff500176666b5cbc369c92a4b829da3ea7726777bec85d1fa8d214f06342` |
| `lstm` | 1 | 当前可采用 | `84b920b48ffdf5ffbcb25fe80c2b0daba3a67e8cb320389a59f451e383e21437` |
| `random_forest` | 1 | 当前可采用 | `a0a900b157fc905f31b75518c458e054f62f1812fd58f1d14b2ad8c17d411242` |
| `survey_assessment` | 4 | 当前可采用 | `b9af410d0456b3677ec5e7fa01b207a47df87ff7656049c78a3ed2cd11e92c68` |
| `xgboost` | 1 | 当前可采用 | `c4f519bd491347754c5fe1ea29bb813d22fd8bf497d576924ecdd4109399be16` |
| `research_weather_conditions` | 1 | 当前可采用 | `3fd815624769d682e1735d839b40cb358059c7d76b50738435b08920f5fefed2` |
| `agronomic_indicator_analysis` | 1 | 当前可采用 | `a032202b9b83db0fb84165cf6eb39ac3976142cfec9bb2a5bc5d33e404001964` |
| `catalog_weather_conditions` | 1 | 当前可采用 | `8dd95a471376a0c9fccc495e349a48ba694f235ebbbd4d72dd7d948a292c962e` |
| `sentinel_ndvi_features` | 1 | 当前可采用 | `7de3e633cf99425df8483183278f3b19eec4dd0ff3915174fed2dff5b2942153` |
| `research_calendar_axis` | 1 | 当前可采用 | `f01fed85e7e7896b9ce0e8e22114455ba36c0339d34b63e87fa37972a70d0feb` |
| `random_forest_training` | 1 | 当前可采用 | `6617b156b6433a0fd94428b7323483f796d824f704845fae33f0b54d5eb31c19` |
| `random_forest_predict` | 1 | 当前可采用 | `ae4edd5f6d4a9bad5b44e4d3f9aef12d68303dbfcf7895ec0b7a8d57926fd125` |
| `xgboost_training` | 1 | 当前可采用 | `0f6b061c77f056963700a05ea8ceb7b455296c71973f91f54cce7c2b10cb65b4` |
| `xgboost_predict` | 1 | 当前可采用 | `bc36103d46651239c9a722c0b9f9ad08c677eb06a4349ba8f7ff802505100a1d` |
| `gaussian_process_training` | 1 | 当前可采用 | `5db72f8806f2cb77df42fef0a4bfe5a5464729d55e83a1475af61ec42ae04e32` |
| `gaussian_process_predict` | 1 | 当前可采用 | `79edad4b588e1251ac758bbbd8e567ddc85b90b95851095d8ce8c85f7d8ef09b` |
| `multivariate_linear_predict` | 2 | 当前可采用 | `4875136e687ee539f0c3734965e6f841ca199c878284f1a89e44a323b982967d` |
| `multivariate_linear_training` | 2 | 当前可采用 | `e84ad9d69ab610f5938203e881a0ded45117a24ad93f03f75640fcae6e926e3a` |
| `random_forest_training` | 2 | 当前可采用 | `a61697e1bbeda22ab9ea6b4415d50ff3398ff8169a3e0de8197f421303e0fe1a` |
| `random_forest_predict` | 2 | 当前可采用 | `1d727641fa46ac310c10243e29f6d7a2efab5a346bc1e4bbd067d09c66e28ad1` |
| `xgboost_training` | 2 | 当前可采用 | `250872c5a40be320b3ea8e4d39cc511f82974e942c5055e65806023dbd473e76` |
| `xgboost_predict` | 2 | 当前可采用 | `007b81fdf66eaa5e3f91fc9c562674432db366ef3d1137796bb1eae2e1059da6` |
| `gaussian_process_training` | 2 | 当前可采用 | `a947a94a7862ff6b976c78a7d6406c8d4a9fa1395ec47da5edc06529990b2277` |
| `gaussian_process_predict` | 2 | 当前可采用 | `3fdb5380708034a2db549a8f9ab24deccd5bc463e44d5ea235a9f0089ebf0eb8` |
| `gompertz_curve_training` | 1 | 当前可采用 | `f8199fae0b462a0bdae4a2eb726a2260b2dffdf1d6537dc96f0395743e41d3e5` |
| `gompertz_curve_predict` | 1 | 当前可采用 | `de7ad19cfc188dbc70e1459973eb76c26613af3a78038112ff3b847f5e336df9` |
| `richards_curve_training` | 1 | 当前可采用 | `5cfe72af03f5ed331a4b043365825ad5fb80e5cde2a1d39751d314adf6a497f2` |
| `richards_curve_predict` | 1 | 当前可采用 | `8110b64ebadfd6e77d1eab9de47c45bbec2b7c3b97045868a292bef39849c0a0` |
| `ridge_training` | 1 | 当前可采用 | `a35831f15e008b0a26bcffe3146e6e657b471a11688e27b9c04600e12a110cb9` |
| `ridge_predict` | 1 | 当前可采用 | `2ac446537eba4aa274dc43371f95230fdc839c284df59d9c704a36b898f58dd3` |
| `lasso_training` | 1 | 当前可采用 | `815beafe84fac440187ee45f9ad84cc661cd968927629f0e80119e1708f864b0` |
| `lasso_predict` | 1 | 当前可采用 | `b6de3d0d6fa5621d42b800c712709ff8f8bba5695052cd1c437387850574be15` |
| `elastic_net_training` | 1 | 当前可采用 | `28d6eaaa74a523a2e317ab601d2a08ec4f76da4a99b1ca903becf6b7b0f058b0` |
| `elastic_net_predict` | 1 | 当前可采用 | `62d74ebce8a0207a8ebddfe7ae2f8d1236551b93db009185902ec46ab4be349b` |
| `pls_training` | 1 | 当前可采用 | `13ceb653a8ba638ae6a3293ea960de56ee4d317a857457e0e33a898f35fec354` |
| `pls_predict` | 1 | 当前可采用 | `7fedef54e1801736d591eb3307d62fd14d362e0e7b9260389c3520aa0c86f89c` |
| `pcr_training` | 1 | 当前可采用 | `c28a87838e95c1cb6371431e99acc400fae9fadc6dee4d8b9251720a385840e2` |
| `pcr_predict` | 1 | 当前可采用 | `eaee82bef9b473d7e73988ee9f533c8cc8afafa17fc56ab427b7b83f6cb527cf` |
| `additive_spline_training` | 1 | 当前可采用 | `c1eacb2a071735471caba1b87aa3d29af39407ce2c14a8a55317c20dc8d8a68e` |
| `additive_spline_predict` | 1 | 当前可采用 | `c2eddff005f3dd45c6c759d5719b851070ea2c4817f6c09cdb43709a4902aa8a` |
| `svr_training` | 1 | 当前可采用 | `bfff68ccf87299255fd563f81697aefb1c227661358b4e1a5211f3d3e1a1b662` |
| `svr_predict` | 1 | 当前可采用 | `f3c8f70b1433b7e7bf05209df65de3dbead0f2ab23d644c96c1f698a20a72291` |
| `kernel_ridge_training` | 1 | 当前可采用 | `48bdc158cadadd1c4cec744e1f2410d8bc83ed9ac5aea5ba7977c70d05d9b05d` |
| `kernel_ridge_predict` | 1 | 当前可采用 | `a3ddfa082f38f39ca4363365d81fdc74b06f01b04bed8dfd5f36a0bbca6a06ef` |
| `knn_training` | 1 | 当前可采用 | `debb422b7e01de540bb26e739a86310106a500bf889ad93c9520d250b9fb2464` |
| `knn_predict` | 1 | 当前可采用 | `107339b4ee1f3797c644687e6c826208fe9cb709b65893e062e0bddb0c9d629f` |
| `extra_trees_training` | 1 | 当前可采用 | `1a7314c96325bb57612ad132dabdbdfdc6842fdc0dc42c1494b3d247b739d982` |
| `extra_trees_predict` | 1 | 当前可采用 | `21be1768f2c9d14b541749c1e1e75e40f65bbaa9e01a8d37a0ab1431765fdf62` |
| `gradient_boosting_training` | 1 | 当前可采用 | `62bf966d2b6685e5360a34f355e3c3f0f76880da843afcad28215853e6e7c20e` |
| `gradient_boosting_predict` | 1 | 当前可采用 | `c2ad99ca28c12b0ab60ac96fe758e5ff96bce85e29580ad0a645f237197c5145` |
| `hist_gradient_boosting_training` | 1 | 当前可采用 | `b0436eb860f4bbc0e4e89274f71702900927cf34f1368fbf11e4e4f92fb051d8` |
| `hist_gradient_boosting_predict` | 1 | 当前可采用 | `692308769c164aba9a7b57889b50c282d5507ef29903373d0d14aff09e72d369` |
| `lightgbm_training` | 1 | 当前可采用 | `1e4372047da09d277391615db3c4188e337e2e3a0031552a4e40eafdfa848850` |
| `lightgbm_predict` | 1 | 当前可采用 | `f32f3a5cd3283426cf1c709dbe2ba5899a4bda4e3d2e05dab23f34e76fb18c53` |
| `catboost_training` | 1 | 当前可采用 | `fe95e4f236ac5616eeca55c03834636d0ea8d4b3e191ff1074b90fe9de947bd2` |
| `catboost_predict` | 1 | 当前可采用 | `1e2cac5a1dcee039d9690d43b225f31054265503d64f16d28ae373883cde2b76` |
| `mlp_training` | 1 | 当前可采用 | `f15e3f858ca5f96b7033cfbc4cff28b38b2f056ca52892988bfc13fff4a5359c` |
| `mlp_predict` | 1 | 当前可采用 | `a804a6334312e26baeb3b151916dd67730fb0c29cf59155b2ec171177ab551ef` |
| `research_training_diagnostics` | 1 | 历史保留 | `f7ead707204ce196b7c258b22372dd226e17185f90c9f2b8d345b08c2d36c9c4` |
