# 不同采集频率与训练配对验收

日期：2026-11-27（北京时间）。本次按用户要求验证现有行为，未修改真实方案、下达采集任务或变更生产构表规则。

## 核对对象与事实

- 研究方案 `01a21bc8-5d7b-7cb1-9cea-e20929333dc0`，只读回查草稿 revision 14，状态 published；准确发布版本 `01a21dad-66a4-71e0-8019-273b9887e3fd`。
- 研究问题是冠层覆盖度及**同日**天气与块茎干物质的关系。计算组件为 `multivariate_linear_training` revision 2。
- 人工采集项包含冠层覆盖度、块茎干物质，每 5 天 09:00；气象项包含日平均气温、日太阳辐射、日降水量，每 2 天 06:00。
- 人工选定生育阶段，气象全周期；即使频率相同，不同有效窗口起点仍可能造成业务日期错位。
- 只读快照与准确配置核对结果保留在本地 `.ops/frequency-audit-20261127/`，不作为公开测试夹具。

## 科学和架构依据

遵循 `wiki/development/crop-model-development-standard.md`、`wiki/concepts/observations-and-calibration.md` 和 `docs/research-relationship-review.md`：训练行必须具备准确对象、日期、样本和指标用途；不跨日、跨地块或跨种植季静默填补；未来可用资料不能充当起报时已知资料。同日关系估算与提前预测的输入可用时刻需分别审查。

当前关系链：计划频率及阶段窗口 → `collection_schedule.collection_dates` → `study_calendar.expand_calendar` → 单业务日自动取数/人工验收 → `sample_datasets.sample_model_table` → `datasets.assemble_tables` → `StudyCollectionLoop.readiness` → 组件训练资格。

1. 自动事件调用 `acquire_event` 时 start_date 与 end_date 都等于事件 business_date。每 2 天触发一次目前只取一个业务日，未实现连续两日覆盖。
2. 气象日值在次日计划时刻采集；06:00 与人工 09:00 并非配对键，业务日期才是。不能把取数执行日期当成数据所属日期。
3. 人工表以实测目标日期及真实样本为锚，人工输入必须在同日、同对象、同品种、对应采样单元具备记录。
4. 来源装配沿人工锚点连接同对象同日气象。额外气象日期不会增加目标标签或训练行。来源不足抛出 `SourceCoverageMissing`；当前不会自动取完整日期交集、丢弃不完整行或插值。
5. 截止日前已下达必需任务均完成后，构表仍可能因缺同日列返回 `waiting_data`，尚未进入训练；有未完成任务时先返回 `waiting_collection`。

## 验收设计

采用明确的合成数据，复用生产排期、样本配对、来源装配和就绪检查入口，验证：

- 人工 5 天、气象 2 天，共同起点：部分日期齐全仍拒绝完整构表。
- 人工 5 天、气象每日：只产生目标实测日期的完整训练行。
- 相同间隔、不同起点：不能凭“频率相同”判定可配对。
- 不同地块或种植季气象：不能匹配目标行。
- 准确补齐缺失业务日后可构表，不使用相邻日期替代。
- 自动事件只取冻结单个业务日。
- 任务完成但来源错频时，训练就绪返回等待数据，不产生可训练数据集。

首批实际运行 `pytest -q tests/test_collection_frequency_alignment.py`：9 passed。另发现每日独立气象快照全部送入封存时，未参与人工目标日期的快照会触发 `unused evidence`，需要在自动构表入口选择实际使用的快照；不能删除来源校验。此验收不代表真实第三方采集、真实企业数据训练或田间精度验收。

## 发现的缺口与可行处理

现有计划和实施预检尚未跨采集项校验目标日期所需输入的覆盖率。安全拒绝构表已具备，但问题提示太晚，可能出现所有任务完成仍持续等待数据。

对当前同日模型，推荐人工保留每 5 天，气象逐日覆盖有效人工日期；若将来保留每 2 天的网络取数触发频率，应另行定义连续业务日覆盖与缺口补采合同，不能仅改页面文字。还应在实施预览中计算完整样本预期覆盖及缺失日期，阻止无法支持所选模型的计划；该改造在本轮尚未实施。

若未来改为前 5 天累积降雨、均温等输入，必须新增或采用已有准确时间窗口聚合合同，并保留每个原始业务日证据，不能把单日指标直接解释为 5 日统计。

## 用户追加要求：实施预览显示预计完整数据

用户要求在下达前的采集日历中看到预计有多少数据可用于模型。本次继续实现此要求，以下取代上文“尚未实施”的预览部分状态：

- 使用实际 `expand_calendar` 的全部事件，按准确方案的观测端口与用途计算；统计不受分页、人工/自动显示筛选影响。
- 新增一个无 I/O 的计划覆盖模块；样本身份和允许的父级输入配对规则从现有 `sample_datasets` 提取并共用，不另写一套尺度转换规则。不生成数值或虚假验收回执。
- 统计当前日尺度构表合同下预计行数、完整行数、缺项行数和逐业务日缺失指标。同一点多个任务不等于多个训练样本；仅报告项排除；多目标、地块/种植季、品种、点及子样按原规则保留。
- UI 沿用日历，顶部显示完整行/总行及缺项数，提供任务执行日与数据业务日视图；点击业务日期查看该日缺失指标。计数称“预计可配对”，明确不等于已验收、不等于独立试验重复或训练精度达标；不根据虚拟数值判断秩、误差或过拟合。
- 预览仍无写入；不强迫采集频率相同。当前严格构表存在缺项行时明确提醒训练将等待补齐；不修改用户已经发布的频率。用户只要求预览提示，本轮不新增统一禁止下达规则。
- 修正自动采集构表的快照选择：先核验所有传入来源的授权，只有服务端人工任务构表入口按实际对象与业务日筛选参与来源；直接指定数据集/上传资料仍执行原严格规则。封存与运行使用同一选定来源身份，保留全部原始采集快照，不放宽摘要、重叠、来源和值一致性校验。
- 验收：5/2 错频、每日覆盖、同频错相位、错点/地块/季、仅报告项、多个目标/子样、分页一致、UI 计数/日历/安全文本、真实隔离数据库预览/下达回归及来源筛选后构表。没有真实资料时仍不宣称实际合格条数。

UI 依据 `ui-ux-pro-max` 的表单错误摘要指导：缺口提示靠近摘要与对应业务日，使用文字和可聚焦详情，不仅用颜色。现有绿色/琥珀色与响应式日历继续复用。

## 实施结果与验收（2026-11-28 北京时间）

已实现：

- `collection_coverage.py` 从实际全量事件计算预计行、完整行、缺项行及逐日缺失指标；`collection_task_preview.py` 两类实施预览接口均返回 `model_data_coverage`。分页结果的统计相同。
- `sample_datasets.py` 提取并共用身份和父级配对规则，实际构表保留原拒绝语义。预估不生成数值，不写记录。
- `datasets.py` 在已授权来源解析后，仅对服务端采集任务构表按已验收人工观测筛选相关快照；`studies.py` 传入此明确模式；`study_loop.py` 运行资格检查也沿用数据集实际采用的来源编号。无来源交集、跨地块、授权拒绝和摘要篡改仍失败；直接指定来源模式仍拒绝冗余证据。
- 实施页面顶部三项计数，日历可切换任务执行日/数据业务日，点击业务日显示缺失指标。只提示计划缺口，不修改用户方案频率或既有任务。
- API 文档 `docs/collection-integration/loop/application-portal.md` 已补充字段字典、4行候选/2行完整/2行缺项示例及快照保存规则；交付包和真实接口响应示例同步导出。

实际命令与结果：

1. `.venv/Scripts/python.exe -m pytest -q tests/test_collection_frequency_alignment.py`：**18 passed**。包含错频、同频错相位、日覆盖及精确补缺、地块/季/点身份、报告项、多目标、单日取数、任务完成仍等待数据、实际来源封存、无交集/越权/摘要篡改拒绝。
2. `.venv/Scripts/python.exe -m pytest -q tests/test_collection_frequency_alignment.py tests/test_sampling_scope_review.py -k 'not polygon_tasks'`：当时新增9例，合计 **34 passed，2 deselected**；两项依赖数据库的polygon端到端案例未在此纯测试命令中运行，后续隔离回归覆盖对应采样端到端链。
3. `.venv/Scripts/python.exe -X utf8 .ops/study-loop-20261127/run_variety_ui_tests.py -q -x -p no:faulthandler tests/test_collection_frequency_alignment.py tests/test_collection_implementation_preview.py tests/test_annual_collection_application.py tests/test_study_collection_loop.py tests/test_collection_sample_contracts.py .ops/study-loop-20261127/test_portal_browser.py`：**64 passed，175.13s，无跳过**，1条已有Starlette弃用警告。该批次包含新增测试前15项；后加3项安全反例由第1条命令验证。
4. 隔离环境为WSL Ubuntu Docker Engine、PostgreSQL 18.4、非超级用户应用角色；专用回归容器已删除，预览库保留。
5. `npm test`：**190 passed**。含覆盖计数、跨月业务日、任务筛选不改变统计、安全文本和日历交互。
6. 8个本轮自有Python文件的Ruff、技能文件头检查通过；`git diff --check`通过。
7. `scripts/export_collection_loop.py` 重新导出真实协议样例，`pytest -q tests/test_collection_loop_documentation.py`：**1 passed**，交付ZIP与文档逐字节一致。
8. 局域网预览已重启为本轮代码：`http://127.0.0.1:1121/designer/`；实施HTML及覆盖日历JS回读均为200且包含本轮资源标记，记录 `.ops/frequency-audit-20261127/preview-verification.json`。预览进程PID 49132，继续使用原预览数据库。
9. 手机端数字展示调整后，`node --test tests/test_research_portal.mjs`：**13 passed**；隔离真实HTTP/Chrome整页交互复验 **1 passed，18.77s**，桌面及375px手机覆盖日历截图已检查。临时测试容器均已清理。

范围限制：预计完整行不是独立重复数或田间质量承诺；仍需全部必需任务验收、来源成功、足够训练/留出资料及算法适用性检查。当前同日模型未加入前5日聚合、邻日填补或自动舍弃缺项行。没有修改该用户发布版本，没有下达真实任务，没有推送或生产部署。
