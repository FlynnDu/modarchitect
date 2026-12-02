import { applicationPath } from "./http-path.js?v=proxy1";
import { mountCollectionWorkspace } from "./collection-calendar.js?v=research-lineage1";
import { api, applicationsBase, link, node, session, shell, showError } from "./portal.js?v=applications1";
import { applicationPicker } from "./portal-page.js?v=flow-api1";
import { parseBusinessJSON, stringifyBusinessJSON } from "./business-json.js?v=business-ids1";

async function open() {
  const view = document.body.dataset.page === "training" ? "training" : "calendar", fragment = new URLSearchParams(location.hash.slice(1));
  const study = fragment.get("study") || new URLSearchParams(location.search).get("study"), ticket = fragment.get("ticket");
  if (ticket) history.replaceState(null, "", location.pathname + "?study=" + encodeURIComponent(study || ""));
  const main = shell({ title: view === "calendar" ? "采集任务日历" : "模型训练与表现", description: view === "calendar" ? "查看每次采集的对象、日期、表单与实际回执。" : "依据封存数据检查训练状态、拟合与留出表现。", active: view === "calendar" ? "calendar" : "applications", actions: [link("实施研究", "applications.html"), ...(study ? [link(view === "calendar" ? "训练详情" : "采集日历", (view === "calendar" ? "training" : "calendar") + ".html?study=" + encodeURIComponent(study))] : [])] });
  const error = node("div"); error.hidden = true; main.append(error);
  try {
    if (!study) { await session(); await applicationPicker(main, { view }); return; }
    if (!/^[a-f0-9-]{36}$/i.test(study)) throw Error("请选择一个实际实施的研究实例。");
    const host = node("div"), base = "/api/v1/collection-workspace", pending = new Map(); main.append(host);
    const request = async (path, { method = "GET", body, binary, responseType, idempotent = false } = {}) => {
      const headers = { "X-Collection-Request": "1" }; if (body !== undefined) headers["Content-Type"] = "application/json";
      if (binary !== undefined) headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
      if (idempotent) { const key = path + JSON.stringify(body); if (!pending.has(key)) pending.set(key, crypto.randomUUID()); headers["Idempotency-Key"] = pending.get(key); }
      const response = await fetch(applicationPath(base + path), { method, headers, body: binary ?? (body === undefined ? undefined : stringifyBusinessJSON(body)), credentials: "same-origin", signal: AbortSignal.timeout(45000) });
      if (response.ok && responseType === "blob") return response.blob();
      const result = parseBusinessJSON(await response.text()); if (!response.ok) { const error = new Error(response.status === 401 ? "页面授权已到期，请从实施研究重新打开此研究。" : typeof result.detail === "string" ? result.detail : "请核对必填字段、单位和任务范围。"); error.status = response.status; throw error; } return result;
    };
    if (ticket) await request("/sessions", { method: "POST", body: { ticket } });
    let permission;
    try { permission = await request("/studies/" + study + "/session"); }
    catch (exc) { if (exc.status !== 401) throw exc; await session(); const opened = await api(applicationsBase + "/studies/" + study + "/open?view=" + view, { method: "POST" }); await request("/sessions", { method: "POST", body: { ticket: opened.ticket } }); permission = await request("/studies/" + study + "/session"); }
    await mountCollectionWorkspace({ host, access: permission.access, view, api: (path, options) => request("/studies/" + study + path, options) });
  } catch (exc) { showError(error, exc); }
}
open();
