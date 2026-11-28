import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { JSDOM } from "jsdom";
import { mountCollectionLocations } from "../modarchitect/web/designer/collection-locations.js";
import { renderPlanList } from "../modarchitect/web/designer/portal-page.js";
import { mountApplication } from "../modarchitect/web/designer/application-page.js";
import { mountCollectionWorkspace } from "../modarchitect/web/designer/collection-calendar.js";
import { shell } from "../modarchitect/web/designer/portal.js";
import { bindingForm } from "../modarchitect/web/designer/collection-bindings.js";
import { mountTaskPreview } from "../modarchitect/web/designer/collection-task-preview.js";

function environment() {
  const dom = new JSDOM('<h1 id="study-name"></h1><p id="study-period"></p><main></main>', { url: "http://localhost/designer/" });
  const previous = Object.fromEntries(["document", "location", "history", "sessionStorage"].map((key) => [key, globalThis[key]]));
  for (const key of Object.keys(previous)) globalThis[key] = dom.window[key];
  return { host: document.querySelector("main"), dom, close() { for (const [key, value] of Object.entries(previous)) globalThis[key] = value; dom.window.close(); } };
}
const tick = async () => { await new Promise(setImmediate); await new Promise(setImmediate); };
const click = (host, text) => [...host.querySelectorAll("button")].find((button) => button.textContent === text).click();
const submit = (dom, form) => form.dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true }));

test("我的研究名称在标题与导航保持一致", () => {
  const env = environment();
  try { const root = document.createElement("div"); root.id = "portal-root"; document.body.append(root); shell({ title: "我的研究", active: "plans" });
    assert.equal(document.querySelector("#portal-root h1").textContent, "我的研究");
    assert.equal(document.querySelector('nav [aria-current="page"]').textContent, "我的研究");
    assert.equal(document.querySelector('nav a[href$="applications.html"]').textContent, "实施研究");
  } finally { env.close(); }
});

test("方案列表实际搜索、作物与状态筛选、分页，草稿与正式版分别操作", () => {
  const env = environment();
  try {
    const rows = Array.from({ length: 24 }, (_, index) => ({ design_id: "design-" + index, name: index === 0 ? '<img src=x onerror="alert(1)">' : "研究" + index, question: "研究问题", crop_code: index % 2 ? "maize" : "potato", draft_state: index % 3 ? "draft" : "published", version_name: "版本" + index, responsible_user_id: "负责人" + index, published_version_id: index % 3 ? null : "version-" + index, updated_at: "2026-11-27T08:00:00Z" }));
    renderPlanList(env.host, rows, { pageSize: 10 });
    assert.equal(env.host.querySelectorAll("tbody tr").length, 10);
    assert.equal(env.host.querySelector("img"), null);
    assert.equal(env.host.querySelector(".plan-name").textContent, rows[0].name);
    assert.match(env.host.querySelector('a[href*="apply.html"]').href, /design=design-0$/);
    click(env.host, "下一页");
    assert.equal(env.host.querySelector(".plan-name").textContent, "研究10");
    const search = env.host.querySelector('[type="search"]'); search.value = "负责人23"; search.dispatchEvent(new env.dom.window.Event("input"));
    assert.equal(env.host.querySelectorAll("tbody tr").length, 1);
    assert.equal(env.host.querySelector('a[href*="apply.html"]'), null);
    search.value = ""; search.dispatchEvent(new env.dom.window.Event("input"));
    const [status, crop] = env.host.querySelectorAll("select"); status.value = "published"; status.dispatchEvent(new env.dom.window.Event("change")); crop.value = "potato"; crop.dispatchEvent(new env.dom.window.Event("change"));
    assert.equal(env.host.querySelectorAll("tbody tr").length, 4);
    assert.equal(env.host.querySelectorAll('a[href*="apply.html"]').length, 4);
  } finally { env.close(); }
});

test("页面职责分离：列表、模板、创建、实施、日历、训练均有独立入口", async () => {
  const directory = new URL("../modarchitect/web/designer/", import.meta.url);
  for (const [file, page] of [["index.html", "plans"], ["templates.html", "templates"], ["applications.html", "applications"], ["apply.html", "apply"], ["calendar.html", "calendar"], ["training.html", "training"]]) {
    const html = await readFile(new URL(file, directory), "utf8"), dom = new JSDOM(html);
    assert.equal(dom.window.document.body.dataset.page, page);
    assert.equal(dom.window.document.querySelector("#wizard-configure"), null);
    assert.equal(dom.window.document.querySelector("#research-runtime"), null);
    dom.window.close();
  }
  const dom = new JSDOM(await readFile(new URL("create.html", directory), "utf8"));
  const doc = dom.window.document;
  assert.equal(doc.querySelector("#study-template-list, #saved-studies, #nav-data"), null);
  assert.equal(doc.getElementById("research-runtime").hidden, true);
  for (const path of ["./", "./templates.html", "./applications.html", "./calendar.html"]) assert.ok(doc.querySelector('.app-sidebar a[href="' + path + '"]'));
  dom.window.close();
});

test("实施逐地必选采样区域，品种人员来自业务授权，超时后重放原请求键", async () => {
  const env = environment(), calls = [];
  try {
    const geometry = { type: "Polygon", coordinates: [[[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]]] }, object = { field_ref: "field-a", crop_code: "potato", season_ref: "season" };
    const source = { design_version_id: "version", version_name: "春季研究", requires_sampling_points: true, collection: { categories: [], unresolved: [] }, definition: { name: "马铃薯研究", crop_code: "potato", purpose: "train", variables: [{ role: "target", name: "块茎干物质", unit: "kg_ha" }], collection_requirements: [], collection_plan: [{ execution_window: { start_date: "2026-11-01", end_date: "2026-11-20" } }] } };
    const assignment = { ...object, variety_no: "TW001", collectors: [{ ref: "alice", name: "授权人员" }] };
    const access = { authorized: true, evidence_kind: "engineering_simulation", selection: { geometry, season_start: "2026-11-01", season_end: "2026-11-30" } };
    let attempts = 0;
    const request = async (path, options = {}) => {
      calls.push({ path, ...options });
      if (path.endsWith("field-selections")) return { candidates: [{ field_name: "实际授权地块", geometry, sampling_geometries: { p: { type: "Point", coordinates: [1.5, 1.5] } }, context: { season_start: "2026-11-01", season_end: "2026-11-30", units: [{ ...object, unit_ref: "field-a" }, { ...object, unit_ref: "p" }] } }] };
      if (path.endsWith("preview")) return { objects: [{ object }], sampling_points: [{ object, point_ref: "p" }], manual_rules: [{ rule_code: "manual", display_name: "人工采集", window_start: "2026-11-01", window_end: "2026-11-20", unit_kind: "point", interval_days: 1, local_time: "09:00" }], automatic_rules: [], field_assignments: [assignment] };
      if (path.endsWith("activate")) { if (++attempts === 1) { const exc = Error("结果尚未确认"); exc.status = 503; throw exc; } return { study: { study_id: "actual-study", objects: [object], sampling_points: [{ point_ref: "p" }] }, application: { settings_json: { occurrence_count: 20 } } }; }
      throw Error("Unexpected " + path);
    };
    const navigations = [];
    const mounted = await mountApplication(env.host, { designId: "design", source, access, workspace: "workspace", request, navigate: async (...args) => navigations.push(args) });
    click(env.host, "读取授权地块"); await tick();
    const [field, point] = env.host.querySelectorAll('.selection-card input[type="checkbox"]'); field.checked = true; field.dispatchEvent(new env.dom.window.Event("change"));
    submit(env.dom, mounted.form); await tick();
    assert.match(mounted.error.textContent, /至少一个具体采样区域/);
    assert.equal(calls.filter((row) => row.path.endsWith("preview")).length, 0);
    point.checked = true; point.dispatchEvent(new env.dom.window.Event("change")); submit(env.dom, mounted.form); await tick();
    assert.equal(mounted.panel.hidden, true);
    const confirm = env.host.querySelector(".binding-section form");
    assert.equal(confirm.querySelector('input[readonly]').value, "TW001");
    assert.deepEqual([...confirm.querySelectorAll("select option")].map((row) => row.value), ["", "alice"]);
    submit(env.dom, confirm); await tick(); assert.match(mounted.error.textContent, /尚未确认/);
    assert.equal(sessionStorage.length, 1);
    submit(env.dom, confirm); await tick();
    const activations = calls.filter((row) => row.path.endsWith("activate"));
    assert.equal(activations.length, 2); assert.equal(activations[0].key, activations[1].key); assert.deepEqual(activations[0].body, activations[1].body);
    assert.equal(sessionStorage.length, 0); assert.match(env.host.textContent, /共 20 项日历安排/);
    click(env.host, "进入采集日历"); await tick(); assert.deepEqual(navigations, [["actual-study", "calendar"]]);
  } finally { env.close(); }
});

test("采集日历不载入训练数据；训练页不载入日历和下达配置", async () => {
  const env = environment();
  try {
    for (const view of ["calendar", "training"]) {
      const calls = [], dashboard = { name: "独立页面研究", observation_start: "2026-11-01", observation_end: "2026-11-20", purpose: "train", application: { settings_json: {} }, training: { status: "insufficient_data" } };
      await mountCollectionWorkspace({ host: env.host, view, api: async (path) => { calls.push(path); if (path === "/collection-summary" || path === "/training") return dashboard; if (path === "/collection-application/requirements") return { manual_rules: [], automatic_rules: [], objects: [], sampling_points: [] }; if (path.startsWith("/collection-calendar?")) return { items: [], next_offset: null }; throw Error(path); } });
      if (view === "calendar") { assert.ok(env.host.querySelector(".calendar-grid")); assert.doesNotMatch(env.host.textContent, /模型训练与表现/); assert.equal(calls.includes("/training"), false); }
      else { assert.equal(env.host.querySelector(".calendar-grid"), null); assert.match(env.host.textContent, /模型训练与表现/); assert.equal(calls.some((path) => path.includes("collection-")), false); }
    }
  } finally { env.close(); }
});

test("破坏性取样日期格式错误时留在表单显示错误，不发起下达", async () => {
  const env = environment();
  try {
    const object = { field_ref: "a", crop_code: "potato", season_ref: "s" }; let submissions = 0;
    const form = bindingForm({ objects: [{ object }], sampling_points: [{ object, point_ref: "p" }], manual_rules: [{ rule_code: "r", display_name: "样方", unit_kind: "quadrat", window_start: "2026-11-01", window_end: "2026-11-20", interval_days: 1, local_time: "09:00" }], automatic_rules: [], field_assignments: [{ field_ref: "a", variety_no: "v", collectors: [{ ref: "user", name: "人员" }] }] }, "train", () => { submissions++; }); env.host.append(form);
    const byDate = form.querySelector('input[type="checkbox"]'); byDate.checked = true; byDate.dispatchEvent(new env.dom.window.Event("change")); form.querySelector("textarea").value = "错误日期=样方1";
    submit(env.dom, form); await tick();
    assert.equal(submissions, 0); assert.match(form.querySelector('[role="alert"]').textContent, /YYYY-MM-DD/);
    assert.equal(document.activeElement, form.querySelector('[role="alert"]'));
  } finally { env.close(); }
});

for (const mode of ["local_simulation", "workspace_direct"]) test(mode + " 实施逐点人员与任务预览确认后才下达，研究保持作物范围", async () => {
  const env = environment(), calls = [];
  try {
    const source = { design_version_id: "v", version_name: "1.0", collection: { categories: [{ items: [{ item_code: "manual", item_version: "1", display_name: "人工", indicators: [], requires_sampling_points: true, is_automatic: false }] }], unresolved: [] }, definition: { name: "玉米研究", crop_code: "maize", purpose: "train", variables: [], collection_requirements: [], collection_plan: [{ item_code: "manual", item_version: "1", collector_ref: "plan-owner", interval_days: 3, local_time: "09:00", execution_window: { start_date: "2026-11-01", end_date: "2026-11-20" } }] } };
    const object = { field_ref: "actual-field", crop_code: "maize", season_ref: "actual-season" }, checksum = "a".repeat(64);
    const request = async (path, options) => { calls.push({ path, ...options });
      if (path.endsWith("/collection-preview")) return { preview_sha256: checksum, total: 7, manual_count: 7, automatic_count: 0, offset: 0, limit: 200, has_more: false, items: Array.from({ length: 7 }, (_, index) => { const day = new Date(Date.UTC(2026, 10, 1 + index * 3)).toISOString().slice(0, 10); return { kind: "manual", display_name: "人工", point_name: "业务样方点一", point_ref: "P01", collector_ref: "chosen-person", business_date: day, scheduled_at: day + "T09:00:00+08:00" }; }) };
      if (path.endsWith("/preview")) return { business_binding: options.body, collection_locations: options.body.collection_locations, observation_start: "2026-11-01", observation_end: "2026-11-20", objects: [{ object }], sampling_points: [{ point_ref: "P01", object }], manual_rules: [{ rule_code: "r", item_code: "manual", item_version: "1", unit_kind: "point", display_name: "人工", window_start: "2026-11-01", window_end: "2026-11-20", interval_days: 3, local_time: "09:00" }], automatic_rules: [] };
      if (path.endsWith("activate")) return { study: { study_id: "applied" }, application: { settings_json: { occurrence_count: 7 } } };
      throw Error(path);
    };
    source.implementation_defaults = { name: "此前提交的地块", provider_name: "provided-company", company_id: 2003, site_id: 19618, entity_id: 1, entity_info_id: 0, crop_variety_no: "provided-variety", sowing_date: "2026-11-01", harvest_date: "2027-05-27", geometry: { type: "Polygon", coordinates: [[[116,39],[116.01,39],[116.01,39.01],[116,39.01],[116,39]]] }, sampling_points: [{ point_ref: "P01", name: "此前提交的采集点", geometry: { type: "Polygon", coordinates: [[[116.001,39.001],[116.002,39.001],[116.002,39.002],[116.001,39.001]]] } }], collection_locations: [{ item_code: "manual", item_version: "1", point_refs: ["P01"] }] };
    const mounted = await mountApplication(env.host, { designId: "design", access: { authorized: true, mode }, source, workspace: "own", request });
    assert.equal(env.host.querySelector('[name=name]').value, "此前提交的地块");
    assert.equal(env.host.querySelector('[name=entity_info_id]').value, "0");
    assert.equal(env.host.querySelector('[name=crop_variety_no]').value, "provided-variety");
    assert.equal(env.host.querySelector('.sampling-location-row [name=point_name]').value, "此前提交的采集点");
    assert.equal(env.host.querySelector('.sampling-location-row [name=collector_ref]').value, "plan-owner");
    assert.equal(JSON.parse(env.host.querySelector('.sampling-location-row textarea').value).type, "Polygon");
    assert.match(env.host.textContent, /研究作物：maize/);
    const season = env.host.querySelector("[data-field-season]");
    for (const name of ["site_id", "crop_variety_no", "sowing_date", "harvest_date"]) assert.ok(season.querySelector('[name="' + name + '"]'));
    assert.doesNotMatch(env.host.textContent, /采样位置库|GeoJSON 数组/);
    if (mode === "local_simulation") { click(env.host, "填入模拟业务请求"); await tick(); }
    else { assert.doesNotMatch(env.host.textContent, /本地模拟|模拟预览|填入模拟业务请求|尚未获得业务端/); }
    const row = env.host.querySelector(".sampling-location-row");
    assert.equal(row.querySelector('[name=collector_ref]').value, "plan-owner");
    row.querySelector('[name=collector_ref]').value = "chosen-person";
    season.querySelector('[name=crop_variety_no]').value = "BUSINESS-TW001";
    submit(env.dom, mounted.form); await tick();
    const preview = calls[0].body;
    assert.equal(preview.design_id, "design"); assert.equal(preview.crop_variety_no, "BUSINESS-TW001");
    assert.equal(preview.sampling_points[0].point_ref, "P01");
    assert.deepEqual(preview.collection_locations[0].collectors, [{ point_ref: "P01", collector_ref: "chosen-person" }]);
    const form = env.host.querySelector(".binding-section form");
    assert.equal([...form.querySelectorAll("input[readonly]")].at(-1).value, "chosen-person");
    submit(env.dom, form); await tick();
    assert.equal(calls.length, 2); assert.match(env.host.textContent, /采集任务预览/);
    assert.match(env.host.querySelector(".task-preview .calendar-grid").textContent, /chosen-person/);
    assert.equal(env.host.querySelector(".task-preview table"), null);
    assert.ok(calls.every((row) => !row.path.endsWith("activate")));
    click(env.host.querySelector(".task-preview"), "确认下达采集任务"); await tick();
    assert.equal(calls[2].body.preview_sha256, checksum);
    assert.match(env.host.textContent, /业务信息和几何已保存，共 7 项/);
  } finally { env.close(); }
});

test("任务月历读全分页、按实际执行日跨月排列，可筛选并打开详情", async () => {
  const env = environment();
  try {
    const task = (kind, day, name) => ({ kind, display_name: name, point_ref: kind === "manual" ? "P01" : null, point_name: "样方一", collector_ref: kind === "manual" ? "worker-01" : null, business_date: "2027-01-31", scheduled_at: day, indicators: [{ name: "冠层覆盖度", unit: "fraction" }] });
    const data = { preview_sha256: "confirmed", total: 3, manual_count: 2, automatic_count: 1, offset: 0, limit: 2, has_more: true, items: [task("manual", "2027-01-31T09:00:00+08:00", "人工一"), task("manual", "2027-01-31T10:00:00+08:00", "人工二")] };
    const calls = [], confirmations = [];
    await mountTaskPreview(env.host, { data, payload: { study: {} }, url: "/preview", request: async (url) => { calls.push(url); return { ...data, offset: 2, has_more: false, items: [task("automatic", "2027-01-31T22:00:00Z", "自动气象")] }; }, onBack() {}, onConfirm: (sha) => confirmations.push(sha) });
    assert.deepEqual(calls, ["/preview?offset=2&limit=1000"]);
    assert.equal(env.host.querySelector("table"), null);
    assert.equal(env.host.querySelector('[data-date="2027-01-31"]').querySelectorAll(".calendar-event.manual").length, 2);
    click(env.host, "下个月");
    assert.equal(env.host.querySelector('input[type=month]').value, "2027-02");
    const automatic = env.host.querySelector('[data-date="2027-02-01"] .calendar-event.automatic'); assert.ok(automatic); automatic.click();
    assert.match(env.host.querySelector(".preview-task-detail").textContent, /观测业务日2027-01-31/);
    assert.match(env.host.querySelector(".preview-task-detail").textContent, /冠层覆盖度/);
    const filter = env.host.querySelector('[name=preview_automatic]'); filter.checked = false; filter.dispatchEvent(new env.dom.window.Event("change"));
    assert.equal(env.host.querySelector(".calendar-event.automatic"), null);
    assert.deepEqual(confirmations, []); click(env.host, "确认下达采集任务"); assert.deepEqual(confirmations, ["confirmed"]);
  } finally { env.close(); }
});

test("任务预览后页摘要变化或任务不完整时不开放下达", async () => {
  const env = environment();
  try {
    const data = { preview_sha256: "old", total: 2, offset: 0, limit: 1, has_more: true, items: [{}] };
    await assert.rejects(mountTaskPreview(env.host, { data, payload: {}, url: "/preview", request: async () => ({ ...data, preview_sha256: "changed", offset: 1, has_more: false }) }), /预览内容已变化/);
    assert.equal(env.host.querySelector(".task-preview"), null);
    await assert.rejects(mountTaskPreview(env.host, { data: { ...data, has_more: false }, payload: {} }), /尚未完整/);
    assert.equal(env.host.querySelector(".task-preview"), null);
  } finally { env.close(); }
});

test("实施预览按业务日展示完整行和缺项，任务筛选不改变覆盖统计", async () => {
  const env = environment();
  try {
    const data = { preview_sha256: "coverage", total: 1, manual_count: 0, automatic_count: 1, offset: 0, has_more: false,
      items: [{ kind: "automatic", display_name: "天气", business_date: "2027-01-31", scheduled_at: "2027-02-01T06:00:00+08:00", indicators: [] }],
      model_data_coverage: { status: "gaps", planned_rows: 2, complete_rows: 1, incomplete_rows: 1, unscheduled_indicators: [],
        indicators: [{ code: "rain", name: "<img src=x onerror=alert(1)>" }],
        days: [{ business_date: "2027-01-31", planned_rows: 2, complete_rows: 1, incomplete_rows: 1, missing: [{ variable_code: "rain", rows: 1 }] }] } };
    await mountTaskPreview(env.host, { data, payload: {}, onBack() {}, onConfirm() {} });
    const text = env.host.querySelector(".coverage-summary").textContent;
    assert.match(text, /预计观测行2 条预计可配对1 条缺少所需指标1 条/);
    assert.match(text, /当前训练流程会等待补齐/);
    click(env.host, "数据覆盖日历");
    assert.equal(env.host.querySelector('input[type=month]').value, "2027-01");
    env.host.querySelector('[data-date="2027-01-31"] .coverage-event').click();
    assert.match(env.host.querySelector(".preview-task-detail").textContent, /1 条观测缺少对应记录/);
    assert.equal(env.host.querySelector("img"), null);
    click(env.host, "任务执行日历");
    const filter = env.host.querySelector('[name=preview_automatic]'); filter.checked = false; filter.dispatchEvent(new env.dom.window.Event("change"));
    assert.equal(env.host.querySelector(".coverage-summary").textContent, text);
    assert.equal(env.host.querySelector("table"), null);
  } finally { env.close(); }
});

test("统一采集点默认值用于不同方案当前采集项，不复制旧采集项或补造人员", () => {
  const env = environment();
  try {
    const items = [
      { item_code: "new-crop-a", item_version: "2", display_name: "新作物采集一", requires_sampling_points: true, is_automatic: false, indicators: [] },
      { item_code: "new-crop-b", item_version: "3", display_name: "新作物采集二", requires_sampling_points: true, is_automatic: false, indicators: [] },
      { item_code: "weather", item_version: "4", display_name: "气象", requires_sampling_points: false, is_automatic: true, indicators: [] }
    ];
    const mounted = mountCollectionLocations(env.host, items, { settings: [{ item_code: "new-crop-a", item_version: "2", collector_ref: "current-plan-person" }] });
    const geometry = { type: "Polygon", coordinates: [[[116,39],[116.001,39],[116.001,39.001],[116,39]]] };
    mounted.setValue({ sampling_points: [{ point_ref: "P01", name: "统一默认采集点", geometry }] });
    const rows = env.host.querySelectorAll(".sampling-location-row"); assert.equal(rows.length, 2);
    assert.equal(rows[0].querySelector('[name=collector_ref]').value, "current-plan-person");
    assert.equal(rows[1].querySelector('[name=collector_ref]').value, "");
    assert.deepEqual(JSON.parse(rows[1].querySelector("textarea").value), geometry);
    rows[1].querySelector('[name=collector_ref]').value = "chosen-person";
    const payload = mounted.value();
    assert.equal(payload.sampling_points.length, 1);
    assert.deepEqual(payload.collection_locations.map((row) => [row.item_code, row.item_version, row.point_refs]), [["new-crop-a", "2", ["P01"]], ["new-crop-b", "3", ["P01"]], ["weather", "4", []]]);
  } finally { env.close(); }
});

test("动态接入行默认计划人员，可逐点改派；共享几何不混同不同采集项人员", () => {
  const env = environment();
  try {
    const items = ["a", "b", "weather"].map((code) => ({ item_code: code, item_version: "1", display_name: code, indicators: [], requires_sampling_points: code !== "weather", is_automatic: code === "weather" }));
    const editor = mountCollectionLocations(env.host, items, { settings: [{ item_code: "a", item_version: "1", collector_ref: "planned-person" }] });
    const card = (code) => env.host.querySelector('[data-collection-item="' + code + '"]');
    assert.throws(() => editor.value(), /至少接入一个采集点/);
    const add = (code, ref, name, geometry, person) => {
      click(card(code), "添加采集点"); const row = [...card(code).querySelectorAll(".sampling-location-row")].at(-1);
      row.querySelector('[name=point_ref]').value = ref; row.querySelector('[name=point_name]').value = name;
      row.querySelector('[name=point_geometry]').value = JSON.stringify(geometry);
      if (person) row.querySelector('[name=collector_ref]').value = person;
      return row;
    };
    const point = { type: "Point", coordinates: [116.001,39.001] };
    const first = add("a", "BUSINESS-101", "业务样方一", point);
    assert.equal(first.querySelector('[name=collector_ref]').value, "planned-person");
    const second = add("b", "BUSINESS-101", "业务样方一", point, "other-person");
    const payload = editor.value();
    assert.equal(payload.sampling_points.length, 1);
    assert.deepEqual(payload.collection_locations[0].collectors, [{ point_ref: "BUSINESS-101", collector_ref: "planned-person" }]);
    assert.deepEqual(payload.collection_locations[1].collectors, [{ point_ref: "BUSINESS-101", collector_ref: "other-person" }]);
    assert.deepEqual(payload.collection_locations[2].point_refs, []);
    assert.equal(card("weather").querySelector("input,textarea"), null);
    second.querySelector('[name=point_geometry]').value = '{"type":"Point","coordinates":[117,40]}';
    assert.throws(() => editor.value(), /几何不一致/);
    second.querySelector('[name=point_geometry]').value = JSON.stringify(point);
    add("a", "BUSINESS-102", "区域二", { type: "Polygon", coordinates: [[[116,39],[116.01,39],[116.01,39.01],[116,39.01],[116,39]]] }, "another-person");
    assert.equal(editor.value().sampling_points.length, 2);
    click([...card("a").querySelectorAll(".sampling-location-row")].at(-1), "移除此接入行");
    assert.equal(editor.value().sampling_points.length, 1);
  } finally { env.close(); }
});

test("动态接入行拒绝缺人、非法geometry和同项重复编号，保留原输入", () => {
  const env = environment();
  try {
    const editor = mountCollectionLocations(env.host, [{ item_code: "manual", item_version: "1", display_name: "人工", indicators: [], requires_sampling_points: true }]);
    click(env.host, "添加采集点");
    const row = env.host.querySelector(".sampling-location-row");
    row.querySelector('[name=point_ref]').value = "P01"; row.querySelector('[name=point_name]').value = "业务点";
    assert.throws(() => editor.value(), /人员不能为空/);
    row.querySelector('[name=collector_ref]').value = "user-1";
    const geometry = row.querySelector('[name=point_geometry]');
    for (const text of ["", "[]", "{}", "123", "null"]) { geometry.value = text; assert.throws(() => editor.value()); assert.equal(geometry.value, text); }
    geometry.value = '{"type":"Point","coordinates":[116,39]}';
    assert.equal(editor.value().sampling_points[0].point_ref, "P01");
    click(env.host, "添加采集点");
    const duplicate = env.host.querySelectorAll(".sampling-location-row")[1];
    duplicate.querySelector('[name=point_ref]').value = "P01"; duplicate.querySelector('[name=point_name]').value = "业务点";
    duplicate.querySelector('[name=collector_ref]').value = "user-2"; duplicate.querySelector('[name=point_geometry]').value = geometry.value;
    assert.throws(() => editor.value(), /重复接入相同编号/);
  } finally { env.close(); }
});
