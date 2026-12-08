import { applicationPath } from "./http-path.js?v=proxy1";
import { parseBusinessJSON, stringifyBusinessJSON } from "./business-json.js?v=business-ids1";
import { executionDay, monthDays, monthGrid } from "./calendar-month.js?v=field-calendar1";
import { formatUnit } from "./modeling.js?v=collector-units1";

const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; el.className = cls; return el; };
const button = (text, action, cls = "button") => { const el = node("button", text, cls); el.type = "button"; el.addEventListener("click", action); return el; };
const statusText = { pending: "待采集", partial: "部分指标已提交", completed: "已完成", adopted: "已采用既有数据", not_applicable: "当前不适用" };
const cardStatusText = { pending: "待采集", partial: "部分提交", completed: "已完成", adopted: "已采用", not_applicable: "不适用" };
const indicatorLabels = job => [...new Set(Object.values(job.form.fields).map(field => field.name).filter(Boolean))];
const indicatorSummary = job => {
  const labels = indicatorLabels(job);
  return labels.slice(0, 2).join(" / ") + (labels.length > 2 ? " 等" + labels.length + "项指标" : "") || "采集指标待核对";
};
const compareJobs = (first, second) => {
  const key = job => [job.window.start_date, job.field_name || String(job.scope.business_context.site_id),
    job.scope.point_ref || "", indicatorSummary(job), job.scope.sample_ref || "", job.scope.repeat_ref || "", job.job_id];
  const left = key(first), right = key(second);
  for (let index = 0; index < left.length; index++) {
    const order = left[index].localeCompare(right[index], "zh-CN", { numeric: true });
    if (order) return order;
  }
  return 0;
};
const statusBadge = status => { const badge = node("span", cardStatusText[status] || status, "collector-status"); badge.setAttribute("aria-label", statusText[status] || status); return badge; };
const errors = [[/job changed/, "待办内容已有变化，请重新打开后核对。已填写内容保留在当前表单。"], [/exact actual observation/, "补录指标必须属于原来的同次采集，日期和记录编号不能改变。"], [/fixed observation set/, "这不是原来的同次采集记录，请使用对应的复测或新样本待办。"], [/already completed/, "该待办已经完成，请刷新查看原回执。"]];

export function numericMeasurement(text, field) {
  const raw = text.trim();
  if (!raw) return null;
  if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(raw)) throw Error("请填写有效数值。");
  const value = Number(raw), schema = field.schema;
  if (!Number.isFinite(value) || (schema.type === "integer" && !Number.isInteger(value))) throw Error(schema.type === "integer" ? "请填写整数。" : "请填写有限数值。");
  for (const [key, test] of [["minimum", n => value >= n], ["maximum", n => value <= n], ["exclusiveMinimum", n => value > n], ["exclusiveMaximum", n => value < n]]) {
    if (schema[key] !== undefined && !test(schema[key])) throw Error("数值超出该指标允许范围，请核对原始测量。");
  }
  return { value, unit: field.unit };
}

export async function mountCollector(root, request) {
  const fragment = new URLSearchParams(location.hash.slice(1)), ticket = fragment.get("ticket");
  if (ticket) history.replaceState(null, "", location.pathname + location.search);
  root.replaceChildren();
  const page = node("main", "", "collector-page"), heading = node("header", "", "collector-heading"), titles = node("div");
  titles.append(node("p", "SONO · 田间采集", "collector-brand"), node("h1", "我的采集日历"));
  const identity = node("p", "正在核对人员授权…", "collector-identity caption"); heading.append(titles, identity);
  const error = node("div"), live = node("p", "", "caption"), toolbar = node("form", "", "collector-toolbar"), work = node("div", "", "collector-work");
  error.hidden = true; error.setAttribute("role", "alert"); error.tabIndex = -1; live.setAttribute("role", "status"); live.setAttribute("aria-live", "polite");
  const calendar = node("section", "", "panel"), detail = node("section", "选择日历中的待办，查看本次实际位置、指标和关联研究。", "panel collector-form");
  work.append(calendar, detail); page.append(heading, error, toolbar, live, work); root.append(page);
  const fail = exc => { error.hidden = false; error.className = "notice danger"; error.textContent = exc.message; error.focus({ preventScroll: true }); document.title = "请核对 · 我的采集日历 · SONO"; };
  const field = (text, input) => { const label = node("label", "", "field"); label.append(node("span", text), input); return label; };
  let dirty = false, busy = false, opening = 0, selectedId = null, permission, rows = [], mode = matchMedia("(max-width:768px)").matches ? "list" : "calendar";
  addEventListener("beforeunload", event => { if (dirty) { event.preventDefault(); event.returnValue = ""; } });
  const month = node("input"); month.type = "month"; month.required = true;
  const requestedMonth = new URLSearchParams(location.search).get("month");
  month.value = /^\d{4}-\d{2}$/.test(requestedMonth || "") ? requestedMonth : executionDay(new Date()).slice(0, 7);
  const filter = node("select"); for (const [value, text] of [["all", "全部状态"], ["pending", "待采集与待补项"], ["completed", "已完成"]]) { const option = node("option", text); option.value = value; filter.append(option); }
  const search = node("button", "查看", "button primary"); search.type = "submit";
  const modes = node("div", "", "collector-mode");
  const calendarButton = button("月历", () => { mode = "calendar"; render(); }), listButton = button("待办列表", () => { mode = "list"; render(); });
  modes.append(calendarButton, listButton); toolbar.append(field("查看月份", month), field("采集状态", filter), search, modes);
  const title = job => (job.field_name || "地块 " + String(job.scope.business_context.site_id)) + " · " + (job.scope.point_ref || "整地块") + (job.scope.sample_ref ? " · 样本 " + job.scope.sample_ref : "");
  const card = job => {
    const el = button("", () => open(job.job_id), "calendar-event collector-task-card " + job.status);
    el.dataset.jobId = job.job_id;
    el.title = indicatorLabels(job).join(" / ") + " · " + title(job) + " · " + statusText[job.status];
    el.setAttribute("aria-label", el.title);
    const progress = node("div", "", "collector-card-meta");
    progress.append(statusBadge(job.status), node("span", job.members.length + "项研究", "collector-research-count"));
    el.append(node("strong", indicatorSummary(job), "event-title collector-task-name"), node("span", title(job), "collector-location"), progress);
    return el;
  };
  function render() {
    const visible = rows.filter(job => filter.value === "all" || (filter.value === "completed" ? ["completed", "adopted"].includes(job.status) : ["pending", "partial"].includes(job.status))).sort(compareJobs);
    calendarButton.setAttribute("aria-pressed", String(mode === "calendar")); listButton.setAttribute("aria-pressed", String(mode === "list"));
    calendar.replaceChildren(node("h2", "分配给我的采集任务"));
    live.textContent = rows.length + " 个待办，其中 " + rows.filter(job => ["completed", "adopted"].includes(job.status)).length + " 个已满足研究需求。";
    if (!visible.length) { calendar.append(node("p", "本月没有符合条件的采集任务。", "empty-state")); return; }
    if (mode === "calendar") {
      calendar.append(node("p", "可左右滚动查看整周；有完成窗口的待办只需在窗口内采集一次。", "caption collector-help"));
      const grid = monthGrid(month.value, visible.map(job => ({ ...job, collection_window: job.window })), { dateOf: job => job.window.start_date, card });
      grid.tabIndex = 0; grid.setAttribute("role", "region"); grid.setAttribute("aria-label", "采集月历，可左右滚动查看完整一周");
      calendar.append(grid);
    } else for (const job of visible) {
      const el = card(job); el.className = "collector-job collector-task-card " + job.status;
      el.append(node("span", job.window.start_date + (job.window.end_date !== job.window.start_date ? " 至 " + job.window.end_date : ""), "caption")); calendar.append(el);
    }
  }
  async function load() {
    if (busy) return;
    if (!toolbar.reportValidity()) return;
    search.disabled = true; live.textContent = "正在读取本人全部研究的采集待办…";
    try {
      const days = monthDays(month.value), params = new URLSearchParams({ start_date: days[0].day, end_date: days.at(-1).day, limit: "500" });
      const site = new URLSearchParams(location.search).get("site_id"); if (/^\d+$/.test(site || "")) params.set("site_id", site);
      const result = []; let offset = 0, more = true;
      while (more) { params.set("offset", String(offset)); const page = await request("/jobs?" + params); result.push(...page.items); more = page.has_more; offset = page.next_offset; if (more && offset > 20000) throw Error("本月待办较多，请缩小月份或地块范围后查看。"); }
      rows = result; error.hidden = true; render();
    } catch (exc) { fail(exc); } finally { search.disabled = false; }
  }
  async function open(id) {
    if (busy) return;
    if (dirty && !confirm("当前表单还有未提交的指标。离开后这些填写内容将丢失，是否继续？")) return;
    const revision = ++opening; selectedId = id; detail.inert = true; detail.setAttribute("aria-busy", "true");
    try {
      const job = await request("/jobs/" + id); if (revision !== opening) return; detail.inert = false; dirty = false;
      detail.replaceChildren();
      const detailHeading = node("header", "", "collector-detail-heading " + job.status);
      detailHeading.append(node("h2", title(job), "collector-detail-title"), node("p", indicatorSummary(job), "collector-detail-indicators"), statusBadge(job.status));
      detail.append(detailHeading);
      const metadata = node("dl", "", "collector-detail-meta");
      const window = job.window.start_date + (job.window.end_date !== job.window.start_date ? " 至 " + job.window.end_date : "");
      for (const [label, value] of [["可采集窗口", window], ["采样位置", job.scope.point_ref || "整地块"],
          ["样本标识", job.scope.sample_ref], ["复测标识", job.scope.repeat_ref]]) {
        if (value) metadata.append(node("dt", label), node("dd", value));
      }
      detail.append(metadata);
      const members = node("ul", "", "collector-members"); for (const member of job.members) members.append(node("li", (member.research_name || member.study_id) + " · " + statusText[member.status])); detail.append(members);
      if (job.status === "adopted") detail.append(node("p", "本次研究采用本人先前已采集的观测，没有新增田间采集次数。", "status"));
      const form = node("form"); form.noValidate = true; form.append(node("p", "已测定的完整指标可先提交，未测项留空。后补指标须属于同次采集；新样本或另一次复测请使用对应待办。", "caption"));
      const originals = job.observations.length ? job.observations : [{ record_ref: "observation:" + crypto.randomUUID(), observed_on: "", measurements: {} }];
      const controls = [];
      originals.forEach((original, index) => {
        const group = node("fieldset"), legend = node("legend", originals.length > 1 ? "采集记录 " + (index + 1) : "本次采集"); group.append(legend);
        const record = node("code", original.record_ref, "collector-record-ref"), recordField = node("div", "", "field");
        record.tabIndex = 0; record.setAttribute("aria-label", "记录编号（只读）");
        recordField.append(node("span", "记录编号（只读）"), record); group.append(recordField);
        const day = node("input"); day.type = "date"; day.value = original.observed_on; day.min = job.window.start_date; day.max = job.window.end_date; day.required = true; day.readOnly = job.observations.length > 0; group.append(field("实际采集日期 *", day));
        const inputs = new Map();
        for (const [code, spec] of Object.entries(job.form.fields)) {
          if (original.measurements[code]) { const saved = node("p", spec.name + "：" + original.measurements[code].value + " " + formatUnit(spec.unit), "collector-saved"); group.append(saved); continue; }
          const label = node("label", "", "field"), hint = node("span", "未测可留空；单位 " + formatUnit(spec.unit), "field-hint"), input = node("input"), issue = node("span", "", "field-error");
          input.type = "text"; input.inputMode = spec.schema.type === "integer" ? "numeric" : "decimal"; input.autocomplete = "off"; input.enterKeyHint = "done";
          input.id = "measurement-" + index + "-" + code; hint.id = input.id + "-hint"; issue.id = input.id + "-error"; input.setAttribute("aria-describedby", hint.id + " " + issue.id);
          label.append(node("span", spec.name + "（" + formatUnit(spec.unit) + "）"), hint, input, issue); group.append(label); inputs.set(code, { input, issue, spec });
          input.addEventListener("input", () => { dirty = true; issue.textContent = ""; input.removeAttribute("aria-invalid"); });
        }
        controls.push({ original, day, inputs }); form.append(group);
      });
      const send = node("button", "提交已测指标", "button primary"); send.type = "submit";
      send.disabled = permission.access !== "manage" || ["completed", "adopted", "not_applicable"].includes(job.status) || !controls.some(row => row.inputs.size) || job.members.every(member => !member.task_id);
      const feedback = node("div"); feedback.setAttribute("role", "alert"); feedback.tabIndex = -1;
      const actions = node("div", "", "actions"); actions.append(send); form.append(feedback, actions); detail.append(form);
      if (permission.access !== "manage") detail.append(node("p", "当前授权只可查看采集结果。", "caption"));
      form.addEventListener("input", () => { dirty = true; });
      form.addEventListener("submit", async event => {
        event.preventDefault(); feedback.textContent = ""; let firstInvalid = null;
        try {
          const observations = controls.map(({ original, day, inputs }) => {
            if (!day.validity.valid) { firstInvalid ||= day; throw Error("请填写完成窗口内的实际采集日期。"); }
            const measurements = {};
            for (const [code, { input, issue, spec }] of inputs) {
              try { const value = numericMeasurement(input.value, spec); if (value) measurements[code] = value; }
              catch (exc) { firstInvalid ||= input; input.setAttribute("aria-invalid", "true"); issue.textContent = exc.message; }
            }
            return { record_ref: original.record_ref, observed_on: day.value, measurements, ...(original.context ? { context: original.context } : {}) };
          });
          if (firstInvalid) throw Error("请核对标记出的指标数值。");
          if (observations.some(row => !Object.keys(row.measurements).length)) throw Error("请至少填写一个本次已测指标。");
          busy = true; send.disabled = true; send.textContent = "正在提交…";
          for (const group of form.querySelectorAll("fieldset")) group.disabled = true;
          await request("/jobs/" + id + "/submission", { method: "POST", body: { revision_sha256: job.revision_sha256, observations }, idempotent: true });
          busy = false; dirty = false; document.title = "我的采集日历 · SONO"; await load(); await open(id); live.textContent += " 本次采集已保存，相关研究已分别核验采用。";
        } catch (exc) { feedback.className = "notice danger"; feedback.textContent = exc.message; (firstInvalid || feedback).focus({ preventScroll: true }); document.title = "请核对 · 我的采集日历 · SONO"; }
        finally { busy = false; for (const group of form.querySelectorAll("fieldset")) group.disabled = false; send.disabled = false; send.textContent = "提交已测指标"; }
      });
      if (job.status === "pending") {
        const reuse = node("section", "", "collector-existing"); reuse.append(node("h3", "采用既有观测"));
        detail.append(reuse);
        if (permission.access !== "manage") reuse.append(node("p", "当前为只读授权，采用既有观测需要采集管理权限。", "caption"));
        else if (!job.members.every(member => member.task_id || member.status === "not_applicable")) {
          reuse.append(node("p", "研究需求下达后，可核对本人同位置、同规程的既有观测。当前仍有需求等待下达。", "caption"));
        } else {
          const hint = node("p", "正在核对可采用的本人既有观测…", "caption"); reuse.append(hint);
          try {
            const candidates = await request("/jobs/" + id + "/reuse-candidates");
            if (revision !== opening) return;
            if (!candidates.items.length) hint.textContent = "当前暂无可复用的同位置同规程历史观测。请按本次任务采集并录入指标。";
            else {
              hint.textContent = "仅列出日期、位置、样本、测量规程及全部指标均满足本次需求的本人观测，采用后保留原记录。";
              const choices = node("details"); choices.append(node("summary", "查看可采用的既有观测（" + candidates.items.length + "）")); reuse.append(choices);
              for (const candidate of candidates.items) {
                const item = node("div", "", "collector-saved"); item.append(node("p", "实际采集日期：" + candidate.observed_dates.join("、")));
                const adopt = button("采用这次既有数据", async () => {
                  if (busy || (dirty && !confirm("采用这次已有观测后，当前未提交的填写内容将不再使用。是否继续？"))) return;
                  busy = true; adopt.disabled = true;
                  try {
                    await request("/jobs/" + id + "/adoption", { method: "POST", idempotent: true, body: {
                      source_job_id: candidate.job_id, revision_sha256: job.revision_sha256, source_revision_sha256: candidate.revision_sha256 } });
                    busy = false; dirty = false; await load(); await open(id); live.textContent += " 已采用本人既有观测，没有新增采集次数。";
                  } catch (exc) { feedback.className = "notice danger"; feedback.textContent = exc.message; feedback.focus({ preventScroll: true }); }
                  finally { busy = false; adopt.disabled = false; }
                });
                item.append(adopt); choices.append(item);
              }
            }
          } catch (exc) {
            if (revision !== opening) return;
            hint.textContent = "既有观测暂未读取成功，请稍后重新打开核对。当前仍可按本次任务采集并录入指标。";
          }
        }
      }
      detail.scrollIntoView({ block: "nearest", behavior: "auto" });
    } catch (exc) { if (revision === opening) fail(exc); }
    finally { if (revision === opening) { detail.inert = false; detail.removeAttribute("aria-busy"); } }
  }
  toolbar.addEventListener("submit", event => { event.preventDefault(); load(); });
  try { if (ticket) await request("/sessions", { method: "POST", body: { ticket } }); permission = await request("/session"); identity.textContent = "采集人员 " + permission.collector_ref; await load(); }
  catch (exc) { fail(exc); calendar.replaceChildren(node("p", "请从业务系统的本人采集任务入口重新打开日历。", "empty-state")); }
}

if (typeof document !== "undefined" && document.getElementById("collector-root")) {
  const pending = new Map();
  const request = async (path, { method = "GET", body, idempotent = false } = {}) => {
    const headers = { "X-Collection-Request": "1" }; if (body !== undefined) headers["Content-Type"] = "application/json";
    if (idempotent) { const fingerprint = path + stringifyBusinessJSON(body); if (!pending.has(fingerprint)) pending.set(fingerprint, crypto.randomUUID()); headers["Idempotency-Key"] = pending.get(fingerprint); }
    const response = await fetch(applicationPath("/api/v1/collector-workspace" + path), { method, headers, credentials: "same-origin", body: body === undefined ? undefined : stringifyBusinessJSON(body), signal: AbortSignal.timeout(45000) });
    const value = parseBusinessJSON(await response.text());
    if (!response.ok) { const message = response.status === 401 ? "人员授权已到期，请从业务系统重新进入。" : response.status === 403 ? "当前人员没有该操作权限。" : response.status === 503 ? "采集服务暂不可用，请稍后重试。" : errors.find(([pattern]) => pattern.test(value.detail))?.[1] || (typeof value.detail === "string" ? value.detail : "请核对采集日期、指标单位和记录范围。"); throw Error(message); }
    return value;
  };
  mountCollector(document.getElementById("collector-root"), request);
}
