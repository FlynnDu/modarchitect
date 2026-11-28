# Pasley 等人的作物模型构建综述

Pasley, H., Brown, H., Holzworth, D., Whish, J., Bell, L., & Huth, N. (2023). *How to build a crop model. A review*. *Agronomy for Sustainable Development*, 43, 2. 2022 年 12 月 29 日在线发表，编入 2023 年第 43 卷。原文第 11 页标明 CC BY 4.0。 [本地 PDF](../s13593-022-00854-9.pdf) · [DOI](https://doi.org/10.1007/s13593-022-00854-9)

- 来源类型为方法综述，综合已有文献及建模实践，主要涉及作物系统框架中的过程模型，案例以 APSIM 为主。
- 原件 SHA-256 为 `5c71cbbe4a27cf14a1431a45ec5b5892f65e82aa0da6eee792fa0528aa3cf2a2`。
- 下文页码采用本地 PDF 页序，共 12 页。

## 论文主张及定位

图 1 用三条原则贯穿三个工作环节。先概念化研究问题、过程依赖和可能的误差来源。再围绕关键观测简化建模，依次校准过程，并使用互补的测试。最后按目标用户和用途判断资料是否够用、模型复杂度是否合适、结果适用于哪些条件。 [原文第 2 页，图 1](../s13593-022-00854-9.pdf#page=2)

| 原文章节 | 页码 | 可以采用的证据 |
| --- | --- | --- |
| §1–§2.1 研究目的与概念化 | 1–2 | 先明确使用者、待模拟的响应和适用范围，再决定哪些过程和数据有必要。 |
| §2.2–§2.3 数据、复杂度和资料缺口 | 2–4 | 先用干扰因素较少的资料建立基线，优先采用可追溯且测量充分的关键资料。深度测量帮助识别过程，跨环境试验帮助判断适用范围。 |
| §3.1–§3.2.1 既有模型、等效性和参数化 | 4–6 | 优先复用适用的机理框架。区分试验情景输入和作物过程参数。用季内观测与最终产量一起约束模型，减少多组参数产生同一结果的歧义。 |
| §3.2.2–§3.2.4 物候、冠层、干物质、衰老和胁迫 | 6–8 | 按对后续过程的依赖顺序校准。用低胁迫资料建立潜在生长基线，再用受胁迫资料估计偏离；响应可以随阶段和胁迫程度变化。 |
| §3.3 敏感性和不确定性 | 8 | 测试参数变化怎样影响输出，讨论 Morris 和 Sobol 等分析方法。 |
| §4–§5 测试、情景和局限 | 8–10 | 用训练以外的数据评价，独立试验有助于检验适用范围。结合时间序列图、配对误差和偏差检查。用情景检查边界条件下的行为。 |

## 转用边界与原文核对

- 本综述可用于指导作物过程建模及数据质量、验证的通用原则。用于统计回归、遥感特征或灌溉因果评估时，需要补充各自的证据与验证假设。具体落地见 [研究问题与证据](../concepts/research-purpose-and-evidence.md) 和 [项目采用规则](../development/crop-model-development-standard.md)。
- §4.1 讨论了从同源研究划分测试数据，以及独立研究数据两种方式。仓库对按时段预测和跨地块迁移按各自任务分组留出，具体要求见 [敏感性与模型验证](../concepts/sensitivity-and-validation.md)。
- **RMSE 公式核对。** 本地 PDF §4.2 第 9 页公式（1）标为 RMSE，排印式只有误差平方的平均值，缺少平方根。公式旁的正文明确说结果保留目标原单位。开发复用现有的 `sqrt(mean(error²))` 实现及评价合同。 [公式所在页](../s13593-022-00854-9.pdf#page=9) · [scikit-learn 指标定义](https://scikit-learn.org/stable/modules/model_evaluation.html#mean-squared-error) · [仓库指标实现](../../modarchitect/contracts/research/evaluation.py)

相关主题见 [作物生长过程](../concepts/crop-growth-processes.md)、[观测、参数与校准](../concepts/observations-and-calibration.md) 和 [环境因素研究案例](../applications/environmental-factors-and-crop-growth.md)。
