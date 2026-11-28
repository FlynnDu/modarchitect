import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { datedSamples, monthDays, mountCollectionWorkspace, renderComparison } from "../modarchitect/web/designer/collection-calendar.js";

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
