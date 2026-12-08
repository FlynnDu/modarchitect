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

test("独立测试地块须明确选中，保存后不混入训练成员，历史默认请求不补空键", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = [], api = async (path, options) => {
      if (options) { calls.push(options.body); return {scope_id:"new"}; }
      return {scope:null, methods:[], candidates:[{study_id:"A",name:"A 地块",fields:["A"],observation_start:"2025-04-01",observation_end:"2025-04-12"}, {study_id:"C",name:"C 地块",dataset_role:"independent_test",fields:["C"],observation_start:"2025-04-01",observation_end:"2025-04-12"}]};
    };
    const panel = trainingScopePanel({api,studyId:"A",onChanged:async()=>{},report:()=>{}}); document.body.append(panel);
    panel.querySelector("button").click(); await new Promise(setImmediate);
    const check = panel.querySelectorAll('input[type="checkbox"]')[1], role = panel.querySelector('select[data-study-id="C"]');
    assert.equal(check.checked,false); assert.equal(role.value,"independent_test"); assert.equal(role.disabled,true);
    check.click(); panel.querySelector(".actions button").click(); await new Promise(setImmediate);
    assert.deepEqual(calls[0], {study_ids:["A"],independent_test_study_ids:["C"],expected_scope_id:null});
    check.click(); panel.querySelector(".actions button").click(); await new Promise(setImmediate);
    assert.deepEqual(calls[1], {study_ids:["A"],expected_scope_id:"new"});
  } finally {globalThis.document=previous;dom.window.close();}
});

test("独立测试实施入口只说明采用路径，不提供自身拟合操作", async () => {
  const dom=new JSDOM("<main></main>"), previous=globalThis.document; globalThis.document=dom.window.document;
  try {
    const panel=trainingScopePanel({api:async()=>({scope:null,candidates:[{study_id:"C",dataset_role:"independent_test"}]}),studyId:"C",onChanged:async()=>{},report:()=>{}});
    document.body.append(panel); panel.querySelector("button").click(); await new Promise(setImmediate);
    assert.match(panel.textContent,/该实施仅用于独立测试/); assert.equal(panel.querySelector(".actions"),null);
  } finally {globalThis.document=previous;dom.window.close();}
});
