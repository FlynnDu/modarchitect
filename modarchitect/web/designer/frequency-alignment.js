import { element } from "./visuals.js?v=continuous1";

export function frequencyAlignmentCard(data, { onAction, editHref } = {}) {
  if (data?.status !== "mismatched") return null;
  const card = element("section", "coverage-summary frequency-alignment");
  card.setAttribute("aria-label", "采集频率与时间配对");
  card.append(element("h3", "", "采集频率与时间配对"));
  const days = data.target_interval_days;
  card.append(element("p", "field-note", days ? `目标指标每 ${days} 天采集一次。` : "目标指标使用多个采集间隔。"));
  if (data.target_days == null) card.append(element("p", "field-note", data.basis === "bound_calendar"
    ? "当前数据尺度缺少可用的日期覆盖估计。"
    : "绑定地块与种植周期后可计算预计重合日期。"));
  else card.append(element("p", "", `目标共 ${data.target_days} 个原定采集日，全部所需资料原定同日齐全 ${data.estimated_overlap_days} 天。`));
  const list = element("ul");
  for (const row of data.mismatched_inputs) {
    const overlap = row.estimated_overlap_days == null ? "" : ` · 预计同日 ${row.estimated_overlap_days} 天`;
    const cycle = row.overlap_cycle_days ? ` · 起点对齐时每 ${row.overlap_cycle_days} 天重合` : "";
    list.append(element("li", "", `${row.name || row.variable_code} · 每 ${row.input_interval_days} 天${overlap}${cycle}`));
  }
  card.append(list);
  if (data.completion_window) {
    const window = data.completion_window;
    const threshold = window.meets_sampling_thresholds === false ? " · 仍有采样门槛缺口" :
      window.meets_sampling_thresholds === true ? " · 预计覆盖方案采样门槛" : "";
    card.append(element("p", "field-note",
      `仅在完成窗口内安排同日实测，已找到 ${window.same_day_dates} 天、${window.same_day_rows} 条完整行${threshold}。`));
  }
  if (data.coverage?.basis === "completion_window_feasibility") card.append(element("p", "field-note",
    `完成窗口内的可行安排有 ${data.coverage.complete_dates} 天、${data.coverage.complete_rows} 条完整行，其中同日配对 ${data.coverage.same_day_rows} 条。`));
  const labels = { sync_intervals: "调整采集项频率", exclude_incomplete: "选择仅保留完整行", configure_past_inputs: "配置有限过去窗口" };
  const guidance = element("ol");
  for (const suggestion of data.suggestions) {
    const row = element("li");
    row.append(element("strong", "", labels[suggestion.action]), element("p", "field-note", suggestion.message));
    if (suggestion.action === "exclude_incomplete" && suggestion.same_day_rows != null) {
      const threshold = suggestion.meets_sampling_thresholds;
      const detail = threshold === true ? "预计覆盖单地块的方案采样门槛，仍须以实测核验。" :
        threshold === false ? "原定同日完整行未达方案采样门槛。" : "余量需在实施预览或实测后核验。";
      row.append(element("p", "field-note", `原定同日完整 ${suggestion.same_day_rows} 行。${detail}`));
    }
    if (suggestion.caution) row.append(element("p", "field-note sampling-warning", suggestion.caution));
    if (onAction && suggestion.available !== false) {
      const action = element("button", "text-button", labels[suggestion.action]);
      action.type = "button";
      action.addEventListener("click", () => onAction(suggestion.action,
        suggestion.inputs?.[0]?.variable_code, data.mismatched_inputs[0]));
      row.append(action);
    }
    guidance.append(row);
  }
  card.append(guidance);
  if (editHref) {
    const edit = element("a", "text-action", "去原方案配置采集频率和配对");
    edit.href = editHref;
    card.append(edit, element("p", "field-note", "保存为可实施版本后，重新生成预览。"));
  }
  return card;
}
