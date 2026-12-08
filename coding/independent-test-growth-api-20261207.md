# 独立测试地块与科研成长接口合同

适用v0.5.29。所有业务请求沿原 API Key/企业与主体授权；人员采集日历不展示数据角色。

## 实施与采用

- `DirectStudyBinding.dataset_role`: 可选 `train | independent_test | null`；缺省/null 从序列删除，原请求/摘要不变，有效默认 train。显式值保存到 `context_json.dataset_role`。
- `BatchRequirementEntry.dataset_role`: 同上，适用于 requirements/preview/confirmation 的 entries；也可在 `entries[].study.dataset_role` 指定，双处不一致返回 422。
- independent_test 禁止 `collection.auto_train=true` 或非空 `daily_training_time`，也不能成为训练范围主成员或直接拟合。采集仍按原目录/规则执行。
- 测试实例的观测可按原采集数据接口只读查看，独立分区须通过训练实例已采用的scope共同封存；禁止把测试实例单独封成普通训练快照，避免成长统计将测试行误列为训练行。评分专用派生快照有明确independent_validation标记，不进入D编号和训练。
- 全 test 批次返回 `recommendation`，允许合规采集。`GET studies/{id}/training-scope` 的 `candidates[].dataset_role` 为推荐角色，有效默认 train；不会自动把新地块加入任何范围。
- `POST studies/{id}/training-scope` 保持 `study_ids`、`method`、`expected_scope_id`；新增可选 `independent_test_study_ids: UUID[]`，默认空/序列省略。两组最多各32成员、各自唯一且互斥。同准确方案/版本/工作区、已实施、完整物理地块不重叠且原始资料无交集；违反返回422，越权404。测试地块不足不能静默剔除后训练。
- `scope_json.validation_basis`: 无测试为 `temporal_holdout_only`；有测试为 `independent_fields_and_temporal_holdout`。

## 快照

`research_dataset_v1.observations`、`source_snapshot_ids`、`collection_submission_ids`、`scientific_contexts`、`field_units`、`sampling_observations` 只服务训练成员；Worker train payload 不含测试分区。仅配置测试时新增：

```json
{
  "independent_test": {
    "observations": {"columns": [], "rows": []},
    "members": [],
    "source_snapshot_ids": [],
    "collection_submission_ids": [],
    "field_units": [],
    "rows": 12,
    "unmatched_count": 0,
    "observation_alignment": {},
    "collection_lineage": {}
  },
  "dataset_summary": {
    "total_rows": 36,
    "training_rows": 18,
    "dev_validation_rows": 6,
    "independent_test_rows": 12,
    "unmatched_count": 0,
    "organization_unit": "point",
    "organization_unit_label": "按 采样点 × 数据日期 组织",
    "training_cutoff": "2025-04-09"
  }
}
```

观测示意省略真实列与行；实际表必须符合 ObservationTable。field_units/alignment/lineage 只有存在对应证据时封存。members 沿原准确成员合同保存 study_id/design_version_id/content_sha256/context_sha256/来源/业务几何等。unmatched_count 按未组成完整模型行的目标身份去重，不把每个缺字段计为一行。total_rows = training_rows + dev_validation_rows + independent_test_rows；unmatched_count 不加入 total_rows。粒度枚举 `quadrat | plant | point | field_season | mixed` 表示观测行组织单位，不声称独立试验重复。历史未知拟合边界返回 null，绝不猜训练数。

无独立测试的旧快照/旧采用不补键、不重算或回写 SHA；接口从冻结内容和准确拟合 cutoff 确定性计算统计。新采集不会修改旧统计。

## 独立评分

`POST /api/v1/research/studies/{study_id}/scope-training/{run_id}/independent-validation`，无请求正文参数，202。仅成功 train 可触发；使用该 run 冻结分区，沿已有队列/Worker 原生推理。无配置返回 not_configured。重复调用（含并发）以训练 run_id 幂等；无任意客户端数值或模型替换入口。预测专用快照禁止调用 train/calibrate。已成功模型状态、训练运行及 training_diagnostics 不更新。

返回 `status: not_configured | pending | completed | failed`，`independent_test_rows`、`fields: string[]`、`metrics: {mae,rmse,r2} | null`、`recommendation`。触发后有 `run_id`（独立预测运行）、`training_run_id`；完成后有 `model_id`、`model_sha256`、`dataset_snapshot_id`（原训练快照）、`partition_sha256`、`evaluated_at`（PG完成时间）、`metric_details`（沿原 evaluate 逐目标覆盖/单位/参考摘要/三项误差）、`predictions`（输出代码到表）、`residuals`（output/target/unit/object/business_date/可选sample/observed/predicted/residual）。

所有测试日期均评价，不套用训练截止日。缺覆盖或标签不合格返回 failed；R² 在单点或常数标签时为 null。多目标不平均异单位误差，顶层 metrics 为 null，按 metric_details 展示。结果与原时间留出诊断分开存于独立 predict run.result_json.independent_validation，PG原不可变完成回执保留，evaluated_at 取已持久完成时间。未实现原生预测适配的准确组件按原合同拒绝，不通过重训伪造独立验证。

## 只读聚合

`GET /api/v1/research/designs/{design_id}/growth-pipeline?design_version_id=<UUID>&study_id=<UUID>`。参数均可省略，参数必须属于同一授权方案。GET 不保存模型/快照，不入队、不评分。

| JSON key | 类型/口径 |
| --- | --- |
| `summary.version_stage` | `none | candidate | published`，现有系统仅有保存候选模型，无模型发布事实时不返回 published |
| `summary.snapshot_code` / `snapshot_status` | D01等或null；`none | draft_preview | frozen` |
| `summary.training_rows` / `dev_validation_rows` / `independent_test_rows` | 数据卡所引用冻结快照的行数；历史无法确认时训练/开发数为null |
| `summary.iteration_count` | 过滤范围内成功 train 数，不含预测或失败 |
| `summary.primary_metric` | `{code,value,target,unit,basis,rows,reference_sha256}`或null；basis=`dev_validation | independent_validation`；优先独立评分 MAE，其次R² |
| `summary.delta_vs_previous` | `(本次-上次)/abs(上次)*100`；仅同指标/目标/单位/口径/参考记录摘要，缺证据、上版或零分母为null；MAE负值代表误差降低 |
| `dataset_card` | dataset_id/snapshot_code/frozen_at/status + 上述dataset_summary全部键 + has_newer_observations:boolean + recommendation |
| `training_card` | run_id/dataset_snapshot_code/run_status/model_id/model_version_code/model_stage/training_rows/dev_validation_rows/training_fields:string[]/validation_basis/can_start_training:boolean/recommendation |
| `independent_validation_card` | 上述独立评分结果，额外`independent_fields:string[]`；未配置 status=not_configured，行数0，metrics=null |

D编号按同方案所有受权研究快照 `(created_at,dataset_id)` 排序，排除仅评分的派生快照；V按成功训练 `(created_at,run_id)` 排序，暂未登记模型时 model_id=null。先编号再按版本/研究过滤，编号不漂移。无快照且指定研究可就绪时返回 draft_preview，dataset_id/snapshot_code/frozen_at=null；有冻结快照始终返回其冻结数字。训练卡单独绑定该次run的快照，不能用实时预览覆盖历史V1。

v0.5.28未绑定study_id/dataset_snapshot_id的旧工作区运行保留状态、模型与V顺序，dataset_snapshot_code=null、训练/开发行数null、地块列表空，不冒造D编号或用当前观测填历史统计；准确成果仍从原运行接口回读，方案成长查询保持可读。

`GET studies/{study_id}/training` 保留全部旧字段，新增顶层 `dataset_summary`、`training_summary`、`independent_validation`；尚无运行时前两项null，未配置独立分区明确not_configured。training_summary含run_id/training_rows/dev_validation_rows/training_fields/validation_basis。旧运行无diagnostics仍可读，不补造拟合值。

公开 OpenAPI 同步新增请求模型字段、growth-pipeline查询参数与独立评分触发路径；动态数值表与逐目标证据沿已有研究运行输出协议，具体JSON键以本合同和行为测试核对。
