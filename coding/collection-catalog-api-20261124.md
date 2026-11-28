# 采集项目录与指标归组 API

2026-11-25 里程碑复核已补齐苜蓿点位株高、番茄单株总叶面积和茎鲜重的实际字段，人工表单配置为 `2026-11-25.draft.6`。安装目录时，在原六个 SQL 后应用 [字段补齐脚本](milestone-collection-form-fixes-20261125.sql)。10 张表单的尺度选项同步覆盖已登记字段。`collection-indicators.selectable_keys` 与输入目录采用资格取交集，内部波段不授予新研究采用资格，`keys` 保留历史关系。全量关系及审核边界见[里程碑验收](milestone-acceptance-20261125.md)。

## 指标添加、计算绑定与采样确认

从指标库添加时确认作物适用范围、实测目标资格和必需的取数属性。计算入口唯一时沿用自动绑定。入口缺失或有歧义时，先保存指标和准确采集要求，以 `pending_input_bindings` 记录尚待确认的指标代码。候选指标保留原始来源、单位、尺度和拟用角色。历史草稿没有此字段时沿用原行为。

在「输入与建模关系」可重试匹配，或从同时满足来源与计算组件合同的入口确认一个。允许的指标也可明确改为报告汇总。第 03 步通过共同的方案编译规则定位待绑定指标。同一规则用于正式保存、发布和启动，草稿保存允许待绑定状态。第 04 步仍以全部已登记的人工和第三方采集要求调用原归组接口，包括报告汇总指标。指标变化后重新校验采样计划。

验收覆盖三路联合模板中无匹配的卫星指标先入草稿、同来源多入口可人工确认、选定入口后只让对应组件消费、草稿保存回读及第 03 步拦截、报告指标不入计算而仍按准确表单归组。按知识库的科学尺度与来源证据规则核验，无需改变指标的科学定义。

局域网预览联验将 NDRE 加入三路联合方案，保留中位数取数属性。第 03 步定位待绑定指标，改为报告汇总后进入第 04 步并生成卫星采集项。隔离库验证草稿续编、未完成草稿拒绝发布及报告归组。`pytest -q -m 'not provider_live'` 通过 282 项，补充唯一目标待绑定场景后复跑 `tests/test_api_design_loop.py` 和 `tests/test_collection_catalog_api.py`，通过 26 项。`npm test` 通过 164 项。Ruff 与 3 个 Python 文件头检查通过。

这两个只读接口用于业务端浏览采集分类和生成外层第 4 步的采样计划预览。当前的[采集目录 SQL](crop-collection-item-catalog-20261124.sql)是作物适用、表单及字段关系的读入来源。[系统输入目录](../modarchitect/system_inputs.py)仍负责指标版本、准确来源、单位和取数属性。种子关系目前可供预览审查，正式应用流程独立核验企业身份、授权、数据和调度。

## 对外合同

共同前缀为 `/api/v1/model-center/collection-items`。接口与系统输入目录同样公开全局元数据，响应仅包含业务编码、名称、版本、状态和指标关系。

| 接口 | 请求 | 结果 |
| --- | --- | --- |
| `GET /api/v1/model-center/collection-items` | 可选 `crop_code=maize` | 顶层 `items` 直接列出「苍术植株与根茎」等采集项。每项含 `indicator_count`、`indicators` 和 `form_validation_rules`。按作物查询时保留通用第三方项。退出新采用的版本从目录投影中移除。 |
| `POST /api/v1/model-center/collection-items/resolve` | `crop_code` 和最多 100 条 `indicators`。每条传 `/research-inputs` 的准确 `key` 与所选 `selectors`，也可传既有 `source_binding`。 | 按分类和采集项返回命中的指标、字段、科学单位、观测尺度和来源属性。重复的指标和属性组合只返回一次，不同土层各自保留。未命中项通过 `unresolved` 返回原因。 |

### 人工与自动标识

采集项已有的 `collection_kind` 表示表单类别，取值为 `manual`（作物人工表单）、`weather`、`soil` 和 `satellite`。新增的布尔字段 `is_automatic` 表示采样计划是否显示为自动。例如气象采集项返回 `"collection_kind": "weather"` 和 `"is_automatic": true`。

两个接口均返回 `source_categories[]`，每条包含指标库的 `code`、`name` 和 `is_automatic`。

| 分类编码 | 指标库分类 | `is_automatic` | 界面标识 |
| --- | --- | --- | --- |
| `manual` | 人工采集 | `false` | 人工 |
| `third_party` | 第三方数据 | `true` | 自动 |
| `platform_analysis` | 平台分析成果 | `false` | 人工 |
| `iot_platform` | 物联网监测 | `false` | 人工 |

目录项 `items[]`、归组 `categories[]` 及其 `items[]` 均返回 `is_automatic`。气象、土壤和卫星采集项归属第三方数据，值均为 `true`。归组未命中时，`unresolved[]` 对已识别的指标仍返回此字段，未知指标省略此字段。平台分析成果和物联网监测当前只有来源分类，采集目录还没有它们的表单映射。实际接入状态继续由 `source_channel_available` 表示。

归组键由确定的作物、目录键、准确来源类型、代码、版本、摘要及尺度组成。优先采用唯一已审核发布的关系。存在多个同优先级关系时返回冲突。界面可展示待审或待补字段的候选关系，`planning_status` 区分待审、缺字段和可采用。来源通道状态从系统输入目录单列。缺少土层或统计方法、作物不适用、未知指标和来源变更有各自的诊断。采集项聚合仅决定页面怎样显示，点位与地块观测仍带各自尺度。

归组响应使用 `categories[].items[].indicators[]`。其中 `planning_status` 的值为 `pending_review`、`field_missing` 或 `selectable`，`source_channel_available` 表示当前系统目录的接入能力。`unresolved[]` 保留准确指标键、属性和原因，例如 `missing_source_selectors`、`no_mapping_for_crop`、`ambiguous_mapping`。通用采集项省略作物字段，待补关系通过 `proposed_field_code` 给出候选字段。

输入目录 `1.3.0` 的 Sentinel-2 参考窗口指数须传入 `selectors.spatial_aggregation`。例如 `variable_source:sentinel2_ndre_neighborhood@1.0.0` 使用 `{"spatial_aggregation":"median"}`。选中的统计随外部快照来源绑定保留。新增人工环境指标通过相同接口按作物及观测尺度归组。 [环境采集表单与模板](environment-indicator-expansion-20261125.md)

`1.4.0` 增补收获器官指标。`GET /api/v1/model-center/crop-types` 的 `harvest_profile.types` 定义收获器官与位置，作物的 `harvest_type_codes` 引用一项或多项。筛选研究指标仍以 `GET /api/v1/model-center/crop-types/{crop_code}/collection-indicators` 的准确映射为准。甜菜样方储藏根鲜重与马铃薯样方茎块茎鲜重各有独立代码和适用范围。 [作物收获器官与表单审查](crop-harvest-indicator-audit-20261125.md)

### 指标库自动接入模板

作物适用指标仍按采集项目录筛选，表单与字段按作物、准确指标和来源关系解析。设计器采用一个指标时，单观测输入沿用既有入口。多观测输入的模板根据已绑定的人工／第三方准确来源识别唯一输入，再沿组件 `table_outputs` 的 `inherit` 与 `merge` 核对新列能否到达声明采用该角色的模型端口。成功后同步写入实际因素或实测目标。计算链只接收固定波段或存在多个候选连接时，显示具体原因，避免将新指标静默写入错误位置。独立报告汇总继续沿原路径处理。 [观测与科学支撑](../wiki/development/crop-model-development-standard.md#2-保留科学支撑和准确来源) · [组件表列合同](../modarchitect/contracts/research/table_lineage.py)

验收覆盖现有土壤、气象和卫星联合模板。历史气象送入气象与实测组，SoilGrids 送入土壤组，人工实测送入实测组。新 NDRE 采用在同一表支持卫星指数的新模板。检查新增值参与模型的实际变量配置、原有源快照与卫星波段绑定保持准确，以及同来源多分支时无需用户对猜测负责。

局域网预览实际采用日均空气相对湿度和 SoilGrids 土壤 pH，确认分别进入气象与实测组、土壤参考组，并同步到回归因素。服务端 `/designer/validate` 检查通过，NDRE 显示来源不匹配说明。`npm test` 通过 164 项，覆盖人工目标、多分支歧义、独立报告和卫星选参。

### 归组后的采样点标识

POST 在每个 `categories[].items[]` 返回布尔值 `requires_sampling_points`。该组本次命中 `point`、`plant` 或 `quadrat` 时为 `true`。表单本身包含但本次未选的指标不计入。逐指标的 `unit_kind` 继续决定测量对象。指标库和采集项字段标准同时返回 `requires_sampling_points`。单株和样方的规划资格与任务执行资格分别判断。

同一玉米采集项选择 `height_cm` 和 `canopy_cover` 时为 `true`，只选择 `lai` 和 `agb_kg_ha` 时为 `false`。气象等地块来源所需的参考坐标、边界和像元仍按来源合同核验。

### 指标单位、测量标准与校验

GET 只把表单定义中的观测值和计算结果列为指标。采样面积、采收日期、样本编号或干燥批次仍供填表和核验，计数排除这些证据和配置。每个指标返回字段编码、中文名称、单位、观测尺度、读写标记、数值录入约束和可核对的标准。

| 规则 | 权威位置 | 返回方式 |
| --- | --- | --- |
| 科学含义、规范单位、现有测量方法及有效范围 | 已有系统输入指标和来源合同。按指标版本与准确来源解析。 | `standards` 逐条给出目录键、规程编码与版本、方法说明、证据要求以及 `valid_range`。范围空值表示权威定义尚未指定该边界。 |
| 业务录入的单字段检查 | `collection_item_fields.validation_schema`。从已版本化的业务表单投影类型、最小值、最大值和开区间。 | `validation_schema`。例如根茎干重的录入值是大于等于 0 的数值。科学阈值待审核的候选字段用 `standard_status=pending_definition`，保持标准列表为空。 |
| 联动必填及字段之间的检查 | `collection_item_versions.validation_rules`，与表单版本一起保存。 | `form_validation_rules`。例如甜菜样本烘干重需要同一样本的编号与鲜重，且烘干重不能超过鲜重。 |
| 存储层不变量 | 原业务表的数据库类型、约束、外键和现有值范围域。 | 仍由数据库执行。GET 提供渲染和预校验所需元数据，实际写入端需再次执行表单规则和来源校验。 |

苍术项应列出根茎鲜重、根茎干重和冠层覆盖度，共 3 个指标。前两项用 kg，最小录入值为 0，测量标准待定。覆盖度是 0 至 1 的比例，现有标准录入规程随指标返回，作物适用关系仍待审核。干燥批次和物种学名属于表单上下文或证据。

```json
{
  "crop_code": "maize",
  "indicators": [
    {"key": "sampling_indicator:height_cm@1.0.0"},
    {"key": "sampling_indicator:canopy_cover@1.0.0"},
    {"key": "variable_source:temperature_mean_daily@1.0.0"},
    {"key": "variable_source:precipitation_daily@1.0.0"}
  ]
}
```

## 入口与存储

既有 `modarchitect.routes` 声明两个端点，`modarchitect.collection_catalog` 执行归组，`modarchitect.persistence.collection_catalog_store` 只读查询已登记的表和视图。一次请求在一条有参数绑定的 SQL 中读采集项和相关关系。HTTP 层将依赖缺失映射为 503。接口装配复用现有研究数据库连接，应用角色在试点只读取目录总表和视图。

先在隔离 PostgreSQL 18.4 运行[业务建表 SQL](crop-collection-business-forms-20261124.sql)和[目录 SQL](crop-collection-item-catalog-20261124.sql)，数据库管理员给应用角色授予 `business_collection_draft` 模式的 `USAGE` 及目录总表和视图的 `SELECT`。接入真实目标环境时由目标数据库的迁移流程创建目录，用户无需在请求传入表名或数据库信息。API 仅返回目录 ID 和关系，业务数据仍按各自的受权入口访问。

## 采集任务与写入校验设计

现有研究应用能按确定版本绑定并核验实际地块及点位。[业务接入文档](../docs/business-api-integration.md#应用到业务地块和采集点)记录了实例应用、来源采集和数据集封存的接口。以下是业务采集表单写入的设计，需接入企业业务系统的任务及写入端。

| 环节 | 规则 |
| --- | --- |
| 表单目录 | 定义作物、支持的指标、单位、测量规程、值域、证据及联动约束。同一张表允许不同研究只填各自需要的指标。 |
| 方案应用与任务下达 | 依据确认的方案版本及研究实例冻结指标清单、准确来源、表单版本、观测尺度、授权地块及种植季、品种、适用的点位或对象、执行时窗与频率。默认本次安排实测的指标为完成任务的必交项，按测量规程纳入所需证据字段。修改方案后，通过新版本下达后续任务。 |
| 提交观测 | 业务写入服务按 `task_id` 从服务端读取冻结的任务规则，检查企业及执行人权限、任务状态、对象归属、业务日期、允许字段、单位、有效范围和测量证据。未安排的测量值、越权点位和超窗观测均拒绝。草稿可暂存部分数据，只有通过校验的观测计入任务完成。 |
| 完成任务 | 按任务的观测对象和采集窗口核算必交指标及最低有效记录数。缺项时返回哪个对象、日期或窗口缺哪个指标，保留任务的待补状态。相同任务和提交编号的重试不得重复入库，实际独立的重复测量可各自保留。 |
| 数据库 | 保留任务、地块及版本等引用约束，以及数值范围、条件联动、样本尺度和修订唯一性。作物表中的测量字段可空，由具体任务决定哪些必须提交。 |

| 玉米方案 | 任务应核验的观测 | 错误示例 |
| --- | --- | --- |
| A，`height_cm` 和 `canopy_cover` | 株高写点位记录，覆盖度写地块种植季记录。同一表单可以分录入区，入库各保留观测尺度。 | 给覆盖度强行加株高的点位，或把点位株高记成整块地的数据。 |
| B，`lai` 和 `agb_kg_ha` | 两项按地块种植季记录。任务完成时核验两项，株高和覆盖度留空。 | 任务缺少 `agb_kg_ha` 仍标为完成，或提交未经安排的 `height_cm`。 |

业务表单和 SQL 草案按观测尺度约束 `point_ref`。地块种植季的人工记录必须留空，点位、单株或样方记录必须提供真实定位点。第三方地块快照可在无点位的情况下归档，数据库用 `UNIQUE NULLS NOT DISTINCT` 阻止同一归档上下文重复入库。业务端仍须校验地块、品种、种植季和已填采集点的关联授权。下述首批接入保存研究库的校验结果，企业原始观测表的正式迁移仍待联验。

### 人工采集任务首批接入

入口沿用业务身份与已发布研究实例，位于 `/api/v1/research/studies/{study_id}`。发布和应用旧方案维持原行为，企业业务端在确认安排后显式冻结计划及下单。研究库持有不可变计划、任务和研究验收回执，企业系统持有作物表单原始记录、品种主档和人员分派。回执保留实际提交的值和业务记录引用，供研究追溯。业务端如何将自身表单提交与该回执关联，仍需按业务接口联验。

| 入口 | 处理 |
| --- | --- |
| `POST /collection-plan`、`GET /collection-plan` | 从应用实例的已发布版本、已授权对象和已审核目录关系冻结人工观测计划，一次生成，后续回读原计划。按表单版本、观测尺度和采样窗口/间隔拆规则。沿用从种植季起日加偏移开始计日的规则，在实例观察范围内选取到期日。 |
| `POST /collection-tasks` | 业务端按 `rule_code`、地块、业务日期、品种及适用点位下单。复核实例授权、既定观测窗口和间隔。以规则、对象及业务日去重，品种冲突返回 409。 |
| `GET /collection-tasks/{task_id}` | 返回任务冻结规则和验收完成情况。 |
| `POST /collection-tasks/{task_id}/submission` | 提交一批带原始业务记录和证据引用的实际值。核对原始记录申报的地块、作物、种植季、点位和品种与任务一致，验证业务日期、允许字段、准确单位、科学与表单值域及任务所需指标。通过原 `Idempotency-Key` 安全重试，完整有效批次才写入不可变回执并完成任务。 |

首批支持点位和地块种植季的直接人工数值字段，取同一表单规则按观测尺度分别下单。目录待审、待补字段或尚无可校验合同的字段拒绝执行。采样点来自已授权实例，地块尺度任务的点位为空。现有授权合同没有品种，业务系统在下单前负责核验品种，任务随后固定该值。第三方继续通过 `input-acquisitions`，模型运行继续走独立封存。任务验收与全研究最低有效样本数是不同检查。

新增 `research_collection_plans`、`research_collection_tasks`、`research_collection_submissions` 三张研究库表，通过复合外键和既有行级安全限制归属。业务表单 DDL 保持原边界，实际采集主数据由企业业务端落库。路由在 `study_routes.py` 核验协议，`collection_tasks.py` 从授权实例、目录和方案编译及校验，`persistence/collection_task_store.py` 负责原子持久化。将验收覆盖玉米两套方案、混合尺度的分派、目录未发布、非授权点位、错日/单位/范围、缺项、并发重试和跨租户隔离。

## 验收

目录应返回人工 29 项和第三方 3 项，苍术计数为 3，根茎干重有 kg 和录入下限且标准待定，冠层覆盖度有正式目录的规程及有效范围。甜菜的鲜干重跨字段校验可回读。玉米四个指标归为两个采集项，人工点位与地块两种尺度均保留。苜蓿点位株高返回待补字段，大麦尝试采用马铃薯块茎干物质返回不适用。两个土壤深度不合并，缺属性能定位到指标。两个活跃的同优先级版本返回冲突。依赖未初始化时新接口返回 503，既有指标库可读。

两个接口的四类来源标识一致。目录中第三方气象、土壤和卫星均显示为自动。归组中分类与下属采集项的标识一致，平台及物联网指标缺表单关系时返回人工标识与原诊断。

玉米两组指标归入同一个 `manual_obs_maize`，分别返回 `requires_sampling_points=true` 和 `false`。有点位指标的组保留其他指标的地块尺度，气象采集项返回 `false`。

2026-11-24 在隔离 PostgreSQL 18.4 中初始化研究库和采集目录，以低权限角色运行实际接口。采集项及校验元数据调整后，`pytest` 对新端点、系统输入目录和研究设计 API 共通过 31 项测试。Ruff 和本轮 4 个变更 Python 文件的文件头均检查通过。249 的正式迁移、目录授权和页面接入待联验。

2026-11-24 增加人工与自动标识后，运行 `python -m pytest -q tests/test_collection_catalog_api.py tests/test_system_inputs.py`，27 项通过。Ruff 和本次 2 个 Python 文件的文件头检查通过。本地 Uvicorn 回读两个接口、OpenAPI 和 Swagger 页面，验证目录 32 项中 3 项为自动，两份来源分类标识一致，平台及物联网的待映射指标标为人工。

同日将显示字段明确为布尔值 `is_automatic` 后，再次运行上述 27 项测试、Ruff 和文件头检查，全部通过。本地预览确认玉米目录和指标归组返回 JSON 布尔值，OpenAPI 声明字段类型为 `boolean`。

加入 `requires_sampling_points` 后，运行上述两份行为测试，共 28 项通过。Ruff 和本次两个 Python 文件的文件头检查通过。在隔离库的本地 HTTP 服务中以两个玉米方案分别回读同一采集项，确认混合尺度返回 `true`、仅地块尺度返回 `false`，同批气象项返回 `false`。OpenAPI 中该字段为布尔值。实际提交观测的质量校验和业务表迁移需在企业业务接口及隔离库中联验。

人工采集首批接入在新建 PostgreSQL 18.4 隔离库执行迁移至 `0017`，核对三张表、复合外键和强制行级安全。使用低权限角色运行 `python -m pytest -q --basetemp <独立临时目录> tests/test_collection_tasks_api.py tests/test_collection_catalog_api.py tests/test_publish_sampling_scope.py tests/test_system_inputs.py tests/test_input_acquisition.py tests/test_api_design_loop.py`，69 项通过。Ruff 和本次 7 个 Python 文件的文件头检查通过。另在同一隔离容器的副本中将玉米四条关系登记为测试已审核，直接使用真实目录 SQL 跑通 LAI 和生物量任务至验收回执。业务身份及地块授权沿用 HTTP 协议替身。249 和企业业务表单接口未联验。
