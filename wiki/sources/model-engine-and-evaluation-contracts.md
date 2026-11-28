# 模型引擎与评价合同的一手资料

核对日期：2026-11-26。本页为在线官方文档和原始论文的来源摘要；未下载引擎原件或验证候选引擎的运行。网页可能更新，实际接入仍需固定发行版、依赖、许可证和制品摘要。更广的候选及逐项链接见[本次一手证据](../../coding/agricultural-algorithm-evidence-20261126.md)。

## 引擎及其资料合同

| 来源与定位 | 可采用的结论 | 项目转用边界 |
| --- | --- | --- |
| PCSE 官方 [Available models](https://pcse.readthedocs.io/en/stable/available_models.html)、[Reference guide](https://pcse.readthedocs.io/en/stable/reference_guide.html) | 模型、生产水平与土壤实现有具体组合；作物、土壤、天气及农业管理是不同输入。 | 同一作物名不能证明品种参数适用于任意 WOFOST 修订；须核对确切模型类及参数。与[作物分类资料](fao-icc-and-pcse-crop-contracts.md)共同使用。 |
| APSIM 官方 [Versioning](https://docs.apsim.info/docs/technical-info/versioning)、[Write a manager script](https://docs.apsim.info/docs/usage/writemanagerscript/) | 引擎/文件版本需区分；Manager 支持 C# 脚本。 | APSIM 配置不能按安全的普通 JSON 直接交 API 进程执行，需受控脚本和隔离引擎。 |
| DSSAT 官方 [Tools and data overview](https://dssat.net/tools-data-overview/) | 工具、作物模型及天气、土壤、试验管理资料共同组成运行条件。 | 具体作物模块、遗传参数和文件版本需另做准确合同；未取得运行数据和制品时只列候选。 |
| scikit-learn 官方 [Model persistence](https://scikit-learn.org/stable/model_persistence.html) | 持久化格式的安全与依赖兼容各有条件；基于 pickle 的加载存在执行任意代码的风险。 | 模型状态也是受权制品；不在 API 反序列化用户提交的 pickle/joblib，不以文件扩展名判断安全。 |

上述架构和安全边界属于项目采用规则，不是声称官方引擎已接入本系统。农业适用范围仍需独立资料与评价。

## 评价定义与相互差异

- scikit-learn [`r2_score`](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.r2_score.html) 定义均值基线下的决定分数，允许负值，并说明恒定目标与 `force_finite` 的处理。项目采用“无定义则记录不可计算”，不能照搬库默认补为有限值的行为。
- 美国陆军工程兵团 HEC-HMS [Calibration Summary Statistics](https://www.hec.usace.army.mil/confluence/hmsdocs/hmstrm/calibration/calibration-summary-statistics) 列出 NSE、RSR、相关系数平方形式的 R² 及 PBIAS。该页明确 PBIAS 的正负方向与 Moriasi 2007 相反。因此只保存指标名称不够，须保存公式和版本。
- Moriasi 等（2007），*Model Evaluation Guidelines for Systematic Quantification of Accuracy in Watershed Simulations*，[论文正文](https://d38c6ppuviqmfp.cloudfront.net/documents/21988/moriasimodeleval_2006.pdf)，统计指标定义及评价建议部分：讨论流域流量、泥沙和养分模拟。其经验等级不是作物 LAI、鲜重、株高、产量的通用及格线。

同配对、同权重、同基准下 `r2_score = NSE`，以及采用平方和形式时 `RSR = sqrt(1−NSE)`，是依据上述公式的数学推导，不是新增的独立评价证据。具体项目口径与未实现部分见[模型类别与生命周期](../concepts/model-families-and-lifecycle.md)和[架构设计 §6](../../coding/agricultural-model-lifecycle-20261126.md#6-评价标准与参数校准)。

## 未决条件

本页没有给候选算法授予作物适用性或生产执行资格。引擎版本、完整字段/单位/范围、运行制品、许可及资料再分发条件仍需逐项核对。未知科学阈值不自行补齐；真实田间精度不能由协议测试或合成数据证明。
