# 模型应用 T1 · 2026-12-20

## 现状、范围与取舍

按作物建模开发标准第 1–5 节、研究关系与数据安全审查及 GLOSSARY 的对象、冻结和配对约定，验收已训练模型的只读条件预测和事后配对误差。业务日表示给定特征的目标日，提前量为 0 天，未来手填仅为假设，资产取数以本次可用时间为限。外部手填是用户声明的实测，无法由平台证明田间来源或地块独立性。合成样例只验证计算和协议。

沿 study_routes → ResearchStudies.predict、study_loop_routes → start_validation → prepare_prediction → 原存储短事务 → Worker execute → validate_result_lineage → 运行回读。保留现有预测、无 body / {} 的 independent_test 分区、探索模型限制、旧幂等摘要和训练门禁。复用现有准确模型、制品与推理合同，不改模板、组件、采集任务、算法或数据库结构。已有 2.0 构表见 outbox-cleaning-2.0-20261218.md，训练构表依赖标签且逐格只有方式，应用须按推理端口投影并记录实际取值日期，不伪造目标或用上传值补证据。

## 研究关系审查

以 potato-satellite-weather-tuber-yield（摘要 480ec29b00c2bb2657bbd83dfed388365024fec8c67ba7e2e5778164d8cb499f，random_forest_training@2）为核对样例。实际按保存制品 plan 的准确版本与 external_input_codes 取 X、evaluation.target_codes 取 Y，训练状态保持不变。

| 马铃薯变量 | 用途、来源和单位 | 对象、采集与验收 |
| --- | --- | --- |
| sentinel2_ndvi_neighborhood | X，卫星估计，dimensionless | 地块，[-1,1] |
| sentinel2_ndre_neighborhood | X，卫星估计，dimensionless | 地块，[-1,1] |
| sentinel2_ndmi_neighborhood | X，卫星估计，dimensionless | 地块，[-1,1] |
| temperature_mean_daily | X，气象估计，celsius | 地块日值，有限数 |
| solar_radiation_daily | X，气象估计，kj_m2 | 地块日值，有限数 |
| tuber_dm_kg_ha | Y，人工实测，kg_ha | 样方干物质，非负 |
| tuber_fresh_mass_kg | Y，人工实测，kg | 样方鲜重，非负 |

各列沿冻结 collection_requirements / catalog_binding 对应的来源和字段、采集项、计划与已验收任务进入资产池，沿用目录别名和 cleaning_spec 的尺度、聚合、修订与时间对齐。整地块与指定采样单元分别识别，保留季次、品种、点位和子样，拒绝歧义。仅模型明确的聚合尺度可合并。手填独立走 ObservationTable，按准确单位、作物、行身份、有限值和变量范围验收，不领取任务或登记官方快照。普通应用只含 X，验证额外封存 Y 且不交给推理端口。多目标分别配对，RMSE/MAE/bias 保留原单位，R² 对单行或常数实测为 null。

## 变更及验收安排

- runtime/contracts 与两个既有路由约束互斥输入。studies 和 independent_validation 分别编排研究授权与冻结模型，复用 predict 队列、原子封存及重试，不写资产池。新快照均标 prediction_input，拒绝重入训练。
- cleaning 在可信企业事务按同作物、地块、日期只读查询，应用侧复用 CleaningEngine 和标准构表。自动验证先核对训练快照成员与地块，不能解析或有交集即 409。业务层 T2 另核团队与地块可见性。
- runtime/preparation 仅推理接受显式新来源，严禁沿用假设数据为官方观测。evaluation_ops、executor 和 result_lineage 共用评分与回执复核。external_validation 与原独立分区分键存放，原训练、冻结报告和对照入口保持原样。
- 先验收手工情景，再验收外部配对、自动取数和互斥。通过已有 HTTP、运行回读、模型真推理与隔离 PG 检查 AC-1 至 AC-6 的 T1 范围，覆盖错单位、缺列、重复、越界、异作物、跨企业、重试和训练回流。1193/1208 实例、BFF、UI、真实调度另需三端联验。

## T2 / T3 对接合同

以下路径均以 `/api/v1/research/studies/{study_id}` 开头。沿用企业授权头 `X-Modarchitect-Api-Key`、查询参数 `provider_name` 和 `company_id`。T2 在转发前核实企业、团队和地块权限，将业务 plot_ids 转成 Research 的正整数 site_id。模型、研究、运行和快照均使用 Research UUID。下例为测试中的玉米点位模型，须按目标模型替换 UUID、作物、列和样本。单位用科学单位代码，列名按准确目录原文。

### POST /predictions

必传 `Idempotency-Key`（1–128 字符）。同键同体重放原运行。保持未指定新模式的旧请求和摘要。手工新请求可仅指定 scenario 或 manual_scenario，建议两个均传。仅允许准确模型所需的全部 X，不传来源快照、数据集或实测 Y。

```json
{
  "model_id": "09ce3b2d-c14c-4b61-90e5-d1958c33160e",
  "prediction_mode": "manual_scenario",
  "data_kind": "scenario",
  "observations": {
    "columns": [{"code":"soil_nitrate_n_0_20cm","name":"0–20 cm 土样硝态氮","unit":"mg_kg","value_kind":"observed"}],
    "rows": [{
      "object":{"field_ref":"方案A","crop_code":"maize","season_ref":"s1"},
      "sample":{"kind":"point","point_ref":"P1","sample_ref":"P1","variety_no":"sim-maize"},
      "business_date":"2035-06-01","values":{"soil_nitrate_n_0_20cm":8}
    }]
  }
}
```

`sample_label` 由 T2 映射到行身份。地块级模型省略 sample，用不同 object.field_ref 区分同日情景。地块内模型须保留准确 kind、父点位 point_ref、样本 sample_ref 和品种 variety_no。点位自身两个引用相等，样株和样方保留实际子样。对象、日期和完整样本身份不可重复。限制 1–5000 行、最多 256 列。列的 value_kind 表示指标性质，情景的真实来源由 data_kind 与 input_sources.source_kind=user_scenario 标明。值必须为有限 JSON 数字，且每项通过 Variable.validate_value。

自动预测不传 observations、dataset_snapshot_id、source_snapshot_ids。显式标识 asset_pool_observed 可省略，由服务端补齐。日期为闭区间，单日传相同日期。地块为 1–100 个唯一正整数。

```json
{"model_id":"09ce3b2d-c14c-4b61-90e5-d1958c33160e","prediction_mode":"asset_pool_auto","data_kind":"asset_pool_observed","target_site_ids":[102],"start_date":"2025-04-06","end_date":"2025-04-06"}
```

### POST /scope-training/{训练运行 UUID}/independent-validation

无 body、`{}` 和 `{"mode":"frozen"}` 走原路径。事后请求使用 mode，返回 validation_mode。建议每次新批次给独立 Idempotency-Key，同键同内容重试，省略时按请求内容去重，重新取数请换键。手填表需完整 X + 全部 Y，Y 必须为 observed。外部表仅声明实测，平台不能证明手填来源独立。

```json
{
  "mode":"manual_external_table",
  "observations":{
    "columns":[
      {"code":"soil_nitrate_n_0_20cm","name":"0–20 cm 土样硝态氮","unit":"mg_kg","value_kind":"observed"},
      {"code":"lai","name":"叶面积指数","unit":"m2_m2","value_kind":"observed"}
    ],
    "rows":[
      {"object":{"field_ref":"外部田","crop_code":"maize","season_ref":"s1"},"sample":{"kind":"point","point_ref":"P1","sample_ref":"P1","variety_no":"sim-maize"},"business_date":"2025-04-06","values":{"soil_nitrate_n_0_20cm":1,"lai":1}},
      {"object":{"field_ref":"外部田","crop_code":"maize","season_ref":"s1"},"sample":{"kind":"point","point_ref":"P2","sample_ref":"P2","variety_no":"sim-maize"},"business_date":"2025-04-06","values":{"soil_nitrate_n_0_20cm":2,"lai":1.2}},
      {"object":{"field_ref":"外部田","crop_code":"maize","season_ref":"s1"},"sample":{"kind":"point","point_ref":"P3","sample_ref":"P3","variety_no":"sim-maize"},"business_date":"2025-04-06","values":{"soil_nitrate_n_0_20cm":3,"lai":1.6}}
    ]
  }
}
```

自动验证使用 site_ids，起止可同时省略以读取可用历史。与训练成员交集非空时整批拒绝，无法核实训练地块身份也拒绝。训练范围以原快照 training_scope.members 或单实例 business_context、冻结物理地块身份为准。单独的 independent_test 分区不视为训练成员。

```json
{"mode":"asset_pool_plot","site_ids":[103,104],"start_date":"2025-04-01","end_date":"2025-04-30"}
```

### 结果、状态与错误

- 两个 POST 均返回 HTTP 202。预测沿用 RunView，外部验证首次通常返回 `run_id,training_run_id,dataset_snapshot_id,validation_mode,source_label,status:"pending",metrics:null`。轮询 `GET /runs/{返回的 run_id}`，运行成功为 succeeded。使用 `GET /datasets/{dataset_snapshot_id}` 回读封存输入。以同键同体重发外部验证也可直接回读 completed 或 failed 评分。
- 预测读取 `result_json.data_kind`、`prediction_mode`、`source_label`、`outputs[输出代码].rows[].values`。标签分别为「情景推演（用户输入）」和「资产池实证」。自动取数还返回 `result_json.asset_lineage`，包含 spec_sha256、site_ids、start_date、end_date、as_of。按完整行身份关联 `rows[].cells[变量代码].{method,observed_on,observation_ids}`，用 ID 查 `records[ID]` 的观测日期、时间、可用时间、渠道、原件、修订和摘要。
- 事后评分读取 `result_json.external_validation` 的 status、validation_mode、source_label、training_run_id、training_dataset_snapshot_id、model_id、model_sha256、external_rows、metric_details、metrics、predictions、residuals。仅 completed 表示目标覆盖完整。手工标签为「外部手填实测验证（不覆盖原训练与冻结对照证据）」，自动为「资产池未训练地块验证」。从 metric_details[] 按 target 展示 unit、rows、coverage、rmse、mae、r2、bias。单目标 metrics 为四指标对象，多目标 metrics 为 null，禁止跨单位平均。残差为 P−O，R² 为 1−SSE/SST，实测常量或单行时 R² 为 null。
- HTTP 409 表示训练地块交叠、无法证明地块独立或幂等冲突。HTTP 422 包括互斥字段、错列、错单位、错作物、越界、无有效资产或缺实测目标。不能把取数失败降级成手工实证。研究服务仅核验企业 RLS 与作物，T2 必须单独核验团队可见范围。


## 验收记录

2026-12-20 在本仓 .venv 和本次专用的本地 PostgreSQL 18.3 隔离集群执行。仅绑定回环地址，使用独立的测试库、迁移角色和低权限应用角色。完整目录库先加载仓库七份采集目录 SQL，再迁移至 0069 并应用示例授权。API 采用 TestClient，企业身份、上游品种和目录资格采用隔离测试夹具。模型通过现有 ScientificRunner 计算并经 Worker 接口回传。未接预览库、生产库、企业真实授权或线上 DolphinScheduler。

| 范围 | T1 实测与结论 |
| --- | --- |
| AC-1 | 使用真实马铃薯卫星气象模板，工程验收替换为 multivariate_linear_training@2 和已知合成线性关系。2035-06-01 两个新样本 NDVI 0 / 0.25 得到干物质 100 / 102.5 kg_ha 和鲜重 2 / 2.25 kg。只调用 predict。玉米无日历实例 HTTP 幂等、台账回读、PG 资产行数不变、训练拒绝、分区计数为零均通过。另测历史跨日人工输入仅对声明的手填场景免历史配对证据。 |
| AC-2 | 原训练地块和新地块均可预测，无 Y 时 4 月 5 日硝态氮 8 回溯到 4 月 6 日，预测 LAI 1.8。卫星 4 月 1 日与气象 4 月 2 日分别追溯，错误渠道同名 NDVI 不参与，预测干物质 105。跨企业、异作物、晚到和旧季数据不能补齐。 |
| AC-3 | NDVI 为 5、−1.01、空值、布尔、数字字符串、NaN、Inf 均拒绝。错单位、缺列、错作物、同对象日重复、手工冒充资产来源均拒绝。 |
| AC-4 | 原冻结组未配置时手工 3 对实测评分。P=[1.1,1.2,1.3]，O=[1,1.2,1.6]，RMSE=√(0.1/3)，MAE=0.4/3，R²=13/28，bias=−0.2/3。单行及常量实测 R² 为 null，双目标分单位展示。推理输入摘要只包含 X，篡改指标回执拒绝，原冻结状态不变。 |
| AC-5 | 训练地块单选或混选均 409，未知成员拒绝。新地块无实测时 422，有实测时按一对完整观测评分，bias=0.5。原冻结成员、训练分区和模型均未改写。 |
| AC-6 | 新增 17 项通过。核心组 302 项通过，扩展组 87 项通过，补充组 6 项通过。各组有重叠，不累计。四个文档 JSON 均经实际请求合同解析。15 个 Python 文件 Ruff、文件头检查和本次路径 git diff --check 通过。另选跨系统模板 25 项因未提供 MODARCHITECT_MLGROWTH_ACCEPTANCE_EVIDENCE 真实采集回放文件跳过，不计为通过。 |

隔离环境下发现旧的训练后复用模型测试在预检处提前中止。用 HEAD 的 prepare_observations 替换进程内同名函数仍可复现。单行数据先触发 sampling_requirements，缺表才触发 input_data。为这两种失败分别保留精确断言，保留实际提交拒绝、原模型复用和不重新拟合断言。未调整训练校验顺序或降低门槛。首次两个模板测试在缺少采集目录的库中返回 503，切换到完整目录库复跑后通过。

自动取数使用模型固化 spec，不推测缺失政策。按地块、季次隔离；无标签且采用 target_driven 时以指定单日或区间实际特征日期为候选，残缺日期不截断下一次有效回溯。禁止由目标日以后的实况倒推。无法按所需粒度确认对象、来源或完整特征时拒绝提交。跨日手填只是给定特征值，不证明原观测时间配对。探索性模型仍只允许原冻结评分。

### 实测命令

在项目根目录使用隔离库的 MODARCHITECT_TEST_DATABASE_URL，以及目录和授权回归所需的表单库、迁移角色配置。临时 pytest 缓存和 basetemp 位于 .scratch，各组分开。以下依次为新增、核心、扩展、补充和跨系统模板命令。最后新增的资产行数与分区计数断言单独复跑新增组通过。

```powershell
.venv\Scripts\python.exe -m pytest tests/test_model_application_v2.py -q --tb=short --disable-warnings
.venv\Scripts\python.exe -m pytest tests/test_model_application_v2.py tests/test_cleaning_engine.py tests/test_scheme_b_algorithm_matrix.py tests/test_research_runtime.py tests/test_worker_result_lineage.py tests/test_independent_test_pipeline.py tests/test_growth_projection.py tests/test_training_scope.py tests/test_calendar_axis.py tests/test_versioned_studies.py tests/test_sentinel_inputs.py tests/test_model_dataset_lineage.py tests/test_summary_read_models.py tests/test_scientific_acceptance.py tests/test_collection_timing_policy.py tests/test_input_acquisition.py tests/test_dataset_snapshot_prebuild.py::test_joint_check_freeze_train_and_independent_score_are_one_pipeline tests/test_dataset_snapshot_prebuild.py::test_single_date_predictions_new_legacy_and_training_reuse_do_not_change_history -rs -q --tb=short --disable-warnings
.venv\Scripts\python.exe -m pytest tests/test_training_scope.py tests/test_summary_read_models.py tests/test_research_methods.py tests/test_growth_research_catalog.py tests/test_collection_sample_contracts.py tests/test_four_crop_acceptance.py tests/test_sampling_scope_review.py tests/test_tomato_paper_templates.py tests/test_sigmoid_integration.py tests/test_report_tasks.py tests/test_adaptive_regression.py tests/test_sigmoid_curves.py -k "predict or test_explicit_scope_joins or test_summary_read_models or test_reviewed_method_publishes" -rs -q --tb=short --disable-warnings
.venv\Scripts\python.exe -m pytest tests/test_active_template_pairing_preview.py tests/test_designer_demo.py tests/test_extended_tabular_integration.py tests/test_model_lifecycle_contracts.py -k "predict" -rs -q --tb=short --disable-warnings
.venv\Scripts\python.exe -m pytest tests/test_template_system_acceptance.py -k predict -rs -q --tb=short --disable-warnings
```

验收边界为 Research 服务。没有操作 1193、1208 或真实农田资产，也未修改 T2 / T3、执行 Go / Vue 构建或浏览器联验，以上结果不能作为三个端点整体上线的依据。
