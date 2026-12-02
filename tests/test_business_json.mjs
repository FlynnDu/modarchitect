import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { JSDOM } from "jsdom";
import { businessIdValue, parseBusinessJSON, stringifyBusinessJSON } from "../modarchitect/web/designer/business-json.js";
import { api } from "../modarchitect/web/designer/portal.js";
import { mountDirectBinding } from "../modarchitect/web/designer/direct-binding.js";
import { researchLineagePanel } from "../modarchitect/web/designer/research-lineage.js";

const maximum = "9223372036854775807", firstUnsafe = "9007199254740992";
const keys = ["company_id", "entity_id", "entity_info_id", "site_id"];
const business = (value) => ({ provider_name: "integration", company_id: 1, ...value });
const rawBusiness = (key, token) => key === "company_id" ? `{"provider_name":"integration","company_id":${token}}` : `{"provider_name":"integration","company_id":1,"${key}":${token}}`;

for (const key of keys) test(key + " 保留 BIGINT 边界并恢复整数 token", () => {
  const source = `{"items":[{"definition":{"business_context":${rawBusiness(key, maximum)}}}],"implementation_defaults":${rawBusiness(key, "9007199254740991")}}`;
  const value = parseBusinessJSON(source);
  assert.equal(value.items[0].definition.business_context[key], maximum);
  assert.equal(value.implementation_defaults[key], Number.MAX_SAFE_INTEGER);
  assert.equal(stringifyBusinessJSON(value), source);
  assert.equal(businessIdValue(key, firstUnsafe), firstUnsafe);
  assert.equal(businessIdValue(key, "9007199254740991"), Number.MAX_SAFE_INTEGER);
});

test("非 ID 文本、品种和科学数值保持原表示", () => {
  const value = { name: maximum, crop_variety_no: "000123", parameter: 3.125, site_id: null, nested: ["9007199254740992"] };
  assert.deepEqual(parseBusinessJSON(stringifyBusinessJSON(value)), value);
  assert.match(stringifyBusinessJSON(value), /"crop_variety_no":"000123"/);
  assert.equal(parseBusinessJSON('{"scientific":1.25e3}').scientific, 1250);
});

test("计算参数和用户数据的同名字段、JSON Schema 定义均不转换", () => {
  const value = { parameters: { entity_id: "001", company_id: "算法标签", site_id: maximum }, rows: [{ values: { entity_id: maximum, company_id: "0003" } }], schema: { properties: { company_id: { type: "integer" }, entity_id: { type: "string" }, provider_name: { type: "string" } } } };
  assert.equal(stringifyBusinessJSON(value), JSON.stringify(value));
  assert.deepEqual(parseBusinessJSON(JSON.stringify(value)), value);
});

const parameterLocations = [
  ["InputRecipe.value", (value) => ({ definition: { input_recipes: { settings: { kind: "value", value } } } })],
  ["InputRecipe.value 内 business_context", (value) => ({ configuration: { definition: { input_recipes: { settings: { kind: "value", value: { business_context: value } } } } } })],
  ["inspection.nodes.parameters", (value) => ({ inspection: { nodes: [{ parameters: value }] } })],
  ["inspection.nodes.parameters 内 business_context", (value) => ({ inspection: { nodes: [{ parameters: { business_context: value } }] } })],
];
for (const [location, wrap] of parameterLocations) for (const [label, fields] of [
  ["带前导零的文本", { provider_name: "algorithm", company_id: "001", entity_id: "001" }],
  ["高位文本", { provider_name: "algorithm", company_id: 1, entity_id: firstUnsafe }],
]) test(location + " 的业务同名" + label + "不参与 ID 转换", () => {
  const value = wrap(fields), raw = JSON.stringify(value);
  assert.equal(stringifyBusinessJSON(value), raw);
  assert.deepEqual(parseBusinessJSON(raw), value);
});

for (const [location, wrap] of [
  ["根业务请求", (value) => value],
  ["实施 study", (value) => ({ study: value, collection: {} })],
  ["实施重试 payload.study", (value) => ({ payload: { study: value, collection: {} }, key: "retry" })],
  ["实施默认值", (value) => ({ implementation_defaults: value })],
  ["定义业务上下文", (value) => ({ definition: { business_context: value } })],
  ["配置封套定义", (value) => ({ configuration: { definition: { business_context: value } } })],
  ["研究 context_json", (value) => ({ context_json: { business_context: value, business_binding: value } })],
  ["实施业务绑定", (value) => ({ business_binding: value })],
  ["历史版本研究定义", (value) => ({ version: { definition: { research_plan: { business_context: value } } } })],
]) test(location + " 的四个原始 ID 仍准确往返", () => {
  const value = wrap(business(Object.fromEntries(keys.map((key) => [key, maximum]))));
  const raw = JSON.stringify(value).replaceAll('"' + maximum + '"', maximum);
  const read = parseBusinessJSON(raw);
  assert.deepEqual(read, value);
  assert.equal(stringifyBusinessJSON(read), raw);
});

test("本地保存、克隆与签名稳定，定义中不驻留 BigInt", () => {
  const raw = `{"definition":{"business_context":{"provider_name":"integration","company_id":${maximum},"entity_id":${firstUnsafe},"entity_info_id":0,"site_id":1},"crop_variety_no":"001-A"}}`;
  const original = parseBusinessJSON(raw), cloned = structuredClone(original);
  const signature = (value) => createHash("sha256").update(JSON.stringify(value)).digest("hex");
  assert.equal(signature(original), signature(cloned));
  assert.equal(signature(parseBusinessJSON(stringifyBusinessJSON(original))), signature(original));
  assert.equal(stringifyBusinessJSON(original), raw);
  assert.doesNotThrow(() => JSON.stringify(original));
});

test("已经失真的 Number 明确拒绝，不能猜测原始 ID", () => {
  for (const key of keys) {
    assert.throws(() => stringifyBusinessJSON(business({ [key]: Number(maximum) })), /精度|安全整数/);
    assert.throws(() => businessIdValue(key, Number(firstUnsafe)), /精度|安全整数/);
  }
});

test("四个 ID 检查范围和规范整数语法", () => {
  for (const key of keys) {
    for (const value of ["9223372036854775808", "-1", "+1", "1.0", "1e3", "01", " 1 ", "", true, 1.5]) {
      assert.throws(() => businessIdValue(key, value), /整数|范围|编号/);
    }
    assert.throws(() => parseBusinessJSON(rawBusiness(key, "9223372036854775808")), /范围/);
    assert.throws(() => parseBusinessJSON(rawBusiness(key, "9007199254740992.0")), /整数/);
  }
  assert.throws(() => businessIdValue("company_id", "0"), /大于零/);
  for (const key of keys.slice(1)) assert.equal(businessIdValue(key, "0"), 0);
  assert.throws(() => businessIdValue("crop_variety_no", "001"), /不支持/);
});

test("缺少原始 token 或 rawJSON 时拒绝高位 ID", () => {
  const originalParse = JSON.parse, originalRaw = JSON.rawJSON;
  try {
    JSON.parse = (text, reviver) => originalParse(text, function (key, value) { return reviver.call(this, key, value); });
    assert.throws(() => parseBusinessJSON(rawBusiness("entity_id", maximum)), /浏览器|升级/);
  } finally { JSON.parse = originalParse; }
  try {
    JSON.rawJSON = undefined;
    assert.throws(() => stringifyBusinessJSON(business({ entity_id: maximum })), /浏览器|升级/);
    assert.equal(stringifyBusinessJSON(business({ entity_id: 1 })), '{"provider_name":"integration","company_id":1,"entity_id":1}');
  } finally { JSON.rawJSON = originalRaw; }
});

test("公共 HTTP 入口读取和发送准确整数 token", async () => {
  const previous = { fetch: globalThis.fetch, document: globalThis.document }, requests = [];
  globalThis.document = { baseURI: "http://localhost/designer/" };
  const raw = rawBusiness("entity_id", maximum).slice(0, -1) + ',"crop_variety_no":"0001"}';
  globalThis.fetch = async (_path, options) => { requests.push(options); return new Response(raw, { status: 200 }); };
  try {
    const reply = await api("/api/v1/example");
    assert.equal(reply.entity_id, maximum);
    await api("/api/v1/example", { method: "POST", body: reply });
    assert.equal(requests[1].body, raw);
    await assert.rejects(api("/api/v1/example", { method: "POST", body: business({ entity_id: Number(maximum) }) }), /精度|安全整数/);
    assert.equal(requests.length, 2);
  } finally { Object.assign(globalThis, previous); }
});

test("准确历史下载保留整数 token，缺浏览器能力时显示错误且不生成文件", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document;
  const original = { create: URL.createObjectURL, revoke: URL.revokeObjectURL, raw: JSON.rawJSON }; let downloaded, count = 0;
  globalThis.document = dom.window.document;
  URL.createObjectURL = (blob) => { count++; downloaded = blob; return "blob:test"; }; URL.revokeObjectURL = () => {};
  dom.window.HTMLAnchorElement.prototype.click = function () {};
  try {
    const value = { study: { study_id: "s1" }, version: { version_name: "1", definition: { research_plan: { name: "准确方案", business_context: business({ entity_id: maximum }), variables: [], collection_requirements: [], composition: { nodes: [] } } } } };
    const panel = researchLineagePanel({ api: async () => value }); document.querySelector("main").append(panel);
    panel.querySelector("button").click(); await new Promise(setImmediate);
    const download = [...panel.querySelectorAll("button")].find((button) => button.textContent === "下载准确 JSON");
    download.click(); assert.match(await downloaded.text(), /"entity_id": 9223372036854775807/);
    JSON.rawJSON = undefined; download.click();
    assert.equal(count, 1); assert.match(panel.querySelector('[role="alert"]').textContent, /浏览器|升级/);
  } finally { globalThis.document = previous; URL.createObjectURL = original.create; URL.revokeObjectURL = original.revoke; JSON.rawJSON = original.raw; dom.window.close(); }
});

test("实施表单接受高位业务 ID，不经过 number 控件或 Number 转换", async () => {
  const dom = new JSDOM("<main></main>", { url: "http://localhost/designer/" });
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  const previous = Object.fromEntries(["document", "location"].map((key) => [key, globalThis[key]]));
  for (const key of Object.keys(previous)) globalThis[key] = dom.window[key];
  const calls = [], defaults = { name: "高位ID实施", provider_name: "integration", company_id: maximum, entity_id: maximum, entity_info_id: firstUnsafe, site_id: 0, crop_variety_no: "001-A", sowing_date: "2026-11-01", harvest_date: "2026-11-20", geometry: { type: "Polygon", coordinates: [[[1, 1], [2, 1], [2, 2], [1, 1]]] }, sampling_points: [], collection_locations: [] };
  try {
    const mounted = await mountDirectBinding(document.querySelector("main"), { designId: "d", workspace: "test", source: { design_version_id: "v", version_name: "1", definition: { name: "研究", crop_code: "potato", collection_plan: [], variables: [] }, collection: { categories: [] }, implementation_defaults: defaults }, storage: dom.window.sessionStorage, request: async (_path, options) => { calls.push(options.body); throw Error("停止在预览入口"); } });
    for (const key of keys) {
      const field = mounted.form.querySelector(`[name="${key}"]`);
      assert.equal(field.type, "text"); assert.equal(field.inputMode, "numeric");
    }
    mounted.form.dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true }));
    await new Promise(setImmediate); await new Promise(setImmediate);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].entity_id, maximum); assert.equal(calls[0].company_id, maximum);
    assert.equal(calls[0].entity_info_id, firstUnsafe); assert.equal(calls[0].site_id, 0);
    assert.equal(calls[0].crop_variety_no, "001-A");
    assert.match(stringifyBusinessJSON(calls[0]), /"entity_id":9223372036854775807/);
  } finally { for (const [key, value] of Object.entries(previous)) globalThis[key] = value; dom.window.close(); }
});
