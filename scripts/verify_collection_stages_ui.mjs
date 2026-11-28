import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { JSDOM } from "jsdom";

// 真实 HTTP 读取已部署页面与目录，在 DOM 中验证选择、保存及切换作物；不写用户方案。
const base = process.argv[2] || "http://192.168.3.129:1121";
const request = async (path, body) => {
  const response = await fetch(base + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  assert.equal(response.ok, true, `${path}: ${response.status}`);
  return response.json();
};
const html = await (await fetch(base + "/designer/")).text();
const asset = await (await fetch(base + "/designer/collection-settings.js")).text();
assert.equal(asset.replaceAll("\r\n", "\n"), (await readFile(new URL("../modarchitect/web/designer/collection-settings.js", import.meta.url), "utf8")).replaceAll("\r\n", "\n"));
const dom = new JSDOM(html, { url: base + "/designer/#sampling" });
Object.assign(globalThis, { window: dom.window, document: dom.window.document, Option: dom.window.Option });
const { mountCollectionSettings } = await import("../modarchitect/web/designer/collection-settings.js");
const catalog = await request("/api/v1/model-center/research-inputs");
const configure = (key) => request("/api/v1/model-center/research-inputs/configure", { key });
const lai = await configure("sampling_indicator:lai@1.1.0");
let plan = { crop_code: "rice", collection_requirements: [lai.requirement], variables: [lai.variable], evaluation: { target_codes: [] } };
let settings;
settings = mountCollectionSettings({ getDefinition: () => plan, onEdit: (value) => { plan = value; settings.render(plan); },
  request, getInputCatalog: () => catalog, requiresCrop: () => true, cropPolicy: () => null });
const editor = () => document.getElementById("wizard-collection-editor");
const options = () => [...editor().querySelectorAll(".sampling-stage-options input")];
const mode = () => [...editor().querySelectorAll("label")].find((label) => label.textContent.startsWith("作物生长周期")).querySelector("select");
async function until(check) {
  const deadline = Date.now() + 15000;
  while (!check()) {
    assert.ok(Date.now() < deadline, "Timed out waiting for deployed stage controls: " + document.getElementById("wizard-collection-status").textContent + " / " + document.getElementById("wizard-collection-issues").textContent + " / " + editor().textContent);
    await new Promise((resolve) => setTimeout(resolve, 25));
  }
}
function select(codes) {
  mode().value = "selected"; mode().dispatchEvent(new window.Event("change", { bubbles: true }));
  for (const input of options()) {
    if (input.checked !== codes.includes(input.value)) input.click();
  }
  editor().querySelector('button[type="submit"]').click();
}
try {
  settings.render(plan); settings.open(plan);
  await until(() => options().length === 9 && plan.collection_plan?.length);
  assert.equal(mode().options[1].disabled, false);
  assert.deepEqual(options().map((input) => input.parentElement.textContent), ["播种期", "出苗期", "分蘖期", "拔节期", "孕穗期", "抽穗期", "开花期", "灌浆期", "成熟期"]);
  select(["sowing", "heading"]);
  const saved = structuredClone(plan);
  assert.deepEqual(saved.collection_plan[0].growth_stages.stage_codes, ["sowing", "heading"]);
  settings.reset(); settings.render(plan); settings.open(plan);
  await until(() => options().length === 9);
  assert.deepEqual(options().filter((input) => input.checked).map((input) => input.value), ["sowing", "heading"]);
  assert.match(editor().textContent, /各阶段参考天数在品种登记时填写/);
  const crop = document.getElementById("wizard-crop");
  crop.value = "maize"; crop.dispatchEvent(new window.Event("change")); settings.open(plan);
  await until(() => options().length === 8 && plan.collection_plan?.length);
  assert.equal(plan.crop_code, "maize");
  assert.equal(options().some((input) => input.value === "booting" || input.value === "heading"), false);
  const cover = await configure("sampling_indicator:canopy_cover@1.1.0");
  const tuber = await configure("sampling_indicator:tuber_dm_kg_ha@1.1.0");
  plan = { ...plan, crop_code: "potato", collection_requirements: [cover.requirement, tuber.requirement], variables: [cover.variable, tuber.variable] };
  delete plan.collection_plan;
  settings.reset(); settings.render(plan); settings.open(plan);
  await until(() => options().length === 4 && plan.collection_plan?.length);
  assert.equal(mode().options[0].disabled, true);
  assert.deepEqual(options().map((input) => input.value), ["tuber_initiation", "tuber_growth", "tuber_mass_complete", "skin_set"]);
  select(["tuber_initiation"]);
  assert.deepEqual(plan.collection_plan[0].growth_stages.stage_codes, ["tuber_initiation"]);
  console.log("Passed: deployed assets, rice 9 stages, multi-selection save/reload, maize crop switch, potato 4 eligible stages; no user plan written");
} finally {
  dom.window.close();
}
