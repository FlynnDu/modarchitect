# 作物品种模板与采集项整理表

核对日期为 2026-11-23。参数字段取自 MLGrowth 当前公开资产。采集项、数据表和字段适用关系为设计稿，待农艺和业务确认后发布。现行版本改动优先，v5 暂停。 [改版设计](research-design-crop-collection-20261123.md) · [资产核对](crop-variety-template-inventory-20261123.md)

## 一、企业新增品种时怎样拿到对应作物模板

按线上 `crop_code` 整理了 **29 份作物模板、76 条品种资产引用、6 套参数结构**。企业选「玉米」后，服务端按 `maize` 和模板版本返回公共登记字段，以及玉米对应的机理参数字段清单。JSON 里可直接查看 `templates_by_crop_code.maize`，顺着 `profile_options` 找到玉米资产的 78 个参数字段。 [机器可读模板](crop-variety-form-templates-20261123.json) · [线上作物目录](https://api.sumfen.com/mlgrowth/api/crops) · [线上玉米资料](https://api.sumfen.com/mlgrowth/api/datasets/2651)

| 企业表单 | 字段与来源 | 校验 |
| --- | --- | --- |
| 作物与品种身份 | 只读 `crop_code`、模板版本，填写品种名，可补学名、区域、生产用途和资料来源。 | 服务端确认作物及模板版本，从登录态取得企业归属并分配 `variety_no`。企业可先登记品种用于采集。 |
| 作物物候参考 | 按作物配置可观察的阶段，例如玉米抽雄、吐丝，马铃薯块茎形成，甜菜根部发育和收获。品种参考日数或积温注明条件和证据。 | 阶段判据经农艺确认，实际发生日期记在种植季观测中。作物阶段表与机理参数表分别版本化。 [BBCH 生育阶段手册][bbch] |
| 机理参数 | 展示所选作物参数字段的名称、类型和原资产单位。比如玉米的 `TBASEM`（出苗基础温度）、`TSUMEM`（出苗积温）、`TSUM1` / `TSUM2`（开花前后发育积温）、`DTSMTB`（温度和发育增量对照表）。 | 表单从空白开始。企业提供参数来源和适用条件，经准确模型合同校验及审核后，获得对应模拟资格。表函数按数值对编辑，入库前校验轴及编码。 [WOFOST 参数结构][wofost] |
| 参数资产来源 | 每份线上参考的品种名、公开数据集编号、SHA-256 和字段结构都可回查。 | 5 组跨作物文件字节相同，均标为待核验。玉米 `maize` 与春大麦 `Spring_barley_301` 同文件内容，依据现有玉米字段结构可生成表单，参考数值不能自动采用。 [玉米资产](https://api.sumfen.com/mlgrowth/api/datasets/2651) · [春大麦资产](https://api.sumfen.com/mlgrowth/api/datasets/1) |

拟新增的 MLGrowth 接口为 `GET /api/crops/{crop_code}/variety-form-template`。企业端和模型中心共用同一版本契约，服务端按作物选择可用结构。油菜、水稻、大豆各出现两种资产字段结构，模板应让用户按明确的模型合同或审核过的参考选择。禁用未经确认的旧参数默认值。 [资产及模板接口细节](crop-variety-template-inventory-20261123.md)

## 二、按作物设计人工采集项

先判断**采什么器官、在哪个阶段、按什么对象和规程测**，再决定表单上的字段。作物是人工采集目录的一级类别，使用 `crop_code` 关联研究方案。下表的采集项名称依据作物的生产用途和主要观测器官拟定，每行对应一张独立业务数据表。株高、覆盖度、鲜重等可作为作物表单中的字段，同名字段只有在器官、规程、单位和尺度一致时才共用指标代码。 [FAO 作物分类][icc] · [FAO 作物描述符][fao] · [Crop Ontology 的性状、方法与尺度][co]

### 2.1 线上 29 类作物的人工采集目录

「已有指标候选」表示线上定义可在所列取数口径下评审采用，具体作物适用关系尚待配置。新增采集指标采用下表候选定义，登记后方可加入模型。谷物用穗粒规程，商品果分批果实规程，地下器官使用破坏性采收规程，饲草以刈割事件和再生周期统计。 [线上指标目录](https://api.sumfen.com/modarchitect/api/v1/model-center/research-inputs) · [各作物性状字典][traits] · [BBCH 生育阶段手册][bbch]

| 作物 | 人工采集项与独立业务表（拟） | 按作物特征设计的候选采集字段 | 已有指标候选与来源依据 |
| --- | --- | --- | --- |
| 苜蓿 `alfalfa` | 苜蓿茎叶与刈割 · `manual_obs_alfalfa` | 再生期，按茬记刈割日期、留茬高度、样方刈割鲜重、干物质率和干物质产量。 | `agb_kg_ha` 按地块期次与规程核对。 [苜蓿剪样规程][alfalfa] |
| 苍术 `atractylodes` | 苍术植株与根茎 · `manual_obs_atractylodes` | 确认药材基原，记植株生育期、采收时根茎鲜重、干重、干燥批次；根茎单独计量。 | `canopy_cover`。 [香港中药材标准名录][herb] |
| 大麦 `barley` | 大麦植株与穗粒 · `manual_obs_barley` | 分蘖至抽穗记有效穗密度，灌浆或成熟记穗粒数、千粒重、籽粒含水率。 | `height_cm`、`agb_kg_ha`。 [大麦阶段与性状][bbch] |
| 木薯 `cassava` | 木薯植株与块根 · `manual_obs_cassava` | 生长期记株高，收获按样株记录块根数量和鲜重，另记干物质率与样方换算产量。 | `height_cm`、`canopy_cover`。 [FAO 木薯描述符入口][fao] |
| 蓖麻 `castor` | 蓖麻植株与蒴果籽实 · `manual_obs_castor` | 进入结实期后记录果穗层次，分批采收记录蒴果数量、脱粒后种子质量和含水率。 | `height_cm`。 [蓖麻性状字典][traits] |
| 棉花 `cotton` | 棉花植株与棉铃 · `manual_obs_cotton` | 现蕾与结铃后记录果枝数、单株铃数、吐絮比例；采收记籽棉质量，轧花后按需记皮棉质量。 | `plant_height`。 [CottonGen 性状字典][traits] |
| 豇豆 `cowpea` | 豇豆植株与豆荚 · `manual_obs_cowpea` | 鲜荚用途按批记商品荚数量、荚长及鲜重。干籽用途记荚粒数和脱粒籽粒重。 | `plant_height`。 [IITA 豇豆性状字典][traits] |
| 黄瓜 `cucumber` | 黄瓜植株与商品果 · `manual_obs_cucumber` | 记主蔓长度和节位。连续采果按批记录商品果数量、果长、鲜重和分级。 | `internode_length`、`marketable_fruit_yield`（样方，须明确商品标准）。 [果菜生长阶段][vegetable] |
| 蚕豆 `fababean` | 蚕豆植株与荚粒 · `manual_obs_fababean` | 记开花及结荚期、每株荚数、每荚粒数。鲜收或干收由生产用途指定，质量按相应状态登记。 | `plant_height`。 [ICARDA 蚕豆性状字典][traits] |
| 牧草 `forage` | 牧草群落与刈割 · `manual_obs_forage` | 先声明单播物种或混播组成，再按样方记录覆盖度、物种比例、刈割批次、鲜重与干物质。 | `canopy_cover`、`agb_kg_ha` 按规程核对。 [牧草取样与干物质][forage] |
| 花生 `groundnut` | 花生植株与荚果 · `manual_obs_groundnut` | 挖样时记成熟荚数、干荚重和脱壳籽仁重，分别计算单位面积荚果产量和出仁率。 | `canopy_cover`。 [ICRISAT 花生性状字典][traits] |
| 菊芋 `jerusalem_artichoke` | 菊芋植株与块茎 · `manual_obs_jerusalem_artichoke` | 植株长势，采收时块茎数、块茎鲜重、块茎干重及面积。登记菊芋专属量测合同。 | `height_cm`。 [菊芋块茎观测][artichoke] |
| 小叶菜 `leafy_vegetable` | 小叶菜植株与商品叶 · `manual_obs_leafy_vegetable` | 先确认实际物种、采收是叶片还是整株。按用途记录叶长、商品部位鲜重、等级和批次。 | `leaf_length`、`leaf_fresh_mass`；叶鲜重使用单株合同。 [FAO 叶菜分类][icc] |
| 玉米 `maize` | 玉米植株与穗粒 · `manual_obs_maize` | 按阶段记录抽雄、吐丝，样株记株高、穗位高。收获记样方果穗数、脱粒籽粒质量和含水率。鲜食穗需单独口径。 | `height_cm`、`canopy_cover`、`lai`、`agb_kg_ha`。 [CIMMYT 玉米穗位测量定义][maize] |
| 中草药 `medicinal_herb` | 中草药植株与药用部位 · `manual_obs_medicinal_herb` | 先确定物种、药材名、药用器官和适用标准，再开放该器官的采收期、鲜重、干重与处理记录。 | `canopy_cover` 等通用指标按实际材料确认。 [药材器官和标准索引][herb] |
| 扁蓿豆 `melilotoides` | 扁蓿豆茎叶与地上干物质 · `manual_obs_melilotoides` | 主档核实学名后登记。若确认为花苜蓿且用途为饲草，按样方记株丛覆盖、刈割鲜重和干重。 | `canopy_cover`、`agb_kg_ha`。 [中国植物志学名与别名][melilotoides] |
| 绿豆 `mungbean` | 绿豆植株与荚粒 · `manual_obs_mungbean` | 开花至结荚期观测，按采收批次记每株成熟荚数、每荚粒数、百粒重和含水率。 | `plant_height`。 [绿豆性状字典][traits] |
| 马铃薯 `potato` | 马铃薯植株与块茎干物质 · `manual_obs_potato` | 出苗、结薯、块茎膨大期观测地上长势。采收测样方块茎个数、鲜重、烘干样品重和面积。 | `canopy_cover`、`lai`、`agb_kg_ha`、`tuber_dm_kg_ha`。 [马铃薯生育和结薯][potato] |
| 油菜 `rapeseed` | 油菜植株与角果籽粒 · `manual_obs_rapeseed` | 抽薹开花期记生育进程，结实后抽样记角果数、每角果籽粒数、千粒重及含水率。 | `height_cm`、`agb_kg_ha`。 [Brassica 性状字典][traits] |
| 水稻 `rice` | 水稻植株与稻穗籽粒 · `manual_obs_rice` | 秧苗、分蘖、抽穗、成熟阶段分开。按约定样本记有效穗数、每穗粒数、结实率和籽粒质量。 | `plant_height`、`lai`、`agb_kg_ha`。 [FAO 稻作描述符入口][fao] |
| 洋葱 `seed_onion` | 洋葱植株与鳞茎 · `manual_obs_seed_onion` | 商品鳞茎用途记叶数、鳞茎直径、鲜重和成熟判据。制种用途另审花序和采种口径。 | `canopy_cover`。 [洋葱鳞茎观测与采收][onion] |
| 大豆 `soybean` | 大豆植株与荚粒 · `manual_obs_soybean` | 开花、结荚、籽粒充实分开。采收记每株荚数、荚粒数、百粒重、含水率；鲜食用途单列。 | `plant_height`、`lai`、`agb_kg_ha`。 [IITA 大豆性状字典][traits] |
| 甜菜 `sugarbeet` | 甜菜植株与干物质 · `manual_obs_sugarbeet` | 地上叶丛覆盖与地上干物质单独测。采收时测贮藏根鲜重、有效采样面积、根样鲜重和烘干重。制糖用途可补糖度和测定方法。 | `canopy_cover`、`lai`、`agb_kg_ha`；贮藏根干物质须新登记。 [甜菜贮藏根依据][beet] |
| 向日葵 `sunflower` | 向日葵植株与花盘籽实 · `manual_obs_sunflower` | 开花、成熟观测，按株或样方记花盘直径、饱满籽实比例、脱粒籽实质量及含水率。 | `height_cm`、`agb_kg_ha`。 [向日葵性状字典][traits] |
| 甘薯 `sweetpotato` | 甘薯藤蔓与块根 · `manual_obs_sweetpotato` | 地上记藤蔓长势和覆盖度。采收按商品与非商品记录块根个数、鲜重、干物质率。 | `canopy_cover`、`agb_kg_ha`。 [国际马铃薯中心甘薯观测规程][sweetpotato] |
| 烟草 `tobacco` | 烟草植株与商品叶 · `manual_obs_tobacco` | 记录叶位和采叶批次，测叶长、叶宽、鲜叶重；烘烤后单记重量与等级。 | `leaf_length`、`leaf_width`、`leaf_fresh_mass`。 [FAO 作物分类][icc] |
| 番茄 `tomato` | 番茄植株与果穗果实 · `manual_obs_tomato` | 开花和结果期记果穗与坐果数。每采收批次记商品果数、质量及分级，研究茎叶时按株另测。 | `marketable_fruit_yield`、`stem_diameter`、`stem_leaf_fresh_mass`。 [BBCH 与果菜阶段][bbch] |
| 西瓜 `watermelon` | 西瓜藤蔓与果实 · `manual_obs_watermelon` | 伸蔓、坐果至成熟记录藤蔓覆盖、每株果数、成熟果鲜重与商品等级。 | `canopy_cover`、`marketable_fruit_yield`。 [FAO 瓜类分类][icc] |
| 小麦 `wheat` | 小麦植株与穗粒 · `manual_obs_wheat` | 分蘖、拔节、抽穗和灌浆分阶段。成熟时记有效穗密度、穗粒数、千粒重及含水率。 | `height_cm`、`lai`、`agb_kg_ha`。 [小麦 BBCH 与性状字典][bbch] |

补充边界。甜菜采收器官为贮藏根，木薯和甘薯采块根，马铃薯和菊芋采块茎，洋葱可采鳞茎。系统现有 `tuber_dm_kg_ha` 按马铃薯破坏性采样规程定义。即使菊芋也有块茎，采用前仍需核对器官、方法和样本条件，为菊芋登记合适的指标合同。牧草、小叶菜和中草药是目录宽类别，品种登记或采集配置必须补实际物种和用途，再开放具体器官字段。 [甘薯与马铃薯器官区别][cip] · [菊芋][artichoke] · [甜菜][beet]

### 2.2 玉米、甜菜与马铃薯怎样建表

| 作物表 | 公共观测与采收子表单 | 拟新增字段示例 | 下游口径 |
| --- | --- | --- | --- |
| `manual_obs_maize` | 株高子表单保存点位与 `height_cm`。果穗/籽粒子表单按样方、批次保存。 | 穗位高（cm，单株）、果穗数（个，样方）、脱粒后籽粒重（kg，样方采收批）、实测含水率与计量基准、有效采收面积（m²）。 | 需要单位面积产量时，按目标含水率、有效面积和明确公式换算，保留原始质量。预测株高仍用其同尺度的实测标签。 |
| `manual_obs_sugarbeet` | 地上调查与贮藏根采收分别记录，采收子表单保存称重样本。 | 贮藏根鲜重（kg，样方批次）、根样鲜重和烘干重（g，同一样品）、有效采收面积（m²）。 | 根据同规程代表样的干鲜重比例和面积计算贮藏根干物质。现行地上生物量指标单独保留。 |
| `manual_obs_potato` | 冠层调查与地下块茎采收可在同一采集项下分时执行。 | 样方薯块总重（kg）、有效面积（m²）、测含量的样薯鲜重和干重（g）、规程版本。 | 按现有采样规程形成地块种植季尺度的 `tuber_dm_kg_ha`。 [线上指标合同](https://api.sumfen.com/modarchitect/api/v1/model-center/research-inputs) |

| 层级 | 表结构和约束 |
| --- | --- |
| 每作物一张人工业务表 | 每张表固定企业、地块、种植季、采样对象类型与 ID、观测时间、作物品种、采集项与表单版本、规程、单位、质量、记录 ID 和修订。按作物配置列或经版本校验的专属字段。一次记录只有一个科学尺度。 |
| 表与指标的关联 | 注册表预先声明 `crop_code → 采集项版本 → 允许的指标 / 字段 → 业务表`。同一份配置用来渲染页面和校验提交。新增物理表走正式迁移，查询由服务端受控映射。 |
| 跨作物查询与兼容 | 各表复用主键、租户隔离、权限、修订和审计约束，经适配统一提供观测读取。既有地块种植季录入和旧方案保持可读。模型仍读已有标准输入合同，不直接拼接业务表。 |

线上人工类目录已登记 **15 项指标**。其中 `agb_kg_ha`、`canopy_cover`、`lai`、`tuber_dm_kg_ha` 有地块种植季标准录入口径。其余 11 项保留点位、单株或样方尺度；接入需真实适配，其中 `height_cm` 为点位株高，`plant_height` 为单株株高，`marketable_fruit_yield` 为样方商品果产量。 [线上指标目录](https://api.sumfen.com/modarchitect/api/v1/model-center/research-inputs)

### 2.3 三维表型是一项独立采集

| 环节 | 人员、任务和记录 |
| --- | --- |
| 现场采样 | 业务平台派发「三维表型采集」任务。操作者在指定地块采集点对目标样株或样方拍多视角图片，按规程提供尺度标定和重叠视角，提交采集时间、对象 ID 和影像组。 |
| 三维重建 | 影像入库和质量检查后，重建应用产生独立任务，回传影像组 ID、重建版本、标定信息、制品和质量。失败可重新处理或补拍。 |
| 指标接入 | 绑定实际重建支持的指标、对象尺度及版本。覆盖度须定义投影范围和计算方法。只有通过标定、质量检查和来源接入验收的结果才进入数据集。田间尺测与三维估测保留各自的方法和证据。 |

采样计划把它展示为**现场拍摄**，真实流程是「采集点派单 → 人员多视角拍摄 → 应用三维重建 → 发布质量合格的性状数据」。当前接入能力仍须核实企业任务、重建回调及可用指标。长势分析、苗情监控等平台结果消费，以及物联网观测接入，保留各自的来源合同。 [多视角重建与表型测量研究][mvs]

### 2.4 第三方自动采集

固定自动采集目录只放**气象、土壤、卫星**。线上登记 7 项气象、11 项土壤、2 项卫星变量，实际取数受账户、授权对象、数据到货及制品约束。生物所有真实气象证据，土壤和卫星有隔离环境取数证据，生物所卫星 NDVI 配对制品待接入。 [线上系统输入目录](https://api.sumfen.com/modarchitect/api/v1/model-center/research-inputs) · 部署验证记录由运维单独保存 · 部署验证记录由运维单独保存

| 采集项 | 来源与记录 | 任务口径 |
| --- | --- | --- |
| 气象采集 | Open-Meteo，授权地块参考位置、业务日期、来源版本、变量和单位。 | 上海业务日。相同位置、版本和日期窗口可合并取数，迟到可补采。 |
| 土壤采集 | SoilGrids WCS，参考像元、土层、统计方法和产品版本。 | 静态网格参考。按配置、边界或产品变化及授权触发更新。目前六个土层可选，统计方法固定 `mean`。 |
| 卫星采集 | Sentinel-2 L2A，场景 ID、实际过境时间、像元范围、波段和质量。 | 按合格场景采集。NDVI 取合格的同景波段处理；无场景时记录缺口。 |

| 自动类别 | 指标与代码 | 单位代码 | 时间口径 |
| --- | --- | --- | --- |
| 气象 | 日最低气温 `temperature_minimum_daily` | `celsius` | 日值 |
| 气象 | 日最高气温 `temperature_maximum_daily` | `celsius` | 日值 |
| 气象 | 日平均气温 `temperature_mean_daily` | `celsius` | 日值 |
| 气象 | 日降水量 `precipitation_daily` | `mm` | 日值 |
| 气象 | 日太阳辐射 `solar_radiation_daily` | `kj_m2` | 日值 |
| 气象 | 2米日风速 `wind_speed_2m_daily` | `m_s` | 日值 |
| 气象 | 日露点换算水汽压 `vapour_pressure_daily` | `kpa` | 日值 |
| 土壤 | 土壤容重 `soil_bdod` | `kg_dm3` | 静态参考 |
| 土壤 | 土壤阳离子交换量 `soil_cec` | `cmol_kg` | 静态参考 |
| 土壤 | 土壤粗碎片体积分数 `soil_cfvo` | `percent` | 静态参考 |
| 土壤 | 土壤黏粒含量 `soil_clay` | `percent` | 静态参考 |
| 土壤 | 土壤pH（水提） `soil_phh2o` | `dimensionless` | 静态参考 |
| 土壤 | 土壤砂粒含量 `soil_sand` | `percent` | 静态参考 |
| 土壤 | 土壤粉粒含量 `soil_silt` | `percent` | 静态参考 |
| 土壤 | 土壤有机碳 `soil_soc` | `g_kg` | 静态参考 |
| 土壤 | 土壤10kPa持水量 `soil_wv0010` | `fraction` | 静态参考 |
| 土壤 | 土壤33kPa持水量 `soil_wv0033` | `fraction` | 静态参考 |
| 土壤 | 土壤1500kPa持水量 `soil_wv1500` | `fraction` | 静态参考 |
| 卫星 | 哨兵2红光反射率（B04） `sentinel2_red_reflectance` | `dimensionless` | 实际过境单景 |
| 卫星 | 哨兵2近红外反射率（B08） `sentinel2_nir_reflectance` | `dimensionless` | 实际过境单景 |

### 2.5 配置采样计划与验收

| 确认场景 | 在计划中看到的采集项 | 执行与验收 |
| --- | --- | --- |
| 玉米方案选人工株高、人工覆盖度、日均温、日降水量 | 「玉米植株与穗粒」「气象采集」 | 玉米采集项仅启用所选字段，点位株高和地块覆盖度可分子任务。气象同位置同业务日可一次取两项。 |
| 玉米方案选同一三维应用产生的株高和覆盖度，并选两项气象指标 | 「三维表型采集」「气象采集」 | 现场派单按规则生成一组影像任务。重建后各指标按合同映射。若二者的对象或精度要求不同，保留各自规则。 |
| 同日两条独立有效株高 100 cm、110 cm | 同一玉米采集对象的两条原始记录 | 选择算术平均时生成 105 cm。若 110 cm 是更正，读取最新有效修订。保留原始引用和聚合版本。 |
| 在甜菜方案尝试提交马铃薯块茎干物质 | 「甜菜植株与干物质」仅出现该作物适用指标 | UI 隐藏该指标，直接请求 API 也拒绝。贮藏根干物质采用独立指标。 |
| 草稿确认了自动气象项并配置日程 | 确认页显示规则，发布后可回读 | 应用到受权地块和实际种植季才派发。采集任务完成后生成来源快照，模型运行按封存数据独立触发。v5 恢复后可用同一快照进行可重试的业务回传。 |

[改版与执行规则](research-design-crop-collection-20261123.md) · [v5 暂停与恢复条件](v5-data-and-scheduled-model-20261123.md)

## 三、数据库建表脚本

[PostgreSQL 建表草案](crop-variety-and-collection-schema-20261124.sql) 对应本表。脚本在独立的 `crop_collection_draft` 模式创建作物观测表、品种模板和版本、采集项、采样计划、三维表型和第三方快照结构。真实接入以 MLGrowth 作物与品种主档、业务地块与种植季、modarchitect 已有来源证据为准。业务身份引用及授权由接入服务校验。

2026-11-24 在 PostgreSQL 16.15 的隔离容器中用 `psql -X -v ON_ERROR_STOP=1 -f` 执行建表脚本，确认生成 29 张实际作物表和 20 条第三方指标定义。样例覆盖同日多次观测、修订与上海业务日、跨作物与跨企业任务拒绝、三维重建制品、土层和单位校验。样例事务已回滚。正式接入仍需依据各自服务的授权及迁移流程落地。

## 四、线上业务表单交付

[业务表单配置 JSON](crop-collection-business-forms-20261124.json) 包含 29 种人工表单和 3 种第三方采集表单。两类通过 `required_collection_context_fields` 读取五项通用上下文，按本次任务的实际观测尺度确定采集点必填条件。名称、控件、单位、可见条件和校验规则由配置驱动。 [drawDB 可编辑图](crop-collection-business-forms-20261124.drawdb.json)

[带中文注释的业务建表 SQL](crop-collection-business-forms-20261124.sql) 与 drawDB 均含 32 张表，包括 `third_party_form_records`。同一份静态土壤快照可关联不同日期。同一业务上下文无点位时仍具有唯一归档。已在隔离 PostgreSQL 18.4 执行，核对列名、五项上下文约束、点位及地块尺度、来源日期和企业范围。

研究方案用[采集项目录的总表、字段和指标关系](crop-collection-indicator-mapping-20261124.md)关联此处的业务表单和系统指标库。外层第 4 步按已选的准确来源和科学尺度汇总采样计划。

| 公共上下文 | 提交字段 | 业务规则 |
| --- | --- | --- |
| 地块 | `field_ref` | 从企业有权限的地块中选。 |
| 采集点 | `point_ref` | 点位、单株或样方观测必填，地块种植季人工观测留空。地块第三方快照可留空，按授权地块及来源合同解析，并保留实际网格、像元或过境场景。 |
| 作物类型 | `crop_code` | 使用 MLGrowth 作物代码，与地块种植季核对。 |
| 作物品种 | `variety_no` | 按作物类型筛选 MLGrowth 品种，并核对品种与种植季。 |
| 日期 | `business_date` | 北京时间业务日。人工观测保留实测时间，气象按此日取日值，土壤在该日期下引用静态快照，卫星保留实际过境时间。 |

| 业务表单 | 渲染与提交 |
| --- | --- |
| 按作物的人工采集 | 用 `crop_code` 找到唯一表单，按点位、单株、样方或地块种植季展示字段。例如玉米点位展示株高，样方展示果穗数和籽粒质量。甜菜样方填写贮藏根鲜重、有效面积及称重样本。后端复核适用字段和条件校验，并通过地块、日期和作物品种解析种植季。 |
| 第三方采集 | 显示气象、土壤、卫星各自的指标与来源选项。气象取对应业务日，土壤选择土层，卫星按日期检索实际场景。量值、单位和来源证据由服务端回显。 |

业务端可用 JSON 生成表单草稿。正式写入前需在存储和接口联验中确认独立采集点的映射、品种必填和业务日期口径，候选指标按批准规程启用。2026-11-24 只读核对 249，数据库迁移为 `0009`，未发现 `crop_collection_draft` 或 `manual_obs_*` 表。关系图对应设计草案。

[wofost]: https://github.com/ajwdewit/WOFOST_crop_parameters/blob/master/README.rst
[icc]: https://www.fao.org/statistics/caliper/classifications/icc/en
[fao]: https://glis.fao.org/glis/static/en/cropdesc.html
[bbch]: https://www.julius-kuehn.de/publikationsreihen-des-jki/bbch-skala/p
[co]: https://cropontology.org/about
[traits]: https://cropontology.org/
[alfalfa]: https://extension.umn.edu/agriculture/crop-production/forages/alfalfa-scissors-cut-sampling-procedure
[herb]: https://www.cmro.gov.hk/html/eng/useful_information/hkcmms/cmmlist.html
[vegetable]: https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/irrigation-strategies-for-vegetables
[forage]: https://extension.umn.edu/agriculture/crop-production/forages/measuring-forage-quality
[artichoke]: https://horticulture.oregonstate.edu/oregon-vegetables/artichoke-jerusalem
[maize]: https://cropontology.org/term/CO_322%3A0000179
[melilotoides]: https://www.iplant.cn/info/Medicago%20ruthenica?id=2A3EF1F4E61C3491
[potato]: https://ask.ifas.ufl.edu/publication/HS183
[onion]: https://extension.umn.edu/garden-and-home/yard-and-garden/gardening-in-minnesota/growing-onions
[beet]: https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/reducing-tillage-intensity-vegetable-crops
[sweetpotato]: https://www.sweetpotatoknowledge.org/wp-content/uploads/2021/11/BMGF-1405-Standard-Operating-Procedures-for-Sweetpotato-Breeding-Data-Management_4.pdf
[cip]: https://cipotato.org/sweetpotato/
[mvs]: https://www.frontiersin.org/journals/plant-science/articles/10.3389/fpls.2022.897746/full
