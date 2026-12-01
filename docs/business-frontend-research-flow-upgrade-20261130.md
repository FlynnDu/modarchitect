# 业务前端研究流程图改造说明

> 2026-12-02 更新：平台新增 `inspection.flow_presentation`，节点标题及必要数据接入说明已由 API 返回。已经接入本说明的业务前端，请按 [流程标题 API 对接](business-frontend-research-flow-api-20261202.md) 更新共享 consumer。本页保留原交付背景，其中“标题仅在 JS、API 没有标题”的旧结论以新说明为准；原 ZIP 保留作为历史证据。

日期：2026-11-30。适用对象：业务端独立研究设计器。展示文案基线：modarchitect v0.5.21；接口结构保持 `inspection.schema_version=1.0`。

## 0. 已完成六环节的业务端：本次只需统一文案

| 原显示 | 新显示 | 辅助说明 |
| --- | --- | --- |
| 建模与留出数据 | **训练与验证数据** | 前期数据用于训练，后期数据保留用于检验预测效果。 |
| 时间留出评价 | **预测效果检验** | 将未参与训练的实测值与预测值对比，查看预测误差。 |
| 待评价 / 尚无评价结果 | **待检验 / 尚无检验结果** | 仅同步本卡的状态和结果文案，不影响实际检查结果。 |

对应 ViewModel 类型仍为 `partition` 与 `evaluation`；`dataset/evaluation` key、连线、划分规则和原始方案不变。非时间评价仍按真实方法展示。本次核对的方案详情 JSON 不包含上表两个标题，标题存在于本系统提供的 `designer/flow-overview.js`；业务端引用该模块时加载新版，复制代码的业务端需同步修改并重新构建。无需修改数据库或重建研究方案。

下文保留完整流程接入方法；已经完成六环节的业务端不用重新实施数据接入改造。

## 1. 这次需要改什么

将当前“研究资料 → 模型训练 → 研究成果”改为能够解释数据如何进入模型的流程。**改业务前端的展示投影和画布，不改已经保存的研究定义、计算组件、数据库或采集执行规则。** 服务端升级不会自动升级业务端自己的设计器代码。

当前核验结果：同一份已保存训练方案，v0.5.20 自带设计器可生成五环节五条边，数据划分和时间留出评价都在。用户本次还要求将“数据接入与样本构建”单独展开，因此这类单模型、时间留出的业务页面目标是下面的六环节。**六环节是本次业务 UI 的目标，不是说现有接口已经返回六个计算节点。**

```mermaid
flowchart LR
    A[01 研究资料] -->|准确来源与指标| B[02 数据接入与样本构建]
    B -->|验收、配对后的观测表| C[03 训练与验证数据]
    C -->|训练期资料| D[04 模型训练]
    D -->|模型与预测| E[05 研究成果]
    E -->|预测结果| F[06 预测效果检验]
    C -.留出期实测.-> F
```

不要给所有研究硬编码六张卡。分析、预测、模拟、串联、并行及原生资料使用各自真实依赖；没有时间留出合同的研究不额外显示“时间留出评价”。

## 2. 修改位置与交付边界

未取得业务前端源码，因此下表是职责位置，不是假定已存在的文件名。

| 业务前端位置 | 必须修改的内容 |
| --- | --- |
| 方案详情请求/状态管理 | 保存后按 ID 回读；固定当前修订，加载准确组件合同及输入目录 |
| 流程图投影函数 | 从定义、inspection、组件能力生成本地展示节点和边；增加数据接入、划分及评价投影 |
| 卡片组件 | 支持 `data_entry` 展示类型，增加来源进入方式、配对和未就绪说明 |
| 连线和布局 | 按依赖生成边；插卡后重新计算拓扑层级和坐标；保留留出实测支路 |
| 缓存与构建 | 从详情入口到画布子模块一并更新资源版本；替换业务端实际部署的 JS 制品 |

本次不新增 API。`data_entry`、`stages`、`edges`、节点坐标等都是**前端 ViewModel 字段**，不是要求服务端已有这些响应字段。当前 API **没有 `inspection.data_flow`**。不要把本地展示节点写进 `definition.composition.nodes`，也不要把整个 ViewModel 随保存请求提交。

## 3. 使用哪些真实接口

以下是 modarchitect 的正式路径，业务端沿用自己的后端转接地址。服务 Key 仍由业务后端注入，企业范围来自当前业务登录态；保持与创建方案时相同的 `provider_name/company_id`。不能为了回读切换到匿名工作区接口。

| 用途 | 接口与处理 |
| --- | --- |
| 保存后、当前方案回读 | `GET /api/v1/research/design-drafts/{design_id}`，读取 `configuration.definition` 和同级 `inspection` |
| 准确历史正式版本 | `GET /api/v1/research/design-versions/{version_id}`，使用该版本返回的完整定义及 inspection，不能改读最新模板 |
| 新建模板预览 | `GET /api/v1/research/study-templates/{template_id}`；历史引用保留准确 `sha256` |
| 未保存的当前编辑内容 | `POST /api/v1/research/definitions/inspect`，**正文直接是 definition**；响应直接是 inspection，不是 `{definition: ...}` 包装 |
| 准确组件详情 | `GET /api/v1/model-center/components/{code}?revision={revision}`；按每个实际节点的准确组件身份加载 |
| 来源分类与目录说明 | `GET /api/v1/model-center/research-inputs`；使用实际返回的一级、二级分类，不复制旧版本指标数量 |

原保存与版本流程继续沿用。已发布方案只读；改展示不需要“开启草稿”或重新发布研究。老版本 `inspection=null` 时，保留已知计算结构并提示“历史资料说明待补充”，不把另一个模板的规则套进去。

## 4. 字段怎么用

| 展示信息 | 准确字段 | 消费规则 |
| --- | --- | --- |
| 方案与当前配置 | `configuration.definition` | 已保存页以回读内容为准，不能继续使用保存前的本地副本 |
| 版本身份 | `design_id/revision/configuration_sha256`；历史页的准确版本 ID | 用于关联当前响应和缓存；不要混用 `configuration.sha256` 与外层摘要 |
| 资料组 | `inspection.materials[]` | 非参数外部资料；保留 `code/kind/data_type/variable_codes` |
| 来源与进入方式 | `materials[].sources[]` | 读取 `variable_code/source_name/category/unit_kind/selectors/execution/data_available`；按变量 code 关联定义中的名称和单位 |
| 模型中的实际用途 | `inspection.nodes[].input_usages[]` | 按节点、端口、变量和 `role/phases` 区分 X、实测标签、训练、预测与评价用途；不能只凭变量名称判断 |
| 真实计算步骤 | `definition.composition.nodes[]`、`inspection.nodes[]` | 每个实际节点一张计算卡，按 `node.code` 关联；参数输入不再单独画成数据来源 |
| 输入依赖 | `nodes[].bindings[]` | `source.node=null` 为外部输入，否则来自上游节点；保留输入、输出端口身份 |
| 训练参数 | `inspection.nodes[].parameters`、`request_input/runtime_fields` | 读取实际请求配方；`parameters=null` 不补造参数；运行时字段不允许静态覆盖 |
| 训练与预测能力 | 组件详情的 `research_contract.capabilities` | 根据 `operations/state_output/inference/input_uses` 识别；不能再以 `research_model.kind` 或组件修订等于 1 为条件 |
| 方法的变量表端口 | `research_contract.request_schema.properties[field]["x-research-variables"].table_port` | 核对 features/targets 取自哪张表，不假定所有模型都使用同一个端口名 |
| 划分合同 | `definition.evaluation`、inspection 的 `evaluation`、节点参数 | `split_unit=time` 才表示时间留出；固定截止日读实际 `training_end`，自动日期读运行时规则 |
| 成果 | `definition.composition.outputs`、`inspection.outputs[]` | 按真实产生节点和端口分组；`reusable_model=true` 表示声明可复用，不等于已经训练、保存或发布 |
| 设计和执行状态 | `inspection.checks.configuration/operation/execution` | 三类独立展示；配置通过不代表数据就绪或已执行 |

`inspection.nodes` 是计算步骤列表，不是页面全部环节。此次方案可以只有一个训练计算节点，但展示六个研究环节。反过来，有多个实际处理或并行计算节点时也不能压成固定的“一张模型卡”。

## 5. “数据接入与样本构建”卡片

位置：研究资料之后、训练与留出划分之前。建议绿色卡片，标题“数据接入与样本构建”。无本次数据时显示“待接入”，主体说明下面的路径，详情展示各来源合同。

| 内容 | 本次场景的表达 |
| --- | --- |
| 自动取数 | 天气、土壤；卫星模板另有 Sentinel-2 来源。按各自来源合同取数，静态土壤不写成每天重新采集，卫星不默认每天有影像 |
| 人工录入 | LAI 通过准确表单/采集任务验收；观察区域、采集人等在实施时绑定，不在设计页假定已经绑定 |
| 进入前检查 | 字段、单位、来源、作物、授权范围与质量按服务端规则验收；前端展示说明和问题，不重写一套验收规则 |
| 样本配对 | 按真实地块、种植季、采样单元、实际样本身份及来源时间合同匹配；地块背景的天气/土壤不冒充区域内实测标签 |
| 输出 | 已验收、已对齐的观测表/数据集，随后按准确规则划分；没有实际数据集时显示“待构建” |

资料进入的业务链路可以在详情展开：

```mermaid
flowchart LR
    A[第三方来源] --> B[按计划取数与回执]
    C[人工采集任务] --> D[表单录入与验收回执]
    B --> E[来源与质量核验]
    D --> E
    E --> F[按实际身份和时间合同配对]
    F --> G[构建并封存本次数据集]
```

这是已有业务链路的说明，不代表当前设计已经发起任务。不要为画流程图调用训练、推进或采集执行接口。取数频率、容许时间窗口、静态背景复用和缺测处理按准确来源/构表合同执行，前端不能默认全都同日或自动填充。

## 6. 状态与数量：按证据显示

| 实际返回 | 显示 | 不能据此显示 |
| --- | --- | --- |
| `sources[].execution.available=true` | 来源通道支持接入 | 本次资料已采集、已构表 |
| `available=false`，附 reason | 对应来源待接通/受阻及原因 | 自动开放执行资格；也不要把无关候选来源当成模型必需输入 |
| `data_available=null` | 本次数据未核对/待提供 | 0 条、已完成、100% |
| `checks.configuration.status=passed` | 配置检查通过 | 训练完成 |
| `checks.execution.status=not_checked` | 本次执行条件待检查 | 已通过执行验收 |
| 固定 `training_end` | 展示该日期及“截止日及以前/之后”的范围 | 根据日期跨度推算样本数量 |
| `runtime_fields.training_end=training_holdout_cutoff_date` | 按实际观测日期自动确定截止；有封存运行后展示准确结果 | 在方案预览里自行补一个日期或比例 |
| `evaluation.strategy=saved_policy` 且比例为空 | 展示实际保存的截止/划分策略 | 补成 80/20；只有 `automatic_dates` 才读取其实际 `training_percent` |
| 没有运行、数据集或成果回执 | 待构建、待训练、待产出、待检验 | 虚构样本量、模型版本或误差数值 |

方案详情只有设计元数据时，数量保持未知。实例页需要的真实数量、数据集和运行状态复用已有实例/训练详情接口，按同一次运行及封存输入关联；不得借用另一实例或最近一次预测覆盖训练结果。时间留出评价不称为“独立地块验证”。

复用参考投影时注意：`flowOverview().rows` 是指标用途列表，不是观测记录；不能把它的 length 当作训练样本量。已识别划分的记录数在 `split.rows/periods/holdout` 中，仍以实际数据或运行封存结果为依据。

## 7. 前端实现步骤

1. 回读准确方案，取得同一响应里的 definition 和 inspection。未保存页则对当前完整 definition 发起只读 inspection。
2. 加载所有准确组件详情及输入目录；组件缓存键使用 `code@revision`。新组件即使没有旧 `kind` 标记，仍按完整能力合同识别。
3. 先构建实际来源、计算、成果的依赖图，再投影支持的划分和评价环节。可复用当前的纯函数 [`flowOverview`](../modarchitect/web/designer/flow-overview.js)、[`flowDataset`](../modarchitect/web/designer/modeling.js) 和 [`dependencyLayers`](../modarchitect/web/designer/graph-layout.js)。它们及传递依赖需一起采用，不能只替换一个函数名或复制旧引导编辑资格判断。
4. 对已确认的单观测表、单训练节点、时间留出流程，在来源和划分之间插入 `data_entry` 展示节点。配套[完整参考函数](examples/expand-research-data-entry.mjs)可直接阅读和移植；它只操作 ViewModel，不修改 definition/inspection。
5. 原 `来源 → 划分` 边替换为 `来源 → 接入构表 → 划分`，保留 `划分 → 训练`、`训练 → 成果`、`预测成果 → 评价` 及 `划分 → 评价` 的留出实测支路。插卡后重新计算层级、坐标和连线，不保留原坐标。
6. 业务画布真正消费扩展后的 ViewModel，并支持 `data_entry` 卡片类型。仅请求新版 API、仅替换页头版本号、或者仍由旧渲染函数重新生成三张卡，都不构成完成。

参考接入位置，`businessGet*` 表示业务侧现有后端封装，不是新增服务端路径：

```js
// 方案详情完整回读后；组件和输入目录已按第 3 节加载。
const definition = detail.configuration.definition;
const records = new Map(componentResponses.map(record => [
  record.definition.code + "@" + record.definition.revision, record
]));
const base = flowOverview(definition, records, { inputCatalog });
const viewModel = expandDataEntry(base, detail.inspection);
renderBusinessCanvas(viewModel); // 应接业务端实际卡片/连线组件
```

异步与缓存还要处理：

- 合同未加载完成时显示“正在加载方法与来源”，不要把暂时生成的三卡当作最终结果；加载后必须重新计算 ViewModel。
- 每次打开方案或改变定义递增请求代号；返回时检查当前 `design_id/revision/摘要` 和代号，迟到的旧响应不能覆盖新方案。
- `inspection` 必须对应当前定义；检查失败清除旧检查结果。缺失合同显示“待核对”，不能为了补卡放宽执行条件。
- 保存回读、模板预览、版本切换和历史实例入口共用同一投影函数。阶段 key 由端口/节点身份生成，不能用卡片序号或中文名称充当身份。
- 更新真实入口、懒加载子模块、相关样式和部署制品的缓存版本。不要只替换模版常量或依赖用户清空所有浏览器缓存。

参考函数有意只覆盖本次已核实的训练模式。串联/并行继续保留完整依赖；多组资料只在真实绑定允许时汇合，未接通的原生资料保持“待接入”。不能靠给 `composition.nodes` 增加一个假计算组件来补卡。

## 8. 两组联调预期

下面是展示断言，不是可直接提交保存的请求体。名称相近时按输入指标与准确参数区分，不混用两个方案的日期。

| 项目 | 天气与土壤 LAI 方案 | 天气、土壤与卫星 LAI 方案 |
| --- | --- | --- |
| 已选指标 | 6：3 天气、2 土壤、1 人工 LAI | 7：上述 6 项加 NDVI |
| 训练 X / 标签 Y | 5 个 X，Y 为实测 LAI | 6 个 X，Y 为实测 LAI |
| 本次核验的截止日 | `2026-06-20` | `2025-05-20` |
| 实际计算组件 | `multivariate_linear_training@2` 一个 | 相同 |
| 已有五环节投影 | 来源、划分、训练、成果、评价 | 相同 |
| 本次业务 UI 目标 | 增加独立接入构表卡后六卡六边 | 相同 |
| 无运行时 | 样本量未知；待接入、待构建、待训练、待检验 | 相同 |

卫星方案的来源回读为：Open-Meteo、SoilGrids、标准人工记录、Sentinel-2 L2A 单景参考窗口。已采用来源直接提供 NDVI，不应凭空恢复旧版 B04/B08 转 NDVI 的计算卡。准确旧版本若本来有该计算节点，则按旧定义继续显示。

## 9. 验收与交付清单

| 场景 | 通过条件 |
| --- | --- |
| 新建未保存 | 当前训练例六卡六边；中间接入卡解释进入方式；不出现实际样本量或完成状态 |
| 保存后重新打开 | 使用回读定义/inspection，仍为相同依赖；保存正文和摘要不包含任何展示节点或坐标 |
| 正式版本只读/切换历史 | 按准确版本回读；不改原版本、已有实施或快照，不用最新模板替换历史计算步骤 |
| 组件异步、请求失败与切换方案 | 加载后重算；缺合同不假装最终三卡或通过；迟到响应不覆盖当前方案 |
| 默认与显式设置 | 固定截止、自动截止、缺省比例分别按合同解释；系统运行时项不可被静态表单覆盖 |
| 无数据/缺标签/来源未接通 | 状态和具体缺项可解释；不能补造行数、日期、目标或开放执行 |
| 已有实际数据/运行 | 真实计数、同次运行成果和留出配对一致；修改展示不产生新任务、训练或数据集 |
| 时间与非时间模式 | 时间留出支路完整；分析/预测等不误显示训练或时间留出，不按标题猜类型 |
| 串联、并行和原生资料 | 每个实际节点保留，边有真实端口依据，配置参数不冒充数据源 |
| 重复打开、多入口 | 卡片与边不重复；详情、模板、历史入口使用同一投影 |
| 桌面与窄屏 | 卡片、状态、参数、详情和连线不遮挡；缩放/全屏/退出可用；保留可读字号 |
| 实际上线入口 | 确认业务页面加载新构建制品，并留存当前例与历史例截图；API 200、版本号或自带设计器截图不能替代 |

业务前端交付时请附：修改文件/提交、实际页面地址、采用的方案修订、保存前后定义未改的对照、上述场景结果及桌面/窄屏截图。无须重建现有研究方案。当前文档和示例只交付调整方法，不宣称业务端页面已经更新。

## 10. 配套示例与复跑

- [公开合同示例 JSON](examples/research-flow-data-entry.fixture.json)：来自公开模板、组件和目录，不含企业 Key、真实用户数据或生产研究身份；仅用于展示校验，不是保存请求体。
- [接入卡片参考函数](examples/expand-research-data-entry.mjs)：使用已有五环节 ViewModel 生成当前目标六环节，保留原留出边且可重复调用。
- [示例运行器](examples/run-research-flow-example.mjs)：核对六卡六边、原始定义未变、原留出分支保留、空 inspection 不伪造节点和重复调用不增加卡片。

在项目根目录或配套包解压后的根目录执行，使用 Node.js 22 或更高版本，无需安装第三方依赖：

```sh
node docs/examples/run-research-flow-example.mjs
```

预期 `base_stages=5`、`expanded_stages=6`、`expanded_edges=6`，三个校验标志均为 true。这只是参考投影校验，不能代替业务页面的保存回读、异步和截图验收。

字段原始合同见[统一研究资料与规则响应](research-inspection-api.md)；保存与版本流程见[业务 API 对接](business-api-integration.md)及[版本对接](research-version-integration.md)。
