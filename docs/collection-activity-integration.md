# 多采集作业与结构化结果接入

适用于本次尚未正式发布的候选改造。现有日历、表单、任务提交及Excel端点继续复用，不新增前端自定义数据库表名入口。

## 目录与准确回读

`POST /api/v1/model-center/collection-items/resolve`省略`item_refs`时按当前目录解析；已有方案应传其准确引用，避免无意更换历史分组：

```json
{
  "crop_code": "potato",
  "indicators": [{"key": "sampling_indicator:lai@1.1.0"}],
  "item_refs": [{"item_code": "manual_potato_leaf_area_index", "item_version": "2026-12-02.1"}]
}
```

代码及版本必须采用API实际返回值，示例不用于硬编码。未知、过期、重复或不相容引用不能自动回退到当前项。增加另一类指标后，原引用可能不能覆盖新指标；前端应提供明确的“按当前指标更新采集项”，无引用重新解析全部指标。仅当`unresolved`为空时才保存完整集合，保留相同准确item的已保存安排；新增人工项的人员和间隔应由用户单独填写。

旧聚合项升级使用明确的“按作业重新分组”，不删除重建旧研究，也不改原发布版、任务、回执、模型。暂存的有效单项修改在更新集合时应保留；未保存输入应提示先处理。

## 返回与编辑

新项可含`archive`：`profile_code、profile_name、process、sampling_impact、storage_table、contract_sha256`。这些内容由平台统一定义。前端用`display_name`显示采集项，按`is_automatic`区分自动与人工；`archive`描述存在不代表已批准执行。

同作物可能返回多个item。每个item分别保存`interval_days、completion_window.duration_days、collector_ref、enabled、growth_stages`等原有规则。持续天数留空是计划当天全天；填写值必须不大于本项间隔。`enabled`省略的合同默认值是`true`，显式`false`才是停用。

新自动来源采用平台默认每日02:00配置，静态资料仍由来源规则只获取一次。旧方案没有全局timing时，补一个自动项不能把已有自动项的原频率和时刻一起改掉。

日历任务、选择采样位置、表单字段及Excel模板继续按API准确item/form版本处理，不把同一作物所有指标重新合成一个前端表单。历史模板下载先选采集项，上传沿文件元数据准确识别。

## 来源与保存

公司、业务对象及品种从实施绑定取得。结构化表中必须保存`company_id、entity_id、entity_info_id、site_id、crop_variety_no`，另有provider、研究、任务、准确表单、实际采样日期、采样单元与独立样本。提交表单不能自行覆盖这些冻结来源。

业务原始ID在API/后端仍使用准确整数，未放宽成任意文本。当前UI用统一`business-json.js`在明确业务上下文中读取原整数token，将不安全整数暂存为十进制文本，发送、导出和重试时恢复准确JSON整数token；没有先转Number再猜值。实际浏览器已验证`9223372036854775807`保存回读。科学参数、观测值和JSON Schema子树即使含同名字段也不转换，`crop_variety_no`始终保留文本及前导零。缺少浏览器原token或`JSON.rawJSON`能力时明确拒绝高位编号，提示升级浏览器。详见[ID传输设计与边界](../coding/collection-activity-id-transport-20261202.md)。

新结果在同一事务保存成功回执和具体数值列；预检不落观测行，重试不重复插入，批次任一失败整批回滚。历史JSON证据保持原样，不以当前企业上下文猜测回填。详见[字段字典](collection-activity-dictionary.md)与[SQL结构快照](collection-activity-schema.sql)；正式安装必须执行项目0033迁移及最小权限配置。

例如叶面积指数表的结果列是`lai_point`，可以在已有授权事务中直接看见来源、实际日期、采样单元与数值：

```sql
SELECT company_id, entity_id, entity_info_id, site_id, crop_variety_no,
       study_id, point_ref, sample_ref, planned_date, observed_on, lai_point
FROM public.research_obs_leaf_area_index
WHERE study_id = :authorized_study_id;
```

表单中尚未选择的其他指标不强制填写；不存在通过前端传任意表名或SQL写入这些表的接口。
