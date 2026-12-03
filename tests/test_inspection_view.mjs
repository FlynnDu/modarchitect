import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";
import { mountInspection, renderInspection } from "../modarchitect/web/designer/inspection-view.js";
import { mountMethodPicker } from "../modarchitect/web/designer/method-picker.js";
import { mountWizard } from "../modarchitect/web/designer/wizard.js";
import { renderEvaluation } from "../modarchitect/web/designer/calculation-summary.js";

const html = readFileSync(new URL("../modarchitect/web/designer/create.html", import.meta.url), "utf8");
// 直接使用服务端实际响应，避免前端与测试各自发明一份兼容的假合同。
const python = process.env.MODARCHITECT_TEST_PYTHON || fileURLToPath(new URL(process.platform === "win32" ? "../.venv/Scripts/python.exe" : "../.venv/bin/python", import.meta.url));
const result = spawnSync(python, ["-c", `
import json
from modarchitect.inspection import inspect_definition
from modarchitect.catalog import catalog
from modarchitect.research_methods import method_directory
from modarchitect.runtime.service import component_record
from modarchitect.study_templates import template_view, template
rows = [template_view(template(name), include_definition=True) for name in ('crop-growth-prediction', 'field-indicator-summary', 'soil-weather-satellite-lai')]
definition = rows[0]['definition']
request_port = next(binding['source']['port'] for binding in definition['composition']['nodes'][-1]['bindings'] if binding['port'] == 'request')
request = definition['input_recipes'][request_port]
request['value'].pop('training_end', None)
request['runtime_fields'] = {'training_end': 'training_holdout_cutoff_date'}
print(json.dumps({
    'fixtures': [{'definition': row['definition'], 'inspection': inspect_definition(row['definition']).model_dump(mode='json')} for row in rows],
    'directory': method_directory({}).model_dump(mode='json'),
    'catalog': {f'{code}@{rev}': component_record(entry) for (code, rev), entry in catalog().items()},
}))
`], { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
assert.equal(result.status, 0, result.stderr);
const { fixtures, directory, catalog } = JSON.parse(result.stdout);

function environment() {
  const dom = new JSDOM(html, { url: "http://localhost/designer/#configure/calculation" });
  for (const key of ["document", "window", "location", "history", "Option"]) globalThis[key] = dom.window[key];
  return dom;
}
const tick = () => new Promise((resolve) => setTimeout(resolve, 10));

function inspectCurrentPlan(plan) {
  const inspected = spawnSync(python, ["-c", "import json,sys; from modarchitect.inspection import inspect_definition; print(inspect_definition(json.load(sys.stdin)).model_dump_json())"],
    { input: JSON.stringify(plan), encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  assert.equal(inspected.status, 0, inspected.stderr);
  return JSON.parse(inspected.stdout);
}

test("真实目录的原理图随方法选择和实施同步进入03步骤，不写入方案", async () => {
  const dom = environment(); let plan = structuredClone(fixtures[0].definition), completeInspection;
  const initial = structuredClone(plan), methods = directory.items;
  assert.ok(methods.length > 1);
  assert.ok(methods.every((method) => method.presentation?.steps.length >= 3), "真实当前目录均提供平台原理说明");
  try {
    const inspection = mountInspection({ getDefinition: () => plan, inspect: (definition) => new Promise((resolve) => {
      completeInspection = () => resolve(inspectCurrentPlan(definition));
    }), onChange() {}, delay: 0 });
    const picker = mountMethodPicker({ getDefinition: () => plan, getRecords: () => new Map(Object.entries(catalog)), loadMethods: async () => directory,
      onEdit(value) { plan = value; inspection.schedule(); }, validate: async () => ({ valid: true }), notify() {} });
    await picker.open();
    const method = methods.find((entry) => entry.component.code === "random_forest_training");
    document.querySelector('[data-method="' + method.component.code + '@' + method.component.revision + '"]').click();
    const detail = document.getElementById("method-detail");
    assert.equal(detail.querySelector(".method-principle-title").textContent, method.presentation.title);
    assert.equal(detail.querySelectorAll(".method-principle-step").length, method.presentation.steps.length);
    assert.equal(detail.querySelectorAll("svg").length, method.presentation.steps.length);
    assert.deepEqual(plan, initial, "浏览原理图不改变当前研究");
    document.getElementById("back-to-methods").click();
    const other = methods.find((entry) => entry.component.code === "multivariate_linear_training");
    document.querySelector('[data-method="' + other.component.code + '@' + other.component.revision + '"]').click();
    assert.equal(detail.querySelectorAll(".method-principle").length, 1);
    assert.equal(detail.querySelector(".method-principle-title").textContent, other.presentation.title);
    document.getElementById("back-to-methods").click();
    document.querySelector('[data-method="' + method.component.code + '@' + method.component.revision + '"]').click();
    document.getElementById("apply-method").click(); await new Promise(setImmediate);
    assert.ok(plan.composition.nodes.some((node) => node.component.code === method.component.code));
    assert.equal(document.querySelector("#research-inspection .method-principle"), null, "异步检查前不残留旧原理图");
    await tick();
    completeInspection(); await tick();
    const main = document.getElementById("research-inspection");
    assert.equal(main.querySelector(".method-principle-title").textContent, method.presentation.title);
    assert.equal(main.querySelectorAll(".method-principle-step").length, method.presentation.steps.length);
    assert.equal(main.querySelector(".method-principle").previousElementSibling.className, "calculation-overview", "原理图独立占全宽，不挤进配置卡片");
    assert.equal(JSON.stringify(plan).includes('"presentation"'), false, "展示附件不进入研究配置");
    assert.deepEqual(plan.collection_requirements, initial.collection_requirements);
  } finally { dom.window.close(); }
});

for (const compatibility of ["missing", "future", "broken"]) test(`旧或异常展示附件不阻止方法参数配置与实施：${compatibility}`, async () => {
  const dom = environment(); let plan = structuredClone(fixtures[0].definition), edits = 0;
  const currentDirectory = structuredClone(directory);
  const method = currentDirectory.items.find((entry) => entry.component.code === "random_forest_training");
  if (compatibility === "missing") delete method.presentation;
  if (compatibility === "future") method.presentation.schema_version = "2.0";
  if (compatibility === "broken") method.presentation.steps[0].diagram.marks = [{ type: "script", text: "alert(1)" }];
  try {
    const picker = mountMethodPicker({ getDefinition: () => plan, getRecords: () => new Map(Object.entries(catalog)), loadMethods: async () => currentDirectory,
      onEdit(value) { plan = value; edits++; }, validate: async () => ({ valid: true }), notify() {} });
    await picker.open();
    document.querySelector('[data-method="' + method.component.code + '@' + method.component.revision + '"]').click();
    const detail = document.getElementById("method-detail");
    assert.equal(document.getElementById("apply-method").disabled, false);
    if (compatibility === "missing") assert.equal(detail.querySelector(".method-principle"), null);
    if (compatibility === "future") { assert.equal(detail.querySelector("svg"), null); assert.ok(detail.textContent.includes(method.presentation.title)); }
    if (compatibility === "broken") assert.equal(detail.querySelectorAll("svg").length, method.presentation.steps.length - 1);
    assert.ok(detail.querySelector(".method-advanced"), "降级仍可编辑原参数");
    document.getElementById("apply-method").click(); await new Promise(setImmediate);
    assert.equal(edits, 1);
    assert.equal(JSON.stringify(plan).includes('"presentation"'), false);
  } finally { dom.window.close(); }
});

test("新增表格方法均可从真实选择器采用并保留原采集义务", async () => {
  const added = directory.items.filter((method) => catalog[method.component.code + "@" + method.component.revision]
    .definition.implementation.module === "components.extended_tabular.component");
  assert.equal(added.length, 15);
  for (const method of added) {
    const dom = environment();
    try {
      let plan = structuredClone(fixtures[0].definition);
      const requirements = structuredClone(plan.collection_requirements);
      const variables = structuredClone(plan.variables);
      const picker = mountMethodPicker({ getDefinition: () => plan, getRecords: () => new Map(Object.entries(catalog)),
        loadMethods: async () => directory, onEdit: (value) => { plan = value; },
        validate: async () => ({ valid: true, issues: [] }), notify: () => {} });
      await picker.open();
      const card = document.querySelector('[data-method="' + method.component.code + '@1"]');
      assert.ok(card && !card.disabled, method.name);
      card.click();
      document.getElementById("apply-method").click();
      await new Promise(setImmediate);
      assert.ok(plan.composition.nodes.some((node) => node.component.code === method.component.code));
      assert.deepEqual(plan.collection_requirements, requirements);
      assert.deepEqual(plan.variables, variables);
    } finally { dom.window.close(); }
  }
});

test("当前方法的参数和真实训练评价设置位于同一配置步骤", () => {
  for (const fixture of fixtures.slice(0, 2)) {
    const dom = environment(), plan = fixture.definition;
    try {
      const host = document.getElementById("research-inspection");
      const evaluation = document.getElementById("research-evaluation");
      renderInspection(host, fixture.inspection, { getDefinition: () => plan });
      renderEvaluation(evaluation, fixture.inspection.evaluation);
      mountWizard({ getDefinition: () => plan, getRecords: () => new Map(), getInspection: () => fixture.inspection, onEdit() {}, validate() {} }).render();
      assert.equal(document.querySelector(".modeling-workspace").closest("#technical-workspace").hidden, true);
      assert.equal(host.querySelector(".method-preview-flow, .method-prediction, input[type=date]"), null);
      assert.match(host.querySelector(".calculation-overview").textContent, /数据资源.*计算配置/);
      assert.doesNotMatch(host.querySelector(".calculation-overview").textContent, /观测数据|训练策略|评价指标/);
      const cards = host.querySelectorAll(".calculation-resources");
      if (fixture.inspection.operation === "analyze") {
        assert.equal(cards.length, 1);
        assert.doesNotMatch(host.textContent, /预测目标|训练策略|RMSE|R²/);
        assert.ok(host.querySelector(".method-advanced"));
      } else {
        assert.equal(cards.length, 2);
        assert.match(cards[0].textContent, /输入变量（[0-9]+ 项）.*冠层覆盖度.*块茎干物质.*查看详情/);
        assert.doesNotMatch(cards[0].textContent, /叶面积指数|地上生物量/);
        assert.match(cards[1].textContent, /预测目标（2 项）.*叶面积指数.*地上生物量.*查看详情/);
        assert.match(evaluation.querySelector(".calculation-split").textContent, /数据划分方式.*按观测日期划分.*训练集比例80%.*验证集比例20%/);
        assert.equal(evaluation.querySelectorAll(".calculation-metrics .is-selected").length, fixture.inspection.evaluation.metrics.length);
        assert.match(evaluation.textContent, /评价指标.*R².*RMSE.*MAE/);
        assert.match(host.textContent, /普通最小二乘.*拟合截距/);
      }
    } finally { dom.window.close(); }
  }
});

test("调整比例和评价指标进入可保存的方案，空指标不改配置", async () => {
  const dom = environment(), fixture = fixtures[0];
  let definition = structuredClone(fixture.definition);
  try {
    const view = mountInspection({
      getDefinition: () => definition, inspect: async () => fixture.inspection, onChange() {}, delay: 0,
      onEdit(next) { definition = next; },
    });
    mountWizard({ getDefinition: () => definition, getRecords: () => new Map(), onEdit() {}, validate() {} });
    document.querySelector('[data-stage="calculation"]').click();
    view.schedule(); await tick();
    document.querySelector('#research-evaluation [aria-label="编辑训练策略"]').click();
    const ratio = document.querySelector(".calculation-editor input[type=number]");
    ratio.value = "65";
    ratio.dispatchEvent(new window.Event("input"));
    assert.match(document.querySelector(".calculation-editor").textContent, /验证集比例 35%/);
    document.querySelector(".calculation-editor button[type=submit]").click();
    assert.equal(definition.evaluation.training_percent, 65);
    view.schedule(); await tick();
    document.querySelector('#research-evaluation [aria-label="编辑评价指标"]').click();
    const checks = [...document.querySelectorAll(".calculation-editor input[type=checkbox]")];
    for (const check of checks) check.checked = false;
    document.querySelector(".calculation-editor button[type=submit]").click();
    assert.match(document.querySelector(".calculation-editor [role=status]").textContent, /至少选择一项/);
    assert.equal(definition.evaluation.metrics, undefined);
    checks.find((check) => check.value === "mae").checked = true;
    document.querySelector(".calculation-editor button[type=submit]").click();
    assert.deepEqual(definition.evaluation.metrics, ["mae"]);
    const consumption = spawnSync(python, ["-c", `
import json
import sys
from pathlib import Path
from modarchitect.contracts.research.plans import ResearchPlan
from modarchitect.runtime.preparation import _training_cutoff
from modarchitect.runtime.executor import evaluate
from modarchitect.validation import compile_plan
plan = ResearchPlan.model_validate(json.load(sys.stdin))
compile_plan(plan, adopted=True)
data = json.loads(Path("modarchitect/web/designer/system-study.json").read_text(encoding="utf-8"))["observations"]
cutoff = _training_cutoff(plan, data)
target = plan.evaluation.target_codes[0]
column = next(column for column in data["columns"] if column["code"] == target)
predictions = {"columns": [{**column, "value_kind": "predicted"}],
               "rows": [{**row, "values": {target: row["values"][target] + 1}} for row in data["rows"]]}
metrics = evaluate({"predictions": predictions}, data, {"predictions": cutoff}, list(plan.evaluation.metrics))
print(json.dumps({"cutoff": cutoff, "metrics": metrics,
                  "dates": sorted({row["business_date"] for row in data["rows"]})}))
`], { input: JSON.stringify(definition), encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
    assert.equal(consumption.status, 0, consumption.stderr);
    const executed = JSON.parse(consumption.stdout);
    assert.equal(executed.cutoff, executed.dates[Math.floor(executed.dates.length * .65) - 1]);
    assert.equal(executed.metrics[0].mae, 1);
    assert.equal("rmse" in executed.metrics[0], false);
    assert.equal("r2" in executed.metrics[0], false);
    assert.equal(executed.metrics[0].rows, executed.dates.filter((date) => date > executed.cutoff).length);
  } finally { dom.window.close(); }
});

test("未登记的展示名称使用接口返回值，规则检查详情不进入预览", () => {
  const dom = environment(), fixture = structuredClone(fixtures[0]);
  try {
    fixture.inspection.nodes[0].component.code = "new_component_from_catalog";
    fixture.inspection.nodes[0].name = "新登记计算方法";
    fixture.inspection.nodes[0].method_name = null;
    fixture.inspection.checks.operation = { status: "blocked", issues: [{ code: "future_rule", path: ["composition", "nodes", 0], node: "regression", port: null, message: "新规则的准确说明" }] };
    const host = document.getElementById("research-inspection");
    renderInspection(host, fixture.inspection, { getDefinition: () => fixture.definition });
    assert.match(host.textContent, /新登记计算方法/);
    assert.doesNotMatch(host.textContent, /新规则的准确说明/);
  } finally { dom.window.close(); }
});

test("方案变更和请求乱序不会复用上次通过结果，失败后清空旧资料", async () => {
  const dom = environment(), pending = []; let plan = structuredClone(fixtures[0].definition);
  try {
    const view = mountInspection({ getDefinition: () => plan, inspect: () => new Promise((resolve, reject) => pending.push({ resolve, reject })), onEdit() {}, onTechnical() {}, notify() {}, onChange() {}, delay: 0 });
    view.schedule(); await tick();
    plan.name = "新的方案"; view.schedule(); await tick();
    pending[1].resolve(fixtures[1].inspection); await tick();
    pending[0].resolve(fixtures[0].inspection); await tick();
    assert.equal(view.get().operation, "analyze");
    assert.equal(document.querySelector("#research-inspection .method-principle"), null, "迟到的训练说明不能覆盖当前分析方法");
    assert.equal(view.get().checks.execution.status, "not_checked");
    plan.question = "修改后的问题"; view.schedule();
    assert.equal(view.get(), null);
    assert.equal(document.querySelector(".calculation-overview"), null);
    assert.equal(document.querySelector(".method-principle"), null, "检查新方案前同步清空旧方法原理");
    await tick(); pending[2].reject(new Error("offline")); await tick();
    assert.equal(document.getElementById("research-inspection").textContent, "");
    assert.equal(document.getElementById("research-evaluation").textContent, "");
    assert.match(document.getElementById("inspection-status").textContent, /暂时无法核对/);
    assert.equal(document.getElementById("inspection-retry").hidden, false);
    document.getElementById("inspection-retry").click(); await tick();
    pending[3].resolve(fixtures[0].inspection); await tick();
    assert.equal(document.getElementById("inspection-retry").hidden, true);
    assert.equal(view.get().operation, "train");
    assert.equal(document.querySelectorAll("#research-inspection .method-principle").length, fixtures[0].inspection.nodes.filter((node) => node.presentation).length);
  } finally { dom.window.close(); }
});

test("真实方法目录由同一套卡片渲染，自动沿用指标及默认配置，无手填日期", async () => {
  const dom = environment(); let plan = structuredClone(fixtures[0].definition);
  try {
    const view = mountMethodPicker({
      getDefinition: () => plan, getRecords: () => new Map(Object.entries(catalog)), loadMethods: async () => directory,
      onEdit(next) { plan = next; }, validate: async () => ({ valid: true }), notify() {},
    });
    await view.open();
    assert.deepEqual(new Set([...document.querySelectorAll("#method-list button")].map((button) => button.dataset.method)),
      new Set(directory.items.map((method) => method.component.code + "@" + method.component.revision)));
    assert.equal(document.getElementById("method-picker-preparation").hidden, true);
    assert.match(document.getElementById("method-list").textContent, /作物生长机理模拟.*WOFOST.*待接入.*APSIM/);
    assert.doesNotMatch(document.getElementById("method-list").textContent, /标准观测描述统计/);
    document.querySelector('[data-method="random_forest_training@2"]').click();
    const detail = document.getElementById("method-detail");
    assert.equal(detail.querySelector('input[type="date"]'), null);
    assert.equal(detail.querySelector('[data-field="seed"]').value, "17");
    assert.match(detail.textContent, /开始训练时按观测日期/);
    assert.equal(detail.querySelector("details").open, false);
    document.getElementById("apply-method").click(); await new Promise(setImmediate);
    const configured = Object.values(plan.input_recipes).find((recipe) => recipe.kind === "configuration");
    assert.equal(configured.value.seed, 17);
    assert.equal("training_end" in configured.value, false);
    assert.equal(configured.runtime_fields.training_end, "training_holdout_cutoff_date");
    assert.deepEqual(configured.value.targets, fixtures[0].definition.evaluation.target_codes);
  } finally { dom.window.close(); }
});

test("卫星 NDVI 以第三方指标进入训练，普通选择直接配置训练模型", async () => {
  const dom = environment(); let plan = structuredClone(fixtures[2].definition);
  plan.composition.nodes.at(-1).component.revision = 2;
  try {
    const records = new Map(Object.entries(catalog));
    const getRecords = () => records;
    const wizard = mountWizard({
      getDefinition: () => plan, getRecords,
      getMethod: (ref) => directory.items.find((method) => method.component.code === ref.code && method.component.revision === ref.revision),
      validate() {},
    });
    wizard.render();
    assert.equal(document.getElementById("wizard-method-label").textContent, "当前训练模型");
    assert.equal(document.getElementById("wizard-method").textContent,
      directory.items.find((method) => method.component.code === "multivariate_linear_training" && method.component.revision === 2)?.name || catalog["multivariate_linear_training@2"].definition.name);
    assert.equal(plan.composition.nodes.at(-1).component.revision, 2, "打开选择器不能静默升级旧方案");
    assert.equal(document.getElementById("wizard-method-preparation").hidden, true);
    const picker = mountMethodPicker({
      getDefinition: () => plan, getRecords, loadMethods: async () => directory,
      onEdit(next) { plan = next; }, validate: async () => ({ valid: true }), notify() {},
    });
    await picker.open();
    const preparation = document.getElementById("method-picker-preparation");
    assert.equal(preparation.hidden, true);
    assert.equal(plan.composition.nodes.find((node) => node.component.code === "multivariate_linear_training").component.revision, 2);
    assert.ok(document.querySelector('[data-method="multivariate_linear_training@3"]'));
    assert.doesNotMatch(document.querySelector('[data-method="multivariate_linear_training@3"]').textContent, /当前方法/);
    const steps = document.getElementById("method-target");
    assert.equal(steps.options.length, 1);
    assert.equal(steps.closest("label").hidden, true);
    assert.equal(plan.composition.nodes.find((node) => node.code === steps.value).component.code, "multivariate_linear_training");
    document.querySelector('[data-method="random_forest_training@2"]').click();
    document.getElementById("apply-method").click(); await new Promise(setImmediate);
    assert.ok(plan.composition.nodes.every((node) => node.component.code !== "sentinel_ndvi_features"));
    const trained = plan.composition.nodes.find((node) => node.component.code === "random_forest_training");
    assert.equal(trained.component.revision, 2);
    assert.ok(trained.bindings.some((binding) => binding.port === "observations" && binding.source.node === null && binding.source.port === "observations"));
    wizard.render();
    assert.equal(document.getElementById("wizard-method").textContent, "随机森林回归");
    assert.equal(document.getElementById("wizard-method-preparation").hidden, true);
  } finally { dom.window.close(); }
});
