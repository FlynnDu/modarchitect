# 业务采集对接

|交付|文件|
|---|---|
|本地新增：统一02:00采集、共享人工间隔、配对证据与分页恢复（未部署）|[loop/collection-timing.md](loop/collection-timing.md)|
|历史任务Excel下载、预检、确认入库及训练检查|[loop/excel-backfill.md](loop/excel-backfill.md)|
|浏览器实施授权、我的研究列表与独立实施入口|[loop/application-portal.md](loop/application-portal.md)|
|新增完整闭环：实施、日历、阶段、失败重试、训练及页面会话|[loop/API.md](loop/API.md)、[loop/openapi.json](loop/openapi.json)|
|新增6张MySQL镜像表（总45张）、调度与Worker配置|[loop/mysql-dictionary.md](loop/mysql-dictionary.md)、[loop/deployment.md](loop/deployment.md)|
|接口、cURL、Request、Response、验收规则|[API.md](API.md)|
|Apifox 导入文件（OpenAPI 3.1）|[openapi.json](openapi.json)|
|MySQL 表词典|[mysql-dictionary.md](mysql-dictionary.md)|
|MySQL 建表 SQL|[mysql-schema.sql](mysql-schema.sql)|
|目录初始化 SQL|[mysql-catalog-seed.sql](mysql-catalog-seed.sql)|
|29 作物、426 个字段|[form-fields.md](form-fields.md)、[forms.json](forms.json)|
|气象、土壤、卫星3类自动表单字段|[third-party-fields.md](third-party-fields.md)|
|1219 条当前指标—作物—采集项—字段关系|[indicator-bindings.json](indicator-bindings.json)|
|采集项目录（含第三方）|[collection-items.json](collection-items.json)|
|单位、来源属性及选择规则|[research-inputs.json](research-inputs.json)|
|测量换算参考及旧原始协议|[calculations.json](calculations.json)|
|完整接口正反例|[examples/index.json](examples/index.json)、[examples.json](examples.json)|
|业务端地块/采样单元反向授权合同|[business-field-gateway.md](business-field-gateway.md)|
|原基线验收摘要|[acceptance.json](acceptance.json)|
|本轮闭环验收摘要|[loop/acceptance.json](loop/acceptance.json)|

平台存储为 PostgreSQL；MySQL 文件用于业务端接入。字段目录包含待审核及历史字段，执行以冻结任务合同为准。示例为模拟外部授权/表单审核的隔离 API 实测，不代表真实业务表单已联验。

MySQL 导入到业务端独立新库：

```sh
mysql --defaults-extra-file=/secure/mysql-client.cnf collection_business < mysql-schema.sql
mysql --defaults-extra-file=/secure/mysql-client.cnf collection_business < mysql-catalog-seed.sql
mysql --defaults-extra-file=/secure/mysql-client.cnf collection_business < loop/mysql-schema.sql
```

SQL 不包含凭据、不创建或覆盖现有公司/用户/地块/品种表；重复导入由唯一键拒绝。

种子映射的第三方属性采用一个合法枚举组合展示关系；实际研究必须按用户所选深度、统计或空间聚合重新 resolve，不能沿用种子作为取数默认值。

20261127对接包文本统一UTF-8/LF；当前字节摘要见manifest.json。acceptance.json保留原基线验收记录，其中原SQL摘要对应20261126归档包；换行归一不修改其SQL语义。

当前人工录入以任务响应`entry_form`及`indicator_results_v1`为准：填写所选最终指标，方法和计算式仅作指导。目录原始字段/derived/read_only供历史关系解释，不能据此强制新任务填写全部原始依赖。见[最终值与Excel协议](loop/excel-backfill.md)。
