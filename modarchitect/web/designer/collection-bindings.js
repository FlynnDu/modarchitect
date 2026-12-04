import { node, showError } from "./portal.js?v=applications1";
const splitValues = (text) => text.split(/[,，\n]/).map((value) => value.trim()).filter(Boolean);
const sameObject = (a, b) => a.field_ref === b.field_ref && a.crop_code === b.crop_code && a.season_ref === b.season_ref;
function field(parent, title, { type = "text", value = "" } = {}) {
  const label = node("label", title, "field"), input = node("input");
  input.type = type; input.required = true; input.value = value; label.append(input); parent.append(label); return input;
}
const indicatorNames = (rule) => (rule.indicators || []).map((row) => row.variable?.name || row.name).filter(Boolean).join("、") || ({ point: "位置观测", plant: "单株测量", quadrat: "样方测量", field_season: "整地块观测" }[rule.unit_kind]);

export function datedSamples(text) {
  const result = {};
  for (const line of text.trim().split(/\n/).filter((value) => value.trim())) {
    const match = line.match(/^\s*(\d{4}-\d{2}-\d{2})\s*=\s*(.+)$/);
    if (!match || result[match[1]]) throw new Error("逐日样本请每行填写一个日期：YYYY-MM-DD=样本1,样本2；日期不可重复。");
    result[match[1]] = splitValues(match[2]);
  }
  if (!Object.keys(result).length) throw new Error("请填写每个采集日的实际样本编号。");
  return result;
}

function samplingEditor(parent, rule, location) {
  if (!["plant", "quadrat"].includes(rule.unit_kind)) return () => ({});
  const multiDateDestructive = Boolean(rule.requires_unique_sample_per_date) && (rule.planned_dates?.length || 0) > 1;
  const useLocation = !multiDateDestructive && rule.unit_kind === "quadrat" && ["Polygon", "MultiPolygon"].includes(location?.geometry?.type);
  const details = node("details", "", "sampling-options"); details.open = !useLocation;
  details.append(node("summary", "调整取样方式 · " + indicatorNames(rule)));
  const state = node("p", "", "caption"), label = node("label", "样本记录方式", "field"), mode = node("select");
  mode.name = "sample_mode";
  const modes = multiDateDestructive
    ? [["dated", "按采集日期分别指定独立样本（破坏性取样必选）"]]
    : [...(useLocation ? [["location", "已绑定区域就是本次样方"]] : []), ["samples", rule.unit_kind === "plant" ? "指定实际样株" : "区域内另设独立样方"], ["dated", "按采集日期分别指定样本"]];
  for (const [value, title] of modes) { const option = node("option", title); option.value = value; mode.append(option); }
  label.append(mode); details.append(label);
  const samples = field(details, rule.unit_kind === "plant" ? "真实样株编号（逗号分隔）" : "独立样方编号（逗号分隔）"); samples.name = "sample_refs";
  const datedLabel = node("label", "逐日实际样本（每行：YYYY-MM-DD=样本1,样本2）", "field"), dated = node("textarea"); dated.rows = 5; dated.name = "samples_by_date";
  if (multiDateDestructive && rule.planned_dates?.length) {
    dated.placeholder = rule.planned_dates.slice(0, 3).map((day, idx) => day + "=" + (location?.point_ref || "Q") + "-D" + (idx + 1)).join("\n");
  }
  datedLabel.append(dated); details.append(datedLabel);
  const pointOnlyNote = rule.unit_kind === "quadrat" && location?.geometry?.type === "Point" ? "（当前绑定的 Point 仅作样方定位坐标，不代表样方面积。）" : "";
  const destructiveHint = rule.requires_unique_sample_per_date && !multiDateDestructive ? "若填写多个事件日期，破坏性取样须改选“按采集日期分别指定样本”且各日样本编号不可重复。" : "";
  const update = () => {
    samples.disabled = mode.value !== "samples"; samples.required = !samples.disabled; samples.parentElement.hidden = samples.disabled;
    dated.disabled = mode.value !== "dated"; dated.required = !dated.disabled; datedLabel.hidden = dated.disabled;
    state.textContent = multiDateDestructive
      ? "破坏性取样含 " + rule.planned_dates.length + " 个采集日，禁止跨日复用同一样本编号；请为每个计划日期分别指定不重名的实际样本。" + pointOnlyNote
      : mode.value === "location"
        ? "样方编号沿用 " + location.point_ref + "。如在区域内另取子样，请调整取样方式；当前默认按最终指标值协议录入折算结果，原始称重与有效采收面积请由采集端留存台账。" + destructiveHint
        : "按真实子样记录，位置编号不代替样株或独立样方。逐日样本须覆盖全部计划采集日。" + pointOnlyNote + destructiveHint;
  };
  mode.addEventListener("change", update); update(); parent.append(state, details);
  return () => mode.value === "location" ? { sample_refs: [location.point_ref] } : mode.value === "dated" ? { samples_by_date: datedSamples(dated.value) } : { sample_refs: splitValues(samples.value) };
}

function bindingGroups(required) {
  const groups = new Map();
  for (const rule of required.manual_rules) for (const entry of required.objects) {
    const assignment = required.collection_locations?.find((row) => row.item_code === rule.item_code && row.item_version === rule.item_version);
    const locations = rule.unit_kind === "field_season" ? [null] : required.sampling_points.filter((point) => sameObject(point.object, entry.object) && (!assignment || assignment.point_refs.includes(point.point_ref)));
    for (const location of locations) {
      // Legacy authorization may assign different people to different rules.
      const legacyCollector = !required.business_binding && !assignment?.collectors ? rule.collector_ref : null;
      const key = JSON.stringify([rule.item_code || rule.rule_code, rule.item_version, entry.object.field_ref, entry.object.crop_code, entry.object.season_ref, location?.point_ref ?? null, legacyCollector]);
      if (!groups.has(key)) groups.set(key, { entry, location, assignment, rules: [] });
      groups.get(key).rules.push(rule);
    }
  }
  return [...groups.values()];
}

export function bindingEditor(required, purpose, onSubmit, { submitLabel = "确认绑定并下达计划", onError } = {}) {
  const form = node("form"), bindings = [], error = node("div"); error.hidden = true;
  form.className = "collection-binding-form";
  if (required.variety_stage_schedule) {
    const schedule = required.variety_stage_schedule, details = node("details", "", "notice");
    details.append(node("summary", "品种预计阶段 · " + schedule.variety_no), node("p", "由 MLGrowth 登记的参考天数与播种日期推算，用于计划排程。实际生育阶段仍需现场确认。", "caption"));
    for (const row of schedule.stages) details.append(node("p", row.name + "：" + (row.duration_days ? row.start_date + " 至 " + row.end_date + "（" + row.duration_days + " 天）" : "参考间隔 0 天"), "caption"));
    form.append(details);
  }
  for (const { entry, location, assignment, rules } of bindingGroups(required)) {
    const point = location?.point_ref ?? null, block = node("fieldset", "", "collection-binding-card"), identity = node("dl", "", "binding-identity"), grid = node("div", "", "form-grid");
    block.append(node("legend", rules[0].display_name), node("p", [...new Set(rules.map(indicatorNames))].join("、"), "caption"));
    const show = (title, value) => { const row = node("div"); row.append(node("dt", title), node("dd", value)); identity.append(row); };
    show("采样位置", point ? (location.name || point) + " · " + point : "整地块");
    show("地块", required.business_context?.name || entry.object.field_ref);
    const assigned = required.field_assignments?.find((row) => row.field_ref === entry.object.field_ref);
    const variety = required.business_binding?.crop_variety_no || assigned?.variety_no || required.crop_variety_no;
    let varietyInput, collectorInput;
    if (variety) show("作物品种", variety); else varietyInput = field(grid, "作物品种编号");
    const boundCollector = assignment?.collectors?.find((row) => row.point_ref === point)?.collector_ref;
    const planCollectors = [...new Set(rules.map((rule) => rule.collector_ref).filter(Boolean))];
    const planCollector = planCollectors.length === 1 ? planCollectors[0] : null;
    if (boundCollector) show("采集人员", boundCollector);
    else if (assigned) {
      const label = node("label", "采集负责人", "field"); collectorInput = node("select"); collectorInput.required = true;
      const placeholder = node("option", "请选择已授权人员"); placeholder.value = ""; collectorInput.append(placeholder);
      const people = assigned.collectors.filter((person) => rules.every((rule) => !rule.collector_ref || rule.collector_ref === person.ref));
      for (const person of people) { const option = node("option", person.name); option.value = person.ref; collectorInput.append(option); }
      if (people.length === 1) collectorInput.value = people[0].ref;
      label.append(collectorInput); grid.append(label);
    } else if (planCollector && !required.business_binding) show("采集人员", planCollector);
    else collectorInput = field(grid, "实际采集负责人", { value: planCollector || "" });
    block.append(identity); if (grid.children.length) block.append(grid);
    for (const rule of rules) {
      const section = node("section", "", "binding-rule");
      section.append(node("h3", indicatorNames(rule)), node("p", (rule.interval_days ? "每 " + rule.interval_days + " 天" : "事件采集 · 需补充具体日期") + (rule.local_time ? " · " + rule.local_time : ""), "caption"));
      const windows = rule.execution_windows || [{ start_date: rule.window_start, end_date: rule.window_end }];
      section.append(node("p", "有效日期：" + windows.map((row) => row.start_date + " 至 " + row.end_date).join("；"), "caption"));
      const schedule = node("div", "", "form-grid");
      if (rule.completion_window) section.append(node("p", rule.completion_window.duration_days ? "全天 · " + rule.completion_window.duration_days + " 天内完成一次" : "计划当天全天；过后可补录当天数据", "caption"));
      const clock = rule.local_time || rule.completion_window ? null : field(schedule, "执行时刻（北京时间）", { type: "time" });
      const dates = rule.interval_days ? null : field(schedule, "实际事件日期（YYYY-MM-DD，逗号分隔）");
      if (dates) dates.name = "event_dates";
      if (schedule.children.length) section.append(schedule);
      const samples = samplingEditor(section, rule, location);
      block.append(section);
      bindings.push(() => ({ rule_code: rule.rule_code, field_ref: entry.object.field_ref, point_ref: point, variety_no: variety || varietyInput.value.trim(), collector_ref: boundCollector || collectorInput?.value.trim() || planCollector || "", ...(clock ? { local_time: clock.value } : {}), ...samples(), ...(dates ? { event_dates: splitValues(dates.value) } : {}) }));
    }
    form.append(block);
  }
  if (required.automatic_rules.length) form.append(node("p", "第三方自动采集：" + [...new Set(required.automatic_rules.map((rule) => rule.display_name))].join("、") + "。历史日值在对应业务日结束后按计划排队。", "caption"));
  const autoLabel = node("label", " 数据就绪后自动启动首轮训练", "inline-check"), auto = node("input"); auto.type = "checkbox"; auto.name = "auto_train"; auto.checked = purpose === "train"; autoLabel.prepend(auto); if (purpose === "train") form.append(autoLabel);
  const submit = node("button", submitLabel, "button primary"); submit.type = "submit"; form.append(submit, error);
  const value = () => ({ bindings: bindings.map((binding) => binding()), auto_train: auto.checked });
  form.addEventListener("invalid", (event) => { const details = event.target.closest("details"); if (details) details.open = true; }, true);
  form.addEventListener("submit", async (event) => {
    event.preventDefault(); error.hidden = true;
    if (!form.reportValidity()) return;
    try { await onSubmit(value()); } catch (exc) { if (onError) onError(exc); else showError(error, exc); }
  });
  return { form, value, get needsInput() { return !form.checkValidity(); } };
}

export function bindingForm(...args) { return bindingEditor(...args).form; }
