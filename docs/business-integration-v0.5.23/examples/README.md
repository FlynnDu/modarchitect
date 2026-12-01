# v0.5.23 请求示例

这些文件是完整JSON请求或明确标记的本地只读响应，来自当前公开模板和正式领域模型，不含生产身份、个人数据或凭据。结构校验不代表可以直接向生产提交。完整顺序见[总指南](../../business-integration-upgrade-v0.5.23.md)，规范见[OpenAPI](../openapi.json)，结果见[验证记录](../validation.json)。

| 文件 | 用途 | 调用前必须替换/核对 |
| --- | --- | --- |
| definition.json | definitions/inspect 和 configurations/draft 完整正文 | 准确模板/指标/作物、共同周期、逐项频率/人员；示例来自soil-weather-lai、maize |
| configuration.json | configurations/check完整配置 | 正式写入使用平台生成的完整配置及摘要；改定义后重新生成 |
| design-save.request.json | design-saves创建完整正文 | 企业范围、业务版本名及本次configuration；更新额外同时传design_id/expected_revision |
| resolve.request.json | collection-items/resolve | 从实际已选定义生成，采用服务端响应的准确项/字段/来源 |
| publish.request.json | 已保存方案发布 | expected_revision来自最近回读 |
| study.request.json | 直接实施collection-requirements | UUID均为占位；品种/地块/采样点/人员为示意，替换真实业务事实 |
| preview.request.json | collection-preview | study完整；rule_code/field_ref按预检返回组装，不能保留replace前缀 |
| implement.request.json | implement | 与预览完全相同study/collection，加真实preview_sha256；全零摘要仅占位 |
| group-submission.request.json | 日历联合表单submission | event_ids及measurements取本次GET /form；日期/数值为独立结构示例，不属于上述示意种植季 |
| dataset.request.json | 已实施研究datasets | 采用真实任务、准确来源snapshot_ids及本次截止；[]不表示自动来源无须取得 |
| run.request.json | 指定数据集runs | dataset_snapshot_id换成功构表回执；202后查询终态 |
| model.request.json | 成功训练后models | run_id换本次准确成功运行；名称不是模型身份 |
| prediction.request.json | 已保存模型独立predictions | model_id取成功保存模型，dataset_snapshot_id取本次预测输入快照；不得混传第二份inline资料 |
| business-session.request.json | 平台网页业务会话兑换 | 真实企业范围；密钥只从头部安全注入，不放JSON文件 |
| negative-new-manual-items.json | 新人工写入应拒绝的10种片段 | 验证边界示例，不是可保存的完整研究方案 |
| inspection.local-response.json | inspect_definition本地纯函数的完整真实输出 | 不是生产HTTP抓包；展示附件不回写定义 |

`export_package.py`复用当前安装的Pydantic模型、`check_definition`、`draft_file/import_draft`、`validate_fixed_schedule`和真实模板读取。它不会创建数据库、研究、任务或调用外部API；不验证本次企业授权、SQL目录归组、实际品种、冻结任务窗口、真实数据质量或调度。这些由本次主发布隔离API测试及上线回读验收。

在仓库内使用当前0.5.23虚拟环境生成：

```sh
python docs/business-integration-v0.5.23/export_package.py
```

离线只验证ZIP（标准库即可）：

```sh
python docs/business-integration-v0.5.23/export_package.py --verify-package business-integration-upgrade-v0.5.23-20261202.zip
```

验证包括全部文件SHA-256、精确manifest成员和**每份包内Markdown的全部相对文件链接**。未收录参考改为明确“包外资料”说明，清单记录这些转换，不生成可能尚未公开的链接；无旧ZIP嵌套。生成不等于部署，不把本地摘要或通过数量当作真实业务联验。
