# 现有采集作业优化接入

本次优化使用目录合同`2026-12-02.2`。当前候选为29类人工作业、223个作物适用项、349条准确人工映射；指标和来源定义不变。3类自动来源继续使用原合同。部署需要0034及当前目标环境执行资格；候选文件存在不表示正式环境已经开放。

## 当前解析和历史回读

`POST /api/v1/model-center/collection-items/resolve`省略`item_refs`采用实际已安装目录；数据库仅安装旧目录时仍返回旧版。准确历史方案须传保存的`item_code/item_version`，不得自行去掉以静默换类。API返回`display_name`，业务前端不要自行按作物或检测方法重组。

马铃薯0–20 cm土样交换性钾、硝态氮、Olsen有效磷三指标默认一个“土壤检测”，表单只包含所选字段。它们保留独立方法、单位、范围和样本处理要求。自动平台土壤与现场化验保持来源和尺度区别。

`current_for_new_plan=false`表示已有准确项已被新默认组合替代，历史读取和明确的独立安排仍可用，不等于撤销执行资格。`independent_item_refs`列明该组合支持的既有准确成员，客户端不能发明成员。

## 明确重新分组及冲突

新增只读接口`POST /api/v1/model-center/collection-items/regroup`复用resolve的`crop_code/indicators`，另传`previous_rules`及可选`choices/keep_separate`；不传`item_refs`。

```json
{
  "crop_code": "potato",
  "indicators": [
    {"key": "sampling_indicator:soil_nitrate_n_0_20cm@1.0.0"},
    {"key": "sampling_indicator:soil_olsen_p_0_20cm@1.0.0"}
  ],
  "previous_rules": [
    {"item_code": "manual_potato_soil_nitrate", "item_version": "2026-12-02.1", "interval_days": 7, "assignment": "specified_collector", "collector_ref": "428", "completion_window": {"duration_days": 2}},
    {"item_code": "manual_potato_soil_olsen_p", "item_version": "2026-12-02.1", "interval_days": 14, "assignment": "specified_collector", "collector_ref": "429", "completion_window": {"duration_days": 2}}
  ]
}
```

返回`resolution`、`collection_plan`和`conflicts`。全部原规则相容时返回一份准确新计划；有冲突时`collection_plan=null`，每项冲突给出人员、间隔、窗口、阶段或日期范围的字段名及完整原安排。界面须展示实际差异，并保持原方案，不能自动选第一个。

用户明确采用一份安排时，重发相同请求并增加`choices`：每条包含新组准确`item_code/item_version`及所选完整`rule`。选择不会直接保存方案，正式保存仍经过原有校验。

实际需要独立日程或人员时，重发相同请求并在`keep_separate`中列出需独立安排的当前组合准确引用。只允许展开平台已声明的准确成员，保留原规则；新建未填人员/频率时也可先拆分再逐项填写。该只读草稿能力不放宽正式保存/实施所需的完整规则。

不要用前端折叠三行代替这一操作，否则仍会留下三份共同安排。未保存单项输入先处理，异步过期响应不能覆盖新选择。保存/发布后，新实施使用新准确版本，旧实施、旧回执与模型仍引用原快照。

## 表单、任务和数据库

人员、间隔和完成窗口按实际作业设置一次。同一日期、采样单元和独立样本的相容成员使用原联合表单提交；不同单株、样方或日期仍分别保留。多点选择、日期协议、Excel下载准确item/form选择及上传元数据识别沿原接口。

0034新增10张统一作业结果表，历史56张保持原样，总计66张物理结果表；当前默认目录采用其中32张，不删除其余历史表。实际新增表、结果列、五来源列及约束见[当前字段词典](collection-work-groups-dictionary.md)和[结构审阅SQL](collection-work-groups-schema.sql)。正式安装须执行迁移及目标资格登记，不能只执行审阅SQL。

单位、必填、数值范围、实际日期、位置、独立样本、五来源字段和幂等仍由公共服务核验。数据库写入保持回执与具体数值列同一事务；预检不写、错误整批拒绝，不允许缺类型行回退JSON。原v1合同与旧表仍用于准确历史记录。

## 研究内容检索

输入目录增加只读`research_dimensions/research_topics`及每项归属，支持四维度/12专题检索。LAI可在植株生长与冠层两专题出现，但准确key、来源和采集任务只计一次。来源一级分类、模型X/Y用途及执行资格分别保持原合同；专题为空不意味着自动新增指标。未接入的物联网或平台分析来源仍明确待接入。

旧版基础接口、大整数传输与自动来源规则见[原接入规范](collection-activity-integration.md)。本文件是本服务与自带UI的候选接入说明，不声明独立业务前端已经部署。

## 按地块展示采集日历（v0.5.26）

人工日历事件及表单新增只读`calendar_group_id`，预览使用同一分组规则。该编号确定同一实施、准确采集项/表单、地块、日期/时刻及完成窗口下的一条地块卡片；不含采样点、子样或人员。客户端读完本月全部分页后按此编号展示一条，卡片列出采样单元数及完成份数，点击后用原`sampling_options`选择实际采样单元录入。

`collection_group_id`继续表示一个准确位置/独立样本的录入组，不能改用`calendar_group_id`提交或作为Excel行身份。统计完成进度先按`collection_group_id`去重，全部适用表单完成才标卡片完成；部分完成默认打开待填单元，各点的数据不复制、不合并落库。不同地块、日期、采集项、表单版本或窗口分别展示；自动来源仍沿准确事件。旧API没有新字段时保留原事件显示，不能根据名称或配置摘要猜组。

这是读取时的展示分组，已有方案和实施无需删除、迁移或重新创建，原任务、回执及模型血缘保持。任务预览的新增展示字段不进入原确认摘要，实际下达成员和确认条件不变。
