# 农业算法接入的一手证据与运行边界

核对日期：2026-11-26。本文为本轮架构盘点的外部证据，不是接入完成清单。使用官方文档、原始论文和维护方源码；在线 `stable`、`main`、`master` 会变化，实施时须锁定准确发行版、提交、依赖及制品摘要。本次没有下载、安装或运行这些新增候选引擎，没有改生产代码或目录资格。

项目约束沿用[科学建模标准](../wiki/development/crop-model-development-standard.md)、[研究关系审查](../docs/research-relationship-review.md)、[观测与校准](../wiki/concepts/observations-and-calibration.md)、[敏感性与验证](../wiki/concepts/sensitivity-and-validation.md)。以下“项目推导”表示据证据提出的设计要求，不能当作上游已有接口或本仓库已实现能力。

## 1. 分类必须落到操作和状态

算法名称不决定运行接口。至少分别表达以下流程；这些是本项目的操作划分建议，不要求每个引擎都实现所有操作。

| 研究工作 | 输入与实际计算 | 可复用成果 | 后续使用 |
| --- | --- | --- | --- |
| 经验曲线拟合 | 约定横轴、目标观测、曲线定义、初值、边界、损失及拟合成员；数值求参 | 曲线准确方程版本、系数、横轴原点/单位、有效范围、收敛证据 | 给定该方程允许的驱动求值；日期曲线不因此拥有环境响应或新地块迁移能力 |
| 表格监督学习 | X/Y 与样本身份，封存划分，训练内预处理、特征选择、模型拟合 | 预处理状态、特征顺序、类别字典、模型结构/权重、训练范围 | 预测只消费模型声明的因素；评价标签另行配对 |
| 时序监督学习 | 每个独立对象的有序历史、采样频率、长度、缺测掩码、起报时点、提前量 | 窗口规则、归一化状态、网络结构及权重；若有递推状态还需其初始化策略 | 以起报时点可获得的窗口预测；不得把另一株、另一季或未来观测拼入窗口 |
| 过程模拟 | 引擎/过程组合、参数集、初始状态、天气驱动、管理事件、模拟日历 | 情景定义、模拟时序/汇总、状态轨迹；不必产生“训练模型” | 给定新情景重新运行；续跑必须由该引擎明确支持状态恢复 |
| 参数校准 | 过程引擎、待估参数及边界/先验、训练观察、观测算子、目标函数、优化预算 | 参数后验或候选最优集、固定参数来源、拟合成员、搜索轨迹与可辨识性证据 | 将准确参数集交回同一引擎；独立验证不复用校准标签作调参依据 |
| 敏感性/不确定性 | 已封存模型、参数范围/分布、采样设计、关注输出 | 灵敏度指数、分布/区间与采样证据 | 不自动等于参数校准，也不能把扰动区间叫实测置信区间 |
| 数据同化 | 可逐步推进的引擎、状态、观测算子、观测可用时间、误差模型、集合 | 分析状态、集合/协方差及截至该时刻采用的观测 | 继续预报；更新状态不等于永久修改品种参数 |

SciPy `least_squares` 提供带边界的残差最小化，`differential_evolution` 提供有边界的全局优化；它们是校准工具，不自带作物语义、参数科学范围或观测配对。[最小二乘接口](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html) · [差分进化接口](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.differential_evolution.html)。

## 2. 过程模型：按准确引擎建立适配合同

| 候选 | 已核实的作用范围 | 输入与运行组织 | 接入时必须补齐的准确约束 |
| --- | --- | --- | --- |
| WOFOST / PCSE | PCSE 列出 WOFOST 7.2、7.3、8.1，以及潜在、水限、水氮限、经典或多层土壤等不同组合 | 参数、天气、农业管理交给 Engine，按日推进土壤/作物过程，记录变量 | 采用具体类/版本/过程组合，而非只存 `WOFOST`；参数单位、土层、状态/速率、日历与输出口径须跟该组合一致。[目录](https://pcse.readthedocs.io/en/stable/available_models.html) · [Engine/AgroManager](https://pcse.readthedocs.io/en/stable/reference_guide.html) |
| LINTUL3 / LINTUL-CASSAVA | LINTUL3 是较简化的作物过程模型；木薯扩展另有仓库 | 仍需准确作物参数、土壤、水氮或其他养分过程及管理输入 | 木薯 N/P/K 版本不能视作通用 PCSE 安装自带能力；按其独立依赖、参数和验收登记。[PCSE 目录](https://pcse.readthedocs.io/en/stable/available_models.html) |
| LINGRA | 草地生产力模型；目录区分潜在、水限及水氮限组合 | 草地生长、土壤/驱动、管理与过程组合共同决定运行 | 牧草割草、再生及多年情景应另有事件和状态合同，不能仅把普通单季作物名换成牧草。[PCSE 目录](https://pcse.readthedocs.io/en/stable/available_models.html) |
| ALCEPAS | 专为洋葱模拟开发；当前目录列潜在生产组合 | 洋葱参数与该模型支持的过程 | 不能推导成所有鳞茎、根菜或所有水氮胁迫模式均受支持。[PCSE 目录](https://pcse.readthedocs.io/en/stable/available_models.html) |
| APSIM Next Generation | 由植物、土壤、天气、管理等模型组合；使用模拟树 | `.apsimx` 情景文件，CLI 可列出模拟、列外部文件、运行和导出报告 | **程序构建版本与文件格式版本分开保存**；锁定树结构、作物模型、参数及管理脚本。经典 APSIM 与 Next Generation 不能只按名称互换。[版本说明](https://docs.apsim.info/docs/technical-info/versioning) · [CLI](https://docs.apsim.info/docs/usage/commandline/command-line-basics) |
| DSSAT CSM（CERES、CROPGRO 等具体家族） | DSSAT 是作物模型及数据工具生态；模型之间最低资料需求可以不同 | 日天气、地表及土壤剖面、作物管理、遗传资料；校准另需物候、产量、LAI、土壤水氮等观察 | 作物—家族—品种/生态型/物种系数—引擎构建必须准确关联；不得把“支持某作物”当作任意品种参数完整。[官方数据说明](https://dssat.net/tools-data-overview/) · [CSM 源码](https://github.com/DSSAT/dssat-csm-os) |
| FAO AquaCrop | 草本作物产量对水分的响应，尤其关注水分限制情景 | 温度、ETo、降雨、CO₂、作物、土壤/地下水、田间及灌溉管理；有独立批量运行途径 | 区分参考蒸散、冠层覆盖、生物量和产量；作物/品种参数与适用环境要验证。2026-07-31 FAO 已发布官方 7.3 Python 源码，不能混同第三方同名实现。[用途](https://www.fao.org/aquacrop/en) · [输入](https://www.fao.org/aquacrop/overview/input-requirements/) · [发布说明](https://www.fao.org/land-water/news/detail/fao-releases-the-new-aquacrop-version-7.3/en) |
| STICS | 地块尺度土壤—植物—大气过程；含农业及环境输出，可表达多周期/部分复合种植 | 气候、土壤、植物、管理及水氮初值；日尺度演进 | 必须声明作物参数、配置、层次与输出范围；复合种植不是普通单作物表格的自动扩展。[官方概述](https://stics.inrae.fr/eng/) · [模型介绍](https://stics.inrae.fr/presentation-du-modele) |
| MONICA | 农业生态系统碳、氮、水过程，日步长，一维土壤—植物系统 | `sim.json` 引用 `crop.json`、`site.json`、气候 CSV；参数仓库作为子模块与版本关联；可 CLI 或服务执行 | 封存所有间接文件和参数提交；平台适配先采用隔离的单次运行。上游提供 ZeroMQ/其他服务不代表本平台需要再建一套调度系统。[维护方仓库](https://github.com/zalf-rpm/monica) |
| LPJmL | 自然植被、农业和水文的全球尺度动态植被模型 | 编译引擎、配置和额外输入数据，可并行运行 | 网格、功能类型、土地利用、初始化/平衡状态与长时段驱动应独立建模，不能降格为某采样点的单株预测器。[维护方仓库](https://github.com/PIK-LPJmL/LPJmL) |

**项目推导：**上表中“参数”至少分为过程常数、作物/品种参数、场地/土壤属性、初始状态、管理情景和校准控制六类。它们不能统一塞进一个无单位的 `params` 字典。品种阶段目录与参考天数也不能替代模型所需的温度、光周期、春化等具体过程参数；WOFOST 维护方参数仓库与实际引擎应一起核对。[WOFOST 参数仓库](https://github.com/ajwdewit/WOFOST_crop_parameters) · [现有项目分类约束](../wiki/sources/fao-icc-and-pcse-crop-contracts.md)。

## 3. 许可与可执行文件是接入门槛

本节记录所见许可证事实与待核事项，不据此推断任意部署、商业使用或数据再分发均获授权。实际采用前保存准确版本的许可、通知、参数/样例数据条款和审核结果。

| 对象 | 本次核对 | 实施边界 |
| --- | --- | --- |
| PCSE | 维护方 LICENSE 为 EUPL 1.1 或其后获准版本。[文件](https://github.com/ajwdewit/pcse/blob/master/LICENSE) | 引擎与品种参数资料分别核对；不将 Python 包可下载等同于所有制品使用方式均已核准 |
| APSIM | 当前注册页区分免费教育/个人学习/公益研究的 General Use 与咨询、商业研究或营收活动的收费 Special Use。[当前注册入口](https://registration.apsim.info/) | 旧 Non-commercial R&D 文档不能替代当前许可；商业部署资格需按准确制品与用途确认 |
| DSSAT CSM | 源码仓库为 BSD-3-Clause；NOTICE 另列编译运行库事项。[许可证](https://github.com/DSSAT/dssat-csm-os/blob/develop/license.txt) · [NOTICE](https://github.com/DSSAT/dssat-csm-os/blob/develop/NOTICE.md) | CSM 源码、整套软件、遗传/气象等资料分别登记，不扩大源码许可结论 |
| FAO AquaCrop 7.3 | README 描述开放 Python 源码，但当前 LICENSE 明确保留权利、非商业复制需请求，并限制商业复制。[仓库](https://github.com/un-fao/fao-AquaCrop) · [LICENSE 原文](https://raw.githubusercontent.com/un-fao/fao-AquaCrop/main/LICENSE) | **存在说明与许可措辞差异，保持待核；不得仅凭 README 就将该代码打入公开商业镜像**。第三方 AquaCrop-OSPy 是另一个制品与许可身份 |
| STICS | 官方下载页分别给核心 CeCILL-C、JavaStics CeCILL-B、R 包 LGPL。[官方条款](https://stics.inrae.fr/telechargement) | 不能给整个生态统一贴一个许可证 |
| MONICA | 维护方仓库显示 MPL-2.0。[仓库](https://github.com/zalf-rpm/monica) | 参数子模块、依赖和镜像通知随准确制品核对 |
| LPJmL | 维护方仓库为 AGPLv3，运行另需输入数据。[仓库](https://github.com/PIK-LPJmL/LPJmL) | 网络服务、修改及分发模式逐项核对；公共源码不授予所有外部输入数据权利 |

## 4. 数据驱动与时序模型的状态证据

| 模型族 | 不能省略的状态或参数合同 | 预测和安全边界 |
| --- | --- | --- |
| 线性/正则化/核/树及集成模型 | 准确估计器版本、特征顺序/单位、编码/缺测/标准化状态、目标定义；正则化、核、树数/深度等是拟合控制，不是作物品种常数 | 预处理随模型保存，只在训练成员拟合；新数据遵循同样输入模式。模型持久化应记录训练资料、实现和依赖版本。[scikit-learn 持久化](https://scikit-learn.org/stable/model_persistence.html) |
| XGBoost | 树、目标函数、输入元数据、训练配置与外部预处理分别封存 | `save_model` 的 JSON/UBJSON 与 pickle 内存快照、`dump_model` 的可读转储用途不同；不能拿任意 JSON 当模型，也不能把内存快照视为跨版本长期格式。[官方 Model IO](https://xgboost.readthedocs.io/en/stable/tutorials/saving_model.html) |
| LSTM/GRU 等序列网络 | 特征数、隐藏维度、层数、方向、网络结构、权重；序列维度、初始隐藏/细胞状态、窗口生成与提前量需要平台明确 | PyTorch LSTM 接口显式区分序列、batch、feature 及状态张量；库不会自动替平台保证按地块/植株切窗或没有未来泄漏。[LSTM 接口](https://docs.pytorch.org/docs/stable/generated/torch.nn.LSTM.html) |

**项目推导：**RF、XGBoost、LSTM 不是“接一个通用 `fit(X,y)`”就完成接入。表格型可以复用同一种已审定数据结构，序列型还需窗口和预测起点合同；任何模型产物都应与准确预处理、输入列、训练成员、目标性质和依赖版本绑定。新作物是否适用由研究数据和适用性证据决定，不能因为库支持任意数值矩阵就把全部作物开放。

scikit-learn 明确警告不受信 pickle/joblib 等反序列化可执行任意代码，ONNX 也应隔离以限制计算和内存风险，跨 scikit-learn 版本加载不受支持。[安全与兼容说明](https://scikit-learn.org/stable/model_persistence.html)。项目由此要求：API 只处理受限合同和经过授权的制品引用，不在服务进程加载用户模型；Worker 在独立资源限制内读取获准格式，校验摘要、大小和解压路径，限制出网与写目录。具体机制需由主设计对照当前代码确认，不能把这些建议写成现状。

APSIM 管理器包含 C# 类、方法和事件处理，CLI 可引用外部文件。[Manager 说明](https://docs.apsim.info/docs/usage/writemanagerscript/) · [CLI 引用文件](https://docs.apsim.info/docs/usage/commandline/command-line-basics)。**项目推导：**上传 `.apsimx` 不应当成普通 JSON 无条件执行；需要获准的模板/节点/脚本、封存引用文件和隔离执行。过程模型的安全面与序列化机器学习模型不同，但可复用同一制品批准、资源预算和回执机制。

### 4.1 后续时序、影像和混合类别

下表仅整理后续合同类别。主代理本轮源码盘点已发现现有 LSTM/ConvLSTM 是留出分析用途，不能据名称重复登记成已可保存复用的预测模型。以下原论文证明方法定义，不证明其对本项目作物或当前数据有效。

| 候选 | 一手依据 | 对本项目新增的合同要求（项目推导） |
| --- | --- | --- |
| GRU | [PyTorch GRU](https://docs.pytorch.org/docs/stable/generated/torch.nn.GRU.html) 明确输入及隐藏状态 | 与 LSTM 共用合法窗口/对象身份，网络状态结构分别定义；不伪造 LSTM 的细胞状态 |
| TCN | [Bai 等，2018](https://arxiv.org/abs/1803.01271) 研究卷积与循环序列架构 | 明确因果卷积、膨胀/感受野、窗口、填充及输出提前量；普通卷积层不能自动声明无未来泄漏 |
| Transformer | [Vaswani 等，2017](https://arxiv.org/abs/1706.03762) 的注意力序列架构 | 明确位置/时间编码、因果与缺测掩码、上下文长度及显存预算；原始机器翻译实验不作为农业精度证据 |
| TFT | [Lim 等，多步时序预测](https://arxiv.org/abs/1912.09363) 区分静态、历史观察和已知未来输入 | 预报气象与未来实况必须分别声明可用时间；量化输出还需分位数合同、覆盖评价和交叉检查 |
| CNN / ResNet | [He 等，2015](https://arxiv.org/abs/1512.03385) 的残差图像学习 | 图像/波段、分辨率、颜色/辐射校正、裁切与样本尺度、标签性质及增强只用训练成员；特征提取与性状回归分开表达 |
| U-Net | [Ronneberger 等，2015](https://arxiv.org/abs/1505.04597) 的图像分割 | 输入图像与像素标签/掩码，输出概率或分类掩码；由掩码算覆盖度需独立面积/视角合同，不能直接当实测覆盖度 |
| ConvLSTM | [Shi 等，2015](https://arxiv.org/abs/1506.04214) 的时空序列方法 | 同一坐标/空间网格、时间轴、通道、掩码和图像窗口；不把无空间含义的指标列随意排成伪图像 |
| PINN / 混合机理学习 | [Raissi 等，2017](https://arxiv.org/abs/1711.10561) 将物理方程信息引入学习 | 明确方程、量纲、初边值、残差权重和适用域；罚项不等于严格守恒或农业有效性，数据误差与物理残差分别验收 |

## 5. 校准、敏感性和同化的独立合同

SPOTPY 提供 SCE-UA、MCMC、DE-MCz、DDS 等采样/优化方法，并支持多目标和结果分析；SALib 的基本流程将采样、实际模型计算和敏感性分析分开。[SPOTPY 官方说明](https://spotpy.readthedocs.io/en/latest/) · [SALib 基础流程](https://salib.readthedocs.io/en/latest/user_guide/basics.html)。据此可先整理下面的候选，而不把算法名字直接变成获准运行方式：

| 操作 | 候选方法 | 运行前必须确定 | 结果及失败 |
| --- | --- | --- | --- |
| 连续参数拟合 | 有界非线性最小二乘、稳健损失、多初值 | 参数单位/变换/上下限、可辨识性、残差定义及观测权重 | 最优参数、收敛及边界命中；不收敛或无信息不能返回“已校准” |
| 全局/多目标校准 | 差分进化、SCE-UA、DDS、Pareto 搜索 | 参数空间、各目标尺度/权重、模拟预算、种子、失败仿真处理 | 搜索轨迹与候选集；多目标权衡不能被一个无解释总分掩盖 |
| 贝叶斯参数不确定性 | MCMC、DE-MCz 等 | 先验、似然、观测误差、链与收敛标准 | 后验样本和诊断；后验区间不自动包括全部结构误差 |
| 全局敏感性 | Morris 筛选、Sobol 方差分解、FAST | 参数范围/分布、采样设计、关注输出、样本量；相关参数的假设需另核 | 指数、采样与置信信息；敏感并不证明参数可辨识 |
| 状态同化 | EnKF 及其变体；其他方法待专门核实 | 可推进/恢复引擎、状态向量、观测算子、误差协方差或集合、时间顺序 | 更新状态与不确定性；保留采用的观察和起报时点，不把未来观察用于历史预报 |

EnKF 原理是以集合估计状态及其协方差，模型预报与观测更新有明确区分。[作者研究教程](https://arxiv.org/abs/0901.3725)。**项目推导：**一个引擎允许设置变量，并不足以证明已完成科学一致的同化；水量、碳量等状态更新还要核对其守恒和相关状态。优化器、同化器与基础引擎应组合，避免为“WOFOST+某优化器”复制整套过程模型。

所有校准与预处理采用同一封存训练成员，最终评价成员不得进入搜索。若只有最终产量，不能承诺一组物候、冠层和分配参数均唯一可辨识；应减少自由参数、增加中间观察或明确不确定范围。[已有知识库参数等效性](../wiki/concepts/observations-and-calibration.md#参数等效性)。

## 6. 评价：锁定公式，不能只登记名称

设同一准确配对集合中的实测为 `o_i`，预测/模拟为 `p_i`，`SSE=Σ(p_i−o_i)²`，`SST=Σ(o_i−mean(o))²`。以下公式的相互关系为数学推导；是否采用、无效值状态和舍入精度需作为项目合同固定。

| 指标身份建议 | 公式与含义 | 无效条件或注意事项 |
| --- | --- | --- |
| RMSE | `sqrt(SSE/n)`，误差原单位 | 无合法配对不可计算；不能与另一单位目标直接求平均 |
| MAE / 平均偏差 | `mean(abs(p−o))` / `mean(p−o)` | 平均偏差正数表示高估；正负抵消不能替代绝对误差 |
| `r2_score` | `1−SSE/SST`，相对实测均值基线的解释分数 | 实测恒定或样本不足时不可计算，可能为负；不是相关系数平方 |
| 经典 NSE | `1−SSE/SST` | 相同配对、权重及基线时与上行数值相同，不能当作两个独立证据重复加权 |
| `pearson_r_squared` | 观测与预测 Pearson 相关系数的平方 | 与 `r2_score` 不同；完全线性相关仍可能有严重比例或偏移误差，任一序列恒定则无定义 |
| RSR（Moriasi/HEC 形式） | `sqrt(SSE/SST)` | 相同分母口径下 `RSR=sqrt(1−NSE)`；若实际用样本标准差 `ddof=1`，会多出有限样本因子，必须另定身份 |
| PBIAS（两种符号约定） | HEC 方向 `100·Σ(p−o)/Σo` 为正值高估；Moriasi 方向 `100·Σ(o−p)/Σo` 为正值低估 | `Σo=0` 时无定义；正负观测抵消或接近零时须报告不适用/不稳定。项目拟议采用 Moriasi 方向，详见[主设计 §6](agricultural-model-lifecycle-20261126.md#6-评价标准与参数校准)，尚未写入执行代码，不静默改变现有 bias |

scikit-learn `r2_score` 的定义、恒定目标及 `force_finite` 行为见[官方接口](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.r2_score.html)。HEC-HMS 的页面同时给出 NSE、RSR、相关系数平方形式的 R²，并明确其 PBIAS 正负方向与 Moriasi 2007 相反。[HEC-HMS 指标公式](https://www.hec.usace.army.mil/confluence/hmsdocs/hmstrm/calibration/calibration-summary-statistics)。因此用户截图的 R²必须先核对采用的定义，不能把这两种口径混为一项。

Moriasi 等人的评价建议针对流量、泥沙和养分的流域模拟，还要求考虑资料、时步和研究目的；其数值等级不能直接变成 LAI、株高、鲜重、产量或灌溉控制的通用及格线。[原始论文](https://d38c6ppuviqmfp.cloudfront.net/documents/21988/moriasimodeleval_2006.pdf)。

**项目验收推导：**每个目标分别保留单位、合法配对数、独立对象数、缺测覆盖、成员摘要、数据划分和基线。按物候/阶段/对象分层检查；过程模型增加阶段日期和水碳氮等适用物理约束；区间输出另报覆盖与宽度。未知指标阈值或标签可信度应明确待定，不能以“R²高”自动授予模型发布资格。

## 7. 据证据提出的接入顺序与验收门槛

这些是候选顺序，最终先后由主设计依据现有源码、研究需求和数据可得性决定；本文没有新增组件登记。

1. 先整理现有曲线、表格模型和评价的准确合同，消除把算法名称、展示类别、操作能力混用的判断。以现有组件的独立训练/预测和历史兼容作为基线。
2. 曲线扩展可优先评估 Gompertz、Richards、分段或积温驱动模型；必须有各自方程、参数解释、约束、收敛和外推边界。不要在缺环境 X 时重新将单纯日期曲线登记为环境关系研究。
3. 过程适配先选一个资料、品种参数、制品和许可完整的准确引擎/作物/场景，完成驱动装配、模拟、观察配对，再组合校准。WOFOST、APSIM、DSSAT 都不能只增加下拉选项。
4. LSTM/GRU/TCN/Transformer 等序列候选先完成窗口、独立单元、预测时点、可用时间和资源预算合同。不能把表格每行直接看成无身份序列。
5. 同化、混合模型和控制最后沿已验收模型组合；先声明机理残差/串联/状态更新是哪一种连接，保留上游拟合成员和预测可用时刻。模型误差与真实农业控制收益分别验证。

每个接入包至少提供：准确执行与参数身份、输入/输出 Schema、作物和情景适用范围、固定/拟合/运行时参数分工、模型状态或模拟成果、制品与许可证据、资源限制、正反例、独立复跑、已保存状态的后续预测或模拟、评价成员与历史兼容。计划、任务、表单或来源尚未接通的路径保留待绑定/待审核，并禁止实际执行。

## 8. 本次仍需专项核实的事项

- 各引擎准确发行版的全部作物/品种参数字段、范围、初值及跨字段规则；本清单不编造通用科学阈值。
- 每种引擎的运行镜像、固定依赖、可恢复状态能力及实际错误/资源边界；在线文档存在不代表本项目已复跑。
- APSIM 采用用途、AquaCrop 许可差异、STICS 组件条款，以及所有参数/天气/样例数据的再分发条件。
- 本项目 MLGrowth 的品种参数接口、当前支持引擎及准确版本对应关系，应通过本地代码和真实接口另核，不能从本调查推断已上线。
- 作物阶段天数、温度累积过程、品种参数和当次真实物候是不同信息；哪些由业务用户填写、哪些由过程引擎计算须在具体适配中明确。
