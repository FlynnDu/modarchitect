# 采集作业归档逐项盘点

合同版本：`2026-12-02.1`。由公开分类输入和随包准确科学合同生成；不是生产准入批准或田间效果结论。

入口为 `scripts/build_collection_archives.py`，`--check` 可离线复核输出；公共构建不读取私有部署目录、数据库、账号或凭据。

## 总量与口径

111个人工准确键（107当前、4历史）；381条人工映射（349批准、32历史/未批准）；29作物；463既有字段（401观测、12派生、25证据、25配置）。53人工活动产生318个实际作物/活动项，另有3自动项和30批准字段；不生成53×29个空项。

## 科学依据与共同判据

作物限制指标和器官适用；表单描述准确字段/校验，采集项描述可独立安排的工作。工具、人员、日程或过程不同是拆分候选，准确样本、公式和质量闭包是不可割断的关系。

- S1：[ FAO 2008，植物营养分析实验室指南 ](https://www.fao.org/4/i0131e/i0131e.pdf)。

- S2：[ FAO 56，第8章土壤水量平衡 ](https://www.fao.org/4/X0490E/x0490e0e.htm)。

- S3：[ CIMMYT 2012，小麦表型田间指南 ](https://knowledgecenter.cimmyt.org/cgi-bin/koha/opac-MARCdetail.pl?biblionumber=48698)。

- S4：[ LI-COR，LAI-2200C测量理论 ](https://www.licor.com/support/LAI-2200C/topics/theory.html)。

- S5：[ LI-COR，瞬时PPFD记录与DLI ](https://www.licor.com/support/LI-180/topics/automated-logging.html)。


证据支持方法分类，不赋予固定人员、统一采样天数或跨作物资格。瞬时PPFD/CO₂/温度/基质水分不因全天可录入而任意时刻等价；日灌溉每值仍代表完整业务日。原始测定由准确规程负责，最终值协议不收集未选原始依赖。

## 53个活动的分合评价

| 活动 | 工作与工具场景 | 取样影响 | 成员code | 归档理由/闭包 | 依据 |
| --- | --- | --- | --- | --- | --- |
| aboveground_dry_biomass · 样方地上干物质测定 | 独立样方破坏性取样、干燥称量与面积口径 | destructive | ["agb_kg_ha"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| bulb_dimensions · 单株鳞茎尺寸测定 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["bulb_diameter_mm"] | 鳞茎单株尺寸与样方鳞茎鲜重对象不同；是否挖取由准确方法决定 | ["S3"] |
| bulb_fresh · 样方鳞茎采收称鲜 | 按准确器官和清选标准采收称鲜，保留实际样方和批次 | destructive | ["bulb_fresh_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| canopy_co2 · 冠层CO2测定 | 现场仪器测定，核对探头、布设和真实测量条件 | non_destructive | ["canopy_air_co2_ppm"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| canopy_cover · 冠层覆盖观测 | 现场观测，按准确规程使用测尺、图像或现场观测工具 | non_destructive | ["canopy_cover"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| canopy_ppfd · 冠层瞬时PPFD测定 | 现场仪器测定，核对探头、布设和真实测量条件 | non_destructive | ["canopy_ppfd_observed"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S5"] |
| cotton_ginning · 轧花后皮棉称重 | 与原籽棉准确批次关联的轧花后称量 | harvest_processing | ["lint_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| cotton_harvest · 籽棉采收称重 | 本批未轧花籽棉采收称量 | harvest | ["seed_cotton_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| cotton_plant_reproduction · 单株棉花果枝棉铃状态观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["fruiting_branch_count","boll_count","open_boll_fraction"] | 吐絮率需保持同株同批统计分母口径；与籽棉采收、轧花分别管理 | ["S3"] |
| ear_position · 单株穗位高观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["ear_height_cm"] | 属于穗位高度，不等于株高；以实际生育阶段与测量基准控制 | ["S3"] |
| forage_sample_chain · 同次刈割样本鲜干重与干物质结果 | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS | retain_exact_harvest_sample_and_subsample_pairing | ["stubble_height_cm","cut_fresh_mass_kg","cut_dry_mass_kg","forage_dry_matter_fraction","dry_matter_yield_kg_ha"] | dry_matter_yield_kg_ha depends on cut_fresh_mass_kg and same-sample dry_matter_fraction; preserve cut-date and botanical context | ["current_exact_method"] |
| fresh_pod_harvest · 商品鲜荚采收称重 | 明示商品标准下的完整鲜荚采收与称量 | harvest | ["marketable_pod_count","marketable_pod_fresh_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| fresh_seed_harvest · 鲜籽粒剥荚称重 | 鲜籽粒剥荚称量，不能作为完整鲜荚重 | harvest | ["seed_fresh_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| fruit_harvest · 样方果实批次采收称重 | 同一成熟/商品判据的本次果实采收称量 | harvest | ["marketable_fruit_count","marketable_fruit_fresh_mass_kg","ripe_fruit_fresh_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| fruit_period_yield · 明确统计期商品果产量登记 | 按准确统计期和面积记录产量；批次量、累计量不混用 | period_aggregation | ["marketable_fruit_yield"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| grain_count_mass · 百粒千粒质量测定 | 代表粒样计数称量，保持粒数与水分口径 | sample_handling | ["thousand_grain_mass_g","hundred_seed_mass_g","thousand_seed_mass_g"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| grain_filling · 籽粒充实率检测 | 同一粒样的充实判据与分母范围 | sample_handling | ["filled_grain_fraction","filled_achene_fraction"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| grain_mass_processing · 籽粒脱粒或干燥称重 | 准确批次脱粒/脱壳/干燥后的称量，保留实际状态 | harvest_processing | ["threshed_grain_mass_kg","grain_mass_kg","threshed_seed_mass_kg","threshed_achene_mass_kg","seed_dry_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| grain_moisture · 籽粒含水率检测 | 按同一水分口径与检定规程测定粒样水分 | sample_handling | ["grain_moisture_fraction","seed_moisture_fraction","achene_moisture_fraction"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| groundnut_pod_count · 样方花生成熟荚果计数 | 按准确成熟和取舍判据采收计数 | destructive | ["mature_pod_count"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| groundnut_processed_sample · 同批花生荚果干重脱壳与出仁结果 | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS | retain_exact_harvest_sample_and_subsample_pairing | ["dry_pod_mass_kg","pod_yield_kg_ha","shelled_kernel_mass_kg","shelling_fraction"] | shelling_fraction depends on same-batch dry_pod_mass_kg and shelled_kernel_mass_kg; pod_yield retains actual sampled area | ["current_exact_method"] |
| head_dimensions · 单株花盘尺寸观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["head_diameter_cm"] | 指定成熟期花盘与测量方向；不把花盘直径当成样方瘦果收获结果 | ["S3"] |
| irrigation_daily · 整地块日灌溉记录 | 完整业务日作业计量及实际面积换算，不能向各点复制 | not_a_sample_removal | ["irrigation_depth_daily"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S2"] |
| leaf_area_index · 叶面积指数测定 | 按实际采用的仪器或直接测量技术；不固定型号 | method_dependent | ["lai"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3","S4"] |
| leafy_harvest · 样方商品叶菜采收称鲜 | 先确认实际物种和商品器官，再按实际样方采收称鲜 | harvest | ["marketable_leafy_crop_fresh_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| location_height · 采样位置株高观测 | 现场观测，按准确规程使用测尺、图像或现场观测工具 | non_destructive | ["height_cm"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| medicinal_dry · 指定药用器官干燥称重 | 准确药用器官及批次按登记规程干燥称重 | destructive | ["organ_dry_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| medicinal_fresh · 指定药用器官采收称鲜 | 确认物种、药用器官和规程后的采收称鲜 | destructive | ["organ_fresh_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| plant_fresh_biomass · 单株茎叶鲜重测定 | 独立样株器官分离称鲜，按原规程区分茎、叶、总鲜重 | destructive | ["leaf_fresh_mass","stem_fresh_mass","stem_leaf_fresh_mass"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| plant_fruit_set · 单株果穗坐果观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["fruit_truss_count","fruit_set_count","fruit_count_per_plant"] | 各自计数对象与状态固定；坐果/果实数不是采收批次产量 | ["S3"] |
| plant_leaf_area · 单株总叶面积测定 | 直接叶面积测定，保持样株与叶片范围，破坏性依方法 | method_dependent | ["plant_leaf_area"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| plant_leaf_morphology · 固定样株叶位与叶片形态观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["leaf_length","leaf_width","leaf_count","leaf_position"] | 长度/宽度要对应同一指定叶；叶片数和叶位序号不能互相替代 | ["S3"] |
| plant_pod_count · 单株结荚结实状态观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["pods_per_plant","mature_pods_per_plant","silique_count"] | 豆荚/成熟荚/角果语义分开，遵从准确作物字段；不与选定单荚剖取籽粒合样 | ["S3"] |
| plant_stem_dimensions · 固定样株茎蔓尺寸观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["plant_height","stem_diameter","internode_length","main_vine_length_cm"] | 长度、直径和节间依各自规程；仅在同株与工具/频率安排相容时同作业，不强制共样 | ["S3"] |
| pod_seed_count · 单株指定荚籽粒测定 | 指定样株的准确穗、荚或果实，不能以同位置推定同器官 | subsample_extraction | ["seeds_per_pod","seeds_per_silique"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| quadrat_reproductive_count · 样方生殖器官计数 | 在实际样方按准确器官、生育阶段和有效面积计数 | method_dependent | ["fertile_spikes_per_m2","ear_count","fertile_panicle_count","capsule_count"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| raceme_order · 单株果序级次观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["raceme_order"] | 序次是单株发育结构记录，不是样方蒴果计数或籽粒测定 | ["S3"] |
| rhizome_dry · 药用根茎干燥称重 | 准确采收批次干燥称重，规程与原样本关系保持 | destructive | ["rhizome_dry_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| rhizome_fresh · 药用根茎采收称鲜 | 按准确器官和清选标准采收称鲜，保留实际样方和批次 | destructive | ["rhizome_fresh_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| root_harvest_sample · 同次储藏根采收分级与总样鲜干重 | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS | retain_exact_harvest_sample_and_subsample_pairing | ["storage_root_count","storage_root_fresh_mass_kg","storage_root_yield_kg_ha","marketable_storage_root_count","other_storage_root_count","marketable_storage_root_fresh_mass_kg","other_storage_root_fresh_mass_kg","storage_root_dry_mass_kg"] | sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| root_representative_sample · 同一储藏根代表样鲜干重与干物质比例 | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS | retain_exact_harvest_sample_and_subsample_pairing | ["root_sample_fresh_mass_g","root_sample_dry_mass_g","root_sample_dry_matter_fraction","cassava_storage_root_dm_fraction","storage_root_dry_matter_fraction"] | sugarbeet representative dry mass and dry-matter fraction depend on exact representative fresh mass; do not substitute total harvest dry mass | ["current_exact_method"] |
| root_soluble_solids · 储藏根根汁可溶性固形物检测 | 准确根汁样本与校准折光测量；°Bx不等同蔗糖纯度 | subsample_extraction | ["soluble_solids_brix"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| root_zone_temperature · 根区温度测定 | 现场仪器测定，核对探头、布设和真实测量条件 | probe_installation | ["root_zone_temperature_10cm"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| selected_fruit_dimensions · 单株指定荚果尺寸测定 | 指定样株的准确穗、荚或果实，不能以同位置推定同器官 | method_dependent | ["pod_length_cm","fruit_length_cm"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| soil_exchangeable_k · 土样交换性钾检测 | 按固定土层取土、样本标识和准确浸提检测规程 | soil_core_removal | ["soil_exchangeable_k_0_20cm"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S1"] |
| soil_nitrate · 土样硝态氮检测 | 按固定土层取土、样本标识和准确浸提检测规程 | soil_core_removal | ["soil_nitrate_n_0_20cm"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S1"] |
| soil_olsen_p · 土样Olsen有效磷检测 | 按固定土层取土、样本标识和准确浸提检测规程 | soil_core_removal | ["soil_olsen_p_0_20cm"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S1"] |
| spike_grain_count · 单株指定穗粒数测定 | 指定样株的准确穗、荚或果实，不能以同位置推定同器官 | subsample_extraction | ["grains_per_spike","grains_per_panicle"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| substrate_water · 基质含水率测定 | 现场仪器测定，核对探头、布设和真实测量条件 | probe_installation | ["substrate_water_content_observed"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["S3"] |
| tobacco_curing · 烟叶烤调后称重 | 原叶片与烤调批次关联后称量，不把处理日当采样日 | harvest_processing | ["cured_leaf_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| tuber_sample_chain · 同次块茎采收与代表样干物质结果 | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS | retain_exact_harvest_sample_and_subsample_pairing | ["tuber_count","tuber_fresh_mass_kg","tuber_sample_fresh_mass_g","tuber_sample_dry_mass_g","tuber_dm_kg_ha"] | tuber_dm_kg_ha requires whole-quadrat fresh mass, exact representative-sample fresh/dry masses and actual area; selected fresh/dry pair retains dry<=fresh | ["current_exact_method"] |
| tuber_total_dry_mass · 样方茎块茎总干重测定 | 全样干燥称重，不得以代表样干重替代 | destructive | ["tuber_dry_mass_kg"] | 保留准确作物、样本、方法；不默认固定人员与频率 | ["current_exact_method"] |
| vine_node_position · 单株主蔓节位观测 | 指定样株及部位的形态观测，量具和计数判据按方法 | method_dependent | ["node_position"] | 节位是有起始基准的序号，不是节间长度；保持目标节位语义 | ["S3"] |


## 111个人工准确指标逐项

| 准确键 | 名称/单位 | 尺度 | 适用作物 | 活动/历史 | 时间支持与过程 | 准确方法与分合评价 | 依据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| research_variable:internode_length@1.0.0 | 节间长 / cm | plant | ["cucumber"] | plant_stem_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 记录上、下节位及同一测量口径。 长度、直径和节间依各自规程；仅在同株与工具/频率安排相容时同作业，不强制共样 | ["S3"] |
| research_variable:leaf_fresh_mass@1.0.0 | 叶鲜重 / g_plant | plant | ["leafy_vegetable","tobacco"] | plant_fresh_biomass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 直接称量分离的叶片；记录采后时间。 按准确方法归入单株茎叶鲜重测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| research_variable:leaf_length@1.0.0 | 叶片长度 / cm | plant | ["leafy_vegetable","tobacco"] | plant_leaf_morphology | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 记录样株、叶位和叶片身份。 长度/宽度要对应同一指定叶；叶片数和叶位序号不能互相替代 | ["S3"] |
| research_variable:leaf_width@1.0.0 | 叶片宽度 / cm | plant | ["tobacco"] | plant_leaf_morphology | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 记录样株、叶位和最宽部位。 长度/宽度要对应同一指定叶；叶片数和叶位序号不能互相替代 | ["S3"] |
| research_variable:marketable_fruit_yield@1.0.0 | 商品果产量 / kg_m2 | quadrat | ["cucumber","tomato","watermelon"] | fruit_period_yield | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 直接称量合格果，固定商品等级、面积与统计期。 按准确方法归入明确统计期商品果产量登记；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| research_variable:plant_height@1.0.0 | 株高 / cm | plant | ["cotton","cowpea","fababean","mungbean","rice","soybean"] | plant_stem_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 固定样株，自基部到最高生长点；记录量测方法。 长度、直径和节间依各自规程；仅在同株与工具/频率安排相容时同作业，不强制共样 | ["S3"] |
| research_variable:plant_leaf_area@1.0.0 | 总叶面积 / cm2_plant | plant | ["tomato"] | plant_leaf_area | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 叶面积仪或直接量测；区别于投影覆盖和 LAI。 按准确方法归入单株总叶面积测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| research_variable:stem_diameter@1.0.0 | 茎粗 / mm | plant | ["tomato"] | plant_stem_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 固定测量节位和量具。 长度、直径和节间依各自规程；仅在同株与工具/频率安排相容时同作业，不强制共样 | ["S3"] |
| research_variable:stem_fresh_mass@1.0.0 | 茎鲜重 / g_plant | plant | ["tomato"] | plant_fresh_biomass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 直接称量茎；排除根、叶和果实。 按准确方法归入单株茎叶鲜重测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| research_variable:stem_leaf_fresh_mass@1.0.0 | 茎叶总鲜重 / g_plant | plant | ["tomato"] | plant_fresh_biomass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 直接称量茎叶或由同次两项直接称量相加。 按准确方法归入单株茎叶鲜重测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:achene_moisture_fraction@1.0.0 | 瘦果含水质量分数 / fraction | quadrat | ["sunflower"] | grain_moisture | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 采用同一鲜基口径测量带壳瘦果样本的水分比例。 按准确方法归入籽粒含水率检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:agb_kg_ha@1.0.0 | 地上生物量 / kg_ha | field_season | ["alfalfa","barley","forage","maize","melilotoides","potato","rapeseed","rice","soybean","sugarbeet","sunflower","sweetpotato","wheat"] | legacy_only | 保留准确历史版本的时间与尺度，不重新解释 | 地上部分干物质生物量，仅使用有效地面实测校准。 按准确方法归入历史准确尺度保留，不开放新归档；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:agb_kg_ha@1.1.0 | 地上生物量 / kg_ha | quadrat | ["alfalfa","barley","forage","maize","melilotoides","potato","rapeseed","rice","soybean","sugarbeet","sunflower","sweetpotato","wheat"] | aboveground_dry_biomass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按有面积记录的独立样方采样、干燥称量并换算为每公顷地上干物质，保留面积和称量证据。 按准确方法归入样方地上干物质测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:boll_count@1.0.0 | 棉铃数 / count | plant | ["cotton"] | cotton_plant_reproduction | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 对单株全部目标棉铃计数，记录发育阶段和保留判据。 吐絮率需保持同株同批统计分母口径；与籽棉采收、轧花分别管理 | ["S3"] |
| sampling_indicator:bulb_diameter_mm@1.0.0 | 鳞茎横径 / mm | plant | ["seed_onion"] | bulb_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按单株测量最大横向鳞茎直径，单位 mm。 鳞茎单株尺寸与样方鳞茎鲜重对象不同；是否挖取由准确方法决定 | ["S3"] |
| sampling_indicator:bulb_fresh_mass_kg@1.0.0 | 鳞茎鲜重 / kg | quadrat | ["seed_onion"] | bulb_fresh | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 称量该样方去掉外附泥土和非商品部分的鳞茎鲜重。 按准确方法归入样方鳞茎采收称鲜；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:canopy_air_co2_ppm@1.0.0 | 冠层空气 CO₂ 浓度 / ppm | point | ["cucumber","leafy_vegetable","tomato","watermelon"] | canopy_co2 | 仪器实测条件与时刻按方法；全天窗口不代表日内等价，日期协议不核验时刻 | 以校准的 CO₂ 仪器在冠层高度测量空气浓度，适用温室场景，记录时刻与测量位置。 按准确方法归入冠层CO2测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:canopy_cover@1.0.0 | 冠层覆盖度 / fraction | field_season | ["atractylodes","cassava","forage","groundnut","maize","medicinal_herb","melilotoides","potato","seed_onion","sugarbeet","sweetpotato","watermelon"] | legacy_only | 保留准确历史版本的时间与尺度，不重新解释 | 采样点绿色冠层覆盖地面的比例，作为现场诊断证据。 按准确方法归入历史准确尺度保留，不开放新归档；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:canopy_cover@1.1.0 | 冠层覆盖度 / fraction | point | ["atractylodes","cassava","forage","groundnut","maize","medicinal_herb","melilotoides","potato","seed_onion","sugarbeet","sweetpotato","watermelon"] | canopy_cover | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按固定采集点和测量范围记录绿色冠层覆盖地面的比例，保留观测范围及方法。 按准确方法归入冠层覆盖观测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:canopy_ppfd_observed@1.0.0 | 冠层光合光子通量密度（PPFD） / umol_m2_s | point | ["alfalfa","atractylodes","barley","cassava","castor","cotton","cowpea","cucumber","fababean","forage","groundnut","jerusalem_artichoke","leafy_vegetable","maize","medicinal_herb","melilotoides","mungbean","potato","rapeseed","rice","seed_onion","soybean","sugarbeet","sunflower","sweetpotato","tobacco","tomato","watermelon","wheat"] | canopy_ppfd | 仪器实测条件与时刻按方法；全天窗口不代表日内等价，日期协议不核验时刻 | 以量子传感器测量冠层上方瞬时 PPFD（400–700 nm），记录实测时刻、测量高度和仪器依据。 按准确方法归入冠层瞬时PPFD测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S5"] |
| sampling_indicator:capsule_count@1.0.0 | 蒴果数 / count | quadrat | ["castor"] | quadrat_reproductive_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按同一成熟和完整判据计数样方蒴果。 按准确方法归入样方生殖器官计数；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:cassava_storage_root_dm_fraction@1.0.0 | 块根干物质质量分数 / fraction | quadrat | ["cassava"] | root_representative_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 同一块根代表样干重与鲜重之比，鲜重为正，保留配对测量证据。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet representative dry mass and dry-matter fraction depend on exact representative fresh mass; do not substitute total harvest dry mass | ["current_exact_method"] |
| sampling_indicator:cured_leaf_mass_kg@1.0.0 | 烤后叶重 / kg | quadrat | ["tobacco"] | tobacco_curing | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按样方与烘烤批次回查叶片，称量烤调后的叶重。 按准确方法归入烟叶烤调后称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:cut_dry_mass_kg@1.0.0 | 刈割茎叶干重 / kg | quadrat | ["forage","melilotoides"] | forage_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 对同一刈割样方的目标茎叶按记录方法干燥后称量总干重。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。dry_matter_yield_kg_ha depends on cut_fresh_mass_kg and same-sample dry_matter_fraction; preserve cut-date and botanical context | ["current_exact_method"] |
| sampling_indicator:cut_fresh_mass_kg@1.0.0 | 刈割茎叶鲜重 / kg | quadrat | ["alfalfa","forage","melilotoides"] | forage_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 计量一次刈割的样方茎叶总鲜重，记录刈割期次和留茬口径。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。dry_matter_yield_kg_ha depends on cut_fresh_mass_kg and same-sample dry_matter_fraction; preserve cut-date and botanical context | ["current_exact_method"] |
| sampling_indicator:dry_matter_yield_kg_ha@1.0.0 | 干物质产量 / kg_ha | quadrat | ["alfalfa"] | forage_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 样方茎叶鲜重乘配对代表样干物质比例，除以实际样方面积后乘 10000；三项证据完整才可计算。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。dry_matter_yield_kg_ha depends on cut_fresh_mass_kg and same-sample dry_matter_fraction; preserve cut-date and botanical context | ["current_exact_method"] |
| sampling_indicator:dry_pod_mass_kg@1.0.0 | 荚果干重 / kg | quadrat | ["groundnut"] | groundnut_processed_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 带壳荚果按同一干燥规程称量，记录样方和干燥条件。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。shelling_fraction depends on same-batch dry_pod_mass_kg and shelled_kernel_mass_kg; pod_yield retains actual sampled area | ["current_exact_method"] |
| sampling_indicator:ear_count@1.0.0 | 穗数 / count | quadrat | ["maize"] | quadrat_reproductive_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 计数样方目标植株的穗，保留面积、生育阶段及取舍标准。 按准确方法归入样方生殖器官计数；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:ear_height_cm@1.0.0 | 穗位高 / cm | plant | ["maize"] | ear_position | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 测量地面至主穗着生部位的高度，以 cm 记录。 属于穗位高度，不等于株高；以实际生育阶段与测量基准控制 | ["S3"] |
| sampling_indicator:fertile_panicle_count@1.0.0 | 有效穗数 / count | quadrat | ["rice"] | quadrat_reproductive_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按相同结实判据计数样方中的有效稻穗。 按准确方法归入样方生殖器官计数；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:fertile_spikes_per_m2@1.0.0 | 有效穗密度 / count_m2 | quadrat | ["barley","wheat"] | quadrat_reproductive_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 计数实际样方内具有可育小花或籽粒的穗并按有效面积换算每平方米穗数，记录面积和生育阶段。 按准确方法归入样方生殖器官计数；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:filled_achene_fraction@1.0.0 | 瘦果充实率 / fraction | quadrat | ["sunflower"] | grain_filling | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 同一样方样本的充实瘦果数除以瘦果样本总数。 按准确方法归入籽粒充实率检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:filled_grain_fraction@1.0.0 | 籽粒充实率 / fraction | quadrat | ["rice"] | grain_filling | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 同一样方样品的充实粒数除以总粒数，保持同一充实判定标准。 按准确方法归入籽粒充实率检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:forage_dry_matter_fraction@1.0.0 | 茎叶干物质质量分数 / fraction | quadrat | ["alfalfa"] | forage_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 同一茎叶代表样干重除以鲜重，采用相同干燥规程。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。dry_matter_yield_kg_ha depends on cut_fresh_mass_kg and same-sample dry_matter_fraction; preserve cut-date and botanical context | ["current_exact_method"] |
| sampling_indicator:fruit_count_per_plant@1.0.0 | 果实数 / count | plant | ["watermelon"] | plant_fruit_set | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按固定坐果或采收判据计数单株果实，记录阶段。 各自计数对象与状态固定；坐果/果实数不是采收批次产量 | ["S3"] |
| sampling_indicator:fruit_length_cm@1.0.0 | 果实纵径 / cm | plant | ["cucumber"] | selected_fruit_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 测量单株指定果的纵长，注明分级和采收阶段。 按准确方法归入单株指定荚果尺寸测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:fruit_set_count@1.0.0 | 坐果数 / count | plant | ["tomato"] | plant_fruit_set | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按固定坐果判据计数本株已坐果数量，留存观察范围。 各自计数对象与状态固定；坐果/果实数不是采收批次产量 | ["S3"] |
| sampling_indicator:fruit_truss_count@1.0.0 | 果穗数 / count | plant | ["tomato"] | plant_fruit_set | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按固定果穗状态计数单株果穗，保留生育阶段。 各自计数对象与状态固定；坐果/果实数不是采收批次产量 | ["S3"] |
| sampling_indicator:fruiting_branch_count@1.0.0 | 果枝数 / count | plant | ["cotton"] | cotton_plant_reproduction | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按明确有效果枝判据计数单株果枝。 吐絮率需保持同株同批统计分母口径；与籽棉采收、轧花分别管理 | ["S3"] |
| sampling_indicator:grain_mass_kg@1.0.0 | 籽粒重 / kg | quadrat | ["rice"] | grain_mass_processing | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 脱粒后称量本样方稻谷质量，记录干燥状态及水分口径。 按准确方法归入籽粒脱粒或干燥称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:grain_moisture_fraction@1.0.0 | 籽粒含水质量分数 / fraction | quadrat | ["barley","maize","wheat"] | grain_moisture | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按鲜基记录籽粒水分，保持测定规程及水分口径。 按准确方法归入籽粒含水率检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:grains_per_panicle@1.0.0 | 每穗粒数 / count | plant | ["rice"] | spike_grain_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 单株取指定稻穗，计数已形成的稻粒（充实及瘪粒），未形成稻粒的空颖花另计。 按准确方法归入单株指定穗粒数测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:grains_per_spike@1.0.0 | 每穗粒数 / count | plant | ["barley","wheat"] | spike_grain_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 单株选定并登记一支代表穗，计数其籽粒，记录取样规程。 按准确方法归入单株指定穗粒数测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:head_diameter_cm@1.0.0 | 花盘直径 / cm | plant | ["sunflower"] | head_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 测量单株指定成熟期花盘的外径，保留测量方向。 指定成熟期花盘与测量方向；不把花盘直径当成样方瘦果收获结果 | ["S3"] |
| sampling_indicator:height_cm@1.0.0 | 株高 / cm | point | ["alfalfa","barley","cassava","castor","jerusalem_artichoke","maize","rapeseed","sunflower","wheat"] | location_height | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按标准采样方法测得的植株高度，仅使用有效地面实测校准。 按准确方法归入采样位置株高观测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:hundred_seed_mass_g@1.0.0 | 百粒重 / g | quadrat | ["mungbean","soybean"] | grain_count_mass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按代表粒样的计数称量换算百粒重量，保留样品水分口径。 按准确方法归入百粒千粒质量测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:irrigation_depth_daily@1.0.0 | 日灌溉深度 / mm | field_season | ["alfalfa","atractylodes","barley","cassava","castor","cotton","cowpea","cucumber","fababean","forage","groundnut","jerusalem_artichoke","leafy_vegetable","maize","medicinal_herb","melilotoides","mungbean","potato","rapeseed","rice","seed_onion","soybean","sugarbeet","sunflower","sweetpotato","tobacco","tomato","watermelon","wheat"] | irrigation_daily | 完整业务日总值；间隔不能改变每值代表的一日 | 记录地块完整业务日灌溉总量按实际灌溉面积换算的水深。仅有确认未灌溉时记零，每地块每天保留一个有效日总值。 按准确方法归入整地块日灌溉记录；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S2"] |
| sampling_indicator:lai@1.0.0 | 叶面积指数 / m2_m2 | field_season | ["maize","potato","rice","soybean","sugarbeet","wheat"] | legacy_only | 保留准确历史版本的时间与尺度，不重新解释 | 单位地表面积对应的单面绿色叶面积，仅使用有效地面实测校准。 按准确方法归入历史准确尺度保留，不开放新归档；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3","S4"] |
| sampling_indicator:lai@1.1.0 | 叶面积指数 / m2_m2 | point | ["maize","potato","rice","soybean","sugarbeet","wheat"] | leaf_area_index | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 在固定采集点测定单位地表面积对应的单面绿色叶面积，保留测定方式和地表范围。 按准确方法归入叶面积指数测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3","S4"] |
| sampling_indicator:leaf_count@1.0.0 | 叶片数 / count | plant | ["seed_onion"] | plant_leaf_morphology | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按规定叶龄和计数标准比较单株叶片数。 长度/宽度要对应同一指定叶；叶片数和叶位序号不能互相替代 | ["S3"] |
| sampling_indicator:leaf_position@1.0.0 | 叶位序号 / count | plant | ["tobacco"] | plant_leaf_morphology | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按固定叶位计数基准登记本株目标叶位，不视为叶片数。 长度/宽度要对应同一指定叶；叶片数和叶位序号不能互相替代 | ["S3"] |
| sampling_indicator:lint_mass_kg@1.0.0 | 皮棉重 / kg | quadrat | ["cotton"] | cotton_ginning | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 登记与该样方籽棉对应的加工批次并称量轧花后的纤维质量。 按准确方法归入轧花后皮棉称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:main_vine_length_cm@1.0.0 | 主蔓长度 / cm | plant | ["cucumber","sweetpotato"] | plant_stem_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 沿同一植株的主蔓，从基部量到生长点，注明生育阶段。 长度、直径和节间依各自规程；仅在同株与工具/频率安排相容时同作业，不强制共样 | ["S3"] |
| sampling_indicator:marketable_fruit_count@1.0.0 | 商品果数 / count | quadrat | ["cucumber","tomato"] | fruit_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按明示分级标准对本次采收的样方商品果计数。 按准确方法归入样方果实批次采收称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0 | 商品果鲜重 / kg | quadrat | ["cucumber","tomato"] | fruit_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按本次分级标准称量样方商品果，不合格果分开记录。 按准确方法归入样方果实批次采收称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:marketable_leafy_crop_fresh_mass_kg@1.0.0 | 商品部位鲜重 / kg | quadrat | ["leafy_vegetable"] | leafy_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 登记实际物种与商品器官，称量样方符合标准的商品可食部位鲜重。 按准确方法归入样方商品叶菜采收称鲜；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:marketable_pod_count@1.0.0 | 商品鲜荚数 / count | quadrat | ["cowpea"] | fresh_pod_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 在本采收批次按约定商品标准计数样方内商品鲜荚。 按准确方法归入商品鲜荚采收称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:marketable_pod_fresh_mass_kg@1.0.0 | 商品鲜荚重 / kg | quadrat | ["cowpea"] | fresh_pod_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按约定商品标准称量该样方本批采收鲜荚，包含食用荚壁。 按准确方法归入商品鲜荚采收称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:marketable_storage_root_count@1.0.0 | 商品块根数 / count | quadrat | ["sweetpotato"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 按明示的商品分级标准对本样方商品块根计数。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:marketable_storage_root_fresh_mass_kg@1.0.0 | 商品块根鲜重 / kg | quadrat | ["sweetpotato"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 按明示的分级标准将本样方商品块根去泥后称量，以 kg 记录。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:mature_pod_count@1.0.0 | 成熟荚果数 / count | quadrat | ["groundnut"] | groundnut_pod_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按成熟度规程计数该样方挖出的成熟荚果。 按准确方法归入样方花生成熟荚果计数；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:mature_pods_per_plant@1.0.0 | 成熟荚数 / count | plant | ["mungbean"] | plant_pod_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 对单株采用同一成熟标准，计数成熟豆荚。 豆荚/成熟荚/角果语义分开，遵从准确作物字段；不与选定单荚剖取籽粒合样 | ["S3"] |
| sampling_indicator:node_position@1.0.0 | 节位序号 / count | plant | ["cucumber"] | vine_node_position | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 在单株主蔓按固定起始节位登记目标节位。 节位是有起始基准的序号，不是节间长度；保持目标节位语义 | ["S3"] |
| sampling_indicator:open_boll_fraction@1.0.0 | 吐絮率 / fraction | plant | ["cotton"] | cotton_plant_reproduction | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 同一植株的吐絮棉铃数除以纳入统计的棉铃总数。 吐絮率需保持同株同批统计分母口径；与籽棉采收、轧花分别管理 | ["S3"] |
| sampling_indicator:organ_dry_mass_kg@1.0.0 | 药用器官干重 / kg | quadrat | ["medicinal_herb"] | medicinal_dry | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 保留物种、器官、干燥批次及规程，称量该样方同一器官的干重。 按准确方法归入指定药用器官干燥称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:organ_fresh_mass_kg@1.0.0 | 药用器官鲜重 / kg | quadrat | ["medicinal_herb"] | medicinal_fresh | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 先确认物种、药用器官和规程；仅称量该样方选定器官的鲜重。 按准确方法归入指定药用器官采收称鲜；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:other_storage_root_count@1.0.0 | 非商品块根数 / count | quadrat | ["sweetpotato"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 按同一分级标准对本样方非商品块根计数。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:other_storage_root_fresh_mass_kg@1.0.0 | 非商品块根鲜重 / kg | quadrat | ["sweetpotato"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 按同一分级标准将本样方非商品块根去泥后单独称量。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:pod_length_cm@1.0.0 | 荚长 / cm | plant | ["cowpea"] | selected_fruit_dimensions | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 测量单株指定成熟度豆荚的长度，按规程注明是否含荚柄。 按准确方法归入单株指定荚果尺寸测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:pod_yield_kg_ha@1.0.0 | 荚果产量 / kg_ha | quadrat | ["groundnut"] | groundnut_processed_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 按测定干燥状态的荚果重量 kg 除以实际样方面积 m²，再乘 10000。使用该批成品的实测干燥状态。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。shelling_fraction depends on same-batch dry_pod_mass_kg and shelled_kernel_mass_kg; pod_yield retains actual sampled area | ["current_exact_method"] |
| sampling_indicator:pods_per_plant@1.0.0 | 结荚数 / count | plant | ["fababean","soybean"] | plant_pod_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按固定成熟度或结实判据计数单株豆荚。 豆荚/成熟荚/角果语义分开，遵从准确作物字段；不与选定单荚剖取籽粒合样 | ["S3"] |
| sampling_indicator:raceme_order@1.0.0 | 果序级次 / count | plant | ["castor"] | raceme_order | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按主果序与分枝果序的确定规则记录单株级次。 序次是单株发育结构记录，不是样方蒴果计数或籽粒测定 | ["S3"] |
| sampling_indicator:rhizome_dry_mass_kg@1.0.0 | 根茎干重 / kg | quadrat | ["atractylodes"] | rhizome_dry | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 根茎按登记的干燥规程称量，记录批次和干燥条件。 按准确方法归入药用根茎干燥称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:rhizome_fresh_mass_kg@1.0.0 | 根茎鲜重 / kg | quadrat | ["atractylodes"] | rhizome_fresh | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按已登记物种和采收规程，清除泥土及非目标组织后称量样方药用根茎鲜重。 按准确方法归入药用根茎采收称鲜；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:ripe_fruit_fresh_mass_kg@1.0.0 | 成熟果实鲜重 / kg | quadrat | ["watermelon"] | fruit_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按明确成熟判据称量样方该批成熟果总鲜重。 按准确方法归入样方果实批次采收称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:root_sample_dry_mass_g@1.0.0 | 块根样品烘干重 / g | quadrat | ["sugarbeet"] | root_representative_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 将同编号甜菜储藏根代表样干燥至恒重后称量，单位 g，干重不大于同批鲜重。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet representative dry mass and dry-matter fraction depend on exact representative fresh mass; do not substitute total harvest dry mass | ["current_exact_method"] |
| sampling_indicator:root_sample_dry_matter_fraction@1.0.0 | 块根干物质质量分数 / fraction | quadrat | ["sugarbeet"] | root_representative_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 同编号代表样烘干重除以烘干前鲜重。仅在两次称重齐备且鲜重为正时生成，返回 0–1 比例。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet representative dry mass and dry-matter fraction depend on exact representative fresh mass; do not substitute total harvest dry mass | ["current_exact_method"] |
| sampling_indicator:root_sample_fresh_mass_g@1.0.0 | 块根样品鲜重 / g | quadrat | ["sugarbeet"] | root_representative_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 记录代表样编号，称量同一份甜菜储藏根代表样烘干前的鲜重，单位 g；质量须为正。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet representative dry mass and dry-matter fraction depend on exact representative fresh mass; do not substitute total harvest dry mass | ["current_exact_method"] |
| sampling_indicator:root_zone_temperature_10cm@1.0.0 | 根区温度（10 cm） / celsius | point | ["alfalfa","atractylodes","barley","cassava","castor","cotton","cowpea","cucumber","fababean","forage","groundnut","jerusalem_artichoke","leafy_vegetable","maize","medicinal_herb","melilotoides","mungbean","potato","rapeseed","rice","seed_onion","soybean","sugarbeet","sunflower","sweetpotato","tobacco","tomato","watermelon","wheat"] | root_zone_temperature | 仪器实测条件与时刻按方法；全天窗口不代表日内等价，日期协议不核验时刻 | 固定 10 cm 深度的实测根区温度，记录介质、点位、时刻和探头核查依据。 按准确方法归入根区温度测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:seed_cotton_mass_kg@1.0.0 | 籽棉重 / kg | quadrat | ["cotton"] | cotton_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 称量样方本批采收未轧花的籽棉重量。 按准确方法归入籽棉采收称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:seed_dry_mass_kg@1.0.0 | 籽粒干重 / kg | quadrat | ["fababean"] | grain_mass_processing | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 称量同一样方采收后按规程干燥的蚕豆去荚籽粒。 按准确方法归入籽粒脱粒或干燥称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:seed_fresh_mass_kg@1.0.0 | 籽粒鲜重 / kg | quadrat | ["fababean"] | fresh_seed_harvest | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 称量样方鲜蚕豆剥荚后的籽粒，保留采收阶段。 按准确方法归入鲜籽粒剥荚称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:seed_moisture_fraction@1.0.0 | 籽实含水质量分数 / fraction | quadrat | ["castor","mungbean","rapeseed","soybean"] | grain_moisture | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按鲜基记录籽实水分，保留同一整粒样本与检定规程。 按准确方法归入籽粒含水率检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:seeds_per_pod@1.0.0 | 每荚籽粒数 / count | plant | ["cowpea","fababean","mungbean","soybean"] | pod_seed_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 从指定单株取固定发育阶段的代表荚计数籽粒，保留可比取样方法。 按准确方法归入单株指定荚籽粒测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:seeds_per_silique@1.0.0 | 每角粒数 / count | plant | ["rapeseed"] | pod_seed_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 对单株选定的代表角果，记录籽粒计数。 按准确方法归入单株指定荚籽粒测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:shelled_kernel_mass_kg@1.0.0 | 籽仁重 / kg | quadrat | ["groundnut"] | groundnut_processed_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 样方荚果脱壳后称量籽仁，记录与荚果配对的批次和干燥条件。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。shelling_fraction depends on same-batch dry_pod_mass_kg and shelled_kernel_mass_kg; pod_yield retains actual sampled area | ["current_exact_method"] |
| sampling_indicator:shelling_fraction@1.0.0 | 出仁率 / fraction | quadrat | ["groundnut"] | groundnut_processed_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 对同批干燥荚果，脱壳籽仁质量除以带壳荚果质量，分母须为正，保留称重证据。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。shelling_fraction depends on same-batch dry_pod_mass_kg and shelled_kernel_mass_kg; pod_yield retains actual sampled area | ["current_exact_method"] |
| sampling_indicator:silique_count@1.0.0 | 角果数 / count | plant | ["rapeseed"] | plant_pod_count | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按固定成熟或结实标准计数单株角果。 豆荚/成熟荚/角果语义分开，遵从准确作物字段；不与选定单荚剖取籽粒合样 | ["S3"] |
| sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | 0–20 cm 土样交换性钾 / mg_kg | point | ["alfalfa","atractylodes","barley","cassava","castor","cotton","cowpea","cucumber","fababean","forage","groundnut","jerusalem_artichoke","leafy_vegetable","maize","medicinal_herb","melilotoides","mungbean","potato","rapeseed","rice","seed_onion","soybean","sugarbeet","sunflower","sweetpotato","tobacco","tomato","watermelon","wheat"] | soil_exchangeable_k | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 0–20 cm 样土，以中性乙酸铵浸提交换性钾，结果按干土质量计 K，保留化验依据。 按准确方法归入土样交换性钾检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S1"] |
| sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | 0–20 cm 土样硝态氮 / mg_kg | point | ["alfalfa","atractylodes","barley","cassava","castor","cotton","cowpea","cucumber","fababean","forage","groundnut","jerusalem_artichoke","leafy_vegetable","maize","medicinal_herb","melilotoides","mungbean","potato","rapeseed","rice","seed_onion","soybean","sugarbeet","sunflower","sweetpotato","tobacco","tomato","watermelon","wheat"] | soil_nitrate | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 0–20 cm 点位土样，2 mol/L KCl 浸提，结果按干土质量计 NO₃⁻-N，保留化验依据。 按准确方法归入土样硝态氮检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S1"] |
| sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | 0–20 cm 土样 Olsen 有效磷 / mg_kg | point | ["alfalfa","atractylodes","barley","cassava","castor","cotton","cowpea","cucumber","fababean","forage","groundnut","jerusalem_artichoke","leafy_vegetable","maize","medicinal_herb","melilotoides","mungbean","potato","rapeseed","rice","seed_onion","soybean","sugarbeet","sunflower","sweetpotato","tobacco","tomato","watermelon","wheat"] | soil_olsen_p | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 适用 Olsen 法的土壤，0–20 cm 取样、0.5 mol/L NaHCO₃ 浸提，按干土质量计 P。不同方法分别取样建档。 按准确方法归入土样Olsen有效磷检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S1"] |
| sampling_indicator:soluble_solids_brix@1.0.0 | 可溶性固形物含量 / brix | quadrat | ["sugarbeet"] | root_soluble_solids | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 用校准的折光仪测量同一样方储藏根样品的根汁，保留测量方法与样品证据。单位 °Bx，不替代蔗糖纯度检测。 按准确方法归入储藏根根汁可溶性固形物检测；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:storage_root_count@1.0.0 | 块根数 / count | quadrat | ["cassava"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 对定义样方内实际挖出的储藏根逐根计数，按固定清选规则记录。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:storage_root_dry_mass_kg@1.0.0 | 块根干重 / kg | quadrat | ["sugarbeet"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 同一样方全部采获的目标储藏根实际烘干至恒重后称量，以 kg 记录。代表样干重不能代填。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:storage_root_dry_matter_fraction@1.0.0 | 块根干物质质量分数 / fraction | quadrat | ["sweetpotato"] | root_representative_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 同一甘薯块根代表样烘干重除以鲜重，保留取样与称重证据。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet representative dry mass and dry-matter fraction depend on exact representative fresh mass; do not substitute total harvest dry mass | ["current_exact_method"] |
| sampling_indicator:storage_root_fresh_mass_kg@1.0.0 | 块根鲜重 / kg | quadrat | ["cassava","sugarbeet"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 同一样方采收的储藏根去泥、去除非目标组织后称量全部合格鲜根，以 kg 记录。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:storage_root_yield_kg_ha@1.0.0 | 块根鲜产量 / kg_ha | quadrat | ["cassava"] | root_harvest_sample | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 用本样方块根总鲜重 kg 除以有效面积 m²，再乘 10000。需同时有正的实际采样面积，经业务规程出具。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area | ["current_exact_method"] |
| sampling_indicator:stubble_height_cm@1.0.0 | 留茬高度 / cm | quadrat | ["alfalfa"] | forage_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 在样方内按明示的多点测量规程记录刈割后的留茬高度。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。dry_matter_yield_kg_ha depends on cut_fresh_mass_kg and same-sample dry_matter_fraction; preserve cut-date and botanical context | ["current_exact_method"] |
| sampling_indicator:substrate_water_content_observed@1.0.0 | 基质体积含水率 / fraction | point | ["cucumber","leafy_vegetable","tomato","watermelon"] | substrate_water | 仪器实测条件与时刻按方法；全天窗口不代表日内等价，日期协议不核验时刻 | 对同一基质和探头布设条件记录体积含水率，保留实测时刻、测量深度和仪器校准依据。 按准确方法归入基质含水率测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:thousand_grain_mass_g@1.0.0 | 千粒重 / g | quadrat | ["barley","wheat"] | grain_count_mass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按标准粒样计数称重并换算千粒重量，以 g 记录，同时保留籽粒水分口径。 按准确方法归入百粒千粒质量测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:thousand_seed_mass_g@1.0.0 | 千粒重 / g | quadrat | ["rapeseed"] | grain_count_mass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按油菜籽代表粒样计数称重，记录反映实测状态的水分口径。 按准确方法归入百粒千粒质量测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:threshed_achene_mass_kg@1.0.0 | 脱盘瘦果重 / kg | quadrat | ["sunflower"] | grain_mass_processing | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 称量样方花盘脱下的带壳瘦果，保留水分状态。 按准确方法归入籽粒脱粒或干燥称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:threshed_grain_mass_kg@1.0.0 | 脱粒籽粒重 / kg | quadrat | ["maize"] | grain_mass_processing | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 样方果穗脱粒后称重，保留水分与面积口径。 按准确方法归入籽粒脱粒或干燥称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:threshed_seed_mass_kg@1.0.0 | 脱壳或脱粒种子重 / kg | quadrat | ["castor","cowpea"] | grain_mass_processing | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 按种子用途称量该样方脱壳或脱粒的籽实，记录干燥状态，完整荚果重量单列。 按准确方法归入籽粒脱粒或干燥称重；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["S3"] |
| sampling_indicator:tuber_count@1.0.0 | 块茎数 / count | quadrat | ["jerusalem_artichoke","potato"] | tuber_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 对完整样方内采收的目标茎块茎逐个计数。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。tuber_dm_kg_ha requires whole-quadrat fresh mass, exact representative-sample fresh/dry masses and actual area; selected fresh/dry pair retains dry<=fresh | ["current_exact_method"] |
| sampling_indicator:tuber_dm_kg_ha@1.0.0 | 块茎干物质 / kg_ha | field_season | ["potato"] | legacy_only | 保留准确历史版本的时间与尺度，不重新解释 | 马铃薯块茎干物质，仅使用有效破坏性采样校准。 按准确方法归入历史准确尺度保留，不开放新归档；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:tuber_dm_kg_ha@1.1.0 | 块茎干物质 / kg_ha | quadrat | ["potato"] | tuber_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 按独立样方采收马铃薯块茎，记录实际采收面积、取样及干重，由原始记录换算为每公顷干物质。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。tuber_dm_kg_ha requires whole-quadrat fresh mass, exact representative-sample fresh/dry masses and actual area; selected fresh/dry pair retains dry<=fresh | ["current_exact_method"] |
| sampling_indicator:tuber_dry_mass_kg@1.0.0 | 块茎干重 / kg | quadrat | ["jerusalem_artichoke"] | tuber_total_dry_mass | 真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔 | 将本样方全部采获的块茎烘干至恒重，再称量总干重。 按准确方法归入样方茎块茎总干重测定；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。 | ["current_exact_method"] |
| sampling_indicator:tuber_fresh_mass_kg@1.0.0 | 块茎鲜重 / kg | quadrat | ["jerusalem_artichoke","potato"] | tuber_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 清除外附泥土后称量完整样方实际采收的茎块茎总鲜重。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。tuber_dm_kg_ha requires whole-quadrat fresh mass, exact representative-sample fresh/dry masses and actual area; selected fresh/dry pair retains dry<=fresh | ["current_exact_method"] |
| sampling_indicator:tuber_sample_dry_mass_g@1.0.0 | 块茎样品烘干重 / g | quadrat | ["potato"] | tuber_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 称量同一编号代表样烘干至恒重后的质量，以 g 记录。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。tuber_dm_kg_ha requires whole-quadrat fresh mass, exact representative-sample fresh/dry masses and actual area; selected fresh/dry pair retains dry<=fresh | ["current_exact_method"] |
| sampling_indicator:tuber_sample_fresh_mass_g@1.0.0 | 块茎样品鲜重 / g | quadrat | ["potato"] | tuber_sample_chain | 保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日 | 固定代表样编号，称量配对样品的烘干前鲜重，以 g 记录。 准确freeze_form依赖闭包要求同一样本链；不能仅因工具/人员不同拆断。tuber_dm_kg_ha requires whole-quadrat fresh mass, exact representative-sample fresh/dry masses and actual area; selected fresh/dry pair retains dry<=fresh | ["current_exact_method"] |


每项实际人员由企业授权和工作组织确定；本项采集人是最终提交负责人，不表示平台已实现取样/送检/检测交接。频率、窗口和阶段独立配置，持续天数不大于间隔；类别不内置固定农艺频率。


## 29作物的实际归档


### alfalfa（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 苜蓿 · 样方地上干物质测定 / manual_alfalfa_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 冠层瞬时PPFD测定 / manual_alfalfa_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 同次刈割样本鲜干重与干物质结果 / manual_alfalfa_forage_sample_chain | ["cut_fresh_mass_kg:quadrat","dry_matter_yield_kg_ha:quadrat","dry_matter_fraction:quadrat","stubble_height_cm:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 整地块日灌溉记录 / manual_alfalfa_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 采样位置株高观测 / manual_alfalfa_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 根区温度测定 / manual_alfalfa_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 土样交换性钾检测 / manual_alfalfa_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 土样硝态氮检测 / manual_alfalfa_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苜蓿 · 土样Olsen有效磷检测 / manual_alfalfa_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### atractylodes（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 苍术 · 冠层覆盖观测 / manual_atractylodes_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 冠层瞬时PPFD测定 / manual_atractylodes_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 整地块日灌溉记录 / manual_atractylodes_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 药用根茎干燥称重 / manual_atractylodes_rhizome_dry | ["rhizome_dry_mass_kg:quadrat"] | 准确采收批次干燥称重，规程与原样本关系保持；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 药用根茎采收称鲜 / manual_atractylodes_rhizome_fresh | ["rhizome_fresh_mass_kg:quadrat"] | 按准确器官和清选标准采收称鲜，保留实际样方和批次；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 根区温度测定 / manual_atractylodes_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 土样交换性钾检测 / manual_atractylodes_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 土样硝态氮检测 / manual_atractylodes_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 苍术 · 土样Olsen有效磷检测 / manual_atractylodes_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### barley（12个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 大麦 · 样方地上干物质测定 / manual_barley_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 冠层瞬时PPFD测定 / manual_barley_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 百粒千粒质量测定 / manual_barley_grain_count_mass | ["thousand_grain_mass_g:quadrat"] | 代表粒样计数称量，保持粒数与水分口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 籽粒含水率检测 / manual_barley_grain_moisture | ["grain_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 整地块日灌溉记录 / manual_barley_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 采样位置株高观测 / manual_barley_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 样方生殖器官计数 / manual_barley_quadrat_reproductive_count | ["fertile_spikes_per_m2:quadrat"] | 在实际样方按准确器官、生育阶段和有效面积计数；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 根区温度测定 / manual_barley_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 土样交换性钾检测 / manual_barley_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 土样硝态氮检测 / manual_barley_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 土样Olsen有效磷检测 / manual_barley_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大麦 · 单株指定穗粒数测定 / manual_barley_spike_grain_count | ["grains_per_spike:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### cassava（10个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 木薯 · 冠层覆盖观测 / manual_cassava_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 冠层瞬时PPFD测定 / manual_cassava_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 整地块日灌溉记录 / manual_cassava_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 采样位置株高观测 / manual_cassava_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 同次储藏根采收分级与总样鲜干重 / manual_cassava_root_harvest_sample | ["storage_root_count:quadrat","storage_root_fresh_mass_kg:quadrat","storage_root_yield_kg_ha:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 同一储藏根代表样鲜干重与干物质比例 / manual_cassava_root_representative_sample | ["dry_matter_fraction:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 根区温度测定 / manual_cassava_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 土样交换性钾检测 / manual_cassava_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 土样硝态氮检测 / manual_cassava_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 木薯 · 土样Olsen有效磷检测 / manual_cassava_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### castor（11个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 蓖麻 · 冠层瞬时PPFD测定 / manual_castor_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 籽粒脱粒或干燥称重 / manual_castor_grain_mass_processing | ["threshed_seed_mass_kg:quadrat"] | 准确批次脱粒/脱壳/干燥后的称量，保留实际状态；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 籽粒含水率检测 / manual_castor_grain_moisture | ["seed_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 整地块日灌溉记录 / manual_castor_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 采样位置株高观测 / manual_castor_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 样方生殖器官计数 / manual_castor_quadrat_reproductive_count | ["capsule_count:quadrat"] | 在实际样方按准确器官、生育阶段和有效面积计数；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 单株果序级次观测 / manual_castor_raceme_order | ["raceme_order:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 根区温度测定 / manual_castor_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 土样交换性钾检测 / manual_castor_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 土样硝态氮检测 / manual_castor_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蓖麻 · 土样Olsen有效磷检测 / manual_castor_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### cotton（10个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 棉花 · 冠层瞬时PPFD测定 / manual_cotton_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 轧花后皮棉称重 / manual_cotton_cotton_ginning | ["lint_mass_kg:quadrat"] | 与原籽棉准确批次关联的轧花后称量；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 籽棉采收称重 / manual_cotton_cotton_harvest | ["seed_cotton_mass_kg:quadrat"] | 本批未轧花籽棉采收称量；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 单株棉花果枝棉铃状态观测 / manual_cotton_cotton_plant_reproduction | ["boll_count:plant","fruiting_branch_count:plant","open_boll_fraction:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 整地块日灌溉记录 / manual_cotton_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 固定样株茎蔓尺寸观测 / manual_cotton_plant_stem_dimensions | ["plant_height:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 根区温度测定 / manual_cotton_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 土样交换性钾检测 / manual_cotton_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 土样硝态氮检测 / manual_cotton_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 棉花 · 土样Olsen有效磷检测 / manual_cotton_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### cowpea（11个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 豇豆 · 冠层瞬时PPFD测定 / manual_cowpea_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 商品鲜荚采收称重 / manual_cowpea_fresh_pod_harvest | ["marketable_pod_count:quadrat","marketable_pod_fresh_mass_kg:quadrat"] | 明示商品标准下的完整鲜荚采收与称量；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 籽粒脱粒或干燥称重 / manual_cowpea_grain_mass_processing | ["threshed_seed_mass_kg:quadrat"] | 准确批次脱粒/脱壳/干燥后的称量，保留实际状态；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 整地块日灌溉记录 / manual_cowpea_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 固定样株茎蔓尺寸观测 / manual_cowpea_plant_stem_dimensions | ["plant_height:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 单株指定荚籽粒测定 / manual_cowpea_pod_seed_count | ["seeds_per_pod:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 根区温度测定 / manual_cowpea_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 单株指定荚果尺寸测定 / manual_cowpea_selected_fruit_dimensions | ["pod_length_cm:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 土样交换性钾检测 / manual_cowpea_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 土样硝态氮检测 / manual_cowpea_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 豇豆 · 土样Olsen有效磷检测 / manual_cowpea_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### cucumber（13个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 黄瓜 · 冠层CO2测定 / manual_cucumber_canopy_co2 | ["canopy_air_co2_ppm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 冠层瞬时PPFD测定 / manual_cucumber_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 样方果实批次采收称重 / manual_cucumber_fruit_harvest | ["marketable_fruit_count:quadrat","marketable_fruit_fresh_mass_kg:quadrat"] | 同一成熟/商品判据的本次果实采收称量；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 明确统计期商品果产量登记 / manual_cucumber_fruit_period_yield | ["marketable_fruit_yield:quadrat"] | 按准确统计期和面积记录产量；批次量、累计量不混用；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 整地块日灌溉记录 / manual_cucumber_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 固定样株茎蔓尺寸观测 / manual_cucumber_plant_stem_dimensions | ["internode_length:plant","main_vine_length_cm:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 根区温度测定 / manual_cucumber_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 单株指定荚果尺寸测定 / manual_cucumber_selected_fruit_dimensions | ["fruit_length_cm:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 土样交换性钾检测 / manual_cucumber_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 土样硝态氮检测 / manual_cucumber_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 土样Olsen有效磷检测 / manual_cucumber_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 基质含水率测定 / manual_cucumber_substrate_water | ["substrate_water_content_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 黄瓜 · 单株主蔓节位观测 / manual_cucumber_vine_node_position | ["node_position:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### fababean（11个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 蚕豆 · 冠层瞬时PPFD测定 / manual_fababean_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 鲜籽粒剥荚称重 / manual_fababean_fresh_seed_harvest | ["seed_fresh_mass_kg:quadrat"] | 鲜籽粒剥荚称量，不能作为完整鲜荚重；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 籽粒脱粒或干燥称重 / manual_fababean_grain_mass_processing | ["seed_dry_mass_kg:quadrat"] | 准确批次脱粒/脱壳/干燥后的称量，保留实际状态；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 整地块日灌溉记录 / manual_fababean_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 单株结荚结实状态观测 / manual_fababean_plant_pod_count | ["pods_per_plant:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 固定样株茎蔓尺寸观测 / manual_fababean_plant_stem_dimensions | ["plant_height:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 单株指定荚籽粒测定 / manual_fababean_pod_seed_count | ["seeds_per_pod:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 根区温度测定 / manual_fababean_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 土样交换性钾检测 / manual_fababean_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 土样硝态氮检测 / manual_fababean_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 蚕豆 · 土样Olsen有效磷检测 / manual_fababean_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### forage（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 牧草 · 样方地上干物质测定 / manual_forage_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 冠层覆盖观测 / manual_forage_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 冠层瞬时PPFD测定 / manual_forage_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 同次刈割样本鲜干重与干物质结果 / manual_forage_forage_sample_chain | ["cut_dry_mass_kg:quadrat","cut_fresh_mass_kg:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 整地块日灌溉记录 / manual_forage_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 根区温度测定 / manual_forage_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 土样交换性钾检测 / manual_forage_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 土样硝态氮检测 / manual_forage_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 牧草 · 土样Olsen有效磷检测 / manual_forage_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### groundnut（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 花生 · 冠层覆盖观测 / manual_groundnut_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 冠层瞬时PPFD测定 / manual_groundnut_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 样方花生成熟荚果计数 / manual_groundnut_groundnut_pod_count | ["mature_pod_count:quadrat"] | 按准确成熟和取舍判据采收计数；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 同批花生荚果干重脱壳与出仁结果 / manual_groundnut_groundnut_processed_sample | ["dry_pod_mass_kg:quadrat","pod_yield_kg_ha:quadrat","shelled_kernel_mass_kg:quadrat","shelling_fraction:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 整地块日灌溉记录 / manual_groundnut_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 根区温度测定 / manual_groundnut_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 土样交换性钾检测 / manual_groundnut_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 土样硝态氮检测 / manual_groundnut_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 花生 · 土样Olsen有效磷检测 / manual_groundnut_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### jerusalem_artichoke（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 菊芋 · 冠层瞬时PPFD测定 / manual_jerusalem_artichoke_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 整地块日灌溉记录 / manual_jerusalem_artichoke_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 采样位置株高观测 / manual_jerusalem_artichoke_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 根区温度测定 / manual_jerusalem_artichoke_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 土样交换性钾检测 / manual_jerusalem_artichoke_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 土样硝态氮检测 / manual_jerusalem_artichoke_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 土样Olsen有效磷检测 / manual_jerusalem_artichoke_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 同次块茎采收与代表样干物质结果 / manual_jerusalem_artichoke_tuber_sample_chain | ["tuber_count:quadrat","tuber_fresh_mass_kg:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 菊芋 · 样方茎块茎总干重测定 / manual_jerusalem_artichoke_tuber_total_dry_mass | ["tuber_dry_mass_kg:quadrat"] | 全样干燥称重，不得以代表样干重替代；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### leafy_vegetable（11个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 小叶菜 · 冠层CO2测定 / manual_leafy_vegetable_canopy_co2 | ["canopy_air_co2_ppm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 冠层瞬时PPFD测定 / manual_leafy_vegetable_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 整地块日灌溉记录 / manual_leafy_vegetable_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 样方商品叶菜采收称鲜 / manual_leafy_vegetable_leafy_harvest | ["marketable_fresh_mass_kg:quadrat"] | 先确认实际物种和商品器官，再按实际样方采收称鲜；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 单株茎叶鲜重测定 / manual_leafy_vegetable_plant_fresh_biomass | ["leaf_fresh_mass:plant"] | 独立样株器官分离称鲜，按原规程区分茎、叶、总鲜重；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 固定样株叶位与叶片形态观测 / manual_leafy_vegetable_plant_leaf_morphology | ["leaf_length:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 根区温度测定 / manual_leafy_vegetable_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 土样交换性钾检测 / manual_leafy_vegetable_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 土样硝态氮检测 / manual_leafy_vegetable_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 土样Olsen有效磷检测 / manual_leafy_vegetable_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小叶菜 · 基质含水率测定 / manual_leafy_vegetable_substrate_water | ["substrate_water_content_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### maize（14个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 玉米 · 样方地上干物质测定 / manual_maize_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 冠层覆盖观测 / manual_maize_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 冠层瞬时PPFD测定 / manual_maize_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 单株穗位高观测 / manual_maize_ear_position | ["ear_height_cm:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 籽粒脱粒或干燥称重 / manual_maize_grain_mass_processing | ["threshed_grain_mass_kg:quadrat"] | 准确批次脱粒/脱壳/干燥后的称量，保留实际状态；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 籽粒含水率检测 / manual_maize_grain_moisture | ["grain_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 整地块日灌溉记录 / manual_maize_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 叶面积指数测定 / manual_maize_leaf_area_index | ["lai_point:point"] | 按实际采用的仪器或直接测量技术；不固定型号；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 采样位置株高观测 / manual_maize_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 样方生殖器官计数 / manual_maize_quadrat_reproductive_count | ["ear_count:quadrat"] | 在实际样方按准确器官、生育阶段和有效面积计数；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 根区温度测定 / manual_maize_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 土样交换性钾检测 / manual_maize_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 土样硝态氮检测 / manual_maize_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 玉米 · 土样Olsen有效磷检测 / manual_maize_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### medicinal_herb（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 中草药 · 冠层覆盖观测 / manual_medicinal_herb_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 冠层瞬时PPFD测定 / manual_medicinal_herb_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 整地块日灌溉记录 / manual_medicinal_herb_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 指定药用器官干燥称重 / manual_medicinal_herb_medicinal_dry | ["organ_dry_mass_kg:quadrat"] | 准确药用器官及批次按登记规程干燥称重；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 指定药用器官采收称鲜 / manual_medicinal_herb_medicinal_fresh | ["organ_fresh_mass_kg:quadrat"] | 确认物种、药用器官和规程后的采收称鲜；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 根区温度测定 / manual_medicinal_herb_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 土样交换性钾检测 / manual_medicinal_herb_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 土样硝态氮检测 / manual_medicinal_herb_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 中草药 · 土样Olsen有效磷检测 / manual_medicinal_herb_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### melilotoides（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 扁蓿豆 · 样方地上干物质测定 / manual_melilotoides_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 冠层覆盖观测 / manual_melilotoides_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 冠层瞬时PPFD测定 / manual_melilotoides_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 同次刈割样本鲜干重与干物质结果 / manual_melilotoides_forage_sample_chain | ["cut_dry_mass_kg:quadrat","cut_fresh_mass_kg:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 整地块日灌溉记录 / manual_melilotoides_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 根区温度测定 / manual_melilotoides_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 土样交换性钾检测 / manual_melilotoides_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 土样硝态氮检测 / manual_melilotoides_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 扁蓿豆 · 土样Olsen有效磷检测 / manual_melilotoides_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### mungbean（11个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 绿豆 · 冠层瞬时PPFD测定 / manual_mungbean_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 百粒千粒质量测定 / manual_mungbean_grain_count_mass | ["hundred_seed_mass_g:quadrat"] | 代表粒样计数称量，保持粒数与水分口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 籽粒含水率检测 / manual_mungbean_grain_moisture | ["seed_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 整地块日灌溉记录 / manual_mungbean_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 单株结荚结实状态观测 / manual_mungbean_plant_pod_count | ["mature_pods_per_plant:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 固定样株茎蔓尺寸观测 / manual_mungbean_plant_stem_dimensions | ["plant_height:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 单株指定荚籽粒测定 / manual_mungbean_pod_seed_count | ["seeds_per_pod:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 根区温度测定 / manual_mungbean_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 土样交换性钾检测 / manual_mungbean_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 土样硝态氮检测 / manual_mungbean_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 绿豆 · 土样Olsen有效磷检测 / manual_mungbean_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### potato（10个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 马铃薯 · 样方地上干物质测定 / manual_potato_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 冠层覆盖观测 / manual_potato_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 冠层瞬时PPFD测定 / manual_potato_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 整地块日灌溉记录 / manual_potato_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 叶面积指数测定 / manual_potato_leaf_area_index | ["lai_point:point"] | 按实际采用的仪器或直接测量技术；不固定型号；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 根区温度测定 / manual_potato_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 土样交换性钾检测 / manual_potato_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 土样硝态氮检测 / manual_potato_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 土样Olsen有效磷检测 / manual_potato_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 马铃薯 · 同次块茎采收与代表样干物质结果 / manual_potato_tuber_sample_chain | ["tuber_count:quadrat","tuber_dm_kg_ha_quadrat:quadrat","tuber_fresh_mass_kg:quadrat","tuber_sample_dry_mass_g:quadrat","tuber_sample_fresh_mass_g:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### rapeseed（12个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 油菜 · 样方地上干物质测定 / manual_rapeseed_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 冠层瞬时PPFD测定 / manual_rapeseed_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 百粒千粒质量测定 / manual_rapeseed_grain_count_mass | ["thousand_seed_mass_g:quadrat"] | 代表粒样计数称量，保持粒数与水分口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 籽粒含水率检测 / manual_rapeseed_grain_moisture | ["seed_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 整地块日灌溉记录 / manual_rapeseed_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 采样位置株高观测 / manual_rapeseed_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 单株结荚结实状态观测 / manual_rapeseed_plant_pod_count | ["silique_count:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 单株指定荚籽粒测定 / manual_rapeseed_pod_seed_count | ["seeds_per_silique:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 根区温度测定 / manual_rapeseed_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 土样交换性钾检测 / manual_rapeseed_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 土样硝态氮检测 / manual_rapeseed_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 油菜 · 土样Olsen有效磷检测 / manual_rapeseed_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### rice（13个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 水稻 · 样方地上干物质测定 / manual_rice_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 冠层瞬时PPFD测定 / manual_rice_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 籽粒充实率检测 / manual_rice_grain_filling | ["filled_grain_fraction:quadrat"] | 同一粒样的充实判据与分母范围；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 籽粒脱粒或干燥称重 / manual_rice_grain_mass_processing | ["grain_mass_kg:quadrat"] | 准确批次脱粒/脱壳/干燥后的称量，保留实际状态；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 整地块日灌溉记录 / manual_rice_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 叶面积指数测定 / manual_rice_leaf_area_index | ["lai_point:point"] | 按实际采用的仪器或直接测量技术；不固定型号；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 固定样株茎蔓尺寸观测 / manual_rice_plant_stem_dimensions | ["plant_height:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 样方生殖器官计数 / manual_rice_quadrat_reproductive_count | ["fertile_panicle_count:quadrat"] | 在实际样方按准确器官、生育阶段和有效面积计数；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 根区温度测定 / manual_rice_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 土样交换性钾检测 / manual_rice_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 土样硝态氮检测 / manual_rice_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 土样Olsen有效磷检测 / manual_rice_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 水稻 · 单株指定穗粒数测定 / manual_rice_spike_grain_count | ["grains_per_panicle:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### seed_onion（10个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 洋葱 · 单株鳞茎尺寸测定 / manual_seed_onion_bulb_dimensions | ["bulb_diameter_mm:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 样方鳞茎采收称鲜 / manual_seed_onion_bulb_fresh | ["bulb_fresh_mass_kg:quadrat"] | 按准确器官和清选标准采收称鲜，保留实际样方和批次；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 冠层覆盖观测 / manual_seed_onion_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 冠层瞬时PPFD测定 / manual_seed_onion_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 整地块日灌溉记录 / manual_seed_onion_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 固定样株叶位与叶片形态观测 / manual_seed_onion_plant_leaf_morphology | ["leaf_count:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 根区温度测定 / manual_seed_onion_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 土样交换性钾检测 / manual_seed_onion_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 土样硝态氮检测 / manual_seed_onion_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 洋葱 · 土样Olsen有效磷检测 / manual_seed_onion_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### soybean（13个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 大豆 · 样方地上干物质测定 / manual_soybean_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 冠层瞬时PPFD测定 / manual_soybean_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 百粒千粒质量测定 / manual_soybean_grain_count_mass | ["hundred_seed_mass_g:quadrat"] | 代表粒样计数称量，保持粒数与水分口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 籽粒含水率检测 / manual_soybean_grain_moisture | ["seed_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 整地块日灌溉记录 / manual_soybean_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 叶面积指数测定 / manual_soybean_leaf_area_index | ["lai_point:point"] | 按实际采用的仪器或直接测量技术；不固定型号；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 单株结荚结实状态观测 / manual_soybean_plant_pod_count | ["pods_per_plant:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 固定样株茎蔓尺寸观测 / manual_soybean_plant_stem_dimensions | ["plant_height:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 单株指定荚籽粒测定 / manual_soybean_pod_seed_count | ["seeds_per_pod:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 根区温度测定 / manual_soybean_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 土样交换性钾检测 / manual_soybean_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 土样硝态氮检测 / manual_soybean_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 大豆 · 土样Olsen有效磷检测 / manual_soybean_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### sugarbeet（12个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 甜菜 · 样方地上干物质测定 / manual_sugarbeet_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 冠层覆盖观测 / manual_sugarbeet_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 冠层瞬时PPFD测定 / manual_sugarbeet_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 整地块日灌溉记录 / manual_sugarbeet_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 叶面积指数测定 / manual_sugarbeet_leaf_area_index | ["lai_point:point"] | 按实际采用的仪器或直接测量技术；不固定型号；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 同次储藏根采收分级与总样鲜干重 / manual_sugarbeet_root_harvest_sample | ["storage_root_dry_mass_kg:quadrat","storage_root_fresh_mass_kg:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 同一储藏根代表样鲜干重与干物质比例 / manual_sugarbeet_root_representative_sample | ["root_sample_dry_mass_g:quadrat","root_sample_dry_matter_fraction:quadrat","root_sample_fresh_mass_g:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 储藏根根汁可溶性固形物检测 / manual_sugarbeet_root_soluble_solids | ["soluble_solids_brix:quadrat"] | 准确根汁样本与校准折光测量；°Bx不等同蔗糖纯度；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 根区温度测定 / manual_sugarbeet_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 土样交换性钾检测 / manual_sugarbeet_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 土样硝态氮检测 / manual_sugarbeet_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甜菜 · 土样Olsen有效磷检测 / manual_sugarbeet_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### sunflower（12个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 向日葵 · 样方地上干物质测定 / manual_sunflower_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 冠层瞬时PPFD测定 / manual_sunflower_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 籽粒充实率检测 / manual_sunflower_grain_filling | ["filled_achene_fraction:quadrat"] | 同一粒样的充实判据与分母范围；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 籽粒脱粒或干燥称重 / manual_sunflower_grain_mass_processing | ["threshed_achene_mass_kg:quadrat"] | 准确批次脱粒/脱壳/干燥后的称量，保留实际状态；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 籽粒含水率检测 / manual_sunflower_grain_moisture | ["achene_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 单株花盘尺寸观测 / manual_sunflower_head_dimensions | ["head_diameter_cm:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 整地块日灌溉记录 / manual_sunflower_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 采样位置株高观测 / manual_sunflower_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 根区温度测定 / manual_sunflower_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 土样交换性钾检测 / manual_sunflower_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 土样硝态氮检测 / manual_sunflower_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 向日葵 · 土样Olsen有效磷检测 / manual_sunflower_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### sweetpotato（11个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 甘薯 · 样方地上干物质测定 / manual_sweetpotato_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 冠层覆盖观测 / manual_sweetpotato_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 冠层瞬时PPFD测定 / manual_sweetpotato_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 整地块日灌溉记录 / manual_sweetpotato_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 固定样株茎蔓尺寸观测 / manual_sweetpotato_plant_stem_dimensions | ["main_vine_length_cm:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 同次储藏根采收分级与总样鲜干重 / manual_sweetpotato_root_harvest_sample | ["marketable_storage_root_count:quadrat","marketable_storage_root_fresh_mass_kg:quadrat","other_storage_root_count:quadrat","other_storage_root_fresh_mass_kg:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 同一储藏根代表样鲜干重与干物质比例 / manual_sweetpotato_root_representative_sample | ["storage_root_dry_matter_fraction:quadrat"] | 同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 根区温度测定 / manual_sweetpotato_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 土样交换性钾检测 / manual_sweetpotato_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 土样硝态氮检测 / manual_sweetpotato_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 甘薯 · 土样Olsen有效磷检测 / manual_sweetpotato_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### tobacco（9个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 烟草 · 冠层瞬时PPFD测定 / manual_tobacco_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 整地块日灌溉记录 / manual_tobacco_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 单株茎叶鲜重测定 / manual_tobacco_plant_fresh_biomass | ["leaf_fresh_mass:plant"] | 独立样株器官分离称鲜，按原规程区分茎、叶、总鲜重；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 固定样株叶位与叶片形态观测 / manual_tobacco_plant_leaf_morphology | ["leaf_length:plant","leaf_width:plant","leaf_position:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 根区温度测定 / manual_tobacco_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 土样交换性钾检测 / manual_tobacco_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 土样硝态氮检测 / manual_tobacco_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 土样Olsen有效磷检测 / manual_tobacco_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 烟草 · 烟叶烤调后称重 / manual_tobacco_tobacco_curing | ["cured_leaf_mass_kg:quadrat"] | 原叶片与烤调批次关联后称量，不把处理日当采样日；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### tomato（14个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 番茄 · 冠层CO2测定 / manual_tomato_canopy_co2 | ["canopy_air_co2_ppm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 冠层瞬时PPFD测定 / manual_tomato_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 样方果实批次采收称重 / manual_tomato_fruit_harvest | ["marketable_fruit_count:quadrat","marketable_fruit_fresh_mass_kg:quadrat"] | 同一成熟/商品判据的本次果实采收称量；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 明确统计期商品果产量登记 / manual_tomato_fruit_period_yield | ["marketable_fruit_yield:quadrat"] | 按准确统计期和面积记录产量；批次量、累计量不混用；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 整地块日灌溉记录 / manual_tomato_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 单株茎叶鲜重测定 / manual_tomato_plant_fresh_biomass | ["stem_fresh_mass:plant","stem_leaf_fresh_mass:plant"] | 独立样株器官分离称鲜，按原规程区分茎、叶、总鲜重；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 单株果穗坐果观测 / manual_tomato_plant_fruit_set | ["fruit_set_count:plant","fruit_truss_count:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 单株总叶面积测定 / manual_tomato_plant_leaf_area | ["plant_leaf_area:plant"] | 直接叶面积测定，保持样株与叶片范围，破坏性依方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 固定样株茎蔓尺寸观测 / manual_tomato_plant_stem_dimensions | ["stem_diameter:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 根区温度测定 / manual_tomato_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 土样交换性钾检测 / manual_tomato_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 土样硝态氮检测 / manual_tomato_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 土样Olsen有效磷检测 / manual_tomato_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 番茄 · 基质含水率测定 / manual_tomato_substrate_water | ["substrate_water_content_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### watermelon（12个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 西瓜 · 冠层CO2测定 / manual_watermelon_canopy_co2 | ["canopy_air_co2_ppm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 冠层覆盖观测 / manual_watermelon_canopy_cover | ["canopy_cover_point:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 冠层瞬时PPFD测定 / manual_watermelon_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 样方果实批次采收称重 / manual_watermelon_fruit_harvest | ["ripe_fruit_fresh_mass_kg:quadrat"] | 同一成熟/商品判据的本次果实采收称量；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 明确统计期商品果产量登记 / manual_watermelon_fruit_period_yield | ["marketable_fruit_yield:quadrat"] | 按准确统计期和面积记录产量；批次量、累计量不混用；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 整地块日灌溉记录 / manual_watermelon_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 单株果穗坐果观测 / manual_watermelon_plant_fruit_set | ["fruit_count_per_plant:plant"] | 指定样株及部位的形态观测，量具和计数判据按方法；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 根区温度测定 / manual_watermelon_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 土样交换性钾检测 / manual_watermelon_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 土样硝态氮检测 / manual_watermelon_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 土样Olsen有效磷检测 / manual_watermelon_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 西瓜 · 基质含水率测定 / manual_watermelon_substrate_water | ["substrate_water_content_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


### wheat（13个实际活动）

| 采集项 | 准确字段/尺度 | 过程与不应合并的条件 |
| --- | --- | --- |
| 小麦 · 样方地上干物质测定 / manual_wheat_aboveground_dry_biomass | ["agb_kg_ha_quadrat:quadrat"] | 独立样方破坏性取样、干燥称量与面积口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 冠层瞬时PPFD测定 / manual_wheat_canopy_ppfd | ["canopy_ppfd_observed:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 百粒千粒质量测定 / manual_wheat_grain_count_mass | ["thousand_grain_mass_g:quadrat"] | 代表粒样计数称量，保持粒数与水分口径；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 籽粒含水率检测 / manual_wheat_grain_moisture | ["grain_moisture_fraction:quadrat"] | 按同一水分口径与检定规程测定粒样水分；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 整地块日灌溉记录 / manual_wheat_irrigation_daily | ["irrigation_depth_daily:field_season"] | 完整业务日作业计量及实际面积换算，不能向各点复制；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 叶面积指数测定 / manual_wheat_leaf_area_index | ["lai_point:point"] | 按实际采用的仪器或直接测量技术；不固定型号；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 采样位置株高观测 / manual_wheat_location_height | ["height_cm:point"] | 现场观测，按准确规程使用测尺、图像或现场观测工具；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 样方生殖器官计数 / manual_wheat_quadrat_reproductive_count | ["fertile_spikes_per_m2:quadrat"] | 在实际样方按准确器官、生育阶段和有效面积计数；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 根区温度测定 / manual_wheat_root_zone_temperature | ["root_zone_temperature_10cm:point"] | 现场仪器测定，核对探头、布设和真实测量条件；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 土样交换性钾检测 / manual_wheat_soil_exchangeable_k | ["soil_exchangeable_k_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 土样硝态氮检测 / manual_wheat_soil_nitrate | ["soil_nitrate_n_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 土样Olsen有效磷检测 / manual_wheat_soil_olsen_p | ["soil_olsen_p_0_20cm:point"] | 按固定土层取土、样本标识和准确浸提检测规程；样本/日期/人员不同不合次，准确依赖闭包不拆断 |
| 小麦 · 单株指定穗粒数测定 / manual_wheat_spike_grain_count | ["grains_per_spike:plant"] | 指定样株的准确穗、荚或果实，不能以同位置推定同器官；样本/日期/人员不同不合次，准确依赖闭包不拆断 |


## 381条人工准确关系（含32条历史/未批准）

| 作物 | 准确键 | 旧项/表单 | 字段/尺度 | 状态 | 新归档或保留理由 |
| --- | --- | --- | --- | --- | --- |
| alfalfa | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| alfalfa | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| alfalfa | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| alfalfa | sampling_indicator:cut_fresh_mass_kg@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | cut_fresh_mass_kg:quadrat | approved | forage_sample_chain |
| alfalfa | sampling_indicator:dry_matter_yield_kg_ha@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | dry_matter_yield_kg_ha:quadrat | approved | forage_sample_chain |
| alfalfa | sampling_indicator:forage_dry_matter_fraction@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | dry_matter_fraction:quadrat | approved | forage_sample_chain |
| alfalfa | sampling_indicator:height_cm@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| alfalfa | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| alfalfa | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| alfalfa | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| alfalfa | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| alfalfa | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| alfalfa | sampling_indicator:stubble_height_cm@1.0.0 | manual_obs_alfalfa@2026-11-24.draft.1 / manual_obs_alfalfa@2026-11-25.draft.6 | stubble_height_cm:quadrat | approved | forage_sample_chain |
| atractylodes | sampling_indicator:canopy_cover@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| atractylodes | sampling_indicator:canopy_cover@1.1.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| atractylodes | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| atractylodes | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| atractylodes | sampling_indicator:rhizome_dry_mass_kg@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | rhizome_dry_mass_kg:quadrat | approved | rhizome_dry |
| atractylodes | sampling_indicator:rhizome_fresh_mass_kg@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | rhizome_fresh_mass_kg:quadrat | approved | rhizome_fresh |
| atractylodes | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| atractylodes | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| atractylodes | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| atractylodes | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_atractylodes@2026-11-24.draft.1 / manual_obs_atractylodes@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| barley | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| barley | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| barley | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| barley | sampling_indicator:fertile_spikes_per_m2@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | fertile_spikes_per_m2:quadrat | approved | quadrat_reproductive_count |
| barley | sampling_indicator:grain_moisture_fraction@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | grain_moisture_fraction:quadrat | approved | grain_moisture |
| barley | sampling_indicator:grains_per_spike@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | grains_per_spike:plant | approved | spike_grain_count |
| barley | sampling_indicator:height_cm@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| barley | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| barley | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| barley | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| barley | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| barley | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| barley | sampling_indicator:thousand_grain_mass_g@1.0.0 | manual_obs_barley@2026-11-24.draft.1 / manual_obs_barley@2026-11-25.draft.6 | thousand_grain_mass_g:quadrat | approved | grain_count_mass |
| cassava | sampling_indicator:canopy_cover@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| cassava | sampling_indicator:canopy_cover@1.1.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| cassava | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| cassava | sampling_indicator:cassava_storage_root_dm_fraction@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | dry_matter_fraction:quadrat | approved | root_representative_sample |
| cassava | sampling_indicator:height_cm@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| cassava | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| cassava | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| cassava | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| cassava | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| cassava | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| cassava | sampling_indicator:storage_root_count@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | storage_root_count:quadrat | approved | root_harvest_sample |
| cassava | sampling_indicator:storage_root_fresh_mass_kg@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | storage_root_fresh_mass_kg:quadrat | approved | root_harvest_sample |
| cassava | sampling_indicator:storage_root_yield_kg_ha@1.0.0 | manual_obs_cassava@2026-11-24.draft.1 / manual_obs_cassava@2026-11-25.draft.6 | storage_root_yield_kg_ha:quadrat | approved | root_harvest_sample |
| castor | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| castor | sampling_indicator:capsule_count@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | capsule_count:quadrat | approved | quadrat_reproductive_count |
| castor | sampling_indicator:height_cm@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| castor | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| castor | sampling_indicator:raceme_order@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | raceme_order:plant | approved | raceme_order |
| castor | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| castor | sampling_indicator:seed_moisture_fraction@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | seed_moisture_fraction:quadrat | approved | grain_moisture |
| castor | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| castor | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| castor | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| castor | sampling_indicator:threshed_seed_mass_kg@1.0.0 | manual_obs_castor@2026-11-24.draft.1 / manual_obs_castor@2026-11-25.draft.6 | threshed_seed_mass_kg:quadrat | approved | grain_mass_processing |
| cotton | research_variable:plant_height@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | plant_height:plant | approved | plant_stem_dimensions |
| cotton | sampling_indicator:boll_count@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | boll_count:plant | approved | cotton_plant_reproduction |
| cotton | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| cotton | sampling_indicator:fruiting_branch_count@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | fruiting_branch_count:plant | approved | cotton_plant_reproduction |
| cotton | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| cotton | sampling_indicator:lint_mass_kg@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | lint_mass_kg:quadrat | approved | cotton_ginning |
| cotton | sampling_indicator:open_boll_fraction@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | open_boll_fraction:plant | approved | cotton_plant_reproduction |
| cotton | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| cotton | sampling_indicator:seed_cotton_mass_kg@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | seed_cotton_mass_kg:quadrat | approved | cotton_harvest |
| cotton | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| cotton | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| cotton | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_cotton@2026-11-24.draft.1 / manual_obs_cotton@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| cowpea | research_variable:plant_height@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | plant_height:plant | approved | plant_stem_dimensions |
| cowpea | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| cowpea | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| cowpea | sampling_indicator:marketable_pod_count@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | marketable_pod_count:quadrat | approved | fresh_pod_harvest |
| cowpea | sampling_indicator:marketable_pod_fresh_mass_kg@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | marketable_pod_fresh_mass_kg:quadrat | approved | fresh_pod_harvest |
| cowpea | sampling_indicator:pod_length_cm@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | pod_length_cm:plant | approved | selected_fruit_dimensions |
| cowpea | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| cowpea | sampling_indicator:seeds_per_pod@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | seeds_per_pod:plant | approved | pod_seed_count |
| cowpea | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| cowpea | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| cowpea | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| cowpea | sampling_indicator:threshed_seed_mass_kg@1.0.0 | manual_obs_cowpea@2026-11-24.draft.1 / manual_obs_cowpea@2026-11-25.draft.6 | threshed_seed_mass_kg:quadrat | approved | grain_mass_processing |
| cucumber | research_variable:internode_length@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | internode_length:plant | approved | plant_stem_dimensions |
| cucumber | research_variable:marketable_fruit_yield@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | marketable_fruit_yield:quadrat | approved | fruit_period_yield |
| cucumber | sampling_indicator:canopy_air_co2_ppm@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | canopy_air_co2_ppm:point | approved | canopy_co2 |
| cucumber | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| cucumber | sampling_indicator:fruit_length_cm@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | fruit_length_cm:plant | approved | selected_fruit_dimensions |
| cucumber | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| cucumber | sampling_indicator:main_vine_length_cm@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | main_vine_length_cm:plant | approved | plant_stem_dimensions |
| cucumber | sampling_indicator:marketable_fruit_count@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | marketable_fruit_count:quadrat | approved | fruit_harvest |
| cucumber | sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | marketable_fruit_fresh_mass_kg:quadrat | approved | fruit_harvest |
| cucumber | sampling_indicator:node_position@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | node_position:plant | approved | vine_node_position |
| cucumber | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| cucumber | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| cucumber | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| cucumber | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| cucumber | sampling_indicator:substrate_water_content_observed@1.0.0 | manual_obs_cucumber@2026-11-24.draft.1 / manual_obs_cucumber@2026-11-25.draft.6 | substrate_water_content_observed:point | approved | substrate_water |
| fababean | research_variable:plant_height@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | plant_height:plant | approved | plant_stem_dimensions |
| fababean | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| fababean | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| fababean | sampling_indicator:pods_per_plant@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | pods_per_plant:plant | approved | plant_pod_count |
| fababean | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| fababean | sampling_indicator:seed_dry_mass_kg@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | seed_dry_mass_kg:quadrat | approved | grain_mass_processing |
| fababean | sampling_indicator:seed_fresh_mass_kg@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | seed_fresh_mass_kg:quadrat | approved | fresh_seed_harvest |
| fababean | sampling_indicator:seeds_per_pod@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | seeds_per_pod:plant | approved | pod_seed_count |
| fababean | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| fababean | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| fababean | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_fababean@2026-11-24.draft.1 / manual_obs_fababean@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| forage | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| forage | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| forage | sampling_indicator:canopy_cover@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| forage | sampling_indicator:canopy_cover@1.1.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| forage | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| forage | sampling_indicator:cut_dry_mass_kg@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | cut_dry_mass_kg:quadrat | approved | forage_sample_chain |
| forage | sampling_indicator:cut_fresh_mass_kg@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | cut_fresh_mass_kg:quadrat | approved | forage_sample_chain |
| forage | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| forage | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| forage | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| forage | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| forage | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_forage@2026-11-24.draft.1 / manual_obs_forage@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| groundnut | sampling_indicator:canopy_cover@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| groundnut | sampling_indicator:canopy_cover@1.1.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| groundnut | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| groundnut | sampling_indicator:dry_pod_mass_kg@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | dry_pod_mass_kg:quadrat | approved | groundnut_processed_sample |
| groundnut | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| groundnut | sampling_indicator:mature_pod_count@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | mature_pod_count:quadrat | approved | groundnut_pod_count |
| groundnut | sampling_indicator:pod_yield_kg_ha@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | pod_yield_kg_ha:quadrat | approved | groundnut_processed_sample |
| groundnut | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| groundnut | sampling_indicator:shelled_kernel_mass_kg@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | shelled_kernel_mass_kg:quadrat | approved | groundnut_processed_sample |
| groundnut | sampling_indicator:shelling_fraction@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | shelling_fraction:quadrat | approved | groundnut_processed_sample |
| groundnut | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| groundnut | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| groundnut | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_groundnut@2026-11-24.draft.1 / manual_obs_groundnut@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| jerusalem_artichoke | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| jerusalem_artichoke | sampling_indicator:height_cm@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| jerusalem_artichoke | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| jerusalem_artichoke | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| jerusalem_artichoke | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| jerusalem_artichoke | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| jerusalem_artichoke | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| jerusalem_artichoke | sampling_indicator:tuber_count@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | tuber_count:quadrat | approved | tuber_sample_chain |
| jerusalem_artichoke | sampling_indicator:tuber_dry_mass_kg@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | tuber_dry_mass_kg:quadrat | approved | tuber_total_dry_mass |
| jerusalem_artichoke | sampling_indicator:tuber_fresh_mass_kg@1.0.0 | manual_obs_jerusalem_artichoke@2026-11-24.draft.1 / manual_obs_jerusalem_artichoke@2026-11-25.draft.6 | tuber_fresh_mass_kg:quadrat | approved | tuber_sample_chain |
| leafy_vegetable | research_variable:leaf_fresh_mass@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | leaf_fresh_mass:plant | approved | plant_fresh_biomass |
| leafy_vegetable | research_variable:leaf_length@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | leaf_length:plant | approved | plant_leaf_morphology |
| leafy_vegetable | sampling_indicator:canopy_air_co2_ppm@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | canopy_air_co2_ppm:point | approved | canopy_co2 |
| leafy_vegetable | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| leafy_vegetable | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| leafy_vegetable | sampling_indicator:marketable_leafy_crop_fresh_mass_kg@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | marketable_fresh_mass_kg:quadrat | approved | leafy_harvest |
| leafy_vegetable | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| leafy_vegetable | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| leafy_vegetable | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| leafy_vegetable | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| leafy_vegetable | sampling_indicator:substrate_water_content_observed@1.0.0 | manual_obs_leafy_vegetable@2026-11-24.draft.1 / manual_obs_leafy_vegetable@2026-11-25.draft.6 | substrate_water_content_observed:point | approved | substrate_water |
| maize | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| maize | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| maize | sampling_indicator:canopy_cover@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| maize | sampling_indicator:canopy_cover@1.1.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| maize | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| maize | sampling_indicator:ear_count@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ear_count:quadrat | approved | quadrat_reproductive_count |
| maize | sampling_indicator:ear_height_cm@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | ear_height_cm:plant | approved | ear_position |
| maize | sampling_indicator:grain_moisture_fraction@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | grain_moisture_fraction:quadrat | approved | grain_moisture |
| maize | sampling_indicator:height_cm@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| maize | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| maize | sampling_indicator:lai@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | lai:field_season | in_review | 历史准确身份继续保留，不新执行 |
| maize | sampling_indicator:lai@1.1.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | lai_point:point | approved | leaf_area_index |
| maize | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| maize | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| maize | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| maize | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| maize | sampling_indicator:threshed_grain_mass_kg@1.0.0 | manual_obs_maize@2026-11-24.draft.1 / manual_obs_maize@2026-11-25.draft.6 | threshed_grain_mass_kg:quadrat | approved | grain_mass_processing |
| medicinal_herb | sampling_indicator:canopy_cover@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| medicinal_herb | sampling_indicator:canopy_cover@1.1.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| medicinal_herb | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| medicinal_herb | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| medicinal_herb | sampling_indicator:organ_dry_mass_kg@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | organ_dry_mass_kg:quadrat | approved | medicinal_dry |
| medicinal_herb | sampling_indicator:organ_fresh_mass_kg@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | organ_fresh_mass_kg:quadrat | approved | medicinal_fresh |
| medicinal_herb | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| medicinal_herb | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| medicinal_herb | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| medicinal_herb | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_medicinal_herb@2026-11-24.draft.1 / manual_obs_medicinal_herb@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| melilotoides | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| melilotoides | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| melilotoides | sampling_indicator:canopy_cover@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| melilotoides | sampling_indicator:canopy_cover@1.1.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| melilotoides | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| melilotoides | sampling_indicator:cut_dry_mass_kg@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | cut_dry_mass_kg:quadrat | approved | forage_sample_chain |
| melilotoides | sampling_indicator:cut_fresh_mass_kg@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | cut_fresh_mass_kg:quadrat | approved | forage_sample_chain |
| melilotoides | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| melilotoides | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| melilotoides | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| melilotoides | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| melilotoides | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_melilotoides@2026-11-24.draft.1 / manual_obs_melilotoides@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| mungbean | research_variable:plant_height@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | plant_height:plant | approved | plant_stem_dimensions |
| mungbean | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| mungbean | sampling_indicator:hundred_seed_mass_g@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | hundred_seed_mass_g:quadrat | approved | grain_count_mass |
| mungbean | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| mungbean | sampling_indicator:mature_pods_per_plant@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | mature_pods_per_plant:plant | approved | plant_pod_count |
| mungbean | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| mungbean | sampling_indicator:seed_moisture_fraction@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | seed_moisture_fraction:quadrat | approved | grain_moisture |
| mungbean | sampling_indicator:seeds_per_pod@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | seeds_per_pod:plant | approved | pod_seed_count |
| mungbean | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| mungbean | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| mungbean | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_mungbean@2026-11-24.draft.1 / manual_obs_mungbean@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| potato | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| potato | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| potato | sampling_indicator:canopy_cover@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| potato | sampling_indicator:canopy_cover@1.1.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| potato | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| potato | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| potato | sampling_indicator:lai@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | lai:field_season | in_review | 历史准确身份继续保留，不新执行 |
| potato | sampling_indicator:lai@1.1.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | lai_point:point | approved | leaf_area_index |
| potato | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| potato | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| potato | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| potato | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| potato | sampling_indicator:tuber_count@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | tuber_count:quadrat | approved | tuber_sample_chain |
| potato | sampling_indicator:tuber_dm_kg_ha@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | tuber_dm_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| potato | sampling_indicator:tuber_dm_kg_ha@1.1.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | tuber_dm_kg_ha_quadrat:quadrat | approved | tuber_sample_chain |
| potato | sampling_indicator:tuber_fresh_mass_kg@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | tuber_fresh_mass_kg:quadrat | approved | tuber_sample_chain |
| potato | sampling_indicator:tuber_sample_dry_mass_g@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | tuber_sample_dry_mass_g:quadrat | approved | tuber_sample_chain |
| potato | sampling_indicator:tuber_sample_fresh_mass_g@1.0.0 | manual_obs_potato@2026-11-24.draft.1 / manual_obs_potato@2026-11-25.draft.6 | tuber_sample_fresh_mass_g:quadrat | approved | tuber_sample_chain |
| rapeseed | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| rapeseed | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| rapeseed | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| rapeseed | sampling_indicator:height_cm@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| rapeseed | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| rapeseed | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| rapeseed | sampling_indicator:seed_moisture_fraction@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | seed_moisture_fraction:quadrat | approved | grain_moisture |
| rapeseed | sampling_indicator:seeds_per_silique@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | seeds_per_silique:plant | approved | pod_seed_count |
| rapeseed | sampling_indicator:silique_count@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | silique_count:plant | approved | plant_pod_count |
| rapeseed | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| rapeseed | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| rapeseed | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| rapeseed | sampling_indicator:thousand_seed_mass_g@1.0.0 | manual_obs_rapeseed@2026-11-24.draft.1 / manual_obs_rapeseed@2026-11-25.draft.6 | thousand_seed_mass_g:quadrat | approved | grain_count_mass |
| rice | research_variable:plant_height@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | plant_height:plant | approved | plant_stem_dimensions |
| rice | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| rice | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| rice | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| rice | sampling_indicator:fertile_panicle_count@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | fertile_panicle_count:quadrat | approved | quadrat_reproductive_count |
| rice | sampling_indicator:filled_grain_fraction@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | filled_grain_fraction:quadrat | approved | grain_filling |
| rice | sampling_indicator:grain_mass_kg@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | grain_mass_kg:quadrat | approved | grain_mass_processing |
| rice | sampling_indicator:grains_per_panicle@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | grains_per_panicle:plant | approved | spike_grain_count |
| rice | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| rice | sampling_indicator:lai@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | lai:field_season | in_review | 历史准确身份继续保留，不新执行 |
| rice | sampling_indicator:lai@1.1.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | lai_point:point | approved | leaf_area_index |
| rice | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| rice | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| rice | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| rice | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_rice@2026-11-24.draft.1 / manual_obs_rice@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| seed_onion | sampling_indicator:bulb_diameter_mm@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | bulb_diameter_mm:plant | approved | bulb_dimensions |
| seed_onion | sampling_indicator:bulb_fresh_mass_kg@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | bulb_fresh_mass_kg:quadrat | approved | bulb_fresh |
| seed_onion | sampling_indicator:canopy_cover@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| seed_onion | sampling_indicator:canopy_cover@1.1.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| seed_onion | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| seed_onion | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| seed_onion | sampling_indicator:leaf_count@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | leaf_count:plant | approved | plant_leaf_morphology |
| seed_onion | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| seed_onion | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| seed_onion | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| seed_onion | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_seed_onion@2026-11-24.draft.1 / manual_obs_seed_onion@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| soybean | research_variable:plant_height@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | plant_height:plant | approved | plant_stem_dimensions |
| soybean | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| soybean | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| soybean | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| soybean | sampling_indicator:hundred_seed_mass_g@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | hundred_seed_mass_g:quadrat | approved | grain_count_mass |
| soybean | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| soybean | sampling_indicator:lai@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | lai:field_season | in_review | 历史准确身份继续保留，不新执行 |
| soybean | sampling_indicator:lai@1.1.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | lai_point:point | approved | leaf_area_index |
| soybean | sampling_indicator:pods_per_plant@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | pods_per_plant:plant | approved | plant_pod_count |
| soybean | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| soybean | sampling_indicator:seed_moisture_fraction@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | seed_moisture_fraction:quadrat | approved | grain_moisture |
| soybean | sampling_indicator:seeds_per_pod@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | seeds_per_pod:plant | approved | pod_seed_count |
| soybean | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| soybean | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| soybean | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_soybean@2026-11-24.draft.1 / manual_obs_soybean@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| sugarbeet | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| sugarbeet | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| sugarbeet | sampling_indicator:canopy_cover@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| sugarbeet | sampling_indicator:canopy_cover@1.1.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| sugarbeet | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| sugarbeet | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| sugarbeet | sampling_indicator:lai@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | lai:field_season | in_review | 历史准确身份继续保留，不新执行 |
| sugarbeet | sampling_indicator:lai@1.1.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | lai_point:point | approved | leaf_area_index |
| sugarbeet | sampling_indicator:root_sample_dry_mass_g@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | root_sample_dry_mass_g:quadrat | approved | root_representative_sample |
| sugarbeet | sampling_indicator:root_sample_dry_matter_fraction@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | root_sample_dry_matter_fraction:quadrat | approved | root_representative_sample |
| sugarbeet | sampling_indicator:root_sample_fresh_mass_g@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | root_sample_fresh_mass_g:quadrat | approved | root_representative_sample |
| sugarbeet | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| sugarbeet | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| sugarbeet | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| sugarbeet | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| sugarbeet | sampling_indicator:soluble_solids_brix@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | soluble_solids_brix:quadrat | approved | root_soluble_solids |
| sugarbeet | sampling_indicator:storage_root_dry_mass_kg@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | storage_root_dry_mass_kg:quadrat | approved | root_harvest_sample |
| sugarbeet | sampling_indicator:storage_root_fresh_mass_kg@1.0.0 | manual_obs_sugarbeet@2026-11-24.draft.1 / manual_obs_sugarbeet@2026-11-25.draft.6 | storage_root_fresh_mass_kg:quadrat | approved | root_harvest_sample |
| sunflower | sampling_indicator:achene_moisture_fraction@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | achene_moisture_fraction:quadrat | approved | grain_moisture |
| sunflower | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| sunflower | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| sunflower | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| sunflower | sampling_indicator:filled_achene_fraction@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | filled_achene_fraction:quadrat | approved | grain_filling |
| sunflower | sampling_indicator:head_diameter_cm@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | head_diameter_cm:plant | approved | head_dimensions |
| sunflower | sampling_indicator:height_cm@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| sunflower | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| sunflower | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| sunflower | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| sunflower | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| sunflower | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| sunflower | sampling_indicator:threshed_achene_mass_kg@1.0.0 | manual_obs_sunflower@2026-11-24.draft.1 / manual_obs_sunflower@2026-11-25.draft.6 | threshed_achene_mass_kg:quadrat | approved | grain_mass_processing |
| sweetpotato | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| sweetpotato | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| sweetpotato | sampling_indicator:canopy_cover@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| sweetpotato | sampling_indicator:canopy_cover@1.1.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| sweetpotato | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| sweetpotato | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| sweetpotato | sampling_indicator:main_vine_length_cm@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | main_vine_length_cm:plant | approved | plant_stem_dimensions |
| sweetpotato | sampling_indicator:marketable_storage_root_count@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | marketable_storage_root_count:quadrat | approved | root_harvest_sample |
| sweetpotato | sampling_indicator:marketable_storage_root_fresh_mass_kg@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | marketable_storage_root_fresh_mass_kg:quadrat | approved | root_harvest_sample |
| sweetpotato | sampling_indicator:other_storage_root_count@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | other_storage_root_count:quadrat | approved | root_harvest_sample |
| sweetpotato | sampling_indicator:other_storage_root_fresh_mass_kg@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | other_storage_root_fresh_mass_kg:quadrat | approved | root_harvest_sample |
| sweetpotato | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| sweetpotato | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| sweetpotato | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| sweetpotato | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| sweetpotato | sampling_indicator:storage_root_dry_matter_fraction@1.0.0 | manual_obs_sweetpotato@2026-11-24.draft.1 / manual_obs_sweetpotato@2026-11-25.draft.6 | storage_root_dry_matter_fraction:quadrat | approved | root_representative_sample |
| tobacco | research_variable:leaf_fresh_mass@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | leaf_fresh_mass:plant | approved | plant_fresh_biomass |
| tobacco | research_variable:leaf_length@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | leaf_length:plant | approved | plant_leaf_morphology |
| tobacco | research_variable:leaf_width@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | leaf_width:plant | approved | plant_leaf_morphology |
| tobacco | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| tobacco | sampling_indicator:cured_leaf_mass_kg@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | cured_leaf_mass_kg:quadrat | approved | tobacco_curing |
| tobacco | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| tobacco | sampling_indicator:leaf_position@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | leaf_position:plant | approved | plant_leaf_morphology |
| tobacco | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| tobacco | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| tobacco | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| tobacco | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_tobacco@2026-11-24.draft.1 / manual_obs_tobacco@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| tomato | research_variable:marketable_fruit_yield@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | marketable_fruit_yield:quadrat | approved | fruit_period_yield |
| tomato | research_variable:plant_leaf_area@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | plant_leaf_area:plant | approved | plant_leaf_area |
| tomato | research_variable:stem_diameter@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | stem_diameter:plant | approved | plant_stem_dimensions |
| tomato | research_variable:stem_fresh_mass@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | stem_fresh_mass:plant | approved | plant_fresh_biomass |
| tomato | research_variable:stem_leaf_fresh_mass@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | stem_leaf_fresh_mass:plant | approved | plant_fresh_biomass |
| tomato | sampling_indicator:canopy_air_co2_ppm@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | canopy_air_co2_ppm:point | approved | canopy_co2 |
| tomato | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| tomato | sampling_indicator:fruit_set_count@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | fruit_set_count:plant | approved | plant_fruit_set |
| tomato | sampling_indicator:fruit_truss_count@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | fruit_truss_count:plant | approved | plant_fruit_set |
| tomato | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| tomato | sampling_indicator:marketable_fruit_count@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | marketable_fruit_count:quadrat | approved | fruit_harvest |
| tomato | sampling_indicator:marketable_fruit_fresh_mass_kg@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | marketable_fruit_fresh_mass_kg:quadrat | approved | fruit_harvest |
| tomato | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| tomato | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| tomato | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| tomato | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| tomato | sampling_indicator:substrate_water_content_observed@1.0.0 | manual_obs_tomato@2026-11-24.draft.1 / manual_obs_tomato@2026-11-25.draft.6 | substrate_water_content_observed:point | approved | substrate_water |
| watermelon | research_variable:marketable_fruit_yield@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | marketable_fruit_yield:quadrat | approved | fruit_period_yield |
| watermelon | sampling_indicator:canopy_air_co2_ppm@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | canopy_air_co2_ppm:point | approved | canopy_co2 |
| watermelon | sampling_indicator:canopy_cover@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | canopy_cover:field_season | in_review | 历史准确身份继续保留，不新执行 |
| watermelon | sampling_indicator:canopy_cover@1.1.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | canopy_cover_point:point | approved | canopy_cover |
| watermelon | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| watermelon | sampling_indicator:fruit_count_per_plant@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | fruit_count_per_plant:plant | approved | plant_fruit_set |
| watermelon | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| watermelon | sampling_indicator:ripe_fruit_fresh_mass_kg@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | ripe_fruit_fresh_mass_kg:quadrat | approved | fruit_harvest |
| watermelon | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| watermelon | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| watermelon | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| watermelon | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| watermelon | sampling_indicator:substrate_water_content_observed@1.0.0 | manual_obs_watermelon@2026-11-24.draft.1 / manual_obs_watermelon@2026-11-25.draft.6 | substrate_water_content_observed:point | approved | substrate_water |
| wheat | sampling_indicator:agb_kg_ha@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | agb_kg_ha:field_season | in_review | 历史准确身份继续保留，不新执行 |
| wheat | sampling_indicator:agb_kg_ha@1.1.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | agb_kg_ha_quadrat:quadrat | approved | aboveground_dry_biomass |
| wheat | sampling_indicator:canopy_ppfd_observed@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | canopy_ppfd_observed:point | approved | canopy_ppfd |
| wheat | sampling_indicator:fertile_spikes_per_m2@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | fertile_spikes_per_m2:quadrat | approved | quadrat_reproductive_count |
| wheat | sampling_indicator:grain_moisture_fraction@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | grain_moisture_fraction:quadrat | approved | grain_moisture |
| wheat | sampling_indicator:grains_per_spike@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | grains_per_spike:plant | approved | spike_grain_count |
| wheat | sampling_indicator:height_cm@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | height_cm:point | approved | location_height |
| wheat | sampling_indicator:irrigation_depth_daily@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | irrigation_depth_daily:field_season | approved | irrigation_daily |
| wheat | sampling_indicator:lai@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | lai:field_season | in_review | 历史准确身份继续保留，不新执行 |
| wheat | sampling_indicator:lai@1.1.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | lai_point:point | approved | leaf_area_index |
| wheat | sampling_indicator:root_zone_temperature_10cm@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | root_zone_temperature_10cm:point | approved | root_zone_temperature |
| wheat | sampling_indicator:soil_exchangeable_k_0_20cm@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | soil_exchangeable_k_0_20cm:point | approved | soil_exchangeable_k |
| wheat | sampling_indicator:soil_nitrate_n_0_20cm@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | soil_nitrate_n_0_20cm:point | approved | soil_nitrate |
| wheat | sampling_indicator:soil_olsen_p_0_20cm@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | soil_olsen_p_0_20cm:point | approved | soil_olsen_p |
| wheat | sampling_indicator:thousand_grain_mass_g@1.0.0 | manual_obs_wheat@2026-11-24.draft.1 / manual_obs_wheat@2026-11-25.draft.6 | thousand_grain_mass_g:quadrat | approved | grain_count_mass |


## 32条自动准确关系（30批准，2内部/未采用）

| 原采集项 | 准确指标 | 来源/字段 | 尺度 | 时间支持 | 当前采用 | 边界 |
| --- | --- | --- | --- | --- | --- | --- |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_evi2_neighborhood@1.0.0 | sentinelhub_s2_l2a_neighborhood_evi2 / sentinel2_evi2_neighborhood | field_season | scene_observation | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_gndvi_neighborhood@1.0.0 | sentinelhub_s2_l2a_neighborhood_gndvi / sentinel2_gndvi_neighborhood | field_season | scene_observation | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_ndmi_neighborhood@1.0.0 | sentinelhub_s2_l2a_neighborhood_ndmi / sentinel2_ndmi_neighborhood | field_season | scene_observation | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_ndre_neighborhood@1.0.0 | sentinelhub_s2_l2a_neighborhood_ndre / sentinel2_ndre_neighborhood | field_season | scene_observation | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_ndvi_neighborhood@1.0.0 | sentinelhub_s2_l2a_neighborhood_ndvi / sentinel2_ndvi_neighborhood | field_season | scene_observation | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_nir_reflectance@1.0.0 | sentinelhub_sentinel2_nir_reflectance / sentinel2_nir_reflectance | field_season | scene_observation | 不开放 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_red_reflectance@1.0.0 | sentinelhub_sentinel2_red_reflectance / sentinel2_red_reflectance | field_season | scene_observation | 不开放 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_satellite@2026-11-24.draft.1 | variable_source:sentinel2_savi_neighborhood@1.0.0 | sentinelhub_s2_l2a_neighborhood_savi / sentinel2_savi_neighborhood | field_season | scene_observation | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_bdod@1.0.0 | soilgrids_reference_soil_bdod / soil_bdod | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_cec@1.0.0 | soilgrids_reference_soil_cec / soil_cec | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_cfvo@1.0.0 | soilgrids_reference_soil_cfvo / soil_cfvo | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_clay@1.0.0 | soilgrids_reference_soil_clay / soil_clay | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_phh2o@1.0.0 | soilgrids_reference_soil_phh2o / soil_phh2o | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_sand@1.0.0 | soilgrids_reference_soil_sand / soil_sand | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_silt@1.0.0 | soilgrids_reference_soil_silt / soil_silt | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_soc@1.0.0 | soilgrids_reference_soil_soc / soil_soc | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_wv0010@1.0.0 | soilgrids_reference_soil_wv0010 / soil_wv0010 | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_wv0033@1.0.0 | soilgrids_reference_soil_wv0033 / soil_wv0033 | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_soil@2026-11-24.draft.1 | variable_source:soil_wv1500@1.0.0 | soilgrids_reference_soil_wv1500 / soil_wv1500 | field_season | static | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:daylight_duration_daily@1.0.0 | openmeteo_weather_daylight_duration_daily / daylight_duration_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:precipitation_daily@1.0.0 | openmeteo_weather_precipitation_daily / precipitation_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:reference_et0_daily@1.0.0 | openmeteo_weather_reference_et0_daily / reference_et0_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:relative_humidity_mean_daily@1.0.0 | openmeteo_weather_relative_humidity_mean_daily / relative_humidity_mean_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:soil_moisture_7_28cm_daily@1.0.0 | openmeteo_weather_soil_moisture_7_28cm_daily / soil_moisture_7_28cm_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:soil_temperature_0_7cm_daily@1.0.0 | openmeteo_weather_soil_temperature_0_7cm_daily / soil_temperature_0_7cm_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:solar_radiation_daily@1.0.0 | openmeteo_weather_solar_radiation_daily / solar_radiation_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:temperature_maximum_daily@1.0.0 | openmeteo_weather_temperature_maximum_daily / temperature_maximum_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:temperature_mean_daily@1.0.0 | openmeteo_weather_temperature_mean_daily / temperature_mean_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:temperature_minimum_daily@1.0.0 | openmeteo_weather_temperature_minimum_daily / temperature_minimum_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:vapour_pressure_daily@1.0.0 | openmeteo_weather_vapour_pressure_daily / vapour_pressure_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:vpd_maximum_daily@1.0.0 | openmeteo_weather_vpd_maximum_daily / vpd_maximum_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |
| third_party_weather@2026-11-24.draft.1 | variable_source:wind_speed_2m_daily@1.0.0 | openmeteo_weather_wind_speed_2m_daily / wind_speed_2m_daily | field_season | daily | 批准 | 沿原来源合同与静态/日值语义，不以人工上传替代 |


## 463个既有字段逐一解释

| 原项 | 字段 | 名称/角色 | 单位/尺度 | 精确校验 | 归档/保留去向 |
| --- | --- | --- | --- | --- | --- |
| manual_obs_alfalfa@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_alfalfa@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_alfalfa@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_alfalfa@2026-11-24.draft.1 | cut_date | 刈割日期 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_alfalfa@2026-11-24.draft.1 | cut_fresh_mass_kg | 刈割茎叶鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_alfalfa@2026-11-24.draft.1 | dry_matter_fraction | 茎叶干物质质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_alfalfa@2026-11-24.draft.1 | dry_matter_yield_kg_ha | 干物质产量 / derived | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_alfalfa@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","maximum":500,"minimum":0} | 当前准确映射 → location_height |
| manual_obs_alfalfa@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_alfalfa@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_alfalfa@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_alfalfa@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_alfalfa@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_alfalfa@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_alfalfa@2026-11-24.draft.1 | stubble_height_cm | 留茬高度 / observation | cm / quadrat | {"type":"number","minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_atractylodes@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_atractylodes@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_atractylodes@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_atractylodes@2026-11-24.draft.1 | drying_batch_ref | 干燥批次编号 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_atractylodes@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_atractylodes@2026-11-24.draft.1 | rhizome_dry_mass_kg | 根茎干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → rhizome_dry |
| manual_obs_atractylodes@2026-11-24.draft.1 | rhizome_fresh_mass_kg | 根茎鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → rhizome_fresh |
| manual_obs_atractylodes@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_atractylodes@2026-11-24.draft.1 | scientific_name | 实际物种学名 / configuration | None / point,plant,quadrat,field_season | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_atractylodes@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_atractylodes@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_atractylodes@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_barley@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_barley@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_barley@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_barley@2026-11-24.draft.1 | fertile_spikes_per_m2 | 有效穗密度 / observation | count_m2 / quadrat | {"type":"number","minimum":0} | 当前准确映射 → quadrat_reproductive_count |
| manual_obs_barley@2026-11-24.draft.1 | grain_moisture_fraction | 籽粒含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_barley@2026-11-24.draft.1 | grains_per_spike | 每穗粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → spike_grain_count |
| manual_obs_barley@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_barley@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_barley@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_barley@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_barley@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_barley@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_barley@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_barley@2026-11-24.draft.1 | thousand_grain_mass_g | 千粒重 / observation | g / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_count_mass |
| manual_obs_cassava@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_cassava@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_cassava@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_cassava@2026-11-24.draft.1 | dry_matter_fraction | 块根干物质质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → root_representative_sample |
| manual_obs_cassava@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_cassava@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_cassava@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_cassava@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_cassava@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_cassava@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_cassava@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_cassava@2026-11-24.draft.1 | storage_root_count | 块根数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_cassava@2026-11-24.draft.1 | storage_root_fresh_mass_kg | 块根鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_cassava@2026-11-24.draft.1 | storage_root_yield_kg_ha | 块根鲜产量 / derived | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_castor@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_castor@2026-11-24.draft.1 | capsule_count | 蒴果数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → quadrat_reproductive_count |
| manual_obs_castor@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_castor@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_castor@2026-11-24.draft.1 | raceme_order | 果序级次 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → raceme_order |
| manual_obs_castor@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_castor@2026-11-24.draft.1 | seed_moisture_fraction | 籽实含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_castor@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_castor@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_castor@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_castor@2026-11-24.draft.1 | threshed_seed_mass_kg | 脱壳或脱粒种子重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_mass_processing |
| manual_obs_cotton@2026-11-24.draft.1 | boll_count | 棉铃数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → cotton_plant_reproduction |
| manual_obs_cotton@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_cotton@2026-11-24.draft.1 | fruiting_branch_count | 果枝数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → cotton_plant_reproduction |
| manual_obs_cotton@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_cotton@2026-11-24.draft.1 | lint_mass_kg | 皮棉重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → cotton_ginning |
| manual_obs_cotton@2026-11-24.draft.1 | open_boll_fraction | 吐絮率 / observation | fraction / plant | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → cotton_plant_reproduction |
| manual_obs_cotton@2026-11-24.draft.1 | plant_height | 株高 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_cotton@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_cotton@2026-11-24.draft.1 | seed_cotton_mass_kg | 籽棉重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → cotton_harvest |
| manual_obs_cotton@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_cotton@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_cotton@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_cowpea@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_cowpea@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_cowpea@2026-11-24.draft.1 | marketable_pod_count | 商品鲜荚数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → fresh_pod_harvest |
| manual_obs_cowpea@2026-11-24.draft.1 | marketable_pod_fresh_mass_kg | 商品鲜荚重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fresh_pod_harvest |
| manual_obs_cowpea@2026-11-24.draft.1 | plant_height | 株高 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_cowpea@2026-11-24.draft.1 | pod_length_cm | 荚长 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → selected_fruit_dimensions |
| manual_obs_cowpea@2026-11-24.draft.1 | production_use | 生产用途 / configuration | None / plant,quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_cowpea@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_cowpea@2026-11-24.draft.1 | seeds_per_pod | 每荚籽粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → pod_seed_count |
| manual_obs_cowpea@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_cowpea@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_cowpea@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_cowpea@2026-11-24.draft.1 | threshed_seed_mass_kg | 脱壳或脱粒种子重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_mass_processing |
| manual_obs_cucumber@2026-11-24.draft.1 | canopy_air_co2_ppm | 冠层空气 CO₂ 浓度 / observation | ppm / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_co2 |
| manual_obs_cucumber@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_cucumber@2026-11-24.draft.1 | fruit_length_cm | 果实纵径 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → selected_fruit_dimensions |
| manual_obs_cucumber@2026-11-24.draft.1 | grade_code | 商品等级编码 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_cucumber@2026-11-24.draft.1 | internode_length | 节间长 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_cucumber@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_cucumber@2026-11-24.draft.1 | main_vine_length_cm | 主蔓长度 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_cucumber@2026-11-24.draft.1 | marketable_fruit_count | 商品果数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → fruit_harvest |
| manual_obs_cucumber@2026-11-24.draft.1 | marketable_fruit_fresh_mass_kg | 商品果鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fruit_harvest |
| manual_obs_cucumber@2026-11-24.draft.1 | marketable_fruit_yield | 商品果产量 / observation | kg_m2 / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fruit_period_yield |
| manual_obs_cucumber@2026-11-24.draft.1 | node_position | 节位序号 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → vine_node_position |
| manual_obs_cucumber@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_cucumber@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_cucumber@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_cucumber@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_cucumber@2026-11-24.draft.1 | substrate_water_content_observed | 基质体积含水率 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → substrate_water |
| manual_obs_fababean@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_fababean@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_fababean@2026-11-24.draft.1 | plant_height | 株高 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_fababean@2026-11-24.draft.1 | pods_per_plant | 结荚数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_pod_count |
| manual_obs_fababean@2026-11-24.draft.1 | production_use | 生产用途 / configuration | None / plant,quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_fababean@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_fababean@2026-11-24.draft.1 | seed_dry_mass_kg | 籽粒干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_mass_processing |
| manual_obs_fababean@2026-11-24.draft.1 | seed_fresh_mass_kg | 籽粒鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fresh_seed_harvest |
| manual_obs_fababean@2026-11-24.draft.1 | seeds_per_pod | 每荚籽粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → pod_seed_count |
| manual_obs_fababean@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_fababean@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_fababean@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_forage@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_forage@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_forage@2026-11-24.draft.1 | botanical_composition | 牧草物种组成 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_forage@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_forage@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_forage@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_forage@2026-11-24.draft.1 | cut_date | 刈割日期 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_forage@2026-11-24.draft.1 | cut_dry_mass_kg | 刈割茎叶干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_forage@2026-11-24.draft.1 | cut_fresh_mass_kg | 刈割茎叶鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_forage@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_forage@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_forage@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_forage@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_forage@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_forage@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_groundnut@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_groundnut@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_groundnut@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_groundnut@2026-11-24.draft.1 | dry_pod_mass_kg | 荚果干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → groundnut_processed_sample |
| manual_obs_groundnut@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_groundnut@2026-11-24.draft.1 | mature_pod_count | 成熟荚果数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → groundnut_pod_count |
| manual_obs_groundnut@2026-11-24.draft.1 | pod_yield_kg_ha | 荚果产量 / derived | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → groundnut_processed_sample |
| manual_obs_groundnut@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_groundnut@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_groundnut@2026-11-24.draft.1 | shelled_kernel_mass_kg | 籽仁重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → groundnut_processed_sample |
| manual_obs_groundnut@2026-11-24.draft.1 | shelling_fraction | 出仁率 / derived | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → groundnut_processed_sample |
| manual_obs_groundnut@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_groundnut@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_groundnut@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | tuber_count | 块茎数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → tuber_sample_chain |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | tuber_dry_mass_kg | 块茎干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → tuber_total_dry_mass |
| manual_obs_jerusalem_artichoke@2026-11-24.draft.1 | tuber_fresh_mass_kg | 块茎鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → tuber_sample_chain |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | canopy_air_co2_ppm | 冠层空气 CO₂ 浓度 / observation | ppm / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_co2 |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | grade_code | 商品等级编码 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | leaf_fresh_mass | 叶鲜重 / observation | g_plant / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_fresh_biomass |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | leaf_length | 叶片长度 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_leaf_morphology |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | marketable_fresh_mass_kg | 商品部位鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → leafy_harvest |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | marketable_organ | 商品器官 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | scientific_name | 实际物种学名 / configuration | None / point,plant,quadrat,field_season | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_leafy_vegetable@2026-11-24.draft.1 | substrate_water_content_observed | 基质体积含水率 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → substrate_water |
| manual_obs_maize@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_maize@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_maize@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_maize@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_maize@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_maize@2026-11-24.draft.1 | ear_count | 穗数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → quadrat_reproductive_count |
| manual_obs_maize@2026-11-24.draft.1 | ear_height_cm | 穗位高 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → ear_position |
| manual_obs_maize@2026-11-24.draft.1 | grain_moisture_fraction | 籽粒含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_maize@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_maize@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_maize@2026-11-24.draft.1 | lai | 叶面积指数 / observation | m2_m2 / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_maize@2026-11-24.draft.1 | lai_point | 叶面积指数 / observation | m2_m2 / point | {"type":"number","maximum":15,"minimum":0} | 当前准确映射 → leaf_area_index |
| manual_obs_maize@2026-11-24.draft.1 | moisture_basis | 含水率计量基准 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_maize@2026-11-24.draft.1 | production_use | 生产用途 / configuration | None / plant,quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_maize@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_maize@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_maize@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_maize@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_maize@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_maize@2026-11-24.draft.1 | threshed_grain_mass_kg | 脱粒籽粒重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_mass_processing |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | medicinal_organ | 药用部位 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | medicine_name | 药材名 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | organ_dry_mass_kg | 药用器官干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → medicinal_dry |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | organ_fresh_mass_kg | 药用器官鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → medicinal_fresh |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | processing_batch_ref | 药材处理批次编号 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | scientific_name | 实际物种学名 / configuration | None / point,plant,quadrat,field_season | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_medicinal_herb@2026-11-24.draft.1 | standard_ref | 采用的药材标准编号 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_melilotoides@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_melilotoides@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_melilotoides@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_melilotoides@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_melilotoides@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_melilotoides@2026-11-24.draft.1 | cut_dry_mass_kg | 刈割茎叶干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_melilotoides@2026-11-24.draft.1 | cut_fresh_mass_kg | 刈割茎叶鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → forage_sample_chain |
| manual_obs_melilotoides@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_melilotoides@2026-11-24.draft.1 | production_use | 生产用途 / configuration | None / plant,quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_melilotoides@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_melilotoides@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_melilotoides@2026-11-24.draft.1 | scientific_name | 实际物种学名 / configuration | None / point,plant,quadrat,field_season | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_melilotoides@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_melilotoides@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_melilotoides@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_mungbean@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_mungbean@2026-11-24.draft.1 | hundred_seed_mass_g | 百粒重 / observation | g / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_count_mass |
| manual_obs_mungbean@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_mungbean@2026-11-24.draft.1 | mature_pods_per_plant | 成熟荚数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_pod_count |
| manual_obs_mungbean@2026-11-24.draft.1 | plant_height | 株高 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_mungbean@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_mungbean@2026-11-24.draft.1 | seed_moisture_fraction | 籽实含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_mungbean@2026-11-24.draft.1 | seeds_per_pod | 每荚籽粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → pod_seed_count |
| manual_obs_mungbean@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_mungbean@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_mungbean@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_potato@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_potato@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_potato@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_potato@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_potato@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_potato@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_potato@2026-11-24.draft.1 | lai | 叶面积指数 / observation | m2_m2 / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_potato@2026-11-24.draft.1 | lai_point | 叶面积指数 / observation | m2_m2 / point | {"type":"number","maximum":15,"minimum":0} | 当前准确映射 → leaf_area_index |
| manual_obs_potato@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_potato@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_potato@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_potato@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_potato@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_potato@2026-11-24.draft.1 | tuber_count | 块茎数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → tuber_sample_chain |
| manual_obs_potato@2026-11-24.draft.1 | tuber_dm_kg_ha | 块茎干物质 / derived | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_potato@2026-11-24.draft.1 | tuber_dm_kg_ha_quadrat | 块茎干物质 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → tuber_sample_chain |
| manual_obs_potato@2026-11-24.draft.1 | tuber_fresh_mass_kg | 块茎鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → tuber_sample_chain |
| manual_obs_potato@2026-11-24.draft.1 | tuber_sample_dry_mass_g | 块茎样品烘干重 / observation | g / quadrat | {"type":"number","minimum":0} | 当前准确映射 → tuber_sample_chain |
| manual_obs_potato@2026-11-24.draft.1 | tuber_sample_fresh_mass_g | 块茎样品鲜重 / observation | g / quadrat | {"type":"number","exclusiveMinimum":0} | 当前准确映射 → tuber_sample_chain |
| manual_obs_potato@2026-11-24.draft.1 | tuber_sample_ref | 块茎代表样编号 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_rapeseed@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_rapeseed@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_rapeseed@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_rapeseed@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_rapeseed@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_rapeseed@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_rapeseed@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_rapeseed@2026-11-24.draft.1 | seed_moisture_fraction | 籽实含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_rapeseed@2026-11-24.draft.1 | seeds_per_silique | 每角粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → pod_seed_count |
| manual_obs_rapeseed@2026-11-24.draft.1 | silique_count | 角果数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_pod_count |
| manual_obs_rapeseed@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_rapeseed@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_rapeseed@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_rapeseed@2026-11-24.draft.1 | thousand_seed_mass_g | 千粒重 / observation | g / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_count_mass |
| manual_obs_rice@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_rice@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_rice@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_rice@2026-11-24.draft.1 | fertile_panicle_count | 有效穗数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → quadrat_reproductive_count |
| manual_obs_rice@2026-11-24.draft.1 | filled_grain_fraction | 籽粒充实率 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_filling |
| manual_obs_rice@2026-11-24.draft.1 | grain_mass_kg | 籽粒重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_mass_processing |
| manual_obs_rice@2026-11-24.draft.1 | grains_per_panicle | 每穗粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → spike_grain_count |
| manual_obs_rice@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_rice@2026-11-24.draft.1 | lai | 叶面积指数 / observation | m2_m2 / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_rice@2026-11-24.draft.1 | lai_point | 叶面积指数 / observation | m2_m2 / point | {"type":"number","maximum":15,"minimum":0} | 当前准确映射 → leaf_area_index |
| manual_obs_rice@2026-11-24.draft.1 | plant_height | 株高 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_rice@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_rice@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_rice@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_rice@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_rice@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_seed_onion@2026-11-24.draft.1 | bulb_diameter_mm | 鳞茎横径 / observation | mm / plant | {"type":"number","minimum":0} | 当前准确映射 → bulb_dimensions |
| manual_obs_seed_onion@2026-11-24.draft.1 | bulb_fresh_mass_kg | 鳞茎鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → bulb_fresh |
| manual_obs_seed_onion@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_seed_onion@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_seed_onion@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_seed_onion@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_seed_onion@2026-11-24.draft.1 | leaf_count | 叶片数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_leaf_morphology |
| manual_obs_seed_onion@2026-11-24.draft.1 | maturity_criterion | 成熟观察判据 / configuration | None / plant | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_seed_onion@2026-11-24.draft.1 | production_use | 生产用途 / configuration | None / plant,quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_seed_onion@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_seed_onion@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_seed_onion@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_seed_onion@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_soybean@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_soybean@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_soybean@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_soybean@2026-11-24.draft.1 | hundred_seed_mass_g | 百粒重 / observation | g / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_count_mass |
| manual_obs_soybean@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_soybean@2026-11-24.draft.1 | lai | 叶面积指数 / observation | m2_m2 / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_soybean@2026-11-24.draft.1 | lai_point | 叶面积指数 / observation | m2_m2 / point | {"type":"number","maximum":15,"minimum":0} | 当前准确映射 → leaf_area_index |
| manual_obs_soybean@2026-11-24.draft.1 | plant_height | 株高 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_soybean@2026-11-24.draft.1 | pods_per_plant | 结荚数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_pod_count |
| manual_obs_soybean@2026-11-24.draft.1 | production_use | 生产用途 / configuration | None / plant,quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_soybean@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_soybean@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_soybean@2026-11-24.draft.1 | seed_moisture_fraction | 籽实含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_soybean@2026-11-24.draft.1 | seeds_per_pod | 每荚籽粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → pod_seed_count |
| manual_obs_soybean@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_soybean@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_soybean@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_sugarbeet@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_sugarbeet@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_sugarbeet@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_sugarbeet@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_sugarbeet@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_sugarbeet@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_sugarbeet@2026-11-24.draft.1 | lai | 叶面积指数 / observation | m2_m2 / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_sugarbeet@2026-11-24.draft.1 | lai_point | 叶面积指数 / observation | m2_m2 / point | {"type":"number","maximum":15,"minimum":0} | 当前准确映射 → leaf_area_index |
| manual_obs_sugarbeet@2026-11-24.draft.1 | root_sample_dry_mass_g | 块根样品烘干重 / observation | g / quadrat | {"type":"number","minimum":0} | 当前准确映射 → root_representative_sample |
| manual_obs_sugarbeet@2026-11-24.draft.1 | root_sample_dry_matter_fraction | 块根干物质质量分数 / derived | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → root_representative_sample |
| manual_obs_sugarbeet@2026-11-24.draft.1 | root_sample_fresh_mass_g | 块根样品鲜重 / observation | g / quadrat | {"type":"number","exclusiveMinimum":0} | 当前准确映射 → root_representative_sample |
| manual_obs_sugarbeet@2026-11-24.draft.1 | root_sample_ref | 贮藏根代表样编号 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_sugarbeet@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_sugarbeet@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_sugarbeet@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_sugarbeet@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_sugarbeet@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_sugarbeet@2026-11-24.draft.1 | soluble_solids_brix | 可溶性固形物含量 / observation | brix / quadrat | {"type":"number","maximum":100,"minimum":0} | 当前准确映射 → root_soluble_solids |
| manual_obs_sugarbeet@2026-11-24.draft.1 | soluble_solids_method_ref | 可溶性固形物测定方法 / evidence | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_sugarbeet@2026-11-24.draft.1 | storage_root_dry_mass_kg | 块根干重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_sugarbeet@2026-11-24.draft.1 | storage_root_fresh_mass_kg | 块根鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_sunflower@2026-11-24.draft.1 | achene_moisture_fraction | 瘦果含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_sunflower@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_sunflower@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_sunflower@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_sunflower@2026-11-24.draft.1 | filled_achene_fraction | 瘦果充实率 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_filling |
| manual_obs_sunflower@2026-11-24.draft.1 | head_diameter_cm | 花盘直径 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → head_dimensions |
| manual_obs_sunflower@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_sunflower@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_sunflower@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_sunflower@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_sunflower@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_sunflower@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_sunflower@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_sunflower@2026-11-24.draft.1 | threshed_achene_mass_kg | 脱盘瘦果重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_mass_processing |
| manual_obs_sweetpotato@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_sweetpotato@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_sweetpotato@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_sweetpotato@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_sweetpotato@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_sweetpotato@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_sweetpotato@2026-11-24.draft.1 | main_vine_length_cm | 主蔓长度 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_sweetpotato@2026-11-24.draft.1 | marketable_storage_root_count | 商品块根数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_sweetpotato@2026-11-24.draft.1 | marketable_storage_root_fresh_mass_kg | 商品块根鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_sweetpotato@2026-11-24.draft.1 | other_storage_root_count | 非商品块根数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_sweetpotato@2026-11-24.draft.1 | other_storage_root_fresh_mass_kg | 非商品块根鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → root_harvest_sample |
| manual_obs_sweetpotato@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_sweetpotato@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_sweetpotato@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_sweetpotato@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_sweetpotato@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_sweetpotato@2026-11-24.draft.1 | storage_root_dry_matter_fraction | 块根干物质质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → root_representative_sample |
| manual_obs_tobacco@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_tobacco@2026-11-24.draft.1 | cured_leaf_mass_kg | 烤后叶重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → tobacco_curing |
| manual_obs_tobacco@2026-11-24.draft.1 | grade_code | 商品等级编码 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_tobacco@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_tobacco@2026-11-24.draft.1 | leaf_fresh_mass | 叶鲜重 / observation | g_plant / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_fresh_biomass |
| manual_obs_tobacco@2026-11-24.draft.1 | leaf_length | 叶片长度 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_leaf_morphology |
| manual_obs_tobacco@2026-11-24.draft.1 | leaf_position | 叶位序号 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_leaf_morphology |
| manual_obs_tobacco@2026-11-24.draft.1 | leaf_width | 叶片宽度 / observation | cm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_leaf_morphology |
| manual_obs_tobacco@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_tobacco@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_tobacco@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_tobacco@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_tomato@2026-11-24.draft.1 | canopy_air_co2_ppm | 冠层空气 CO₂ 浓度 / observation | ppm / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_co2 |
| manual_obs_tomato@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_tomato@2026-11-24.draft.1 | fruit_set_count | 坐果数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_fruit_set |
| manual_obs_tomato@2026-11-24.draft.1 | fruit_truss_count | 果穗数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_fruit_set |
| manual_obs_tomato@2026-11-24.draft.1 | grade_code | 商品等级编码 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_tomato@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_tomato@2026-11-24.draft.1 | marketable_fruit_count | 商品果数 / observation | count / quadrat | {"type":"integer","minimum":0} | 当前准确映射 → fruit_harvest |
| manual_obs_tomato@2026-11-24.draft.1 | marketable_fruit_fresh_mass_kg | 商品果鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fruit_harvest |
| manual_obs_tomato@2026-11-24.draft.1 | marketable_fruit_yield | 商品果产量 / observation | kg_m2 / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fruit_period_yield |
| manual_obs_tomato@2026-11-24.draft.1 | plant_leaf_area | 总叶面积 / observation | cm2_plant / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_leaf_area |
| manual_obs_tomato@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_tomato@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_tomato@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_tomato@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_tomato@2026-11-24.draft.1 | stem_diameter | 茎粗 / observation | mm / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_stem_dimensions |
| manual_obs_tomato@2026-11-24.draft.1 | stem_fresh_mass | 茎鲜重 / observation | g_plant / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_fresh_biomass |
| manual_obs_tomato@2026-11-24.draft.1 | stem_leaf_fresh_mass | 茎叶总鲜重 / observation | g_plant / plant | {"type":"number","minimum":0} | 当前准确映射 → plant_fresh_biomass |
| manual_obs_tomato@2026-11-24.draft.1 | substrate_water_content_observed | 基质体积含水率 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → substrate_water |
| manual_obs_watermelon@2026-11-24.draft.1 | canopy_air_co2_ppm | 冠层空气 CO₂ 浓度 / observation | ppm / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_co2 |
| manual_obs_watermelon@2026-11-24.draft.1 | canopy_cover | 冠层覆盖度 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_watermelon@2026-11-24.draft.1 | canopy_cover_point | 冠层覆盖度 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → canopy_cover |
| manual_obs_watermelon@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_watermelon@2026-11-24.draft.1 | fruit_count_per_plant | 果实数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → plant_fruit_set |
| manual_obs_watermelon@2026-11-24.draft.1 | grade_code | 商品等级编码 / configuration | None / quadrat | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_watermelon@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_watermelon@2026-11-24.draft.1 | marketable_fruit_yield | 商品果产量 / observation | kg_m2 / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fruit_period_yield |
| manual_obs_watermelon@2026-11-24.draft.1 | ripe_fruit_fresh_mass_kg | 成熟果实鲜重 / observation | kg / quadrat | {"type":"number","minimum":0} | 当前准确映射 → fruit_harvest |
| manual_obs_watermelon@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_watermelon@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_watermelon@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_watermelon@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_watermelon@2026-11-24.draft.1 | substrate_water_content_observed | 基质体积含水率 / observation | fraction / point | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → substrate_water |
| manual_obs_wheat@2026-11-24.draft.1 | agb_kg_ha | 地上生物量 / observation | kg_ha / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_wheat@2026-11-24.draft.1 | agb_kg_ha_quadrat | 地上生物量 / observation | kg_ha / quadrat | {"type":"number","minimum":0} | 当前准确映射 → aboveground_dry_biomass |
| manual_obs_wheat@2026-11-24.draft.1 | canopy_ppfd_observed | 冠层光合光子通量密度（PPFD） / observation | umol_m2_s / point | {"type":"number","minimum":0} | 当前准确映射 → canopy_ppfd |
| manual_obs_wheat@2026-11-24.draft.1 | fertile_spikes_per_m2 | 有效穗密度 / observation | count_m2 / quadrat | {"type":"number","minimum":0} | 当前准确映射 → quadrat_reproductive_count |
| manual_obs_wheat@2026-11-24.draft.1 | grain_moisture_fraction | 籽粒含水质量分数 / observation | fraction / quadrat | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → grain_moisture |
| manual_obs_wheat@2026-11-24.draft.1 | grains_per_spike | 每穗粒数 / observation | count / plant | {"type":"integer","minimum":0} | 当前准确映射 → spike_grain_count |
| manual_obs_wheat@2026-11-24.draft.1 | height_cm | 株高 / observation | cm / point | {"type":"number","minimum":0} | 当前准确映射 → location_height |
| manual_obs_wheat@2026-11-24.draft.1 | irrigation_depth_daily | 日灌溉深度 / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → irrigation_daily |
| manual_obs_wheat@2026-11-24.draft.1 | lai | 叶面积指数 / observation | m2_m2 / field_season | {"type":"number","minimum":0} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| manual_obs_wheat@2026-11-24.draft.1 | lai_point | 叶面积指数 / observation | m2_m2 / point | {"type":"number","maximum":15,"minimum":0} | 当前准确映射 → leaf_area_index |
| manual_obs_wheat@2026-11-24.draft.1 | root_zone_temperature_10cm | 根区温度（10 cm） / observation | celsius / point | {"type":"number","maximum":90,"minimum":-40} | 当前准确映射 → root_zone_temperature |
| manual_obs_wheat@2026-11-24.draft.1 | sampled_area_m2 | 有效采样面积 / evidence | m2 / quadrat | {"type":"number","exclusiveMinimum":0} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| manual_obs_wheat@2026-11-24.draft.1 | soil_exchangeable_k_0_20cm | 0–20 cm 土样交换性钾 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_exchangeable_k |
| manual_obs_wheat@2026-11-24.draft.1 | soil_nitrate_n_0_20cm | 0–20 cm 土样硝态氮 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_nitrate |
| manual_obs_wheat@2026-11-24.draft.1 | soil_olsen_p_0_20cm | 0–20 cm 土样 Olsen 有效磷 / observation | mg_kg / point | {"type":"number","minimum":0} | 当前准确映射 → soil_olsen_p |
| manual_obs_wheat@2026-11-24.draft.1 | thousand_grain_mass_g | 千粒重 / observation | g / quadrat | {"type":"number","minimum":0} | 当前准确映射 → grain_count_mass |
| third_party_satellite@2026-11-24.draft.1 | metric_codes | 采集指标 / configuration | None /  | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_evi2_neighborhood | 双波段增强植被指数（EVI2） / derived | dimensionless / field_season | {"type":"number","maximum":2.5,"minimum":-2.5} | 当前准确映射 → satellite |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_gndvi_neighborhood | 绿光归一化植被指数（GNDVI） / derived | dimensionless / field_season | {"type":"number","maximum":1,"minimum":-1} | 当前准确映射 → satellite |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_ndmi_neighborhood | 归一化水分指数（NDMI） / derived | dimensionless / field_season | {"type":"number","maximum":1,"minimum":-1} | 当前准确映射 → satellite |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_ndre_neighborhood | 红边归一化植被指数（NDRE） / derived | dimensionless / field_season | {"type":"number","maximum":1,"minimum":-1} | 当前准确映射 → satellite |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_ndvi_neighborhood | 归一化植被指数（NDVI） / derived | dimensionless / field_season | {"type":"number","maximum":1,"minimum":-1} | 当前准确映射 → satellite |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_nir_reflectance | 哨兵2近红外反射率（B08） / observation | dimensionless / field_season | {"type":"number"} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_red_reflectance | 哨兵2红光反射率（B04） / observation | dimensionless / field_season | {"type":"number"} | 历史或未批准准确映射，保留原字段/版本，不开放新执行 |
| third_party_satellite@2026-11-24.draft.1 | sentinel2_savi_neighborhood | 土壤调节植被指数（SAVI） / derived | dimensionless / field_season | {"type":"number","maximum":1.5,"minimum":-1.5} | 当前准确映射 → satellite |
| third_party_soil@2026-11-24.draft.1 | depth | 土层 / configuration | None /  | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| third_party_soil@2026-11-24.draft.1 | metric_codes | 采集指标 / configuration | None /  | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| third_party_soil@2026-11-24.draft.1 | soil_bdod | 土壤容重 / observation | kg_dm3 / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_cec | 土壤阳离子交换量 / observation | cmol_kg / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_cfvo | 土壤粗碎片体积分数 / observation | percent / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_clay | 土壤黏粒含量 / observation | percent / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_phh2o | 土壤pH（水提） / observation | dimensionless / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_sand | 土壤砂粒含量 / observation | percent / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_silt | 土壤粉粒含量 / observation | percent / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_soc | 土壤有机碳 / observation | g_kg / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_statistic | 统计方法 / configuration | None /  | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| third_party_soil@2026-11-24.draft.1 | soil_wv0010 | 土壤10kPa持水量 / observation | fraction / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_wv0033 | 土壤33kPa持水量 / observation | fraction / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_soil@2026-11-24.draft.1 | soil_wv1500 | 土壤1500kPa持水量 / observation | fraction / field_season | {"type":"number"} | 当前准确映射 → soil |
| third_party_weather@2026-11-24.draft.1 | daylight_duration_daily | 天文日长 / observation | hour / field_season | {"type":"number","maximum":24,"minimum":0} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | metric_codes | 采集指标 / configuration | None /  | {} | 原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入 |
| third_party_weather@2026-11-24.draft.1 | precipitation_daily | 日降水量 / observation | mm / field_season | {"type":"number"} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | reference_et0_daily | 日参考蒸散量（ET₀） / observation | mm / field_season | {"type":"number","minimum":0} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | relative_humidity_mean_daily | 日均空气相对湿度 / observation | percent / field_season | {"type":"number","maximum":100,"minimum":0} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | soil_moisture_7_28cm_daily | 7–28 cm 日均土壤体积含水率 / observation | fraction / field_season | {"type":"number","maximum":1,"minimum":0} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | soil_temperature_0_7cm_daily | 0–7 cm 表土日均温 / observation | celsius / field_season | {"type":"number","maximum":65,"minimum":-95} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | solar_radiation_daily | 日太阳辐射 / observation | kj_m2 / field_season | {"type":"number"} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | temperature_maximum_daily | 日最高气温 / observation | celsius / field_season | {"type":"number"} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | temperature_mean_daily | 日平均气温 / observation | celsius / field_season | {"type":"number"} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | temperature_minimum_daily | 日最低气温 / observation | celsius / field_season | {"type":"number"} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | vapour_pressure_daily | 日露点换算水汽压 / observation | kpa / field_season | {"type":"number"} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | vpd_maximum_daily | 日最大水汽压亏缺（VPD） / observation | kpa / field_season | {"type":"number","minimum":0} | 当前准确映射 → weather |
| third_party_weather@2026-11-24.draft.1 | wind_speed_2m_daily | 2米日风速 / observation | m_s / field_season | {"type":"number"} | 当前准确映射 → weather |


## 第三轮质量闭包复审：59 → 53

对349个当前人工准确映射调用真实freeze_form，原59分类有8条跨类依赖。5组合并共减少6个活动后跨类依赖为0；没有靠同位置/同日查找另一条记录补数。

| 作物 | 依赖结果 | 原活动 | 被依赖指标 | 原被依赖活动 |
| --- | --- | --- | --- | --- |
| alfalfa | sampling_indicator:dry_matter_yield_kg_ha@1.0.0 | forage_dry | sampling_indicator:cut_fresh_mass_kg@1.0.0 | forage_cut_fresh |
| groundnut | sampling_indicator:shelling_fraction@1.0.0 | groundnut_shelling | sampling_indicator:dry_pod_mass_kg@1.0.0 | groundnut_pod_dry |
| potato | sampling_indicator:tuber_dm_kg_ha@1.1.0 | tuber_sample_dry | sampling_indicator:tuber_fresh_mass_kg@1.0.0 | tuber_fresh_harvest |
| potato | sampling_indicator:tuber_dm_kg_ha@1.1.0 | tuber_sample_dry | sampling_indicator:tuber_sample_fresh_mass_g@1.0.0 | tuber_sample_fresh |
| potato | sampling_indicator:tuber_sample_dry_mass_g@1.0.0 | tuber_sample_dry | sampling_indicator:tuber_sample_fresh_mass_g@1.0.0 | tuber_sample_fresh |
| sugarbeet | sampling_indicator:root_sample_dry_mass_g@1.0.0 | root_sample_dry | sampling_indicator:root_sample_fresh_mass_g@1.0.0 | root_sample_fresh |
| sugarbeet | sampling_indicator:root_sample_dry_matter_fraction@1.0.0 | root_sample_dry | sampling_indicator:root_sample_fresh_mass_g@1.0.0 | root_sample_fresh |
| sugarbeet | sampling_indicator:storage_root_dry_mass_kg@1.0.0 | root_total_dry_mass | sampling_indicator:storage_root_fresh_mass_kg@1.0.0 | root_fresh_harvest |

| 归并后活动 | 来源活动 | 为什么必须保留闭包 |
| --- | --- | --- |
| forage_sample_chain | ["forage_cut_fresh","forage_dry"] | dry_matter_yield_kg_ha depends on cut_fresh_mass_kg and same-sample dry_matter_fraction; preserve cut-date and botanical context |
| groundnut_processed_sample | ["groundnut_pod_dry","groundnut_shelling"] | shelling_fraction depends on same-batch dry_pod_mass_kg and shelled_kernel_mass_kg; pod_yield retains actual sampled area |
| tuber_sample_chain | ["tuber_fresh_harvest","tuber_sample_fresh","tuber_sample_dry"] | tuber_dm_kg_ha requires whole-quadrat fresh mass, exact representative-sample fresh/dry masses and actual area; selected fresh/dry pair retains dry<=fresh |
| root_harvest_sample | ["root_fresh_harvest","root_total_dry_mass"] | sugarbeet storage_root_dry_mass_kg must remain paired with storage_root_fresh_mass_kg for dry<=fresh; cassava yield retains fresh mass and area |
| root_representative_sample | ["root_sample_fresh","root_sample_dry"] | sugarbeet representative dry mass and dry-matter fraction depend on exact representative fresh mass; do not substitute total harvest dry mass |


原始协议仍展开代表样、面积及配对字段；最终值协议只要求所选指标，当鲜/干双方被选时保留原lte。3个直接反例（马铃薯代表样、甜菜代表样、甜菜全样）均拒绝干重2大于鲜重1。粒样检查没有发现现有跨当前指标公式，不据此发明隐式同粒样匹配。


## 数据安全与验收边界

五业务列保留原始company/entity/entity_info/site/品种身份，site_id不等于point_ref；整地块point_ref为空。每值仍追溯准确任务、表单、记录和实际日期。typed列与回执须同事务，不能以本清单生成成功代替实际建表/写入/RLS/幂等/构表验收。历史方案、回执和数据集不改写；该清单不证明农业效果或供应商实时可用性。
