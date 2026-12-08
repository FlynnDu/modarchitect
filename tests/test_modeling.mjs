import test from "node:test";
import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { JSDOM } from "jsdom";
import { dependencyLayers, orthogonalPoints } from "../modarchitect/web/designer/graph-layout.js";
import { dataPeriods, editStudy, modelingSteps, predictionColumns, studySettings } from "../modarchitect/web/designer/modeling.js";
import { mountModeling } from "../modarchitect/web/designer/modeling-view.js";
import { describe } from "../modarchitect/web/designer/panels.js";
import { blankPlan } from "../modarchitect/web/designer/editor.js";
import { addSystemInput, buildInputModel, confirmPendingInput, mountSystemInputs, pendingInputPlacement } from "../modarchitect/web/designer/system-inputs.js";
import { observationTemplate } from "../modarchitect/web/designer/research.js";
import { renderCollectionReport, renderEvaluation, renderSummary, runOperation } from "../modarchitect/web/designer/result-views.js";
import { parameters } from "../modarchitect/web/designer/schema-fields.js";
import { changeInputRole, inputUsageRows, mountWizard } from "../modarchitect/web/designer/wizard.js";
import { acquisitionRange, commonSourceDates, mergeSourceTables, mountSourceData, splitAcquisitionRange } from "../modarchitect/web/designer/source-data.js";
import { inputProvision } from "../modarchitect/web/designer/input-provision.js";
import { prepareMethodDraft, methodRestriction } from "../modarchitect/web/designer/methods.js";
import { mountMethodPicker } from "../modarchitect/web/designer/method-picker.js";
import { mountObservationWindows, validateWindows } from "../modarchitect/web/designer/observation-windows.js";
import { mountObservationAlignment } from "../modarchitect/web/designer/observation-alignment.js";

const directory = new URL("../modarchitect/web/designer/", import.meta.url);
test("保存共同周期不改旧频率，跨日规则保存依据且不会自动开启", () => {
  const dom = new JSDOM('<section id="periods"></section><section id="alignment"></section>');
  const previous = globalThis.document, previousOption = globalThis.Option;
  globalThis.document = dom.window.document; globalThis.Option = dom.window.Option;
  try {
    let plan = { purpose: "train", variables: [{ code: "x", name: "冠层" }], evaluation: { target_codes: ["y"] },
      input_recipes: { table: { kind: "observations", variable_codes: ["x", "y"] } },
      collection_requirements: [{ variable_code: "x", source: "manual", unit_kind: "point" }, { variable_code: "y", source: "manual", unit_kind: "quadrat" }],
      observation_windows: [{ start_month_day: "01-01", end_month_day: "12-31" }], collection_timing: { version: "1.0", manual_interval_days: 3 },
      collection_plan: [{ item_code: "manual", frequency_mode: "interval", interval_days: 7 }] };
    const options = { getDefinition: () => plan, onEdit: (next) => { plan = next; }, onDirty() {} };
    mountObservationWindows(document.querySelector('#periods'), options).render(plan);
    assert.equal(document.querySelector('[name="manual_interval_days"]'), null);
    document.querySelector('[name="end_month_day"]').value = "11-30";
    document.querySelector('#periods form').dispatchEvent(new dom.window.Event('submit', { cancelable: true }));
    assert.equal(plan.collection_timing.manual_interval_days, 3); assert.equal(plan.collection_plan[0].interval_days, 7);
    const controls = mountObservationAlignment(document.querySelector('#alignment'), options); controls.render(plan);
    assert.equal(plan.observation_alignment, undefined);
    const panel = document.querySelector('#alignment'), enabled = panel.querySelector('input[type=checkbox]'); enabled.checked = true;
    const age = panel.querySelector('input[type=number]'); age.value = "2";
    age.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
    assert.equal(panel.querySelector('textarea').required, true);
    panel.querySelector('textarea').value = "仅在同阶段内用于回顾性关系研究";
    panel.querySelector('form').dispatchEvent(new dom.window.Event('submit', { cancelable: true }));
    assert.equal(plan.observation_alignment.past_inputs.length, 1);
    assert.deepEqual(plan.observation_alignment.past_inputs[0], { variable_code: "x", max_age_days: 2, rationale: "仅在同阶段内用于回顾性关系研究" });
    assert.equal(plan.observation_alignment.incomplete_rows, "reject");
    plan.objective = "treatment_effect"; controls.render(plan);
    assert.equal(panel.querySelector('input[type=number]'), null);
    plan.purpose = "simulate"; controls.render(plan);
    assert.equal(panel.children.length, 0);
  } finally { globalThis.document = previous; globalThis.Option = previousOption; dom.window.close(); }
});
test("共享观察周期可跨年、多段、回读，替换旧日期必须显式保存", () => {
  const dom = new JSDOM('<section id="periods"></section>'), previous = globalThis.document;
  globalThis.document = dom.window.document;
  try {
    let plan = { collection_plan: [{ item_code: "manual", execution_window: { start_date: "2026-10-01", end_date: "2026-12-24" } }] }, dirty = false;
    const before = structuredClone(plan), host = document.querySelector("section");
    const controls = mountObservationWindows(host, { getDefinition: () => plan, onEdit: (value) => { plan = value; }, onDirty: (value) => { dirty = value; } });
    controls.render(plan); assert.deepEqual(plan, before);
    host.querySelector('[name="start_month_day"]').value = "12-01"; host.querySelector('[name="end_month_day"]').value = "02-28";
    host.querySelector("input").dispatchEvent(new dom.window.Event("input", { bubbles: true })); assert.equal(dirty, true);
    [...host.querySelectorAll("button")].find((button) => button.textContent.includes("添加观察周期")).click();
    const rows = host.querySelectorAll(".observation-window-row"); rows[1].querySelector('[name="start_month_day"]').value = "01-01"; rows[1].querySelector('[name="end_month_day"]').value = "01-31";
    const submit = () => host.querySelector("form").dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true }));
    submit(); assert.deepEqual(plan, before); assert.match(host.querySelector('[role="alert"]').textContent, /重叠/);
    rows[1].querySelector('[name="start_month_day"]').value = "07-18"; rows[1].querySelector('[name="end_month_day"]').value = "09-28";
    submit(); assert.equal(dirty, false); assert.equal(plan.collection_plan[0].execution_window, undefined); assert.equal(plan.observation_windows.length, 2);
    controls.reset(); controls.render(plan); assert.equal(host.querySelector('input').value, "12-01");
    for (const value of ["2026-03-01", "02-30", "3-1"]) assert.throws(() => validateWindows([{start_month_day:value,end_month_day:"04-01"}]));
  } finally { globalThis.document = previous; dom.window.close(); }
});
const sample = async (name) => JSON.parse(await readFile(new URL(name + "-study.json", directory), "utf8"));
const [direct, chain, html] = await Promise.all([sample("multivariable"), sample("chain"), readFile(new URL("create.html", directory), "utf8")]);
const standard = await sample("system");


test("评价展示区分配对记录、观测对象与未匹配结果，兼容历史报告", () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document;
  globalThis.document = dom.window.document;
  try {
    const host = document.querySelector("main");
    renderEvaluation(host, { status: "evaluated", target: "mass", unit: "g_plant", rows: 3, expected_rows: 4,
      coverage: 0.75, observation_units: 2, missing_prediction_rows: 1, unmatched_prediction_rows: 1, rmse: 1.0 }, "茎叶鲜重");
    assert.match(host.textContent, /3 \/ 4 条配对.*75%/);
    assert.match(host.textContent, /2 个观测对象/);
    assert.match(host.textContent, /1 条实测缺少预测/);
    assert.match(host.textContent, /1 条预测未匹配/);
    assert.doesNotMatch(host.textContent, /2 个独立/);
    host.replaceChildren();
    renderEvaluation(host, { status: "no_paired_observations", target: "mass", rows: 0, expected_rows: 4, coverage: 0 }, "鲜重");
    assert.match(host.textContent, /没有可配对实测/);
    assert.doesNotMatch(host.textContent, /RMSE|已计算/);
    host.replaceChildren();
    renderEvaluation(host, { status: "reference_unit_mismatch", target: "mass", rows: 0 }, "鲜重");
    assert.match(host.textContent, /单位不一致/);
    host.replaceChildren();
    renderEvaluation(host, { status: "evaluated", target: "mass", unit: "g_plant", rows: 3, coverage: 1, mae: 2 }, "鲜重");
    assert.match(host.textContent, /MAE.*3 条配对/);
    assert.doesNotMatch(host.textContent, /undefined|观测对象/);
  } finally { globalThis.document = previous; dom.window.close(); }
});
const dailyAggregationOptions = ["mean", "max", "min", "median", "std"];
const inputItems = standard.definition.variables.map((variable) => ({
  key: "sampling_indicator:" + variable.code + "@1.0.0", variable, category: "manual", unit_kind: "field_season", selectable: true,
  daily_aggregation_options: dailyAggregationOptions,
  source: { name: "标准人工记录", binding: standard.definition.collection_requirements.find((r) => r.variable_code === variable.code).catalog_binding, selection_schema: { properties: {} } },
  execution: { available: true },
}));
const soilInput = { key: "variable_source:soil_phh2o@1.0.0", variable: { name: "土壤 pH", code: "soil_phh2o", unit: "dimensionless", description: "网格参考估计" }, category: "third_party", unit_kind: "field_season", selectable: true,
  source: { name: "SoilGrids", binding: { value_nature: "estimated" }, selection_schema: { properties: { depth: { enum: ["0-5cm", "5-15cm"] }, statistic: { enum: ["mean"] } } } }, execution: { available: false, reason: "需受权取数接入" } };
const inputCatalog = { categories: [["manual", "人工采集", 4], ["third_party", "第三方平台", 1], ["platform_analysis", "平台分析记录", 0], ["iot_platform", "物联网平台", 0]].map(([code, name, count]) => ({ code, name, count })), items: [...inputItems, soilInput] };
const definitions = (await Promise.all(["runtime-components-v1.json", "chain-components-v1.json", "tabular-learning-components-v1.json", "sample-learning-components-v2.json", "adaptive-regression-components-v3.json"].map(async (name) =>
  JSON.parse(await readFile(new URL("../modarchitect/contracts/" + name, import.meta.url), "utf8"))))).flat();
const compatibility = Object.assign({}, ...(await Promise.all(["execution-compatibility-v1.json", "native-study-execution-v1.json"].map(async (name) => JSON.parse(await readFile(new URL("../modarchitect/contracts/" + name, import.meta.url), "utf8"))))));
const records = definitions.map((definition) => ({ definition, available_for_new_design: true,
  research_contract: { capabilities: definition.configuration.research_model?.execution || compatibility[definition.code+"@"+definition.revision]?.capability,
    execution: { status: "available" }, request_schema: definition.configuration.research_model?.request_schema ?? null } }));
const recordMap = new Map(records.map((value) => [`${value.definition.code}@${value.definition.revision}`, value]));

test("指标库固定采样位置范围，历史来源不提供切换尺度入口", () => {
  const dom = domEnvironment();
  try {
    const plan = structuredClone(standard.definition); plan.crop_code = "potato";
    const old = { ...structuredClone(inputItems[0]), selectable: false, status: "historical", requires_sampling_points: false };
    const current = { ...structuredClone(old), key: old.key.replace("@1.0.0", "@1.1.0"),
      unit_kind: "quadrat", requires_sampling_points: true, selectable: true, status: "enabled" };
    current.source.binding.definition_version = "1.1.0";
    current.source.binding.contract_sha256 = "a".repeat(64);
    mountSystemInputs({ catalog: { ...inputCatalog, items: [old, current] }, getDefinition: () => plan,
      getRecords: () => recordMap, onEdit() { assert.fail("查看固定范围不能迁移既有方案"); }, notify() {} });
    const cards = [...document.querySelectorAll(".input-catalog-card")];
    assert.equal(cards.length, 1);
    assert.match(cards[0].textContent, /地块内指定采样单元（点或区域）/);
    assert.match(cards[0].textContent, /测量对象：样方/);
    assert.match(cards[0].textContent, /历史来源/);
    assert.equal(document.querySelector("[data-adopt-field-scope]"), null);
  } finally { dom.window.close(); }
});

test("更换方法修改实际节点和公开成果，保留来源及原草稿，拒绝不兼容下游", () => {
  const original = structuredClone(direct.definition);
  const changed = prepareMethodDraft(original, recordMap, "historical_logistic_training@1", "regression");
  assert.equal(changed.node.component.code, "historical_logistic_training");
  assert.equal(changed.definition.schema_version, "1.5");
  assert.equal(changed.definition.input_recipes[changed.request].value.x_code, "day");
  assert.equal(changed.definition.input_recipes[changed.request].value.target_code, "height");
  assert.deepEqual(changed.definition.evaluation.target_codes, ["height"]);
  assert.deepEqual(changed.definition.collection_requirements, original.collection_requirements);
  assert.deepEqual(changed.definition.composition.outputs.map((output) => output.source.port), ["forecast", "trained_model"]);
  assert.equal(original.composition.nodes[0].component.code, "multivariate_linear_training");
  assert.throws(() => prepareMethodDraft(chain.definition, recordMap, "multivariate_linear_training@1", "baseline"), /不能直接接入/);
  const missingDriver = prepareMethodDraft(standard.definition, recordMap, "historical_logistic_training@1", "regression");
  assert.equal(missingDriver.definition.input_recipes[missingDriver.request].value.x_code, undefined);
  const planned = prepareMethodDraft(standard.definition, recordMap, "historical_logistic_training@1", "regression", "", { deferParameters: true });
  assert.equal(planned.definition.input_recipes[planned.node.bindings.find((binding) => binding.port === "request").source.port].kind, "deferred");
  const fixed = structuredClone(original); fixed.input_recipes.original = { kind: "artifact" };
  assert.deepEqual(prepareMethodDraft(fixed, recordMap, "multivariate_linear_training@1", "regression").definition.input_recipes.original, fixed.input_recipes.original);
});

test("逻辑斯蒂方法在实施前明确拒绝双目标并保留现有目标", () => {
  const plan = structuredClone(standard.definition);
  const { value } = plan.input_recipes.regression_config;
  value.targets = ["lai", "agb_kg_ha"];
  plan.evaluation.target_codes = [...value.targets];
  const key = "historical_logistic_training@1", execution = recordMap.get(key).research_contract;
  const configuration = { parameter_schema: execution.request_schema, defaults: {}, runtime_fields: {} };
  assert.throws(() => prepareMethodDraft(plan, recordMap, key, "regression", "", { configuration }), /只支持一个预测目标/);
  assert.deepEqual(plan.evaluation.target_codes, ["lai", "agb_kg_ha"]);
});

test("方法按数组合同拒绝超量输入，不静默丢弃已选变量", () => {
  const plan = structuredClone(standard.definition), original = structuredClone(plan);
  const key = "multivariate_linear_training@1", record = structuredClone(recordMap.get(key));
  record.research_contract.request_schema.properties.features.maxItems = 1;
  const scoped = new Map(recordMap).set(key, record);
  const configuration = { parameter_schema: record.research_contract.request_schema, defaults: {}, runtime_fields: {} };
  assert.throws(() => prepareMethodDraft(plan, scoped, key, "regression", "", { configuration }), /最多支持 1 项/);
  assert.deepEqual(plan, original);
});

test("卫星生物量模板直接选择第三方 NDVI，表单和回归均使用同一指标", async () => {
  const dom = domEnvironment();
  try {
    const templates = JSON.parse(await readFile(new URL("../modarchitect/contracts/study-templates-v1.json", import.meta.url), "utf8"));
    const plan = structuredClone(templates.find((item) => item.id === "satellite-biomass-prediction").definition);
    const records = recordMap;
    const bands = ["sentinel2_red_reflectance", "sentinel2_nir_reflectance"];
    const bandCatalog = { ...inputCatalog, items: bands.map((code) => ({ ...soilInput, key: code, status: "component_input", selectable: false,
      variable: { code, name: code } })) };
    mountSystemInputs({ catalog: bandCatalog, getDefinition: () => plan, getRecords: () => records, onEdit() {}, notify() {} });
    document.querySelector('[data-category="third_party"]').click();
    assert.equal(document.querySelectorAll(".input-catalog-card").length, 0);

    mountWizard({ getDefinition: () => plan, getRecords: () => records, onEdit() {}, validate() {} });
    for (const code of bands) {
      assert.equal(document.querySelector(`[data-variable-code="${code}"]`), null);
    }
    assert.equal(document.querySelector('[data-io-group="derived"]'), null);
    assert.equal(document.querySelector('[data-io-group="preparation"]'), null);
    assert.match(document.querySelector('[data-io-group="input"] [data-variable-code="sentinel2_ndvi_neighborhood"]').textContent, /归一化植被指数（NDVI）/);

    const method = records.get("multivariate_linear_training@1");
    const item = { component: { code: method.definition.code, revision: 1 }, name: method.definition.name, relationship: "回归测试",
      configuration: { parameter_schema: method.research_contract.request_schema, defaults: {}, runtime_fields: {} } };
    const picker = mountMethodPicker({ getDefinition: () => plan, getRecords: () => records, loadMethods: async () => ({ items: [item] }),
      onEdit() { assert.fail("查看候选时不应修改计算参数"); }, notify() {} });
    await picker.open();
    document.querySelector('[data-method="multivariate_linear_training@1"]').click();
    for (const code of bands) assert.equal(document.querySelector(`[data-features="${code}"]`), null);
    assert.equal(document.querySelector('[data-features="sentinel2_ndvi_neighborhood"]').checked, true);
    assert.equal(document.querySelector('[data-targets="agb_kg_ha"]').checked, true);
  } finally { dom.window.close(); }
});

test("方法列表提前禁用双目标逻辑斯蒂，改为单目标后重新开放", async () => {
  const dom = domEnvironment(), plan = structuredClone(standard.definition);
  const { value } = plan.input_recipes.regression_config;
  value.targets = ["lai", "agb_kg_ha"];
  plan.evaluation.target_codes = [...value.targets];
  const codes = ["historical_logistic_training", "random_forest_training"];
  const items = codes.map((code) => ({
    component: { code, revision: 1 }, name: code, relationship: "计算方式说明", execution: "design_only",
    configuration: { parameter_schema: recordMap.get(code + "@1").research_contract.request_schema, defaults: {}, runtime_fields: {} },
  }));
  const view = mountMethodPicker({ getDefinition: () => plan, getRecords: () => recordMap, loadMethods: async () => ({ items }),
    onEdit() { assert.fail("浏览方法列表不能修改方案"); }, notify() {}, validate() { assert.fail("未实施方法不能触发保存前检查"); } });
  const card = (index) => document.querySelector(`[data-method="${codes[index]}@1"]`);
  try {
    await view.open();
    assert.equal(card(0).disabled, true);
    assert.match(card(0).textContent, /只支持一个预测目标/);
    assert.equal(card(1).disabled, false);
    assert.match(card(1).textContent, /运行待启用/);
    card(0).click();
    assert.equal(document.getElementById("method-detail").hidden, true);
    assert.deepEqual(plan.evaluation.target_codes, ["lai", "agb_kg_ha"]);

    document.getElementById("close-method-picker").click();
    value.targets = ["lai"];
    plan.evaluation.target_codes = [...value.targets];
    await view.open();
    assert.equal(card(0).disabled, false);
    card(0).click();
    assert.equal(document.getElementById("method-detail").hidden, false);
  } finally { dom.window.close(); }
});

test("方法选择服从模板范围，更换方法后保留准确模板引用", async () => {
  const dom = domEnvironment(), plan = structuredClone(standard.definition);
  const reference = { id: "soil-weather-biomass", sha256: "a".repeat(64) };
  plan.layout.study_template = reference;
  const code = "random_forest_training";
  const component = { code, revision: 1 };
  const current = { code: "multivariate_linear_training", revision: 1 };
  const item = { component, name: "随机森林回归", relationship: "预测关系", configuration: {
    parameter_schema: recordMap.get(code + "@1").research_contract.request_schema, defaults: {}, runtime_fields: {},
  } };
  let allowed_methods = [current], edited;
  const picker = mountMethodPicker({ getDefinition: () => plan, getRecords: () => recordMap,
    async loadMethods(template) { assert.deepEqual(template, reference); return { items: [item], allowed_methods }; },
    onEdit(next) { edited = next; }, notify() {}, async validate() { return { valid: true }; } });
  try {
    await picker.open();
    assert.ok(document.querySelector(".method-choice").disabled);
    assert.match(document.querySelector(".method-choice").textContent, /当前模板版本尚未开放/);
    document.getElementById("close-method-picker").click();
    allowed_methods = [current, component];
    await picker.open();
    assert.equal(document.querySelector(".method-choice").disabled, false);
    document.querySelector(".method-choice").click();
    document.getElementById("apply-method").click(); await new Promise(setImmediate);
    assert.deepEqual(edited.layout.study_template, reference);
    assert.deepEqual(edited.composition.nodes[0].component, component);
  } finally { dom.window.close(); }
});

test("表格回归方法真实切换后可编辑因素和目标，并按实际方法展示非线性关系", () => {
  for (const code of ["random_forest", "xgboost", "gaussian_process"]) {
    const result = prepareMethodDraft(direct.definition, recordMap, code + "_training@1", "regression");
    const context = studySettings(result.definition, recordMap);
    assert.ok(context); assert.equal(context.model.component.code, code + "_training");
    assert.deepEqual(context.parameters.targets, ["height", "leaf_area"]);
    const edited = changeInputRole(result.definition, "ndvi", "target", recordMap);
    assert.ok(studySettings(edited, recordMap).parameters.targets.includes("ndvi"));
    assert.ok(!studySettings(edited, recordMap).parameters.features.includes("ndvi"));
    const step = modelingSteps(edited, recordMap).steps[0];
    assert.ok(step.formula.every((text) => text.includes("= f(")));
    assert.ok(!step.formula.join("").includes("截距"));
    assert.equal(inputUsageRows(edited, recordMap).find((r) => r.variable.code === "temperature").editable, true);
  }
});

test("未接通方法可形成准确待接入输入，检查失败不覆盖原方案", async () => {
  const dom = domEnvironment(), all = new Map(recordMap), messages = []; let plan = structuredClone(direct.definition), valid = false, edits = 0, delayed = false, release;
  const native = JSON.parse(await readFile(new URL("../modarchitect/contracts/native-study-components-v1.json", import.meta.url), "utf8")).find((d) => d.code === "random_forest");
  const forest = { definition: native, available_for_new_design: true, research_contract: { execution: { status: "design_only" }, capabilities: compatibility["random_forest@1"].capability, request_schema: native.configuration.research_model.request_schema } };
  all.set("random_forest@1", forest);
  assert.equal(methodRestriction(forest), null);
  const future = prepareMethodDraft(plan, all, "random_forest@1", "regression");
  const dataset = future.node.bindings.find((b) => b.port === "dataset").source;
  assert.equal(future.definition.input_recipes[dataset.port].kind, "deferred");
  assert.equal(future.definition.composition.inputs.find((i) => i.code === dataset.port).data_type.semantic, "research_cpu_tabular_dataset");
  const linear = all.get("multivariate_linear_training@1");
  const loadMethods = async () => ({ items: [{
    component: { code: linear.definition.code, revision: linear.definition.revision }, name: "多变量线性回归",
    configuration: { parameter_schema: linear.research_contract.request_schema, defaults: {}, runtime_fields: { training_end: "training_holdout_cutoff_date" } },
  }] });
  const view = mountMethodPicker({ getDefinition: () => plan, getRecords: () => all, loadMethods, notify: (text) => messages.push(text), onEdit(next) { edits++; plan = next; }, validate: async () => delayed ? new Promise((resolve) => { release = resolve; }) : ({ valid, issues: valid ? [] : [{ message: "独立结构检查拒绝" }] }) });
  try {
    await view.open();
    document.querySelector('[data-method="multivariate_linear_training@1"]').click();
    assert.equal(document.getElementById("apply-method").disabled, false);
    document.getElementById("apply-method").click(); await new Promise(setImmediate);
    assert.equal(edits, 0); assert.match(document.getElementById("method-message").textContent, /独立结构检查拒绝/);
    delayed = true; document.getElementById("apply-method").click();
    document.querySelector('#method-detail [data-field="features"] input').click();
    release({ valid: true, issues: [] }); await new Promise(setImmediate);
    assert.equal(edits, 0); assert.match(document.getElementById("method-message").textContent, /方法设置已变化/);
    delayed = false;
    valid = true; document.getElementById("apply-method").click(); await new Promise(setImmediate);
    assert.equal(edits, 1); assert.equal(plan.composition.nodes[0].component.code, "multivariate_linear_training");
    assert.match(messages.at(-1), /已实施计算方式/);
  } finally { dom.window.close(); }
});

test("用途表逐项说明人工与第三方取数，示例和历史来源不会伪装成已取数", () => {
  const dom = domEnvironment(), plan = structuredClone(standard.definition), catalog = structuredClone(inputCatalog);
  const binding = { kind: "variable_source", code: "weather_minimum", definition_version: "1.0.0", contract_sha256: "weather-sha", selectors: {}, value_nature: "estimated" };
  const weather = { code: "temperature_minimum_daily", name: "日最低气温", unit: "celsius", role: "covariate" };
  plan.variables.push(weather);
  plan.collection_requirements.push({ variable_code: weather.code, source: "third_party", catalog_binding: binding });
  Object.values(plan.input_recipes).find((r) => r.kind === "observations").variable_codes.push(weather.code);
  catalog.categories.find((c) => c.code === "third_party").children = [{ code: "weather", name: "气象", count: 1 }];
  catalog.items.push({ variable: weather, category: "third_party", subcategory: "weather", source: { name: "Open-Meteo 气象", binding: structuredClone(binding) }, execution: { available: true, channel: "source_snapshot" } });
  const view = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => catalog, onEdit() {}, onExample() {}, onTechnical() {}, validate() {} });
  try {
    view.loaded();
    const host = document.getElementById("wizard-role-table");
    assert.match(host.querySelector("tr").textContent, /数据提供方式/);
    const row = (name) => [...document.querySelectorAll("#wizard-role-table tr, #wizard-output-table tr")].find((line) => line.querySelector("td")?.textContent === name);
    assert.match(row("叶面积指数").textContent, /人工采集/);
    assert.match(row("叶面积指数").textContent, /人工采集任务.*实测记录/);
    assert.match(row("日最低气温").textContent, /第三方平台 · 气象/);
    assert.match(row("日最低气温").textContent, /Open-Meteo 气象/);
    assert.match(row("日最低气温").textContent, /平台采集/);
    view.setData(standard.observations, "synthetic");
    assert.match(host.textContent, /合成示例.*不表示.*真实资料/);
    binding.contract_sha256 = "retired-sha"; view.render();
    assert.match(row("日最低气温").textContent, /历史来源待核验/);
    assert.doesNotMatch(row("日最低气温").textContent, /Open-Meteo/);
    plan.collection_requirements = plan.collection_requirements.filter((r) => r.variable_code !== weather.code); view.render();
    assert.match(row("日最低气温").textContent, /未绑定来源/);
  } finally { dom.window.close(); }
});

test("未接通指标显示待接入及分类可添加数，不提供无效用途选择", () => {
  const dom = domEnvironment(), catalog = structuredClone(inputCatalog), plan = blankPlan();
  catalog.items.push({ key: "research_variable:gndvi@1.0.0", variable: { name: "报告覆盖区 GNDVI 均值", unit: "dimensionless", code: "gndvi" }, category: "platform_analysis", selectable: false, unit_kind: null,
    source: { name: "平台长势分析记录", binding: null, selection_schema: { properties: {} } }, execution: { available: false, reason: "尚未完成报告范围、日期与授权取数绑定" } });
  catalog.categories.find((c) => c.code === "platform_analysis").count = 1;
  mountSystemInputs({ catalog, getDefinition: () => plan, getRecords: () => recordMap, onEdit() {}, configure() { throw new Error("不能配置未接通指标"); }, notify() {} });
  try {
    document.querySelector('[data-category="platform_analysis"]').click();
    const card = document.querySelector(".input-catalog-card");
    assert.equal(card.querySelector("button").textContent, "待接入");
    assert.equal(card.querySelector("button").disabled, true);
    assert.equal(card.querySelectorAll("select").length, 0);
    assert.match(card.textContent, /授权取数绑定/);
    assert.match(document.querySelector('[data-category="platform_analysis"]').textContent, /已登记 1.*可添加 0/);
  } finally { dom.window.close(); }
});

test("已登记的计划来源和点位指标可通过真实点击加入设计，不冒充运行已接通", async () => {
  const dom = domEnvironment(), catalog = structuredClone(inputCatalog); let plan = blankPlan(), calls = 0;
  const entry = { key: "research_variable:planned_sensor@1.0.0", variable: { code: "planned_sensor", name: "计划传感器气温", unit: "celsius" }, category: "iot_platform", selectable: true, unit_kind: "point",
    source: { name: "物联网监测（待接入）", binding: { kind: "planned_source", value_nature: "observed" }, selection_schema: { properties: {} } }, execution: { available: false, reason: "设备取数待接入" } };
  catalog.items.push(entry);
  mountSystemInputs({ catalog, getDefinition: () => plan, getRecords: () => recordMap, onEdit(next) { plan = next; }, async configure() { calls++; return { variable: { ...entry.variable, role: "covariate" }, requirement: { variable_code: "planned_sensor", source: "business_system", unit_kind: "point", required_for: ["train"], catalog_binding: entry.source.binding } }; }, notify() {} });
  try {
    document.querySelector('[data-category="iot_platform"]').click();
    const card = document.querySelector(".input-catalog-card");
    assert.match(card.textContent, /设备取数待接入/); assert.equal(card.querySelector("button").disabled, false);
    card.querySelector("button").click(); await new Promise(setImmediate);
    assert.equal(calls, 1); assert.equal(plan.variables.at(-1).code, "planned_sensor");
    assert.equal(plan.collection_requirements.at(-1).unit_kind, "point");
    assert.equal(plan.collection_requirements.at(-1).catalog_binding.kind, "planned_source");
  } finally { dom.window.close(); }
});

test("土壤来源保留已选属性，历史版本与摘要均须准确匹配", () => {
  const binding = { kind: "variable_source", code: "soil_ph", definition_version: "1.0.0", contract_sha256: "soil-sha", selectors: {} };
  const catalog = { categories: [{ code: "third_party", name: "第三方数据", children: [{ code: "soil", name: "土壤" }] }], items: [
    { category: "third_party", subcategory: "soil", source: { name: "SoilGrids", binding, definition: { support: { temporal_support: "static" } } }, execution: { available: true, channel: "source_snapshot" } },
  ] };
  const requirement = { source: "third_party", catalog_binding: { ...binding, selectors: { depth: "5-15cm", statistic: "mean" } } };
  const result = inputProvision(requirement, catalog);
  assert.equal(result.label, "第三方数据 · 土壤");
  assert.match(result.details.join(" "), /SoilGrids.*土层：5-15cm.*统计方式：均值.*静态网格/);
  for (const key of ["kind", "code", "definition_version", "contract_sha256"]) {
    const history = structuredClone(requirement); history.catalog_binding[key] = "different";
    assert.equal(inputProvision(history, catalog).label, "历史来源待核验");
  }
});

test("原型的模型选择、配置导航与用途表修改同一份模型，错误校验保持可见", async () => {
  const dom = domEnvironment(); let plan = blankPlan(), checks = 0;
  const view = mountWizard({ getDefinition: () => structuredClone(plan), getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
    onEdit(value) { plan = value; view.render(); }, onExample() {}, onTechnical() {},
    async validate() { checks++; return { valid: false, issues: [{ message: "配置不合法", path: plan.responsible_user_id === " " ? ["responsible_user_id"] : ["evaluation", "target_codes"] }] }; } });
  try {
    assert.equal(document.getElementById("wizard-select").hidden, false);
    document.getElementById("select-model-next").click();
    document.getElementById("wizard-next").click();
    assert.equal(document.querySelector('[data-wizard-section="basic"]').hidden, false);
    assert.match(document.getElementById("wizard-error").textContent, /填写/);
    const basic = document.querySelector('[data-wizard-section="basic"]');
    assert.equal(basic.querySelectorAll('.wizard-fields input, .wizard-fields select, .wizard-fields textarea').length, 5);
    assert.equal(document.getElementById("wizard-variety"), null);
    const studyVersion = document.getElementById("wizard-study-version");
    assert.equal(studyVersion.readOnly, false);
    assert.equal(studyVersion.value, "");
    assert.equal(document.getElementById("wizard-objective").readOnly, true);
    assert.equal(document.getElementById("wizard-objective").value, "预测");
    assert.match(basic.textContent, /作物类型[\s\S]*主要输出/);
    const owner = document.getElementById("wizard-responsible-user-id");
    owner.value = "9007199254740993"; owner.dispatchEvent(new dom.window.Event("change"));
    assert.equal(plan.responsible_user_id, "9007199254740993");
    const version = document.getElementById("wizard-template-version");
    assert.equal(version.readOnly, true); assert.equal(version.value, "自定义");
    plan.layout.study_template = { id: "example-template", sha256: "exact-template" };
    view.setTemplate({ id: "example-template", sha256: "exact-template", revision: 7, title: "作物生长研究" });
    assert.equal(version.value, "作物生长研究 · v7");
    view.setTemplate({ id: "example-template", sha256: "wrong", revision: 8, title: "其他版本" });
    assert.equal(version.value, "模板版本待加载");
    delete plan.layout.study_template; view.render();
    assert.equal(version.value, "自定义");
    const name = document.getElementById("wizard-name"), question = document.getElementById("wizard-question");
    name.value = "原型交互验收"; name.dispatchEvent(new dom.window.Event("change"));
    question.value = "研究叶面积与生物量的预测关系"; question.dispatchEvent(new dom.window.Event("change"));
    document.getElementById("wizard-next").click();
    assert.equal(document.querySelector('[data-wizard-section="inputs"]').hidden, false);
    assert.equal(plan.name, "原型交互验收");
    plan = structuredClone(standard.definition); view.loaded();
    assert.equal(document.querySelector('[data-io-group="input"]').closest('[data-wizard-section]').dataset.wizardSection, "inputs");
    assert.equal(document.querySelector('[data-io-group="output"]').closest('[data-wizard-section]').dataset.wizardSection, "inputs");
    assert.match(document.querySelector('[data-stage="inputs"]').textContent, /模型输入与观测/);
    assert.equal(document.querySelector('[data-stage="targets"]'), null);
    assert.match(document.querySelector('[data-io-group="input"]').textContent, /模型输入/);
    assert.match(document.querySelector('[data-io-group="output"]').textContent, /预测输出/);
    assert.equal(document.querySelectorAll('#wizard-role-table select').length, 0);
    assert.match(document.getElementById("wizard-role-table").textContent, /同日多条观测 · 未设置/);
    assert.doesNotMatch(document.getElementById("wizard-role-table").textContent, /已知因素 X|实测预测目标 Y|标签 Y|因素 X/);
    document.querySelector('[data-stage="basic"]').click();
    const promote = (code) => {
      const control = document.querySelector("#wizard-primary-outputs select");
      control.value = code; control.dispatchEvent(new dom.window.Event("change"));
    };
    promote("canopy_cover");
    assert.ok(studySettings(plan).parameters.targets.includes("canopy_cover"));
    assert.ok(!studySettings(plan).parameters.features.includes("canopy_cover"));
    assert.ok(document.querySelector('[data-io-group="output"] [data-variable-code="canopy_cover"]'));
    const usage = inputUsageRows(plan).find((row) => row.variable.code === "canopy_cover");
    assert.equal(usage.application, false);
    const beforeFailure = structuredClone(plan);
    promote("tuber_dm_kg_ha");
    assert.deepEqual(plan, beforeFailure);
    assert.match(document.getElementById("wizard-error").textContent, /至少选择/);
    assert.ok(document.querySelector('[data-io-group="input"] [data-variable-code="tuber_dm_kg_ha"]'));
    document.querySelector('[data-stage="review"]').click();
    assert.equal(await view.check(), false); view.setData(standard.observations, "synthetic");
    assert.match(document.getElementById("wizard-check-result").textContent, /目标变量/);
    assert.equal(checks, 1);
    plan.responsible_user_id = " ";
    assert.equal(await view.check(), false);
    assert.match(document.getElementById("wizard-check-result").textContent, /负责人用户ID/);
    assert.equal(checks, 2);
    assert.equal(document.querySelector('[data-template="simulation"]'), null);
    assert.equal(document.querySelector('[data-template="vision"]'), null);
    assert.throws(() => changeInputRole(plan, "tuber_dm_kg_ha", "target"), /至少选择/);
  } finally { dom.window.close(); }
});

test("未选基础模型时采用因素后直接进入实际计算设置", () => {
  const dom = domEnvironment(), plan = blankPlan();
  plan.name = "土壤条件研究"; plan.question = "采用土壤指标后选择研究方法";
  addSystemInput(plan, {
    variable: { ...soilInput.variable, role: "covariate" },
    requirement: { code: soilInput.variable.code, variable_code: soilInput.variable.code,
      source: "third_party", unit_kind: "field_season", catalog_binding: soilInput.source.binding },
  });
  const original = structuredClone(plan);
  mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
    onEdit() {}, onExample() {}, onTechnical() {}, validate() { throw new Error("导航不应提交完整设计检查"); } });
  try {
    document.querySelector('[data-stage="inputs"]').click();
    assert.match(document.getElementById("wizard-role-table").textContent, /土壤 pH/);
    document.getElementById("wizard-next").click();
    assert.equal(location.hash, "#calculation", document.getElementById("wizard-error").textContent);
    assert.equal(document.querySelector('[data-wizard-section="inputs"]').hidden, true);
    assert.equal(document.querySelector('[data-wizard-section="calculation"]').hidden, false);
    assert.equal(document.getElementById("wizard-error").hidden, true);
    document.getElementById("wizard-next").click();
    assert.equal(location.hash, "#calculation");
    assert.match(document.getElementById("wizard-error").textContent, /从模型目录选择/);
    assert.deepEqual(plan, original);
  } finally { dom.window.close(); }
});

test("研究配置只选择作物，换作物清除历史品种且不读取品种目录", async () => {
  const dom = domEnvironment(); let plan = structuredClone(standard.definition), wizard;
  plan.crop_code = "maize"; plan.crop_variety_no = "legacy-variety";
  const calls = [];
  try {
    wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
      onEdit(value) { plan = value; wizard.render(); }, onExample() {}, onTechnical() {},
      async request(path) {
        calls.push(path);
        if (path.endsWith("crop-types")) return { items: [{ crop_code: "maize", name: "玉米" }, { crop_code: "potato", name: "马铃薯" }] };
        return { status: "unavailable", items: [], categories: [], unresolved: [] };
      },
    });
    await new Promise(setImmediate);
    assert.equal(document.getElementById("wizard-variety"), null);
    const crop = document.getElementById("wizard-crop"); crop.value = "potato"; crop.dispatchEvent(new dom.window.Event("change"));
    await new Promise(setImmediate);
    assert.equal(plan.crop_code, "potato"); assert.equal(plan.crop_variety_no, undefined);
    assert.ok(calls.every((path) => !path.endsWith("/varieties")));
  } finally { dom.window.close(); }
});
test("检查与采样计划分别导航，按行编辑后在初始化保存", async () => {
  const dom = domEnvironment(); let plan = structuredClone(standard.definition), wizard, saved;
  const select = document.getElementById("wizard-crop");
  const item = { item_code: "manual_obs_maize", item_version: "draft.1", display_name: "玉米植株与穗粒",
    is_automatic: false, requires_sampling_points: false, indicators: [{ name: "冠层覆盖度" }] };
  const edit = (value) => { plan = value; wizard.render(); };
  const library = mountSystemInputs({ catalog: inputCatalog, getDefinition: () => plan, getRecords: () => recordMap,
    onEdit: edit, notify() {}, configure() { assert.fail("修改已有指标的聚合无需重新采用来源"); } });
  const targetCard = () => [...document.querySelectorAll(".input-catalog-card")].find((card) => card.querySelector("h3").textContent === "叶面积指数");
  const setAggregation = (value) => {
    const select = targetCard().querySelector("[data-daily-aggregation]");
    select.value = value; select.dispatchEvent(new dom.window.Event("change"));
    targetCard().querySelector("[data-save-daily-aggregation]").click();
  };
  try {
    wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
      onEdit: edit, onChooseIndicators: (role) => library.setAdoptionRole(role),
      onSave: async () => { saved = structuredClone(plan); return { revision: 1 }; },
      validate: async () => ({ valid: true }), async request(path, body) {
        if (path.endsWith("crop-types")) return { items: [{ crop_code: "maize", name: "玉米" }] };
        if (path.endsWith("/maize/growth-stages")) return { crop_code: "maize", status: "approved",
          template_sha256: "a".repeat(64), note: "作物模板的阶段说明", sources: [{ title: "BBCH 阶段依据", url: "https://example.org/bbch.pdf" }],
          items: [{ code: "leaf_development", name: "展叶期", description: "观察叶片展开", applicability: "按实测判定" }] };
        assert.equal(body.crop_code, "maize"); assert.ok(body.indicators.length > 0);
        return { categories: [{ items: [item] }], unresolved: [] };
      },
    });
    await new Promise(setImmediate);
    select.value = "maize"; select.dispatchEvent(new dom.window.Event("change"));
    assert.equal(plan.crop_code, "maize");
    document.getElementById("open-output-library").click();
    assert.equal(targetCard().querySelector("[data-daily-aggregation]").value, "");
    assert.equal(targetCard().querySelector("[data-save-daily-aggregation]").disabled, true);
    setAggregation("std");
    document.getElementById("close-indicator-library").click();
    document.querySelector('[data-stage="inputs"]').click();
    assert.match(document.querySelector('#wizard-output-table [data-variable-code="lai"]').textContent, /同日多条观测 · 标准差/);
    assert.equal(document.querySelector('[data-wizard-section="inputs"] [data-daily-aggregation]'), null);
    assert.equal(document.querySelector('[data-wizard-section="sources"] [data-daily-aggregation]'), null);
    wizard.openReview();
    assert.equal(await wizard.check(), true);
    assert.equal(document.querySelector("#wizard-review #wizard-collection-items"), null);
    assert.equal(plan.collection_plan, undefined);
    document.getElementById("wizard-next-sampling").click(); await new Promise(setImmediate);
    assert.equal(location.hash, "#sampling");
    assert.equal(document.querySelector('[aria-current="step"][data-stage]').dataset.stage, "sampling");
    assert.equal(plan.collection_plan[0].item_version, "draft.1");
    assert.match(document.getElementById("wizard-collection-items").textContent, /玉米植株与穗粒.*冠层覆盖度/);
    assert.match(document.getElementById("wizard-collection-status").textContent, /共 1 个采集项/);
    const editor = document.getElementById("wizard-collection-editor");
    assert.match(editor.textContent, /玉米植株与穗粒/);
    assert.equal(document.querySelector("[data-collection-edit]").getAttribute("aria-pressed"), "true");
    const interval = editor.querySelector('input[type="number"]');
    interval.value = "3";
    assert.equal(editor.querySelector('input[type="date"]'), null);
    const windows = document.querySelector('#wizard-observation-windows form');
    windows.querySelector('[name="start_month_day"]').value = "04-03";
    windows.querySelector('[name="end_month_day"]').value = "04-07";
    windows.dispatchEvent(new window.Event("submit", { bubbles: true, cancelable: true }));
    // 保存共享窗口会更新当前编辑面板，随后设置本项频率和阶段。
    editor.querySelector('input[type="number"]').value = "3";
    editor.querySelector('[name="collector_ref"]').value = "428";
    const stageMode = [...editor.querySelectorAll("select")].find((select) => select.value === "all");
    stageMode.value = "selected"; stageMode.dispatchEvent(new window.Event("change", { bubbles: true }));
    assert.equal(editor.querySelector(".sampling-stage-options").hidden, false);
    assert.match(editor.textContent, /各阶段参考天数在品种登记时填写/);
    assert.match(editor.textContent, /作物模板的阶段说明/);
    assert.equal(editor.querySelector('a[href="https://example.org/bbch.pdf"]').rel, "noopener noreferrer");
    assert.match(editor.querySelector('.sampling-stage-options label').title, /观察叶片展开.*按实测判定/);
    editor.querySelector('.sampling-stage-options input[value="leaf_development"]').click();
    assert.equal(plan.collection_plan[0].interval_days, 3);
    assert.equal(plan.collection_plan[0].frequency_mode, undefined);
    editor.querySelector('button[type="submit"]').click();
    assert.equal(editor.querySelector('[name="interval_days"]').disabled, false);
    assert.match(document.getElementById("wizard-collection-items").textContent, /每 3 天/);
    document.querySelector('[data-stage="initialize"]').click();
    document.getElementById("wizard-save-design").click(); await new Promise(setImmediate);
    assert.equal(saved, undefined);
    assert.equal(location.hash, "#sampling");
    document.getElementById("wizard-next-initialize").click(); await new Promise(setImmediate);
    assert.equal(location.hash, "#review");
    document.getElementById("wizard-next-sampling").click(); await new Promise(setImmediate);
    assert.equal(location.hash, "#initialize");
    assert.equal(saved, undefined);
    document.getElementById("wizard-save-design").click(); await new Promise(setImmediate);
    assert.equal(saved.collection_plan[0].interval_days, 3);
    assert.deepEqual(saved.collection_timing, { version: "2.0" });
    assert.equal(saved.collection_plan[0].execution_window, undefined);
    assert.deepEqual(saved.observation_windows, [{ start_month_day: "04-03", end_month_day: "04-07" }]);
    assert.deepEqual(saved.collection_plan[0].growth_stages, { mode: "selected",
      template_sha256: "a".repeat(64), stage_codes: ["leaf_development"] });
    assert.equal(saved.collection_requirements.find((entry) => entry.variable_code === "lai").daily_aggregation, "std");
    plan = structuredClone(saved); wizard.loaded();
    document.querySelector('[data-stage="basic"]').click();
    document.getElementById("open-output-library").click();
    assert.equal(targetCard().querySelector("[data-daily-aggregation]").value, "std");
    setAggregation("median");
    assert.equal(plan.collection_requirements.find((entry) => entry.variable_code === "lai").daily_aggregation, "median");
    setAggregation("");
    assert.equal(plan.collection_requirements.find((entry) => entry.variable_code === "lai").daily_aggregation, "median");
    assert.deepEqual(plan.collection_plan, saved.collection_plan);
    assert.deepEqual(plan.evaluation.target_codes, saved.evaluation.target_codes);
  } finally { dom.window.close(); }
});

test("回读已保存采样计划时，每行先显示保存值，再补充目录详情", async () => {
  const dom = domEnvironment(), plan = structuredClone(standard.definition);
  try {
    plan.crop_code = "maize";
    plan.collection_plan = [{ item_code: "manual_obs_maize", item_version: "draft.1", enabled: true, interval_days: 7 }];
    let resolveDirectory;
    const directory = new Promise((finish) => { resolveDirectory = finish; });
    history.replaceState(null, "", "#sampling");
    const wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
      onEdit() { assert.fail("读取保存方案时不能修改采样计划"); }, validate: async () => ({ valid: true }),
      request: (url) => url.endsWith("crop-types") ? Promise.resolve({ items: [{ crop_code: "maize", name: "玉米" }] }) : directory });
    const items = document.getElementById("wizard-collection-items");
    assert.match(items.textContent, /每 7 天/);
    resolveDirectory({ categories: [{ items: [{ ...plan.collection_plan[0], display_name: "玉米植株与穗粒", indicators: [] }] }], unresolved: [] });
    await new Promise(setImmediate);
    wizard.render();
    assert.match(items.textContent, /玉米植株与穗粒.*每 7 天/);
  } finally { dom.window.close(); }
});

test("非训练研究发送分析操作，真实成果展示统计值且保留独立样本提示", async () => {
  const analysis = await sample("analysis"), dom = domEnvironment();
  try {
    mountWizard({ getDefinition: () => analysis.definition, getRecords: () => recordMap,
      onEdit() {}, onExample() {}, onTechnical() {}, validate() {} });
    const outputGroup = document.getElementById("wizard-output-table");
    assert.match(outputGroup.textContent, /预期成果可在「计算与检验设置」中查看/);
    assert.match(document.getElementById("wizard-review-summary").textContent, /目标指标与成果summary/);
    assert.doesNotMatch(outputGroup.textContent, /预测输出|训练和验证时需要/);
    assert.equal(outputGroup.querySelectorAll("button, select").length, 0);
    assert.deepEqual(runOperation(analysis.definition), { operation: "analyze" });
    assert.deepEqual(runOperation(direct.definition), {});
    const summary = JSON.parse(await readFile(new URL("../components/descriptive_statistics/examples/expected-summary.json", import.meta.url), "utf8"));
    const host = document.getElementById("run-output");
    assert.equal(renderSummary(host, summary), true);
    assert.match(host.textContent, /多天观测不等于多个独立试验单位/);
    assert.deepEqual([...host.querySelectorAll("tr")[1].querySelectorAll("td")].map((v) => v.textContent), ["叶面积指数 · m²/m²", "3", "1", "3", "2", "1"]);
    assert.equal(renderSummary(host, { format: "unknown" }), false);
  } finally { dom.window.close(); }
});

test("采集汇总区分同点不同样株或样方，并安全显示样本引用", () => {
  const dom = domEnvironment();
  try {
    const host = document.getElementById("run-output");
    const summaries = ["plant", "quadrat"].flatMap((kind) => ["A", "B"].map((sample) => ({
      object: { field_ref: "地块", season_ref: "春播" }, point_ref: "点位", variety_no: "品种",
      unit_kind: kind, sample_ref: `${kind}-<b>${sample}</b>`, variable_code: "mass", unit: "g_plant",
      period_start: "2025-04-01", period: "week", operation: "mean", value: sample === "A" ? 10 : 20,
    })));
    renderCollectionReport(host, { report_summaries: summaries, missing_report_indicators: [] }, []);
    const objects = [...host.querySelectorAll("tr")].slice(1).map((row) => row.children[1].textContent);
    assert.equal(new Set(objects).size, 4);
    for (const item of summaries) assert.ok(objects.some((text) => text.includes(item.sample_ref)));
    assert.ok(objects.some((text) => text.includes("单株")));
    assert.ok(objects.some((text) => text.includes("样方")));
    assert.equal(host.querySelector("b"), null);
  } finally { dom.window.close(); }
});

test("运行展示独立采集汇总、观测范围与未完成指标", () => {
  const dom = domEnvironment();
  try {
    const host = document.getElementById("run-output");
    host.append(document.createTextNode("预测结果"));
    renderCollectionReport(host, { report_summaries: [{ object: { field_ref: "地块 A", season_ref: "春播" },
      variable_code: "height_cm", point_ref: "点位 1", variety_no: "品种甲", period_start: "2025-04-01",
      period: "day", operation: "mean", value: 105, unit: "cm" }], missing_report_indicators: ["lai"] },
    [{ code: "height_cm", name: "株高" }, { code: "lai", name: "叶面积指数" }]);
    assert.match(host.textContent, /预测结果.*采集指标汇总.*株高.*地块 A.*点位 1.*品种甲.*每日均值.*105 cm.*待补资料.*叶面积指数/);
  } finally { dom.window.close(); }
});

test("新方案的节点目标可选同一标准列，旧方案仍按全局角色限制", () => {
  const dom = domEnvironment(), plan = structuredClone(standard.definition);
  try {
    plan.variables.forEach((v) => { v.role = "covariate"; });
    const node = plan.composition.nodes[0], schema = recordMap.get("multivariate_linear_training@1").research_contract.request_schema;
    const render = () => parameters(plan, node, schema, "regression_config", () => {});
    assert.equal(render().querySelectorAll('[data-targets="canopy_cover"]').length, 0);
    plan.schema_version = "1.5";
    assert.equal(render().querySelectorAll('[data-targets="canopy_cover"]').length, 1);
  } finally { dom.window.close(); }
});

test("实际串联按数据依赖分为五层，输入排列与重复边不影响计算先后", () => {
  const flow = describe(chain.definition, recordMap);
  const items = [...flow.outputs, ...flow.models.toReversed(), ...flow.inputs.filter((v) => v.kind !== "parameter")];
  const keys = new Set(items.map((v) => v.key));
  const edges = flow.edges.filter(([a, b]) => keys.has(a) && keys.has(b));
  const result = dependencyLayers(items, [...edges, edges[0]]);
  assert.equal(result.layers.length, 5);
  for (const [from, to] of edges) assert.ok(result.depth.get(from) < result.depth.get(to));
  assert.deepEqual(result.layers.slice(1, 4).map((layer) => layer[0].code), ["baseline", "merge", "regression"]);
});

test("分支保留并行层，循环及失效引用给出明确失败", () => {
  const items = ["out", "b", "source", "a"].map((key) => ({ key }));
  const result = dependencyLayers(items, [["source", "a"], ["source", "b"], ["a", "out"], ["b", "out"]]);
  assert.equal(result.depth.get("a"), result.depth.get("b"));
  assert.throws(() => dependencyLayers(items, [["a", "b"], ["b", "a"]]), /循环/);
  assert.throws(() => dependencyLayers(items, [["absent", "a"]]), /不存在/);
});

test("正交连接保留真实端点，跨层通道从节点下方通过", () => {
  for (const options of [{}, { bypass: 340 }]) {
    const points = orthogonalPoints({ x: 230, y: 70 }, { x: 780, y: 210 }, options);
    assert.deepEqual(points[0], { x: 230, y: 70 });
    assert.deepEqual(points.at(-1), { x: 780, y: 210 });
    for (let i = 1; i < points.length; i++) assert.ok(points[i - 1].x === points[i].x || points[i - 1].y === points[i].y);
    if (options.bypass) assert.ok(points.some((point) => point.y === 340));
  }
});

test("默认关系来自真实配置，隐藏的对齐仍保留在原图且可追溯", () => {
  const before = structuredClone(chain.definition);
  const result = modelingSteps(chain.definition, recordMap);
  assert.equal(result.steps.length, 2);
  assert.match(result.steps[0].formula[0], /历史株高趋势估计/);
  assert.match(result.steps[1].formula[0], /NDVI/);
  assert.match(result.steps[1].formula[0], /土壤/);
  assert.deepEqual(chain.definition, before);
  assert.equal(chain.definition.composition.nodes.length, 3);
});

test("修改目标与因素更新同一研究合同，目标不会留在输入因素中", async () => {
  const plan = editStudy(direct.definition, { targets: ["ndvi"], features: ["day", "height", "ndvi", "temperature"] });
  assert.deepEqual(studySettings(plan).parameters.features, ["day", "height", "temperature"]);
  assert.deepEqual(plan.evaluation.target_codes, ["ndvi"]);
  assert.equal(plan.variables.find((v) => v.code === "height").role, "covariate");
  assert.equal(plan.variables.find((v) => v.code === "ndvi").role, "target");
  assert.deepEqual(direct.definition.input_recipes.regression_config.value.targets, ["height", "leaf_area"]);
  if (process.env.MODARCHITECT_UI_EDITED_PLAN) await writeFile(process.env.MODARCHITECT_UI_EDITED_PLAN, JSON.stringify(plan));
});

test("至少一个目标和因素，历史时间顺序及实测来源不能因易用表单而丢失", () => {
  assert.throws(() => editStudy(direct.definition, { targets: [] }), /实测/);
  assert.throws(() => editStudy(direct.definition, { features: [] }), /因素/);
  assert.throws(() => editStudy(chain.definition, { fitThrough: "2026-06-10" }), /早于/);
  assert.throws(() => editStudy(chain.definition, { targets: ["prior_height"] }), /实测|估计/);
  const changed = editStudy(chain.definition, { features: ["ndvi", "temperature"] });
  assert.deepEqual(studySettings(changed).parameters.features, ["prior_height", "ndvi", "temperature"]);
});

test("未知及伪装成已知结构的图不会被引导表单覆盖", () => {
  const plan = structuredClone(chain.definition);
  plan.composition.nodes[1].bindings.find((b) => b.port === "forecast").source.port = "other";
  assert.equal(studySettings(plan), null);
  assert.equal(modelingSteps(plan, recordMap).steps.length, 3);
  assert.throws(() => editStudy(plan, { features: ["ndvi"] }), /自定义/);
  const experimental = structuredClone(direct.definition);
  experimental.variables[2].role = "group";
  assert.equal(studySettings(experimental), null);
  const runtime = structuredClone(direct.definition);
  runtime.input_recipes.regression_config.runtime_fields.training_end = "cutoff_date";
  assert.equal(studySettings(runtime), null);
});

test("日期分组区分拟合、训练、留出和完整对象身份", () => {
  assert.deepEqual(dataPeriods(direct.definition, direct.observations), {
    first: "2026-04-01", last: "2026-05-30", rows: 60, objects: 1, history: null, training: 40, holdout: 20,
  });
  const result = dataPeriods(chain.definition, chain.observations);
  assert.deepEqual([result.history, result.training, result.holdout], [45, 25, 20]);
  const table = structuredClone(chain.observations);
  table.rows[0].object.season_ref = "other-season";
  assert.equal(dataPeriods(chain.definition, table).objects, 2);
});

test("预测表单只要求原始已知因素，派生量由上游模型计算", () => {
  const make = (value, plan = value.definition) => ({ plan, input_columns: value.observations.columns });
  assert.deepEqual(predictionColumns(make(chain)).map((v) => v.code), ["day", "ndvi", "soil_water", "temperature"]);
  const plan = editStudy(direct.definition, { targets: ["ndvi"], features: ["height", "temperature"] });
  assert.deepEqual(predictionColumns(make(direct, plan)).map((v) => v.code), ["height", "temperature"]);
});

function domEnvironment() {
  const dom = new JSDOM(html, { url: "http://localhost/designer/" });
  Object.assign(globalThis, { window: dom.window, document: dom.window.document, location: dom.window.location,
    history: dom.window.history, localStorage: dom.window.localStorage, Option: dom.window.Option,
    matchMedia: () => ({ matches: false }),
    ResizeObserver: class { observe() {} } });
  document.fonts = { ready: Promise.resolve() };
  dom.window.HTMLElement.prototype.scrollIntoView = function () {};
  return dom;
}

test("研究表单的真实勾选事件更新公式，并在无目标时恢复有效状态", () => {
  const dom = domEnvironment(); let plan = structuredClone(direct.definition), message;
  const view = mountModeling({ getDefinition: () => plan, getRecords: () => recordMap,
    onEdit(value) { plan = value; view.render(); }, onExample() {}, onTechnical() {}, notify(value) { message = value; } });
  view.render(); view.setData(direct.observations);
  const feature = [...document.querySelectorAll("#modeling-settings fieldset:nth-of-type(2) input")].find((input) => input.value === "temperature");
  feature.checked = false; feature.dispatchEvent(new dom.window.Event("change"));
  assert.ok(!studySettings(plan).parameters.features.includes("temperature"));
  assert.ok(!document.querySelector(".modeling-formula").textContent.includes("气温"));
  for (const code of ["leaf_area", "height"]) {
    const input = [...document.querySelectorAll("#modeling-settings fieldset:first-of-type input")].find((value) => value.value === code);
    input.checked = false; input.dispatchEvent(new dom.window.Event("change"));
  }
  assert.match(message, /至少/);
  assert.equal(document.querySelectorAll("#modeling-settings fieldset:first-of-type input:checked").length, 1);
  dom.window.close();
});

test("创建页不再加载模板目录，组件初始化独立完成", async () => {
  const dom = domEnvironment(), previous = globalThis.fetch; let release;
  const componentReply = new Promise((resolve) => { release = resolve; });
  const reply = (value) => Response.json(value);
  globalThis.fetch = async (url) => {
    const path = new URL(url, location.href).pathname;
    if (path === "/api/v1/workspace/study-templates") return reply({ items: [{ id: "available-study", title: "可浏览的现成方案" }] });
    if (path === "/api/v1/model-center/components") return componentReply;
    if (path === "/api/v1/model-center/research-inputs") return reply(inputCatalog);
    if (path === "/api/v1/model-center/research-rules") return reply({ rules: [] });
    return reply({ items: [] });
  };
  const loading = import(new URL("studio.js?independent-directory", directory));
  try {
    await new Promise(setImmediate);
    assert.equal(document.getElementById("study-template-list"), null);
    assert.equal(document.querySelector('[data-study-template="available-study"]'), null);
    assert.match(document.getElementById("stage-loading").textContent, /正在读取组件目录/);
  } finally {
    release(reply({ total: records.length, page_size: 100, items: records }));
    await loading; await new Promise(setImmediate); globalThis.fetch = previous; dom.window.close();
  }
});

test("完整页面从引导入口载入、编辑并保存同一方案，组件视图保留实际五层", async () => {
  const dom = domEnvironment(); const calls = [], saved = new Map(), published = new Map();
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, options = {}) => {
    const parsed = new URL(url, location.href), path = parsed.pathname, body = options.body && JSON.parse(options.body);
    calls.push({ path, method: options.method || "GET", body });
    let value;
    if (path === "/api/v1/model-center/components") value = { total: records.length, page_size: 100, items: records };
    else if (path === "/api/v1/model-center/research-inputs") value = inputCatalog;
    else if (path === "/api/v1/model-center/research-rules") value = { version: "1.0", rules: [] };
    else if (path.startsWith("/api/v1/model-center/components/")) value = records.find((v) => v.definition.code === path.split("/").at(-1));
    else if (path.endsWith("/session")) value = { workspace: "test" };
    else if (path.endsWith("/examples/chain")) {
      value = structuredClone(chain); value.definition.layout.designer_positions = { "node:regression": { x: .1, y: .1 } };
    }
    else if (path.endsWith("/validate")) value = { check: { valid: true, issues: [], compiled: {} } };
    else if (path === "/api/v1/workspace/plans" && options.method === "POST") {
      value = { design_id: "saved-study", draft_id: "first-draft", draft_state: "draft", revision: 1, configuration: { definition: body.definition }, observations: body.observations, data_kind: body.data_kind }; saved.set(value.design_id, value);
    } else if (path === "/api/v1/workspace/plans/saved-study" && options.method === "PUT") {
      assert.equal(saved.get("saved-study").draft_state, "draft");
      value = { ...saved.get("saved-study"), revision: body.expected_revision + 1, configuration: { definition: body.definition } }; saved.set(value.design_id, value);
    } else if (path === "/api/v1/workspace/plans/saved-study/publish") {
      const current = saved.get("saved-study");
      value = { design_version_id: "published-version", version_name: "1.0.0" };
      published.set(value.design_version_id, structuredClone(current.configuration.definition));
      Object.assign(current, { draft_state: "published", published_version_id: value.design_version_id, latest_version: value });
    } else if (path === "/api/v1/workspace/plans/saved-study") value = saved.get("saved-study");
    else if (path === "/api/v1/workspace/design-versions/published-version/drafts") {
      assert.ok(options.headers["Idempotency-Key"]);
      const current = saved.get("saved-study");
      Object.assign(current, { draft_id: "second-draft", draft_state: "draft", base_version_id: "published-version", published_version_id: null, revision: current.revision + 1 });
      value = current;
    } else if (path.endsWith("/plans") || path.endsWith("/models") || path.endsWith("/runs")) value = { items: [] };
    else throw new Error("Unexpected test request " + path);
    return Response.json(value);
  };
  const waitFor = async (condition) => {
    for (let attempt = 0; attempt < 80; attempt++) { if (condition()) return; await new Promise((resolve) => setTimeout(resolve, 10)); }
    throw new Error("Page did not reach expected state: " + document.getElementById("workspace-status").textContent);
  };
  try {
    await import(new URL("studio.js?dom-integration", directory));
    await waitFor(() => document.getElementById("workspace-status").textContent.includes("个人工作区已连接"));
    assert.equal(document.querySelectorAll("#input-categories button").length, 4);
    assert.equal(document.querySelector("#upload-observations, #observation-file, #download-observations"), null);
    document.getElementById("start-chain").click();
    await waitFor(() => saved.size === 1 && !document.getElementById("cloud-save").disabled);
    assert.equal(document.querySelectorAll("#modeling-flow > li").length, 2);
    assert.equal(document.querySelector("#observation-table input, #observation-table textarea"), null);
    assert.equal(document.getElementById("technical-workspace").hidden, true);
    assert.equal(document.querySelectorAll("#graph .lane").length, 5);
    assert.equal(document.querySelectorAll("#graph [data-source$='_config']").length, 0);
    assert.equal(document.querySelectorAll("#graph .graph-settings").length, 3);
    document.getElementById("technical-toggle").click();
    assert.equal(document.getElementById("technical-workspace").hidden, false);
    assert.equal(document.getElementById("technical-toggle").getAttribute("aria-expanded"), "true");
    assert.ok(saved.get("saved-study").configuration.definition.layout.designer_positions);
    document.getElementById("auto-layout").click();
    const name = document.querySelector("#modeling-settings .modeling-date input");
    name.value = "易用性验证方案"; name.dispatchEvent(new dom.window.Event("change"));
    document.getElementById("technical-toggle").click();
    document.getElementById("component-library-link").click();
    assert.equal(document.getElementById("technical-workspace").hidden, false);
    const factor = [...document.querySelectorAll("#modeling-settings fieldset:nth-of-type(2) input")].find((value) => value.value === "temperature");
    factor.checked = false; factor.dispatchEvent(new dom.window.Event("change"));
    document.getElementById("cloud-save").click();
    await waitFor(() => saved.get("saved-study").revision === 2 && !document.getElementById("cloud-save").disabled);
    const last = calls.findLast((call) => call.method === "PUT");
    assert.equal(last.body.expected_revision, 1);
    assert.equal(last.body.definition.name, "易用性验证方案");
    assert.equal(last.body.definition.layout.designer_positions, undefined);
    assert.ok(!last.body.definition.input_recipes.regression_config.value.features.includes("temperature"));
    assert.equal(last.body.observations.rows.length, 90);
    assert.equal(document.querySelectorAll("#modeling-flow > li").length, 2);
    await waitFor(() => !document.getElementById("research-inspection").hasAttribute("aria-busy"));
    document.getElementById("wizard-save-design").click();
    await waitFor(() => saved.get("saved-study").draft_state === "published" && !document.getElementById("cloud-save").disabled);
    assert.ok(document.getElementById("wizard-name").matches(":disabled"));
    assert.match(document.getElementById("draft-lifecycle-status").textContent, /已发布.*只读/);
    const originalVersion = structuredClone(published.get("published-version"));
    document.getElementById("open-version-draft").click();
    await waitFor(() => saved.get("saved-study").draft_id === "second-draft" && !document.getElementById("wizard-name").matches(":disabled") && !document.getElementById("cloud-save").disabled);
    const editedName = document.getElementById("wizard-name");
    editedName.value = "新草稿"; editedName.dispatchEvent(new dom.window.Event("change"));
    document.getElementById("cloud-save").click();
    await waitFor(() => saved.get("saved-study").configuration.definition.name === "新草稿" && !document.getElementById("cloud-save").disabled);
    assert.deepEqual(published.get("published-version"), originalVersion);
    await waitFor(() => !document.getElementById("research-inspection").hasAttribute("aria-busy"));
  } finally { globalThis.fetch = originalFetch; dom.window.close(); }
});

test("真实创建页按准确方案读取平台流程标题，旧运行迟到回包不覆盖新运行或当前编辑", async () => {
  const fixture = JSON.parse(await readFile(new URL("../docs/examples/research-flow-data-entry.fixture.json", import.meta.url), "utf8"));
  const dom = domEnvironment(), originalFetch = globalThis.fetch, pending = [], calls = [];
  globalThis.ResizeObserver = class { observe() {} disconnect() {} };
  const flowRecords = [...new Map([...records, ...fixture.component_records].map((value) => [value.definition.code + "@" + value.definition.revision, value])).values()];
  const plan = structuredClone(fixture.definition); delete plan.layout.study_template; plan.name = "当前研究";
  const first = structuredClone(plan); first.name = "旧运行一";
  const second = structuredClone(plan); second.name = "旧运行二";
  const runs = [first, second].map((value, index) => ({ run_id: "history-" + index, design_version_id: "version-" + index,
    kind: "train", status: "failed", created_at: "2026-12-01T10:00:00Z", result_json: null }));
  const response = (value) => Response.json(value);
  const checked = (definition) => {
    const inspection = structuredClone(fixture.inspection);
    inspection.flow_presentation.stages.find((stage) => stage.code === "dataset").title = definition.name + "的平台划分名称";
    return { check: { valid: true, issues: [], compiled: {} }, inspection };
  };
  history.replaceState({}, "", "?study=flow-study");
  globalThis.fetch = async (url, options = {}) => {
    const path = new URL(url, location.href).pathname, body = options.body && JSON.parse(options.body);
    calls.push({ path, body });
    if (path === "/api/v1/model-center/components") return response({ total: flowRecords.length, page_size: 100, items: flowRecords });
    if (path === "/api/v1/model-center/research-inputs") return response(fixture.input_catalog);
    if (path === "/api/v1/model-center/research-rules") return response({ version: "1.0", rules: [] });
    if (path.startsWith("/api/v1/model-center/components/")) return response(flowRecords.find((value) => value.definition.code === path.split("/").at(-1) && value.definition.revision === Number(new URL(url, location.href).searchParams.get("revision"))));
    if (path.endsWith("/session")) return response({ workspace: "test" });
    if (path.endsWith("/validate")) {
      if (["旧运行一", "编辑后的当前研究"].includes(body.name)) return new Promise((resolve) => pending.push(() => resolve(response(checked(body)))));
      return response(body.composition.nodes.length ? checked(body) : { check: { valid: true, issues: [], compiled: {} } });
    }
    if (path === "/api/v1/workspace/plans/flow-study") return response({ design_id: "flow-study", draft_id: "draft", draft_state: "draft", revision: 1,
      configuration: { definition: plan }, observations: null, data_kind: "user_supplied" });
    const run = runs.find((value) => path === "/api/v1/workspace/runs/" + value.run_id);
    if (run) return response(run);
    const index = runs.findIndex((value) => path === "/api/v1/workspace/runs/" + value.run_id + "/plan");
    if (index >= 0) return response(index ? second : first);
    if (path.endsWith("/runs")) return response({ items: runs });
    if (path.endsWith("/plans") || path.endsWith("/models")) return response({ items: [] });
    throw new Error("Unexpected flow test request " + path);
  };
  const waitFor = async (condition) => {
    for (let attempt = 0; attempt < 150; attempt++) { if (condition()) return; await new Promise((resolve) => setTimeout(resolve, 10)); }
    throw new Error("流程页面未达到预期状态：" + document.getElementById("public-research-flow").textContent);
  };
  const title = () => document.querySelector('#public-research-flow [data-flow-stage="dataset"] h3')?.textContent;
  const selectRun = async (id) => {
    const select = document.getElementById("cloud-runs"); select.value = id;
    select.dispatchEvent(new dom.window.Event("change"));
    await waitFor(() => !document.getElementById("cloud-save").disabled && calls.some((call) => call.path.endsWith("/runs/" + id + "/plan")));
  };
  try {
    await import(new URL("studio.js?flow-presentation-integration", directory));
    await waitFor(() => title() === "当前研究的平台划分名称");
    assert.equal(document.querySelectorAll('#public-research-flow [data-flow-stage]').length, 6);
    await selectRun("history-0"); await waitFor(() => pending.length > 0);
    assert.notEqual(title(), "当前研究的平台划分名称");
    await selectRun("history-1"); await waitFor(() => title() === "旧运行二的平台划分名称");
    for (const resolve of pending.splice(0)) resolve(); await new Promise(setImmediate);
    assert.equal(title(), "旧运行二的平台划分名称");
    const name = document.getElementById("wizard-name"); name.value = "编辑后的当前研究";
    name.dispatchEvent(new dom.window.Event("change"));
    assert.notEqual(title(), "旧运行二的平台划分名称");
    await waitFor(() => pending.length > 0);
    assert.equal(document.querySelector('#public-research-flow [data-flow-stage^="data-entry:"]'), null);
    for (const resolve of pending.splice(0)) resolve();
    await waitFor(() => title() === "编辑后的当前研究的平台划分名称");
    assert.equal(document.querySelectorAll('#public-research-flow [data-flow-stage]').length, 6);
    assert.ok(calls.some((call) => call.path.endsWith("/validate") && call.body?.name === "旧运行二"));
    assert.equal(plan.name, "当前研究");
  } finally { for (const resolve of pending) resolve(); globalThis.fetch = originalFetch; dom.window.close(); }
});

test("系统输入建立双目标模型，新增因素与目标同步实际参数而不发明变量", () => {
  const plan = blankPlan();
  const add = (code, role) => {
    const variable = structuredClone(standard.definition.variables.find((v) => v.code === code)); variable.role = role;
    const requirement = standard.definition.collection_requirements.find((r) => r.variable_code === code);
    addSystemInput(plan, { variable, requirement });
  };
  add("lai", "target"); add("canopy_cover", "covariate");
  buildInputModel(plan, recordMap, "2026-05-10");
  add("agb_kg_ha", "target"); add("tuber_dm_kg_ha", "covariate");
  const context = studySettings(plan);
  assert.deepEqual(context.parameters.targets, ["lai", "agb_kg_ha"]);
  assert.deepEqual(context.parameters.features, ["canopy_cover", "tuber_dm_kg_ha"]);
  assert.equal(plan.schema_version, "1.5");
  assert.ok(plan.collection_requirements.every((r) => r.catalog_binding));
  assert.throws(() => add("lai", "target"), /已在方案/);
});

test("四类输入真实点击选入固定指标，第三方属性必须逐项明确选择", async () => {
  const dom = domEnvironment(); let plan = blankPlan(); const calls = [], messages = [];
  const view = mountSystemInputs({ catalog: inputCatalog, getDefinition: () => plan, getRecords: () => recordMap,
    onEdit(value) { plan = value; }, notify(value) { messages.push(value); },
    async configure(value) {
      calls.push(value);
      if (value.key === soilInput.key) throw new Error("取数未接通，测试不伪造目录结果");
      const code = value.key.split(":")[1].split("@")[0];
      return { variable: { ...standard.definition.variables.find((v) => v.code === code), role: value.role }, requirement: standard.definition.collection_requirements.find((r) => r.variable_code === code) };
    } });
  try {
    assert.equal(document.querySelectorAll("#input-categories button").length, 4);
    const lai = [...document.querySelectorAll(".input-catalog-card")].find((card) => card.querySelector("h3").textContent === "叶面积指数");
    assert.equal(lai.querySelectorAll("input").length, 0);
    const aggregation = lai.querySelector("[data-daily-aggregation]");
    assert.deepEqual([...aggregation.options].map((option) => option.value), dailyAggregationOptions);
    assert.deepEqual([...aggregation.options].map((option) => option.textContent), ["平均数", "最大数", "最小数", "中位数", "标准差"]);
    assert.equal(aggregation.value, "mean");
    lai.querySelector('[data-input-role="target"]').click();
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(plan.variables[0].code, "lai"); assert.equal(plan.variables[0].unit, "m2_m2");
    assert.equal(plan.variables[0].role, "target");
    assert.equal(plan.collection_requirements[0].daily_aggregation, "mean");
    assert.match(lai.textContent, /标准人工记录/);
    document.querySelector('[data-category="third_party"]').click();
    assert.equal(document.querySelector("#input-catalog-list [data-daily-aggregation]"), null);
    const controls = document.querySelectorAll(".input-catalog-card select");
    assert.equal(controls[0].value, ""); assert.equal(controls[1].value, "");
    controls[0].value = "5-15cm"; controls[0].dispatchEvent(new dom.window.Event("change"));
    controls[1].value = "mean"; controls[1].dispatchEvent(new dom.window.Event("change"));
    document.querySelector(".input-catalog-card button").click();
    await new Promise((resolve) => setImmediate(resolve));
    assert.deepEqual(calls.at(-1).selectors, { depth: "5-15cm", statistic: "mean" });
    assert.equal(document.querySelector('.input-catalog-card [data-input-role="target"]'), null);
    assert.match(messages.at(-1), /未接通/);
    view.render();
  } finally { dom.window.close(); }
});

test("资料和目标各自打开指标库，只采用当前步骤的用途并保留准确来源", async () => {
  const dom = domEnvironment(); let plan = blankPlan(), wizard; const calls = [];
  const library = mountSystemInputs({ catalog: inputCatalog, getDefinition: () => plan, getRecords: () => recordMap,
    onEdit(value) { plan = value; wizard.render(); }, notify() {},
    async configure(value) {
      calls.push(value); const code = value.key.split(":")[1].split("@")[0];
      return { variable: { ...standard.definition.variables.find((v) => v.code === code), role: value.role },
        requirement: standard.definition.collection_requirements.find((r) => r.variable_code === code) };
    } });
  wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
    onEdit(value) { plan = value; wizard.render(); }, onChooseIndicators: (role) => library.setAdoptionRole(role),
    onExample() {}, onTechnical() {}, validate() {} });
  try {
    document.querySelector('[data-stage="inputs"]').click();
    document.getElementById("open-indicator-library").click();
    assert.equal(document.querySelectorAll('.input-catalog-card [data-input-role="target"]').length, 0);
    const card = (name) => [...document.querySelectorAll(".input-catalog-card")].find((item) => item.querySelector("h3").textContent === name);
    card("冠层覆盖度").querySelector('[data-input-role="covariate"]').click(); await new Promise(setImmediate);
    document.getElementById("close-indicator-library").click();
    document.querySelector('[data-stage="basic"]').click();
    assert.equal(location.hash, "#basic");
    document.getElementById("open-output-library").click();
    assert.equal(document.querySelectorAll('.input-catalog-card [data-input-role="covariate"]').length, 0);
    const duplicate = card("冠层覆盖度");
    assert.equal(duplicate.querySelector("button").disabled, true);
    assert.match(duplicate.textContent, /已选为研究资料/);
    const callsBeforeDuplicate = calls.length;
    duplicate.querySelector("button").click(); await new Promise(setImmediate);
    assert.equal(calls.length, callsBeforeDuplicate);
    card("叶面积指数").querySelector("[data-daily-aggregation]").value = "min";
    card("叶面积指数").querySelector('[data-input-role="target"]').click(); await new Promise(setImmediate);
    assert.deepEqual(calls.map((value) => value.role), ["covariate", "target"]);
    assert.equal(plan.collection_requirements.find((item) => item.variable_code === "lai").daily_aggregation, "min");
    assert.ok(document.querySelector('#wizard-role-table [data-variable-code="canopy_cover"]'));
    assert.ok(document.querySelector('#wizard-output-table [data-variable-code="lai"]'));
    assert.equal(document.querySelector('#wizard-role-table [data-variable-code="lai"]'), null);
    assert.match(card("叶面积指数").textContent, /已选为主要输出/);
    assert.equal(card("叶面积指数").querySelector("button").disabled, true);
    document.getElementById("close-indicator-library").click();
    document.querySelector('[data-stage="inputs"]').click();
    document.getElementById("open-indicator-library").click();
    assert.equal(card("叶面积指数").querySelector("button").disabled, true);
    assert.match(card("叶面积指数").textContent, /已选为主要输出/);
    document.getElementById("close-indicator-library").click();
    document.querySelector('[data-stage="basic"]').click();
    document.getElementById("open-output-library").click();
    assert.equal(document.getElementById("indicator-dialog").closest('[data-wizard-section]'), null);
    document.querySelector('[data-category="third_party"]').click();
    assert.equal(card("土壤 pH"), undefined);
    assert.match(document.querySelector('[data-category="third_party"]').textContent, /可添加 0/);
  } finally { dom.window.close(); }
});

test("输入目录按二级分类筛选与搜索，预留三维分类不虚构可用指标", async () => {
  const taxonomy = JSON.parse(await readFile(new URL("../modarchitect/contracts/input-taxonomy-v1.json", import.meta.url), "utf8"));
  const catalog = structuredClone(inputCatalog);
  for (const item of catalog.items) item.subcategory = taxonomy.assignments[item.key];
  for (const parent of catalog.categories) parent.children = taxonomy.groups.filter((group) => group.parent === parent.code).map((group) => ({ code: group.code, name: group.name, count: catalog.items.filter((item) => item.subcategory === group.code).length }));
  const dom = domEnvironment(), plan = blankPlan();
  mountSystemInputs({ catalog, getDefinition: () => plan, getRecords: () => recordMap, onEdit() {}, configure() {}, notify() {} });
  try {
    document.querySelector('[data-subcategory="manual_leaf_cover"]').click();
    assert.deepEqual([...document.querySelectorAll(".input-catalog-card h3")].map((element) => element.textContent).sort(), ["冠层覆盖度", "叶面积指数"].sort());
    document.querySelector('[data-category="third_party"]').click();
    assert.equal(document.querySelector('[data-subcategory=""]').getAttribute("aria-pressed"), "true");
    document.querySelector('[data-subcategory="third_party_soil"]').click();
    assert.equal(document.querySelectorAll(".input-catalog-card").length, 1);
    const search = document.getElementById("input-catalog-search"); search.value = "土壤数据"; search.dispatchEvent(new window.Event("input"));
    assert.equal(document.querySelectorAll(".input-catalog-card").length, 1);
    search.value = ""; search.dispatchEvent(new window.Event("input"));
    document.querySelector('[data-category="platform_analysis"]').click();
    document.querySelector('[data-subcategory="analysis_3d_phenotype"]').click();
    assert.equal(document.querySelectorAll(".input-catalog-card").length, 0);
    assert.match(document.getElementById("input-catalog-list").textContent, /暂时没有可选指标/);
  } finally { dom.window.close(); }
});

test("报告指标库可为当前作物采用第三方气象和带土层的土壤指标", async () => {
  const dom = domEnvironment(); let plan = structuredClone(standard.definition); const requests = [];
  const soil = { ...soilInput, variable: { ...soilInput.variable, value_type: "number" } };
  const weather = { ...soil, key: "variable_source:precipitation_daily@1.0.0",
    variable: { ...soil.variable, code: "precipitation_daily", name: "日降水量", unit: "mm" },
    source: { ...soil.source, selection_schema: { properties: {} } } };
  const originalRecipes = structuredClone(plan.input_recipes);
  try {
    const view = mountSystemInputs({ catalog: { ...inputCatalog, items: [soil, weather] }, getDefinition: () => plan,
      getCropIndicators: () => new Set([soil.key, weather.key]), getRecords: () => recordMap,
      onEdit(next) { plan = next; }, notify() {}, async configure(body) {
        requests.push(structuredClone(body));
        const entry = body.key === soil.key ? soil : weather;
        return { variable: entry.variable, requirement: { code: entry.variable.code, variable_code: entry.variable.code,
          source: "third_party", unit_kind: "field_season", catalog_binding: { selectors: body.selectors } } };
      } });
    view.setAdoptionRole("report");
    document.querySelector('[data-category="third_party"]').click();
    assert.match(document.querySelector('[data-category="third_party"]').textContent, /已登记 2 · 可添加 2/);
    const [depth, statistic] = document.querySelectorAll(".input-catalog-card select");
    depth.value = "5-15cm"; depth.dispatchEvent(new window.Event("change"));
    statistic.value = "mean"; statistic.dispatchEvent(new window.Event("change"));
    const cards = [...document.querySelectorAll(".input-catalog-card")];
    for (const card of cards) {
      const add = card.querySelector('[data-input-role="report"]');
      assert.equal(add.disabled, false);
      add.click(); await new Promise(setImmediate);
    }
    assert.deepEqual(requests.map(({ selectors }) => selectors), [{ depth: "5-15cm", statistic: "mean" }, {}]);
    assert.deepEqual(plan.report.summaries.map((item) => item.variable_code), ["soil_phh2o", "precipitation_daily"]);
    assert.deepEqual(plan.input_recipes, originalRecipes);
  } finally { dom.window.close(); }
});

test("卫星指数在指标库选择空间统计并把它保存为准确来源属性", async () => {
  const dom = domEnvironment();
  let plan = blankPlan();
  const variable = { code: "sentinel2_ndre_neighborhood", name: "红边归一化植被指数（NDRE）", unit: "dimensionless", role: "covariate" };
  const binding = { kind: "variable_source", code: "sentinelhub_s2_l2a_neighborhood_ndre", definition_version: "1.0.0", contract_sha256: "a".repeat(64), value_nature: "estimated" };
  const satellite = { ...soilInput, key: "variable_source:sentinel2_ndre_neighborhood@1.0.0", variable,
    source: { name: "Sentinel-2 L2A 单景参考窗口", binding, selection_schema: { properties: { spatial_aggregation: { enum: dailyAggregationOptions } } } },
    execution: { available: true, channel: "source_snapshot" } };
  const catalog = { ...inputCatalog, items: [satellite] };
  try {
    mountSystemInputs({ catalog, getDefinition: () => plan, getRecords: () => recordMap,
      onEdit(next) { plan = next; }, notify() {}, async configure({ selectors, key }) {
        assert.equal(key, satellite.key);
        return { variable, requirement: { code: variable.code, variable_code: variable.code, source: "third_party",
          unit_kind: "field_season", catalog_binding: { ...binding, selectors } } };
      } });
    document.querySelector('[data-category="third_party"]').click();
    const card = document.querySelector(".input-catalog-card");
    assert.match(card.querySelector("label").textContent, /同景有效像元空间聚合/);
    assert.equal(card.querySelector("[data-daily-aggregation]"), null);
    const select = card.querySelector("select");
    assert.deepEqual([...select.options].slice(1).map((option) => option.value), dailyAggregationOptions);
    select.value = "median"; select.dispatchEvent(new window.Event("change"));
    card.querySelector('[data-input-role="covariate"]').click(); await new Promise(setImmediate);
    assert.deepEqual(plan.collection_requirements[0].catalog_binding.selectors, { spatial_aggregation: "median" });
    const wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => catalog,
      onEdit() {}, validate() {} });
    wizard.openInputs();
    const source = document.querySelector(".input-provision details");
    source.querySelector("summary").click();
    assert.equal(source.open, true);
    assert.match(source.textContent, /同景有效像元空间聚合：中位数/);
  } finally { dom.window.close(); }
});

test("作物过滤开放指标，平台与物联网目录可浏览但条目不可添加", () => {
  const dom = domEnvironment(), plan = blankPlan(), catalog = structuredClone(inputCatalog);
  try {
    for (const [category, name] of [["platform_analysis", "平台报告指标"], ["iot_platform", "设备记录指标"]]) {
      catalog.items.push({ ...structuredClone(inputItems[0]), key: category, category, status: "disabled", selectable: false,
        variable: { ...inputItems[0].variable, name }, execution: { available: false, reason: "尚未接通" } });
    }
    const lai = catalog.items.find((item) => item.variable.code === "lai");
    const library = mountSystemInputs({ catalog, getDefinition: () => plan, getRecords: () => recordMap,
      getCropIndicators: () => new Set([lai.key]), onEdit() {}, configure() { assert.fail("禁用条目不能提交配置"); }, notify() {} });
    library.setAdoptionRole("target");
    assert.deepEqual([...document.querySelectorAll("#input-catalog-list h3")].map((element) => element.textContent), ["叶面积指数"]);
    for (const [category, name] of [["platform_analysis", "平台报告指标"], ["iot_platform", "设备记录指标"]]) {
      const tab = document.querySelector(`[data-category="${category}"]`);
      assert.equal(tab.disabled, false);
      tab.click();
      const card = document.querySelector("#input-catalog-list .input-catalog-card");
      assert.equal(card.querySelector("h3").textContent, name);
      const button = card.querySelector("button");
      assert.equal(button.textContent, "已禁用");
      assert.equal(button.disabled, true);
      button.click();
    }
  } finally { dom.window.close(); }
});

test("多输入研究新增指标需明确目标数据组，不同时写入全部输入", () => {
  const plan = structuredClone(chain.definition);
  plan.input_recipes.second = { kind: "observations", variable_codes: [] };
  const configuration = { variable: { ...standard.definition.variables.find((row) => row.code === "lai"), role: "covariate" }, requirement: standard.definition.collection_requirements.find((row) => row.variable_code === "lai") };
  const original = structuredClone(plan);
  assert.throws(() => addSystemInput(plan, configuration), /明确/);
  assert.deepEqual(plan, original);
  addSystemInput(plan, configuration, "second");
  assert.deepEqual(plan.input_recipes.second.variable_codes, ["lai"]);
  assert.ok(!Object.values(plan.input_recipes).some((recipe) => recipe.kind === "observations" && recipe !== plan.input_recipes.second && recipe.variable_codes.includes("lai")));
});

test("三路联合模板自动接入兼容指标，待绑定指标可改为报告或选择计算入口", async () => {
  const dom = domEnvironment();
  const templateRows = JSON.parse(await readFile(new URL("../modarchitect/contracts/study-templates-archive-v4.json", import.meta.url), "utf8"));
  const fieldRecords = JSON.parse(await readFile(new URL("../modarchitect/contracts/field-research-components-v1.json", import.meta.url), "utf8"));
  const ndvi = fieldRecords.find((definition) => definition.code === "sentinel_ndvi_features");
  const lookup = new Map(recordMap).set("sentinel_ndvi_features@1", { definition: ndvi, research_contract: { execution: { status: "available" } } });
  let plan = structuredClone(templateRows.find((row) => row.id === "soil-weather-satellite-lai").definition);
  const originalBands = [...plan.input_recipes.satellite.variable_codes];
  const entries = [
    { code: "relative_humidity_mean_daily", name: "日均空气相对湿度", source: "openmeteo_weather" },
    { code: "soil_phh2o", name: "土壤 pH", source: "soilgrids_reference_normalization" },
    { code: "agb_kg_ha", name: "地上生物量", source: null },
    { code: "sentinel2_ndre_neighborhood", name: "红边指数", source: "sentinelhub_s2_l2a_neighborhood" },
  ].map(({ code, name, source }) => ({ ...soilInput, key: code, variable: { code, name, unit: "dimensionless", value_type: "number" },
    category: source ? "third_party" : "manual", execution: { available: true },
    source: { name, binding: { kind: source ? "variable_source" : "sampling_indicator", code, definition_version: "1.0.0", contract_sha256: "a".repeat(64),
      source_system: source, value_nature: source ? "estimated" : "observed" }, selection_schema: { properties: {} } } }));
  const catalog = { ...inputCatalog, items: entries };
  const messages = [];
  try {
    const library = mountSystemInputs({ catalog, getDefinition: () => plan, getRecords: () => lookup,
      onEdit(next) { plan = next; }, notify(message) { messages.push(message); }, async configure({ key, role }) {
        const entry = entries.find((item) => item.key === key);
        return { variable: { ...entry.variable, role }, requirement: { code: key, variable_code: key,
          source: entry.category, unit_kind: "field_season", catalog_binding: entry.source.binding } };
      } });
    const card = (title) => [...document.querySelectorAll(".input-catalog-card")].find((item) => item.querySelector("h3").textContent === title);
    library.setAdoptionRole("covariate");
    document.querySelector('[data-category="third_party"]').click();
    assert.doesNotMatch(document.getElementById("input-catalog-list").textContent, /加入哪组数据/);
    card("红边指数").querySelector("button").click(); await new Promise(setImmediate);
    assert.deepEqual(plan.pending_input_bindings, ["sentinel2_ndre_neighborhood"]);
    assert.ok(plan.collection_requirements.some((row) => row.variable_code === "sentinel2_ndre_neighborhood"));
    assert.match(card("红边指数").textContent, /待绑定计算用途/);
    card("日均空气相对湿度").querySelector("button").click(); await new Promise(setImmediate);
    card("土壤 pH").querySelector("button").click(); await new Promise(setImmediate);
    library.setAdoptionRole("target");
    document.querySelector('[data-category="manual"]').click();
    card("地上生物量").querySelector("button").click(); await new Promise(setImmediate);

    assert.deepEqual(plan.input_recipes.observations.variable_codes.slice(-2), ["relative_humidity_mean_daily", "agb_kg_ha"], messages.join(" | "));
    assert.equal(plan.input_recipes.soil.variable_codes.at(-1), "soil_phh2o");
    assert.deepEqual(plan.input_recipes.satellite.variable_codes, originalBands);
    assert.deepEqual(plan.input_recipes.regression_config.value.features.slice(-2), ["relative_humidity_mean_daily", "soil_phh2o"]);
    assert.deepEqual(plan.input_recipes.regression_config.value.targets, ["lai", "agb_kg_ha"]);
    assert.deepEqual(plan.evaluation.target_codes, ["lai", "agb_kg_ha"]);
    const wizard = mountWizard({ getDefinition: () => plan, getRecords: () => lookup, getInputCatalog: () => catalog,
      onEdit(next) { plan = next; wizard.render(); }, async validate() {
        return { valid: false, issues: [{ path: ["variables", plan.variables.findIndex((v) => v.code === "sentinel2_ndre_neighborhood")], type: "pending_input_binding" }] };
      } });
    wizard.openReview();
    document.getElementById("wizard-next-sampling").click(); await new Promise(setImmediate);
    assert.equal(document.getElementById("wizard-sampling").hidden, true);
    assert.match(document.getElementById("wizard-check-result").textContent, /红边指数.*待绑定计算用途/);
    document.querySelector("#wizard-check-result button").click();
    const pending = document.querySelector('[data-io-group="pending"] [data-variable-code="sentinel2_ndre_neighborhood"]');
    [...pending.querySelectorAll("button")].find((button) => button.textContent === "改为报告汇总").click();
    assert.equal(plan.pending_input_bindings, undefined);
    assert.equal(plan.report.summaries[0].variable_code, "sentinel2_ndre_neighborhood");
    assert.ok(plan.collection_requirements.some((row) => row.variable_code === "sentinel2_ndre_neighborhood"));
    assert.ok(!plan.input_recipes.regression_config.value.features.includes("sentinel2_ndre_neighborhood"));

    plan.input_recipes.soil.variable_codes.push("temperature_mean_daily");
    const previous = entries[0];
    const additionalWeather = { ...previous, key: "daylight_duration_daily", variable: { ...previous.variable, code: "daylight_duration_daily", name: "天文日长" },
      source: { ...previous.source, binding: { ...previous.source.binding, code: "daylight_duration_daily" } } };
    entries.push(additionalWeather);
    library.setAdoptionRole("covariate");
    document.querySelector('[data-category="third_party"]').click();
    card("天文日长").querySelector("button").click(); await new Promise(setImmediate);
    assert.deepEqual(plan.pending_input_bindings, ["daylight_duration_daily"]);
    const placement = pendingInputPlacement(plan, "daylight_duration_daily", catalog, lookup);
    assert.deepEqual(placement.choices.map((item) => item.port), ["observations", "soil"]);
    plan = confirmPendingInput(plan, "daylight_duration_daily", catalog, lookup, { choice: placement.choices[0] });
    assert.equal(plan.pending_input_bindings, undefined);
    assert.equal(plan.input_recipes.observations.variable_codes.at(-1), "daylight_duration_daily");
    assert.ok(!plan.input_recipes.soil.variable_codes.includes("daylight_duration_daily"));
    assert.equal(plan.input_recipes.regression_config.value.features.at(-1), "daylight_duration_daily");
  } finally { dom.window.close(); }
});

test("新增系统因子后模板按当前配方补列，保留已有值并要求填写新值", () => {
  const plan = blankPlan();
  const add = (code, role) => addSystemInput(plan, { variable: { ...standard.definition.variables.find((v) => v.code === code), role }, requirement: standard.definition.collection_requirements.find((r) => r.variable_code === code) });
  add("lai", "target"); add("canopy_cover", "covariate"); buildInputModel(plan, recordMap, "2026-05-10");
  const old = observationTemplate(plan);
  old.rows[0].values = { lai: 1.5, canopy_cover: 0.4 }; const before = structuredClone(old);
  add("agb_kg_ha", "covariate");
  const template = observationTemplate(plan, old);
  assert.deepEqual(template.columns.map((c) => c.code), ["lai", "canopy_cover", "agb_kg_ha"]);
  assert.deepEqual(template.rows[0].values, { lai: 1.5, canopy_cover: 0.4, agb_kg_ha: null });
  assert.equal(template.columns[2].name, "地上生物量");
  assert.deepEqual(old, before);
});

test("平台资料按完整对象日期补齐因素，保留实测并拒绝错配", () => {
  const object = { field_ref: "f", crop_code: "potato", season_ref: "2025" };
  const original = { columns: [{ code: "lai", name: "叶面积指数", unit: "m2_m2", value_kind: "observed" }], rows: [{ object, business_date: "2025-04-01", values: { lai: 2 } }] };
  const source = { columns: [{ code: "temperature_mean_daily", name: "日平均气温", unit: "celsius", value_kind: "estimated" }], rows: [{ object, business_date: "2025-04-01", values: { temperature_mean_daily: 15 } }] };
  const result = mergeSourceTables(original, [source]);
  assert.equal(result.rows[0].values.lai, 2);
  assert.equal(result.rows[0].values.temperature_mean_daily, 15);
  assert.equal(result.columns.at(-1).value_kind, "estimated");
  assert.equal(original.columns.length, 1);
  const wrong = structuredClone(source); wrong.rows[0].object.field_ref = "other";
  assert.throws(() => mergeSourceTables(original, [wrong]), /对象和日期/);
  const repeated = structuredClone(original); repeated.rows.push({ ...repeated.rows[0], object: { ...object, season_ref: "2026" } });
  assert.throws(() => acquisitionRange(repeated), /多个对象/);
});

test("自动取数无需伪造实测表，多对象同指标来源按完整身份装配", () => {
  const first = { field_ref: "A", crop_code: "potato", season_ref: "2025" }, second = { ...first, field_ref: "B" };
  const column = { code: "temperature_mean_daily", name: "日平均气温", unit: "celsius", value_kind: "estimated" };
  const source = (object, value) => ({ columns: [column], rows: [{ object, business_date: "2025-04-01", values: { temperature_mean_daily: value } }] });
  const automatic = mergeSourceTables(null, [source(first, 15)]);
  assert.equal(automatic.rows[0].values.temperature_mean_daily, 15);
  const manual = { columns: [{ code: "lai", name: "叶面积指数", unit: "m2_m2", value_kind: "observed" }], rows: [first, second].map((object) => ({ object, business_date: "2025-04-01", values: { lai: 2 } })) };
  const combined = mergeSourceTables(manual, [source(first, 15), source(second, 19)]);
  assert.equal(combined.rows[0].values.temperature_mean_daily, 15);
  assert.equal(combined.rows[1].values.temperature_mean_daily, 19);
  assert.ok(combined.rows.every((row) => row.values.lai === 2));
  assert.throws(() => mergeSourceTables(manual, [source(first, 15), source(first, 15)]), /重复对象和日期/);
});

test("平台采集真实提交并采用来源引用，合成记录不能自动取得真实资格", async () => {
  const dom = domEnvironment();
  let adopted = null, saved = 0, dataKind = "synthetic";
  const object = { field_ref: "f", crop_code: "potato", season_ref: "2025" };
  const data = { columns: [{ code: "lai", name: "叶面积指数", unit: "m2_m2", value_kind: "observed" }], rows: [{ object, business_date: "2025-04-01", values: { lai: 2 } }] };
  const messages = [];
  const view = mountSourceData({ getDefinition: () => ({ collection_requirements: [{ source: "third_party", catalog_binding: { code: "weather", contract_sha256: "test" } }] }), getData: () => data, getDataKind: () => dataKind,
    async saveDefinition() { saved++; return { design_id: "plan", revision: 2 }; },
    async api(path, options) {
      if (path === "/api/v1/model-center/research-inputs") return { items: [{ source: { binding: { code: "weather", contract_sha256: "test" } } }] };
      if (options?.method === "POST") { assert.deepEqual(options.body.object, object); assert.equal(options.body.expected_revision, 2); return { acquisition_id: "job" }; }
      if (path.includes("input-acquisitions")) return { status: "succeeded", snapshot_ids: ["snapshot"] };
      return { support: { requested_point: { latitude: 39, longitude: 116 } }, observations: { columns: [{ code: "temperature_mean_daily", name: "日平均气温", unit: "celsius", value_kind: "estimated" }], rows: [{ object, business_date: "2025-04-01", values: { temperature_mean_daily: 15 } }] } };
    }, adopt(ids, table) { adopted = { ids, table }; }, report(message) { messages.push(message); } });
  try {
    view.render();
    const form = document.querySelector("#source-data-panel form");
    form.elements.namedItem("latitude").value = "39"; form.elements.namedItem("longitude").value = "116";
    form.dispatchEvent(new dom.window.Event("submit", { cancelable: true }));
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(saved, 0); assert.equal(adopted, null); assert.match(messages.at(-1), /合成示例/);
    dataKind = "user_supplied";
    form.dispatchEvent(new dom.window.Event("submit", { cancelable: true }));
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(saved, 1); assert.deepEqual(adopted.ids, ["snapshot"]);
    assert.equal(adopted.table.rows[0].values.temperature_mean_daily, 15);
    assert.doesNotMatch(messages.at(-1), /实测目标仍需提供/);
  } finally { dom.window.close(); }
});

test("卫星缺日需明确选择配对范围，多对象无基础表不得静默漏行", () => {
  const object = { field_ref: "A", crop_code: "potato", season_ref: "2025" }, second = { ...object, field_ref: "B" };
  const row = (object, business_date, values) => ({ object, business_date, values });
  const source = (code, rows) => ({ columns: [{ code, name: code, unit: "dimensionless", value_kind: "estimated" }], rows });
  const weather = source("weather", [row(object, "2025-01-01", { weather: 10 }), row(object, "2025-01-02", { weather: 20 })]);
  const satellite = source("red", [row(object, "2025-01-02", { red: .2 })]);
  const base = { columns: [{ code: "lai", unit: "m2_m2", name: "叶面积指数", value_kind: "observed" }], rows: [row(object,"2025-01-01",{ lai:1 }), row(object,"2025-01-02",{ lai:2 })] };
  const before = structuredClone(base);
  assert.throws(() => mergeSourceTables(base, [weather,satellite]), /未覆盖/);
  assert.deepEqual(base,before);
  const selection = commonSourceDates(base,[weather,satellite]);
  assert.equal(selection.total,2); assert.equal(selection.excluded,1);
  assert.deepEqual(selection.table.rows,[row(object,"2025-01-02",{ lai:2, weather:20, red:.2 })]);
  assert.deepEqual(base,before);
  const multi = mergeSourceTables(null, [source("red", [row(object,"2025-01-02",{ red:.2 })]), source("red", [row(second,"2025-01-02",{ red:.3 })])]);
  assert.equal(multi.rows.length,2);
  assert.deepEqual(splitAcquisitionRange({ object, start_date:"2025-01-01", end_date:"2025-03-05" },31).map((range) => [range.start_date,range.end_date]), [["2025-01-01","2025-01-31"],["2025-02-01","2025-03-03"],["2025-03-04","2025-03-05"]]);
});

for (const [name, setting, message] of [
  ["历史事件日期", { frequency_mode: "event" }, "请先填写采样间隔"],
  ["历史继承", { frequency_mode: "inherit" }, "请先填写采样间隔"],
  ["未填间隔", {}, "请先填写采样间隔"],
  ["持续超过间隔", { interval_days: 3, completion_window: { duration_days: 4 } }, "请先修正采集持续天数"],
  ["合法间隔未分配人员", { interval_days: 3, completion_window: { duration_days: null } }, null],
]) test(`停用人工项仍核对固定采样规则，自动项和停用项人员要求不变：${name}`, async () => {
  const dom = domEnvironment(); let plan = structuredClone(standard.definition), wizard;
  plan.crop_code = "maize";
  plan.observation_windows = [{ start_month_day: "04-01", end_month_day: "04-30" }];
  plan.collection_timing = { version: "2.0" };
  const items = [
    { item_code: "manual_obs_maize", item_version: "draft.1", display_name: "人工观测", is_automatic: false, requires_sampling_points: true, indicators: [{ name: "叶面积指数" }] },
    { item_code: "third_party_weather", item_version: "draft.1", display_name: "气象采集", is_automatic: true, requires_sampling_points: false, indicators: [{ name: "日平均气温" }] },
  ];
  plan.collection_plan = [
    { item_code: "manual_obs_maize", item_version: "draft.1", enabled: false, assignment: "field_manager", ...setting },
    { item_code: "third_party_weather", item_version: "draft.1", enabled: true, assignment: "field_manager", frequency_mode: "inherit" },
  ];
  const original = structuredClone(plan);
  try {
    wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
      onEdit(value) { plan = value; wizard.render(); }, onExample() {}, onTechnical() {},
      async request(path) {
        if (path.endsWith("crop-types")) return { items: [{ crop_code: "maize", name: "玉米" }] };
        if (path.endsWith("growth-stages")) return { crop_code: "maize", status: "unavailable", items: [] };
        return { categories: [{ items }], unresolved: [] };
      },
    });
    document.querySelector('[data-stage="sampling"]').click(); await new Promise(setImmediate);
    const advance = document.getElementById("wizard-next-initialize");
    assert.deepEqual(plan, original, "只读回显不得转换停用历史项");
    assert.equal(advance.disabled, Boolean(message), "停用状态不能绕过新写入的间隔与窗口校验");
    assert.equal(advance.textContent, message || "确认计划并检查 →");
    assert.equal(plan.collection_plan[0].collector_ref, undefined, "合法停用项不强制指定人员");
    if (message) {
      const editor = document.getElementById("wizard-collection-editor");
      editor.querySelector('[name="interval_days"]').value = "3";
      editor.querySelector('[name="duration_days"]').value = "3";
      editor.querySelector('[name="collector_ref"]').value = "428";
      editor.querySelector('[name="duration_days"]').dispatchEvent(new dom.window.Event("input", { bubbles: true }));
      editor.querySelector('button[type="submit"]').click();
      assert.equal(plan.collection_plan[0].enabled, false, "修正规则不会启用停用项");
      assert.equal(plan.collection_plan[0].frequency_mode, undefined);
      assert.equal(plan.collection_plan[0].interval_days, 3);
      assert.equal(plan.collection_plan[0].completion_window.duration_days, 3);
      assert.deepEqual(plan.collection_plan[1], original.collection_plan[1], "自动项继续使用来源调度，不补人工间隔");
      assert.equal(advance.disabled, false, "显式修正后才允许提交新配置");
    }
  } finally { dom.window.close(); }
});

for (const collector of [null, "428"]) test(`编辑中停用人工项无需补人员，重新启用恢复必填且不改邻项：${collector || "未指定"}`, async () => {
  const dom = domEnvironment(); let plan = structuredClone(standard.definition), wizard;
  plan.crop_code = "maize";
  plan.observation_windows = [{ start_month_day: "04-01", end_month_day: "04-30" }];
  plan.collection_timing = { version: "2.0" };
  const items = [
    { item_code: "manual_obs_maize", item_version: "draft.1", display_name: "人工观测", is_automatic: false, requires_sampling_points: true, indicators: [{ name: "叶面积指数" }] },
    { item_code: "manual_second", item_version: "draft.1", display_name: "另一人工项", is_automatic: false, requires_sampling_points: true, indicators: [{ name: "株高" }] },
    { item_code: "third_party_weather", item_version: "draft.1", display_name: "气象采集", is_automatic: true, requires_sampling_points: false, indicators: [{ name: "日平均气温" }] },
  ];
  plan.collection_plan = [
    { item_code: "manual_obs_maize", item_version: "draft.1", enabled: true, interval_days: 3, completion_window: { duration_days: 3 }, assignment: collector ? "specified_collector" : "field_manager", collector_ref: collector },
    { item_code: "manual_second", item_version: "draft.1", enabled: true, interval_days: 5, assignment: "specified_collector", collector_ref: "429" },
    { item_code: "third_party_weather", item_version: "draft.1", enabled: true, assignment: "field_manager", frequency_mode: "inherit" },
  ];
  const original = structuredClone(plan), neighbours = structuredClone(plan.collection_plan.slice(1));
  const enabled = (editor) => [...editor.querySelectorAll("label")].find((label) => label.textContent.includes("启用此采集项")).querySelector("input");
  try {
    wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
      onEdit(value) { plan = value; wizard.render(); }, onExample() {}, onTechnical() {},
      async request(path) {
        if (path.endsWith("crop-types")) return { items: [{ crop_code: "maize", name: "玉米" }] };
        if (path.endsWith("growth-stages")) return { crop_code: "maize", status: "unavailable", items: [] };
        return { categories: [{ items }], unresolved: [] };
      },
    });
    document.querySelector('[data-stage="sampling"]').click(); await new Promise(setImmediate);
    const editor = document.getElementById("wizard-collection-editor");
    enabled(editor).checked = false; enabled(editor).dispatchEvent(new dom.window.Event("change", { bubbles: true }));
    assert.equal(editor.querySelector('[name="collector_ref"]').required, false, "编辑中停用时立即取消人员必填");
    editor.querySelector('[name="interval_days"]').value = "2";
    editor.querySelector('[name="interval_days"]').dispatchEvent(new dom.window.Event("input", { bubbles: true }));
    editor.querySelector('button[type="submit"]').click();
    assert.deepEqual(plan, original, "停用不能绕过持续天数不得超过间隔的校验");
    editor.querySelector('[name="interval_days"]').value = "3";
    editor.querySelector('[name="interval_days"]').dispatchEvent(new dom.window.Event("input", { bubbles: true }));
    editor.querySelector('button[type="submit"]').click();
    assert.equal(plan.collection_plan[0].enabled, false);
    assert.equal(plan.collection_plan[0].collector_ref, collector, "已指定人员停用时保留，未指定时不编造人员");
    assert.equal(plan.collection_plan[0].assignment, collector ? "specified_collector" : "field_manager");
    assert.deepEqual(plan.collection_plan.slice(1), neighbours);
    assert.equal(document.getElementById("wizard-next-initialize").disabled, false);
    document.querySelector('[data-collection-edit="manual_obs_maize"]').click();
    editor.querySelector('[name="collector_ref"]').value = "   ";
    editor.querySelector('button[type="submit"]').click();
    assert.equal(plan.collection_plan[0].collector_ref, null, "停用项清空人员保存为明确未分配状态");
    assert.equal(plan.collection_plan[0].assignment, "field_manager");
    const stopped = structuredClone(plan);
    document.querySelector('[data-collection-edit="manual_obs_maize"]').click();
    enabled(editor).checked = true; enabled(editor).dispatchEvent(new dom.window.Event("change", { bubbles: true }));
    assert.equal(editor.querySelector('[name="collector_ref"]').required, true);
    editor.querySelector('button[type="submit"]').click();
    assert.deepEqual(plan, stopped, "重新启用不能保存空人员");
    editor.querySelector('[name="collector_ref"]').value = "   ";
    editor.querySelector('button[type="submit"]').click();
    assert.deepEqual(plan, stopped, "重新启用不能保存空白人员");
    editor.querySelector('[name="collector_ref"]').value = " 428 ";
    editor.querySelector('button[type="submit"]').click();
    assert.equal(plan.collection_plan[0].enabled, true);
    assert.equal(plan.collection_plan[0].assignment, "specified_collector");
    assert.equal(plan.collection_plan[0].collector_ref, "428");
    assert.deepEqual(plan.collection_plan.slice(1), neighbours);
  } finally { dom.window.close(); }
});

for (const adopted of [false, true, "event"]) test(`单项可先编辑且互不覆盖，平台频率只读，兼容旧继承：${adopted}`, async () => {
  const dom = domEnvironment(); let plan = structuredClone(standard.definition), wizard;
  plan.crop_code = "maize";
  delete plan.observation_windows;
  delete plan.collection_timing;
  if (adopted) plan.collection_timing = { version: "1.0", manual_interval_days: 3 };
  const items = [
    { item_code: "manual_obs_maize", item_version: "draft.1", display_name: "人工观测", is_automatic: false, requires_sampling_points: true, indicators: [{ name: "叶面积指数" }] },
    { item_code: "third_party_weather", item_version: "draft.1", display_name: "气象采集", is_automatic: true, requires_sampling_points: false, indicators: [{ name: "日平均气温" }] },
    { item_code: "manual_second", item_version: "draft.1", display_name: "另一人工项", is_automatic: false, requires_sampling_points: true, indicators: [{ name: "株高" }] },
  ];
  plan.collection_plan = items.map(({ item_code, item_version }) => ({ item_code, item_version, enabled: true, assignment: "field_manager" }));
  if (adopted === "event") plan.collection_plan[0].frequency_mode = "event";
  plan.collection_plan[2].interval_days = 5;
  const original = structuredClone(plan);
  try {
    wizard = mountWizard({ getDefinition: () => plan, getRecords: () => recordMap, getInputCatalog: () => inputCatalog,
      onEdit(value) { plan = value; wizard.render(); }, onExample() {}, onTechnical() {},
      async request(path) {
        if (path.endsWith("crop-types")) return { items: [{ crop_code: "maize", name: "玉米" }] };
        if (path.endsWith("growth-stages")) return { crop_code: "maize", status: "unavailable", items: [] };
        return { categories: [{ items }], unresolved: [] };
      },
    });
    document.querySelector('[data-stage="sampling"]').click(); await new Promise(setImmediate);
    const editor = document.getElementById("wizard-collection-editor");
    assert.equal(document.querySelector('[name="manual_interval_days"]'), null, '没有全局人工间隔控件');
    assert.equal(editor.querySelector('[name="interval_days"]').disabled, false, '单项间隔无需先保存共同周期');
    assert.equal(editor.querySelector('[name="interval_days"]').value, adopted && adopted !== "event" ? '3' : '', '旧继承显示实际值，事件或未知间隔不猜默认值');
    assert.equal(editor.querySelector('[name="frequency_mode"]'), null, '只填写间隔，不再选择事件模式');
    const duration = editor.querySelector('[name="duration_days"]');
    assert.ok(duration, '人工采集项应有持续天数设置');
    assert.equal(duration.closest('label').hidden, false, '首次未保存共同周期时也应展示持续天数');
    assert.equal(duration.disabled, false, '持续天数可直接填写');
    assert.equal(editor.querySelector('input[type="time"]'), null, '人工采集默认全天，不再设置计划时刻');
    assert.deepEqual(plan, original, '打开页面不得迁移历史计划');
    assert.equal(document.getElementById('wizard-next-initialize').disabled, true, '确认前仍须有观察周期');
    assert.doesNotMatch(editor.textContent, /负责人 \/ 分配规则/);
    const collector = editor.querySelector('[name="collector_ref"]');
    assert.equal(collector.required, true);
    assert.equal(collector.disabled, false);
    editor.querySelector('[name="interval_days"]').value = '7'; duration.value = '3';
    editor.querySelector('button[type="submit"]').click();
    assert.deepEqual(plan, original, '未填人员不能保存本项');
    collector.value = '   '; editor.querySelector('button[type="submit"]').click();
    assert.deepEqual(plan, original, '空白人员不能写入');
    collector.value = '428'; collector.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
    [...editor.querySelectorAll('button')].find((button) => button.textContent === '取消').click();
    assert.deepEqual(plan, original, '取消不会把旧分配转为指定人员');
    assert.equal(editor.querySelector('[name="collector_ref"]').value, '');
    editor.querySelector('[name="interval_days"]').value = '7';
    editor.querySelector('[name="duration_days"]').value = '3';
    editor.querySelector('[name="collector_ref"]').value = ' 428 ';
    editor.querySelector('button[type="submit"]').click();
    assert.equal(plan.collection_plan[0].interval_days, 7);
    assert.equal(plan.collection_plan[0].assignment, 'specified_collector');
    assert.equal(plan.collection_plan[0].collector_ref, '428');
    assert.equal(plan.collection_plan[0].frequency_mode, undefined, '新保存人工项不再传频率选择字段');
    assert.deepEqual(plan.collection_plan[0].completion_window, { duration_days: 3 });
    assert.deepEqual(plan.collection_plan[2], original.collection_plan[2], '只保存当前人工项');
    document.querySelector('[data-collection-edit="third_party_weather"]').click();
    assert.equal(editor.querySelector('input[type="time"]:not(:disabled)'), null, '自动采集没有可修改时刻');
    assert.equal(editor.querySelector('input[type="number"]:not(:disabled)'), null, '自动采集没有可修改频率');
    assert.equal(editor.querySelector('[name="collector_ref"]'), null, '自动采集不增加人员字段');
    assert.match(editor.textContent, adopted ? /02:00/ : /沿用历史方案的自动采集安排/);
    assert.match(document.getElementById('wizard-collection-items').textContent, adopted ? /平台/ : /沿用历史自动采集安排/);
    const shared = document.querySelector('#wizard-observation-windows form');
    shared.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }));
    assert.deepEqual(plan.collection_timing, original.collection_timing, '保存日期不能迁移旧策略');
    assert.equal(document.getElementById('wizard-next-initialize').disabled, true, '另一启用人工项尚未指定人员');
    assert.equal(editor.querySelector('.sampling-times'), null, '不再提供计划时刻快捷按钮');
    editor.querySelector('button[type="submit"]').click();
    assert.equal(plan.collection_plan[1].local_time, adopted ? null : undefined);
    assert.equal(plan.collection_plan[1].interval_days, adopted ? null : undefined);
    document.querySelector('[data-collection-edit="manual_obs_maize"]').click();
    assert.equal(editor.querySelector('[name="collector_ref"]').value, '428', '保存后重新打开回显人员');
    assert.equal(editor.querySelector('[name="duration_days"]').disabled, false, '保存共同日期后持续天数仍可编辑');
    assert.equal(editor.querySelector('.collection-frequency-exception'), null, '单项频率直接展示');
    const frequency = editor.querySelector('.collection-item-frequency');
    assert.equal(frequency.querySelector('select'), null);
    const savedBeforeOverlap = structuredClone(plan);
    frequency.querySelector('input').value = '2';
    frequency.querySelector('input').dispatchEvent(new dom.window.Event('input', { bubbles: true }));
    editor.querySelector('button[type="submit"]').click();
    assert.deepEqual(plan, savedBeforeOverlap, '缩短间隔导致窗口重叠时不能保存');
    const shorterDuration = editor.querySelector('[name="duration_days"]');
    assert.equal(shorterDuration.value, '3', '不能默默缩短用户填写的持续天数');
    assert.match(shorterDuration.validationMessage, /不能超过采样间隔/);
    shorterDuration.value = '2'; shorterDuration.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
    editor.querySelector('button[type="submit"]').click();
    assert.equal(plan.collection_plan[0].interval_days, 2);
    assert.equal(plan.collection_plan[0].completion_window.duration_days, 2);
    assert.equal(plan.collection_plan[0].frequency_mode, undefined);
    const nextShared = document.querySelector('#wizard-observation-windows form');
    nextShared.querySelector('[name="start_month_day"]').value = "08-15";
    nextShared.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }));
    assert.equal(plan.collection_plan[0].frequency_mode, undefined);
    assert.equal(plan.collection_plan[0].interval_days, 2);
    assert.deepEqual(plan.collection_plan[2], original.collection_plan[2]);
    assert.match(document.getElementById('wizard-collection-items').textContent, /每 2 天/);
    const firstSaved = structuredClone(plan.collection_plan[0]);
    document.querySelector('[data-collection-edit="manual_second"]').click();
    editor.querySelector('[name="collector_ref"]').value = '429';
    editor.querySelector('button[type="submit"]').click();
    assert.deepEqual(plan.collection_plan[0], firstSaved, '为另一项分配人员不会改第一项');
    assert.equal(plan.collection_plan[2].collector_ref, '429');
    assert.equal(document.getElementById('wizard-next-initialize').disabled, false, '两项人员分别保存后可以确认计划');
  } finally { dom.window.close(); }
});


import { formatUnit as scientificUnitLabel } from "../modarchitect/web/designer/modeling.js";
test("单位展示共用准确映射，未知合同单位保持原标识", () => {
  for (const [code, expected] of [["m2_m2", "m²/m²"], ["mg_kg", "mg/kg"], ["kg_ha", "kg/ha"], ["g_m2", "g/m²"], ["umol_m2_s", "μmol/(m²·s)"]]) assert.equal(scientificUnitLabel(code), expected);
  assert.equal(scientificUnitLabel("unregistered_unit"), "unregistered_unit");
});
