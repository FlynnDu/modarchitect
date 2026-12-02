import { applicationPath } from "./http-path.js?v=proxy1";
import { mountBusinessAuthorization } from "./business-authorization.js?v=business-auth1";
import { parseBusinessJSON, stringifyBusinessJSON } from "./business-json.js?v=business-ids1";

export const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; if (cls) el.className = cls; return el; };
export const href = (path) => applicationPath("/designer/" + path);
export const link = (text, path, cls = "button") => { const el = node("a", text, cls); el.href = href(path); return el; };
export const button = (text, action, cls = "button") => { const el = node("button", text, cls); el.type = "button"; el.addEventListener("click", action); return el; };
export const dateText = (value) => value ? new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", dateStyle: "medium", timeStyle: "short" }).format(new Date(value)) : "—";
export const cropNames = new Map();

export async function api(path, { method = "GET", body, key, authorizationKey } = {}) {
  const headers = { "X-Workspace-Request": "1" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (key) headers["Idempotency-Key"] = key;
  if (authorizationKey !== undefined) headers["X-Modarchitect-Api-Key"] = authorizationKey;
  const response = await fetch(applicationPath(path), { method, headers, credentials: "same-origin", body: body === undefined ? undefined : stringifyBusinessJSON(body), signal: AbortSignal.timeout(45000) });
  const result = parseBusinessJSON(await response.text());
  if (!response.ok) {
    const detail = typeof result.detail === "string" ? result.detail : "请核对所填资料后重试。";
    const rules = [[/not approved|mapping is unavailable/, "采集字段映射尚未通过审核，不能下达任务。"], [/requires a fixed interval/, "请先在气象采集计划中设置固定间隔，并保存新版本。"], [/Publish the research/, "请先将研究方案保存为可实施版本。"], [/authorized sampling|Select at least one/, "请为每块地选择至少一个实际采样区域。"], [/assignee is outside/, "所选负责人不在业务端授权的人员范围内。"], [/variety differs/, "作物品种与业务端确认的地块品种不一致。"]];
    const authorization = path === "/api/v1/workspace/business-session";
    const error = new Error(authorization && response.status === 401 ? "API Key 无效或授权已到期，请重新填写。" : authorization && response.status === 422 ? "请填写准确的业务来源和有效企业编号。" : rules.find(([pattern]) => pattern.test(detail))?.[1] || (response.status === 401 ? "授权已到期，请在工作区的业务授权中重新设置，或从业务系统重新进入。" : response.status === 503 ? "业务依赖尚未接通，请稍后重试或联系管理员。" : detail));
    error.status = response.status; error.issues = result.issues; error.detail = detail; throw error;
  }
  return result;
}

export async function session() { return api("/api/v1/workspace/session"); }
export const applicationsBase = "/api/v1/workspace/research-applications";

export function showError(host, error) {
  host.replaceChildren(); host.hidden = false; host.className = "notice danger"; host.setAttribute("role", "alert"); host.tabIndex = -1;
  host.append(node("strong", error.message || "操作未完成，请重试。"));
  if (error.issues?.length) { const list = node("ul"); for (const issue of error.issues) list.append(node("li", issue.message || "请检查必填字段")); host.append(list); }
  host.focus({ preventScroll: true });
}

const paths = { plans: "M6 4h12v16H6z M9 8h6 M9 12h6 M9 16h4", templates: "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z", applications: "M4 7h16v13H4z M8 7V4h8v3 M9 13l2 2 4-4", calendar: "M4 6h16v14H4z M8 3v6 M16 3v6 M4 10h16 M8 14h2 M14 14h2" };
export function icon(name) { const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor"); svg.setAttribute("stroke-width", "1.6"); svg.setAttribute("aria-hidden", "true"); const path = document.createElementNS(svg.namespaceURI, "path"); path.setAttribute("d", paths[name] || paths.plans); svg.append(path); return svg; }

export function shell({ title, description = "", active = "plans", actions = [] }) {
  const root = document.getElementById("portal-root"); root.replaceChildren();
  const skip = node("a", "跳到主要内容", "portal-skip"); skip.href = "#portal-content";
  const aside = node("aside", "", "portal-sidebar"), brand = link("", "", "portal-brand");
  brand.append(node("span", "S", "portal-mark")); const brandText = node("span", "SONO"); brandText.append(node("small", "农业研究工作空间")); brand.append(brandText); aside.append(brand, node("p", "研究工作空间", "nav-caption"));
  const nav = node("nav"); nav.setAttribute("aria-label", "模型中心导航");
  for (const [id, text, path] of [["plans", "我的研究", ""], ["templates", "研究模板", "templates.html"], ["applications", "实施研究", "applications.html"], ["calendar", "采集日历", "calendar.html"]]) { const el = link(text, path, "portal-nav"); el.prepend(icon(id)); if (active === id) { el.classList.add("selected"); el.setAttribute("aria-current", "page"); } nav.append(el); }
  aside.append(nav); const foot = node("div", "", "portal-account"); foot.append(node("span", "研", "account-avatar")); mountBusinessAuthorization(foot, { request: api }); aside.append(foot);
  const body = node("div", "", "portal-body"), bar = node("header", "", "portal-topbar"); bar.append(node("span", "模型中心"), node("span", "研究与采集", "muted"));
  const main = node("main", "", "portal-content"); main.id = "portal-content"; main.tabIndex = -1;
  const heading = node("div", "", "portal-heading"), copy = node("div"); const label = node("p", "研究工作空间", "eyebrow"); const h1 = node("h1", title); h1.id = "study-name"; const sub = node("p", description, "muted"); sub.id = "study-period"; copy.append(label, h1, sub); const ctas = node("div", "", "actions"); ctas.append(...actions); heading.append(copy, ctas); main.append(heading); body.append(bar, main); root.append(skip, aside, body); return main;
}

export function emptyState(host, title, detail, action) { const box = node("div", "", "empty-state"); box.append(icon("plans"), node("h2", title), node("p", detail, "muted")); if (action) box.append(action); host.append(box); }

export function templateLibraryHost(parent) {
  const host = node("section", "", "panel"), status = node("p", "正在读取研究模板…", "muted"); status.id = "study-library-status"; status.setAttribute("role", "status");
  const retry = button("重新读取", () => {}); retry.id = "retry-study-library"; retry.hidden = true;
  const list = node("div", "", "study-template-list"); list.id = "study-template-list"; host.append(status, retry, list); parent.append(host); return host;
}

export async function openApplied(studyId, view = "calendar") {
  const result = await api(applicationsBase + "/studies/" + encodeURIComponent(studyId) + "/open?view=" + view, { method: "POST" });
  location.assign(applicationPath(result.viewer_path) + "#study=" + encodeURIComponent(result.study_id) + "&ticket=" + encodeURIComponent(result.ticket));
}

export async function allPlans() { const rows = []; let offset = 0; while (offset !== null) { const result = await api("/api/v1/workspace/research-plans?limit=100&offset=" + offset); rows.push(...result.items); offset = result.next_offset; } return rows; }
