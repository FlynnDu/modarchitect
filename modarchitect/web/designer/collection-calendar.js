import { bindingForm } from "./collection-bindings.js?v=binding-review1";
import { collectionImport } from "./collection-import.js?v=collection-backfill1";
import { monthDays, monthGrid } from "./calendar-month.js?v=task-calendar2";
export { monthDays } from "./calendar-month.js?v=task-calendar2";
export { datedSamples } from "./collection-bindings.js?v=binding-review1";
const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; if (cls) el.className = cls; return el; };
const unit = (value) => ({ kg_ha: "kg/ha", m2_m2: "m²/m²", g: "g", cm: "cm" })[value] || value || "";
export const statusLabels = { planned: "待下达", awaiting_stage: "待确认阶段", not_applicable: "阶段不适用", pending: "待采集", completed: "已完成", queued: "等待海豚执行", dispatching: "正在投递", submitted: "已调度", running: "正在执行", succeeded: "已完成", failed: "执行失败", uncertain: "回执待对账", cancelled: "已取消", collecting_data: "正在积累数据", waiting_collection: "采集尚未完成", waiting_data: "数据尚未齐备", insufficient_data: "数据不足，尚未开始训练", waiting_execution: "运行环境待就绪", ready: "已达到训练门槛", preparing: "正在封存训练资料", no_new_data: "资料未更新，本日不重复训练", not_applied: "尚未实施采集计划" };
const labelStatus = (value) => statusLabels[value] || value;
const objectKey = (row) => JSON.stringify([row.object.field_ref, row.object.crop_code, row.object.season_ref,
  row.sample ? [row.sample.kind, row.sample.point_ref, row.sample.sample_ref, row.sample.variety_no] : null]);
const sameObject = (a, b) => a.field_ref === b.field_ref && a.crop_code === b.crop_code && a.season_ref === b.season_ref;
const splitValues = (text) => text.split(/[,，\n]/).map((value) => value.trim()).filter(Boolean);
const numeric = (value) => Number.isFinite(value) ? Number(value.toPrecision(5)).toString() : "暂不可计算";

function field(parent, title, { type = "text", required = true, value = "", readonly = false } = {}) {
  const label = node("label", title, "field"), input = node("input");
  input.type = type; input.required = required; input.value = value; input.readOnly = readonly; label.append(input); parent.append(label); return input;
}

function button(text, action, cls = "button") {
  const el = node("button", text, cls); el.type = "button"; el.addEventListener("click", action); return el;
}

export function renderComparison(host, observed, diagnostics) {
  host.replaceChildren();
  const entries = Object.values(diagnostics || {});
  if (!observed?.rows?.length || !entries.length) { host.append(node("p", "完成首轮训练后，在这里查看实测、训练拟合及留出表现。", "empty")); return; }
  const controls = node("div", "", "toolbar"), target = node("select"), scope = node("select"), chart = node("div");
  target.setAttribute("aria-label", "比较目标指标"); scope.setAttribute("aria-label", "比较地块与采样单元");
  const columns = new Map(entries.flatMap((entry) => entry.fitted_values.columns.map((column) => [column.code, column])));
  for (const column of columns.values()) { const option = node("option", column.name + " · " + unit(column.unit)); option.value = column.code; target.append(option); }
  const objects = new Map(observed.rows.map((row) => [objectKey(row), row]));
  for (const [key, row] of objects) { const sample = row.sample; const option = node("option", row.object.field_ref + (sample ? " / " + sample.point_ref + (sample.sample_ref !== sample.point_ref ? " / " + sample.sample_ref : "") : " / 整地块")); option.value = key; scope.append(option); }
  const targetLabel = node("label", "目标 "), scopeLabel = node("label", "采样对象 "); targetLabel.append(target); scopeLabel.append(scope); controls.append(targetLabel, scopeLabel); host.append(controls, chart);
  const draw = () => {
    chart.replaceChildren();
    const code = target.value, entry = entries.find((item) => item.fitted_values.columns.some((column) => column.code === code));
    const reference = observed.rows.filter((row) => objectKey(row) === scope.value && Number.isFinite(row.values[code])).sort((a, b) => a.business_date.localeCompare(b.business_date));
    const fitted = entry.fitted_values.rows.filter((row) => objectKey(row) === scope.value && Number.isFinite(row.values[code]));
    const held = (entry.holdout_values?.rows || []).filter((row) => objectKey(row) === scope.value && Number.isFinite(row.values[code]));
    const series = [["实测", reference, "#394f43"], ["训练拟合", fitted, "#237e53"], ["留出预测", held, "#bd7437"]];
    const all = series.flatMap(([, rows]) => rows);
    if (!all.length) { chart.append(node("p", "当前对象没有可配对记录。", "empty")); return; }
    const dates = all.map((row) => Date.parse(row.business_date)); const xmin = Math.min(...dates), xmax = Math.max(xmin + 86400000, ...dates);
    const values = all.map((row) => row.values[code]), low = Math.min(...values), high = Math.max(...values), pad = (high - low) * .1 || 1;
    const x = (day) => 65 + (Date.parse(day) - xmin) / (xmax - xmin) * 690, y = (value) => 244 - (value - low + pad) / (high - low + 2 * pad) * 210;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); svg.setAttribute("viewBox", "0 0 800 285"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "同一地块和采样对象的实测、训练拟合与留出预测"); svg.classList.add("comparison");
    const shape = (tag, attrs, text = "") => { const el = document.createElementNS(svg.namespaceURI, tag); for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value); el.textContent = text; svg.append(el); return el; };
    shape("path", { d: "M65,24 V244 H755", fill: "none", stroke: "#adbdb3" });
    for (const value of [low, (low + high) / 2, high]) shape("text", { x: 57, y: y(value) + 4, "text-anchor": "end", "font-size": 12 }, numeric(value));
    shape("text", { x: 65, y: 270, "font-size": 12 }, new Date(xmin).toISOString().slice(0, 10)); shape("text", { x: 755, y: 270, "text-anchor": "end", "font-size": 12 }, new Date(xmax).toISOString().slice(0, 10));
    if (Date.parse(entry.training_cutoff) >= xmin && Date.parse(entry.training_cutoff) <= xmax) { shape("path", { d: "M" + x(entry.training_cutoff) + ",24 V244", stroke: "#adbdb3", "stroke-dasharray": "4 4" }); shape("text", { x: x(entry.training_cutoff) + 5, y: 20, "font-size": 12 }, "训练截止 " + entry.training_cutoff); }
    const legend = node("div", "", "comparison-legend");
    for (const [name, rows, color] of series) {
      const marker = node("span", name + " · " + rows.length + " 条", "legend-dot"); marker.style.setProperty("--dot", color); legend.append(marker);
      for (const row of rows) { const dot = shape("circle", { cx: x(row.business_date), cy: y(row.values[code]), r: name === "实测" ? 4 : 3, fill: name === "实测" ? "white" : color, stroke: color, "stroke-width": 1.5 }); const title = document.createElementNS(svg.namespaceURI, "title"); title.textContent = name + " · " + row.business_date + " · " + numeric(row.values[code]) + " " + unit(columns.get(code).unit); dot.append(title); }
    }
    chart.append(legend, svg);
    const details = node("details"), summary = node("summary", "查看配对数值"); details.append(summary);
    const table = node("table"), head = node("tr"); ["日期", "实测", "训练拟合", "留出预测"].forEach((name) => head.append(node("th", name))); table.append(head);
    const fits = new Map(fitted.map((row) => [row.business_date, row.values[code]])), holds = new Map(held.map((row) => [row.business_date, row.values[code]]));
    details.addEventListener("toggle", () => { if (!details.open || table.children.length > 1) return; for (const row of reference) { const line = node("tr"); [row.business_date, numeric(row.values[code]), fits.has(row.business_date) ? numeric(fits.get(row.business_date)) : "—", holds.has(row.business_date) ? numeric(holds.get(row.business_date)) : "—"].forEach((value) => line.append(node("td", value))); table.append(line); } });
    const scroll = node("div", "", "table-scroll"); scroll.append(table); details.append(scroll); chart.append(details);
  };
  target.addEventListener("change", draw); scope.addEventListener("change", draw); draw();
}

export async function mountCollectionWorkspace({ host, api, access = "read", view = "overview" }) {
  const state = { dashboard: null, required: null, events: [], month: null, trainingMonth: null, kind: new Set(["manual", "automatic"]), busy: false };
  host.replaceChildren(); const message = node("p", "", "status"); message.setAttribute("role", "status"); message.setAttribute("aria-live", "polite"); host.append(message);
  const issue = node("p", "", "status error"); issue.hidden = true; host.append(issue);
  const setup = node("section", "", "panel"), calendar = node("section", "", "panel"), taskPanel = node("section", "", "panel task-panel"), training = node("section", "", "panel"), imports = node("div"); taskPanel.hidden = imports.hidden = true; if (view === "overview") host.append(setup); if (view !== "training") host.append(calendar, imports, taskPanel); if (view !== "calendar") host.append(training);
  const report = (text, error = false) => { message.textContent = text; message.classList.toggle("error", error); };
  const guard = async (work) => { if (state.busy) return; state.busy = true; host.setAttribute("aria-busy", "true"); try { await work(); } catch (error) { report(error.message, true); } finally { state.busy = false; host.setAttribute("aria-busy", "false"); } };

  function renderSetup() {
    setup.replaceChildren(); const applied = state.dashboard.application;
    setup.append(node("h2", applied ? "已实施的采集计划" : "实施研究采集计划"));
    if (applied) { setup.append(node("p", applied.settings_json.occurrence_count + " 项日历安排 · 实际地块和采样单元已固定。", "caption")); return; }
    if (access !== "manage") { setup.append(node("p", "请由业务端绑定实际品种和采集负责人后下达计划。", "caption")); return; }
    setup.append(node("p", "核对每个地块、采样区域的品种、人员与实际样本，确认后生成日历任务。", "caption"));
    setup.append(bindingForm(state.required, state.dashboard.purpose, (body) => guard(async () => {
      await api("/collection-application", { method: "POST", body });
      report("采集计划已实施。日历任务已保存，可回查具体表单与执行状态。"); await refresh();
    })));

  }

  async function openTask(row) {
    taskPanel.hidden = false; taskPanel.replaceChildren(); taskPanel.append(node("h2", row.rule.display_name), node("p", row.business_date + " · " + (row.field_ref || row.object?.field_ref) + " / " + (row.point_ref || "整地块") + " · " + labelStatus(row.status) + (row.collector_ref ? " · 采集人员：" + row.collector_ref : ""), "caption"));
    if (state.dashboard.binding_issue) { taskPanel.append(node("p", state.dashboard.binding_issue.reason, "status error")); return; }
    if (row.status === "awaiting_stage" && access === "manage") {
      const form = node("form"), label = node("label", "实际生育阶段", "field"), select = node("select"); select.required = true;
      const crop = state.required.objects.find((entry) => entry.object.field_ref === row.field_ref).object.crop_code;
      select.append(node("option", "请选择实际观测阶段")); select.firstChild.value = "";
      for (const stage of state.required.growth_stage_templates[crop].items) { const option = node("option", stage.name); option.value = stage.code; select.append(option); } label.append(select); form.append(label);
      const evidence = field(form, "阶段观测证据引用"), submit = node("button", "确认实际阶段", "button primary"); submit.type = "submit"; form.append(submit);
      form.addEventListener("submit", (event) => { event.preventDefault(); guard(async () => { await api("/collection-calendar/" + row.event_id + "/observed-stage", { method: "POST", body: { code: select.value, evidence_ref: evidence.value.trim() } }); report("实际阶段已确认；适用任务已下达，不适用项保留阶段证据。"); await refresh(); taskPanel.hidden = true; }); }); taskPanel.append(form);
    } else if (row.kind === "automatic") {
      const result = await api("/collection-calendar/" + row.event_id + "/source-data");
      if (!result.forms.length) taskPanel.append(node("p", row.acquisition?.error || "等待平台自动采集成功后回填，当前没有已验收数值。", "status"));
      if (access === "manage" && ["failed", "cancelled"].includes(row.status)) taskPanel.append(button("重新获取资料", () => guard(async () => { await api("/collection-calendar/" + row.event_id + "/retry", { method: "POST", body: { previous_acquisition_id: row.acquisition.acquisition_id } }); report("已建立独立重试任务，原失败记录继续保留。"); await refresh(); taskPanel.hidden = true; })));
      for (const form of result.forms) { const table = node("table"), head = node("tr"); head.append(node("th", "日期")); form.observations.columns.forEach((column) => head.append(node("th", column.name + " · " + unit(column.unit)))); table.append(head); for (const record of form.observations.rows) { const line = node("tr"); line.append(node("td", record.business_date)); form.observations.columns.forEach((column) => line.append(node("td", numeric(record.values[column.code])))); table.append(line); } taskPanel.append(node("p", "来源快照 " + form.snapshot_id, "caption"), table); }
    } else if (row.task_id && row.status === "pending" && access === "manage") {
      const task = await api("/collection-tasks/" + row.task_id), rule = task.rule, form = node("form"), grid = node("div", "", "form-grid");
      const fields = rule.form_contract?.fields || Object.fromEntries(rule.indicators.map((item) => [item.field_code, { name: item.display_name || item.field_code, unit: item.variable.unit, schema: item.validation_schema }]));
      const calculated = new Set(Object.keys(rule.form_contract?.calculations || {})), values = new Map();
      for (const [code, definition] of Object.entries(fields)) {
        if (calculated.has(code)) { grid.append(node("p", definition.name + "：由原始测量计算", "caption")); continue; }
        const input = field(grid, definition.name + (definition.unit ? " · " + unit(definition.unit) : ""), { type: definition.unit ? "number" : definition.schema.format === "date" ? "date" : "text" });
        if (definition.unit) { input.step = definition.schema.type === "integer" ? "1" : "any"; if (definition.schema.minimum !== undefined) input.min = definition.schema.minimum; if (definition.schema.maximum !== undefined) input.max = definition.schema.maximum; }
        if (definition.schema.pattern) input.pattern = definition.schema.pattern; values.set(code, { input, definition });
      }
      form.append(grid); const evidence = field(form, "测量证据引用（多个用逗号分隔）", { required: rule.indicators.some((item) => item.requirement.method.evidence_required) });
      const observedAt = field(form, "实际采集时刻（北京时间）", { type: "datetime-local", value: task.business_date + "T" + (rule.local_time || "09:00") });
      const recordRef = field(form, "记录编号", { value: crypto.randomUUID() }), submit = node("button", "提交并验收完整记录", "button primary"); submit.type = "submit"; form.append(submit);
      form.addEventListener("submit", (event) => { event.preventDefault(); guard(async () => { const measurements = {}, context = {}; for (const [code, { input, definition }] of values) if (definition.unit) measurements[code] = { value: Number(input.value), unit: definition.unit }; else context[code] = input.value.trim();
        const receipt = await api("/collection-tasks/" + row.task_id + "/submission", { method: "POST", idempotent: true, body: { object: task.object, point_ref: task.point_ref, ...(task.sample_ref ? { sample_ref: task.sample_ref } : {}), variety_no: task.variety_no, observations: [{ record_ref: recordRef.value.trim(), observed_at: observedAt.value + (observedAt.value.length === 16 ? ":00+08:00" : "+08:00"), evidence_refs: splitValues(evidence.value), measurements, ...(Object.keys(context).length ? { context } : {}) }] } });
        report("记录已验收。回执：" + receipt.submission_id); await api("/collection-application/advance", { method: "POST" }); await refresh(); taskPanel.hidden = true; }); }); taskPanel.append(form);
    } else taskPanel.append(node("p", row.submission ? "验收回执：" + row.submission.submission_id : row.status === "not_applicable" ? "实际观测阶段不在本项采集阶段内，未生成采集数值。" : "当前状态下没有可提交的表单。", "status"));
    taskPanel.append(button("关闭详情", () => { taskPanel.hidden = true; })); taskPanel.scrollIntoView?.({ block: "start" });
  }

  function renderCalendar() {
    calendar.replaceChildren(); const heading = node("div", "", "panel-heading"); heading.append(node("h2", "采集日历"));
    const nav = node("div", "", "toolbar"), month = node("input"); month.type = "month"; month.value = state.month; month.setAttribute("aria-label", "采集月份");
    const move = async (offset) => { const [year, number] = state.month.split("-").map(Number); state.month = new Date(Date.UTC(year, number - 1 + offset, 1)).toISOString().slice(0, 7); await loadCalendar(); };
    nav.append(button("上个月", () => guard(() => move(-1))), month, button("下个月", () => guard(() => move(1)))); month.addEventListener("change", () => guard(async () => { if (month.value) { state.month = month.value; await loadCalendar(); } })); heading.append(nav); calendar.append(heading);
    const layout = node("div", "", "calendar-layout"), side = node("aside", "", "calendar-sidebar"); side.append(node("h3", "采集类型"));
    for (const [kind, title] of [["manual", "人工采集"], ["automatic", "平台自动采集"]]) { const label = node("label", title + " · " + state.events.filter((row) => row.kind === kind).length), check = node("input"); check.type = "checkbox"; check.checked = state.kind.has(kind); check.addEventListener("change", () => { if (check.checked) state.kind.add(kind); else state.kind.delete(kind); renderCalendar(); }); label.prepend(check); side.append(label); }
    side.append(node("p", "本月 " + state.events.length + " 项安排；完成状态以实际回执为准。", "caption"));
    if (access === "manage") side.append(button("刷新并检查训练", () => guard(async () => { await api("/collection-application/advance", { method: "POST" }); await refresh(); report("已回读任务与训练进度。"); })));
    if (access === "manage" && state.required.manual_rules?.length && !state.dashboard.binding_issue) side.append(button("补齐历史人工采集", () => {
      imports.replaceChildren(collectionImport({ rules: state.required.manual_rules, start: state.dashboard.observation_start, end: state.dashboard.observation_end, api,
        onAccepted: async () => { await api("/collection-application/advance", { method: "POST" }); await refresh(); report("补录已保存。" + (state.dashboard.training.message || "请查看训练详情。")); } }));
      imports.hidden = false; imports.scrollIntoView({ behavior: "smooth", block: "start" });
    }));
    const scroll = monthGrid(state.month, state.events.filter((row) => state.kind.has(row.kind)), {
      dateOf: (row) => row.calendar_date || row.business_date,
      card: (row) => { const card = button("", () => guard(() => openTask(row)), "calendar-event " + row.kind); card.append(node("span", row.rule.display_name, "event-title"), node("span", new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(row.scheduled_at)) + " · " + (row.business_context?.name || row.field_ref || row.object?.field_ref) + (row.point_ref ? " / " + row.point_ref : ""), "event-detail"), node("span", (row.kind === "automatic" ? "自动 · " : "人工 · ") + labelStatus(row.status) + (row.collector_ref ? " · " + row.collector_ref : ""), "event-detail")); return card; }
    }); layout.append(side, scroll); calendar.append(layout);
  }

  function renderTraining() {
    training.replaceChildren(); const heading = node("div", "", "panel-heading"); heading.append(node("h2", "模型训练与表现"));
    const dailyTime = state.dashboard.application?.settings_json?.daily_training_time;
    if (access === "manage" && state.dashboard.application && state.dashboard.purpose === "train" && !dailyTime) heading.append(button("检查数据并启动首轮训练", () => guard(async () => { await api("/initial-training", { method: "POST" }); await refresh(); report(state.dashboard.training.message || labelStatus(state.dashboard.training.status)); })));
    training.append(heading); const current = state.dashboard.training; training.append(node("p", current.message || labelStatus(current.status), "status"));
    if (dailyTime) {
      training.append(node("p", "每日 " + dailyTime + "（北京时间）检查截至前一日的资料；不足时等待，合格后训练。", "caption"));
      const cycles = state.dashboard.daily_training || [];
      if (cycles.length) {
        state.trainingMonth ||= cycles.map((row) => row.scheduled_date).sort().at(-1).slice(0, 7);
        const historyHeading = node("div", "", "panel-heading"), nav = node("div", "", "toolbar"), month = node("input");
        month.type = "month"; month.value = state.trainingMonth; month.setAttribute("aria-label", "训练记录月份");
        const move = (offset) => { const [year, number] = state.trainingMonth.split("-").map(Number); state.trainingMonth = new Date(Date.UTC(year, number - 1 + offset, 1)).toISOString().slice(0, 7); renderTraining(); };
        nav.append(button("上个月", () => move(-1)), month, button("下个月", () => move(1)));
        month.addEventListener("change", () => { if (month.value) { state.trainingMonth = month.value; renderTraining(); } });
        historyHeading.append(node("h3", "每日训练记录 · " + state.trainingMonth), nav); training.append(historyHeading);
        training.append(monthGrid(state.trainingMonth, cycles, { dateOf: (row) => row.scheduled_date, card: (row) => {
          const card = node("div", "", "calendar-event"); card.append(node("span", dailyTime + " · " + labelStatus(row.training_json.status), "event-title"), node("span", row.training_json.message || (row.run_id ? "已保存运行记录" : "检查资料完整性"), "event-detail")); return card;
        } }));
      }
    }
    const steps = node("ol", "", "steps"); for (const [key, title] of [["collecting_data", "采集与验收"], ["ready", "完整样本检查"], ["queued", "海豚排队"], ["running", "训练与留出评价"], ["succeeded", "模型成果"]]) steps.append(node("li", title, key === current.status || key === "collecting_data" && current.status.startsWith("waiting") ? "current" : "")); training.append(steps);
    if (current.blocked_count) training.append(node("p", "截止 " + current.through_date + "，还有 " + current.blocked_count + " 项必需采集未完成。未来日期的待办不计入此缺口。", "caption"));
    if (current.nodes?.length) { const grid = node("div", "", "summary-grid"); for (const entry of current.nodes) { const metric = node("div", "", "metric"); metric.append(node("span", entry.component.code), node("strong", entry.training_rows + " / " + entry.minimum_training_rows + " 条训练成员"), node("span", entry.holdout_rows + " / " + entry.minimum_holdout_rows + " 条留出成员")); grid.append(metric); } training.append(grid); }
    if (state.dashboard.run) training.append(node("p", "运行 " + state.dashboard.run.run_id + " · " + labelStatus(state.dashboard.run.status) + (state.dashboard.run.scheduler_id ? " · 海豚实例 " + state.dashboard.run.scheduler_id : "") + (state.dashboard.run.error ? " · " + state.dashboard.run.error : ""), "caption"));
    const diagnostics = state.dashboard.results?.training_diagnostics;
    if (diagnostics) for (const entry of Object.values(diagnostics)) {
      const table = node("table"), head = node("tr"); ["目标", "训练 RMSE", "留出 RMSE", "均值基线 RMSE", "留出覆盖"].forEach((title) => head.append(node("th", title))); table.append(head);
      for (const metric of entry.training_metrics) { const held = entry.holdout_metrics.find((row) => row.target === metric.target), baseline = entry.baseline.metrics.find((row) => row.target === metric.target); const line = node("tr"); [metric.target + " · " + unit(metric.unit), numeric(metric.rmse), numeric(held?.rmse), numeric(baseline?.rmse), held ? held.rows + " / " + held.expected_rows : "—"].forEach((text) => line.append(node("td", text))); table.append(line); }
      const scroll = node("div", "", "table-scroll"); scroll.append(table); training.append(scroll, node("p", entry.interpretation, "caption"));
    }
    const comparison = node("div"); renderComparison(comparison, state.dashboard.observations, diagnostics); training.append(comparison);
  }

  async function loadCalendar() {
    const calendarEnd = new Date(Date.parse(state.dashboard.observation_end) + 86400000).toISOString().slice(0, 10);
    state.events = []; if (state.dashboard.application) { const days = monthDays(state.month).filter((day) => day.inMonth).map((day) => day.day), start = [days[0], state.dashboard.observation_start].sort().at(-1), end = [days.at(-1), calendarEnd].sort()[0];
      if (start <= end) { let offset = 0; while (offset !== null) { const result = await api("/collection-calendar?" + new URLSearchParams({ start_date: start, end_date: end, limit: "200", offset: String(offset) })); state.events.push(...result.items); offset = result.next_offset; } }
    } renderCalendar();
  }
  async function refresh() {
    state.dashboard = await api(view === "calendar" ? "/collection-summary" : "/training");
    issue.hidden = !state.dashboard.binding_issue; issue.textContent = state.dashboard.binding_issue ? state.dashboard.binding_issue.message + " " + state.dashboard.binding_issue.reason : "";
    if (view !== "training") state.required = await api("/collection-application/requirements");
    document.getElementById("study-name").textContent = state.dashboard.name; document.getElementById("study-period").textContent = state.dashboard.observation_start + " 至 " + state.dashboard.observation_end;
    state.month ||= state.dashboard.observation_start.slice(0, 7); if (view === "overview") renderSetup(); if (view !== "training") await loadCalendar(); if (view !== "calendar") renderTraining();
  }
  await guard(async () => { await refresh(); if (view !== "training") { const schedule = await api("/collection-scheduler"); report(schedule.status === "online" ? "采集日历的海豚时钟已在线；每项任务保留实际执行回执。" : schedule.message); } });
  return { refresh: () => guard(refresh), state };
}
