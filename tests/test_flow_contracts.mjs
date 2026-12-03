import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";
import { flowOverview, applyFlowPresentation } from "../modarchitect/web/designer/flow-overview.js";
import { expandDataEntry } from "../docs/examples/expand-research-data-entry.mjs";
import { flowDataset, studySettings } from "../modarchitect/web/designer/modeling.js";
import { researchFlow } from "../modarchitect/web/designer/research-flow.js";

// 采用正式 API 使用的完整合同，覆盖缺少旧展示元数据的新修订。
const python = process.env.MODARCHITECT_TEST_PYTHON || fileURLToPath(new URL(process.platform === "win32" ? "../.venv/Scripts/python.exe" : "../.venv/bin/python", import.meta.url));
const response = spawnSync(python, ["-X", "utf8", "-c", `
import json
from modarchitect.catalog import catalog
from modarchitect.runtime.service import component_record
from modarchitect.study_templates import template, template_view
from modarchitect.inspection import inspect_definition
plan = template_view(template('soil-weather-satellite-lai'), include_definition=True)['definition']
print(json.dumps({'template': template_view(template('soil-weather-satellite-lai'), include_definition=True),
                  'inspection': inspect_definition(plan).model_dump(mode='json'),
                  'records': {code+'@'+str(revision): component_record(row) for (code, revision), row in catalog().items()}}))
`], { encoding: "utf8", maxBuffer: 10 * 1024 * 1024, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
assert.equal(response.status, 0, response.stderr);
const fixture = JSON.parse(response.stdout), records = new Map(Object.entries(fixture.records)), plan = fixture.template.definition;
const overview = (definition = plan, context = {}, catalog = records) => flowOverview(definition, catalog, context);

test("当前模板用真实新版合同在无数据时也保留划分与评价，不扩大引导编辑资格", () => {
  const previous = JSON.stringify(plan), model = plan.composition.nodes[0], record = records.get(model.component.code + "@" + model.component.revision);
  assert.equal(record.definition.configuration.research_model?.kind, undefined);
  const flow = overview();
  assert.equal(flow.stages.length, 5);
  assert.deepEqual(new Set(flow.stages.map((stage) => stage.kind)), new Set(["input", "partition", "calculation", "product", "evaluation"]));
  assert.equal(flow.edges.length, 5);
  assert.ok(flow.edges.some((edge) => edge.from === "dataset" && edge.to === "node:regression"));
  assert.ok(flow.edges.some((edge) => edge.from === "dataset" && edge.to === "evaluation" && edge.kind === "validation"));
  assert.equal(flow.split.rows, null); assert.equal(flow.split.holdout, null);
  assert.equal(flow.stages.find((stage) => stage.kind === "evaluation").status, "待检验");
  assert.equal(studySettings(plan, records), null);
  assert.equal(JSON.stringify(plan), previous);
});

test("其它标准训练方法沿真实输入用途识别流程，不按算法名称或旧 kind 判断", () => {
  const candidates = [...records.values()].filter((record) => {
    const schema = record.research_contract.request_schema, capability = record.research_contract.capabilities;
    return capability?.operations.includes("train") && schema?.properties?.features && schema.properties.targets && schema.properties.training_end;
  });
  assert.ok(candidates.length >= 20);
  for (const record of candidates) {
    const definition = structuredClone(plan); definition.composition.nodes[0].component = { code: record.definition.code, revision: record.definition.revision };
    assert.equal(overview(definition).stages.length, 5, record.definition.code + "@" + record.definition.revision);
  }
});

test("实际观测与封存截止日决定样本划分，自动截止未生成时不补造数量", () => {
  const table = { columns: plan.variables, rows: ["2025-05-19", "2025-05-20", "2025-05-21", "2025-05-22"].map((business_date) => ({ business_date, object: { field_ref: "field-a", crop_code: "maize", season_ref: "season" }, values: {} })) };
  const flow = overview(plan, { data: table }); assert.equal(flow.split.periods.training, 2); assert.equal(flow.split.holdout, 2);
  const automatic = structuredClone(plan), request = automatic.input_recipes.regression_config;
  delete request.value.training_end; request.runtime_fields.training_end = "training_holdout_cutoff_date";
  assert.equal(flowDataset(automatic, table, null, records).holdout, null);
  const sealed = { kind: "train", result_json: { pipeline: { cutoffs: { regression: "2025-05-20" } } } };
  assert.equal(flowDataset(automatic, table, sealed, records).periods.training, 2);
  assert.equal(flowDataset(automatic, table, sealed, records).holdout, 2);
});

test("未知或不相容的合同与划分不能冒充训练留出，预测不复用训练分支", () => {
  assert.equal(overview(plan, {}, new Map()).split, null);
  assert.equal(overview(plan, { run: { kind: "predict" } }).split, null);
  for (const change of [
    (definition) => { definition.purpose = "analyze"; },
    (definition) => { definition.evaluation.split_unit = "field_season"; },
    (definition) => { definition.input_recipes.regression_config.value.targets = [...definition.input_recipes.regression_config.value.features]; },
    (definition) => { definition.input_recipes.regression_config.runtime_fields.training_end = "unregistered_cutoff"; },
  ]) { const definition = structuredClone(plan); change(definition); assert.equal(overview(definition).split, null); }
  const model = plan.composition.nodes.at(-1).component;
  const key = `${model.code}@${model.revision}`;
  const incomplete = new Map(records), record = structuredClone(incomplete.get(key));
  delete record.research_contract.capabilities.inference; incomplete.set(key, record);
  assert.equal(overview(plan, {}, incomplete).split, null);
});

test("同名历史版本保留六环节及五环节，准确来源和中间处理不被新模板覆盖", () => {
  for (const [file, count] of [["study-templates-archive-v4.json", 6], ["study-templates-archive-v6.json", 5]]) {
    const rows = JSON.parse(readFileSync(new URL("../modarchitect/contracts/" + file, import.meta.url), "utf8"));
    const historical = rows.find((row) => row.id === "soil-weather-satellite-lai");
    assert.equal(overview(historical.definition).stages.length, count);
  }
});

test("真实流程渲染保留五张卡与留出实测分支，未运行时不显示完成或评价数值", () => {
  const dom = new JSDOM('<main id="host"></main>', { url: "http://localhost/designer/" }), previous = { window: globalThis.window, document: globalThis.document };
  globalThis.window = dom.window; globalThis.document = dom.window.document;
  try {
    const host = document.querySelector("#host"); researchFlow(host, plan, records);
    assert.equal(host.querySelectorAll(".research-stage-card").length, 5);
    assert.ok(host.querySelector('[data-flow-kind="partition"]')); assert.ok(host.querySelector('[data-flow-kind="evaluation"]'));
    assert.ok(host.querySelector('[data-from="dataset"][data-to="evaluation"][data-kind="validation"]'));
    assert.doesNotMatch(host.querySelector('[data-flow-kind="evaluation"]').textContent, /已计算|验证通过|独立验证通过/);
  } finally { globalThis.window = previous.window; globalThis.document = previous.document; dom.window.close(); }
});

test("平台准确流程合同在内置与业务适配共享六节点，修改API文案无需改前端", () => {
  const inspection = structuredClone(fixture.inspection), before = JSON.stringify(plan), base = overview();
  const copy = inspection.flow_presentation;
  for (const entry of copy.stages) if (["partition", "evaluation", "data_entry"].includes(entry.kind)) {
    entry.title = "平台新文案：" + entry.title; entry.description = "平台统一说明：" + entry.kind;
  }
  const native = overview(plan, { inspection, definitionSha256: copy.definition_sha256 });
  const business = expandDataEntry(base, inspection, copy.definition_sha256);
  assert.deepEqual(native, business);
  assert.equal(native.stages.length, 6); assert.equal(native.edges.length, 6);
  for (const entry of copy.stages.filter((entry) => ["partition", "evaluation", "data_entry"].includes(entry.kind))) {
    assert.equal(native.stages.find((stage) => stage.code === entry.code).title, entry.title);
    assert.equal(native.stages.find((stage) => stage.code === entry.code).description, entry.description);
  }
  assert.equal(native.stages.find((stage) => stage.kind === "data_entry").status, "待接入");
  assert.ok(native.edges.some((edge) => edge.from === "dataset" && edge.to === "evaluation" && edge.kind === "validation"));
  assert.ok(native.edges.some((edge) => edge.from === "data-entry:observations" && edge.to === "dataset"));
  assert.equal(applyFlowPresentation(native, inspection), native);
  assert.equal(base.stages.length, 5); assert.equal(JSON.stringify(plan), before);
});

test("旧API、未来显示合同及不匹配的准确方案摘要保留原流程，不串接别的资料", () => {
  const base = overview(), inspection = structuredClone(fixture.inspection);
  assert.equal(applyFlowPresentation(base, null), base);
  assert.equal(applyFlowPresentation(base, { ...inspection, flow_presentation: null }), base);
  assert.equal(applyFlowPresentation(base, inspection, "0".repeat(64)), base);
  inspection.flow_presentation.schema_version = "2.0";
  assert.equal(applyFlowPresentation(base, inspection), base);
  inspection.flow_presentation.schema_version = "1.0";
  inspection.flow_presentation.stages.find((entry) => entry.kind === "data_entry").input_code = "other_observations";
  assert.equal(applyFlowPresentation(base, inspection).stages.length, 5);
  const predicted = overview(plan, { inspection: fixture.inspection, run: { kind: "predict" } });
  assert.ok(predicted.stages.every((stage) => !["partition", "data_entry"].includes(stage.kind)));
  assert.equal(JSON.stringify(predicted).includes("平台新文案"), false);
});

test("平台标题作为安全文本显示，数据接入无回执时不声称实际完成", () => {
  const dom = new JSDOM('<main id="host"></main>', { url: "http://localhost/designer/" }), previous = { window: globalThis.window, document: globalThis.document };
  globalThis.window = dom.window; globalThis.document = dom.window.document;
  try {
    const inspection = structuredClone(fixture.inspection), entry = inspection.flow_presentation.stages.find((item) => item.kind === "data_entry");
    entry.title = '<img src=x onerror="alert(1)">'; entry.description = "服务端的接入说明";
    const host = document.querySelector("#host"); researchFlow(host, plan, records, { inspection });
    const card = host.querySelector('[data-flow-kind="data_entry"]');
    assert.equal(card.querySelector("h3").textContent, entry.title);
    assert.ok(card.textContent.includes(entry.description)); assert.ok(card.textContent.includes("待接入"));
    assert.equal(host.querySelector("img, script, [onerror]"), null);
    assert.doesNotMatch(card.textContent, /已完成|0 条|100%/);
  } finally { globalThis.window = previous.window; globalThis.document = previous.document; dom.window.close(); }
});
