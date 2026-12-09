import { button, node } from "./portal.js?v=applications1";
import { executionDay, monthGrid } from "./calendar-month.js?v=task-calendar2";
import { groupedCalendarEvents } from "./collection-form-dialog.js?v=field-calendar1";
import { frequencyAlignmentCard } from "./frequency-alignment.js?v=frequency1";

export async function mountTaskPreview(host, { data, payload, request, url, onConfirm, onBack, editHref }) {
  const root = node("section", "", "task-preview"), tasks = [...data.items]; host.append(root);
  root.append(node("p", "正在核对完整采集日历…", "notice")); root.setAttribute("aria-busy", "true");
  try {
    let page = data;
    while (page.has_more) {
      const offset = tasks.length;
      page = await request(url + "?offset=" + offset + "&limit=1000", { method: "POST", body: payload });
      if (page.preview_sha256 !== data.preview_sha256 || page.total !== data.total || page.offset !== offset || !page.items.length) throw Error("预览内容已变化，请重新生成采集日历。");
      tasks.push(...page.items);
    }
    if (tasks.length !== data.total) throw Error("任务预览尚未完整，请重新生成采集日历。");
  } catch (error) { root.remove(); throw error; }
  root.removeAttribute("aria-busy");
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const rows = groupedCalendarEvents(tasks.map((row) => ({ ...row, calendar_date: row.acquisition_mode === "static_reference_v2" ? today : executionDay(row.scheduled_at) })));
  const coverage = data.model_data_coverage, dates = [...rows.flatMap((row) => [row.calendar_date, ...(row.collection_window ? [row.collection_window.end_date] : [])]), ...(coverage?.days || []).map((row) => row.business_date)].sort();
  const firstMonth = dates[0]?.slice(0, 7), lastMonth = dates.at(-1)?.slice(0, 7);
  let month = rows[0]?.calendar_date.slice(0, 7) || firstMonth, view = "tasks"; const kinds = new Set(["manual", "automatic"]);
  const names = new Map((coverage?.indicators || []).map((row) => [row.code, row.name]));
  const clock = (value) => new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(value));
  const execution = (row) => row.collection_window ? "全天 · " + row.collection_window.start_date + " 至 " + row.collection_window.end_date + " 内完成一次" : row.acquisition_mode === "static_reference_v2" ? "实施时获取一次" : clock(row.scheduled_at);
  const indicators = (row) => (row.indicators || []).map((item) => item.name + " · " + item.unit).join("、");
  function render() {
    root.replaceChildren(node("h2", "采集任务预览"), node("p", "共 " + rows.length + " 次采集：人工 " + rows.filter((row) => row.kind === "manual").length + " 次，平台自动 " + rows.filter((row) => row.kind === "automatic").length + " 次。预览尚未下达。", "notice"));
    const frequency = frequencyAlignmentCard(data.frequency_alignment, { editHref });
    if (frequency) root.append(frequency);
    if (coverage?.date_note) root.append(node("p", coverage.date_note, "notice"));
    if (payload.collection) root.append(node("p", payload.collection.auto_train ? "训练安排：数据就绪并通过校验后，自动启动首轮训练。可返回调整采样与训练设置。" : "训练安排：本次不自动启动首轮训练。", "caption"));
    if (coverage) {
      const summary = node("section", "", "coverage-summary"); summary.setAttribute("aria-label", "预计模型数据覆盖");
      summary.append(node("h3", "预计模型数据覆盖"));
      if (coverage.status === "unsupported") summary.append(node("p", coverage.reason, "notice warning"));
      else {
        const metrics = node("dl", "", "coverage-metrics");
        for (const [title, count, cls] of [["预计观测行", coverage.planned_rows, ""], ["预计可配对", coverage.complete_rows, "complete"], ["缺少所需指标", coverage.incomplete_rows, "incomplete"]]) {
          const metric = node("div", "", cls); metric.append(node("dt", title), node("dd", String(count) + " 条")); metrics.append(metric);
        }
        summary.append(metrics);
        if (coverage.same_day_rows !== undefined) summary.append(node("p", `同日完整 ${coverage.same_day_rows} 条 · 按明确时效配对 ${coverage.past_input_rows} 条 · ${coverage.object_count} 个地块对象（不等于独立试验重复数）`, "caption"));
        if (coverage.incomplete_rows) summary.append(node("p", "仍有 " + coverage.incomplete_rows + " 条观测缺少符合配对规则的输入。" + (coverage.incomplete_policy === "exclude" ? "正式构表将记录排除原因，仅采用完整样本；训练门槛仍须另行满足。" : "当前训练流程会等待补齐。请查看缺口日期，调整相关采集频率或有效窗口。"), "notice warning"));
        if (coverage.status === "no_samples") summary.append(node("p", "当前计划没有可组成模型数据的观测行，请检查目标指标与采集安排。", "notice warning"));
        if (coverage.unscheduled_indicators?.length) summary.append(node("p", "尚未安排：" + coverage.unscheduled_indicators.map((code) => names.get(code) || code).join("、"), "notice warning"));
        if (coverage.unpaired_locations?.length) {
          const text = coverage.unpaired_locations.map((row) => (names.get(row.variable_code) || row.variable_code) + " 缺少位置 " + row.point_refs.join("、")).join("；");
          summary.append(node("p", "未对齐的采样位置：" + text, "notice warning"));
        }
        if (coverage.threshold_summary?.length) {
          const details = node("details", "", "threshold-summary");
          const paired = coverage.paired_threshold_summary;
          details.append(node("summary", paired ? "查看预计配对后达到的方案采样门槛" : "查看方案最低单元数对照（单地块实施可跨多地块补齐）"));
          for (const row of paired || coverage.threshold_summary) {
            const label = names.get(row.variable_code) || row.variable_code;
            const statusText = row.met_by_this_study ? "本次实施已满足" : "单地块未达总门槛（需多地块汇总补齐）";
            details.append(node("p", `${label}：本次计划 ${row.planned_independent_units} 个单元 / 每单元至少 ${row.min_planned_observations_per_unit} 次（方案要求 ≥ ${row.required_independent_units} 个单元 / ≥ ${row.required_observations_per_unit} 次）· ${statusText}`, "caption"));
          }
          summary.append(details);
        }
      }
      if (coverage.can_activate === false && coverage.activation_block_reason) {
        summary.append(node("p", "当前无法下达：" + coverage.activation_block_reason, "notice warning"));
      }
      summary.append(node("p", "按任务全部完成且录入合格估计；以实测目标日期和原样本身份，按已保存的规则配对。一行包含模型所需的全部指标。实际合格数量以采集验收为准，预计可配对不代表已满足训练数量、独立性或精度要求。", "caption"));
      root.append(summary);
      if (coverage.days?.length) {
        const modes = node("div", "", "preview-calendar-filters"); modes.setAttribute("aria-label", "日历显示方式");
        for (const [key, label] of [["tasks", "任务执行日历"], ["coverage", "数据覆盖日历"]]) {
          const toggle = button(label, () => { view = key; if (key === "coverage") month = coverage.days[0].business_date.slice(0, 7); render(); });
          toggle.setAttribute("aria-pressed", String(view === key)); modes.append(toggle);
        }
        root.append(modes);
      }
    }
    if (rows.some((row) => row.requires_stage_confirmation)) root.append(node("p", "含阶段限制的任务在实际执行时仍需确认物候证据。", "notice warning"));
    if (month) {
      const nav = node("div", "", "preview-calendar-nav"), picker = node("input"); picker.type = "month"; picker.value = month; picker.min = firstMonth; picker.max = lastMonth; picker.setAttribute("aria-label", "预览采集月份");
      const move = (offset) => { const [year, number] = month.split("-").map(Number); month = new Date(Date.UTC(year, number - 1 + offset, 1)).toISOString().slice(0, 7); render(); };
      const previous = button("上个月", () => move(-1)), next = button("下个月", () => move(1)); previous.disabled = month <= firstMonth; next.disabled = month >= lastMonth;
      picker.addEventListener("change", () => { if (picker.value >= firstMonth && picker.value <= lastMonth) { month = picker.value; render(); } else picker.value = month; });
      nav.append(previous, picker, next); root.append(nav);
      const filters = node("div", "", "preview-calendar-filters");
      for (const [kind, title] of [["manual", "人工采集"], ["automatic", "平台自动"]]) {
        const label = node("label", " " + title + " · " + rows.filter((row) => row.kind === kind && row.calendar_date.startsWith(month)).length, "inline-check"), check = node("input"); check.type = "checkbox"; check.checked = kinds.has(kind); check.name = "preview_" + kind;
        check.addEventListener("change", () => { if (check.checked) kinds.add(kind); else kinds.delete(kind); render(); }); label.prepend(check); filters.append(label);
      }
      if (view === "tasks") root.append(filters, node("p", "按北京时间的执行日期排列，点击任务查看指标、位置、人员与样本。", "caption"));
      else root.append(node("p", "按数据所属业务日排列。气象可能次日取回，仍计入原业务日；点击日期查看配对数量与缺失指标。", "caption"));
      const details = node("section", "", "preview-task-detail"); details.hidden = true; details.setAttribute("aria-label", "预览任务详情"); details.tabIndex = -1;
      const open = (row) => {
        details.hidden = false; details.replaceChildren(node("h3", row.display_name), node("p", indicators(row), "muted"));
        const fields = node("dl");
        for (const [title, value] of [["执行时刻（北京时间）", row.acquisition_mode === "static_reference_v2" ? execution(row) : row.calendar_date + " " + execution(row)], [row.acquisition_mode === "static_reference_v2" ? "参考采用起日" : "观测业务日", row.business_date], ["采集点", row.point_ref ? row.point_name + " · " + row.point_ref : "整地块"], ["采集人员", row.collector_ref || "平台自动"], ["实际样本", row.sample_ref || "—"], ["表单版本", row.form_code ? row.form_code + " / " + row.form_version : "—"]]) fields.append(node("dt", title), node("dd", value));
        details.append(fields); if (row.requires_stage_confirmation) details.append(node("p", "执行时须确认实际生育阶段。", "notice warning"));
        if (row.calendar_group_id) for (const member of new Map(row.members.map(member => [member.collection_group_id, member])).values()) {
          details.append(node("p", (member.point_name || member.point_ref || "整地块") + (member.sample_ref ? " · 样本 " + member.sample_ref : "") + " · 采集人员 " + (member.collector_ref || "按计划分配"), "caption"));
        }
        if (row.expected_stages?.length) details.append(node("p", "品种预计阶段：" + row.expected_stages.map((stage) => stage.name).join("、") + "（按参考天数推算）", "caption"));
        details.append(button("关闭任务详情", () => { details.hidden = true; })); details.focus({ preventScroll: true }); details.scrollIntoView?.({ block: "nearest" });
      };
      if (view === "coverage") {
        root.append(monthGrid(month, coverage.days, {
          dateOf: (row) => row.business_date,
          card: (row) => {
            const card = button("", () => {
              details.hidden = false; details.replaceChildren(node("h3", row.business_date + " 数据覆盖"), node("p", "预计 " + row.planned_rows + " 条观测，可配对 " + row.complete_rows + " 条，缺项 " + row.incomplete_rows + " 条。"));
              for (const missing of row.missing) details.append(node("p", (names.get(missing.variable_code) || missing.variable_code) + "：" + missing.rows + " 条观测缺少对应记录", "notice warning"));
              for (const source of row.past_input_sources || []) {
                details.append(node("p", (names.get(source.variable_code) || source.variable_code) +
                  "：预计采用 " + source.source_date + " 的实测输入（日龄 " + source.age_days + " 天）", "caption"));
              }
              if (!row.missing.length && !row.past_input_sources?.length) details.append(node("p", "计划中的指标日期已对齐，仍需完成采集与质量验收。", "notice"));
              details.append(button("关闭数据详情", () => { details.hidden = true; })); details.focus({ preventScroll: true }); details.scrollIntoView?.({ block: "nearest" });
            }, "calendar-event coverage-event " + (row.incomplete_rows ? "has-gaps" : "covered"));
            card.setAttribute("aria-label", row.business_date + "：预计可配对 " + row.complete_rows + " 条，缺项 " + row.incomplete_rows + " 条");
            const count = node("span", "", "event-title"); count.append(node("span", "可配对 ", "coverage-label"), node("span", row.complete_rows + " 条", "coverage-count"));
            card.append(count, node("span", row.incomplete_rows ? "缺 " + row.incomplete_rows + " 条" : "齐全", "coverage-note")); return card;
          }
        }), details);
      } else root.append(monthGrid(month, rows.filter((row) => kinds.has(row.kind)), {
        dateOf: (row) => row.calendar_date,
        card: (row) => { const card = button("", () => open(row), "calendar-event " + row.kind), grouped = row.sampling_progress;
          const location = grouped ? row.field_ref + " · " + grouped.locations + " 个采样单元" : row.point_ref || "整地块";
          card.title = row.display_name + "：" + indicators(row); card.setAttribute("aria-label", card.title + "，" + execution(row) + "，" + location);
          card.append(node("span", (row.indicators || []).map((item) => item.name).join("、") || row.display_name, "event-title"), node("span", execution(row) + " · " + location, "event-detail"), node("span", grouped ? "按采样单元分别录入" : row.collector_ref || "平台自动", "event-detail")); return card; }
      }), details);
    } else root.append(node("p", "当前计划没有采集任务。", "empty"));
    const actions = node("div", "", "actions"), confirm = button("确认下达采集任务", () => onConfirm(data.preview_sha256), "button primary");
    if (coverage?.can_activate === false) confirm.disabled = true;
    actions.append(button("调整采样与训练设置", onBack), confirm); root.append(actions);
  }
  render(); root.tabIndex = -1; root.focus({ preventScroll: true }); root.scrollIntoView?.({ block: "start" }); return root;
}
