# 计算方式原理步骤图与平台展示合同

## 需求、事实与范围

用户希望在“03 计算与检验”选择方法后，通过图表和中文步骤理解算法如何学习、预测及产生输出；图解由平台 API 统一提供，未来组件按同一规则扩展。示意图不是当前研究的真实训练结果，不新增训练制品、预测区间或解释性成果。

盘点确认：方法采用声明有 27 个准确组件修订；全局当前方法 22 种，普通数值表格模板可选 19 种。另 3 种为逻辑斯蒂日期曲线、Gompertz、Richards；WOFOST/APSIM 是 planned，不能计入已实现。运行证据引用 `coding/tabular-method-expansion-20261126.md` 及其机器记录，区分本地真实算法、隔离镜像、模拟业务边界和生产调度，不将设计目录等同运行就绪。

已有计算组件确属可扩展能力：`docs/calculation-component-rules.md` 和 `coding/model-designer-migration.md#组件架构约束` 规定准确身份、操作、端口、参数、制品、正反例及独立推理。新增展示是上述合同的说明附件，不参与计算或授予执行资格。

## 比较与决定

- 前端按算法名称写图：会复制平台科学说明并使业务端难同步，不采用。
- 给历史 ComponentDefinition JSON 直接加字段：会改变已封存合同摘要，不采用。
- 独立版本化展示资源，按准确组件代码、修订和原合同摘要绑定：复用现有方法目录与检查接口，采用。

`method_declarations()` 已被执行/采用规则消费，不能将图形解析塞入该入口。新增单一 `presentation_for(component)` 查询，供方法目录与 inspection 共用；缺项、坏引用及不支持的展示降级为空并记录诊断，不阻断合法研究保存。独立严格验收检查全量资源，不以运行时降级掩盖包内容错误。

## 合同与依赖

资源：`modarchitect/contracts/research-method-presentations-v1.json`。每条记录包含 `components`（逐准确引用和 `contract_sha256`）及 `presentation`。同一原理可被多个准确修订采用；线性 @3 的常量识别与 @1/@2 不同，须独立说明，预计 23 份图解覆盖 27 个准确修订。

对外新增可选 `presentation`，保持现有目录和 inspection 顶层 `schema_version:"1.0"`：

```text
准确组件+摘要 → 平台展示资源 → presentation_for
                                 ├→ research-methods.items[].presentation → 方法选择详情
                                 └→ inspection.nodes[].presentation → 03 计算与检验
```

展示对象字段为 `schema_version:"1.0"`、`kind:"method_principle"`、`code`、`revision`、`title`、`summary`、`notice`、`steps`、`boundaries`。notice 平台固定为“原理示意，不代表本次训练数据或结果。”。不重复自由声明 outputs，实际成果仍来自准确组件现有输出合同；不用没有消费方的 phase 字段。

每个步骤有 `code/title/description/diagram`，3—6 步，有序且 code 唯一。diagram 包含中文 `alt`、`marks`、`legend`，固定画布 240×140；所有文字由平台数据提供。只有以下可安全渲染的标记：

| type | 字段 | 用途 |
| --- | --- | --- |
| dot | x,y,role | 原始样本、抽样点、树节点和预测点 |
| line | points:[[x,y],…],role,arrow | 趋势、树枝、投影、迭代或汇总方向 |
| box | x,y,width,height,label,role | 数据、模型、潜变量及汇总单元 |
| text | x,y,text,role | 坐标、图注和公式标注 |

角色固定为 input/sample/model/prediction/result/reference，前端统一颜色/线条风格。图例为 `{role,label}`，文字和步骤解释确保不只靠颜色表达。坐标有限且不得出画布，框不得越界；标记最多 80 个，每折线 2—32 点；说明、标注、图例、步骤有长度/数量限制。拒绝额外字段、任意 HTML/SVG 源码、脚本和资源 URL。前端用 DOM/SVG 属性及 textContent 绘制，不执行 API 字符串。

## 科学与研究关系审查

采用知识库标准 1、3、4、5：说明用途与适用边界；先划分资料再拟合预处理；方法原理与实际结果分离。图中的点、树和曲线为明确示意，不声称真实样本数、真实树数量或本次效果。

| 关系 | 本轮影响与验收 |
| --- | --- |
| 研究用途→组件 | 按准确修订解释已有回归/曲线训练，方法选择范围、执行状态、请求参数不改 |
| 组件→指标来源/单位/尺度→作物 | 不新增输入或来源，不把普通回归扩大为分类、因果或过程模拟；历史采样尺度仍由原合同解释 |
| 表单/取数合同→采集项→计划→任务→录入 | 无写入和迁移；复用前轮已核查路径；图解不授予来源或采集资格 |
| 数据集→训练→模型→预测 | 仅说明真实算法；不改封存数据、计算、训练划分、状态及独立推理；只从训练成员拟合预处理 |
| 输出→展示 | 现有真实成果字段继续权威；GP 无预测区间、RF 无特征重要性，不因图解增加这些声明 |
| 历史/安全 | 不改组件、方案、模型及发布摘要；坏图可降级；文本注入、错误版本、越界及重复标注有拒绝例 |

细节按源码核实：RF 为有放回抽样，但当前分裂考虑全部特征；Extra Trees 默认不做 bootstrap；提升树为顺序修正后累加而非 RF 的独立树平均；PLS 使用 X/Y 联合寻找潜变量，PCR 的 PCA 仅看 X；MLP 当前用 L-BFGS，不画不存在的 mini-batch/Epoch 流程；GP 固定核并只返回点预测。

## 实施计划与验收

1. 盘点 19 种普通方法及 3 种曲线、历史修订、运行证据，形成中文步骤与原理图 → 对照准确源码/合同和官方算法资料。
2. 实现有界展示合同、准确摘要绑定及统一读取，接入目录与 inspection → 验证 22 当前/27准确引用、模板范围、坏数据拒绝/降级、旧摘要和执行状态不变。
3. 新增共享 SVG 渲染模块，接入方法详情和 03 主页面 → 两处都消费 API，切换/异步回显一致，缺字段或未来版本回退现有文字，不将图解保存进方案。
4. 保留现有界面风格，桌面多列、窄屏纵排，可读中文步骤和替代文本，静态展示不依赖动画 → DOM 行为测试与真实浏览器桌面/375px 检查。
5. 运行相关 Python/API、前端及自有文件头/Ruff检查，更新本地 WSL 并通过真实 API 回读。禁止用生产数据做回归。本轮不推送、不上线。

使用 karpathy-guidelines 的最小改动及可观察验收；Matt codebase-design 的共享接口和准确边界；ui-ux-pro-max 的语义化步骤、图形替代文本及响应式指导。无需新增图形库或运行依赖。

## 验收结果

2026-12-01 实现完成并加载本地 WSL，未推送或上线。资源有23份说明、27个准确修订、92步；当前API返回22种方法、88步。详见[逐方法盘点](method-principles-inventory-20261201.md)和[业务对接文档](../docs/calculation-method-presentations.md)。

- `.venv/Scripts/python.exe -X utf8 -m pytest -q tests/test_method_presentations.py --basetemp .ops/method-principles-20261201/pytest-contract-final -o faulthandler_timeout=30`：42通过。默认沙箱的socketpair及系统tmp目录权限曾阻断测试，改为允许本地socket的进程与独立工作区临时目录复验；未放宽测试或产品校验。
- `.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_research_methods.py tests/test_research_inspection.py tests/test_growth_research_catalog.py::test_template_method_scope_is_enforced_in_picker_projection_save_and_publish`：16通过；独立WSL PostgreSQL 18.4、非超级用户角色，结束确认临时容器移除。
- `npm test`：256通过。内容最后修正曲线候选形状和日期标注后，`node --test tests/test_method_principle.mjs`再次13通过，覆盖23份图解92步实际绘制。
- 7个自有Python文件Ruff与文件头检查通过；78个组件的摘要/采用资格与本轮基线相同，22个方法删除新增presentation后原字段全部一致。
- `pip wheel --no-deps --no-build-isolation`构建成功；13个本轮产品文件与wheel逐字节一致，包含展示JSON、合同、读取模块及完整HTML→startup→studio→picker/inspection→图解模块/CSS加载链。
- 本地 `http://127.0.0.1:1121/designer/` 已重启加载；真实HTTP核对22/22方法都有图、7个静态入口文件与当前工作区字节一致，既有9项个人研究可读。本轮未向预览库新增研究。

私有日志位于`.ops/method-principles-20261201/`。真实浏览器桌面/375px视觉验收未完成：CUA选取Chrome窗口时返回无法可靠确定当前Windows浏览器URL并要求停止，本轮按要求停止计算机操作。DOM测试、图中文字几何检查和HTTP回读不等于视觉验收。本次没有重跑19种算法的生产调度；已有运行证据层级在盘点文档中分别列明。
