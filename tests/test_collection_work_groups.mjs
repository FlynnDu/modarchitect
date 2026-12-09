import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { JSDOM } from "jsdom";
import { mountCollectionSettings } from "../modarchitect/web/designer/collection-settings.js";

for (const conflict of [false, true]) test(conflict ? "旧土壤规则冲突展示阶段差异，并可保留独立安排" : "新建土壤作业未填人员和频率也可分别安排", async () => {
  const dom = new JSDOM(await readFile(new URL("../modarchitect/web/designer/create.html", import.meta.url), "utf8"));
  const previousDocument = globalThis.document, previousOption = globalThis.Option;
  globalThis.document = dom.window.document; globalThis.Option = dom.window.Option;
  try {
    const refs = ["soil_exchangeable_k", "soil_nitrate", "soil_olsen_p"].map(code => ({item_code:"manual_potato_" + code,item_version:"2026-12-02.1"}));
    const oldRules = refs.map((ref,index) => ({...ref,enabled:true,interval_days:7,assignment:"specified_collector",collector_ref:"428",completion_window:{duration_days:2},growth_stages:{mode:"selected",template_sha256:"a".repeat(64),stage_codes:["stage-" + index]}}));
    const current = {item_code:"manual_potato_soil_testing",item_version:"2026-12-02.2",display_name:"马铃薯 · 土壤检测",is_automatic:false,
      indicators:[],requires_sampling_points:true,archive:{profile_code:"soil_testing"},independent_item_refs:refs,current_for_new_plan:true};
    const oldItems = refs.map(ref=>({...current,...ref,current_for_new_plan:false,independent_item_refs:[]}));
    let plan={crop_code:"potato",purpose:"train",variables:[],input_recipes:{},evaluation:{target_codes:[]},
      collection_requirements:[{code:"soil_olsen_p_0_20cm",variable_code:"soil_olsen_p_0_20cm",source:"manual",unit_kind:"point",catalog_binding:{kind:"sampling_indicator",code:"soil_olsen_p_0_20cm",definition_version:"1.0.0"}}],
      collection_timing:{version:"2.0"},observation_windows:[{start_month_day:"04-01",end_month_day:"09-30"}],...(conflict?{collection_plan:structuredClone(oldRules)}:{})};
    const original=structuredClone(plan), calls=[];
    let editor;
    editor=mountCollectionSettings({getDefinition:()=>plan,onEdit:value=>{plan=value;editor.render(plan);},getInputCatalog:()=>({items:[]}),cropPolicy:()=>null,requiresCrop:()=>true,
      request:async(path,body)=>{
        if(path.endsWith("crop-types"))return {items:[{crop_code:"potato",name:"马铃薯"}]};
        if(path.includes("growth-stages"))return {crop_code:"potato",status:"unavailable",items:[]};
        calls.push({path,body:structuredClone(body)});
        const resolution={categories:[{items:[current]}],unresolved:[]};
        if(path.endsWith("/regroup")) {
          if(conflict&&!body.keep_separate?.length)return {resolution,collection_plan:null,conflicts:[{...current,fields:["growth_stages"],choices:oldRules}]};
          const rules=conflict?body.previous_rules:refs.map(ref=>({...body.previous_rules[0],...ref}));
          return {resolution:{categories:[{items:oldItems}],unresolved:[]},collection_plan:rules,conflicts:[]};
        }
        return body.item_refs?{categories:[{items:oldItems}],unresolved:[]}:resolution;
      }});
    editor.render(plan);editor.open(plan);await new Promise(setImmediate);
    if(conflict) {
      document.getElementById("wizard-regroup-collection").click();await new Promise(setImmediate);
      assert.deepEqual(plan,original,"冲突预览不能先改写方案");
      assert.match(document.body.textContent,/生育阶段/);
      assert.match(document.body.textContent,/stage-0/);
      assert.match(document.body.textContent,/stage-1/);
      [...document.querySelectorAll("button")].find(button=>button.textContent==="保留这些项目各自的安排").click();
    } else {
      assert.equal(plan.collection_plan[0].collector_ref,null);
      [...document.querySelectorAll("button")].find(button=>button.textContent.includes("分别安排成员项目")).click();
    }
    await new Promise(setImmediate);
    assert.equal(calls.at(-1).path,"/api/v1/model-center/collection-items/regroup");
    assert.equal(plan.collection_plan.length,3);
    if(conflict)assert.deepEqual(plan.collection_plan,oldRules);
    else assert.ok(plan.collection_plan.every(rule=>rule.collector_ref===null&&rule.interval_days===null));
  } finally {globalThis.document=previousDocument;globalThis.Option=previousOption;dom.window.close();}
});

const tomatoAlignment = {
  status: "mismatched", target_interval_days: 3, target_days: 10, estimated_overlap_days: 2,
  mismatched_inputs: [{variable_code: "canopy_ppfd_observed", name: "冠层 PPFD", item_code: "micro", item_version: "1",
    input_interval_days: 7, estimated_overlap_days: 2, overlap_cycle_days: 21, temporal_volatility: "fast_microclimate"}],
  suggestions: [
    {action: "sync_intervals", message: "按同日起采估算，每 21 天重合 1 次，长期平均每 30 天约 1.43 次，占参考目标采集日约 14.29%。可统一频率，或使用 3 天与 6 天的倍数间隔。"},
    {action: "exclude_incomplete", message: "只采用完整行。", same_day_rows: 2, meets_sampling_thresholds: false},
    {action: "configure_past_inputs", message: "填写日龄和依据。", caution: "瞬时读数随光照快速变化。",
      inputs: [{variable_code: "canopy_ppfd_observed", caution: "优先同步实测，跨日须核对时效。", suggested_max_age_days: null}]},
  ],
};

test("多频诊断从采集计划进入准确项，排除缺行与过去窗口均须明确保存", async () => {
  const dom = new JSDOM(await readFile(new URL("../modarchitect/web/designer/create.html", import.meta.url), "utf8"));
  const oldDocument = globalThis.document, oldOption = globalThis.Option;
  globalThis.document = dom.window.document; globalThis.Option = dom.window.Option;
  try {
    const targets = ["fruit_set_count"], variables = ["canopy_ppfd_observed", ...targets];
    const groups = ["micro", "fruit"].map(item_code => ({item_code, item_version: "1", display_name: item_code, is_automatic: false,
      indicators: [], requires_sampling_points: true}));
    let plan = {crop_code: "tomato", purpose: "train", objective: "prediction", variables: variables.map(code => ({code, name: code})),
      input_recipes: {observations: {kind: "observations", variable_codes: variables}}, evaluation: {target_codes: targets},
      collection_requirements: variables.map(code => ({code, variable_code: code, unit_kind: code === targets[0] ? "plant" : "point",
        source: "manual", catalog_binding: {kind: "sampling_indicator", code, definition_version: "1"}})),
      observation_windows: [{start_month_day: "05-01", end_month_day: "06-01"}], collection_timing: {version: "2.0"},
      collection_plan: groups.map(({item_code, item_version}) => ({item_code, item_version, interval_days: item_code === "micro" ? 7 : 3,
        assignment: "specified_collector", collector_ref: "428", completion_window: {duration_days: 1}}))};
    let editor, checks = 0;
    editor = mountCollectionSettings({getDefinition: () => plan, onEdit: value => {plan = value; editor.render(plan);},
      getInputCatalog: () => ({items: []}), cropPolicy: () => null, requiresCrop: () => true, request: async (path, body) => {
        if (path.endsWith("crop-types")) return {items: [{crop_code: "tomato", name: "番茄"}]};
        if (path.includes("growth-stages")) return {crop_code: "tomato", status: "unavailable", items: []};
        if (path.startsWith("./validate?")) {
          checks++;
          assert.equal(body.collection_plan.find(row => row.item_code === "micro").interval_days, 7);
          return {frequency_alignment: {...tomatoAlignment, target_days: null, estimated_overlap_days: null}};
        }
        return {categories: [{items: groups}], unresolved: []};
      }});
    editor.render(plan); editor.open(plan); await new Promise(setImmediate);
    const card = document.querySelector(".frequency-alignment");
    const action = label => [...card.querySelectorAll("button")].find(button => button.textContent === label);
    assert.match(card.textContent, /目标指标每 3 天采集一次/);
    assert.match(card.textContent, /冠层 PPFD · 每 7 天/);
    assert.match(card.textContent, /绑定地块与种植周期后/);
    assert.match(card.textContent, /随光照快速变化/);
    assert.match(card.textContent, /每 30 天约 1\.43 次.*14\.29%/);
    assert.match(card.textContent, /3 天与 6 天的倍数间隔/);
    assert.equal(checks, 1);
    action("调整采集项频率").click();
    assert.equal(document.querySelector('#wizard-collection-editor [name="interval_days"]').value, "7");
    const panel = document.querySelector(".sampling-alignment");
    action("选择仅保留完整行").click();
    assert.ok(panel.open);
    assert.equal(panel.querySelector("select").value, "exclude");
    assert.equal(plan.observation_alignment, undefined, "选择建议后仍需显式保存");
    action("配置有限过去窗口").click();
    assert.match(panel.textContent, /跨日须核对时效/);
    const age = panel.querySelector('input[type="number"]');
    assert.equal(age.value, "", "快变指标不能默认填充日龄");
    assert.equal(document.activeElement, age);
    age.value = "1"; age.dispatchEvent(new dom.window.Event("input", {bubbles: true}));
    const form = panel.querySelector("form");
    form.dispatchEvent(new dom.window.Event("submit", {bubbles: true, cancelable: true}));
    assert.equal(plan.observation_alignment, undefined, "录入过去日龄必须填写理由");
    panel.querySelector("textarea").value = "同一物候内需独立核对代表性";
    form.dispatchEvent(new dom.window.Event("submit", {bubbles: true, cancelable: true}));
    assert.deepEqual(plan.observation_alignment.past_inputs, [{variable_code: "canopy_ppfd_observed", max_age_days: 1,
      rationale: "同一物候内需独立核对代表性"}]);
    assert.equal(plan.observation_alignment.incomplete_rows, "exclude");
  } finally { globalThis.document = oldDocument; globalThis.Option = oldOption; dom.window.close(); }
});

test("实施预览展示实际重合天数、窗口和门槛，兼容没有诊断的旧响应", async () => {
  const dom = new JSDOM("<main></main>");
  const previous = globalThis.document;
  globalThis.document = dom.window.document;
  try {
    const {mountTaskPreview} = await import("../modarchitect/web/designer/collection-task-preview.js");
    const host = document.querySelector("main");
    const preview = {items: [], total: 0, preview_sha256: "test",
      model_data_coverage: {status: "gaps", can_activate: false, planned_rows: 10, complete_rows: 2, incomplete_rows: 8}};
    await mountTaskPreview(host, {data: {...preview, frequency_alignment: {...tomatoAlignment,
      completion_window: {same_day_dates: 3, same_day_rows: 3, meets_sampling_thresholds: true},
      coverage: {basis: "completion_window_feasibility", complete_dates: 3, complete_rows: 3, same_day_rows: 3}}},
      payload: {}, editHref: "create.html?study=version#sampling"});
    const card = host.querySelector(".frequency-alignment");
    assert.match(card.textContent, /原定同日齐全 2 天/);
    assert.match(card.textContent, /完成窗口内的可行安排/);
    assert.match(card.textContent, /已找到 3 天、3 条完整行 · 预计覆盖方案采样门槛/);
    assert.match(card.textContent, /未达方案采样门槛/);
    assert.equal(card.querySelector("a").getAttribute("href"), "create.html?study=version#sampling");
    const confirmation = () => [...host.querySelectorAll("button")].find(button => button.textContent === "确认下达采集任务");
    assert.equal(confirmation().disabled, true);
    host.replaceChildren();
    await mountTaskPreview(host, {data: preview, payload: {}});
    assert.equal(host.querySelector(".frequency-alignment"), null);
    assert.equal(confirmation().disabled, true);
  } finally { globalThis.document = previous; dom.window.close(); }
});
