# FAO 作物分类与 PCSE 模型合同

2026-11-26 核对官方线上资料，本次未下载原件归档。

## 一手来源

- [FAO Caliper 分类目录](https://www.fao.org/statistics/caliper/tools/download/en)：核对时提供 ICC 1.1，采用分类需保留版本；搜索到的新版草案不能直接替代当前标准。
- [联合国统计司 ICC 1.1 说明](https://unstats.un.org/unsd/classifications/Family/Detail/1002)，Classification Structure：分组、植物分类身份与临时/永久作物信息分别有作用；作物与收获产品的分类对象也不同。
- [PCSE 官方模型目录](https://pcse.readthedocs.io/en/stable/available_models.html)：WOFOST、草地模型 LINGRA、洋葱模型 ALCEPAS 等各有目标和模型组合。列入 PCSE 文档不能证明已被本项目接入或验收。
- [PCSE 官方参考手册](https://pcse.readthedocs.io/en/stable/reference_guide.html)，Engine、AgroManagement、Crop calendars：模型使用参数、天气与管理日历运行；日历终止与管理事件分别有合同。线上文档会变化，实施须以锁定版本源码为准。

## 项目推导及边界

农业用途、生物生长习性、生产用途与本次生产周期分别建模。依据分类调查具体作物阶段，不能由“油料”或“多年生”等标签直接生成统一阶段。

阶段模板可用于采集、品种已登记、参数校验通过、指定模型实际运行通过和农业精度成立是不同结论。模型能力须绑定准确作物、参数、引擎、场景及真实执行证据；多年度建植、年度结果和复收不能只凭作物名称授权一个通用单季模型。模型暂不适配不应无理由阻止合法采集。

与 [BBCH 阶段定义](meier-2001-bbch-growth-stages.md) 共同使用；实现要求见 [跨项目改造及验收需求](../../coding/mlgrowth-crop-template-domain-requirements-20261126.md)，相关概念见 [作物生长过程](../concepts/crop-growth-processes.md)。
