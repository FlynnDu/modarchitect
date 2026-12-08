import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { datedSamples, monthDays, mountCollectionWorkspace, renderComparison } from "../modarchitect/web/designer/collection-calendar.js";
import { collectionImport } from "../modarchitect/web/designer/collection-import.js";
import { fieldLimits, groupedCalendarEvents, openCollectionForm } from "../modarchitect/web/designer/collection-form-dialog.js";
import { monthGrid } from "../modarchitect/web/designer/calendar-month.js";
import { mountCollectionSettings } from "../modarchitect/web/designer/collection-settings.js";
import { readFile } from "node:fs/promises";

test("旧采集计划按准确项回读，明确重新分组才采用当前作业目录", async () => {
  const dom = new JSDOM(await readFile(new URL("../modarchitect/web/designer/create.html", import.meta.url), "utf8"));
  const previous = globalThis.document, previousOption = globalThis.Option;
  globalThis.document = dom.window.document; globalThis.Option = dom.window.Option;
  try {
    let plan = { crop_code: "potato", purpose: "train", variables: [], input_recipes: {}, evaluation: { target_codes: [] },
      collection_requirements: [{ code: "lai", variable_code: "lai", source: "manual", unit_kind: "point", catalog_binding: { kind: "sampling_indicator", code: "lai", definition_version: "1.1.0", contract_sha256: "a".repeat(64) } }],
      collection_timing: { version: "1.0", manual_interval_days: 7 }, observation_windows: [{ start_month_day: "04-01", end_month_day: "09-30" }],
      collection_plan: [{ item_code: "manual_obs_potato", item_version: "old", enabled: true, interval_days: 3,
        completion_window: { duration_days: 2 }, assignment: "specified_collector", collector_ref: "428" }] };
    const original = structuredClone(plan), calls = [];
    const oldItem = { item_code: "manual_obs_potato", item_version: "old", display_name: "原作物表单", is_automatic: false, indicators: [], requires_sampling_points: true };
    const newItems = ["lai", "soil", "irrigation"].map((code) => ({ item_code: "manual_potato_" + code, item_version: "new",
      display_name: code, is_automatic: false, indicators: [], requires_sampling_points: code !== "irrigation",
      archive: { profile_code: code, profile_name: code, process: "field_observation", sampling_impact: "non_destructive" } }));
    let editor;
    editor = mountCollectionSettings({ getDefinition: () => plan, onEdit: value => { plan = value; editor.render(plan); },
      getInputCatalog: () => ({ items: [] }), cropPolicy: () => null, requiresCrop: () => true,
      request: async (path, body) => {
        if (path.endsWith("crop-types")) return { items: [{ crop_code: "potato", name: "马铃薯" }] };
        if (path.includes("growth-stages")) return { crop_code: "potato", status: "unavailable", items: [] };
        calls.push(structuredClone(body));
        const resolution = { categories: [{ items: body.item_refs ? [oldItem] : newItems }], unresolved: [] };
        if (path.endsWith("/regroup")) return { resolution, conflicts: [], collection_plan: newItems.map(item => ({item_code:item.item_code,item_version:item.item_version,enabled:true,assignment:"specified_collector",collector_ref:null,interval_days:null,completion_window:{duration_days:null}})) };
        return resolution;
      } });
    editor.render(plan); editor.open(plan); await new Promise(setImmediate);
    assert.deepEqual(calls[0].item_refs, [{ item_code: "manual_obs_potato", item_version: "old" }]);
    assert.deepEqual(plan, original, "打开历史项不得静默换类或改变原配置");
    document.getElementById("wizard-prepare-collection").click(); await new Promise(setImmediate);
    assert.deepEqual(calls.at(-1).item_refs, calls[0].item_refs, "重新核对仍沿原准确归组");
    const regroup = document.getElementById("wizard-regroup-collection");
    assert.ok(regroup && !regroup.hidden);
    regroup.click(); await new Promise(setImmediate);
    assert.equal(calls.at(-1).item_refs, undefined, "明确动作才请求当前归档");
    assert.equal(plan.collection_plan.length, 3);
    assert.ok(plan.collection_plan.every((item) => item.interval_days === null && item.collector_ref === null), "新分类不能复制旧安排假装已确认");
    assert.deepEqual(plan.collection_timing, { version: "2.0" });
    assert.equal(document.querySelector('#wizard-collection-editor [name="interval_days"]').value, "", "新归档项不得显示旧统一间隔");
    assert.ok(document.getElementById("wizard-next-initialize").disabled);
    assert.deepEqual(plan.observation_windows, original.observation_windows);
  } finally { globalThis.document = previous; globalThis.Option = previousOption; dom.window.close(); }
});

for (const [label, oldAutomatic, newAutomatic] of [["新增人工作业", false, false], ["新增自动来源", false, true], ["纯自动方案新增来源", true, true]]) {
  test(`准确回读后${label}，明确更新才补新项并保留原安排`, async () => {
    const dom = new JSDOM(await readFile(new URL("../modarchitect/web/designer/create.html", import.meta.url), "utf8"));
    const previous = globalThis.document, previousOption = globalThis.Option;
    globalThis.document = dom.window.document; globalThis.Option = dom.window.Option;
    try {
      const requirement = (code, automatic) => ({ code, variable_code: code, source: automatic ? "third_party" : "manual", unit_kind: "point",
        catalog_binding: { kind: "sampling_indicator", code, definition_version: "1", contract_sha256: code.repeat(64).slice(0, 64) } });
      const item = (code, automatic) => ({ item_code: code, item_version: "1", display_name: code, is_automatic: automatic, indicators: [],
        requires_sampling_points: !automatic, ...(!automatic ? { archive: { profile_code: code, profile_name: code, process: "field_observation", sampling_impact: "non_destructive" } } : {}) });
      const originalRule = { item_code: "first", item_version: "1", interval_days: 3,
        ...(oldAutomatic ? { local_time: "09:00", assignment: "field_manager" }
          : { completion_window: { duration_days: 2 }, assignment: "specified_collector", collector_ref: "428" }) };
      let plan = { crop_code: "potato", purpose: "train", variables: [], input_recipes: {}, evaluation: { target_codes: [] },
        collection_requirements: [requirement("first", oldAutomatic)], ...(!oldAutomatic ? { collection_timing: { version: "2.0" } } : {}),
        observation_windows: [{ start_month_day: "04-01", end_month_day: "09-30" }], collection_plan: [structuredClone(originalRule)] };
      const calls = [], first = item("first", oldAutomatic), second = item("second", newAutomatic);
      let editor;
      editor = mountCollectionSettings({ getDefinition: () => plan, onEdit: value => { plan = value; editor.render(plan); },
        getInputCatalog: () => ({ items: [] }), cropPolicy: () => null, requiresCrop: () => true,
        request: async (path, body) => {
          if (path.endsWith("crop-types")) return { items: [{ crop_code: "potato", name: "马铃薯" }] };
          if (path.includes("growth-stages")) return { crop_code: "potato", status: "unavailable", items: [] };
          calls.push(structuredClone(body));
          const resolution = { categories: [{ items: body.item_refs ? [first] : [first, second] }],
            unresolved: body.item_refs && body.indicators.length === 2 ? [{ key: "sampling_indicator:second@1", reason: "no_mapping_for_crop" }] : [] };
          if (path.endsWith("/regroup")) return { resolution, conflicts: [], collection_plan: [body.previous_rules[0], {item_code:second.item_code,item_version:second.item_version,enabled:true,assignment:newAutomatic?"field_manager":"specified_collector",...(newAutomatic?{interval_days:1,local_time:"02:00"}:{collector_ref:null,interval_days:null,completion_window:{duration_days:null}})}] };
          return resolution;
        } });
      editor.render(plan); editor.open(plan); await new Promise(setImmediate);
      assert.match(document.querySelector('#wizard-collection-status').textContent, /1 个启用/, "API省略enabled时沿合同默认启用");
      assert.equal(document.querySelector('#wizard-collection-editor input[type="checkbox"]').checked, true);
      plan.collection_requirements.push(requirement("second", newAutomatic));
      editor.render(plan); editor.open(plan); await new Promise(setImmediate);
      assert.deepEqual(calls.at(-1).item_refs, [{ item_code: "first", item_version: "1" }]);
      assert.deepEqual(plan.collection_plan, [originalRule], "新增指标不应静默重写旧计划");
      const refresh = document.getElementById("wizard-regroup-collection");
      assert.equal(refresh.hidden, false, "必须有明确补齐当前采集项的入口");
      let expectedRule = originalRule;
      if (!oldAutomatic && !newAutomatic) {
        const form = document.querySelector("#wizard-collection-editor form");
        form.querySelector('[name="interval_days"]').value = "8";
        form.querySelector('[name="collector_ref"]').value = "429";
        form.dispatchEvent(new dom.window.Event("input", { bubbles: true }));
        form.dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true }));
        expectedRule = { ...originalRule, enabled: true, interval_days: 8, local_time: null, collector_ref: "429", growth_stages: { mode: "all" } };
        assert.deepEqual(plan.collection_plan, [originalRule], "缺项时先暂存本项有效安排");
      }
      refresh.click(); await new Promise(setImmediate);
      assert.equal(calls.at(-1).item_refs, undefined);
      assert.equal(plan.collection_plan.length, 2);
      assert.deepEqual(plan.collection_plan[0], expectedRule, "原准确项及已经保存的本项修改均保留");
      if (oldAutomatic) assert.equal(plan.collection_timing, undefined, "旧自动调度不能随补项变成平台每日策略");
      if (newAutomatic) {
        assert.equal(plan.collection_plan[1].interval_days, 1, "新增自动来源使用平台每日策略");
        assert.equal(plan.collection_plan[1].local_time, "02:00", "没有历史全局策略也必须能生成新自动任务");
      }
      if (!newAutomatic) {
        assert.equal(plan.collection_plan[1].interval_days, null);
        assert.equal(plan.collection_plan[1].collector_ref, null);
        assert.equal(document.getElementById("wizard-next-initialize").disabled, true);
      }
    } finally { globalThis.document = previous; globalThis.Option = previousOption; dom.window.close(); }
  });
}

test("三天细条的各日入口保留同一任务和所点击日期，跨周跨月仍显示", () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const opened = [], row = { event_id: "one", calendar_date: "2026-10-31", collection_window: { start_date: "2026-10-31", end_date: "2026-11-02" }, rule: { display_name: "人工采集" } };
    const draw = month => monthGrid(month, [row], { dateOf: row => row.calendar_date, card: (event, day) => {
      const button = document.createElement("button"); button.textContent = "采集"; button.addEventListener("click", () => opened.push([event.event_id, day])); return button;
    } });
    const october = draw("2026-10"), grid = draw("2026-11");
    document.querySelector("main").append(grid);
    october.querySelector('[data-window-date="2026-10-31"]').click();
    for (const day of ["2026-11-01", "2026-11-02"]) grid.querySelector('[data-window-date="' + day + '"]').click();
    assert.deepEqual(opened, [["one", "2026-10-31"], ["one", "2026-11-01"], ["one", "2026-11-02"]]);
    assert.equal(grid.querySelectorAll(".calendar-window").length, 2);
    assert.match(grid.querySelector('[data-window-date="2026-11-02"]').getAttribute("aria-label"), /完成一次/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("历史窗口补录日期留空，不把点击日或计划日冒充实际采样日", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  dom.window.HTMLDialogElement.prototype.showModal = function() { this.open = true; };
  try {
    const row = { event_id: "one", business_date: "2025-11-10", selected_date: "2025-11-12", field_ref: "f", collection_window: { start_date: "2025-11-10", end_date: "2025-11-12" }, rule: { display_name: "采集" } };
    await openCollectionForm({ host: document.querySelector("main"), row, access: "manage", onAccepted() {}, api: async () => ({ members: [], can_submit: true, event_ids: ["one"], form: { fields: {}, validation_rules: [] } }) });
    const time = document.querySelector('[name="observed_on"]');
    assert.equal(time.value, ""); assert.equal(time.min, "2025-11-10"); assert.equal(time.max, "2025-11-12"); assert.equal(row.business_date, "2025-11-10");
    assert.equal(document.querySelector('[name="observed_at"], [name="evidence_refs"]'), null);
    assert.match(document.querySelector("dialog").textContent, /数据按实际采样日期保存/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("采样编辑去掉计划时刻，持续天数留空或3天均保存为全天且打开不改旧规则", async () => {
  const dom = new JSDOM(await readFile(new URL("../modarchitect/web/designer/create.html", import.meta.url), "utf8"));
  const previous = globalThis.document, oldOption = globalThis.Option; globalThis.document = dom.window.document; globalThis.Option = dom.window.Option;
  try {
    let plan = { crop_code: "maize", purpose: "train", variables: [], input_recipes: {}, evaluation: { target_codes: [] }, collection_requirements: [{ code: "height", variable_code: "height", source: "manual", unit_kind: "point", catalog_binding: { kind: "sampling_indicator", code: "height", definition_version: "1", contract_sha256: "x" } }], collection_timing: { version: "1.0", manual_interval_days: 3 }, observation_windows: [{ start_month_day: "11-01", end_month_day: "11-30" }], collection_plan: [{ item_code: "manual", item_version: "1", enabled: true, assignment: "field_manager", local_time: "06:00" }] };
    const item = { item_code: "manual", item_version: "1", display_name: "人工采集", is_automatic: false, indicators: [], requires_sampling_points: true };
    let editor;
    editor = mountCollectionSettings({ getDefinition: () => plan, onEdit: value => { plan = value; editor.render(plan); }, getInputCatalog: () => ({ items: [] }), cropPolicy: () => null, requiresCrop: () => true,
      request: async path => path.endsWith("crop-types") ? { items: [{ crop_code: "maize", name: "玉米" }] } : path.includes("growth-stages") ? { crop_code: "maize", status: "unavailable", items: [] } : { categories: [{ items: [item] }], unresolved: [] } });
    editor.render(plan); editor.open(plan); await new Promise(resolve => setImmediate(resolve));
    const host = document.querySelector("#wizard-collection-editor");
    assert.equal(host.querySelector('[type="time"]'), null); assert.match(host.textContent, /留空表示仅计划当天/); assert.equal(plan.collection_plan[0].local_time, "06:00");
    for (const value of ["3", ""]) {
      const duration = host.querySelector('[name="duration_days"]'); duration.value = value;
      host.querySelector('[name="collector_ref"]').value = "428";
      host.querySelector("form").dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true }));
      assert.equal(plan.collection_plan[0].local_time, null); assert.equal(plan.collection_plan[0].completion_window.duration_days, value ? 3 : null);
    }
  } finally { globalThis.document = previous; globalThis.Option = oldOption; dom.window.close(); }
});

test("日历按服务端采集组归并，全部测量成员完成才显示完成", () => {
  const grouped = groupedCalendarEvents([{ event_id: "a", collection_group_id: "g", status: "completed" }, { event_id: "b", collection_group_id: "g", status: "pending" }, { event_id: "c", status: "completed" }]);
  assert.equal(grouped.length, 2); assert.equal(grouped[0].status, "pending"); assert.equal(grouped[0].members.length, 2);
  assert.equal(groupedCalendarEvents([{ collection_group_id: "g", status: "pending" }, { collection_group_id: "g", status: "not_applicable" }])[0].status, "pending");
  assert.match(fieldLimits({ type: "number", minimum: 0, maximum: 1 }), /≥ 0，≤ 1/);
  assert.match(fieldLimits({ type: "number", exclusiveMinimum: 0 }), /> 0/);
});

test("同地块多个采样单元显示一项，部分完成默认打开待填单元并保留独立表单", () => {
  const common = { kind: "manual", calendar_group_id: "field-soil-2026-12-02", business_date: "2026-12-02", field_ref: "field-1" };
  const rows = [{ ...common, event_id: "p1", collection_group_id: "form-p1", point_ref: "P01", status: "completed" },
    { ...common, event_id: "p2", collection_group_id: "form-p2", point_ref: "P02", status: "pending" }];
  const [group] = groupedCalendarEvents(rows);
  assert.equal(groupedCalendarEvents(rows).length, 1);
  assert.equal(group.event_id, "p2");
  assert.equal(group.status, "pending");
  assert.deepEqual(group.sampling_progress, { total: 2, completed: 1, not_applicable: 0, locations: 2 });
  assert.deepEqual(group.members.map(row => row.collection_group_id), ["form-p1", "form-p2"]);
});

test("地块卡片完成进度按准确表单计数，不重复计算同点的多个测量成员", () => {
  const base = { kind: "manual", calendar_group_id: "field", point_ref: "P01", collection_group_id: "joint-form" };
  const members = [{ ...base, event_id: "a", status: "completed" }, { ...base, event_id: "b", status: "pending" },
    { ...base, point_ref: "P02", collection_group_id: "other-form", event_id: "c", status: "completed" }];
  const [partial] = groupedCalendarEvents(members);
  assert.deepEqual(partial.sampling_progress, { total: 2, completed: 1, not_applicable: 0, locations: 2 });
  const [complete] = groupedCalendarEvents(members.map(member => ({ ...member, status: "completed" })));
  assert.equal(complete.status, "completed"); assert.equal(complete.sampling_progress.completed, 2);
  assert.equal(groupedCalendarEvents([...members, { ...members[0], calendar_group_id: "other-field", event_id: "d" }]).length, 2);
});

for (const bindingIssue of [false, true]) test(`分页返回多个点时地块一条跨日条带，绑定异常=${bindingIssue}保持正确查看权限`, async () => {
  const dom = new JSDOM('<h1 id="study-name"></h1><p id="study-period"></p><main></main>'), previous = globalThis.document;
  globalThis.document = dom.window.document;
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  try {
    const common = { kind: "manual", calendar_group_id: "field-soil", business_date: "2026-12-02", calendar_date: "2026-12-02", scheduled_at: "2026-12-02T00:00:00+08:00",
      collection_window: { start_date: "2026-12-02", end_date: "2026-12-03" }, field_ref: "field", business_context: { name: "测试地块" }, collector_ref: "428", rule: { display_name: "土壤检测" } };
    const p1 = { ...common, event_id: "p1", collection_group_id: "form1", point_ref: "P01", status: "completed" }, p2 = { ...common, event_id: "p2", collection_group_id: "form2", point_ref: "P02", status: "pending" }, requests = [];
    const api = async path => {
      requests.push(path);
      if (path === "/collection-summary") return { name: "测试研究", observation_start: "2026-12-01", observation_end: "2026-12-31", application: { settings_json: {} }, ...(bindingIssue ? { binding_issue: { message: "绑定已失效", reason: "需要重新核对" } } : {}) };
      if (path === "/collection-application/requirements") return { manual_rules: [], automatic_rules: [] };
      if (path === "/collection-scheduler") return { status: "online" };
      if (path.includes("collection-calendar?")) return path.includes("offset=0") ? { items: [p1], next_offset: 1 } : { items: [p2], next_offset: null };
      if (path === "/collection-calendar/p2/form") return { collection_group_id: "form2", calendar_group_id: "field-soil", sampling_options: [p1, p2], members: [p2], event_ids: ["p2"], can_submit: true, form: { fields: {}, validation_rules: [] } };
      if (path === "/collection-calendar/p1/form") return { collection_group_id: "form1", calendar_group_id: "field-soil", sampling_options: [p1, p2], members: [p1], event_ids: [], can_submit: false, form: { fields: {} } };
      throw Error(path);
    };
    const host = document.querySelector("main"); await mountCollectionWorkspace({ host, api, view: "calendar", access: bindingIssue ? "manage" : "read" });
    const cards = host.querySelector('[data-date="2026-12-02"]').querySelectorAll('.calendar-event');
    assert.equal(cards.length, 1); assert.match(cards[0].textContent, /测试地块/); assert.doesNotMatch(cards[0].textContent, /P01|P02/);
    assert.match(cards[0].textContent, /2 个采样单元.*已完成 1\/2 份采集/);
    cards[0].click(); await new Promise(setImmediate);
    const expected = bindingIssue ? "p1" : "p2";
    assert.ok(requests.includes('/collection-calendar/' + expected + '/form'));
    const selector = host.querySelector('[name="sampling_event"]'); assert.equal(selector.options.length, 2); assert.equal(selector.value, expected);
    assert.equal(host.querySelector('dialog button[type="submit"]'), null);
    if (bindingIssue) {
      selector.value = "p2"; selector.dispatchEvent(new dom.window.Event("change")); await new Promise(setImmediate);
      assert.equal(host.querySelector('dialog button[type="submit"]'), null, "绑定异常时有管理权限也不能借切点恢复写入");
    }
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("配置摘要相同不代表同一次采集，跨日、时刻和对象的预览成员分别保留", () => {
  const common = { kind: "automatic", spec_sha256: "same-rule-and-object", indicators: [] };
  const rows = [
    { ...common, business_date: "2026-08-27", scheduled_at: "2026-08-28T02:00:00+08:00" },
    { ...common, business_date: "2026-08-28", scheduled_at: "2026-08-29T02:00:00+08:00" },
    { ...common, business_date: "2026-08-28", scheduled_at: "2026-08-29T03:00:00+08:00" },
    { ...common, business_date: "2026-08-28", scheduled_at: "2026-08-29T03:00:00+08:00", field_ref: "another-field" },
  ];
  const grouped = groupedCalendarEvents(rows);
  assert.equal(grouped.length, rows.length);
  assert.deepEqual(grouped.map((row) => row.members), rows.map((row) => [row]));
  const events = rows.slice(0, 2).map((row, index) => ({ ...row, event_id: "event-" + index }));
  assert.equal(groupedCalendarEvents(events).length, 2);
});

test("联合录入弹框展示指标、推算阶段和限制，失败保留输入且不再选择周期", async () => {
  const dom = new JSDOM('<button id="trigger">采集任务</button><main></main>'), previous = globalThis.document; globalThis.document = dom.window.document;
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  dom.window.HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new dom.window.Event("close")); };
  try {
    const trigger = document.querySelector("#trigger"); trigger.focus();
    const definition = { name: "冠层覆盖度", unit: "fraction", schema: { type: "number", minimum: 0, maximum: 1 } };
    const detail = { entry_format: "indicator_results_v1", can_submit: true, event_ids: ["a", "b"], members: [{ status: "pending" }], planned_growth_stage: { sowing_date: "2026-08-27", stages: [{ name: "块茎形成期", start_date: "2026-10-11", end_date: "2026-10-17", duration_days: 7 }] },
      form: { indicators: [{ name: "冠层覆盖度", field_code: "cover", unit: "fraction", requirement: { method: { evidence_required: true } } }, { name: "块茎干物质", field_code: "dm", unit: "kg_ha", requirement: { method: { evidence_required: true } } }], fields: { cover: definition, dm: { name: "块茎干物质", unit: "kg_ha", schema: { type: "number", minimum: 0 }, guidance: "参考换算：鲜重 × 干物质比例 ÷ 面积 × 10000" } }, calculations: {}, validation_rules: [] } };
    const calls = [];
    await openCollectionForm({ host: document.querySelector("main"), access: "manage", row: { event_id: "a", business_date: "2026-10-11", field_ref: "地块", point_ref: "P01", collector_ref: "448", rule: { display_name: "马铃薯植株与块茎干物质", local_time: "09:00" } },
      api: async (url, options) => { calls.push([url, options]); if (options) throw Error("范围校验未通过"); return detail; }, onAccepted: () => assert.fail("错误不得验收") });
    const dialog = document.querySelector("dialog"); assert.ok(dialog.open); assert.equal(dialog.querySelectorAll("select").length, 0);
    assert.match(dialog.textContent, /块茎形成期/); assert.match(dialog.textContent, /2026-10-11 至 2026-10-17/); assert.match(dialog.textContent, /2026-08-27/);
    assert.match(dialog.textContent, /≥ 0，≤ 1/); assert.ok(dialog.querySelector('[name="dm"]')); assert.equal(dialog.querySelector('[name="evidence_refs"]'), null); assert.equal(dialog.querySelector('[name="area"]'), null);
    dialog.querySelector('[name="observed_on"]').value = "2026-10-11";
    for (const [name, value] of [["cover", ".4"], ["dm", "5000"]]) dialog.querySelector('[name="'+name+'"]').value = value;
    const form = dialog.querySelector("form"); form.dispatchEvent(new dom.window.Event("input", { bubbles: true }));
    assert.match(dialog.querySelector("details").textContent, /参考换算/); assert.equal(dialog.querySelector("output"), null);
    form.dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true })); await new Promise(r => setImmediate(r));
    assert.equal(dialog.querySelector('[name="cover"]').value, ".4"); assert.match(dialog.querySelector('[role="alert"]').textContent, /范围校验/);
    assert.deepEqual(calls[1][1].body.event_ids, ["a", "b"]); assert.deepEqual(calls[1][1].body.observations[0].measurements.dm, { value: 5000, unit: "kg_ha" }); assert.equal("evidence_refs" in calls[1][1].body.observations[0], false); assert.equal(calls[1][1].body.observations[0].observed_on, "2026-10-11"); assert.equal(calls[1][1].body.entry_format, "indicator_results_v1");
    dialog.close(); assert.equal(document.activeElement, trigger);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("历史补录选择采集项，不另猜任务日期；上传按文件识别", () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const panel = collectionImport({ api: async () => {}, onAccepted: () => {} });
    assert.equal(panel.querySelectorAll('select[name="collection_import_item"]').length, 1);
    assert.equal(panel.querySelectorAll('input[type="date"]').length, 0);
    assert.match(panel.textContent, /该项截至今天/); assert.match(panel.textContent, /按文件自动识别采集项/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("Excel补录预检不写入、改变文件使确认失效、确认沿相同文件入库", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = [], accepted = [], bytes = new Uint8Array([1, 2]).buffer;
    const panel = collectionImport({ rules: [{ rule_code: "one", display_name: "人工指标" }], start: "2025-04-01", end: "2025-04-03",
      api: async (path, options) => { calls.push([path, options]); return { tasks: 2, records: 3, blank_rows: 1 }; }, onAccepted: async (result) => accepted.push(result) });
    document.querySelector("main").append(panel);
    const file = panel.querySelector('[type="file"]'), buttons = [...panel.querySelectorAll("button")], preview = buttons.find((el) => el.textContent === "预检文件"), commit = buttons.find((el) => el.textContent === "确认入库");
    Object.defineProperty(file, "files", { value: [{ name: "观测.xlsx", size: 2, arrayBuffer: async () => bytes }] });
    const settle = () => new Promise((resolve) => setImmediate(resolve));
    file.dispatchEvent(new dom.window.Event("change")); assert.equal(commit.disabled, true);
    preview.click(); await settle(); assert.equal(commit.disabled, false); assert.match(panel.textContent, /尚未入库/); assert.equal(accepted.length, 0);
    file.dispatchEvent(new dom.window.Event("change")); assert.equal(commit.disabled, true);
    preview.click(); await settle(); commit.click(); await settle();
    const uploads = calls.filter(([path]) => path.includes("/groups?"));
    assert.equal(accepted.length, 1); assert.equal(uploads.length, 3); assert.match(uploads[0][0], /preview=true/); assert.match(uploads[2][0], /preview=false/); assert.equal(uploads[2][1].binary, bytes); assert.equal(commit.disabled, true);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("Excel错误有可聚焦提示且不能确认，失败不会显示导入成功", async () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const panel = collectionImport({ rules: [{ rule_code: "one", display_name: "人工指标" }], start: "2025-04-01", end: "2025-04-03",
      api: async () => { throw Error("Excel第4行：缺少冠层覆盖度"); }, onAccepted: () => assert.fail("不能入库") });
    document.querySelector("main").append(panel);
    const file = panel.querySelector('[type="file"]'); Object.defineProperty(file, "files", { value: [{ name: "数据.xlsx", size: 1, arrayBuffer: async () => new ArrayBuffer(1) }] }); file.dispatchEvent(new dom.window.Event("change"));
    [...panel.querySelectorAll("button")].find((el) => el.textContent === "预检文件").click(); await new Promise((resolve) => setImmediate(resolve));
    assert.match(panel.querySelector(".error").textContent, /第4行/); assert.equal(document.activeElement, panel.querySelector(".error"));
    assert.equal([...panel.querySelectorAll("button")].find((el) => el.textContent === "确认入库").disabled, true);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("训练日历初次显示最新记录，独立切换月份且不触发业务写入", async () => {
  const dom = new JSDOM('<h1 id="study-name"></h1><p id="study-period"></p><main></main>'), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const calls = [], host = document.querySelector("main");
    await mountCollectionWorkspace({ host, view: "training", access: "read", api: async (path) => {
      calls.push(path); assert.equal(path, "/training");
      return { name: "苏沁研究", observation_start: "2027-03-15", observation_end: "2027-05-25", application: { settings_json: { daily_training_time: "08:00" } }, training: { status: "collecting_data" }, daily_training: [
        { scheduled_date: "2026-12-01", training_json: { status: "collecting_data", message: "十二月等待" } },
        { scheduled_date: "2026-11-28", training_json: { status: "collecting_data", message: "十一月等待" } }
      ] };
    } });
    const picker = () => host.querySelector('[aria-label="训练记录月份"]');
    const click = (name) => [...host.querySelectorAll("button")].find((el) => el.textContent === name).click();
    assert.equal(picker().value, "2026-12"); assert.match(host.textContent, /十二月等待/);
    click("下个月"); assert.equal(picker().value, "2027-01"); assert.equal(host.querySelectorAll(".calendar-event").length, 0);
    click("上个月"); assert.equal(picker().value, "2026-12");
    picker().value = "2026-11"; picker().dispatchEvent(new dom.window.Event("change"));
    assert.match(host.textContent, /十一月等待/);
    assert.deepEqual(calls, ["/training"]);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("破坏性取样按日期保留实际样本，不默认为跨日同一样本", () => {
  assert.deepEqual(datedSamples("2026-11-01=a,b\n2026-11-03=c，d"), { "2026-11-01": ["a", "b"], "2026-11-03": ["c", "d"] });
  assert.throws(() => datedSamples("2026-11-01=a\n2026-11-01=b"));
  assert.throws(() => datedSamples(""));
});

test("日历保留月边界和完整周，不依赖本机时区", () => {
  const days = monthDays("2026-11"); assert.equal(days.length % 7, 0); assert.equal(days.filter((day) => day.inMonth).length, 30);
  assert.equal(days[0].day, "2026-11-01"); assert.equal(days.at(-1).day, "2026-12-05");
  assert.equal(monthDays("2028-02").filter((day) => day.inMonth).length, 29);
});

test("实测、拟合、留出分别呈现，不合并同地块的不同采样区域", () => {
  const dom = new JSDOM("<main></main>"), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const object = { field_ref: "A", crop_code: "maize", season_ref: "2026" }, sample = (point) => ({ kind: "point", point_ref: point, sample_ref: point, variety_no: "m1" });
    const row = (point, day, value) => ({ object, sample: sample(point), business_date: day, values: { lai: value } });
    const columns = [{ code: "lai", name: "叶面积指数", unit: "m2_m2", value_kind: "observed" }];
    const observed = { columns, rows: [row("p1", "2026-11-01", 1), row("p1", "2026-11-02", 2), row("p2", "2026-11-01", 80)] };
    const diagnostics = { model: { training_cutoff: "2026-11-01", fitted_values: { columns, rows: [row("p1", "2026-11-01", 1.1), row("p2", "2026-11-01", 79)] }, holdout_values: { columns, rows: [row("p1", "2026-11-02", 2.2)] } } };
    const host = document.querySelector("main"); renderComparison(host, observed, diagnostics);
    assert.equal(host.querySelectorAll("circle").length, 4); assert.match(host.textContent, /训练拟合 · 1 条/); assert.match(host.textContent, /留出预测 · 1 条/);
    const scope = host.querySelector('[aria-label="比较地块与采样单元"]'); scope.selectedIndex = 1; scope.dispatchEvent(new dom.window.Event("change"));
    assert.equal(host.querySelectorAll("circle").length, 2); assert.match(host.textContent, /留出预测 · 0 条/);
  } finally { globalThis.document = previous; dom.window.close(); }
});

test("实际执行日归入日历，分页全部读取，外部名称不会插入 HTML", async () => {
  const dom = new JSDOM('<h1 id="study-name"></h1><p id="study-period"></p><main></main>'), previous = globalThis.document; globalThis.document = dom.window.document;
  try {
    const requests = [], event = { event_id: "e", kind: "automatic", calendar_date: "2026-11-02", business_date: "2026-11-01", scheduled_at: "2026-11-02T01:00:00Z", status: "planned", object: { field_ref: "A" }, rule: { display_name: "<img src=x onerror=alert(1)>" } };
    const api = async (path) => { requests.push(path); if (path === "/training") return { name: "玉米研究", observation_start: "2026-11-01", observation_end: "2026-11-30", application: { settings_json: { occurrence_count: 1 } }, training: { status: "insufficient_data" } }; if (path === "/collection-application/requirements") return { manual_rules: [], automatic_rules: [], objects: [], sampling_points: [] }; if (path === "/collection-scheduler") return { status: "unavailable", message: "海豚时钟待配置" }; if (path.includes("collection-calendar?")) return path.includes("offset=0") ? { items: [event], next_offset: 200 } : { items: [], next_offset: null }; throw new Error("Unexpected API " + path); };
    const host = document.querySelector("main"); await mountCollectionWorkspace({ host, api });
    assert.equal(requests.filter((path) => path.includes("collection-calendar?")).length, 2); assert.equal(host.querySelectorAll("img").length, 0);
    const card = host.querySelector(".calendar-event"); assert.equal(card.closest(".calendar-day").querySelector(".day-number").textContent, "2");
    assert.match(host.textContent, /数据不足，尚未开始训练/); assert.match(host.textContent, /海豚时钟待配置/); assert.equal(host.querySelector('button.primary'), null);
  } finally { globalThis.document = previous; dom.window.close(); }
});


// 人员统一日历：使用真实挂载函数和协议替身验收展示与提交边界。
import { mountCollector, numericMeasurement } from "../modarchitect/web/designer/collector-calendar.js";

const collectorJob = (id, day, fields, extra = {}) => ({ job_id: id, collector_ref: "C1", field_name: "玉米试验田",
  window: { start_date: day, end_date: day }, status: "pending", revision_sha256: "a".repeat(64),
  scope: { business_context: { site_id: 101 }, point_ref: "P01", sample_ref: null, repeat_ref: null },
  form: { fields: Object.fromEntries(fields.map(([code, name, unit]) => [code, { name, unit, schema: { type: "number", minimum: 0 } }])) },
  members: [{ study_id: "study-A", task_id: "task-" + id, status: "pending" }], observations: [], ...extra });

async function collectorFixture(jobs, { width = 1440, access = "manage", candidates = [], reuseError = false } = {}) {
  const dom = new JSDOM('<main id="collector-test-root"></main>', { url: "http://localhost/designer/collector-calendar.html?month=2025-04" });
  const original = new Map(), values = { document: dom.window.document, location: dom.window.location, history: dom.window.history,
    matchMedia: query => ({ matches: width <= Number(query.match(/max-width:\s*(\d+)px/)[1]) }),
    addEventListener: dom.window.addEventListener.bind(dom.window), confirm: () => true };
  for (const [key, value] of Object.entries(values)) { original.set(key, { exists: key in globalThis, value: globalThis[key] }); globalThis[key] = value; }
  dom.window.HTMLElement.prototype.scrollIntoView = () => {};
  const records = new Map(jobs.map(job => [job.job_id, structuredClone(job)])), calls = [];
  const request = async (path, options = {}) => {
    calls.push({ path, ...structuredClone(options) });
    if (path === "/session") return { collector_ref: "C1", access };
    if (path.startsWith("/jobs?")) return { items: structuredClone([...records.values()]), has_more: false, next_offset: records.size };
    const route = path.match(/^\/jobs\/([^/]+)(?:\/(reuse-candidates|submission|adoption))?$/);
    assert.ok(route, "意外的人员API路径：" + path);
    const job = records.get(route[1]);
    if (route[2] === "reuse-candidates") { if (reuseError) throw Error("模拟候选读取暂不可用"); return { items: structuredClone(candidates) }; }
    if (route[2] === "adoption") { job.status = "adopted"; job.observations = [{ record_ref: "original:source-record", observed_on: job.window.start_date, measurements: Object.fromEntries(Object.entries(job.form.fields).map(([code, field]) => [code, { value: 2.5, unit: field.unit }])) }]; return { status: "adopted" }; }
    if (route[2] === "submission") {
      job.observations = options.body.observations.map(row => ({ ...row, observation_id: "original-" + job.job_id }));
      job.status = "completed"; job.members.forEach(member => { member.status = "completed"; });
      return { status: "completed" };
    }
    return structuredClone(job);
  };
  const root = document.getElementById("collector-test-root");
  try { await mountCollector(root, request); }
  catch (error) { dom.window.close(); for (const [key, saved] of original) saved.exists ? globalThis[key] = saved.value : delete globalThis[key]; throw error; }
  return { root, calls, dom, records,
    settle: async () => { await new Promise(setImmediate); await new Promise(setImmediate); },
    close: () => { dom.window.close(); for (const [key, saved] of original) saved.exists ? globalThis[key] = saved.value : delete globalThis[key]; } };
}
const canopyFields = [["height_cm", "株高", "cm"], ["lai_point", "叶面积指数", "m2_m2"]];
const soilFields = [["soil_nitrate_n_0_20cm", "0–20 cm 土样硝态氮", "mg_kg"]];

test("人员日历同日卡片显示不同中文指标，列表按业务日聚拢", async () => {
  const fixture = await collectorFixture([collectorJob("soil-2", "2025-04-02", soilFields), collectorJob("canopy-1", "2025-04-01", canopyFields), collectorJob("soil-1", "2025-04-01", soilFields)]);
  try {
    const calendarCards = [...fixture.root.querySelectorAll(".calendar-event")];
    assert.ok(calendarCards.some(card => /株高.*叶面积指数/.test(card.textContent)));
    assert.ok(calendarCards.some(card => /硝态氮/.test(card.textContent)));
    [...fixture.root.querySelectorAll("button")].find(button => button.textContent === "待办列表").click();
    const cards = [...fixture.root.querySelectorAll(".collector-job")];
    assert.deepEqual(cards.map(card => card.dataset.jobId), ["soil-1", "canopy-1", "soil-2"]);
    assert.ok(cards.every(card => card.querySelector(".collector-status")), "状态必须以明文徽章呈现");
  } finally { fixture.close(); }
});

test("人员日历同日再按地块、点位及采集项稳定排序", async () => {
  const row = (id, field, point) => collectorJob(id, "2025-04-01", canopyFields, { field_name: field, scope: { business_context: { site_id: 101 }, point_ref: point } });
  const canopy = row("p2", "A田", "P2"); canopy.scope.repeat_ref = "A";
  const soil = collectorJob("soil", "2025-04-01", soilFields, { field_name: "A田", scope: { business_context: { site_id: 101 }, point_ref: "P2", repeat_ref: "Z" } });
  const fixture = await collectorFixture([row("z", "B田", "P01"), row("p10", "A田", "P10"), canopy, soil], { width: 390 });
  try { assert.deepEqual([...fixture.root.querySelectorAll(".collector-job")].map(card => card.dataset.jobId), ["soil", "p2", "p10", "z"]); }
  finally { fixture.close(); }
});

for (const width of [390, 768]) test(`人员日历${width}px首次默认列表，允许手动切回可访问的月历`, async () => {
  const fixture = await collectorFixture([collectorJob("one", "2025-04-01", canopyFields)], { width });
  try {
    const modes = [...fixture.root.querySelectorAll(".collector-mode button")];
    assert.equal(modes.find(button => button.textContent === "待办列表").getAttribute("aria-pressed"), "true");
    assert.equal(fixture.root.querySelector(".calendar-grid"), null);
    modes.find(button => button.textContent === "月历").click();
    const scroll = fixture.root.querySelector(".calendar-scroll");
    assert.ok(scroll && scroll.tabIndex === 0 && /月历/.test(scroll.getAttribute("aria-label")), "横向滚动区可键盘到达且有说明");
    fixture.root.querySelector(".collector-toolbar").dispatchEvent(new fixture.dom.window.Event("submit", { bubbles: true, cancelable: true })); await fixture.settle();
    assert.ok(fixture.root.querySelector(".calendar-grid"), "用户手动选择月历后刷新不应被强制切回列表");
  } finally { fixture.close(); }
});

test("人员日历详情明示共同窗口、采样位置及样本与复测标识", async () => {
  const job = collectorJob("one", "2025-04-01", canopyFields, { window: { start_date: "2025-04-01", end_date: "2025-04-03" },
    scope: { business_context: { site_id: 101 }, point_ref: "P01", sample_ref: "PL01", repeat_ref: "复测-02" } });
  const fixture = await collectorFixture([job]);
  try {
    fixture.root.querySelector(".calendar-event").click(); await fixture.settle();
    const metadata = fixture.root.querySelector(".collector-detail-meta");
    assert.ok(metadata); assert.match(metadata.textContent, /可采集窗口.*2025-04-01.*2025-04-03/);
    for (const text of ["P01", "PL01", "复测-02"]) assert.ok(metadata.textContent.includes(text));
    assert.match(fixture.root.querySelector(".collector-existing").textContent, /采用既有观测.*暂无可复用的同位置同规程历史观测/);
  } finally { fixture.close(); }
});

test("人员日历只读长编号完整可选择，指标显示科学单位", async () => {
  const record = "observation:" + "abcdef0123456789".repeat(4);
  const job = collectorJob("one", "2025-04-01", [["lai_point", "叶面积指数", "m2_m2"]], { status: "completed",
    observations: [{ record_ref: record, observed_on: "2025-04-01", measurements: { lai_point: { value: 2.5, unit: "m2_m2" } } }] });
  const fixture = await collectorFixture([job]);
  try {
    fixture.root.querySelector(".calendar-event").click(); await fixture.settle();
    const reference = fixture.root.querySelector(".collector-record-ref");
    assert.equal(reference?.textContent, record); assert.notEqual(reference.tagName, "INPUT");
    assert.match(fixture.root.querySelector(".collector-saved").textContent, /2.5 m²\/m²/);
    assert.equal(fixture.root.querySelector(".collector-form button[type=submit]").disabled, true);
  } finally { fixture.close(); }
});

test("人员日历单位美化仅影响显示，提交继续使用冻结原单位", async () => {
  const fixture = await collectorFixture([collectorJob("one", "2025-04-01", soilFields)]);
  try {
    fixture.root.querySelector(".calendar-event").click(); await fixture.settle();
    assert.match(fixture.root.querySelector(".collector-form").textContent, /mg\/kg/);
    const form = fixture.root.querySelector(".collector-form form"), day = form.querySelector('input[type="date"]'), input = form.querySelector('input[inputmode="decimal"]');
    day.value = "2025-04-01"; input.value = "2.5";
    form.dispatchEvent(new fixture.dom.window.Event("submit", { bubbles: true, cancelable: true })); await fixture.settle();
    const submission = fixture.calls.find(call => call.path.endsWith("/submission"));
    assert.deepEqual(submission.body.observations[0].measurements.soil_nitrate_n_0_20cm, { value: 2.5, unit: "mg_kg" });
    assert.deepEqual(numericMeasurement("1.2", { unit: "m2_m2", schema: { type: "number" } }), { value: 1.2, unit: "m2_m2" });
  } finally { fixture.close(); }
});

test("人员日历五种状态都有明文徽章，语义色文字达到AA对比度", async () => {
  const statuses = ["pending", "partial", "completed", "adopted", "not_applicable"];
  const fixture = await collectorFixture(statuses.map(status => collectorJob(status, "2025-04-01", canopyFields, { status })), { width: 390 });
  try {
    const cards = fixture.root.querySelectorAll(".collector-job"); assert.equal(cards.length, 5);
    for (const card of cards) assert.ok(card.querySelector(".collector-status")?.textContent);
    const css = await readFile(new URL("../modarchitect/web/designer/collector-calendar.css", import.meta.url), "utf8");
    const luminance = hex => hex.match(/[0-9a-f]{2}/gi).map(value => parseInt(value, 16) / 255).map(value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4).reduce((sum, value, index) => sum + value * [.2126, .7152, .0722][index], 0);
    for (const status of statuses) {
      const block = css.match(new RegExp("\\.collector-task-card\\." + status + "\\s*\\{([^}]*)\\}"))?.[1]; assert.ok(block, status + "缺少语义色");
      const color = name => block.match(new RegExp(name + "\\s*:\\s*(#[0-9a-f]{6})", "i"))?.[1];
      const ink = color("--task-badge-ink"), background = color("--task-badge-bg"); assert.ok(ink && background);
      const levels = [luminance(ink.slice(1)), luminance(background.slice(1))].sort((a, b) => a - b);
      assert.ok((levels[1] + .05) / (levels[0] + .05) >= 4.5, status + "徽章对比度不足4.5:1");
    }
  } finally { fixture.close(); }
});


test("人员日历有历史候选时保留明确采用动作与原协议", async () => {
  const candidate = { job_id: "source-job", revision_sha256: "b".repeat(64), observed_dates: ["2025-04-01"] };
  const fixture = await collectorFixture([collectorJob("one", "2025-04-01", canopyFields)], { candidates: [candidate] });
  try {
    fixture.root.querySelector(".calendar-event").click(); await fixture.settle();
    const reuse = fixture.root.querySelector(".collector-existing");
    reuse.querySelector("summary").click();
    assert.match(reuse.textContent, /2025-04-01/);
    reuse.querySelector("button").click(); await fixture.settle();
    const adoption = fixture.calls.find(call => call.path.endsWith("/adoption"));
    assert.deepEqual(adoption.body, { source_job_id: "source-job", revision_sha256: "a".repeat(64), source_revision_sha256: "b".repeat(64) });
    assert.match(fixture.root.querySelector(".collector-form").textContent, /没有新增田间采集次数/);
  } finally { fixture.close(); }
});

for (const [name, access, task] of [["只读授权", "read", "task"], ["尚未物化", "manage", null]]) {
  test(`人员日历${name}保留采用说明但不查询或开放采用动作`, async () => {
    const fixture = await collectorFixture([collectorJob("one", "2025-04-01", canopyFields, { members: [{ study_id: "A", task_id: task, status: "pending" }] })], { access });
    try {
      fixture.root.querySelector(".calendar-event").click(); await fixture.settle();
      assert.match(fixture.root.querySelector(".collector-existing").textContent, /采用既有观测/);
      assert.equal(fixture.root.querySelector(".collector-existing button"), null);
      assert.equal(fixture.calls.some(call => call.path.endsWith("reuse-candidates")), false);
      assert.equal(fixture.root.querySelector(".collector-form button[type=submit]").disabled, true);
    } finally { fixture.close(); }
  });
}

test("人员日历可选历史观测读取失败不隐藏当前采集表单", async () => {
  const fixture = await collectorFixture([collectorJob("one", "2025-04-01", canopyFields)], { reuseError: true });
  try {
    fixture.root.querySelector(".calendar-event").click(); await fixture.settle();
    assert.match(fixture.root.querySelector(".collector-existing").textContent, /暂未读取成功/);
    assert.ok(fixture.root.querySelector('input[inputmode="decimal"]'));
    assert.equal(fixture.root.querySelector(".collector-form button[type=submit]").disabled, false);
  } finally { fixture.close(); }
});

test("人员日历指标摘要按文本展示，外来名称不插入HTML", async () => {
  const fixture = await collectorFixture([collectorJob("one", "2025-04-01", [["lai_point", "<img src=x onerror=alert(1)>", "m2_m2"]])]);
  try { assert.equal(fixture.root.querySelectorAll("img").length, 0); assert.ok(fixture.root.querySelector(".calendar-event").textContent.includes("<img")); }
  finally { fixture.close(); }
});
