# 业务端地块与采样单元授权接口

方向：模型中心调用业务端。业务端已有相同协议时复用。实际 HTTPS URL 由模型中心 `MODARCHITECT_SELECTION_URL` 设置，受众及独立凭据分别为 `MODARCHITECT_SELECTION_AUDIENCE / MODARCHITECT_SELECTION_KEY`；不能用任意客户端 URL。

**POST `$BUSINESS_SELECTION_URL`**

```sh
curl --fail-with-body -sS -X POST "$BUSINESS_SELECTION_URL" \
  -H "Authorization: Bearer $SELECTION_SERVICE_KEY" -H 'Content-Type: application/json' \
  --data-binary @examples/business-selection-request.json
```

Request：[完整合同示例](examples/business-selection-request.json)。

|字段|规则|
|---|---|
|schema_version|固定1.0|
|audience|与配置受众一致|
|company.source/company_id|可信业务企业；业务端验证服务凭据后核验归属|
|subject|本次主体；API-Key模式为 business_api，委托模式为已核验主体|
|query|geometry/crop_code/season_start/season_end；查询已存在且获权地块，不创建或裁切新地块|
|query_sha256|对模型中心已规范化 query 的准确摘要；响应原样返回，不对重新序列化的字符串另算|

Response 200：[完整合同示例](examples/business-selection-response.json)。示例有效期会过期，业务实现必须每次按实际核权结果签发；它不是已接通业务项目的回执。

|字段|规则|
|---|---|
|schema_version/audience/company/subject/query_sha256|与当前请求准确匹配|
|verified_at/expires_at|含时区，verified_at≤当前时间<expires_at|
|candidates[]|0–100个；只返回当前企业获权、作物及种植季匹配的真实地块|
|candidates[].field_name/boundary_ref/geometry|真实名称、边界版本引用及有效 WGS84 Polygon|
|context.project_ref|项目引用；一次实施所选地块属于同一项目|
|context.season_start/end|必须与 query 种植季相同|
|context.units[0]|整地块：kind=field_season，unit_ref/field_ref/crop_code/season_ref/experimental_unit_ref|
|context.units[1:]|已存在的地块内单元：kind=point（兼容引用名，几何可为区域），parent_ref=整地块unit_ref；单位引用唯一且与本地块同作物/季节|
|sampling_geometries|可选 `{unit_ref:GeoJSON}`；只允许该地块已声明单元，几何有效且位于边界内。无几何的历史引用不补造坐标|
|experimental_unit_ref|真实独立试验单元引用，必须能在 units 中解析；不能按采样单元数量猜独立重复|

候选合同 JSON Schema：[business-selection-schema.json](business-selection-schema.json)。拒绝访问返回401/403；没有匹配地块返回200且 candidates=[]。响应预算2MiB，调用超时10秒。业务端必须从自己的公司、项目、地块、种植季和采样单元关系生成候选，不能仅回显请求中的地块或公司声明。

实施、下单、提交和执行会重新核权。已绑定范围或边界/单元证据变化时，平台拒绝沿旧实例继续；不能重用一份过期候选绕过校验。
