# 三合一稿 温室番茄多模态无损监测

《基于 RGB、多光谱及热红外多源数据的温室番茄生长无损监测与建模研究》。用户提供的中文 DOCX 稿，文件名含 `2026-1-28` 和 `Ma`。正文未给出完整作者署名、期刊和 DOI，不能由文件名或文档创建者 `MM` 推定作者。DOCX 元数据修改时间为 2026-03-01，不能把文件名当作实际发表日期。

[原始 Word](../三合一论文-2026-1-28-中文版-Ma.docx) · [带 P/T 定位的转录](../raw/extracted/ma-2026-multimodal-tomato-blocks.md) · [表格及原生数学 OMML](../raw/extracted/ma-2026-multimodal-tomato-blocks.json) · [校验清单](../raw/greenhouse-tomato-ingest-20261126.json)

- 原件 68,915,834 字节，SHA-256：`4496af5c12754dcfd6e1294bad73a5a6b08f0597796f2e7c174a23e1f3d54b52`，未改写。
- 本次解析正文顶层段落 196 个（含空段）、6 张表、9 张嵌入图；非空段落与表格共 123 块。P 编号按正文段落顺序，T 编号按表格顺序，均可在转录中检索。Word 缓存显示的 21 页不作为稳定引用。
- 入库日期 2026-11-26。已阅读正文、附表并核对关键图和原生公式；未取得原始数据或训练代码，下面性能均为原文报告。

## 试验设计与目标定义

§2.1/P0016 描述 2025-03-01 定植的大兴日光温室试验；三个品种为金棚、吉诺比利、豫甜优五，按品种划分连片区域，分别 11、11、12 垄，统一水肥管理。这里是大区对比描述，不能补称为随机区组设计。[试验与材料](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0016)。

§2.3/P0026 从每个品种选 3 株固定样株连续观测，同时以其他试验小区的破坏性采样拟合异速生长关系。文中 Biomass 明确为 **叶片鲜重＋茎杆鲜重，不包括根系与果实**。固定样株的连续参考值包含异速估算，不等同于每条记录直接称重，也不能改称干物质。581 条匹配记录不是 581 株独立试验单元。[标签及配对](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0026)、[样本划分 P0045](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0045)。

| 附表 S1/T02 的目标 | 原文公式 | 输入单位 | R² / RMSE / n |
| --- | --- | --- | --- |
| 叶面积 LA，cm² | $LA=0.327LW-33.90$ | L、W 均为 cm | 0.92 / 12.4 cm² / 80 |
| 叶鲜重，g | $FW_{leaf}=0.026LW-7.95$ | L、W 均为 cm | 0.93 / 4.51 g / 80 |
| 茎部鲜重，g | $FW_{stem}=0.40L_sD^2+4.11$ | 节间长 $L_s$ 为 cm，直径 D 为 mm | 0.77 / 2.05 g / 164 |

n 是对应方程标注的样本数，未明确到独立植株数。叶片/节间到整株的汇总、采样有效范围和参数不确定性需继续记录，不能把单叶公式用于整株。负截距意味着外推可能产生负估计，不能无依据地改系数或静默截零。[附表及单位说明](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#t02)。

## 采集、特征与方法

| 内容 | 原文合同与来源 |
| --- | --- |
| 影像 | RGB 8000×6000；五波段多光谱；热红外 256×192；约 5 m 天底视角，08:00–18:00 每小时。§2.2/P0022。 |
| 微气候 | 28 个温湿度、28 个 PAR 节点，分别 15、30 分钟采样，另有根区温湿度。§2.2/P0023。 |
| 对象匹配 | 群体冠层分割后逐株 ROI，再映射到配准的多光谱/热红外；影像与人工标签 ±30 分钟。P0026、P0029。 |
| 表型提取 | ZoeDepth 与 EfficientSAM 提取深度/株高、冠层覆盖度，另有 GLCM 纹理；此处不是实际 3D 点云重建。P0038。 |
| 建模与评价 | 皮尔逊相关、Boruta、PLS/RF/SVM/XGBoost；581 样本按 7:3；未给出完整分组、种子、折内筛选与调参成员。P0041–P0048。 |
| 时序展示 | Logistic 拟合及每 5 天平均±SD 曲线；是生长轨迹描述，不等于模型已提前预测未来生长。P0049–P0051。 |

原始特征共 41 项。附表 S2 的三源 11 项为 H、Cor、GCI、GNDRE、MDDI、REGRVI、GDVI、REVARI、cTmax、cTmin、cTarg；NCRT 虽在候选表中，**不在该最终三源清单中**。字段名对应的准确公式、ROI、温度标定和反射率处理仍是复现前提。[特征表 T01](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#t01)、[筛选表 T03](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#t03)。

## 报告结果与数值差异

### 表型与生物量精度

株高在摘要、§3.1/P0055 和图 3a 中为 R²=0.90、RMSE=12.43 cm；结论 P0096 却写 RMSE=2.34 cm、MAPE<5%，未给出对应的新验证。两种数值必须并列保留，不能选较好值作为已证实精度。[正文](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0055) · [图 3 核对](../raw/figures/greenhouse-tomato-2026/ma-figure3-height-cover.png) · [结论](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0096)。

鲜重估测正文 P0072、摘要和图 7a 报告 RF 三源 R²=0.96、RMSE=46.89 g/plant；附表 S3/T04 则为 46.28。学位论文正文与图 3-6 采用 46.28。没有原始预测/目标数组，不能判定是修稿差异、不同切分还是笔误。[图 7](../raw/figures/greenhouse-tomato-2026/ma-figure7-biomass.png) · [附表 S3](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#t04) · [学位论文](lu-2026-greenhouse-tomato-irrigation.md)。

附表 S3 中 RF 的六种输入结果如下，单位 RMSE 为 g/plant：

| 指标 | RGB | MS | RGB＋MS | RGB＋TIR | MS＋TIR | 三源 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| R² | 0.94 | 0.91 | 0.95 | 0.95 | 0.94 | 0.96 |
| RMSE | 53.05 | 65.10 | 50.58 | 47.64 | 55.78 | 46.28 |

该表**不能**支持“任意算法加入三源都最好”：PLS 的三源 RMSE=57.90，反而高于 RGB 的 57.06。附表 S4 中 RF 三个品种 R² 均为 0.92，并不是每个品种下都优于其他算法；表中也未证明这些品种全部作为从未见过的留出品种。[附表 S3/T04、S4/T05](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#t04)。

### 饱和、热特征与空间图

作者在本试验中将覆盖度>75% 的样本作为饱和区，并按鲜重<560、560–720、>720 g 分组考察冠气温差，报告 P<0.001。阈值是本试验分析条件，不能推广为指标目录中的全球有效阈值；同一时刻的关联和 SHAP/特征重要性也不直接证明某个灌溉处理的因果效果。[P0087–P0089](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0087) · [图 9](../raw/figures/greenhouse-tomato-2026/ma-figure9-thermal-saturation.png)。

29、47 DAT 的鲜重热力图是监测/估测空间展示，不是跨温室外推验证。文中提及边缘效应、灌溉不均和肥力差异属于解释性推测，不应变为已确定的农艺原因标签。[P0080、P0093](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0080)。

## 公式与复用边界

附表 S5 存在需回查的定义：CIRE_1 与 CIRE_2 列式相同、GCI 写作 `NIR/(G-1)`、REGRVI 名称为 ratio 却列为差值、若干指数括号/系数与通用命名不能直接互换。这里只登记原文定义和疑点，不擅自用同名现有组件公式替换。[T06](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#t06)。

P0047 的 RMSE 在简单文本转录中没有根号，但已检查 DOCX 原生 OMML，实际含平方根；不能把解析丢失误判为作者公式错误。Logistic 形式为 $y(t)=K/(1+ae^{-bt})$；日期 t 是描述轨迹的时间轴，不能单独充当环境因素。[原生公式证据](../raw/extracted/ma-2026-multimodal-tomato-blocks.json)、[P0049–P0051](../raw/extracted/ma-2026-multimodal-tomato-blocks.md#p0049)。

该稿与[卢沐鑫学位论文](lu-2026-greenhouse-tomato-irrigation.md)存在明显重叠，按关联材料交叉核对，不累计为独立重复。进一步采用见[多模态表型与代理标签](../concepts/multimodal-phenotyping-and-proxy-labels.md)、[证据差异表](../concepts/greenhouse-tomato-evidence-gaps.md)及[项目应用映射](../applications/greenhouse-tomato-phenotyping-irrigation.md)。
