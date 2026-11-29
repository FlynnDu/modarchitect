import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { datedSamples, monthDays, mountCollectionWorkspace, renderComparison } from "../modarchitect/web/designer/collection-calendar.js";
import { collectionImport } from "../modarchitect/web/designer/collection-import.js";
import { fieldLimits, groupedCalendarEvents, openCollectionForm } from "../modarchitect/web/designer/collection-form-dialog.js";

test("日历按服务端采集组归并，全部测量成员完成才显示完成", () => {
  const grouped = groupedCalendarEvents([{ event_id: "a", collection_group_id: "g", status: "completed" }, { event_id: "b", collection_group_id: "g", status: "pending" }, { event_id: "c", status: "completed" }]);
  assert.equal(grouped.length, 2); assert.equal(grouped[0].status, "pending"); assert.equal(grouped[0].members.length, 2);
  assert.equal(groupedCalendarEvents([{ collection_group_id: "g", status: "pending" }, { collection_group_id: "g", status: "not_applicable" }])[0].status, "pending");
  assert.match(fieldLimits({ type: "number", minimum: 0, maximum: 1 }), /≥ 0，≤ 1/);
  assert.match(fieldLimits({ type: "number", exclusiveMinimum: 0 }), /> 0/);
});

test("配置摘要相同不代表同一次采集，跨日、时刻和对象的预览成员分别保留", () => {
  const common = { kind: "automatic", spec_sha256: "same-rule-and-object", indicators: [] };
  const rows = [
    { ...common, business_date: "2026-08-27", scheduled_at: "2026-08-28T02:00:00+08:00" },
    { ...common, business_date: "2026-08-28", scheduled_at: "2026-08-29T02:00:00+08:00" },
    { ...common, business_date: "2026-08-28", scheduled_at: "2026-08-29T03:00:00+08:00" },
    { ...common, business_date: "2026-08-28", scheduled_at: "2026-08-29T03:00:00+08:00", field_ref: "another-field" },
  ];
  const grouped = groupedCalendarEvents(rows);
  assert.equal(grouped.length, rows.length);
  assert.deepEqual(grouped.map((row) => row.members), rows.map((row) => [row]));
  const events = rows.slice(0, 2).map((row, index) => ({ ...row, event_id: "event-" + index }));
  assert.equal(groupedCalendarEvents(events).length, 2);
});

test("联合录入弹框展示指标、推算阶段和限制，失败保留输入且不再选择周期", async () => {
  const dom = new JSDOM('<button id="trigger">采集任务</button><main></main>'), previous = globalThis.document; globalThis.document = dom.window.document;
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  dom.window.HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new dom.window.Event("close")); };
  try {
    const trigger = document.querySelector("#trigger"); trigger.focus();
    const definition = { name: "冠层覆盖度", unit: "fraction", schema: { type: "number", minimum: 0, maximum: 1 } };
    const detail = { entry_format: "indicator_results_v1", can_submit: true, event_ids: ["a", "b"], members: [{ status: "pending" }], planned_growth_stage: { sowing_date: "2026-08-27", stages: [{ name: "块茎形成期", start_date: "2026-10-11", end_date: "2026-10-17", duration_days: 7 }] },
      form: { indicators: [{ name: "冠层覆盖度", field_code: "cover", unit: "fraction", requirement: { method: { evidence_required: true } } }, { name: "块茎干物质", field_code: "dm", unit: "kg_ha", requirement: { method: { evidence_required: true } } }], fields: { cover: definition, dm: { name: "块茎干物质", unit: "kg_ha", schema: { type: "number", minimum: 0 }, guidance: "参考换算：鲜重 × 干物质比例 ÷ 面积 × 10000" } }, calculations: {}, validation_rules: [] } };
    const calls = [];
    await openCollectionForm({ host: document.querySelector("main"), access: "manage", row: { event_id: "a", business_date: "2026-10-11", field_ref: "地块", point_ref: "P01", collector_ref: "448", rule: { display_name: "马铃薯植株与块茎干物质", local_time: "09:00" } },
      api: async (url, options) => { calls.push([url, options]); if (options) throw Error("范围校验未通过"); return detail; }, onAccepted: () => assert.fail("错误不得验收") });
    const dialog = document.querySelector("dialog"); assert.ok(dialog.open); assert.equal(dialog.querySelectorAll("select").length, 0);
    assert.match(dialog.textContent, /块茎形成期/); assert.match(dialog.textContent, /2026-10-11 至 2026-10-17/); assert.match(dialog.textContent, /2026-08-27/);
    assert.match(dialog.textContent, /≥ 0，≤ 1/); assert.ok(dialog.querySelector('[name="dm"]')); assert.equal(dialog.querySelector('[name="evidence_refs"]').required, false); assert.equal(dialog.querySelector('[name="area"]'), null);
    for (const [name, value] of [["cover", ".4"], ["dm", "5000"]]) dialog.querySelector('[name="'+name+'"]').value = value;
    const form = dialog.querySelector("form"); form.dispatchEvent(new dom.window.Event("input", { bubbles: true }));
    assert.match(dialog.querySelector("details").textContent, /参考换算/); assert.equal(dialog.querySelector("output"), null);
    form.dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true })); await new Promise(r => setImmediate(r));
    assert.equal(dialog.querySelector('[name="cover"]').value, ".4"); assert.match(dialog.querySelector('[role="alert"]').textContent, /范围校验/);
    assert.deepEqual(calls[1][1].body.event_ids, ["a", "b"]); assert.deepEqual(calls[1][1].body.observations[0].measurements.dm, { value: 5000, unit: "kg_ha" }); assert.deepEqual(calls[1][1].body.observations[0].evidence_refs, []); assert.equal(calls[1][1].body.entry_format, "indicator_results_v1");
    dialog.close(); assert.equal(document.activeElement, trigger);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("历史补录不要求重新选择采集项和日期", () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const panel = collectionImport({ api: async () => {}, onAccepted: () => {} });
    assert.equal(panel.querySelectorAll('select,input[type="date"]').length, 0);
    assert.match(panel.textContent, /自动整理截至今天/); assert.match(panel.textContent, /日期、位置、人员与生长阶段已带入/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("Excel补录预检不写入、改变文件使确认失效、确认沿相同文件入库", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = [], accepted = [], bytes = new Uint8Array([1, 2]).buffer;
    const panel = collectionImport({ rules: [{ rule_code: "one", display_name: "人工指标" }], start: "2025-04-01", end: "2025-04-03",
      api: async (path, options) => { calls.push([path, options]); return { tasks: 2, records: 3, blank_rows: 1 }; }, onAccepted: async (result) => accepted.push(result) });
    document.querySelector("main").append(panel);
    const file = panel.querySelector('[type="file"]'), buttons = [...panel.querySelectorAll("button")], preview = buttons.find((el) => el.textContent === "预检文件"), commit = buttons.find((el) => el.textContent === "确认入库");
    Object.defineProperty(file, "files", { value: [{ name: "观测.xlsx", size: 2, arrayBuffer: async () => bytes }] });
    const settle = () => new Promise((resolve) => setImmediate(resolve));
    file.dispatchEvent(new dom.window.Event("change")); assert.equal(commit.disabled, true);
    preview.click(); await settle(); assert.equal(commit.disabled, false); assert.match(panel.textContent, /尚未入库/); assert.equal(accepted.length, 0);
    file.dispatchEvent(new dom.window.Event("change")); assert.equal(commit.disabled, true);
    preview.click(); await settle(); commit.click(); await settle();
    assert.equal(accepted.length, 1); assert.equal(calls.length, 3); assert.match(calls[0][0], /preview=true/); assert.match(calls[2][0], /preview=false/); assert.equal(calls[2][1].binary, bytes); assert.equal(commit.disabled, true);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("Excel错误有可聚焦提示且不能确认，失败不会显示导入成功", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const panel = collectionImport({ rules: [{ rule_code: "one", display_name: "人工指标" }], start: "2025-04-01", end: "2025-04-03",
      api: async () => { throw Error("Excel第4行：缺少冠层覆盖度"); }, onAccepted: () => assert.fail("不能入库") });
    document.querySelector("main").append(panel);
    const file = panel.querySelector('[type="file"]'); Object.defineProperty(file, "files", { value: [{ name: "数据.xlsx", size: 1, arrayBuffer: async () => new ArrayBuffer(1) }] }); file.dispatchEvent(new dom.window.Event("change"));
    [...panel.querySelectorAll("button")].find((el) => el.textContent === "预检文件").click(); await new Promise((resolve) => setImmediate(resolve));
    assert.match(panel.querySelector(".error").textContent, /第4行/); assert.equal(document.activeElement, panel.querySelector(".error"));
    assert.equal([...panel.querySelectorAll("button")].find((el) => el.textContent === "确认入库").disabled, true);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("训练日历初次显示最新记录，独立切换月份且不触发业务写入", async () => {
  const dom = new JSDOM('<h1 id="study-name"></h1><p id="study-period"></p><main></main>'), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = [], host = document.querySelector("main");
    await mountCollectionWorkspace({ host, view: "training", access: "read", api: async (path) => {
      calls.push(path); assert.equal(path, "/training");
      return { name: "苏沁研究", observation_start: "2027-03-15", observation_end: "2027-05-25", application: { settings_json: { daily_training_time: "08:00" } }, training: { status: "collecting_data" }, daily_training: [
        { scheduled_date: "2026-12-01", training_json: { status: "collecting_data", message: "十二月等待" } },
        { scheduled_date: "2026-11-28", training_json: { status: "collecting_data", message: "十一月等待" } }
      ] };
    } });
    const picker = () => host.querySelector('[aria-label="训练记录月份"]');
    const click = (name) => [...host.querySelectorAll("button")].find((el) => el.textContent === name).click();
    assert.equal(picker().value, "2026-12"); assert.match(host.textContent, /十二月等待/);
    click("下个月"); assert.equal(picker().value, "2027-01"); assert.equal(host.querySelectorAll(".calendar-event").length, 0);
    click("上个月"); assert.equal(picker().value, "2026-12");
    picker().value = "2026-11"; picker().dispatchEvent(new dom.window.Event("change"));
    assert.match(host.textContent, /十一月等待/);
    assert.deepEqual(calls, ["/training"]);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("破坏性取样按日期保留实际样本，不默认为跨日同一样本", () => {
  assert.deepEqual(datedSamples("2026-11-01=a,b\n2026-11-03=c，d"), { "2026-11-01": ["a", "b"], "2026-11-03": ["c", "d"] });
  assert.throws(() => datedSamples("2026-11-01=a\n2026-11-01=b"));
  assert.throws(() => datedSamples(""));
});

test("日历保留月边界和完整周，不依赖本机时区", () => {
  const days = monthDays("2026-11"); assert.equal(days.length % 7, 0); assert.equal(days.filter((day) => day.inMonth).length, 30);
  assert.equal(days[0].day, "2026-11-01"); assert.equal(days.at(-1).day, "2026-12-05");
  assert.equal(monthDays("2028-02").filter((day) => day.inMonth).length, 29);
});

test("实测、拟合、留出分别呈现，不合并同地块的不同采样区域", () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const object = { field_ref: "A", crop_code: "maize", season_ref: "2026" }, sample = (point) => ({ kind: "point", point_ref: point, sample_ref: point, variety_no: "m1" });
    const row = (point, day, value) => ({ object, sample: sample(point), business_date: day, values: { lai: value } });
    const columns = [{ code: "lai", name: "叶面积指数", unit: "m2_m2", value_kind: "observed" }];
    const observed = { columns, rows: [row("p1", "2026-11-01", 1), row("p1", "2026-11-02", 2), row("p2", "2026-11-01", 80)] };
    const diagnostics = { model: { training_cutoff: "2026-11-01", fitted_values: { columns, rows: [row("p1", "2026-11-01", 1.1), row("p2", "2026-11-01", 79)] }, holdout_values: { columns, rows: [row("p1", "2026-11-02", 2.2)] } } };
    const host = document.querySelector("main"); renderComparison(host, observed, diagnostics);
    assert.equal(host.querySelectorAll("circle").length, 4); assert.match(host.textContent, /训练拟合 · 1 条/); assert.match(host.textContent, /留出预测 · 1 条/);
    const scope = host.querySelector('[aria-label="比较地块与采样单元"]'); scope.selectedIndex = 1; scope.dispatchEvent(new dom.window.Event("change"));
    assert.equal(host.querySelectorAll("circle").length, 2); assert.match(host.textContent, /留出预测 · 0 条/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("实际执行日归入日历，分页全部读取，外部名称不会插入 HTML", async () => {
  const dom = new JSDOM('<h1 id="study-name"></h1><p id="study-period"></p><main></main>'), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const requests = [], event = { event_id: "e", kind: "automatic", calendar_date: "2026-11-02", business_date: "2026-11-01", scheduled_at: "2026-11-02T01:00:00Z", status: "planned", object: { field_ref: "A" }, rule: { display_name: "<img src=x onerror=alert(1)>" } };
    const api = async (path) => { requests.push(path); if (path === "/training") return { name: "玉米研究", observation_start: "2026-11-01", observation_end: "2026-11-30", application: { settings_json: { occurrence_count: 1 } }, training: { status: "insufficient_data" } }; if (path === "/collection-application/requirements") return { manual_rules: [], automatic_rules: [], objects: [], sampling_points: [] }; if (path === "/collection-scheduler") return { status: "unavailable", message: "海豚时钟待配置" }; if (path.includes("collection-calendar?")) return path.includes("offset=0") ? { items: [event], next_offset: 200 } : { items: [], next_offset: null }; throw new Error("Unexpected API " + path); };
    const host = document.querySelector("main"); await mountCollectionWorkspace({ host, api });
    assert.equal(requests.filter((path) => path.includes("collection-calendar?")).length, 2); assert.equal(host.querySelectorAll("img").length, 0);
    const card = host.querySelector(".calendar-event"); assert.equal(card.closest(".calendar-day").querySelector(".day-number").textContent, "2");
    assert.match(host.textContent, /数据不足，尚未开始训练/); assert.match(host.textContent, /海豚时钟待配置/); assert.equal(host.querySelector('button.primary'), null);
  } finally { globalThis.document = previous; dom.window.close(); }
});
