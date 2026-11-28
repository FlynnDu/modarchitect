# 作物类型与品种表单设计

本记录为 [现行版本改版设计](research-design-crop-collection-20261123.md) 提供作物目录证据和表单方案。核对日期为 2026-11-23。表单字段、农业性状和模型参数资格是后续实施的不同交付项。

## 已核实的目录与参数证据

- MLGrowth 公开作物接口返回 **29 个作物条目**，兼容字段为 `crop_name`。29 个名称按原样和不区分大小写比较均唯一，均符合 modarchitect 的代码格式。公开品种接口和作物内嵌列表均返回 **76 项**，品种号全部不同，内嵌品种的 `crop_code` 与所属 `crop_name`、`crop_id` 与所属 `id` 全部匹配。MLGrowth 初始数据库迁移声明作物 `crop_name` 和品种 `variety_no` 唯一。生产库约束未直连复核。 [作物 API](https://api.sumfen.com/mlgrowth/api/crops) · [品种 API](https://api.sumfen.com/mlgrowth/api/crops/varieties) · [表定义](<E:/CodexData/home/worktrees/enterprise-model-services/mlgrowth/alembic/versions/16f85edddfdd_init.py#L111>)
- 本地 MLGrowth 同步代码使用 PCSE 的 `Wofost81_WLP_CWB` 读取 YAML，展开品种参数后以 JSON 注册数据资产，再关联作物与品种。现有同步路径已有数据库身份和资产引用。作物目录接口返回品种关联的资产编号。详情与下载查到实物及摘要。现网准确同步版本、原始校准资料及模拟资格仍需从 MLGrowth 发布记录核实。 [同步入口](<E:/python/mlgrowth/src/pymlgrowth/wofost81_crop/script.py#L95>) · [上游格式](https://github.com/ajwdewit/WOFOST_crop_parameters/blob/master/README.rst)
- 本次固定上游 WOFOST 8.1 提交 `4b816681e9bf38bdf558a3964bafe7151ae00f3b`，读取 `crops.yaml` 和全部 23 个品类的 YAML，用安全解析展开锚点继承，对每个品种检查参数字段。公开上游与平台有 **18 个作物代码重合，11 个仅见于平台**。上游另有 `chickpea`、`millet`、`pigeonpea`、`sorghum`、`sugarcane`，当前平台未列出。平台与上游的玉米作物同码，品种名零匹配。名称匹配只能形成资产核对线索。 [固定上游索引](https://raw.githubusercontent.com/ajwdewit/WOFOST_crop_parameters/4b816681e9bf38bdf558a3964bafe7151ae00f3b/crops.yaml)
- 以公开上游展开后每个品种中「值、描述、单位」三元组为统计口径，23 类全量品种的键交集为 **58 项**。`TSUMEM`、`TSUM1`、`TSUM2` 是生育发育相关积温，`TBASEM` 是出苗过程相关温度基点。还包含插值表和离散设置，普通品种表单用不到这些字段。相同字段在不同生态型和品种里值不同，需要保留完整继承来源。 [马铃薯 YAML](https://raw.githubusercontent.com/ajwdewit/WOFOST_crop_parameters/4b816681e9bf38bdf558a3964bafe7151ae00f3b/potato.yaml) · [玉米 YAML](https://raw.githubusercontent.com/ajwdewit/WOFOST_crop_parameters/4b816681e9bf38bdf558a3964bafe7151ae00f3b/maize.yaml) · [甜菜 YAML](https://raw.githubusercontent.com/ajwdewit/WOFOST_crop_parameters/4b816681e9bf38bdf558a3964bafe7151ae00f3b/sugarbeet.yaml)

## 现网参数资产复核

通过线上作物目录里的 `variety.data_asset_no` 匹配数据集公开编号 `asset_no`，再以数字 `id` 读取公开详情，下载且仅核对公开参数 JSON。成功复核 **29 个作物、76 个品种、76 份资产**。原文件逐份计算 SHA-256。字段由 JSON 的实际参数键和类型生成，逐一与详情字段元数据核对，合计 81 个参数代码，按键和类型归为 6 种结构。完整清单保留参数字段、原资产单位、参考品种和摘要，供业务端按 `crop_code` 展开。 [线上作物目录](https://api.sumfen.com/mlgrowth/api/crops) · [机器可读模板](crop-variety-form-templates-20261123.json)

| 参数文件内容完全相同的分组 | 公开证据 |
| --- | --- |
| 苜蓿、牧草（2 个品种）、扁蓿豆 | [2646](https://api.sumfen.com/mlgrowth/api/datasets/2646)、[2655](https://api.sumfen.com/mlgrowth/api/datasets/2655)、[9](https://api.sumfen.com/mlgrowth/api/datasets/9)、[2653](https://api.sumfen.com/mlgrowth/api/datasets/2653) |
| 苍术、蓖麻、菊芋、中草药、向日葵 | [2656](https://api.sumfen.com/mlgrowth/api/datasets/2656)、[2647](https://api.sumfen.com/mlgrowth/api/datasets/2647)、[2652](https://api.sumfen.com/mlgrowth/api/datasets/2652)、[2654](https://api.sumfen.com/mlgrowth/api/datasets/2654)、[43](https://api.sumfen.com/mlgrowth/api/datasets/43) |
| 春大麦、玉米 | [1](https://api.sumfen.com/mlgrowth/api/datasets/1)、[2651](https://api.sumfen.com/mlgrowth/api/datasets/2651) |
| 黄瓜、番茄（2 个品种）、西瓜 | [2645](https://api.sumfen.com/mlgrowth/api/datasets/2645)、[2648](https://api.sumfen.com/mlgrowth/api/datasets/2648)、[3](https://api.sumfen.com/mlgrowth/api/datasets/3)、[2644](https://api.sumfen.com/mlgrowth/api/datasets/2644) |
| 小叶菜、洋葱 | [2650](https://api.sumfen.com/mlgrowth/api/datasets/2650)、[63](https://api.sumfen.com/mlgrowth/api/datasets/63) |

这 5 组共涉及 17 份资产。文件相同是实测事实，产生原因需要查导入记录和原始参数来源。用文件生成表单字段仍可推进。模拟审批需核对物种、品种、生态区、模型版本、文件来源及适用条件。文件不同的品种引用也须走模拟审核。

## 拟定统一品种表单及作物扩展

**身份由 MLGrowth 持有。** 对外统一 `crop_code`，值沿用旧 `crop_name`。短期由服务端适配旧响应，MLGrowth 再提供带 `crop_code` 和状态的正式投影。作物代码归一个权威目录，跨环境映射须经核对。发布后机器码固定，中文名或别名可以更新。新增作物时以统一代码格式、事务唯一约束及受控登记处理冲突。多企业创建品种时使用全局唯一 `variety_no`，同时保存归属和可见性，名称按业务规则在租户及作物范围内核对。旧公共品种接口继续只暴露公共记录，企业品种通过受权入口读写。

| 表单部分 | 最小内容与依据 |
| --- | --- |
| 公共身份 | 作物代码（只读）、品种名称、可选别名、来源及适用区域。记录创建企业与表单模板版本，服务端分配品种号。 |
| 作物阶段 | 统一字段结构包含阶段代码、顺序、可观察的判据、参考依据。各阶段是否适用由作物专属模板决定。品种有数据时可补适用条件及参考日数或积温，注明单位、条件和证据。实际出苗或开花时间由种植季观测记录。 |
| 可选模型参数 | 独立的准确模型和版本、生态型及基准品种、参数字段的类型和单位、来源与修订、参数资产摘要及验收状态。可从核实过的文件导入，保留继承和覆盖记录。发布时冻结完整有效参数，旧资产继续解析。 |

“发芽、开花、结果”可作为需求示例。建议从作物科学阶段手册派生用户可观察的字段。马铃薯可选出苗、结薯、块茎膨大、成熟。玉米可选出苗、抽雄或吐丝、灌浆、成熟。甜菜的地上叶片发展与贮藏根发育有各自口径。具体阶段代码、判据和适用区域由农业专家确认，品种用可选参考范围表达差异。WOFOST 的发育变量和积温通过机理模型参数合同引用。 [BBCH 生育阶段手册](https://www.julius-kuehn.de/publikationsreihen-des-jki/bbch-skala/p) · [佛罗里达大学马铃薯生育阶段](https://ask.ifas.ufl.edu/publication/HS183) · [玉米物候数据定义](https://sf.julius-kuehn.de/openapi/phase/)

推荐的最小数据结构：

| 对象 | 关键字段和约束 |
| --- | --- |
| 作物类型 | `crop_code` 唯一、显示名、状态、资料来源。沿用现作物主档或其兼容投影。 |
| 品种表单模板 | `crop_code + template_version` 唯一，公共字段 Schema、作物阶段定义、可选专属字段及参考资料。发给业务端用于渲染，回传后在服务端按相同版本校验。 |
| 品种 | `variety_no` 唯一、`crop_code`、归属、显示名、状态。已有号码和关联应保留。 |
| 品种资料版本 | 品种号、填写所用模板版本、字段值、来源和生效时间。更正形成新版本。 |
| 模型参数资产引用 | 品种号、模型/确切版本、来源、冻结后的参数摘要与资产 ID、适用条件、验证状态。参数资产沿用现有管理路径。 |

企业创建品种后可以用于授权地块和记录研究品种条件。若拟用于 WOFOST 模拟，仍须确认和登记准确的参数制品，以及可用的模拟组件。可先发布基础品种登记与表单契约，再增加参数导入及验证。新的作物也先登记同一公共结构，再审核专属阶段、作物指标关联和模型参数。

### 企业端按作物读取的建议契约

| 调用阶段 | 服务端行为 | 可验收结果 |
| --- | --- | --- |
| 企业选作物 | 调用拟新增的 `GET /api/crops/{crop_code}/variety-form-template`，从同一权威目录取得作物和已发布模板版本。 | 选择玉米返回 `maize` 的身份和 78 项参数字段结构。未知或不可新采用的作物给出明确信息。 |
| 保存品种档案 | 企业填写身份及可用资料。按租户控制访问，作物、模板版本和参数适用关系由服务端复核。 | 可先只建身份并用于采样。表单更换时，已保存记录能回读准确版本。 |
| 保存或审批参数 | 查看该作物允许的参数结构。提交时复核模型版本、字段与单位，附参考资产身份或外部证据。 | 参数草稿可逐步补齐。模拟资产发布验证完整参数、开关、插值曲线及来源资格，疑似复用或无科学证据的文件留待审核。 |

清单中的 `required` 反映参考文件中已出现的参数键。实际计算需要的字段以准确模型合同为准。数值和插值表来自参数合同，三维性状、田间采样字段和观测阶段使用独立定义。 [面向实施的采集表](crop-variety-and-collection-tables-20261123.md)

## 29 个作物的首批模板来源盘点

每个作物先采用同一公共身份与阶段结构。末列为实测字段数和一个代表数据集，阶段和适用指标仍需审核。破折号表示这个固定上游索引未列出该作物。品种名重合以机器名精确匹配。平台 76 份参数文件的详情和摘要已留证，具体来源版本及科学适用性仍待审核。

| 平台作物 | 平台品种数 | 固定上游品种数 | 精确同名数 | 实测参数字段数与公开示例 |
| --- | ---: | ---: | ---: | --- |
| 苜蓿 `alfalfa` | 1 | — | — | 78 字段 · [2646](https://api.sumfen.com/mlgrowth/api/datasets/2646) · 有跨作物重复资产 |
| 苍术 `atractylodes` | 1 | — | — | 78 字段 · [2656](https://api.sumfen.com/mlgrowth/api/datasets/2656) · 有跨作物重复资产 |
| 大麦 `barley` | 1 | 1 | 1 | 78 字段 · [1](https://api.sumfen.com/mlgrowth/api/datasets/1) · 有跨作物重复资产 |
| 木薯 `cassava` | 1 | 1 | 1 | 78 字段 · [2](https://api.sumfen.com/mlgrowth/api/datasets/2) |
| 蓖麻 `castor` | 1 | — | — | 78 字段 · [2647](https://api.sumfen.com/mlgrowth/api/datasets/2647) · 有跨作物重复资产 |
| 棉花 `cotton` | 1 | 1 | 1 | 78 字段 · [4](https://api.sumfen.com/mlgrowth/api/datasets/4) |
| 豇豆 `cowpea` | 1 | 1 | 1 | 80 字段 · [5](https://api.sumfen.com/mlgrowth/api/datasets/5) |
| 黄瓜 `cucumber` | 1 | — | — | 78 字段 · [2645](https://api.sumfen.com/mlgrowth/api/datasets/2645) · 有跨作物重复资产 |
| 蚕豆 `fababean` | 1 | 1 | 1 | 78 字段 · [6](https://api.sumfen.com/mlgrowth/api/datasets/6) |
| 牧草 `forage` | 2 | — | — | 78 字段 · [2655](https://api.sumfen.com/mlgrowth/api/datasets/2655) · 有跨作物重复资产 |
| 花生 `groundnut` | 1 | 1 | 1 | 78 字段 · [7](https://api.sumfen.com/mlgrowth/api/datasets/7) |
| 菊芋 `jerusalem_artichoke` | 1 | — | — | 78 字段 · [2652](https://api.sumfen.com/mlgrowth/api/datasets/2652) · 有跨作物重复资产 |
| 小叶菜 `leafy_vegetable` | 1 | — | — | 64 字段 · [2650](https://api.sumfen.com/mlgrowth/api/datasets/2650) · 有跨作物重复资产 |
| 玉米 `maize` | 1 | 7 | 0 | 78 字段 · [2651](https://api.sumfen.com/mlgrowth/api/datasets/2651) · 有跨作物重复资产 |
| 中草药 `medicinal_herb` | 1 | — | — | 78 字段 · [2654](https://api.sumfen.com/mlgrowth/api/datasets/2654) · 有跨作物重复资产 |
| 扁蓿豆 `melilotoides` | 1 | — | — | 78 字段 · [2653](https://api.sumfen.com/mlgrowth/api/datasets/2653) · 有跨作物重复资产 |
| 绿豆 `mungbean` | 1 | 1 | 1 | 78 字段 · [8](https://api.sumfen.com/mlgrowth/api/datasets/8) |
| 马铃薯 `potato` | 10 | 9 | 9 | 78 字段 · [2649](https://api.sumfen.com/mlgrowth/api/datasets/2649) |
| 油菜 `rapeseed` | 4 | 4 | 4 | 78 / 79 字段 · [19](https://api.sumfen.com/mlgrowth/api/datasets/19) |
| 水稻 `rice` | 9 | 9 | 9 | 77 字段 · [23](https://api.sumfen.com/mlgrowth/api/datasets/23) |
| 洋葱 `seed_onion` | 1 | 1 | 1 | 64 字段 · [63](https://api.sumfen.com/mlgrowth/api/datasets/63) · 有跨作物重复资产 |
| 大豆 `soybean` | 7 | 7 | 7 | 78 / 79 字段 · [32](https://api.sumfen.com/mlgrowth/api/datasets/32) |
| 甜菜 `sugarbeet` | 4 | 5 | 4 | 78 字段 · [39](https://api.sumfen.com/mlgrowth/api/datasets/39) |
| 向日葵 `sunflower` | 1 | 1 | 1 | 78 字段 · [43](https://api.sumfen.com/mlgrowth/api/datasets/43) · 有跨作物重复资产 |
| 甘薯 `sweetpotato` | 1 | 1 | 1 | 78 字段 · [44](https://api.sumfen.com/mlgrowth/api/datasets/44) |
| 烟草 `tobacco` | 1 | 1 | 1 | 78 字段 · [45](https://api.sumfen.com/mlgrowth/api/datasets/45) |
| 番茄 `tomato` | 2 | — | — | 78 字段 · [2648](https://api.sumfen.com/mlgrowth/api/datasets/2648) · 有跨作物重复资产 |
| 西瓜 `watermelon` | 1 | — | — | 78 字段 · [2644](https://api.sumfen.com/mlgrowth/api/datasets/2644) · 有跨作物重复资产 |
| 小麦 `wheat` | 17 | 17 | 17 | 78 字段 · [46](https://api.sumfen.com/mlgrowth/api/datasets/46) |

## 样例字段抽取

下表展示公开上游参数差异，供设计字段类型和单位使用。生产参数从准确资产引用随版本导入。

| 作物和示例品种 | `TBASEM`（℃） | `TSUMEM`（℃·日） | `TSUM1`（℃·日） | `TSUM2`（℃·日） |
| --- | ---: | ---: | ---: | ---: |
| 马铃薯 `Potato_701` | 3 | 170 | 150 | 1550 |
| 玉米 `Maize_VanHeemst_1988` | 10 | 70 | 750 | 859 |
| 甜菜 `Sugarbeet_601` | 3 | 90 | 650 | 1400 |
| 小麦 `Winter_wheat_101` | 0 | 120 | 543 | 1194 |

`DTSMTB` 等表格参数要保留成对数值、单位和插值约定。WOFOST 储藏器官分配参数服务于模拟过程。玉米籽粒、马铃薯块茎和甜菜贮藏根在采集目录里仍各用准确指标和规程。 [上游参数结构](https://github.com/ajwdewit/WOFOST_crop_parameters/blob/master/README.rst) · [马铃薯块茎](https://teagasc.ie/wp-content/uploads/2025/05/Growing-the-Potato-Crop.pdf) · [甜菜直根](https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/reducing-tillage-intensity-vegetable-crops)
