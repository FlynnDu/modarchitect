# 业务原始 ID 的浏览器无损传输

## 问题与范围

真实浏览器将 API 返回的 `entity_id=9223372036854775807` 经 `response.json()` 转为不准确的 Number，随后 `/designer/validate` 拒绝。Python API 和 PostgreSQL 已支持原始有符号 BIGINT 范围；本次不降低 ID 上限、不修改后端合同或表结构。

四个整数标识 `company_id/entity_id/entity_info_id/site_id` 共用一个 JSON 边界。转换按实际业务语义位置限定：根 BusinessScope/DirectStudyStart 及授权回执、根 `study` / `implementation_defaults`、实施重试的 `payload.study`，以及方案、研究和数据集封套中的 `business_context` / `business_binding`。根业务对象另要求同时包含 `provider_name` 文本及自有 `company_id`。

正式合同中的 `input_recipes`（含任意 `InputRecipe.value`）、inspection `parameters`、观测 `values` 和 JSON `schema` 整棵子树均为不透明科学内容。即使其中同时含 `provider_name/company_id` 或嵌套 `business_context` 也不做业务 ID 转换。`configuration` 本身不屏蔽，其 `definition.business_context` 仍须准确处理。`crop_variety_no` 为文本，采样点编号及科学数值不在转换范围内。企业编号须大于零，另三项允许零，均小于 `2^63`。十进制文本只接受规范整数字面量，不接受正负号、小数、指数或前导零。

## 最小设计

- `parseBusinessJSON(text)`：原生 JSON reviver 仅将这四个键的数字原始 token 暂存在 WeakMap，随后按语义位置处理业务对象；不安全整数保留准确十进制文本，安全整数保持 Number。缺少原 token 时拒绝不安全值，不从已舍入 Number 猜测原值。
- `stringifyBusinessJSON(value, space)`：前序遍历记录当前语义路径，不改原始对象；仅业务位置中四个键的准确十进制文本恢复为 JSON 整数 token，大整数使用 `JSON.rawJSON`。拒绝已不安全的 Number。浏览器不支持必需能力时显示可理解错误，阻止发送或导出。
- `businessIdValue(key, value)`：UI 输入复用相同范围与语法检查；定义中只存 Number 或文本，不存 BigInt，因此既有 structuredClone、JSON.stringify 比较和幂等快照继续可用。

HTTP 响应、请求、方案 JSON 导出、准确历史 JSON 下载、浏览器草稿及实施重试快照使用上述边界。内部比较、图表、普通 GeoJSON 和科学参数的 JSON 逻辑保持原样。实施页四个 ID 输入改为文本加数字键盘，避免浏览器 number 控件先行舍入。

## 验收

先执行新增 Node 测试，确认缺少公共模块时失败，再实现公共模块及入口。覆盖安全边界、四键深层往返、BIGINT 最大值、严格范围与语法、非 ID 字段不转换、unsafe Number 拒绝、旧浏览器能力缺失、structuredClone 与签名稳定、HTTP 精确 token 和实施表单高位 ID。全量 UI 测试和真实 headless 高位 ID 场景由本次总验收补齐，不能将独立 helper 测试当作完整页面验收。

2026-12-02，Node v24.13.1：新增 `node --test tests/test_business_json.mjs` 先因公共模块不存在失败，实现后 13/13 通过。覆盖公共 HTTP 请求与响应、准确历史下载及失败提示、真实实施表单的四个原始 ID。相邻六个测试文件联合运行 128/128 通过，日志保留于本次私有验收目录 `business-json-tests.log`。旧 HTTP 替身改为真实 `Response`，避免只提供 `.json()` 掩盖传输边界；旧“检查失败保留当前方案”断言同时验证检查前对象身份不变和内容等于模板。

已有外部 API 整数字面量及本地草稿的原始 JSON 文本在导入请求中直接转发，不经过 Number。草稿保存和导出使用公共 serializer；已有内部 `JSON.stringify` 比较均保留，避免扩大到科学参数、几何或图表逻辑。

独立复核发现初版仅按字段组合仍会误判合法 `InputRecipe.value` 和 `inspection.nodes[].parameters`：带前导零的同名文本被拒绝，高位文本被误改数字。新增四个正式参数位置（含内部同名 `business_context`）×两种值共八个反例，在旧实现全部失败，日志 `business-json-p2-red.log`。按上述语义位置修复后，独立测试 30/30 通过，日志 `business-json-p2-green.log`；另九个实际业务包装位置均用四个 BIGINT 最大值验证准确往返。根代理的真实浏览器与全量 npm 仍须在最终实现上复验，不用旧实现的通过结果关闭该问题。
