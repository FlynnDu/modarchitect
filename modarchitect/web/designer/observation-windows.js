import { element } from "./visuals.js?v=continuous1";

export function validateWindows(rows) {
  if (!rows.length || rows.length > 12) throw Error("请填写 1 至 12 个观察周期。");
  const occupied = new Set();
  const day = (value) => {
    if (!/^\d{2}-\d{2}$/.test(value)) throw Error("月日请填写为 MM-DD，例如 03-01，不包含年份。");
    const date = new Date(`2000-${value}T00:00:00Z`);
    if (!Number.isFinite(date.getTime()) || date.toISOString().slice(5, 10) !== value) throw Error("观察周期中存在无效月日。");
    return (date - Date.UTC(2000, 0, 1)) / 86400000;
  };
  for (const row of rows) {
    const start = day(row.start_month_day), end = day(row.end_month_day);
    for (let offset = 0; offset <= (end - start + 366) % 366; offset++) {
      const value = (start + offset) % 366;
      if (occupied.has(value)) throw Error("观察周期不能重复或重叠，请合并重叠范围。");
      occupied.add(value);
    }
  }
  return rows;
}

export function mountObservationWindows(host, { getDefinition, onEdit, onDirty }) {
  let key, dirty = false, form;
  function render(plan) {
    const next = JSON.stringify([plan.observation_windows, plan.collection_timing, plan.collection_plan?.map((row) => row.execution_window)]);
    if (dirty || next === key) return;
    key = next;
    host.replaceChildren(element("h3", "", "统一观察与采集规则"), element("p", "field-note", "所有采集项共用观察周期，可按年重复实施。仅填月日，起日大于止日时跨年，例如 12-01 至次年 02-28。"));
    const status = element("p", "collection-policy-status", plan.collection_timing ? "统一规则已保存到当前草稿" : "统一规则尚未保存，请核对后保存。下方默认值尚未生效。");
    status.dataset.saved = String(Boolean(plan.collection_timing)); status.setAttribute("role", "status"); host.append(status);
    if (!plan.observation_windows && plan.collection_plan?.some((row) => row.execution_window)) {
      const old = element("details", "legacy-windows"); old.append(element("summary", "", "当前为历史绝对日期计划"));
      for (const row of plan.collection_plan.filter((row) => row.execution_window)) old.append(element("p", "field-note", `${row.item_code}：${row.execution_window.start_date} 至 ${row.execution_window.end_date}`));
      old.append(element("p", "field-note", "保存下方共享周期后，当前草稿才会替换各项旧日期；已发布版本和已实施任务保持原样。")); host.append(old);
    }
    form = element("form", "observation-window-form"); const list = element("div", "observation-window-rows"), error = element("p", "wizard-error"); error.hidden = true; error.setAttribute("role", "alert");
    const mark = () => { dirty = true; onDirty(true); status.dataset.saved = "false"; status.textContent = "有未保存的规则修改，保存后才会更新采集项。"; };
    function add(value = {}) {
      const row = element("div", "observation-window-row");
      for (const [code, title, hint] of [["start_month_day", "开始月日", "03-01"], ["end_month_day", "结束月日", "05-24"]]) {
        const label = element("label", "", title), input = element("input"); input.type = "text"; input.name = code; input.value = value[code] || ""; input.placeholder = hint; input.required = true; input.pattern = "[0-9]{2}-[0-9]{2}"; input.maxLength = 5; label.append(input); row.append(label);
      }
      const remove = element("button", "button button-secondary", "移除周期"); remove.type = "button"; remove.addEventListener("click", () => { row.remove(); mark(); }); row.append(remove); list.append(row); return row;
    }
    for (const value of plan.observation_windows || [{ start_month_day: "01-01", end_month_day: "12-31" }]) add(value);
    const cadence = element("div", "collection-cadence"), manual = element("div", "collection-cadence-card"), automatic = element("div", "collection-cadence-card");
    const intervalLabel = element("label", "", "人工统一采样间隔（天）"), interval = element("input");
    interval.type = "number"; interval.name = "manual_interval_days"; interval.min = "1"; interval.max = "366"; interval.step = "1"; interval.required = true;
    interval.value = plan.collection_timing?.manual_interval_days ?? 3; intervalLabel.append(interval);
    manual.append(intervalLabel, element("p", "field-note", "人工项默认沿用此间隔，共用起算日；按生育阶段筛选，阶段切换不重新起算。"));
    automatic.append(element("strong", "", "平台自动采集"), element("p", "collection-cadence-value", "按来源统一调度"), element("p", "field-note", "气象、动态土壤和卫星资料每天北京时间 02:00 获取前一天资料；静态土壤在实施时获取一次，在明确观察窗口内复用。来源尚未发布时等待补采。"));
    cadence.append(manual, automatic);
    const actions = element("div", "research-actions"), more = element("button", "button button-secondary", "＋ 添加观察周期"), save = element("button", "button button-primary", "保存统一采集规则"); more.type = "button"; save.type = "submit";
    more.addEventListener("click", () => { if (list.children.length >= 12) return; const row = add(); mark(); row.querySelector("input").focus(); });
    const cancel = element("button", "text-button", "撤销未保存修改"); cancel.type = "button"; cancel.addEventListener("click", () => { dirty = false; key = null; onDirty(false); render(getDefinition()); });
    actions.append(more, cancel, save); form.append(list, cadence, element("p", "field-note", plan.collection_timing ? "修改统一间隔会更新沿用它的人工项；已明确设置的特殊频率保持不变。" : "首次保存后，当前草稿的人工项统一采用此间隔，自动项采用平台策略；已有正式版本和任务不变。"), error, actions);
    form.addEventListener("input", mark);
    form.addEventListener("submit", (event) => {
      event.preventDefault(); error.hidden = true;
      if (!form.reportValidity()) return;
      try {
        const values = validateWindows([...list.children].map((row) => Object.fromEntries([...row.querySelectorAll("input")].map((input) => [input.name, input.value.trim()]))));
        const updated = structuredClone(getDefinition()); updated.observation_windows = values;
        const days = Number(interval.value);
        if (!Number.isInteger(days) || days < 1 || days > 366) throw Error("人工采样间隔必须为1至366的整数。");
        const migrating = !updated.collection_timing;
        updated.collection_timing = { version: "1.0", manual_interval_days: days };
        for (const item of updated.collection_plan || []) { delete item.execution_window; if (migrating) { item.interval_days = null; item.frequency_mode = "inherit"; } }
        dirty = false; key = null; onDirty(false); onEdit(updated); render(updated);
      } catch (exc) { error.hidden = false; error.textContent = exc.message; error.tabIndex = -1; error.focus(); }
    }); host.append(form);
  }
  return { render, reset() { dirty = false; key = null; onDirty(false); }, blocked: () => dirty };
}
