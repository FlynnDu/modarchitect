# modarchitect 农业建模知识库

知识库记录可追溯的农业建模证据、科学概念和项目开发约束。开工时先定位相关规则，阅读文献时从来源页回查原文。当前覆盖作物模型构建、作物分类与物候、温室番茄多模态表型及蒸腾灌溉研究；关联材料不重复计算为独立验证。

## 从问题进入

| 想查什么 | 入口 |
| --- | --- |
| 两份新增番茄材料讲了什么、原文在哪里 | [学位论文来源](sources/lu-2026-greenhouse-tomato-irrigation.md)、[三合一稿来源](sources/ma-2026-multimodal-tomato.md)。 |
| 鲜重、干物质、参考标签与影像估测如何区分 | [多模态表型与代理标签](concepts/multimodal-phenotyping-and-proxy-labels.md)。 |
| 蒸散、蒸腾与灌溉指令是什么关系 | [温室水量平衡与控制](concepts/greenhouse-water-balance-and-control.md)。 |
| 哪些论文数值有冲突、哪些还不能直接采用 | [16 项证据差异与缺口](concepts/greenhouse-tomato-evidence-gaps.md)。 |
| 如何转成可追溯的研究与验收 | [番茄表型到灌溉的证据映射](applications/greenhouse-tomato-phenotyping-irrigation.md)。 |
| 对当前组件库、采集与研究模板有什么实际帮助 | [现有能力对照与采用顺序](../coding/wiki-component-study-assessment-20261126.md)，附准确目录快照与待补条件。 |

## 开发与维护

| 页面 | 用途 |
| --- | --- |
| [作物建模开发标准](development/crop-model-development-standard.md) | 研究问题、测量尺度、数据划分、计算和成果的开发与验收要求。 |
| [知识库维护规则](AGENTS.md) | 原件管理、引用、入库、查询和检查流程。 |
| [工作日志](log.md) | 记录来源入库、可复用结论和核验结果。 |

## 建模概念

| 页面 | 用途 |
| --- | --- |
| [研究问题与证据](concepts/research-purpose-and-evidence.md) | 区分关联、预测、机理情景和处理效应，选择相应的证据。 |
| [作物生长过程](concepts/crop-growth-processes.md) | 按物候、冠层、干物质和胁迫理解过程依赖。 |
| [观测、参数与校准](concepts/observations-and-calibration.md) | 指标角色、试验单元、收获器官称重、卫星空间统计和参数等效性。 |
| [敏感性与模型验证](concepts/sensitivity-and-validation.md) | 区分敏感性与不确定性，按适用场景选择时间、地块、种植季或采集点留出。 |
| [模型类别、状态与运行生命周期](concepts/model-families-and-lifecycle.md) | 区分拟合、训练、模拟、校准和同化，核对参数责任、可复用状态及评价公式。 |
| [多模态表型与代理标签](concepts/multimodal-phenotyping-and-proxy-labels.md) | 明确单株茎叶鲜重、模态特征、异速参考标签及上游拟合边界。 |
| [温室水量平衡与控制](concepts/greenhouse-water-balance-and-control.md) | 区分参考蒸散、称重蒸腾、机理罚项、未来输入与实际灌溉动作。 |
| [温室番茄证据差异与缺口](concepts/greenhouse-tomato-evidence-gaps.md) | 集中登记两份材料的数值冲突、来源重叠、时序及效果证据边界。 |

## 应用案例

- [从番茄表型监测到灌溉研究的证据映射](applications/greenhouse-tomato-phenotyping-irrigation.md) 连接论文数据、模型、控制与后续项目验收，不冒充已实现能力。
- [番茄论文的模板与组件适配](applications/tomato-paper-template-components.md) 对照已有模板和组件，区分一套人工鲜重参考研究、水分配置变体，以及影像、时序和控制的待补合同。
- [作物生长与环境因素研究的科学建模流程](applications/crop-growth-modeling-workflow.md) 从确定研究问题到形成可复现结论，用玉米 LAI 预测说明交付判据。
- [怎样研究环境因素和玉米叶面积增长的关系](applications/environmental-factors-and-crop-growth.md) 用同一案例对照预测增益、机理响应和灌溉处理效应。

## 文献与原件

- [卢沐鑫温室番茄智能灌溉学位论文](sources/lu-2026-greenhouse-tomato-irrigation.md) 梳理多模态鲜重、机理与迁移蒸腾模型、控制及单季灌溉对照的证据。
- [三合一温室番茄多模态监测稿](sources/ma-2026-multimodal-tomato.md) 记录标签构造、581 条记录、模态/算法比较、附表及修稿差异。
- [原始资料与解析定位说明](raw/README.md) 提供原件 SHA-256、PDF 页序、Word 段落/表格、关键图表及复算记录。
- [FAO 作物分类与 PCSE 模型合同](sources/fao-icc-and-pcse-crop-contracts.md) 记录用途、生长习性、阶段目录与模型运行资格的区分依据。
- [模型引擎与评价合同的一手资料](sources/model-engine-and-evaluation-contracts.md) 记录引擎输入、状态安全及 R²、NSE、RSR、PBIAS 的公式差异与转用边界。
- [Meier 编 BBCH 生育分期](sources/meier-2001-bbch-growth-stages.md) 区分作物阶段、品种参考天数与实际物候，记录目录采用边界。
- [Pasley 等人的作物模型构建综述](sources/pasley-et-al-2023-crop-model.md) 收录书目、逐章定位、证据边界和公式核对。
- [作物模型综述 PDF 原件](s13593-022-00854-9.pdf) 是文献摘要及页码引用的依据。
- [LLM Wiki 方法原文](llm-wiki.md) 是本知识库分层及维护方式的依据。
