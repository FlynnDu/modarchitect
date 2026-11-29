# SoilGrids 官方栅格取数恢复

## 需求、事实与范围

修复已实施研究的土壤自动采集失败，并通过正式重试入口补齐失败日期。2026-11-29 实测：官方 WCS 的 clay、soc `DescribeCoverage` 返回 HTTP 400，XML 明确报告 `Unable to access file`；bdod 描述正常。失败发生在坐标取样之前。官方 WebDAV 的同名 SoilGrids 2.0 mean 产品索引与原生 TIFF 可读。

依据：[官方 WCS](https://docs.isric.org/globaldata/soilgrids/wcs.html)、[官方 WebDAV](https://docs.isric.org/globaldata/soilgrids/WebDav.html)。索引标注 Code_version=v2.0.0，250m IGH WGS84 椭球，原生小瓦片450×450；保留实际 HTTP 原文及摘要。VRT 约5.9MB，gzip约156KB；不能把VRT直接交给GDAL执行。

## 关系审查与实现选择

沿用研究用途、soil_clay/soil_soc 指标、准确来源版本、depth/mean、整地块参考点、自动土壤采集项、已封存日历和业务日期。静态网格仍是静态参考，逐日挂接不增加独立样本数。表单及算法不承担提供方故障处理。原失败采集保持可追溯，正式重试产生新身份，未来日历不提前取数，人工未完成不启动训练。

复用 SoilGridsSource 的单位归一、同像元正容重门禁和标准快照；仅补同一提供方同一产品的官方文件传输。在 WCS 网络不可用时使用文件通道；科学合同或像元校验不通过时拒绝，不以另一通道掩盖。没有使用暂停的 REST、另一年份产品、其他统计量或合成值。

新增 soil_files 模块负责严格解析官方索引、选择唯一原生瓦片和读取准确像元。固定官方 HTTPS 主机/路径，拒绝外部URL、遍历、实体、脚本、波段/比例换算和重采样；核对产品、CRS投影参数及椭球、网格、范围、NoData。原始TIFF不超过2MB；仅登记的VRT允许8MB，以gzip保存完整原文，解压有界并核对原文摘要。索引按1MB HTTP Range下载，分段必须具有同一强ETag及完整Content-Range；下载期间文件改变、错位或截断均失败。有限TTL缓存（5分钟、最多8项/32MB）只保存固定公开文件原文，避免历史补采重复下载静态索引；不跨对象复用结果和任务身份。

来源适配器摘要包含新模块，原封存制品不冒充新实现。HTTP/API、调度和数据库的职责不变，无数据库迁移。发布版本与两个远程、wheel、镜像、API/worker/dispatcher同步验收。

## 验收矩阵

- WCS原路径成功不取文件；WCS不可访问时读取同产品；错误尺度或数据不回退。
- 同一参考点的真实 bdod WCS 与文件值/像元边界一致；真实clay/soc读值，单位及同像元容重门禁通过。
- 六土层、11属性单位历史回归；产品错配、跨层、错误CRS/椭球/原点/分辨率、重叠源、边界外、零/NoData拒绝。
- VRT实体、外部链接、路径遍历、波段及计算字段拒绝；响应上限、gzip炸弹、坏摘要、畸形压缩拒绝；原未压缩证据仍可读。
- 原来源API、失败重试、幂等与授权回归；独立低权限PostgreSQL验收。
- 生产先重试一个失败任务，核对DS成功、两项土壤值和准确快照，再恢复剩余失败；旧失败证据、未来未下达任务和训练数据门槛保持。

## 结果

本地低权限 PostgreSQL 18.4 隔离库：`run_tests.py -q tests/test_soil_files.py tests/test_input_acquisition.py tests/test_sentinel_inputs.py tests/test_study_collection_loop.py -m 'not provider_live'`，最终115通过，1条已有Starlette弃用警告，含43项土壤专项。Ruff、自有15个Python文件头及diff检查通过。真实地块取数和生产重试仍待完成，不能据此宣称已恢复生产。
