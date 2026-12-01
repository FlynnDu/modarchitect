# 人工采集项独立频率与关系审查

后续需求：人工项不再选择事件模式，新保存仅填写固定间隔，完成窗口不得大于间隔；以 [固定间隔与窗口校验](fixed-interval-completion-validation-20261201.md) 为准。本文的事件模式能力保留为历史盘点与兼容依据。

## 已明确需求

移除“人工统一采样间隔（天）”，不再让编辑人工项依赖先保存统一规则。共享月日观察周期继续保留，人工项分别设置固定间隔或事件日期，以及可空的全天完成窗口；间隔决定下一次任务开始日，持续天数决定同一次任务可完成的日段。确认研究前仍检查已采用的日期范围、准确来源、阶段、人员及未保存修改。本次仅本地开发验收，未要求线上部署。

## 已有能力与缺口

`PlannedCollectionItem.interval_days/frequency_mode` 已支持单项覆盖；`manual_interval` 读取单项后才继承 `CollectionTiming.manual_interval_days`。截图的阻塞来自前端 `editable = timing && detail`，不是农业采集或数据库必须先保存统一间隔。

`collection_timing` 不只代表统一间隔：`study_calendar.automatic_rules` 用其启用平台日调度，`schedule_windows` 用其保留共同起算日，`study_loop` 与 `daily_training` 用其启用补投/资料等待重查。直接删除整段合同会回退这些行为。因此新增 `CollectionTiming.version=2.0` 表示单项人工频率及既有平台策略，禁止携带全局人工间隔；1.0 原格式继续解释。不新增数据库列，不重写历史冻结 JSON。

采用：复用现有目录、表单、组件、采集项、日历、回执和构表。新归组计划采用 2.0，人工项分别明确初始间隔 3 天、全天和可空持续天数。已有 1.0 草稿保留原合同；界面显示该项原有效间隔，用户保存该项才改为显式单项规则。已有无 timing 的历史草稿仍保留历史调度策略，允许明确单项 interval/event，不产生虚构的统一间隔。保存共享观察周期只修改日期，不覆盖任何单项频率。打开/回读/取消均不迁移历史内容。

## 关系网与安全影响

| 关系 | 现有准确能力与采用决定 | 验证 |
| --- | --- | --- |
| 研究用途→组件端口 | 复用 soil-weather-lai/canopy-weather-tuber-dry-matter 等模板及原 observations 端口，不改 X/Y、计算方法或制品 | 原模板完整合同校验；不增加执行资格 |
| 指标→来源/单位/尺度→作物 | 叶面积指数、PPFD、冠层覆盖/块茎干物质保留准确人工来源；气象和土壤保留第三方合同。地块、指定点/区域与独立子样不合并 | 四作物现有采集/不同频率回归，不变更映射或单位 |
| 表单→采集项 | 一个采集项内沿用准确指标与表单，频率属于采集项，不拆成任意单指标任务 | 同项多指标原完整性规则继续有效 |
| 采集项→计划 | 每个人工项可单独 interval/event；持续天数沿用完成一次的语义，二者独立 | 两人工项 3/5 天，修改其中一项另一项不变；非法值拒绝 |
| 观察周期/阶段→任务 | 共用日期范围，2.0 下每项按自身间隔从共同起算日筛选；阶段切换不重置。旧无策略计划保持原相位 | 跨年/闰日/阶段边界、短窗无任务拒绝；预览与正式展开同函数 |
| 自动项→调度 | 2.0 保留平台日策略；静态一次、日值前一日，人工改频不影响自动项 | 自动规则与日历行为测试，不能把人工天数施加到天气/土壤 |
| 任务→录入 | 开始日和完成窗口由服务端冻结；人工表单/Excel按实际采样日期校验 | 空/3天、多日拒绝、同任务幂等与旧回执兼容回归 |
| 回执→数据集→训练 | 不同频率可能减少可配对行；仍按真实同对象、同日/显式已声明的有限历史配对，不填补缺值 | 原错频样本覆盖、缺目标/输入、错对象和未来泄漏拒绝测试 |
| 实施→自动训练 | 2.0 保留等待资料后的重查和补投开关 | 既有重查测试增加 2.0 场景，不通过伪造调度成功验收 |

科学标准采用知识库第 2、4、5 条：频率影响样本覆盖，不改变观测时间尺度或训练/评价时间划分。不同项“各自完成”不等于已形成完整训练样本。来源未审核、权限不足、日期无交集时仍拒绝执行。

## 改动位置与验证顺序

1. 合同/权威排期：collection_settings、plans、collection_schedule。2.0 不需要在编辑单项前已有观察周期，但真实排期必须具备观察周期；1.0 原校验与摘要保留。
2. UI：observation-windows 仅管理共享日期；collection-settings 直接显示单项频率、持续天数，编辑资格只依赖准确目录；create.html 更新说明。不依赖英文 item_code 猜来源。
3. 有效回归：先测试合同、独立频率/事件、旧摘要、自动策略和日期锚点；再在一次性 WSL 测试库跑保存/实施/预览/录入，保留 1121 预览库；前端覆盖首次未保存、已存回读、异步加载、取消、自动只读、互不覆盖与持续天数。
4. 实际服务回读与浏览器验证只操作单独验收页，保留用户当前未保存输入；浏览器受用户输入阻止时如实记录，不把 DOM 单测当截图验收。

## 2026-12-01 验证记录

- 项目虚拟环境执行 `.venv/Scripts/python.exe -X utf8 .ops/manual-window-20261201/run_checks.py -q tests/test_manual_completion_window_api.py tests/test_collection_frequency_alignment.py tests/test_collection_timing_policy.py tests/test_annual_collection_schedule.py tests/test_manual_completion_window.py`：135 passed。使用 WSL Ubuntu 独立临时 PostgreSQL 18.4 与非超级用户应用角色，结束删除专用测试容器；未使用预览库跑回归。
- 增补后执行同一隔离启动器，范围为 `tests/test_manual_completion_window_api.py tests/test_collection_timing_policy.py tests/test_collection_execution_qualification.py::test_static_soil_and_daily_weather_keep_distinct_tasks_and_coverage`：81 passed，39.18 秒。两批有重叠，不能相加为独立用例数。验收涵盖 v2 保存回读、全天实施、JSON/Excel 实测日期、窗口外拒绝、幂等，以及同日资料等待重查和恢复补投。
- 自动来源使用正式资格目录做独立验证：v1/v2 都在 123 天、2 个地块产生 2 个静态土壤任务和 246 个气象任务；日值规则为每日 02:00，静态来源仅一次。人工 API 场景没有自动来源，不能用空列表代替自动规则验收。补充测试首次运行暴露了这一测试夹具使用错误，以及草稿用例遗漏作物；修正夹具和验收入口后通过，未放宽产品校验。
- `npm test`：233 passed，0 failed；覆盖真实 create.html 与 mountWizard 的新建、回读、异步目录、单项编辑、日期保存不覆盖、事件模式、持续天数和自动只读。JSDOM 结果不替代实际桌面/窄屏验证。
- `.venv/Scripts/python.exe -m ruff check` 本轮 3 个产品 Python 文件与 3 个测试文件：通过；同一范围运行 `python-project-standards/scripts/check_python_headers.py`：checked=6、failed=0、scan_errors=0。明确改动文件 `git diff --check` 通过。
- 19:10（北京时间）本地完整 WSL 服务 `/openapi.json` 已包含 1.0/2.0 合同；四个前端文件从 1121 返回的字节与源码一致。原个人工作区仍有 8 个方案，已存方案回读 200。证据位于本机 `.ops/full-project-wsl-20261201/per-item-*.log` 及 `per-item-http-verification.json`。
- 旧无 timing 的自动项单独显示“沿用历史安排”，不把旧频率误标为新版每日 02:00；保存日期或人工项均不迁移它。
- 本地未启动真实 DolphinScheduler、Worker 自动取数及训练；相关验证为隔离合同/领域/数据库测试，不能宣称生产调度联验完成。未推送或部署生物所。
