import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { bindingEditor } from "../modarchitect/web/designer/collection-bindings.js";
import { mountTaskPreview } from "../modarchitect/web/designer/collection-task-preview.js";

function environment() {
  const dom = new JSDOM("<main></main>", { url: "http://localhost/designer/" });
  const previous = Object.fromEntries(["document", "location", "history", "sessionStorage"].map((key) => [key, globalThis[key]]));
  for (const key of Object.keys(previous)) globalThis[key] = dom.window[key];
  return {
    host: document.querySelector("main"),
    dom,
    close() {
      for (const [key, value] of Object.entries(previous)) globalThis[key] = value;
      dom.window.close();
    },
  };
}

function baseRequired({ geometryType = "Polygon", requiresUnique = false, plannedDates = ["2026-07-01", "2026-07-15"] } = {}) {
  const object = { field_ref: "field_1", crop_code: "potato", season_ref: "season_1" };
  const geometry = geometryType === "Polygon"
    ? { type: "Polygon", coordinates: [[[116.001, 39.001], [116.003, 39.001], [116.003, 39.003], [116.001, 39.003], [116.001, 39.001]]] }
    : { type: "Point", coordinates: [116.002, 39.002] };
  return {
    objects: [{ object }],
    business_binding: { crop_variety_no: "V1" },
    automatic_rules: [],
    sampling_points: [{ object, point_ref: "P01", name: "样方一", geometry }],
    collection_locations: [{ item_code: "manual_potato_tuber_harvest", item_version: "2026-12-02.2", point_refs: ["P01"], collectors: [{ point_ref: "P01", collector_ref: "448" }] }],
    manual_rules: [{
      rule_code: "tuber",
      item_code: "manual_potato_tuber_harvest",
      item_version: "2026-12-02.2",
      display_name: "马铃薯块茎采收",
      unit_kind: "quadrat",
      window_start: plannedDates[0],
      window_end: plannedDates.at(-1),
      interval_days: 14,
      local_time: "09:00",
      indicators: [{ name: "块茎干物质" }],
      requires_unique_sample_per_date: requiresUnique,
      planned_dates: plannedDates,
    }],
  };
}

test("多日单次破坏性采收锁定逐日样本模式，单日与豁免规则仍可选沿用或独立样方", () => {
  const env = environment();
  try {
    const multiDestructive = bindingEditor(baseRequired({ requiresUnique: true, plannedDates: ["2026-07-01", "2026-07-15"] }), "train", () => {});
    const mode = multiDestructive.form.querySelector("[name=sample_mode]");
    assert.deepEqual([...mode.options].map((option) => option.value), ["dated"]);
    assert.equal(multiDestructive.form.querySelector("details").open, true);
    assert.match(multiDestructive.form.textContent, /禁止跨日复用同一样本编号/);
    assert.match(multiDestructive.form.querySelector("[name=samples_by_date]").placeholder, /2026-07-01=P01-D1/);

    const singleDestructive = bindingEditor(baseRequired({ requiresUnique: true, plannedDates: ["2026-07-15"] }), "train", () => {});
    const singleMode = singleDestructive.form.querySelector("[name=sample_mode]");
    assert.deepEqual([...singleMode.options].map((option) => option.value), ["location", "samples", "dated"]);
    assert.match(singleDestructive.form.textContent, /当前默认按最终指标值协议录入折算结果/);
    assert.doesNotMatch(singleDestructive.form.textContent, /表单另录采收面积/);

    const pointQuadrat = bindingEditor(baseRequired({ geometryType: "Point", requiresUnique: false, plannedDates: ["2026-07-15"] }), "train", () => {});
    assert.match(pointQuadrat.form.textContent, /Point 仅作样方定位坐标，不代表样方面积/);
  } finally {
    env.close();
  }
});

test("预览覆写 can_activate=false 时禁用下达并展示阻断原因、错配点位与门槛对照", async () => {
  const env = environment();
  try {
    const preview = {
      preview_sha256: "a".repeat(64),
      total: 1,
      offset: 0,
      has_more: false,
      items: [{
        kind: "manual",
        display_name: "马铃薯块茎采收",
        scheduled_at: "2026-07-01T09:00:00+08:00",
        business_date: "2026-07-01",
        field_ref: "field_1",
        point_ref: "P02",
        point_name: "样方二",
        collector_ref: "448",
        sample_ref: "P02",
        indicators: [{ name: "块茎干物质", unit: "kg/ha" }],
      }],
      model_data_coverage: {
        status: "no_samples",
        planned_rows: 1,
        complete_rows: 0,
        incomplete_rows: 1,
        same_day_rows: 0,
        past_input_rows: 0,
        object_count: 1,
        incomplete_policy: "reject",
        can_activate: false,
        activation_block_reason: "当前计划没有可完整配对的模型观测行（预计 1 条观测均缺少所需指标）。",
        unpaired_locations: [{ variable_code: "canopy_cover", point_refs: ["P02"] }],
        threshold_summary: [{
          variable_code: "canopy_cover",
          unit_kind: "point",
          planned_independent_units: 1,
          required_independent_units: 5,
          min_planned_observations_per_unit: 1,
          required_observations_per_unit: 3,
          met_by_this_study: false,
        }],
        indicators: [{ code: "canopy_cover", name: "冠层覆盖度" }],
        days: [{ business_date: "2026-07-01", planned_rows: 1, complete_rows: 0, incomplete_rows: 1, missing: [{ variable_code: "canopy_cover", rows: 1 }] }],
      },
    };
    await mountTaskPreview(env.host, {
      data: preview,
      payload: { collection: { auto_train: false } },
      request: async () => preview,
      url: "/preview",
      onConfirm: () => {},
      onBack: () => {},
    });
    const confirm = [...env.host.querySelectorAll("button")].find((btn) => btn.textContent === "确认下达采集任务");
    assert.equal(confirm.disabled, true);
    assert.match(env.host.textContent, /当前无法下达：当前计划没有可完整配对的模型观测行/);
    assert.match(env.host.textContent, /未对齐的采样位置：冠层覆盖度 缺少位置 P02/);
    assert.match(env.host.textContent, /单地块未达总门槛（需多地块汇总补齐）/);
  } finally {
    env.close();
  }
});
