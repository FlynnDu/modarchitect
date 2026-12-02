import { objectKey, pairedRows, chart, legend } from "./training-charts.js?v=training-detail1";
import { renderTrainingDetail } from "./training-detail.js?v=training-detail1";
import { openCollectionForm, groupedCalendarEvents } from "./collection-form-dialog.js?v=field-calendar1";
import { researchLineagePanel, researchEvidencePanel } from "./research-lineage.js?v=research-lineage1";
import { bindingForm } from "./collection-bindings.js?v=binding-review1";
import { trainingScopePanel } from "./training-scope.js?v=static-training1";
import { collectionImport } from "./collection-import.js?v=collection-entry2";
import { monthDays, monthGrid } from "./calendar-month.js?v=task-calendar2";
export { monthDays } from "./calendar-month.js?v=task-calendar2";
export { datedSamples } from "./collection-bindings.js?v=binding-review1";
const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; if (cls) el.className = cls; return el; };
const unit = (value) => ({ kg_ha: "kg/ha", m2_m2: "m²/m²", g: "g", cm: "cm" })[value] || value || "";
export const statusLabels = { planned: "待下达", awaiting_stage: "待确认阶段", not_applicable: "阶段不适用", pending: "待采集", completed: "已完成", queued: "等待海豚执行", dispatching: "正在投递", submitted: "已调度", running: "正在执行", succeeded: "已完成", failed: "执行失败", uncertain: "回执待对账", cancelled: "已取消", collecting_data: "正在积累数据", waiting_collection: "采集尚未完成", waiting_data: "数据尚未齐备", insufficient_data: "数据不足，尚未开始训练", waiting_execution: "运行环境待就绪", ready: "已达到训练门槛", preparing: "正在封存训练资料", no_new_data: "资料未更新，本日不重复训练", not_applied: "尚未实施采集计划" };
statusLabels.superseded = "已由静态采集替代";
const labelStatus = (value) => statusLabels[value] || value;
const sameObject = (a, b) => a.field_ref === b.field_ref && a.crop_code === b.crop_code && a.season_ref === b.season_ref;
const numeric = (value) => Number.isFinite(value) ? Number(value.toPrecision(5)).toString() : "暂不可计算";

function button(text, action, cls = "button") {
  const el = node("button", text, cls); el.type = "button"; el.addEventListener("click", action); return el;
}

// Keep the existing comparison entry while sharing the same identity pairing and plotting.
export function renderComparison(host, observed, diagnostics) {
  host.replaceChildren(); const entries = Object.values(diagnostics || {});
  if (!observed?.rows?.length || !entries.length) { host.append(node("p", "完成首轮训练后，在这里查看实测、训练拟合及留出表现。", "empty")); return; }
  const target = node("select"), scope = node("select"), plot = node("div"), controls = node("div", "", "toolbar");
  target.setAttribute("aria-label", "比较目标指标"); scope.setAttribute("aria-label", "比较地块与采样单元");
  const columns = new Map(entries.flatMap((entry) => entry.fitted_values.columns.map((column) => [column.code, column])));
  for (const column of columns.values()) { const option = node("option", column.name + " · " + unit(column.unit)); option.value = column.code; target.append(option); }
  for (const [key, row] of new Map(observed.rows.map((row) => [objectKey(row), row]))) { const option = node("option", row.object.field_ref + (row.sample ? " / " + row.sample.point_ref : " / 整地块")); option.value = key; scope.append(option); }
  controls.append(target, scope); host.append(controls, plot);
  const draw = () => { const entry = entries.find((entry) => entry.fitted_values.columns.some((c) => c.code === target.value)), rows = pairedRows(observed, entry, target.value, scope.value); plot.replaceChildren(legend(rows), chart(rows, "time", entry.training_cutoff, unit(columns.get(target.value).unit))); };
  target.addEventListener("change", draw); scope.addEventListener("change", draw); draw();
}

export async function mountCollectionWorkspace({ host, api, access = "read", view = "overview" }) {
  const state = { dashboard: null, required: null, events: [], month: null, trainingMonth: null, selectedRunId: null, kind: new Set(["manual", "automatic"]), busy: false };
  host.replaceChildren(); const message = node("p", "", "status"); message.setAttribute("role", "status"); message.setAttribute("aria-live", "polite"); host.append(message);
  const issue = node("p", "", "status error"); issue.hidden = true; host.append(issue);
  const lineage = node("section", "", "panel"); lineage.append(researchLineagePanel({ api })); host.append(lineage);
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
    if (row.kind === "manual") {
      if (state.dashboard.binding_issue) {
        const completed = (row.members || [row]).find(member => member.status === "completed");
        if (!completed) throw Error(state.dashboard.binding_issue.message);
        return openCollectionForm({ host, row: completed, api, access: "read", onAccepted() {} });
      }
      return openCollectionForm({ host, row, api, access, onAccepted: async () => { await api("/collection-application/advance", { method: "POST" }); await refresh(); report("本次采集已完整验收，已更新训练资料检查。"); } });
    }
    taskPanel.hidden = false; taskPanel.replaceChildren(); taskPanel.append(node("h2", row.rule.display_name), node("p", row.business_date + " · " + (row.field_ref || row.object?.field_ref) + " / " + (row.point_ref || "整地块") + " · " + labelStatus(row.status) + (row.collector_ref ? " · 采集人员：" + row.collector_ref : ""), "caption"));
    if (state.dashboard.binding_issue && row.status !== "completed") { taskPanel.append(node("p", state.dashboard.binding_issue.reason, "status error")); return; }
    if (row.kind === "automatic") {
      const result = await api("/collection-calendar/" + row.event_id + "/source-data");
      if (!result.forms.length) taskPanel.append(node("p", row.acquisition?.error || "等待平台自动采集成功后回填，当前没有已验收数值。", "status"));
      if (access === "manage" && ["failed", "cancelled"].includes(row.status)) taskPanel.append(button("重新获取资料", () => guard(async () => { await api("/collection-calendar/" + row.event_id + "/retry", { method: "POST", body: { previous_acquisition_id: row.acquisition.acquisition_id } }); report("已建立独立重试任务，原失败记录继续保留。"); await refresh(); taskPanel.hidden = true; })));
    const evidence = new Set();
    for (const form of result.forms) { const table = node("table"), head = node("tr"); head.append(node("th", form.static_record ? "参考采用起日" : "日期")); form.observations.columns.forEach((column) => head.append(node("th", column.name + " · " + unit(column.unit)))); table.append(head); for (const record of form.observations.rows) { const line = node("tr"); line.append(node("td", record.business_date)); form.observations.columns.forEach((column) => line.append(node("td", numeric(record.values[column.code])))); table.append(line); } if (form.static_record) taskPanel.append(node("p", "一次静态参考 · 获取于 " + form.acquired_at + "；采用范围：" + form.reference_windows.map((w) => w.start_date + " 至 " + w.end_date).join("、") + "。不表示逐日实测。", "notice")); taskPanel.append(node("p", "来源快照 " + form.snapshot_id, "caption"), table); if (form.snapshot_id && !evidence.has(form.snapshot_id)) { evidence.add(form.snapshot_id); taskPanel.append(researchEvidencePanel({ api, kind: "source", id: form.snapshot_id })); } }
    } else taskPanel.append(node("p", row.submission ? "验收回执：" + row.submission.submission_id : row.status === "not_applicable" ? "实际观测阶段不在本项采集阶段内，未生成采集数值。" : "当前状态下没有可提交的表单。", "status"));
    taskPanel.append(button("关闭详情", () => { taskPanel.hidden = true; })); taskPanel.scrollIntoView?.({ block: "start" });
  }

  function renderCalendar() {
    const displayed = groupedCalendarEvents(state.events);
    calendar.replaceChildren(); const heading = node("div", "", "panel-heading"); heading.append(node("h2", "采集日历"));
    const nav = node("div", "", "toolbar"), month = node("input"); month.type = "month"; month.value = state.month; month.setAttribute("aria-label", "采集月份");
    const move = async (offset) => { const [year, number] = state.month.split("-").map(Number); state.month = new Date(Date.UTC(year, number - 1 + offset, 1)).toISOString().slice(0, 7); await loadCalendar(); };
    nav.append(button("上个月", () => guard(() => move(-1))), month, button("下个月", () => guard(() => move(1)))); month.addEventListener("change", () => guard(async () => { if (month.value) { state.month = month.value; await loadCalendar(); } })); heading.append(nav); calendar.append(heading);
    const layout = node("div", "", "calendar-layout"), side = node("aside", "", "calendar-sidebar"); side.append(node("h3", "采集类型"));
    for (const [kind, title] of [["manual", "人工采集"], ["automatic", "平台自动采集"]]) { const label = node("label", title + " · " + displayed.filter((row) => row.kind === kind).length), check = node("input"); check.type = "checkbox"; check.checked = state.kind.has(kind); check.addEventListener("change", () => { if (check.checked) state.kind.add(kind); else state.kind.delete(kind); renderCalendar(); }); label.prepend(check); side.append(label); }
    side.append(node("p", "本月 " + displayed.length + " 项安排；完成状态以实际回执为准。", "caption"));
    if (access === "manage") side.append(button("刷新并检查训练", () => guard(async () => { await api("/collection-application/advance", { method: "POST" }); await refresh(); report("已回读任务与训练进度。"); })));
    if (access === "manage" && state.required.manual_rules?.length && !state.dashboard.binding_issue) side.append(button("补齐历史人工采集", () => {
      imports.replaceChildren(collectionImport({ api,
        onAccepted: async () => { await api("/collection-application/advance", { method: "POST" }); await refresh(); report("补录已保存。" + (state.dashboard.training.message || "请查看训练详情。")); } }));
      imports.hidden = false; imports.scrollIntoView({ behavior: "smooth", block: "start" });
    }));
    const scroll = monthGrid(state.month, displayed.filter((row) => state.kind.has(row.kind)), {
      dateOf: (row) => row.calendar_date || row.business_date,
      card: (row, day) => {
        const card = button("", () => guard(() => openTask({ ...row, selected_date: day })), "calendar-event " + row.kind);
        const progress = row.sampling_progress, collectors = new Set((row.members || [row]).map(member => member.collector_ref).filter(Boolean));
        const personnel = collectors.size > 1 ? "按采样单元分配" : [...collectors][0];
        card.append(node("span", row.rule.display_name, "event-title"),
          node("span", (row.collection_window ? "全天" : new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(row.scheduled_at))) + " · " + (row.business_context?.name || row.field_ref || row.object?.field_ref) + (!progress && row.point_ref ? " / " + row.point_ref : ""), "event-detail"),
          node("span", (row.kind === "automatic" ? "自动 · " : "人工 · ") + labelStatus(row.status) + (personnel ? " · " + personnel : ""), "event-detail"));
        if (progress) card.append(node("span", (progress.locations ? progress.locations + " 个采样单元 · " : "") + (progress.total === progress.not_applicable ? "本次无需采集" : "已完成 " + progress.completed + "/" + (progress.total - progress.not_applicable) + " 份采集"), "event-detail"));
        if (row.status === "completed") card.classList.add("completed"); return card;
      }
    }); layout.append(side, scroll); calendar.append(layout);
  }

  function renderTraining() {
    training.classList.add("training-workspace"); training.replaceChildren(); const heading = node("div", "", "panel-heading"); heading.append(node("h2", "模型训练与表现"));
    const runDetails = node("section"); runDetails.id = "run-lineage-" + crypto.randomUUID(); runDetails.tabIndex = -1;
    const showRun = (runId) => {
      state.selectedRunId = runId; runDetails.replaceChildren(researchLineagePanel({ api, runId }));
      runDetails.querySelector("button").click(); runDetails.focus({ preventScroll: true }); runDetails.scrollIntoView?.({ block: "start" });
    };
    const dailyTime = state.dashboard.application?.settings_json?.daily_training_time;
    if (access === "manage" && state.dashboard.application && state.dashboard.purpose === "train" && !dailyTime) heading.append(button("检查数据并启动首轮训练", () => guard(async () => { await api("/initial-training", { method: "POST" }); await refresh(); report(state.dashboard.training.message || labelStatus(state.dashboard.training.status)); })));
    training.append(heading); const current = state.dashboard.training; training.append(node("p", current.message || labelStatus(current.status), "status"));
    if (access === "manage" && state.dashboard.application) training.append(trainingScopePanel({ api, studyId: state.dashboard.study_id, onChanged: refresh, report }));
    if (state.dashboard.training_scope) training.append(node("p", "本次采用 " + state.dashboard.training_scope.study_ids.length + " 个实施 · 按日期留出验证", "caption"));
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
          const card = node("div", "", "calendar-event"); card.append(node("span", dailyTime + " · " + labelStatus(row.training_json.status), "event-title"), node("span", row.training_json.message || (row.run_id ? "已保存运行记录" : "检查资料完整性"), "event-detail"));
          if (row.run_id) { const action = button("查看运行资料", () => showRun(row.run_id)); action.setAttribute("aria-label", "查看 " + row.scheduled_date + " 的运行资料"); action.setAttribute("aria-controls", runDetails.id); Object.assign(action.style, { maxWidth: "100%", whiteSpace: "normal", padding: "4px 6px", fontSize: "12px" }); card.append(action); } return card;
        } }));
      }
    }
    const steps = node("ol", "", "steps"); for (const [key, title] of [["collecting_data", "采集与验收"], ["ready", "完整样本检查"], ["queued", "海豚排队"], ["running", "训练与留出评价"], ["succeeded", "模型成果"]]) steps.append(node("li", title, key === current.status || key === "collecting_data" && current.status.startsWith("waiting") ? "current" : "")); training.append(steps);
    if (current.blocked_count) training.append(node("p", "截止 " + current.through_date + "，还有 " + current.blocked_count + " 项必需采集未完成。未来日期的待办不计入此缺口。", "caption"));
    if (current.nodes?.length) { const grid = node("div", "", "summary-grid"); for (const entry of current.nodes) { const metric = node("div", "", "metric"); metric.append(node("span", entry.component.code), node("strong", entry.training_rows + " / " + entry.minimum_training_rows + " 条训练成员"), node("span", entry.holdout_rows + " / " + entry.minimum_holdout_rows + " 条留出成员")); grid.append(metric); } training.append(grid); }
    if (state.dashboard.run) training.append(node("p", "运行 " + state.dashboard.run.run_id + " · " + labelStatus(state.dashboard.run.status) + (state.dashboard.run.scheduler_id ? " · 海豚实例 " + state.dashboard.run.scheduler_id : "") + (state.dashboard.run.error ? " · " + state.dashboard.run.error : ""), "caption"));
    const runId = state.selectedRunId || state.dashboard.run?.run_id;
    if (runId) runDetails.append(researchLineagePanel({ api, runId })); training.append(runDetails);
    const detail = node("div"); renderTrainingDetail(detail, state.dashboard); training.append(detail);
    if (state.dashboard.application?.model_id) training.append(node("p", "已保存模型：" + state.dashboard.application.model_id + "；预测复用本次封存特征。", "notice"));
    else if (access === "manage" && state.dashboard.training_scope && state.dashboard.run?.status === "succeeded") training.append(button("保存可复用模型", () => guard(async () => { await api("/scope-training/" + state.dashboard.run.run_id + "/model", { method: "POST" }); report("模型已保存，预测将复用本次训练特征与固定背景规则。"); await refresh(); })));
  }

  async function loadCalendar() {
    const calendarEnd = state.dashboard.calendar_end || new Date(Date.parse(state.dashboard.observation_end) + 86400000).toISOString().slice(0, 10);
    state.events = []; if (state.dashboard.application) { const days = monthDays(state.month).filter((day) => day.inMonth).map((day) => day.day), start = [days[0], state.dashboard.calendar_start || state.dashboard.observation_start].sort().at(-1), end = [days.at(-1), calendarEnd].sort()[0];
      if (start <= end) { let offset = 0; while (offset !== null) { const result = await api("/collection-calendar?" + new URLSearchParams({ start_date: start, end_date: end, limit: "200", offset: String(offset) })); state.events.push(...result.items); offset = result.next_offset; } }
    } renderCalendar();
  }
  async function refresh() {
    state.dashboard = await api(view === "calendar" ? "/collection-summary" : "/training");
    issue.hidden = !state.dashboard.binding_issue; issue.textContent = state.dashboard.binding_issue ? state.dashboard.binding_issue.message + " " + state.dashboard.binding_issue.reason : "";
    if (view !== "training") state.required = await api("/collection-application/requirements");
    document.getElementById("study-name").textContent = state.dashboard.name; document.getElementById("study-period").textContent = state.dashboard.observation_start + " 至 " + state.dashboard.observation_end;
    state.month ||= (state.dashboard.calendar_start || state.dashboard.observation_start).slice(0, 7); if (view === "overview") renderSetup(); if (view !== "training") await loadCalendar(); if (view !== "calendar") renderTraining();
  }
  await guard(async () => { await refresh(); if (view !== "training") { const schedule = await api("/collection-scheduler"); report(schedule.status === "online" ? "采集日历的海豚时钟已在线；每项任务保留实际执行回执。" : schedule.message); } });
  return { refresh: () => guard(refresh), state };
}
