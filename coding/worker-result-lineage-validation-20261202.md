# Worker 成果与冻结输入绑定校验

2026-12-02。承接 [研究版本与训练溯源审查](research-version-training-lineage-20261201.md) 中真实隔离 PostgreSQL 已复现的 D06。用户已授权修复与上线；本文先界定规则，生产与共享数据库验收由主代理统一安排。

## 问题、能力与关系网

`runtime/routes.py` 的内部 complete API 校验 Worker 身份与请求形状；`RuntimeStore.complete` 校验准确 attempt、运行状态和租约后直接接受任意 result。`save_model` 仅确认成功训练，将 `result.pipeline` 登记为模型。已有反例在合法租约下替换 pipeline 中的训练因素，运行仍成功并可登记错方案模型。此证据不表示已证明线上历史成果遭污染。

已有能力可复用：运行的 `input_json/input_sha256` 已封存完整方案、拓扑、准确制品及来源；Worker `execute` 按封存输入运行，产出 pipeline 和逐节点 receipts；结果、模型都有不可变摘要；终态相同回传已有幂等保护。无需改表、换模型格式或重新创建研究。最小补关系是“封存运行输入 → 结果 pipeline/回执 → 新模型登记”，不更改指标、科学单位、采集表单、采样单元、计划、任务、录入或数据集资格。

采用知识库与作物建模开发标准中的准确输入/状态/输出、拟合与独立推理分离、时间切分和证据可复现规则。训练范围可能编译出与原设计不同的兼容准确组件，因此唯一比较基准是**此运行的封存输入**，不能读取最新草稿或最新组件作为替代。API 成果关联检查不重新计算算法，也不构成田间效果或独立验证证明。

## 权威接口与依赖

新增 `runtime/result_lineage.py`，提供 `validate_result_lineage(payload: dict, result: dict) -> None`；无数据库、网络、运行资格查询或数据修改。通过字段路径可定位的 `ValueError` 拒绝错配，由既有 API 异常映射返回错误。复用 `executor.configuration/observation_input` 解释运行槽位与观测投影，复用准确摘要工具，不另造算法名称分支。

调用点由主代理整合：

1. `RuntimeStore.complete` 在终态准确摘要重放早回及 running/lease 检查之后、更新 runs/queue 之前，成功结果调用；先验证 `input_json` 与 `input_sha256`。失败回传保留原有 error 流程。校验失败事务不写成功成果，原有效尝试可随后回传正确结果或失败。
2. `RuntimeStore.save_model` 保留已有模型按同一 run 返回的路径；新登记在成功 train 前提与 `run_view` 验证结果摘要之后，对准确封存输入/结果调用同一规则，然后插入。
3. 历史 read 不运行新校验，不回写旧 JSON；已完成回执仅同 attempt、同结果摘要、同 error 早回，不可借历史标记豁免新的结果。

## 校验范围

| 关系 | 接受条件 |
| --- | --- |
| 操作与来源 | result.operation 与 payload.kind 相同；data_kind 沿 payload 默认规则；input_sources/template_id 与当前运行准确值相同，不能移除已封存来源或借训练来源替代预测来源 |
| 非预测 pipeline | 有状态的准确图必须有 pipeline；无状态 analyze/simulate/calibrate 结果允许且要求 pipeline=None；train 必须有可复用状态 |
| 冻结身份 | 完整 plan、order、profiles、training_data_kind 与封存值相同；诊断组件仅按 payload.training_diagnostics 的准确引用从模型 profiles 排除，仍单独核对诊断回执 |
| 状态/端口 | states、state_ports 恰好覆盖各准确节点 profile.state_output；端口值与准确声明一致，状态为 JSON 对象；不接受未知节点、缺失状态或伪造端口 |
| 截止与样本建议 | cutoffs 按同一 configuration 运行槽位及上游边界推导；input_columns/last_input 与封存观测和现行下一日建议规则一致，不能暗换样本对象或日期 |
| 独立预测 | result.pipeline 与 payload.pipeline 完整相同；训练状态、原训练来源、截止和准确版本保持；result 顶层来源仍绑定这次预测输入 |
| 节点 receipts | 顺序、节点身份、训练或推理准确组件、镜像、输入/输出端口集合与冻结图一致；已知外部输入的摘要可复算；上游输出和下游输入摘要必须相同；预测传入的原模型状态使用其 canonical 输入摘要 |
| 公开成果 | outputs 键恰好等于方案声明；receipt 输出摘要为合法 SHA256；冻结 expected_outputs 如存在则核对 receipt 中准确来源端口摘要 |
| 诊断证据 | 节点集合、诊断准确 component/contract/image、输入观察与模型摘要链接、输出拟合值端口、训练截止及 evidence_sha256 按可验证部分绑定 |

容器 receipt.outputs 保存**实际原文件字节**的 SHA256。现有 result.outputs 和 pipeline.states 只保存解析后的 JSON，不保存原始输出字节；合法 JSON 的空白/键顺序可不同。因此不得用 `canonical_json(解析值)` 摘要冒充原字节摘要去拒绝合法成果。本轮验证准确身份、声明与可复核链接；不声称能从当前协议重新证明已丢弃的原输出文件字节，也不新增假证据。具体状态的维数和值域仍由准确组件校验。未来若需要独立核验该内容，应另设版本化内容摘要/原文件证据合同，不静默改变旧 raw SHA 含义。

## 历史与各操作

旧排队输入缺 `execution_contracts`、`input_sources`、`template_id` 时，以实际封存字段及现有 execute 默认语义解释，不补伪造来源；仍验证完整 plan/order/profiles/state 和回执，不因旧形状整体跳过。旧 queued 正例使用 `test_pre_upgrade_queued_input_keeps_legacy_model_prediction`。模型读取和已完成准确重放不改变摘要；历史尚未登记模型的新登记须满足当时输入所能证明的关系。已登记模型不会被后台改写或删除。

train、predict、analyze、simulate、calibrate 按实际冻结能力和是否有 state_output 分流，不将非训练操作强行解释为训练；冻结原生 artifact 输入和 expected_outputs 继续支持。结果不允许缺失必要 identity 字段。兼容依据是仓库既有协议和实际测试，不加入无证据的宽泛 legacy 开关。

## 验收与分工

新纯函数测试接口已由主代理明确授权；先以准确 ScientificRunner 结果复制篡改 plan 形成红例，再实现。自有文件为本文、新 validator、新 `tests/test_worker_result_lineage.py`；主代理负责 store.py、旧 D06 gap 测试转绿、数据库及发布。

| 正例 | 对应反例 |
| --- | --- |
| 原方案训练与带上游转换训练链 | 改一个因素、评价窗、拓扑顺序、准确修订或镜像 |
| 多状态训练、训练诊断 | 缺/增状态、错端口、换诊断版本或模型引用 |
| 原状态独立预测，训练来源和新预测来源各自保留 | 换原 pipeline 或把预测来源换成训练来源 |
| 合法旧 queued 无来源字段 | 有来源的新请求删来源、旧结果伪造来源 |
| analyze/simulate/calibrate 原生成果 | 操作冒充 train、无状态分析附伪模型、错 artifact 摘要 |
| 非 canonical JSON 容器成果 | 真实图边摘要不一致或外部输入摘要错配 |
| 准确终态重传、已有模型重复登记 | 同 attempt 改 payload 或新登记不合格历史结果 |

纯测试不启动库；主代理使用已确认隔离 PostgreSQL 检验拒绝不写入、正确重试、模型登记和租约/并发/历史重放。复用 `test_research_runtime.py`、`test_runtime_adversarial.py`、`test_training_scope.py`、原生模板执行及 D06 gap 用例。实施后补真实命令、结果、自有 Python 文件头检查和仍待验证项。

## 已实施与本轮无库证据

2026-12-02 完成纯校验模块与 38 项行为用例。`validate_result_lineage` 全部从封存 JSON 推导，不访问当前目录、资格或数据库。receipt 的 configuration 本身不存参数摘要，所以复用现有运行槽位解释计算截止边界；不虚构未记录的参数制品证明。

红绿记录：首先错方案反例因模块缺失失败，最小 plan 比较后通过；随后冻结身份及状态关系反例中 12 项明确失败（未拒绝），补齐权威校验后全转绿。最终命令：

```powershell
.venv/Scripts/python.exe -m pytest tests/test_worker_result_lineage.py -q --tb=short
.venv/Scripts/python.exe -m ruff check modarchitect/runtime/result_lineage.py tests/test_worker_result_lineage.py
.venv/Scripts/python.exe E:/CodexData/home/skills/python-project-standards/scripts/check_python_headers.py modarchitect/runtime/result_lineage.py tests/test_worker_result_lineage.py
```

实际结果：38 passed（11.14s）；Ruff 通过；自有 Python 两文件文件头检查 checked=2、failed=0、scan_errors=0。仅有项目既存 Starlette TestClient/httpx 弃用告警。新文件头按本机 CreationTime 核对，validator 为 00:39、测试为 00:38。

真实算法正例采用既有 ScientificRunner，替换容器传输但调用仓库准确科学实现。原生历史温室模拟模块不在此环境，使用明确的 NativeProtocolRunner 仅验证 artifact 图边和声明成果；不把该用例称为温室科学复算。calibrate 用例使用准确声明支持该操作的无状态日期准备步骤，验证通用回传行为，不证明已接入新的校准模型或开放任何执行资格。

待主代理整合并统一验证：store 的成功写入和新登记调用、历史终态准确重放、已登记模型回读、拒绝后的实际事务状态与正确重试、原 D06 gap 转绿、发布环境制品一致性。此子任务没有启动数据库、接触生产或改动已有 gap 测试。

## 发布前交叉复核

2026-12-02 已静态核对 `RuntimeStore.complete` 和 `save_model` 的实际接入位置：前者在准确终态重放、attempt 与租约检查之后、成功写入之前验证；后者保留已有模型早回，仅新登记验证封存 input SHA 和完整成果关系。新校验不进入历史 read，也不以读取当前组件资格代替封存合同。未发现新增阻断问题；原文件 raw SHA 与解析 JSON 的证明边界保持不变。

复核命令及每日旧摘要新回归详见 [发布前运行与历史追溯复核](pre-release-lineage-review-20261202.md)。本次纯 Worker/每日无库合并执行为 43 passed、3 skipped；真实数据库事务、历史终态和生产 Worker 仍按主代理独立证据验收，不能以此静态结论代替。

## 补充：旧成功成果首次登记边界

2026-12-02 发布交叉审查发现 complete 已有独立 API 反例，但首次 save_model 的共享校验还应有单独行为证据。新增 `tests/test_training_lineage_gaps.py::test_model_registration_rejects_legacy_success_with_wrong_pipeline`：正常公开保存与启动，正式内部 dispatch/claim，真实本地算法生成结果；仅历史 complete 夹具期间临时替换新纯 lineage 检查，模拟旧代码能保存的准确 succeeded 坏 pipeline。随后恢复当前检查，通过公开 save_model 要求拒绝并核对同 run 无模型。旧终态精确重放仍保留，其他 workspace 不可读取/登记；不修改产品、权限或数据库触发器。新增例待主代理集中 PG 执行，准备和静态检查不是通过报告。
