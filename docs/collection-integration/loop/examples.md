# 实际请求与响应

外部天气、田间和业务授权为模拟；海豚、数据校验和计算镜像实际执行。UUID 为本次隔离环境身份。

|操作|HTTP|Request|Response|
|---|---|---|---|
|GET /api/v1/research/studies/{id}/collection-application/requirements|200|无|[response](examples/01-response.json)|
|POST /api/v1/research/studies/{id}/collection-application|201|[request](examples/02-request.json)|[response](examples/02-response.json)|
|GET /api/v1/research/studies/{id}/collection-calendar|200|无|[response](examples/03-response.json)|
|POST /api/v1/research/studies/{id}/collection-tasks/{id}/submission|200|[request](examples/04-request.json)|[response](examples/04-response.json)|
|GET /api/v1/research/studies/{id}/training-readiness|200|无|[response](examples/05-response.json)|
|GET /api/v1/research/studies/{id}/training|200|无|[response](examples/06-response.json)|
|GET /api/v1/research/studies/{id}/collection-calendar/{id}/source-data|200|无|[response](examples/07-response.json)|
|POST /api/v1/research/design-saves|200|[request](examples/08-request.json)|[response](examples/08-response.json)|
|POST /api/v1/research/studies|201|[request](examples/09-request.json)|[response](examples/09-response.json)|
|POST /api/v1/research/studies/{id}/collection-calendar/{id}/retry|202|[request](examples/10-request.json)|[response](examples/10-response.json)|
|POST /api/v1/research/studies/{id}/collection-calendar/{id}/observed-stage|200|[request](examples/11-request.json)|[response](examples/11-response.json)|
|POST /api/v1/research/studies/collection-requirements|200|[request](examples/12-request.json)|[response](examples/12-response.json)|
|POST /api/v1/research/studies/collection-preview|200|[request](examples/13-request.json)|[response](examples/13-response.json)|
|POST /api/v1/research/studies/implement|201|[request](examples/14-request.json)|[response](examples/14-response.json)|
