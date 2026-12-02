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
