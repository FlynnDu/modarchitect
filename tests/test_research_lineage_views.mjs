import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { readFile } from "node:fs/promises";
import { researchLineagePanel, researchEvidencePanel } from "../modarchitect/web/designer/research-lineage.js";

const tick = () => new Promise(setImmediate);
const plan = { name: "<script>历史研究</script>", question: "冻结研究问题", variables: [{ code: "lai", name: "叶面积指数", unit: "m2_m2" }],
  collection_requirements: [{ variable_code: "lai", catalog_binding: { kind: "sampling_indicator", definition_version: "1.0.0" } }],
  composition: { nodes: [{ code: "model", component: { code: "linear_training", revision: 2 } }] } };

test("历史方案仅展开后读取冻结版本，恶意文字安全且下载保留准确对象", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document;
  const create = URL.createObjectURL, revoke = URL.revokeObjectURL; let downloaded, filename;
  globalThis.document = dom.window.document;
  URL.createObjectURL = (blob) => { downloaded = blob; return "blob:test"; }; URL.revokeObjectURL = () => {};
  dom.window.HTMLAnchorElement.prototype.click = function () { filename = this.download; };
  try {
    const value = { study: { study_id: "s1", observation_start: "2025-04-01", observation_end: "2025-06-01" },
      version: { version_name: "春季原版", published_at: "2025-04-01T10:00:00+08:00", contract_sha256: "a".repeat(64), definition: { research_plan: plan } },
      source_origin: { source_version_id: "old-v1", source_name: "原始研究", source_sha256: "b".repeat(64) } };
    const calls = [], panel = researchLineagePanel({ api: async (...args) => { calls.push(args); return value; } }); document.body.append(panel);
    assert.deepEqual(calls, []); panel.querySelector("button").click(); await tick();
    assert.deepEqual(calls, [["/plan"]]);
    assert.match(panel.textContent, /春季原版/); assert.match(panel.textContent, /linear_training @ 2/);
    assert.match(panel.textContent, /叶面积指数 · m2_m2/); assert.match(panel.textContent, /2025-04-01 至 2025-06-01/);
    assert.equal(panel.querySelector("script"), null); assert.match(panel.textContent, /<script>历史研究<\/script>/);
    [...panel.querySelectorAll("button")].find((button) => button.textContent === "下载准确 JSON").click();
    assert.deepEqual(JSON.parse(await downloaded.text()), value); assert.equal(filename, "research-study-plan-s1.json");
    panel.querySelector("button").click(); panel.querySelector("button").click(); await tick(); assert.equal(calls.length, 1);
  } finally { globalThis.document = previous; URL.createObjectURL = create; URL.revokeObjectURL = revoke; dom.window.close(); }
});

test("运行详情读取本次实际方案，再按需查询数据集与同研究原始证据", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = [], response = {
      "/runs/run-1/plan": { run_id: "run-1", study_id: "s1", design_version_id: "v1", plan_sha256: "plan-sha", input_sha256: "input-sha", dataset_snapshot_id: "d1", plan },
      "/datasets/d1": { sha256: "data-sha", data_kind: "user_supplied", observations: { columns: [], rows: [{}, {}] },
        source_snapshot_ids: ["source-1", "other-source"], collection_submission_ids: ["sub-1", "other-sub"],
        training_scope: { members: [{ study_id: "s1", rows: 1, source_snapshot_ids: ["source-1"], collection_submission_ids: ["sub-1"] },
          { study_id: "s2", rows: 1, source_snapshot_ids: ["other-source"], collection_submission_ids: ["other-sub"] }] } },
      "/collection-submissions/sub-1": { sha256: "submission-sha", task: { business_date: "2025-04-01", object: { field_ref: "A" }, point_ref: "point-A" },
        records: [{ record_ref: "r1", observed_on: "2025-04-03", measurements: { lai: { value: 3, unit: "m2_m2" } } }] },
      "/input-snapshots/source-1/evidence": { sha256: "source-sha", snapshot: { acquired_at: "2025-04-01", observations: { rows: [{}, {}], columns: [] } } },
    };
    const panel = researchLineagePanel({ api: async (path, options) => { assert.equal(options, undefined); calls.push(path); assert.ok(response[path]); return response[path]; }, runId: "run-1" });
    document.body.append(panel); panel.querySelector("button").click(); await tick();
    assert.deepEqual(calls, ["/runs/run-1/plan"]); assert.match(panel.textContent, /input-sha/);
    [...panel.querySelectorAll("button")].find((button) => button.textContent.startsWith("封存数据集")).click(); await tick();
    assert.deepEqual(calls, ["/runs/run-1/plan", "/datasets/d1"]); assert.match(panel.textContent, /其他成员的原始证据须通过对应实施/);
    assert.equal([...panel.querySelectorAll("button")].some((button) => button.textContent.includes("other-sub")), false);
    [...panel.querySelectorAll("button")].find((button) => button.textContent === "采集回执 · sub-1").click(); await tick();
    assert.match(panel.textContent, /计划采集日：2025-04-01/); assert.match(panel.textContent, /实际采集日期 2025-04-03/);
    assert.match(panel.textContent, /lai：3 m2_m2/); assert.match(panel.textContent, /point-A/);
    [...panel.querySelectorAll("button")].find((button) => button.textContent === "来源快照 · source-1").click(); await tick();
    assert.match(panel.textContent, /source-sha/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("权限或读取失败显示错误并可重试，不回退最新草稿或其他研究", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = []; let fail = true;
    const panel = researchEvidencePanel({ kind: "source", id: "source-2", api: async (path) => { calls.push(path); if (fail) throw Error("当前会话无权读取"); return { sha256: "exact-sha", snapshot: {} }; } });
    document.body.append(panel); panel.querySelector("button").click(); await tick();
    assert.match(panel.textContent, /当前会话无权读取/); assert.equal(panel.querySelectorAll("button").length, 1);
    assert.equal(panel.querySelector("button").disabled, false); fail = false; panel.querySelector("button").click(); await tick();
    assert.match(panel.textContent, /exact-sha/); assert.doesNotMatch(panel.textContent, /当前会话无权读取/);
    assert.deepEqual(calls, ["/input-snapshots/source-2/evidence", "/input-snapshots/source-2/evidence"]);
    assert.throws(() => researchEvidencePanel({ api: () => {}, kind: "url", id: "https://example.com" }), /不支持/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

for (const view of ["calendar", "training"]) test("真实" + view + "页面入口沿单研究会话接通历史方案与证据", async () => {
  const studyId = "00000000-0000-4000-8000-000000000001";
  const html = await readFile(new URL("../modarchitect/web/designer/" + view + ".html", import.meta.url), "utf8");
  assert.match(html, /collection-page\.js\?v=research-lineage1/);
  const dom = new JSDOM(html, { url: "http://local/modarchitect/designer/" + view + ".html?study=" + studyId });
  const globals = { window: globalThis.window, document: globalThis.document, location: globalThis.location, history: globalThis.history, fetch: globalThis.fetch };
  Object.assign(globalThis, { window: dom.window, document: dom.window.document, location: dom.window.location, history: dom.window.history });
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  dom.window.HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new dom.window.Event("close")); };
  try {
    const manual = { event_id: "manual-1", kind: "manual", status: "completed", task_id: "task-1", business_date: "2025-04-01", calendar_date: "2025-04-01", scheduled_at: "2025-04-01T00:00:00+08:00", object: { field_ref: "A" },
      rule: { display_name: "已完成人工采集", indicators: [{ name: "叶面积指数" }] }, submission: { submission_id: "submission-1" } };
    const automatic = { ...manual, event_id: "source-1", kind: "automatic", rule: { display_name: "已完成天气采集" }, submission: undefined };
    const calls = [], prefix = "/modarchitect/api/v1/collection-workspace/studies/" + studyId;
    const dashboard = { study_id: studyId, name: "准确实例", observation_start: "2025-04-01", observation_end: "2025-04-30", purpose: "train",
      application: { settings_json: { occurrence_count: 2, daily_training_time: "08:00" } }, training: { status: "collecting_data" },
      run: { run_id: "current-run", status: "succeeded" }, daily_training: [{ scheduled_date: "2025-04-02", run_id: "historical-run", training_json: { status: "succeeded" } }] };
    const response = {
      "/session": { access: "read" }, "/collection-summary": dashboard, "/training": dashboard,
      "/collection-application/requirements": { manual_rules: [], automatic_rules: [] }, "/collection-scheduler": { status: "online" },
      "/plan": { study: { study_id: studyId, observation_start: "2025-04-01", observation_end: "2025-04-30" }, version: { version_name: "已固定版本", contract_sha256: "exact-sha", definition: { research_plan: plan } } },
      "/runs/current-run/plan": { run_id: "current-run", study_id: studyId, plan, plan_sha256: "current-sha" },
      "/runs/historical-run/plan": { run_id: "historical-run", study_id: studyId, plan: { ...plan, name: "历史运行合同" }, plan_sha256: "historical-sha" },
      "/collection-calendar/source-1/source-data": { forms: [{ snapshot_id: "snapshot-1", observations: { columns: [{ name: "日均温", code: "temp", unit: "celsius" }], rows: [{ business_date: "2025-04-01", values: { temp: 20 } }] } }] },
      "/collection-calendar/manual-1/form": { members: [manual], event_ids: [], can_submit: false },
      "/collection-submissions/submission-1": { sha256: "submission-sha", records: [{ observed_on: "2025-04-01", record_ref: "original-record", measurements: { lai: { value: 2, unit: "m2_m2" } } }], task: { object: { field_ref: "A" }, business_date: "2025-04-01" } },
      "/input-snapshots/snapshot-1/evidence": { sha256: "source-sha", snapshot: { observations: { rows: [{}], columns: [] } } },
    };
    globalThis.fetch = async (path, options = {}) => {
      calls.push([path, options.method || "GET"]); assert.equal(options.method || "GET", "GET");
      if (path === "/modarchitect/api/v1/workspace/business-session") return Response.json({ authorized: false });
      assert.ok(path.startsWith(prefix), path);
      const suffix = path.slice(prefix.length);
      assert.equal(options.headers["X-Collection-Request"], "1");
      if (suffix.startsWith("/collection-calendar?")) return Response.json({ items: [manual, automatic], next_offset: null });
      assert.ok(response[suffix], suffix); return Response.json(response[suffix]);
    };
    await import("../modarchitect/web/designer/collection-page.js?lineage-entry-" + view);
    for (let count = 0; count < 20 && !document.querySelector(view === "training" ? ".training-workspace" : ".calendar-event"); count++) await tick();
    assert.ok(document.querySelector(view === "training" ? ".training-workspace" : ".calendar-event"));
    const click = (text, parent = document) => [...parent.querySelectorAll("button")].find((button) => button.textContent === text).click();
    assert.equal(calls.some(([path]) => path === prefix + "/plan"), false);
    click("查看历史方案与来源"); await tick(); assert.match(document.body.textContent, /已固定版本/);
    if (view === "training") {
      click("查看本次运行方案与资料"); await tick(); assert.match(document.body.textContent, /current-sha/);
      click("查看运行资料"); await tick(); assert.match(document.body.textContent, /历史运行合同/);
      assert.ok(calls.some(([path]) => path === prefix + "/runs/historical-run/plan"));
      assert.equal(document.querySelectorAll(".calendar-event .lineage-panel").length, 0);
    } else {
      [...document.querySelectorAll(".calendar-event")].find((entry) => entry.textContent.includes("已完成天气采集")).click(); await tick();
      assert.equal(calls.some(([path]) => path.includes("/input-snapshots/")), false);
      click("来源快照 · snapshot-1"); await tick(); assert.match(document.body.textContent, /source-sha/);
      [...document.querySelectorAll(".calendar-event")].find((entry) => entry.textContent.includes("已完成人工采集")).click(); await tick();
      const dialog = document.querySelector("dialog"); assert.ok(dialog.open); assert.equal(dialog.querySelector("form"), null);
      assert.equal(calls.some(([path]) => path.includes("/collection-submissions/")), false);
      click("采集回执 · submission-1", dialog); await tick(); assert.match(dialog.textContent, /original-record/);
      assert.match(dialog.textContent, /lai：2 m2_m2/); assert.equal(dialog.querySelector('button[type="submit"]'), null);
    }
    assert.equal(document.querySelectorAll("script:not([type=module])").length, 0);
  } finally { Object.assign(globalThis, globals); dom.window.close(); }
});

test("新验收成功后即可查看准确回执，三张实际页面缓存与前端总入口一致", async () => {
  const { openCollectionForm } = await import("../modarchitect/web/designer/collection-form-dialog.js");
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  try {
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    const calls = [], row = { event_id: "new-event", business_date: today, status: "pending", field_ref: "A", rule: { display_name: "采集项" } };
    await openCollectionForm({ host: document.querySelector("main"), row, access: "manage", onAccepted: async () => {}, api: async (path, options) => {
      calls.push([path, options?.method || "GET"]);
      if (options) return { receipts: [{ submission_id: "new-submission" }] };
      if (path.endsWith("/form")) return { members: [], event_ids: [row.event_id], can_submit: true, entry_format: "indicator_results_v1", form: { fields: { lai: { name: "叶面积指数", unit: "m2_m2", schema: { type: "number" } } }, validation_rules: [] } };
      assert.equal(path, "/collection-submissions/new-submission"); return { records: [], sha256: "new-sha" };
    } });
    document.querySelector('[name="lai"]').value = "2";
    document.querySelector("form").dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true })); await tick();
    assert.match(document.querySelector("dialog").textContent, /本次采集已完整验收/);
    [...document.querySelectorAll("button")].find((button) => button.textContent === "采集回执 · new-submission").click(); await tick();
    assert.match(document.querySelector("dialog").textContent, /new-sha/);
    assert.equal(calls.filter(([, method]) => method === "POST").length, 1);
    for (const name of ["calendar", "training", "collection"]) assert.match(await readFile(new URL("../modarchitect/web/designer/" + name + ".html", import.meta.url), "utf8"), /collection-page\.js\?v=research-lineage1/);
    assert.match(await readFile(new URL("../modarchitect/web/designer/collection-page.js", import.meta.url), "utf8"), /portal-page\.js\?v=flow-api1/);
    assert.match(JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8")).scripts.test, /test_research_lineage_views\.mjs/);
  } finally { globalThis.document = previous; dom.window.close(); }
});
