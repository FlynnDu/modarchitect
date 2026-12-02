import { researchEvidencePanel } from "./research-lineage.js?v=research-lineage1";

const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; el.className = cls; return el; };
const unit = (value) => ({ fraction: "比例", kg_ha: "kg/ha", m2: "m²" })[value] || value || "";

export function fieldLimits(schema) {
  const limits = [];
  if (schema.type === "integer") limits.push("整数");
  if (schema.minimum !== undefined) limits.push("≥ " + schema.minimum);
  if (schema.exclusiveMinimum !== undefined) limits.push("> " + schema.exclusiveMinimum);
  if (schema.maximum !== undefined) limits.push("≤ " + schema.maximum);
  if (schema.exclusiveMaximum !== undefined) limits.push("< " + schema.exclusiveMaximum);
  if (schema.enum) limits.push("可选值：" + schema.enum.join("、"));
  if (schema.format === "date") limits.push("日期 YYYY-MM-DD");
  if (schema.maxLength) limits.push("最多 " + schema.maxLength + " 字符");
  return "必填" + (limits.length ? " · " + limits.join("，") : " · 按测量规程填写");
}

export function groupedCalendarEvents(events) {
  const result = new Map();
  for (const [index, row] of events.entries()) {
    // 配置摘要可被不同日期复用；只有服务端采集组或事件身份可以归并。
    const key = (row.kind === "manual" && row.calendar_group_id) || row.collection_group_id || row.event_id || "ungrouped-" + index, existing = result.get(key);
    if (!existing) result.set(key, { ...row, members: [row] });
    else {
      existing.members.push(row);
      if (row.indicators) existing.indicators = [...new Map([...(existing.indicators || []), ...row.indicators].map((item) => [item.code, item])).values()];
    }
  }
  return [...result.values()].map((row) => {
    const pending = row.members.find((member) => !["completed", "not_applicable"].includes(member.status));
    const representative = pending || row.members.find(member => member.status === "completed") || row;
    if (row.kind !== "manual" || !row.calendar_group_id) return { ...row, status: pending?.status || representative.status };
    const forms = new Map();
    for (const member of row.members) {
      const key = member.collection_group_id || member.event_id;
      if (!forms.has(key)) forms.set(key, []);
      forms.get(key).push(member);
    }
    const completed = [...forms.values()].filter(members => members.every(member => ["completed", "not_applicable"].includes(member.status)) && members.some(member => member.status === "completed")).length;
    const notApplicable = [...forms.values()].filter(members => members.every(member => member.status === "not_applicable")).length;
    return { ...row, ...representative, members: row.members, indicators: row.indicators,
      sampling_progress: { total: forms.size, completed, not_applicable: notApplicable,
        locations: new Set(row.members.map(member => member.point_ref).filter(Boolean)).size } };
  });
}

const statusLabel = (value) => ({ completed: "已完成", not_applicable: "不适用", pending: "待采集", planned: "待下达", failed: "失败", cancelled: "已取消" })[value] || value;
const optionLabel = (row) => [(row.point_name ? row.point_name + "（" + row.point_ref + "）" : row.point_ref) || "整地块",
  row.sample_ref && "样本 " + row.sample_ref, row.variety_no && "品种 " + row.variety_no,
  "人员 " + (row.collector_ref || "按计划分配"), statusLabel(row.status)].filter(Boolean).join(" · ");
function beijingToday() {
  const parts = new Intl.DateTimeFormat("en", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  return ["year", "month", "day"].map((key) => parts.find((part) => part.type === key).value).join("-");
}

export async function openCollectionForm({ host, row, api, access, onAccepted }) {
  const previous = document.activeElement, dialog = node("dialog", "", "collection-form-dialog");
  const heading = node("div", "", "collection-form-heading"), title = node("h2", row.rule.display_name), close = node("button", "关闭", "button");
  title.id = "collection-form-" + crypto.randomUUID(); dialog.setAttribute("aria-labelledby", title.id);
  close.type = "button"; heading.append(title, close);
  const content = node("div", "", "collection-form-body"), selectorHost = node("div"), body = node("div"), confirmation = node("section", "", "status"), error = node("p", "", "status error");
  confirmation.hidden = error.hidden = true; confirmation.setAttribute("role", "group"); confirmation.setAttribute("aria-label", "未保存的采集数据");
  error.setAttribute("role", "alert"); error.tabIndex = -1;
  content.append(selectorHost, confirmation, body, error); dialog.append(heading, content); host.append(dialog);
  let active = row, options = [row], generation = 0, dirty = false, saving = false, selector, pendingAction;
  const showError = (message) => { error.textContent = message; error.hidden = false; error.focus(); };
  const requestAction = (action) => {
    if (saving) return;
    if (!dirty) { action(); return; }
    pendingAction = action; confirmation.replaceChildren(node("p", "当前采样单元的数据尚未保存。放弃后不会带入其他采样单元。")); confirmation.hidden = false;
    const keep = node("button", "继续填写", "button"), discard = node("button", "放弃未保存内容", "button"); keep.type = discard.type = "button";
    keep.addEventListener("click", () => { if (saving) return; pendingAction = null; confirmation.hidden = true; body.querySelector("input,select")?.focus(); });
    discard.addEventListener("click", () => { if (saving || !pendingAction) return; const next = pendingAction; pendingAction = null; confirmation.hidden = true; dirty = false; next(); });
    confirmation.append(keep, discard); keep.focus();
  };
  close.addEventListener("click", () => requestAction(() => dialog.close()));
  dialog.addEventListener("cancel", (event) => { event.preventDefault(); requestAction(() => dialog.close()); });
  dialog.addEventListener("close", () => { generation++; dialog.remove(); if (previous?.isConnected) previous.focus({ preventScroll: true }); });
  function renderSelector() {
    selectorHost.replaceChildren(); selector = null;
    if (options.length < 2) return;
    const label = node("label", "选择采样单元", "field"); selector = node("select"); selector.name = "sampling_event"; selector.disabled = saving;
    for (const option of options) { const choice = node("option", optionLabel(option)); choice.value = option.event_id; selector.append(choice); }
    selector.value = active.event_id;
    selector.addEventListener("change", () => {
      const next = options.find((option) => option.event_id === selector.value); selector.value = active.event_id;
      if (next && next.event_id !== active.event_id) requestAction(() => load(next));
    });
    label.append(selector); selectorHost.append(label, node("p", "各采样单元分别录入和验收，不会复制其他点的数据。", "caption"));
  }
  async function load(selected) {
    const token = ++generation; active = selected; dirty = false; error.hidden = confirmation.hidden = true;
    renderSelector(); body.replaceChildren(node("p", "正在读取本次采集表单…", "caption")); body.setAttribute("aria-busy", "true");
    try {
    const detail = await api("/collection-calendar/" + selected.event_id + "/form");
    if (!dialog.isConnected || token !== generation) return;
    const candidates = Array.isArray(detail.sampling_options) ? detail.sampling_options.filter((option) => option?.event_id) : [];
    options = candidates.length ? [...new Map(candidates.map((option) => [option.collection_group_id || option.event_id, option])).values()] : [selected];
    active = options.find((option) => option.event_id === selected.event_id || option.collection_group_id && option.collection_group_id === detail.collection_group_id) || selected;
    if (!options.some((option) => option.event_id === active.event_id)) options.unshift(active);
    renderSelector(); title.textContent = active.rule?.display_name || row.rule.display_name;
    body.replaceChildren(node("p", active.business_date + " · " + (active.business_context?.name || active.field_ref || active.object?.field_ref || "") + " · " + optionLabel(active), "caption"));
    const window = active.collection_window;
    if (window) body.append(node("p", "计划开始：" + window.start_date + "；采集窗口：" + window.start_date + " 至 " + window.end_date + "（全天，完成一次）。数据按实际采样日期保存；补录时请填写当时的真实日期。", "notice"));
    const stage = detail.planned_growth_stage;
    if (stage) {
      const panel = node("section", "", "collection-stage");
      panel.append(node("strong", "生长阶段 · " + stage.stages.map((s) => s.name).join("、")));
      panel.append(node("p", stage.stages.map((s) => s.start_date + " 至 " + s.end_date + "（" + s.duration_days + " 天）").join("；")));
      panel.append(node("p", "按播种日期 " + stage.sowing_date + " 与品种阶段时长推算，无需再次选择。", "caption")); body.append(panel);
    }
    const completed = detail.members.filter((member) => member.status === "completed");
    if (completed.length) body.append(node("p", "已验收：" + completed.flatMap((member) => member.rule.indicators.map((i) => i.name)).join("、"), "notice"));
    for (const id of new Set(completed.map((member) => member.submission?.submission_id).filter(Boolean))) body.append(researchEvidencePanel({ api, kind: "submission", id }));
    if (!detail.can_submit || access !== "manage") {
      body.append(node("p", !detail.event_ids.length ? completed.length ? "本次适用指标已验收。" : "该日期已有实际阶段记录，采集不适用，无需补录。" : access !== "manage" ? "当前为只读访问。" : "本次采集尚未下达，请刷新任务状态；缺少品种时长依据的旧任务须先补齐计划依据。", "status")); return;
    }
    const contract = detail.form, form = node("form"), values = new Map();
    form.append(node("p", "填写已测定或核算的最终指标值，单位以字段标注为准。", "caption"));
    const inputs = node("div", "", "collection-targets");
    const control = (parent, code, definition) => {
      const label = node("label", definition.name + (definition.unit ? " · " + unit(definition.unit) : ""), "field"), schema = definition.schema;
      const input = node(schema.enum ? "select" : "input"); input.name = code; input.required = true;
      if (schema.enum) for (const value of ["", ...schema.enum]) { const option = node("option", value === "" ? "请选择" : String(value)); option.value = value; input.append(option); }
      else {
        input.type = definition.unit ? "number" : schema.format === "date" ? "date" : "text";
        if (definition.unit) { input.step = schema.type === "integer" ? "1" : "any"; if (schema.minimum !== undefined) input.min = schema.minimum; if (schema.maximum !== undefined) input.max = schema.maximum; }
        if (schema.pattern) input.pattern = schema.pattern; if (schema.maxLength) input.maxLength = schema.maxLength;
      }
      const hint = node("small", fieldLimits(schema), "caption"); hint.id = title.id + "-" + code; input.setAttribute("aria-describedby", hint.id);
      label.append(input, hint);
      const card = node("section", "", "collection-target"); card.append(label);
      if (definition.guidance) {
        const help = node("details", "", "collection-method-help");
        help.append(node("summary", "测量方法与换算参考"), node("p", definition.guidance, "caption")); card.append(help);
      }
      parent.append(card); values.set(code, { input, definition });
    };
    for (const [code, definition] of Object.entries(contract.fields)) control(inputs, code, definition);
    form.append(inputs);
    const rules = node("ul", "", "collection-quality");
    for (const rule of contract.validation_rules) if (rule.rule === "lte") rules.append(node("li", contract.fields[rule.left].name + "不能大于" + contract.fields[rule.right].name));
    if (rules.children.length) form.append(rules);
    const timeLabel = node("label", "实际采集日期（北京时间，请核对）", "field"), observedOn = node("input"); observedOn.type = "date"; observedOn.name = "observed_on"; observedOn.required = true;
    const today = beijingToday(), start = window?.start_date || active.business_date, end = window?.end_date || active.business_date;
    observedOn.min = start; observedOn.max = [today, end].sort()[0]; observedOn.value = start <= today && today <= end ? today : "";
    timeLabel.append(observedOn, node("small", observedOn.value ? "请确认今天确为实际采样日期。" : "请明确选择真实采样日期，不会自动使用计划日或录入日。", "caption"));
    const submit = node("button", "提交并验收本次采集", "button primary"); submit.type = "submit";
    form.append(timeLabel, node("p", "系统校验指标完整性、单位、范围、日期及任务归属。测定和核算由采集人员负责。", "caption"), submit); body.append(form);
    const validate = () => {
      const current = Object.fromEntries([...values].filter(([, { input, definition }]) => definition.unit && input.value !== "").map(([code, { input }]) => [code, Number(input.value)]));
      for (const { input, definition } of values.values()) {
        const schema = definition.schema, number = Number(input.value); let message = "";
        if (definition.unit && input.value !== "" && (!Number.isFinite(number) || schema.exclusiveMinimum !== undefined && number <= schema.exclusiveMinimum || schema.exclusiveMaximum !== undefined && number >= schema.exclusiveMaximum)) message = definition.name + "：" + fieldLimits(schema);
        input.setCustomValidity(message);
      }
      for (const rule of contract.validation_rules) if (rule.rule === "lte" && current[rule.left] > current[rule.right]) values.get(rule.left)?.input.setCustomValidity(contract.fields[rule.left].name + "不能大于" + contract.fields[rule.right].name);
    };
    form.addEventListener("input", () => { dirty = true; validate(); });
    form.addEventListener("change", () => { dirty = true; });
    const recordRef = crypto.randomUUID(), eventId = active.event_id;
    form.addEventListener("submit", async (event) => {
      event.preventDefault(); validate(); if (saving || !form.reportValidity()) return;
      saving = true; submit.disabled = close.disabled = true; if (selector) selector.disabled = true; error.hidden = true;
      pendingAction = null; confirmation.hidden = true;
      for (const input of form.querySelectorAll("input,select")) input.disabled = true;
      try {
        const measurements = {}, context = {};
        for (const [code, { input, definition }] of values) if (definition.unit) measurements[code] = { value: Number(input.value), unit: definition.unit }; else context[code] = input.value.trim();
        const receipt = await api("/collection-calendar/" + eventId + "/submission", { method: "POST", idempotent: true, body: { event_ids: detail.event_ids, entry_format: detail.entry_format, observations: [{ record_ref: recordRef, observed_on: observedOn.value, measurements, context }] } });
        dirty = false; active = { ...active, status: "completed" }; options = options.map((option) => option.event_id === eventId ? active : option); renderSelector();
        form.replaceChildren(node("p", "本次采集已完整验收。", "notice"), node("p", receipt.receipts.map((r) => r.submission_id).join("、"), "caption"));
        for (const id of new Set(receipt.receipts.map((entry) => entry.submission_id))) form.append(researchEvidencePanel({ api, kind: "submission", id }));
        try { await onAccepted(receipt); } catch { form.append(node("p", "数据已保存，进度刷新失败，请刷新日历查看。", "status")); }
      } catch (exc) { showError(exc.message); }
      finally { saving = false; submit.disabled = close.disabled = false; if (selector) selector.disabled = false; for (const input of form.querySelectorAll("input,select")) input.disabled = false; }
    });
    form.querySelector("input,select")?.focus();
    } catch (exc) { if (token === generation && dialog.isConnected) { body.replaceChildren(); showError(exc.message); } }
    finally { if (token === generation) body.removeAttribute("aria-busy"); }
  }
  dialog.showModal(); await load(row);
}
