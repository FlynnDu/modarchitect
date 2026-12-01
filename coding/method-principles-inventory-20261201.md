# 计算方式原理图：准确方法、步骤与证据盘点

## 口径与关系边界

2026-12-01 按当前工作区源码盘点：`method_declarations()` 有 **27 个准确训练组件修订**；`method_directory({})` 按代码选择当前修订后有 **22 种方法**。普通数值表格方法为 **19 种**，另外 3 种是逻辑斯蒂日期曲线、Gompertz、Richards。模板实际可选范围仍由准确模板—方法关系决定，不能把全局目录理解为每份历史方案都可采用 22 种。空运行配置下显示 `design_only` 是执行资格边界，不是算法缺失。

WOFOST、APSIM 等 `planned` 家族说明不计入已实现方法，也不提供冒充可运行能力的原理图。准确查询入口为 `modarchitect/research_methods.py:87`、`:117`；方法采用资源为 `modarchitect/contracts/` 下的 `research-methods-v1.json`、`sample-research-methods-v2.json`、`sigmoid-curve-methods-v1.json`、`extended-tabular-methods-v1.json`、`adaptive-regression-methods-v3.json`。

图解资源 `modarchitect/contracts/research-method-presentations-v1.json` 共 **23 份展示、27 个准确引用、92 个步骤**。每份 4 步；旧线性 @1/@2 与识别固定背景的 @3 分开，其余原理相同的历史修订共享图解。每个引用绑定原 `contract_sha256`，不修改组件、历史方案、模型或执行合同。实际输出继续以组件端口声明为准，图解不重复创建一套成果定义。

依照 `wiki/development/crop-model-development-standard.md`、`docs/calculation-component-rules.md` 和 `coding/model-designer-migration.md#组件架构约束`：只解释真实操作，先区分训练与评价资料，预处理只从训练成员学习；样本身份、单位、作物和尺度沿原合同核验。图解不改变“研究用途—组件—指标来源—作物—表单—采集项—计划—任务—录入—数据集”的任何写入关系，也不授予来源、模型或调度执行资格。完整实施设计见 `coding/method-principles-presentation-20261201.md`。

## 源码事实与说明规则

本表中的操作均为目录中的 `train`；后续独立 `predict` 说明来自其配套预测组件和实际状态读取，不把图示步骤当作调度节点。

| 证据代号 | 权威实现位置 |
| --- | --- |
| S1 | `components/tabular_learning/estimators.py:12`（线性、随机森林、XGBoost、高斯过程拟合），`:40`（状态预测）；`components/sample_learning/component.py:45`（保留采样身份的训练），`:93`（独立预测） |
| S2 | `components/adaptive_regression/component.py:15`、`:32`；`modarchitect/contracts/research/feature_selection.py`（只用训练成员识别完全恒定的因素） |
| S3 | `components/extended_tabular/specs.py:8`（15 种方法固定参数）；`estimators.py:19`（估计器）、`:110`（导出）、`:153`（拟合与收敛）、`:221`（独立预测）；`component.py:94`（训练）、`:121`（训练内 X/Y 标准化）、`:67`（还原预测单位） |
| S4 | `components/research_runtime/growth.py:16`、`:56`（按对象的日期曲线训练与预测）；`components/logistic_growth/src/mlgrowth_logistic_growth/core.py:23`、`:104`（三参数拟合与求值） |
| S5 | `components/sigmoid_curves/component.py:74`、`:107`（合同及独立预测）；`numerics.py:30`、`:101`（有界多初值拟合及外推检查）；`README.md:7`（方程、尺度、参数单位） |

S3 的 15 种方法都先使用训练资料的均值和尺度标准化 X 与 Y，逐目标单独拟合，再还原目标单位。这个事实适用于树模型；不能因为树通常不依赖缩放而省略当前真实外层处理。共同约束为一致作物和目标采样尺度、至少 8 条训练记录；SVR、核岭及近邻最多 1000 行，其余最多 10000 行。模型和数值状态另有字节、维数与合法性限制。

## 19 种普通方法

表中步骤是实际计算原理；图上的少量点、树、节点只为说明，不是训练样本数、实际树数、当前运行进度或性能图。

| 当前准确引用与名称 | 4 个真实步骤 | 不应宣称的能力／必须保留的边界 | 源码／已有证据 |
| --- | --- | --- | --- |
| `multivariate_linear_training@3` 多变量线性回归 | 仅训练成员识别完全恒定因素 → 以变化因素和截距做最小二乘 → 封存有效因素与背景 → 核对背景后复用系数预测 | 全部因素恒定或剩余共线时拒绝；不是近常量筛选、因果识别或自动学习土壤效应；预测背景变化拒绝 | S1、S2；E2、E4 |
| `random_forest_training@2` 随机森林回归 | 每树有放回抽样 → 分别拟合回归树 → 新输入经各树分裂路径求值 → 各树预测等权平均 | 64 棵、最大深度 8；当前 `max_features=1.0`，每次分裂考虑全部特征，不能画成随机抽特征；不输出特征重要性或预测区间 | S1；E1、E4；@1 另有 E5 |
| `xgboost_training@2` XGBoost 回归 | 配对训练因素和目标 → 根据损失梯度与曲率找修正方向 → 按学习率顺序加树 → 用保存的提升模型预测 | CPU histogram、64 轮、深度 4、学习率 0.08；不是树平均，不包含分类、SHAP、区间或自动调参成果 | S1；E1、E4；@1 另有 E5 |
| `gaussian_process_training@2` 高斯过程回归 | 训练内缩放 X/归一化 Y → 固定 RBF 核相似性 → 结合目标和噪声项求权重 → 复用尺度和权重输出点预测 | 长度尺度 1、alpha 0.01、`optimizer=None`；最多 1000 行；当前协议没有预测区间，不能画阴影带 | S1；E1、E4；@1 另有 E5 |
| `ridge_training@1` 岭回归 | 训练内标准化 → L2 约束下拟合系数 → 保存线性映射 → 还原单位预测 | alpha 1；固定强度，不自动选参；系数不是因果效应 | S3；E3、E4 |
| `lasso_training@1` Lasso 回归 | 训练内标准化 → L1 约束下拟合系数 → 保存线性映射 → 还原单位预测 | alpha 0.01、最大 10000 次、tol 0.0001；系数可缩为零，不代表发现因果或稳定变量选择 | S3；E3、E4 |
| `elastic_net_training@1` Elastic Net 回归 | 训练内标准化 → 联合 L1/L2 约束 → 保存线性映射 → 还原单位预测 | alpha 0.01、L1 比例 0.5；固定参数，不宣称自动找最佳组合 | S3；E3、E4 |
| `pls_training@1` PLS 偏最小二乘回归 | 训练内标准化 → 结合 X 和 Y 提取潜变量 → 拟合低维关系并导出等价映射 → 冻结映射预测 | 最多 2 成分且受因素数／训练行数限制；使用目标信息；无载荷图或因素重要性输出；不在预测批次重新提取成分 | S3；E3、E4 |
| `pcr_training@1` PCR 主成分回归 | 训练内标准化 → 仅由 X 用完整 SVD 提取主成分 → 对目标做低维线性回归并导出映射 → 冻结映射预测 | 最多 2 成分；PCA 阶段不使用 Y，与 PLS 不同；高 X 方差方向未必最有利于预测 | S3；E3、E4 |
| `additive_spline_training@1` 加性样条回归 | 训练内标准化 → 每因素建立三次 B 样条基 → Ridge 拟合并相加贡献 → 复用结点和系数预测 | 4 结点、alpha 1；无显式因素交互；范围外常值延伸不能当作外推能力验证 | S3；E3、E4 |
| `svr_training@1` 支持向量回归 | 训练内标准化 → RBF 关联输入 → 在 epsilon 误差带目标下拟合支持向量 → 复用支持向量、权重和截距预测 | C 1、标准化 Y 的 epsilon 0.1、gamma 为 1/因素数；误差带不是置信区间；最多 1000 行 | S3；E3、E4 |
| `kernel_ridge_training@1` 核岭回归 | 训练内标准化 → 两两计算 RBF 相似性 → 加岭约束求核权重 → 与保存的训练参考比较后预测 | alpha 1、gamma 为 1/因素数；保留训练参考、最多 1000 行；不输出稀疏变量选择或区间 | S3；E3、E4 |
| `knn_training@1` 近邻回归 | 统一训练尺度 → 保存训练参考与目标 → 欧氏距离选 5 近邻 → 按距离加权并还原单位 | 原库用 KD-tree；独立状态按同一距离求值；零距离时只平均重合样本；不可靠外推远离参考域的输入 | S3；E3、E4 |
| `extra_trees_training@1` 极端随机树 | 共用训练资料 → 在全部特征的随机候选阈值间分裂 → 各树求值 → 平均并还原单位 | 64 棵、深度 8；当前 `bootstrap=False`、`max_features=1.0`，不能照搬随机森林有放回抽样图 | S3；E3、E4 |
| `gradient_boosting_training@1` GBDT 梯度提升 | 以训练目标均值起步 → 新树拟合剩余误差 → 依学习率顺序修正 → 累加增量树预测 | 平方误差、64 轮、深度 3、学习率 0.08；不是独立树平均，无自动参数搜索或重要性成果 | S3；E3、E4 |
| `hist_gradient_boosting_training@1` 直方图梯度提升 | 训练输入分箱 → 汇总各箱梯度并选切分 → 逐轮修正预测 → 累加并还原单位 | 64 轮、最多 15 叶、深度 8、学习率 0.08、关闭早停；不能宣称用最终评价资料选择轮数或已补齐缺失指标 | S3；E3、E4 |
| `lightgbm_training@1` LightGBM 回归 | 训练内缩放和直方图 → 优先扩展收益较大叶子 → 顺序加树 → 导出数值阈值树独立预测 | 64 轮、15 叶、深度 6、学习率 0.08、CPU 单线程且确定性配置；当前未开放类别分裂、SHAP 或预测区间 | S3；E3、E4 |
| `catboost_training@1` CatBoost 数值回归 | 准备数值资料 → 同树层共享条件的对称树 → 逐轮优化误差 → 复用树、比例和偏置预测 | RMSE、64 轮、深度 4、学习率 0.08、CPU 单线程；当前不接类别输入，不能展示类别编码能力 | S3；E3、E4 |
| `mlp_training@1` 多层感知机回归 | 训练内标准化 → 16 个 tanh 隐藏单元变换 → L-BFGS 优化权重和偏置 → 冻结网络前向预测 | 最大迭代 2000、函数预算 20000、tol 0.001；非 mini-batch/随机 Epoch 流程；未收敛拒绝，不是 LSTM、影像或架构搜索 | S3；E3、E4 |

## 3 种专门曲线与历史线性

| 准确引用与名称 | 4 个真实步骤 | 不应宣称的能力／必须保留的边界 | 源码／已有证据 |
| --- | --- | --- | --- |
| `historical_logistic_training@1` 逻辑斯蒂日期曲线 | 按地块／作物／种植季组织日期观测 → 有界多初值最小二乘估计上限／增长率／拐点 → 核验可辨识性和饱和覆盖 → 同一已拟合对象的后续日期求值 | 至少 8 个不同非负驱动值；日期是驱动，非天气／土壤机理解释；运行入口允许后段数值外推不等于田间外推有效 | S4；E4、E7 |
| `gompertz_curve_training@1` Gompertz 单因素曲线 | 按日期筛训练的实测 X/Y → 归一化后多初值拟合三参数 → 检查边界／条件数／覆盖 → 冻结曲线求值并检查外推政策 | 一项 X、一项非负 Y；至少 8 个不同 X；零下渐近线、递增饱和；默认拒绝域外，不是任意关系或多因素回归 | S5；E4、E6 |
| `richards_curve_training@1` Richards 单因素曲线 | 按日期筛训练的实测 X/Y → 多初值拟合上限／增长率／拐点／形状 → 检查边界／条件数／覆盖 → 冻结曲线求值并检查外推政策 | 形状参数在 0.01—20 有界范围；其他边界同 Gompertz；命中边界拒绝，复杂形状不代表一定可辨识 | S5；E4、E6 |
| `multivariate_linear_training@1`、`@2` 历史线性 | 先保留训练资料 → 给因素分配系数和截距 → 最小二乘求解 → 保存并复用系数预测 | 不自动删除恒定因素，无正则化；秩不足拒绝。@1 与 @2 的采样协议和状态修订不同，不能互换模型或静默升级 | S1；@1 为 E5，@2 为 E1 |

其余历史引用 `random_forest_training@1`、`xgboost_training@1`、`gaussian_process_training@1` 分别与 @2 共用算法原理；采样身份与实际状态协议仍以各准确合同为准。旧线性两版加其他三种旧版共 5 个历史引用，与 22 个当前引用合计 27 个；图解身份独立修订，不改变方法修订。

## 已有运行证据分层

本轮盘点没有运行算法、容器、数据库或生产调度；以下引用的是仓库中已有验收记录。代码存在、目录可选、镜像已构建、算法曾在隔离环境执行、生产调度成功是不同结论。

| 代号 | 环境／准确范围 | 能证明什么与不能证明什么 |
| --- | --- | --- |
| E1 | `components/sample_learning/README.md:3`、`:7`、`:9`；`runtime-profiles.json`、`manifests/`、`verify.py`；`tests/test_collection_sample_contracts.py` | 四方法 @2 的本地隔离制品与独立训练／预测交付，保留采样身份；当前文档明确镜像为本地构建验收，不据此声称已上线所有准确修订。`test_sample_scheduler_live.py` 是可复跑入口，本轮没有执行。 |
| E2 | `coding/static-source-reuse-and-model-features-20261129.md:185`、`:197`、`:209`；`tests/test_adaptive_regression.py` | @3 独立训练、预测、诊断容器已运行 13 行训练、4 行留出，错误单位／缺列／背景变化拒绝；属于已记录本地隔离合成验收。 |
| E3 | `coding/tabular-method-expansion-20261126.md:45`、`:54`；`coding/tabular-method-acceptance-20261126.json` 的 `container_verification` | 15 新方法共 30 个固定身份镜像，用真实 `ContainerRunner` 在无网络、非 root 环境训练和独立预测；30 个错单位／非实测标签拒绝。生产实现的 Runner 不等于生产环境实际调度。 |
| E4 | [模板系统验收用例](../tests/test_template_system_acceptance.py)与[准确计划夹具](../tests/fixtures/template-system-acceptance-plans.json) | 公开保留 25 模板及方法组合的可复跑入口。历史报告记录 550 组合：477 组算法训练／评价／模型复用，61 登记范围拒绝、12 科学合同拒绝；业务来源边界和观测为模拟。这些历史计数不替代本轮执行结果，也不证明生产调度或田间精度。 |
| E5 | 历史线上验收记录（内部留存，不随公开源码分发）；[旧版表格算法行为用例](../tests/test_tabular_learning.py)提供公开算法复核入口 | 旧四方法曾记录 8 个调度训练／预测成功，资料为合成工程资料；公开算法用例不等同于该线上记录，不能把这些历史结果扩展为当前 19／22 种全部线上通过。 |
| E6 | `components/sigmoid_curves/README.md:3`、`:42`；`coding/sigmoid-curve-integration-20261126.md`；`tests/test_sigmoid_curves.py` | 两曲线本地准确镜像、真实隔离 Runner 的合成参数恢复案例，错单位／尺度／外推／标签／状态拒绝；不证明田间精度或生产制品部署。 |
| E7 | 历史日期曲线线上验收记录（内部留存，不随公开源码分发）；[里程碑验收用例](../tests/test_milestone_acceptance.py)提供公开工程复核入口 | 历史记录包含日期曲线训练、6 条留出评价及复用模型独立预测；只覆盖当时准确组件、配置和工程资料。公开用例需另行运行，不能视为本轮线上验收。 |

E4 的历史记录说明：早期批次的安装元数据曾显示旧版，后续换正式 wheel 并做代表复验；原始记录未重写。这里不将早期全矩阵说成正式 wheel 环境下的一次新全量回归，也不把来源 HTTP 模拟说成第三方实采。

## 原理核对依据

库文档用于核对一般原理；实际参数、输入与输出范围以仓库准确实现和合同为先。没有把库支持但本项目未开放的功能写进展示。

- [scikit-learn 1.7 集成方法](https://scikit-learn.org/1.7/modules/ensemble.html)：区分随机森林有放回抽样、Extra Trees 随机切分、顺序提升；当前参数是否抽特征仍核对本机 1.7.2 实例。
- [scikit-learn 1.7 交叉分解](https://scikit-learn.org/1.7/modules/cross_decomposition.html)：PLS 联合使用 X/Y；PCR 的 PCA 仅由 X 学习。两者在本项目都导出等价线性映射，预测不重新拟合。
- [XGBoost 模型原理](https://xgboost.readthedocs.io/en/stable/tutorials/model.html)：按目标的梯度和曲率逐轮添加树，与独立树平均不同。
- [LightGBM 4.6.0 特性](https://lightgbm.readthedocs.io/en/v4.6.0/Features.html)：直方图与按叶子收益生长；本项目仍限制数值输入、固定叶数／深度／线程。
- [CatBoost 算法阶段](https://catboost.ai/docs/en/concepts/algorithm-main-stages)：迭代提升的原理；本项目只交付数值对称树状态，未开放类别编码流程。

## 本轮内容验收

资源所有说明固定标注“原理示意，不代表本次训练数据或结果。”；图形采用 `dot/line/box/text`，240×140 画布，六种平台语义角色。图文由 API 数据表达，前端无需按算法分支生成文案或图形。

本轮已执行的只读／静态检查：

- `.venv/Scripts/python.exe` 读取 `method_declarations()`、`method_directory({})`：27 准确声明、22 当前方法；没有连接数据库。
- 读取本机固定估计器 `get_params()`：随机森林 `bootstrap=True,max_features=1.0`；Extra Trees `bootstrap=False,max_features=1.0`。仅实例化，未拟合。
- 解析资源：23 展示、27 准确引用、92 步；每步 4 种合法 mark 内最多 56 个。无空 label 的 box，纯图形矩形以闭合折线表示。
- 按前端实际 `validMark` 规则复核：中文估宽 10px、ASCII 6px，文字右侧不超过 236px、基线 10—136px，框内文字横向至少留 8px、框高至少 14px；92 图全部符合。文字包围框无彼此重叠。实际视觉、无障碍与窄屏由主验收另行记录，估宽不能替代截图验收。
- 严格执行 `load_presentations()`：23 展示、27 准确摘要绑定全部通过；对照 `method_declarations()` 的缺项和多余引用均为空。仅加载资源和合同，没有开启数据库。两个自有文件的 `git diff --check` 通过。

关键图形区别另逐项核对，避免只靠计数验收：

| 图形 | 实际检查 |
| --- | --- |
| 随机森林／Extra Trees | 随机森林抽样条有 `A A B C E F`、`B C C D E E`、`A B B D F F`，明确重复和遗漏；Extra Trees 各树资料为完整 `A—F`，不暗示 bootstrap。 |
| XGBoost／GBDT | 顺序图是“当前预测 → 修正树 → 更新预测”，更新后回到下一轮；汇总图用加号累加初始预测和各轮修正。没有画独立树均值。 |
| PLS／PCR | PLS 的 X、Y 箭头共同进入潜变量；PCR 的 Y 无箭头，并标注“此步不使用Y”，下一步才用成分与目标拟合回归。 |
| 标准化／曲线拟合 | 标准化图标明“仅使用训练部分”；曲线前两步标“仅训练资料”。候选曲线用不同增长率／拐点／上限的实际函数形状，保留共同零下渐近线，不用平移上下带冒充不同初值；alt 明确不是置信区间。日期曲线横轴写“日期”，实测单因素曲线写“X”。 |
| 常量背景／不确定性 | 新线性明确分开固定背景和变化因素；旧线性没有该步骤。GP 仅点预测，没有置信带；SVR 的误差带在文字和 alt 中标为优化设置。 |

目录和 inspection 一致性、安全降级、真实页面展示由本轮共享后端／前端验收补记至实施设计；不在本文件虚构尚未返回的结果。
