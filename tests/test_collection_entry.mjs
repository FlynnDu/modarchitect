import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { openCollectionForm } from "../modarchitect/web/designer/collection-form-dialog.js";
import { collectionImport } from "../modarchitect/web/designer/collection-import.js";

const settle = () => new Promise((resolve) => setImmediate(resolve));
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
function environment() {
  const dom = new JSDOM('<button id="opener">录入</button><main></main>');
  globalThis.document = dom.window.document;
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  dom.window.HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new dom.window.Event("close")); };
  return dom;
}
function task(event_id, extra = {}) {
  return { event_id, collection_group_id: "group-" + event_id, business_date: today, kind: "manual", field_ref: "地块一", point_ref: "P01", sample_ref: event_id,
    variety_no: "品种一", collector_ref: "人员-" + event_id, status: "pending", rule: { display_name: "采集项一", item_code: "item", item_version: "1", form_code: "form", form_version: "2" }, ...extra };
}
function detail(row, options, extra = {}) {
  return { collection_group_id: row.collection_group_id, sampling_options: options, members: [row], event_ids: [row.event_id], can_submit: true, entry_format: "indicator_results_v1",
    form: { fields: { [row.event_id]: { name: "指标-" + row.event_id, unit: "m", schema: { type: "number", minimum: 0 } } }, validation_rules: [] }, ...extra };
}
function input(dom, name, value) {
  const control = document.querySelector('[name="' + name + '"]'); control.value = value;
  control.dispatchEvent(new dom.window.Event("input", { bubbles: true })); return control;
}
function selectPoint(dom, id) {
  const select = document.querySelector('[name="sampling_event"]'); select.value = id; select.dispatchEvent(new dom.window.Event("change"));
}
const click = (text) => [...document.querySelectorAll("button")].find((button) => button.textContent === text).click();

test("服务端候选可列出同点不同子样人员，脏输入确认后切换真实事件并清空字段", async () => {
  const dom = environment(), a = task("a"), b = task("b", { variety_no: "品种二" }), options = [a, b], calls = [];
  try {
    await openCollectionForm({ host: document.querySelector("main"), row: a, access: "manage", onAccepted() {}, api: async (path, request) => {
      calls.push([path, request]);
      if (request) return { receipts: [{ submission_id: "accepted-b" }] };
      return detail(path.includes("/b/") ? b : a, options);
    } });
    const select = document.querySelector('[name="sampling_event"]');
    assert.equal(select.options.length, 2); assert.match(select.textContent, /样本 a.*人员-a.*样本 b.*品种二.*人员-b/);
    input(dom, "a", "12"); selectPoint(dom, "b");
    assert.equal(calls.length, 1); assert.equal(select.value, "a");
    click("继续填写"); assert.equal(document.querySelector('[name="a"]').value, "12");
    selectPoint(dom, "b"); click("放弃未保存内容"); await settle();
    assert.equal(calls[1][0], "/collection-calendar/b/form");
    assert.equal(document.querySelector('[name="a"]'), null); assert.equal(document.querySelector('[name="b"]').value, "");
    input(dom, "b", "23"); document.querySelector('button[type="submit"]').click(); await settle();
    assert.equal(calls[2][0], "/collection-calendar/b/submission");
    assert.deepEqual(calls[2][1].body.event_ids, ["b"]);
    const record = calls[2][1].body.observations[0];
    assert.deepEqual(record.measurements, { b: { value: 23, unit: "m" } }); assert.equal(record.observed_on, today);
    assert.equal("observed_at" in record, false); assert.equal("evidence_refs" in record, false);
  } finally { dom.window.close(); }
});

test("快速切换忽略旧表单响应，关闭后的返回也不会复活旧内容", async () => {
  const dom = environment(), a = task("a"), b = task("b"), c = task("c"), options = [a, b, c], pending = new Map();
  try {
    await openCollectionForm({ host: document.querySelector("main"), row: a, access: "manage", onAccepted() {}, api: (path) => path.includes("/a/")
      ? Promise.resolve(detail(a, options)) : new Promise((resolve) => pending.set(path, resolve)) });
    selectPoint(dom, "b"); selectPoint(dom, "c");
    pending.get("/collection-calendar/c/form")(detail(c, options)); await settle();
    pending.get("/collection-calendar/b/form")(detail(b, options)); await settle();
    assert.equal(document.querySelector('[name="sampling_event"]').value, "c");
    assert.ok(document.querySelector('[name="c"]')); assert.equal(document.querySelector('[name="b"]'), null);
    selectPoint(dom, "b"); click("关闭"); pending.get("/collection-calendar/b/form")(detail(b, options)); await settle();
    assert.equal(document.querySelector("dialog"), null);
  } finally { dom.window.close(); }
});

test("不同采集项打开各自字段，关闭脏表单先确认，下一项不带入旧值", async () => {
  const dom = environment(), a = task("a"), b = task("b", { rule: { display_name: "采集项二", item_code: "second", item_version: "2", form_code: "other-form", form_version: "1" } });
  const api = async (path) => detail(path.includes("/a/") ? a : b, undefined);
  try {
    await openCollectionForm({ host: document.querySelector("main"), row: a, access: "manage", onAccepted() {}, api });
    input(dom, "a", "19"); click("关闭"); assert.ok(document.querySelector("dialog").open);
    click("继续填写"); assert.equal(document.querySelector('[name="a"]').value, "19");
    click("关闭"); click("放弃未保存内容"); assert.equal(document.querySelector("dialog"), null);
    await openCollectionForm({ host: document.querySelector("main"), row: b, access: "manage", onAccepted() {}, api });
    assert.equal(document.querySelector("dialog h2").textContent, "采集项二");
    assert.equal(document.querySelector('[name="a"]'), null); assert.equal(document.querySelector('[name="b"]').value, "");
  } finally { dom.window.close(); }
});

test("选点时授权失效清空旧表单，不能沿旧字段继续提交", async () => {
  const dom = environment(), a = task("a"), b = task("b");
  try {
    await openCollectionForm({ host: document.querySelector("main"), row: a, access: "manage", onAccepted() {}, api: async (path) => {
      if (path.includes("/b/")) throw Error("页面授权已到期");
      return detail(a, [a, b]);
    } });
    selectPoint(dom, "b"); await settle();
    assert.equal(document.querySelector("form"), null);
    assert.match(document.querySelector('[role="alert"]').textContent, /授权已到期/);
    assert.equal(document.activeElement, document.querySelector('[role="alert"]'));
  } finally { dom.window.close(); }
});

test("保存期间禁切点禁关闭，验收成功后的刷新失败不会伪装成提交失败", async () => {
  const dom = environment(), a = task("a"), b = task("b"), calls = []; let finish;
  try {
    await openCollectionForm({ host: document.querySelector("main"), row: a, access: "manage", onAccepted: async () => { throw Error("refresh failed"); }, api: async (path, request) => {
      calls.push(path); return request ? new Promise((resolve) => { finish = resolve; }) : detail(a, [a, b]);
    } });
    input(dom, "a", "5"); document.querySelector('button[type="submit"]').click(); await settle();
    assert.equal(document.querySelector('[name="sampling_event"]').disabled, true);
    assert.equal(document.querySelector('[name="a"]').disabled, true);
    selectPoint(dom, "b"); click("关闭"); document.querySelector("dialog").dispatchEvent(new dom.window.Event("cancel", { cancelable: true }));
    assert.equal(calls.length, 2); assert.ok(document.querySelector("dialog").open);
    finish({ receipts: [{ submission_id: "accepted" }] }); await settle();
    assert.match(document.querySelector("dialog").textContent, /本次采集已完整验收.*数据已保存，进度刷新失败/);
    assert.equal(document.querySelector('[role="alert"]').hidden, true);
    assert.equal(document.querySelector('[name="sampling_event"]').disabled, false);
    assert.match(document.querySelector('[name="sampling_event"] option:checked').textContent, /已完成/);
  } finally { dom.window.close(); }
});

test("放弃切换确认未处理时提交原表单，旧确认按钮不能在保存中或保存后切走", async () => {
  const dom = environment(), a = task("a"), b = task("b"), calls = []; let finish;
  try {
    await openCollectionForm({ host: document.querySelector("main"), row: a, access: "manage", onAccepted() {}, api: async (path, request) => {
      calls.push([path, request]); return request ? new Promise((resolve) => { finish = resolve; }) : detail(a, [a, b]);
    } });
    input(dom, "a", "7"); selectPoint(dom, "b");
    const confirmation = document.querySelector('[aria-label="未保存的采集数据"]');
    const discard = [...confirmation.querySelectorAll("button")].find((button) => button.textContent === "放弃未保存内容");
    assert.equal(confirmation.hidden, false);
    document.querySelector('button[type="submit"]').click(); await settle();
    assert.equal(confirmation.hidden, true, "提交应撤销尚未处理的切换确认");
    discard.click(); await settle();
    assert.equal(calls.length, 2); assert.equal(calls[1][0], "/collection-calendar/a/submission");
    assert.deepEqual(calls[1][1].body.event_ids, ["a"]);
    assert.equal(document.querySelector('[name="sampling_event"]').value, "a");
    finish({ receipts: [{ submission_id: "accepted-a" }] }); await settle();
    discard.click(); await settle();
    assert.equal(calls.length, 2, "保存结束后也不能执行已撤销的旧切换");
    assert.equal(document.querySelector('[name="sampling_event"]').value, "a");
    assert.match(document.querySelector('[name="sampling_event"] option:checked').textContent, /已完成/);
  } finally { dom.window.close(); }
});

for (const mode of ["read", "completed", "not_issued", "partial"]) test(`点位切换按实时表单权限与剩余成员展示：${mode}`, async () => {
  const dom = environment(), a = task("a"), b = task("b"), done = { ...b, status: "completed", rule: { ...b.rule, indicators: [{ name: "已验收指标" }] } };
  try {
    await openCollectionForm({ host: document.querySelector("main"), row: a, access: mode === "read" ? "read" : "manage", onAccepted() {}, api: async () => detail(a, [a, b],
      mode === "completed" ? { members: [done], event_ids: [], can_submit: false } : mode === "not_issued" ? { can_submit: false } : mode === "partial" ? { members: [done, a] } : {}) });
    assert.ok(document.querySelector('[name="sampling_event"]'), "只读与已完成仍可选择查看其他点");
    assert.equal(Boolean(document.querySelector("form")), mode === "partial");
    if (mode === "partial") { assert.match(document.querySelector("dialog").textContent, /已验收：已验收指标/); assert.ok(document.querySelector('[name="a"]')); assert.equal(document.querySelector('[name="b"]'), null); }
  } finally { dom.window.close(); }
});

for (const range of [null, { start_date: "2000-01-01", end_date: "2000-01-03" }, { start_date: "2000-01-01", end_date: "2099-01-01" }]) test(`真实日期默认规则与上限：${JSON.stringify(range)}`, async () => {
  const dom = environment(), row = task("a", range ? { collection_window: range } : {});
  try {
    await openCollectionForm({ host: document.querySelector("main"), row, access: "manage", onAccepted() {}, api: async () => detail(row, undefined) });
    const date = document.querySelector('[name="observed_on"]');
    assert.equal(date.type, "date"); assert.equal(date.required, true);
    assert.equal(date.value, range?.end_date === "2000-01-03" ? "" : today);
    assert.equal(date.min, range?.start_date || today); assert.equal(date.max, range?.end_date === "2000-01-03" ? "2000-01-03" : today);
    assert.equal(document.querySelector('[name="observed_at"], [name="evidence_refs"]'), null);
    date.value = "2099-02-01"; assert.equal(date.checkValidity(), false, "未来日期不能提交");
  } finally { dom.window.close(); }
});

test("按准确四元组下载动态模板，上传不受下载选择约束并展示文件识别项", async () => {
  const dom = environment(), calls = [], bytes = new Uint8Array([1, 2]).buffer;
  const item = (code, name) => ({ item_code: code, item_version: "2", form_code: code + "-form", form_version: "3", display_name: name, pending_groups: 5, ready_groups: 4 });
  const a = item("A", "采集甲"), b = item("B", "采集乙");
  const create = URL.createObjectURL, revoke = URL.revokeObjectURL;
  URL.createObjectURL = () => "blob:test"; URL.revokeObjectURL = () => {}; dom.window.HTMLAnchorElement.prototype.click = function () {};
  try {
    const panel = collectionImport({ onAccepted() {}, api: async (path, options) => {
      calls.push([path, options]);
      if (path === "/collection-import/items") return { items: [a, b] };
      if (path.includes("group-template")) return {};
      return { tasks: 1, records: 1, blank_rows: 0, items: [a] };
    } }); document.querySelector("main").append(panel); await settle();
    const selector = panel.querySelector("select"); assert.equal(selector.options.length, 3);
    assert.match(panel.textContent, /填写实际采样日期与最终指标值，位置、人员、计划日期已带入/);
    assert.equal(panel.querySelector('button[type="submit"]').disabled, true);
    selector.value = "1"; selector.dispatchEvent(new dom.window.Event("change")); panel.querySelector('button[type="submit"]').click(); await settle();
    const downloaded = new URL(calls[1][0], "http://localhost");
    assert.deepEqual(Object.fromEntries(downloaded.searchParams), { item_code: "B", item_version: "2", form_code: "B-form", form_version: "3" });
    const file = panel.querySelector('[type="file"]'); Object.defineProperty(file, "files", { value: [{ name: "任意文件名.xlsx", size: 2, arrayBuffer: async () => bytes }] }); file.dispatchEvent(new dom.window.Event("change"));
    click("预检文件"); await settle(); assert.match(panel.textContent, /文件已识别的采集项.*采集甲/);
    assert.equal(selector.value, "1"); click("确认入库"); await settle();
    const uploaded = calls.filter(([path]) => path.includes("/groups?"));
    assert.deepEqual(uploaded.map(([path]) => path), ["/collection-import/groups?preview=true", "/collection-import/groups?preview=false"]);
    assert.equal(uploaded[0][1].binary, bytes); assert.equal(uploaded[1][1].binary, bytes);
  } finally { URL.createObjectURL = create; URL.revokeObjectURL = revoke; dom.window.close(); }
});
