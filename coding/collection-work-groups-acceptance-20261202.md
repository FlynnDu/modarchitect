# 现有采集作业优化验收

日期2026-12-02。基线v0.5.24；候选v0.5.25/0034。O01—O06功能实现及本地验收完成，O07正式发布和目标环境验收按实际回执另行闭合；E01—E05未启动。只验证Web网页版，不扩大其他客户端范围。API、领域规则、数据库、任务/回执、数据集与模型是主要验收对象。

## 已实现的优化

- 现有53个类别逐项审查后形成29个默认作业类别、223个作物适用项；349准确人工映射不变。用户指出的土壤三种检测归一项，所选字段仍保留准确单位、方法、土层和校验。
- 不再用检测方法差异直接推导采集任务差异。同一样株调查、冠层观测、对应样本的采收/检测链按实际工作组织；不同独立样本、期间产量和处理批次保持准确身份。
- 相容旧规则可明确重新归组；冲突完整展示人员、间隔、完成窗口、阶段与日期范围。支持明确保留原成员独立安排，新建未填人员/频率也能先选择分别安排。
- 四研究维度和12专题覆盖173个已有准确输入键，作为只读检索元数据，不重复创建LAI等指标，不更改来源、X/Y用途或执行资格。
- 0034新增10张统一结果表；旧56张保持不变，总66张物理结果表，当前默认目录采用其中32张。五原始来源列、NUMERIC结果列、强制RLS、不可变与证据核验复用既有实现。

对应设计见[实施设计](collection-work-groups-design-20261202.md)、[逐类依据](collection-work-groups-review-20261202.md)、[总体计划](crop-environment-data-system-plan-20261202.md)，对接见[API与Web接入](../docs/collection-work-groups-integration.md)。

## 本地实际验收

| 关系与场景 | 实际结果 |
| --- | --- |
| 目录默认与准确历史 | 公开resolve先复现三土壤指标返回3项，再验证当前1项及所选1/2/3字段；旧准确refs仍3项，未知/撤销不回退 |
| 归组规则冲突 | 相同安排复用；不同频率必须明确采用或保留独立；原方案在处理前不变；阶段差异在Web上可见 |
| 首次未保存 | 空人员/频率草稿可先拆分再逐项填写，正式保存/实施合同仍要求完整；未保存单项修改不得被归组覆盖 |
| 目录与来源指纹 | 已有173键索引完整，LAI跨专题仍一项；准确来源摘要不变；自动3来源合同原字节保留 |
| 真实PG目录/资格/投影/存储 | 399项通过，其中349条准确映射逐一由低权限角色写真实类型列、回读与幂等；权限/漂移反例拒绝 |
| 受影响回归 | 320项通过，覆盖联合表单、多采样点、Excel、原始表单闭包、单位/缺值/范围、日期窗口、频率、作物/品种和历史血缘 |
| Web行为 | 318项前端测试全部通过；真实无头Chrome从草稿入口检查桌面1440与窄屏390，22项检查和4张截图通过；控件可见且无越界，64位来源编号保存回读准确 |
| 合并土壤端到端 | LAI、日灌溉、三项土壤指标解析为3份作业；36实际任务；单任务JSON、日历JSON及一份三土壤字段Excel；预检不写、正式提交落三张表各12行；四输入训练与模型快照通过 |
| 0033有数据升级 | 准确v0.5.24先生成原发布/实施/回执/36条实表观测/数据集/运行/模型，再升级0034；90张原公共关系全部原行摘要相等，低权限运行角色通过 |
| 撤销边界 | 无v2登记/结果时撤销0034再升级，v1数据仍一致；v2登记后拒绝降级且所有原记录保持相同 |
| 历史DDL重放 | 0033固定v1输入，原56表392条安装语句与v0.5.24逐条相同，SHA256为726dc640055cdec9bc740d85b607d866f2229fcda2a68fec692d81500c751a37；同时有真实PG升级证据 |
| 工程检查 | 新旧生成器check通过；18个本次Python文件Ruff/文件头通过；规范轴与需求轴的独立复审均无未关闭发现 |

上述测试数量分别说明范围，重试及交叉覆盖不累加成独立科学用例。模拟资料只证明工程协议、保存和血缘；不证明田间预测精度或农业效果。科学计算由真实实现执行，本地调度/外部身份等边界按用例显式替换；正式调度和目标环境资格另验。

## 实际命令与私有证据

使用主项目虚拟环境，在隔离工作树执行，WSL Ubuntu独立Docker Engine承载可清理test库，不使用Docker Desktop，不连接用户预览库写回归。以下命令代表本次实际执行的入口；连接身份只保存在私有环境中。

```text
python scripts/build_collection_archives.py --check
python scripts/build_collection_work_groups.py --check
python -m pytest tests/test_collection_work_groups.py tests/test_collection_archive_catalog.py tests/test_system_inputs.py -q --tb=short
python -m pytest tests/test_collection_archive_registration.py tests/test_collection_archive_projection_matrix.py tests/test_collection_archive_storage.py -q --tb=short
python -m pytest tests/test_collection_activity_chain.py -q --tb=short
npm test
python -m ruff check <本次18个Python文件>
python <python-project-standards>/scripts/check_python_headers.py <本次18个Python文件>
```

根工作区私有`.ops/crop-environment-optimization-20261202/`保存：`checks-6eea8a59.xml`的399项、`checks-36a346d5.xml`的320项、`frontend-optimization-final.log`的318项、`checks-0a16e6a4.xml`的端到端通过结果、`checks-f146f34c.xml`与`browser-93feec27/results.json`的真实Web、`incremental-result.json`及其日志目录、`projection-records/`逐映射制品、`standards-review.md`与`spec-review.md`。生产发布专用证据另放其`release/`，不推送连接、Cookie、备份或部署模板到公开源码。

保留失败与修正：初始土壤3项、缺归组入口、草稿422及阶段差异不清均由对应回归锁定；首次大批后训练遇WSL重启/连接中断，恢复后独立完整链通过；原共享临时目录拒绝访问改为专用路径；真实Web监听固定端口被系统保留，改用持有的随机回环socket，不修改系统端口保留配置；前端跨语言测试改用明确项目Python。环境错误不作为产品失败或通过。

## 生产闸门与剩余工作

进入正式迁移前必须完成当前全库备份、完整恢复验证及在途检查；使用同一准确提交、wheel和镜像更新API/执行端。先安装0034，再在目标环境逐349映射获取新证据；全部新角色健康后才批准当前目录。正式API须复验一项三字段土壤采集、冲突/独立安排、JSON/Excel、实际训练与独立预测、历史快照及Web资源一致。

既有方案只在用户明确动作后采用新组，不能静默改旧实施。用户曾允许必要时清理测试资料，本轮设计和测试均不要求清空旧生产记录。独立业务前端采用新合同及其部署不与本服务上线混为同一声明。
