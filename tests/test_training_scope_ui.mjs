import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { trainingScopePanel, featureSelectionPanel } from "../modarchitect/web/designer/training-scope.js";

test("训练范围显式采用，编辑后不能沿旧范围运行，异常不显示成功", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = [], reports = [], messages = [];
    const api = async (path, options) => {
      calls.push([path, options]);
      if (!options) return { scope: null, methods: [{ code: "multivariate_linear_training", revision: 2 }], candidates: ["A", "B"].map((study_id) => ({ study_id, name: "<script>地块" + study_id, fields: [study_id], observation_start: "2026-08-27", observation_end: "2026-12-27" })) };
      if (path === "/training-scope") return { scope_id: "scope1" };
      throw Error("所选成员尚未就绪");
    };
    const panel = trainingScopePanel({ api, studyId: "A", report: (text, error) => reports.push([text,error]), onChanged: () => messages.push("refresh") }); document.querySelector("main").append(panel);
    assert.equal(calls.length, 0);
    panel.querySelector("button").click(); await new Promise(setImmediate);
    assert.equal(panel.querySelector("script"), null);
    const checks = panel.querySelectorAll('input[type="checkbox"]'); assert.ok(checks[0].checked && checks[0].disabled); assert.equal(checks[1].checked, false);
    checks[1].click(); checks[2].click(); const actions = panel.querySelector(".actions").querySelectorAll("button"); assert.ok(actions[1].disabled);
    actions[0].click(); await new Promise(setImmediate);
    assert.deepEqual(calls[1][1].body, { study_ids: ["A","B"], expected_scope_id: null, method: {code:"multivariate_linear_training",revision:3} });
    actions[1].click(); await new Promise(setImmediate); assert.equal(reports.at(-1)[1], true); assert.equal(messages.length, 0);
    checks[1].click(); assert.ok(actions[1].disabled);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("模型详情明确展示保留的固定背景，不把常量说成无影响", () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const panel = featureSelectionPanel([{active_features:["weather"],constants:{soil:23.3}}], [{code:"soil",name:"土壤黏粒",unit:"%"}]);
    assert.match(panel.textContent,/固定背景/); assert.match(panel.textContent,/土壤黏粒 · %：23.3/); assert.match(panel.textContent,/本次未拟合其独立影响/);
  } finally { globalThis.document = previous; dom.window.close(); }
});
