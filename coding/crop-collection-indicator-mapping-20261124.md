# 人工与第三方采集指标关系网

2026-11-24 核对。以现网系统输入目录 `1.1.0` 和业务表单 `2026-11-24.draft.2` 为基线。现网与本地的 35 项指标定义、科学单位、尺度和来源摘要逐项一致。这里的关联用于评审和初始化目录。 [现网指标目录](https://api.sumfen.com/modarchitect/api/v1/model-center/research-inputs) · [业务表单配置](crop-collection-business-forms-20261124.json)

## 2026-11-25 人工观测尺度修订

采集点用于业务定位，科学尺度用于标识实际测量对象。采集点直接测得的读数按 `point` 记录。单株和样方同样需要归属采集点，分别保留 `plant`、`quadrat` 及各自的样本身份。仅代表整地块的结果使用 `field_season`。

| 现场指标 | 新采用的来源版本 | 计划尺度与证据 |
| --- | --- | --- |
| 冠层覆盖度 | `canopy_cover@1.1.0` | 采集点。记录规定地面范围内的绿色冠层覆盖比例。 |
| 叶面积指数 | `lai@1.1.0` | 采集点。保留点位、测量方式和对应地面范围。 |
| 地上生物量 | `agb_kg_ha@1.1.0` | 样方。保留采集点、样方及采样面积，换算成单位面积干物质质量。 |
| 马铃薯块茎干物质 | `tuber_dm_kg_ha@1.1.0` | 样方。保留采集点、样方、采收面积及块茎干重证据。 |
| 株高 `height_cm` | 沿用 `1.0.0` | 采集点，按标准点位株高方法记录。 |
| 单株株高、茎粗、节间长、叶片长度、叶片宽度、单株总叶面积、叶鲜重、茎鲜重、茎叶总鲜重 | 沿用各自 `1.0.0` | 单株，记录采集点和样株。叶片性状按规程保留叶位与叶片身份。 |
| 商品果产量 | 沿用 `1.0.0` | 样方，记录采集点、样方、面积、商品等级和统计期。 |

同一指标可有准确的现场版和地块版。已有模板、方案和训练数据继续引用地块版 `1.0.0`。本批为草案业务表单新增 32 条现场观测关系，包含 12 条冠层覆盖度、6 条叶面积指数、13 条地上生物量和 1 条块茎干物质关系。新映射沿用现有发布审核。现有任务协议可验收已审核的点位字段，样方和单株目前用于规划。通用模型数据集仍接收地块种植季值，现场指标进入通用模型前需有对应尺度的装配规则。

初始化业务表单和采集项目录后，应用[现场观测尺度 SQL](manual-observation-scopes-20261125.sql)。用新字段保存点位及样方值，样方干物质入库需提供正的采样面积。草案表单版本更新到 `2026-11-25.draft.3`，既有字段可原样使用。验收覆盖新旧来源解析、作物适用范围、采样点标识、单株和样方的准确尺度、实际 SQL 正反例，以及旧模板保存和训练行为。科学口径依据 [USDA 田间植株采样规程](https://ars.usda.gov/ARSUserFiles/np212/Chapter%202.%20GRACEnet%20Plant%20Sampling%20Protocols.pdf) · [USDA 定点 LAI 实测案例](https://www.ars.usda.gov/research/publications/publication/?seqNo115=159893)。

在隔离 PostgreSQL 验收库连续应用两次增补 SQL，验证七种点位、样方、地块写入正反例。后端回归 255 项通过，包含点位 LAI 的任务下达、验收回读与地块训练输入拒绝。前端回归 155 项通过，局域网预览核对了玉米与马铃薯的作物筛选和不同观测尺度。

## 一、各层怎样关联

```mermaid
erDiagram
    CROP o|--o{ COLLECTION_ITEM_VERSION : "限定人工采集项"
    COLLECTION_ITEM_VERSION ||--o{ FORM_FIELD : "定义表单字段"
    COLLECTION_ITEM_VERSION ||--o{ ITEM_INDICATOR_BINDING : "登记适用指标"
    FORM_FIELD o|--o{ ITEM_INDICATOR_BINDING : "提供字段或派生成果"
    INDICATOR_DEFINITION ||--o{ ITEM_INDICATOR_BINDING : "引用同一指标版本"
    SOURCE_DEFINITION ||--o{ ITEM_INDICATOR_BINDING : "核对来源、规程和尺度"
```

| 层级 | 保存内容 | 决策归属 |
| --- | --- | --- |
| 作物主档 | `crop_code` 及作物身份。人工采集项引用作物，环境采集可声明适用作物通用。 | MLGrowth。真实业务记录仍需地块、采集点、作物、品种和日期。 |
| 采集项总表 `collection_item_versions` | `item_code + item_version`、采集分类、名称、作物适用范围、表单版本和存储映射。 | 业务采集目录。玉米、大麦各有人工项，气象、土壤和卫星各有第三方项。 |
| 采集字段明细 `collection_item_fields` | 表单字段、存储字段、观测尺度；区分观测、派生结果、原始证据或配置。 | 业务表单。同一个存储字段名在不同作物表出现时，仅凭同名无法证明测量一致。 |
| 采集项指标关系 `collection_item_indicators` | 采集项和指标、来源合同、观测尺度、实际字段、直接或派生方式、审核状态。 | 业务与模型中心一起审核。多对多的关系存这里，同一个指标可以关联多个作物项，一个采集项也可以提供多个指标。一个字段还可保留多条准确来源或版本关系。 |
| 指标定义、来源定义 | 科学名称、单位、指标定义版本，来源合同代码、版本、摘要、允许属性、测量规程和值性质。 | 现有系统输入指标库与来源合同。关系表保存准确引用。真实的土层、时间窗口、用途等采用值在研究方案中冻结。 |

这比把「是否适用」塞进字段详情更容易审核。例如「样品鲜重」可以是计算干物质的证据，科研可选的是审核过规程的干物质指标。空缺关系表示当前没有确认的映射。对于规则明确冲突的作物和特征，记录可解释的禁止条件，用于接口校验和诊断。 [Crop Ontology 的性状、方法与尺度](https://cropontology.org/about) · [现有准确来源合同](../modarchitect/contracts/research/catalog_bindings.py#L29)

## 二、对账结果

15 项现有人工指标中，13 项在作物表单草案找到同代码、同单位、兼容尺度的候选字段，共 57 条关系。另有 140 个表单字段出现位置，聚合为 98 个当前人工指标库未登记的字段代码，其中包括观测候选、换算结果、主档信息和原始称量证据。字段出现次数与指标定义数分别统计。字段适用性或写入通道未审核完成前，这些关系用于评审。现网人工指标 4 项有标准录入通道，11 项的尺度适配仍待接入。20 项第三方在系统目录中有适配通道，项目是否有授权、合格快照和可用时点仍另判。 [现网指标目录](https://api.sumfen.com/modarchitect/api/v1/model-center/research-inputs)

| 未登记的字段用途 | 不重复字段代码 | 在作物表中的出现次数 |
| --- | ---: | ---: |
| 可进一步评审的观测字段 | 73 | 97 |
| 经规程换算的结果 | 4 | 4 |
| 样本编号、称量、面积或刈割日期等原始证据 | 13 | 19 |
| 品类、用途等表单配置 | 8 | 20 |

### 15 项人工指标按作物反查

作物列是表单字段已经出现的候选位置。空列以「暂无」表示，不能据此判定生物学不适用。

| 现有指标 | 单位 / 科学尺度 | 已有字段的作物 | 补字段优先试点 | 现有目录通道 |
| --- | --- | --- | --- | --- |
| 地上生物量 `agb_kg_ha` | kg_ha / 地块种植季 | 苜蓿、大麦、牧草、玉米、扁蓿豆、马铃薯、油菜、水稻、大豆、甜菜、向日葵、甘薯、小麦 | 未列入首批缺口 | 有标准录入 |
| 冠层覆盖度 `canopy_cover` | fraction / 地块种植季 | 苍术、木薯、牧草、花生、玉米、中草药、扁蓿豆、马铃薯、洋葱、甜菜、甘薯、西瓜 | 未列入首批缺口 | 有标准录入 |
| 株高 `height_cm` | cm / 点位 | 大麦、木薯、蓖麻、菊芋、玉米、油菜、向日葵、小麦 | 苜蓿 | 待尺度适配 |
| 叶面积指数 `lai` | m2_m2 / 地块种植季 | 玉米、马铃薯、水稻、大豆、甜菜、小麦 | 未列入首批缺口 | 有标准录入 |
| 块茎干物质 `tuber_dm_kg_ha` | kg_ha / 地块种植季 | 马铃薯 | 未列入首批缺口 | 有标准录入 |
| 单株株高 `plant_height` | cm / 单株 | 棉花、豇豆、蚕豆、绿豆、水稻、大豆 | 未列入首批缺口 | 待尺度适配 |
| 单株茎粗 `stem_diameter` | mm / 单株 | 番茄 | 未列入首批缺口 | 待尺度适配 |
| 单株节间长 `internode_length` | cm / 单株 | 黄瓜 | 未列入首批缺口 | 待尺度适配 |
| 叶片长度 `leaf_length` | cm / 单株 | 小叶菜、烟草 | 未列入首批缺口 | 待尺度适配 |
| 叶片宽度 `leaf_width` | cm / 单株 | 烟草 | 未列入首批缺口 | 待尺度适配 |
| 单株总叶面积 `plant_leaf_area` | cm2_plant / 单株 | 暂无 | 番茄 | 待尺度适配 |
| 叶鲜重 `leaf_fresh_mass` | g_plant / 单株 | 小叶菜、烟草 | 未列入首批缺口 | 待尺度适配 |
| 茎鲜重 `stem_fresh_mass` | g_plant / 单株 | 暂无 | 番茄 | 待尺度适配 |
| 茎叶总鲜重实测 `stem_leaf_fresh_mass` | g_plant / 单株 | 番茄 | 未列入首批缺口 | 待尺度适配 |
| 商品果产量 `marketable_fruit_yield` | kg_m2 / 样方 | 黄瓜、番茄、西瓜 | 未列入首批缺口 | 待尺度适配 |

### 20 项第三方指标按来源归组

以下指标通过通用采集项适用于作物方案。科学尺度采用当前来源合同，表单联验依具体采集点、授权及实际来源支撑。

| 采集项 | 指标 | 单位 | 准确来源定义 |
| --- | --- | --- | --- |
| 气象采集 | 日最低气温 `temperature_minimum_daily` | `celsius` | `openmeteo_weather_temperature_minimum_daily@1.0.0` |
| 气象采集 | 日最高气温 `temperature_maximum_daily` | `celsius` | `openmeteo_weather_temperature_maximum_daily@1.0.0` |
| 气象采集 | 日平均气温 `temperature_mean_daily` | `celsius` | `openmeteo_weather_temperature_mean_daily@1.0.0` |
| 气象采集 | 日降水量 `precipitation_daily` | `mm` | `openmeteo_weather_precipitation_daily@1.0.0` |
| 气象采集 | 日太阳辐射 `solar_radiation_daily` | `kj_m2` | `openmeteo_weather_solar_radiation_daily@1.0.0` |
| 气象采集 | 2米日风速 `wind_speed_2m_daily` | `m_s` | `openmeteo_weather_wind_speed_2m_daily@1.0.0` |
| 气象采集 | 日露点换算水汽压 `vapour_pressure_daily` | `kpa` | `openmeteo_weather_vapour_pressure_daily@1.0.0` |
| 土壤采集 | 土壤容重 `soil_bdod` | `kg_dm3` | `soilgrids_reference_soil_bdod@2.0.0` |
| 土壤采集 | 土壤阳离子交换量 `soil_cec` | `cmol_kg` | `soilgrids_reference_soil_cec@2.0.0` |
| 土壤采集 | 土壤粗碎片体积分数 `soil_cfvo` | `percent` | `soilgrids_reference_soil_cfvo@2.0.0` |
| 土壤采集 | 土壤黏粒含量 `soil_clay` | `percent` | `soilgrids_reference_soil_clay@2.0.0` |
| 土壤采集 | 土壤pH（水提） `soil_phh2o` | `dimensionless` | `soilgrids_reference_soil_phh2o@2.0.0` |
| 土壤采集 | 土壤砂粒含量 `soil_sand` | `percent` | `soilgrids_reference_soil_sand@2.0.0` |
| 土壤采集 | 土壤粉粒含量 `soil_silt` | `percent` | `soilgrids_reference_soil_silt@2.0.0` |
| 土壤采集 | 土壤有机碳 `soil_soc` | `g_kg` | `soilgrids_reference_soil_soc@2.0.0` |
| 土壤采集 | 土壤10kPa持水量 `soil_wv0010` | `fraction` | `soilgrids_reference_soil_wv0010@2.0.0` |
| 土壤采集 | 土壤33kPa持水量 `soil_wv0033` | `fraction` | `soilgrids_reference_soil_wv0033@2.0.0` |
| 土壤采集 | 土壤1500kPa持水量 `soil_wv1500` | `fraction` | `soilgrids_reference_soil_wv1500@2.0.0` |
| 卫星采集 | 哨兵2红光反射率（B04） `sentinel2_red_reflectance` | `dimensionless` | `sentinelhub_sentinel2_red_reflectance@1.0.0` |
| 卫星采集 | 哨兵2近红外反射率（B08） `sentinel2_nir_reflectance` | `dimensionless` | `sentinelhub_sentinel2_nir_reflectance@1.0.0` |

### 29 个作物采集项按已有指标正查

末列为该表单规划字段中尚无人工目录身份的出现次数，包含原始证据、业务选项和可能的新指标。各字段完整见 SQL 的采集字段明细与业务表单 JSON。

| 作物采集项 | 物理表 | 已有指标字段 | 未登记字段数 |
| --- | --- | --- | ---: |
| 苜蓿茎叶与刈割 | `manual_obs_alfalfa` | `agb_kg_ha` | 5 |
| 苍术植株与根茎 | `manual_obs_atractylodes` | `canopy_cover` | 4 |
| 大麦植株与穗粒 | `manual_obs_barley` | `height_cm`、`agb_kg_ha` | 4 |
| 木薯植株与块根 | `manual_obs_cassava` | `height_cm`、`canopy_cover` | 5 |
| 蓖麻植株与蒴果籽实 | `manual_obs_castor` | `height_cm` | 4 |
| 棉花植株与棉铃 | `manual_obs_cotton` | `plant_height` | 5 |
| 豇豆植株与豆荚 | `manual_obs_cowpea` | `plant_height` | 6 |
| 黄瓜植株与商品果 | `manual_obs_cucumber` | `internode_length`、`marketable_fruit_yield` | 6 |
| 蚕豆植株与荚粒 | `manual_obs_fababean` | `plant_height` | 5 |
| 牧草群落与刈割 | `manual_obs_forage` | `canopy_cover`、`agb_kg_ha` | 4 |
| 花生植株与荚果 | `manual_obs_groundnut` | `canopy_cover` | 6 |
| 菊芋植株与块茎 | `manual_obs_jerusalem_artichoke` | `height_cm` | 4 |
| 小叶菜植株与商品叶 | `manual_obs_leafy_vegetable` | `leaf_length`、`leaf_fresh_mass` | 4 |
| 玉米植株与穗粒 | `manual_obs_maize` | `height_cm`、`canopy_cover`、`lai`、`agb_kg_ha` | 7 |
| 中草药植株与药用部位 | `manual_obs_medicinal_herb` | `canopy_cover` | 7 |
| 扁蓿豆茎叶与地上干物质 | `manual_obs_melilotoides` | `canopy_cover`、`agb_kg_ha` | 4 |
| 绿豆植株与荚粒 | `manual_obs_mungbean` | `plant_height` | 4 |
| 马铃薯植株与块茎干物质 | `manual_obs_potato` | `canopy_cover`、`lai`、`agb_kg_ha`、`tuber_dm_kg_ha` | 6 |
| 油菜植株与角果籽粒 | `manual_obs_rapeseed` | `height_cm`、`agb_kg_ha` | 4 |
| 水稻植株与稻穗籽粒 | `manual_obs_rice` | `plant_height`、`lai`、`agb_kg_ha` | 4 |
| 洋葱植株与鳞茎 | `manual_obs_seed_onion` | `canopy_cover` | 5 |
| 大豆植株与荚粒 | `manual_obs_soybean` | `plant_height`、`lai`、`agb_kg_ha` | 5 |
| 甜菜植株与干物质 | `manual_obs_sugarbeet` | `canopy_cover`、`lai`、`agb_kg_ha` | 7 |
| 向日葵植株与花盘籽实 | `manual_obs_sunflower` | `height_cm`、`agb_kg_ha` | 4 |
| 甘薯藤蔓与块根 | `manual_obs_sweetpotato` | `canopy_cover`、`agb_kg_ha` | 6 |
| 烟草植株与商品叶 | `manual_obs_tobacco` | `leaf_length`、`leaf_width`、`leaf_fresh_mass` | 3 |
| 番茄植株与果穗果实 | `manual_obs_tomato` | `marketable_fruit_yield`、`stem_diameter`、`stem_leaf_fresh_mass` | 5 |
| 西瓜藤蔓与果实 | `manual_obs_watermelon` | `canopy_cover`、`marketable_fruit_yield` | 3 |
| 小麦植株与穗粒 | `manual_obs_wheat` | `height_cm`、`lai`、`agb_kg_ha` | 4 |

## 三、容易混淆的指标

| 需求 | 现在怎样处理 | 录入或发布条件 |
| --- | --- | --- |
| 苜蓿、大麦都要株高 | 大麦已有 `height_cm` 点位字段。苜蓿列为待补字段并核对规程。现有 `stubble_height_cm` 记录刈割后的留茬。 | 若采用同一标准点位植株高度规程，可把同一 `height_cm` 关联两种作物。用 PEAQ 测样方内最高茎时，按最高茎和样方规则另行登记指标或准确方法。 [威斯康星大学苜蓿 PEAQ 规程](https://cropsandsoils.extension.wisc.edu/articles/estimating-alfalfa-rfv-in-the-field-using-peaq/) |
| 株高和单株株高 | `height_cm` 是点位，`plant_height` 是固定样株。穗位高 `ear_height_cm` 是玉米计划字段。 | 单株读数可按经批准的聚合规程形成点位结果。缺少样株归属或方法时不能把两列当同一指标。 |
| 根茎干重是否放到大麦 | 苍术 `rhizome_dry_mass_kg` 是根茎干重候选，大麦采集项没有该关系。 | 首批将这个计划指标归苍术，发布需明确根茎、干燥规程和样方口径。若做大麦根系研究，应另定义根系干重。 [药用部位来源](https://www.cmro.gov.hk/html/eng/useful_information/hkcmms/cmmlist.html) |
| 甜菜根干物质与马铃薯块茎干物质 | 甜菜 `root_sample_dry_mass_g` 是代表样的烘干重。马铃薯 `tuber_dm_kg_ha` 是标准目录中马铃薯专用的单位面积指标。菊芋虽有块茎，仍需适用规程。 | 甜菜需要独立登记贮藏根干物质指标，结合采收面积、鲜重和同一样本的干鲜重换算。玉米、大麦、甜菜和菊芋均不可借用马铃薯专用目录项。 |
| 番茄单株总叶面积、茎鲜重 | `plant_leaf_area` 和 `stem_fresh_mass` 已登记，全部 29 个草案表单均缺这两列。把番茄列为优先试点。 | 前者按单株全叶面积规程采集，后者仅称茎鲜重。现有 LAI、叶片长度、茎叶总鲜重不能替代。 |

其余同代码候选也须核对器官和规程。比如大麦、玉米和小麦表单都有 `grain_moisture_fraction`，可以研究共用一个登记定义，但发布前要统一分母口径、取样批次、方法和适用物种。甜菜与木薯表单的鲜根重量同为 kg，器官及采样规程仍须逐条登记。环境类指标按来源通用归组，不为 29 个作物重复登记 20 次。 [业务表单配置](crop-collection-business-forms-20261124.json)

## 四、第 4 步如何汇总

1. 整理实际需要的外部观测。包括输入因素、训练或验证的实测标签、报告引用的实测量。模型预测值由运行生成。派生指标沿已配置依赖确定真正需要的资料。
2. 使用方案作物、指标定义、准确来源版本与摘要和观测尺度查找关系。只允许已审核且发布的确切匹配进入正式采样计划。缺字段、待审核、来源未接通和多条冲突各自提示原因，不以模糊名称自动归组。
3. 显示按采集项归并后的行。相同项中按科学尺度、来源属性、时间与对象拆出子项，兼容时共用执行规则。保存准确目录版本和字段引用，旧方案可以回读原关系。

| 方案选项 | 第 4 步展示 | 预期结果 |
| --- | --- | --- |
| 玉米选点位株高、冠层覆盖度、日均温和日降水量 | 玉米植株与穗粒，气象采集。 | 两种人工观测尺度不合并执行，日均温与降水在同来源版本、同位置同日可一起取。 |
| 大麦选点位株高，尝试加入苍术根茎干重 | 大麦植株与穗粒。 | 株高有表单字段，苍术根茎干重不出现于大麦可采列表。 |
| 苜蓿选点位株高 | 评审清单显示苜蓿茎叶与刈割有待补字段。 | 待补字段不当作已发布的采样任务，现有留茬高度仍按原口径。 |
| 玉米或大麦采用两个不同深度的土壤 pH | 土壤采集下显示两个土层子项。 | 共用一个指标定义，土层快照和读取条件各自保留。 |

前述展示为关系审核通过后的预期。首轮 SQL 用于对账和评审，待审关系不授予新方案执行资格。 [正式采样计划设计](research-design-crop-collection-20261123.md#采集项怎样按类别呈现)

## 五、SQL 草案及验收

[采集项目录 SQL](crop-collection-item-catalog-20261124.sql) 以 [业务采集建表 SQL](crop-collection-business-forms-20261124.sql) 为前置，在同一草案模式补总表、字段明细、指标关系及只读视图 `collection_item_catalog_view`。脚本给每个采集项留准确表单版本，在关系上保存指标目录键和来源版本摘要。初始目录含 32 个采集项、222 条字段记录和 80 条指标关系。关系包括 57 条人工待审、20 条第三方来源匹配和 3 条待补字段。目录未发布。

2026-11-24 在隔离 PostgreSQL 18.4 用 `psql -X -v ON_ERROR_STOP=1 -f` 依次运行两份 SQL。核对了 35 个准确指标引用、苜蓿待补株高、大麦与苍术的字段适用关系、未审核条目筛除及试验审批后的玉米「四个指标、两个展示项」规则。审批试验已回滚。应用第 4 步的接口、企业表单及真实采集仍需联验。
