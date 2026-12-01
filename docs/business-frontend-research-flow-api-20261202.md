# 研究流程图：采用平台标题与数据接入说明

日期：2026-12-02。适用已接入 2026-11-30 六环节参考包的业务前端。本次新增 `inspection.flow_presentation`，保持外层 `inspection.schema_version=1.0`。不需要删除数据、重建方案或改保存正文。本文和新参考包取代旧说明中“标题只在 JS、API 不提供标题”的结论。

## 1. 这次业务前端改什么

1. 对当前准确 `definition` 读取 `inspection`，从其 `flow_presentation` 采用标题和必要描述。
2. 将旧 `expandDataEntry` 替换为本包共享消费函数，或者让现有投影调用 `applyFlowPresentation(base, inspection)`。内置设计器也调用同一函数；今后平台调整节点标题时，前端不再维护对应中文映射表。
3. 保留现有实际依赖、运行状态和来源详情。不要把整个显示合同存回数据库或提交到方案保存接口。
4. 更新业务端真实入口及其依赖缓存版本。仅更新 API 服务不会替换业务端已经打包的旧 JS。

默认中文标题为“训练与验证数据”“预测效果检验”；新增数据接入卡标题为“数据接入与样本构建”。它们由平台 API 提供。计算节点名继续遵从该准确方案的自定义名称及准确组件名称。

## 2. 新合同及身份

以下只展示新增附件；实际 API 仍返回原有 `materials/nodes/outputs/evaluation/checks`。

```json
{
  "flow_presentation": {
    "schema_version": "1.0",
    "kind": "research_flow",
    "definition_sha256": "准确 definition 的平台 canonical_json SHA-256",
    "stages": [
      {"code":"dataset", "kind":"partition", "title":"训练与验证数据", "description":"前期数据用于训练，后期数据保留用于检验预测效果。", "input_code":null},
      {"code":"evaluation", "kind":"evaluation", "title":"预测效果检验", "description":"将未参与训练的实测值与预测值对比，查看预测误差。", "input_code":null},
      {"code":"data-entry:observations", "kind":"data_entry", "title":"数据接入与样本构建", "description":"按准确来源取数或录入，经字段、单位、范围与质量验收，按实际采样身份和时间合同配对构表。", "input_code":"observations"}
    ]
  }
}
```

这是结构示意，摘要占位字符串不能作为真实响应。实际 `definition_sha256` 必须是 64 位小写十六进制；`stages` 还包含当前来源、计算和成果的标题。数组顺序不表示执行顺序，依赖仍从准确方案推导。

| 字段 | 使用约束 |
| --- | --- |
| `schema_version/kind` | 仅消费已支持的 `1.0/research_flow`；未来版本回退旧展示 |
| `definition_sha256` | 绑定本次检查的完整准确定义；不等于外层版本 ID、配置封装文件摘要或数据集摘要 |
| `stages[].code/kind` | 按稳定身份和类型关联现有阶段，禁止用中文标题或序号作键 |
| `title/description` | 新 API 权威文案，使用文本节点渲染；不得作为 HTML 或脚本执行 |
| `input_code` | 资料/接入阶段的准确外部输入引用；从已有 `materials` 读取来源信息 |

稳定 code：单来源 `inputs`，多来源 `input:{port}`，计算 `node:{node_code}`，单成果组 `products`，多成果组 `products:{origin}`，划分 `dataset`，评价 `evaluation`，接入 `data-entry:{port}`。同一个方案的中文标题变化不会改变这些身份。

`flow_presentation` 不包含任务完成状态、观测数、误差值、坐标或一份新的执行 DAG；这些继续来自已有准确合同和本次运行回执。`nodes[].presentation` 则是计算方法原理图，两者用途不同。

## 3. 读取与接线

| 页面情境 | 数据来源 |
| --- | --- |
| 当前未保存内容 | `POST /api/v1/research/definitions/inspect`，正文直接是完整 `definition`，响应直接为 inspection |
| 保存回读 | `GET /api/v1/research/design-drafts/{design_id}` 的 `configuration.definition` 和同级 inspection |
| 准确正式版本 | `GET /api/v1/research/design-versions/{version_id}` 的定义与 inspection |
| 模板预览 | `GET /api/v1/research/study-templates/{id}` 的定义与 inspection；历史模板带准确摘要 |
| 旧运行 | 先读取该 run 封存方案，再检查这份定义；不能沿用当前编辑草稿的 inspection |

授权保持原有工作区或业务企业范围。检查接口只读，不发起训练、采集或构表。

已有业务 ViewModel 可保留旧适配入口：

```js
const base = flowOverview(definition, records, { inputCatalog });
const viewModel = expandDataEntry(base, inspection, expectedDefinitionSha256);
renderBusinessCanvas(viewModel);
```

新调用也可直接传入 inspection，由 `flowOverview` 内部使用相同 consumer：

```js
const viewModel = flowOverview(definition, records, {
  inputCatalog,
  inspection,
  definitionSha256: expectedDefinitionSha256
});
```

`expectedDefinitionSha256` 可省略；若业务后端有按平台 `canonical_json` 算出的可信摘要，应传入并拒绝不匹配。**不要直接用浏览器 `JSON.stringify` 算摘要与平台比较**，两端浮点表示和规范化规则可能不同。未自行实现同一摘要算法时，必须按“同一响应的定义与 inspection”绑定，并用当前定义指纹、版本 ID、请求代次拒绝迟到回包；收到的摘要随该准确响应保存，不能借用另一方案摘要来充当校验。

定义变化、打开另一研究或检查失败时清除旧 inspection。未检查成功时可显示已知依赖的兼容图，不能保留上一研究的通过状态、标题或接入卡。内置页面对旧运行按封存定义单独请求检查，缓存也按准确正文指纹分开。

## 4. 六环节的范围与兼容

只有准确普通训练流程已有“观测来源 → 时间划分”真实展示边、且平台声明匹配 `input_code` 的接入阶段时，consumer 才在这条边上展开接入卡。保留“划分 → 检验”的验证实测支路。典型结果为六卡六边：

研究资料 → 数据接入与样本构建 → 训练与验证数据 → 当前模型训练 → 研究成果 → 预测效果检验。

分析、预测、非时间留出、多步骤串并联、原生资料不强制套六卡。旧定义中真实存在的预处理和计算节点保留。旧 API 缺附件、未知附件版本、摘要不匹配时保留原有依赖投影；这不表示历史数据需要重建。

来源通道可用只代表支持接入，不表示本次采集完成。没有数据或回执时，接入卡显示“待接入”；已有数量时仍显示“待核对”，不由目录能力推算完成状态。

## 5. 参考包与验收

新版包：`business-frontend-research-flow-upgrade-20261202.zip`。保留 2026-11-30 旧包作为历史证据，不用旧包文件名覆盖。

在项目根目录或解压根目录执行（Node.js 22+，不需 npm 安装）：

```sh
node docs/examples/run-research-flow-example.mjs
```

预期：旧兼容基础 `base_stages=5`；新 API 内置与业务共享结果 `native_stages=expanded_stages=6`、`expanded_edges=6`。`input_immutable/idempotent/validation_branch/shared_consumer/api_titles/wrong_definition_rejected` 均为 true。

业务页面还需验收：新建未保存、保存回读、正式版/旧运行切换、缺字段及未来版本、检查失败/迟到响应、真实 API 改标题、重复打开无多卡、桌面/窄屏。样例通过不能替代实际页面验证。本包只交付平台合同与参考消费逻辑，不宣称独立业务前端已发布。

完整字段见 [统一检查响应](research-inspection-api.md)，真实状态与来源关系仍按 [原完整接入说明](business-frontend-research-flow-upgrade-20261130.md) 的来源、尺度和状态规则处理；其中旧的“JS 控制标题/无 API 标题”描述以本文为准。
