import { node, showError } from "./portal.js?v=applications1";
const splitValues = (text) => text.split(/[,，\n]/).map((value) => value.trim()).filter(Boolean);
const sameObject = (a, b) => a.field_ref === b.field_ref && a.crop_code === b.crop_code && a.season_ref === b.season_ref;
function field(parent, title, {type="text",value="",readonly=false}={}) { const label=node("label",title,"field"),input=node("input"); input.type=type;input.required=true;input.value=value;input.readOnly=readonly;label.append(input);parent.append(label);return input; }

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

export function bindingForm(required, purpose, onSubmit, {submitLabel="确认绑定并下达计划"}={}) {
    const form = node("form"), bindings = [];
    if (required.variety_stage_schedule) {
      const schedule = required.variety_stage_schedule, details = node("details", "", "notice");
      details.append(node("summary", "品种预计阶段 · " + schedule.variety_no), node("p", "由 MLGrowth 登记的参考天数与播种日期推算，用于计划排程。实际生育阶段仍需现场确认。", "caption"));
      for (const row of schedule.stages) details.append(node("p", row.name + "：" + (row.duration_days ? row.start_date + " 至 " + row.end_date + "（" + row.duration_days + " 天）" : "参考间隔 0 天"), "caption"));
      form.append(details);
    }
    for (const rule of required.manual_rules) for (const entry of required.objects) {
      const assignedPoints = required.collection_locations?.find((row) => row.item_code === rule.item_code && row.item_version === rule.item_version)?.point_refs;
      const points = rule.unit_kind === "field_season" ? [null] : required.sampling_points.filter((point) => sameObject(point.object, entry.object) && (!assignedPoints || assignedPoints.includes(point.point_ref))).map((point) => point.point_ref);
      for (const point of points) {
        const pointName = required.sampling_points.find((row) => row.point_ref === point && sameObject(row.object, entry.object))?.name;
        const block = node("fieldset"); block.append(node("legend", rule.display_name + " · " + (required.business_context?.name || entry.object.field_ref) + " / " + (pointName || point || "整地块")));
        block.append(node("p", rule.window_start + " 至 " + rule.window_end + " · " + (rule.interval_days ? "每 " + rule.interval_days + " 天" : "按明确事件日期") + (rule.local_time ? " · " + rule.local_time : ""), "caption"));
        if (rule.execution_windows) block.append(node("p", "有效窗口：" + rule.execution_windows.map((row) => row.start_date + " 至 " + row.end_date).join("；"), "caption"));
        const grid = node("div", "", "form-grid"), assigned = required.field_assignments?.find((row) => row.field_ref === entry.object.field_ref);
        const boundVariety = required.business_binding?.crop_variety_no;
        const variety = field(grid, "作物品种编号", { value: boundVariety || assigned?.variety_no || "", readonly: !!assigned || !!boundVariety });
        const pointCollector = required.collection_locations?.find((row) => row.item_code === rule.item_code && row.item_version === rule.item_version)?.collectors?.find((row) => row.point_ref === point)?.collector_ref;
        let collector;
        if (pointCollector) collector = field(grid, "本次采集人员", { value: pointCollector, readonly: true });
        else if (assigned) {
          const label = node("label", "采集负责人", "field"); collector = node("select"); collector.required = true;
          const placeholder = node("option", "请选择已授权人员"); placeholder.value = ""; collector.append(placeholder);
          for (const person of assigned.collectors.filter((person) => !rule.collector_ref || person.ref === rule.collector_ref)) { const option = node("option", person.name); option.value = person.ref; collector.append(option); }
          if (assigned.collectors.length === 1) collector.value = assigned.collectors[0].ref;
          label.append(collector); grid.append(label);
        } else collector = field(grid, "实际采集负责人", { value: rule.collector_ref || "", readonly: !!rule.collector_ref && !required.business_binding });
        const clock = rule.local_time ? null : field(grid, "执行时刻（北京时间）", { type: "time" });
        const samples = ["plant", "quadrat"].includes(rule.unit_kind) ? field(grid, rule.unit_kind === "plant" ? "真实样株编号（逗号分隔）" : "真实样方编号（逗号分隔）") : null;
        let dated = null, byDate = null;
        if (samples) {
          const label = node("label", " 每次采集使用不同样本", "inline-check"); byDate = node("input"); byDate.type = "checkbox"; label.prepend(byDate); grid.append(label);
          const datedLabel = node("label", "逐日实际样本（每行：YYYY-MM-DD=样本1,样本2）", "field"); dated = node("textarea"); dated.rows = 5; datedLabel.append(dated); datedLabel.hidden = true; grid.append(datedLabel);
          byDate.addEventListener("change", () => { datedLabel.hidden = !byDate.checked; dated.required = byDate.checked; samples.required = !byDate.checked; samples.disabled = byDate.checked; });
        }
        if (rule.unit_kind === "quadrat") { const label = node("label", " 本采样区域就是本次样方", "inline-check"), check = node("input"); check.type = "checkbox"; check.addEventListener("change", () => { samples.value = check.checked ? point : ""; samples.readOnly = check.checked; }); label.prepend(check); grid.append(label); }
        const dates = rule.interval_days ? null : field(grid, "实际事件日期（YYYY-MM-DD，逗号分隔）"); block.append(grid); form.append(block);
        bindings.push(() => ({ rule_code: rule.rule_code, field_ref: entry.object.field_ref, point_ref: point, variety_no: variety.value.trim(), collector_ref: collector.value.trim(), ...(clock ? { local_time: clock.value } : {}), ...(samples ? byDate.checked ? { samples_by_date: datedSamples(dated.value) } : { sample_refs: splitValues(samples.value) } : {}), ...(dates ? { event_dates: splitValues(dates.value) } : {}) }));
      }
    }
    if (required.automatic_rules.length) form.append(node("p", "第三方自动采集：" + [...new Set(required.automatic_rules.map((rule) => rule.display_name))].join("、") + "。历史日值在对应业务日结束后按计划排队。", "caption"));
    const autoLabel = node("label", " 数据就绪后自动启动首轮训练", "inline-check"), auto = node("input"); auto.type = "checkbox"; auto.checked = purpose === "train"; autoLabel.prepend(auto); if (purpose === "train") form.append(autoLabel);
    const submit = node("button", submitLabel, "button primary"); submit.type="submit";form.append(submit);
    const error = node("div"); error.hidden = true; form.append(error);
    form.addEventListener("submit", async (event) => {
      event.preventDefault(); error.hidden = true;
      if (!form.reportValidity()) return;
      try { await onSubmit({ bindings: bindings.map((binding) => binding()), auto_train: auto.checked }); }
      catch (exc) { showError(error, exc); }
    });
    return form;
}
