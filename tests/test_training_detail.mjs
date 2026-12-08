import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { renderTrainingDetail } from "../modarchitect/web/designer/training-detail.js";
import { pairedRows, chart } from "../modarchitect/web/designer/training-charts.js";

const object = { field_ref: "A", crop_code: "maize", season_ref: "2026" };
const row = (point, day, v) => ({ object, sample: { kind: "point", point_ref: point, sample_ref: point, variety_no: "m1" }, business_date: day, values: { lai: v } });
const columns = [{ code: "lai", name: "叶面积指数", unit: "m2_m2" }];
const metric = (rmse, r2) => ({ target: "lai", rmse, r2, mae: rmse, rows: 1, expected_rows: 1 });
const fixture = () => ({ training: { status: "succeeded" }, observations: { columns, rows: [row("P1", "2026-01-01", 0), row("P1", "2026-01-02", 2), row("P2", "2026-01-01", 90)] }, results: { training_diagnostics: { model: { training_cutoff: "2026-01-01", fitted_values: { columns, rows: [row("P1", "2026-01-01", 1), row("P2", "2026-01-01", 91)] }, holdout_values: { columns, rows: [row("P1", "2026-01-02", 5)] }, training_metrics: [metric(1, .5)], holdout_metrics: [metric(3, -2)], baseline: { metrics: [metric(2, -.5)] } } } } });

function withDOM(work) { const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document; try { work(document.querySelector("main"), dom.window); } finally { globalThis.document = previous; dom.window.close(); } }

test("训练成果分别展示实测/训练/留出，筛选用途不改变模型评价，零值和负R²保留", () => withDOM((host, window) => {
  renderTrainingDetail(host, fixture());
  assert.equal(host.querySelectorAll("svg").length, 3);
  assert.match(host.textContent, /留出表现未超过均值基线/); assert.match(host.textContent, /-2/);
  assert.match(host.textContent, /实测为0，不计算/); assert.match(host.textContent, /独立测试：未提供/);
  assert.equal(host.querySelector('polyline[stroke-dasharray]').getAttribute("stroke-dasharray"), "6 4");
  const picker = host.querySelector('[aria-label="筛选样本用途"]'); picker.value = "holdout"; picker.dispatchEvent(new window.Event("change"));
  assert.match(picker.parentElement.textContent, /显示 1 \/ 1 条/); assert.doesNotMatch(picker.parentElement.textContent, /2026-01-01/);
  const scope = host.querySelector('[aria-label="选择地块与采样对象"]'); scope.selectedIndex = 1; scope.dispatchEvent(new window.Event("change"));
  assert.match(host.textContent, /实测 · 1 条/); assert.match(host.textContent, /留出预测 · 0 条/);
}));

test("同一天的不同点、样本和品种不能误配，残差使用模型减实测", () => {
  const data = fixture(), entry = data.results.training_diagnostics.model;
  entry.holdout_values.rows.push({ ...row("P1", "2026-01-02", 99), sample: { ...row("P1", "2026-01-02", 0).sample, sample_ref: "other" } });
  const paired = pairedRows(data.observations, entry, "lai"); assert.equal(paired.length, 3); assert.equal(paired.find((r) => r.use === "holdout").residual, 3);
});

test("多节点相同目标可分别查看；外部名称无HTML执行入口；没有诊断不造曲线", () => withDOM((host, window) => {
  const data = fixture(); data.results.training_diagnostics.second = structuredClone(data.results.training_diagnostics.model); data.results.training_diagnostics.second.fitted_values.columns[0].name = "<img onerror=alert(1)>";
  renderTrainingDetail(host, data); const target = host.querySelector('[aria-label="选择训练节点与目标"]'); assert.equal(target.options.length, 2); target.selectedIndex = 1; target.dispatchEvent(new window.Event("change")); assert.equal(host.querySelector("img"), null);
  renderTrainingDetail(host, { run: { status: "succeeded" } }); assert.equal(host.querySelectorAll("svg").length, 0); assert.match(host.textContent, /没有保存训练拟合诊断/);
}));

test("封存配置、系数与历史状态筛选使用真实返回，历史缺摘要保持可读", () => withDOM((host, window) => {
  const data = fixture(); data.training_detail = { nodes: [{ name: "线性回归", component: { revision: 3 }, configurations: [{ values: { alpha: 0, targets: ["lai"] } }], training_cutoff: "2026-01-01", learned_coefficients: [{ target: columns[0], intercept: 0, terms: [{ feature: { name: "温度", unit: "celsius" }, coefficient: -.5 }] }] }], history: [{ run_id: "RUN1", status: "succeeded", evaluation: [], dataset_snapshot_id: "DATA1" }, { run_id: "RUN2", status: "failed", evaluation: [], dataset_snapshot_id: "DATA2" }] };
  renderTrainingDetail(host, data); assert.match(host.textContent, /-0.5/); assert.match(host.textContent, /正则强度/); assert.match(host.textContent, /DATA1/);
  const filter = host.querySelector('[aria-label="筛选训练运行状态"]'); filter.value = "failed"; filter.dispatchEvent(new window.Event("change")); assert.match(filter.parentElement.textContent, /RUN2/); assert.doesNotMatch(filter.parentElement.textContent, /RUN1/);
}));

test("长序列图表有界且保留留出端点，原配对资料不被抽样改写", () => withDOM((host) => {
  const pairs = Array.from({length:1200}, (_, i) => ({ ...row("P1", "2026-01-01", i), use:i<1100?"train":"holdout", observed:i, predicted:i+1,residual:1 }));
  const svg = chart(pairs, "scatter", "2026-01-01", "m²/m²"); host.append(svg); assert.equal(svg.getAttribute("data-plotted-pairs"),"350"); assert.equal(pairs.length,1200); assert.equal(svg.querySelectorAll("rect").length,100);
}));

test("独立地块评分单独显示，未配置明确提示而不挪用时间留出误差", () => withDOM((host) => {
  const data = fixture(); data.independent_validation={status:"completed",fields:["C 地块"],independent_test_rows:12,recommendation:"只读评分",metric_details:[{target:"lai",unit:"m2_m2",mae:0.2,rmse:0.3,r2:0.8,rows:12,expected_rows:12}]};
  renderTrainingDetail(host,data); assert.match(host.textContent,/独立验证已完成/); assert.match(host.textContent,/C 地块/); assert.match(host.textContent,/12 组（另行评分）/); assert.match(host.textContent,/留出 RMSE/);
  data.independent_validation={status:"not_configured",fields:[],independent_test_rows:0};
  renderTrainingDetail(host,data); assert.match(host.textContent,/未指定独立验证地块/); assert.doesNotMatch(host.textContent,/独立验证已完成/);
}));
