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
    const key = row.collection_group_id || row.event_id || row.spec_sha256 || "ungrouped-" + index, existing = result.get(key);
    if (!existing) result.set(key, { ...row, members: [row] });
    else {
      existing.members.push(row);
      if (row.indicators) existing.indicators = [...new Map([...existing.indicators, ...row.indicators].map((item) => [item.code, item])).values()];
    }
  }
  return [...result.values()].map((row) => ({ ...row, status: row.members.find((member) => !["completed", "not_applicable"].includes(member.status))?.status
    || (row.members.some((member) => member.status === "completed") ? "completed" : row.status) }));
}

export async function openCollectionForm({ host, row, api, access, onAccepted }) {
  const previous = document.activeElement, dialog = node("dialog", "", "collection-form-dialog");
  const heading = node("div", "", "collection-form-heading"), title = node("h2", row.rule.display_name), close = node("button", "关闭", "button");
  title.id = "collection-form-" + crypto.randomUUID(); dialog.setAttribute("aria-labelledby", title.id);
  close.type = "button"; close.addEventListener("click", () => dialog.close()); heading.append(title, close);
  const body = node("div", "", "collection-form-body"), error = node("p", "", "status error"); error.hidden = true; error.setAttribute("role", "alert"); error.tabIndex = -1;
  dialog.append(heading, body, error); host.append(dialog);
  dialog.addEventListener("close", () => { dialog.remove(); if (previous?.isConnected) previous.focus({ preventScroll: true }); });
  dialog.showModal(); body.append(node("p", "正在读取本次采集表单…", "caption"));
  try {
    const detail = await api("/collection-calendar/" + row.event_id + "/form");
    if (!dialog.isConnected) return;
    body.replaceChildren(node("p", row.business_date + " · " + (row.business_context?.name || row.field_ref) + (row.point_ref ? " / " + row.point_ref : "整地块") + " · 采集人员：" + (row.collector_ref || "按计划分配"), "caption"));
    const stage = detail.planned_growth_stage;
    if (stage) {
      const panel = node("section", "", "collection-stage");
      panel.append(node("strong", "生长阶段 · " + stage.stages.map((s) => s.name).join("、")));
      panel.append(node("p", stage.stages.map((s) => s.start_date + " 至 " + s.end_date + "（" + s.duration_days + " 天）").join("；")));
      panel.append(node("p", "按播种日期 " + stage.sowing_date + " 与品种阶段时长推算，无需再次选择。", "caption")); body.append(panel);
    }
    const completed = detail.members.filter((member) => member.status === "completed");
    if (completed.length) body.append(node("p", "已验收：" + completed.flatMap((member) => member.rule.indicators.map((i) => i.name)).join("、"), "notice"));
    if (!detail.can_submit || access !== "manage") {
      body.append(node("p", !detail.event_ids.length ? completed.length ? "本次适用指标已验收。" : "该日期已有实际阶段记录，采集不适用，无需补录。" : access !== "manage" ? "当前为只读访问。" : "本次采集尚未下达，请刷新任务状态；缺少品种时长依据的旧任务须先补齐计划依据。", "status")); return;
    }
    const contract = detail.form, form = node("form"), targets = node("div", "", "collection-targets"), values = new Map(), derived = new Map();
    const selected = new Set(contract.indicators.map((item) => item.field_code));
    const derivedCodes = new Set(Object.keys(contract.calculations));
    for (const item of contract.indicators) {
      const card = node("div", "", "collection-target"); card.append(node("strong", item.name), node("span", unit(item.unit), "caption"));
      if (item.requirement.method.instructions) card.append(node("p", item.requirement.method.instructions, "caption"));
      if (derivedCodes.has(item.field_code)) { const result = node("output", "待填写原始测量"); card.append(result); derived.set(item.field_code, result); }
      targets.append(card);
    }
    form.append(targets);
    const inputs = node("div", "", "form-grid"), support = node("div", "", "form-grid");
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
      label.append(input, hint); parent.append(label); values.set(code, { input, definition });
    };
    for (const [code, definition] of Object.entries(contract.fields)) if (!derivedCodes.has(code)) control(selected.has(code) ? inputs : support, code, definition);
    form.append(inputs);
    if (support.children.length) form.append(node("h3", "指标换算所需的原始测量"), node("p", "按同一实际样本填写；系统依据冻结公式自动换算目标指标。", "caption"), support);
    const rules = node("ul", "", "collection-quality");
    for (const rule of contract.validation_rules) if (rule.rule === "lte") rules.append(node("li", contract.fields[rule.left].name + "不能大于" + contract.fields[rule.right].name));
    if (rules.children.length) form.append(rules);
    const evidenceLabel = node("label", "测量证据引用（多个用逗号分隔）", "field"), evidence = node("input"); evidence.name = "evidence_refs"; evidence.required = contract.indicators.some((i) => i.requirement.method.evidence_required); evidenceLabel.append(evidence);
    const timeLabel = node("label", "实际采集时刻（北京时间）", "field"), observedAt = node("input"); observedAt.type = "datetime-local"; observedAt.name = "observed_at"; observedAt.required = true; observedAt.value = row.business_date + "T" + (row.rule.local_time || "09:00"); timeLabel.append(observedAt);
    const submit = node("button", "提交并验收本次采集", "button primary"); submit.type = "submit";
    form.append(evidenceLabel, timeLabel, node("p", "全部必填字段通过服务端校验后，才保存本次采集并更新任务状态。", "caption"), submit); body.append(form);
    const validate = () => {
      const current = Object.fromEntries([...values].filter(([, { input, definition }]) => definition.unit && input.value !== "").map(([code, { input }]) => [code, Number(input.value)]));
      for (const { input, definition } of values.values()) {
        const schema = definition.schema, number = Number(input.value); let message = "";
        if (definition.unit && input.value !== "" && (!Number.isFinite(number) || schema.exclusiveMinimum !== undefined && number <= schema.exclusiveMinimum || schema.exclusiveMaximum !== undefined && number >= schema.exclusiveMaximum)) message = definition.name + "：" + fieldLimits(schema);
        input.setCustomValidity(message);
      }
      for (const rule of contract.validation_rules) if (rule.rule === "lte" && current[rule.left] > current[rule.right]) values.get(rule.left)?.input.setCustomValidity(contract.fields[rule.left].name + "不能大于" + contract.fields[rule.right].name);
      for (const [code, recipe] of Object.entries(contract.calculations)) {
        const ready = [...recipe.numerators, ...recipe.denominators].every((key) => Number.isFinite(current[key])) && recipe.denominators.every((key) => current[key] > 0);
        const result = ready ? recipe.factor * recipe.numerators.reduce((v, key) => v * current[key], 1) / recipe.denominators.reduce((v, key) => v * current[key], 1) : null;
        if (derived.has(code)) derived.get(code).textContent = Number.isFinite(result) ? Number(result.toPrecision(7)) + " " + unit(contract.fields[code].unit) + "（预计换算）" : "待填写原始测量";
      }
    };
    form.addEventListener("input", validate);
    const recordRef = crypto.randomUUID(); let saving = false;
    form.addEventListener("submit", async (event) => {
      event.preventDefault(); validate(); if (saving || !form.reportValidity()) return;
      saving = true; submit.disabled = true; error.hidden = true;
      try {
        const measurements = {}, context = {};
        for (const [code, { input, definition }] of values) if (definition.unit) measurements[code] = { value: Number(input.value), unit: definition.unit }; else context[code] = input.value.trim();
        const receipt = await api("/collection-calendar/" + row.event_id + "/submission", { method: "POST", idempotent: true, body: { event_ids: detail.event_ids, observations: [{ record_ref: recordRef, observed_at: observedAt.value + (observedAt.value.length === 16 ? ":00+08:00" : "+08:00"), evidence_refs: evidence.value.split(/[,，\n]/).map((v) => v.trim()).filter(Boolean), measurements, context }] } });
        form.replaceChildren(node("p", "本次采集已完整验收。", "notice"), node("p", receipt.receipts.map((r) => r.submission_id).join("、"), "caption"));
        await onAccepted(receipt);
      } catch (exc) { error.textContent = exc.message; error.hidden = false; error.focus(); }
      finally { saving = false; submit.disabled = false; }
    });
    form.querySelector("input,select")?.focus();
  } catch (exc) { body.replaceChildren(); error.textContent = exc.message; error.hidden = false; error.focus(); }
}
