# 数值表格回归扩展

本包将 15 个数值回归方法接入同一观测表、采样身份、日期划分、冻结状态和独立预测协议。算法及固定配置以 `specs.py` 和准确发布合同为准。目录和镜像均区分训练与预测，不把分析报告登记成模型训练。

| 方法 | 固定配置和状态 |
| --- | --- |
| Ridge / Lasso / Elastic Net | 训练内标准化；正则强度分别 1 / 0.01 / 0.01，Elastic Net 的 L1 比例 0.5；保存整体系数和截距。 |
| PLS / PCR | 最多 2 个成分，受因素数及训练行数约束；PLS 基于 X/Y，PCR 的 PCA 只用 X；保存完整线性映射，预测无需重算投影。 |
| 加性样条 | 每因素 4 结点、三次 B 样条、无基函数偏置列，Ridge α=1；结点只由训练集建立，域外采用常值延伸。保存基函数和系数。 |
| SVR / Kernel Ridge | RBF γ=1/因素数；SVR C=1、标准化目标 ε=0.1；核岭 α=1。保存支持/训练向量和 dual 系数。 |
| kNN | 5 邻居、欧氏距离加权；数值参考使用 KD-tree，JSON 独立求值按距离；零距离只采用重合样本。 |
| Extra Trees | 64 树、最大深度 8，单线程；保存数值索引树，独立求值沿原库 float32 口径。 |
| GBDT | 64 轮、深度 3、学习率 0.08；保存初始常量与增量树。 |
| HistGradientBoosting | 64 轮、最多 15 叶、深度 8、学习率 0.08；关闭早停，不占用最终评价成员；保存数值阈值树。 |
| LightGBM | 固定 4.6.0，64 轮、15 叶、深度 6、学习率 0.08，CPU 单线程和确定性配置；只支持数值因素。 |
| CatBoost | 固定 1.2.8，64 轮、深度 4、学习率 0.08、RMSE、CPU 单线程；关闭训练文件写入，只支持数值因素。 |
| MLP | 单隐藏层 16 神经元、tanh、L-BFGS、最多 2000 次迭代/20000 次目标求值；未收敛拒绝保存。保存纯数值权重和偏置。 |

标准化使用训练期总体均值/标准差；常量列的标准差按 1 处理。所有目标独立拟合，最终预测恢复各目标原单位。模型包含原单位、来源性质、作物、目标采样尺度、截止日、训练行数、引擎版本与来源摘要。保留同点不同样株/样方，不跨对象合并。

输入不补值、不接受类别、布尔或非有限数值。最多 64 个因素、8 个目标、10000 行；SVR/核岭/kNN 最多 1000 训练行，观测行×因素数最多 500000，状态最大 3.8 MB。默认模型没有调参或农业精度承诺。改变目标用途、资料类型或收获器官仍须按原研究关系审核。

状态仅包含有界 JSON 数值，不加载 pickle/joblib、Python 导入符号或客户端路径。每次拟合均比较导出状态和原估计器结果；测试另使用未见资料比对。独立预测检查准确算法、单位、来源性质、作物、采样尺度和截止日，并只执行固定数值表达。核支持样本/kNN 参考样本等属于受保护的训练资料，模型沿原工作区/企业权限读取。

## 独立复跑

以 `components/` 为构建上下文，在 `wheels/` 放入 `requirements.txt` 对应的准确 Linux CPython 3.12 依赖文件；每个算法操作使用独立固定身份：

```text
docker build --network=none -f extended_tabular/Dockerfile --build-arg COMPONENT_CODE=ridge_training -t modarchitect/ridge-training:1 .
docker build --network=none -f extended_tabular/Dockerfile --build-arg COMPONENT_CODE=ridge_predict -t modarchitect/ridge-predict:1 .
```

不得用上述可变 tag 直接授予执行，正式运行配置绑定真实镜像 SHA-256 和对应 manifest 摘要。`examples/observations.json` 是两点、两因素、两目标的合成资料；通过统一文件协议挂载只读输入、受限输出、无网络和非 root 身份执行。`verify.py --output <file>` 使用项目生产 `ContainerRunner`，逐方法实际验证训练、无标签预测、样本身份及错单位/非实测标签拒绝。

项目级设计及范围见 [接入记录](../../coding/tabular-method-expansion-20261126.md)。模拟通过只证明工程关系与数值实现，不能代替业务表单实联验、真实调度或独立田间效果。
