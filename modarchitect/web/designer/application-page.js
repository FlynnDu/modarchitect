import { api, applicationsBase, button, cropNames, emptyState, href, link, node, openApplied, session, shell } from "./portal.js?v=applications1";
import { bindingForm } from "./collection-bindings.js?v=binding-review1";
import { mountDirectBinding } from "./direct-binding.js?v=static-training1";
import { createErrorDialog } from "./feedback-dialog.js?v=binding-review1";
import { parseBusinessJSON, stringifyBusinessJSON } from "./business-json.js?v=business-ids1";

function input(parent, label, type, value = "", options = {}) {
  const wrap = node("label", label, "field"), field = node("input"); field.type = type; field.required = true; field.value = value;
  for (const [key, val] of Object.entries(options)) field.setAttribute(key, String(val)); wrap.append(field); parent.append(wrap); return field;
}

export function fieldMap(field) {
  const polygons = field.geometry.type === "MultiPolygon" ? field.geometry.coordinates : [field.geometry.coordinates];
  const boundary = polygons.flatMap((polygon) => polygon[0]), xs = boundary.map((p) => p[0]), ys = boundary.map((p) => p[1]);
  const left = Math.min(...xs), bottom = Math.min(...ys), width = Math.max(...xs) - left || 1, height = Math.max(...ys) - bottom || 1;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); svg.setAttribute("viewBox", "0 0 320 100"); svg.classList.add("selection-map"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", field.field_name + "的实际地块边界及采样区域示意");
  const xy = (p) => [20 + (p[0] - left) / width * 280, 90 - (p[1] - bottom) / height * 80];
  const polygon = (rings, fill, stroke) => { const el = document.createElementNS(svg.namespaceURI, "path"); el.setAttribute("d", rings.map((ring) => ring.map((p, index) => (index ? "L" : "M") + xy(p).join(",")).join(" ") + " Z").join(" ")); el.setAttribute("fill-rule", "evenodd"); el.setAttribute("fill", fill); el.setAttribute("stroke", stroke); el.setAttribute("stroke-width", "1.5"); svg.append(el); };
  for (const rings of polygons) polygon(rings, "#eaf4e7", "#92b389");
  for (const geometry of Object.values(field.sampling_geometries || {})) {
    if (geometry.type === "Polygon") polygon(geometry.coordinates, "#8fbc9d88", "#247b55");
    else if (geometry.type === "Point") { const dot = document.createElementNS(svg.namespaceURI, "circle"), [x, y] = xy(geometry.coordinates); dot.setAttribute("cx", x); dot.setAttribute("cy", y); dot.setAttribute("r", "3"); dot.setAttribute("fill", "#247b55"); svg.append(dot); }
  }
  return svg;
}

export async function mountApplication(main, { designId, request = api, access, source, workspace, navigate = openApplied, storage = sessionStorage }) {
  if (["local_simulation", "workspace_direct", "business_direct"].includes(access.mode)) return mountDirectBinding(main, { designId, request, source, workspace, navigate, storage, renderMap: fieldMap, simulation: access.mode === "local_simulation" });
  const plan = source.definition, reportError = createErrorDialog(main);
  const steps = node("ol", "", "stepbar"); ["绑定研究对象", "确认采集与下达"].forEach((text, index) => { const li = node("li"); li.append(node("span", String(index + 1)), document.createTextNode(text)); if (!index) { li.className = "current"; li.setAttribute("aria-current", "step"); } steps.append(li); }); main.append(steps);
  if (!access.authorized) main.append(node("p", "尚未获得业务端实施授权。可核对本方案的版本与计划；接通企业、地块和采样区域授权后才能下达任务。", "notice warning"));
  else if (access.evidence_kind === "engineering_simulation") main.append(node("p", "隔离工程模拟 · 当前企业、地块和采集资料为测试数据，不属于正式业务任务。", "notice warning"));
  const layout = node("div", "", "apply-layout"), content = node("div"), summary = node("aside", "", "panel summary"); summary.append(node("p", "本次采用的正式版本", "eyebrow"), node("h2", plan.name));
  const dl = node("dl"); for (const [label, value] of [["方案版本", source.version_name], ["作物类型", cropNames.get(plan.crop_code) || plan.crop_code], ["主要输出", plan.variables.filter((row) => row.role === "target").map((row) => row.name + " · " + row.unit).join("、")], ["观测范围", source.requires_sampling_points ? "地块内指定采样区域" : "整地块"]]) dl.append(node("dt", label), node("dd", value)); summary.append(dl, link("查看原方案", "create.html?study=" + designId, "text-action")); layout.append(content, summary); main.append(layout);
  const issues = [];
  for (const item of source.collection.categories.flatMap((category) => category.items)) {
    const setting = plan.collection_plan?.find((row) => row.item_code === item.item_code);
    if (setting?.enabled === false) continue;
    if (!item.is_automatic && item.indicators.some((row) => row.planning_status !== "selectable")) issues.push(item.display_name + "：部分采集字段映射尚未通过审核。");
    if (item.is_automatic && !(setting?.interval_days || plan.collection_requirements.find((row) => item.indicators.some((indicator) => indicator.code === row.variable_code))?.interval_days)) issues.push(item.display_name + "：尚未设置固定采集间隔。");
  }
  for (const unresolved of source.collection.unresolved) issues.push("指标映射待绑定：" + unresolved.key);
  if (issues.length) { const notice = node("div", "", "notice warning"); notice.append(node("strong", "下达前需要处理")); const list = node("ul"); issues.forEach((text) => list.append(node("li", text))); notice.append(list, link("回到原方案处理", "create.html?study=" + designId, "text-action")); content.append(notice); }
  const panel = node("section", "", "panel"), heading = node("div", "", "panel-title"); heading.append(node("h2", "绑定研究对象"), node("span", "1 / 2", "muted")); panel.append(heading, node("p", "选择本次研究要在哪些地块、哪些具体位置执行。实际边界和采样单元以业务端授权结果为准。", "muted")); content.append(panel);
  const form = node("form"), controls = node("fieldset"); controls.style.border = "0"; controls.style.padding = "0"; controls.style.margin = "20px 0 0"; controls.disabled = !access.authorized;
  const windows = (plan.collection_plan || []).filter((row) => row.enabled !== false).map((row) => row.execution_window).filter(Boolean);
  const first = windows.map((row) => row.start_date).sort()[0] || "", last = windows.map((row) => row.end_date).sort().at(-1) || "";
  const grid = node("div", "", "form-grid"), seasonStart = input(grid, "种植季开始", "date", access.selection?.season_start || first), seasonEnd = input(grid, "种植季结束", "date", access.selection?.season_end || last), start = input(grid, "本次研究执行开始", "date", first), end = input(grid, "本次研究执行结束", "date", last); start.id = "application-start"; end.id = "application-end"; controls.append(grid);
  const region = node("details"); region.open = !access.selection; region.append(node("summary", "地块检索区域"), node("p", "用于查找已授权地块，实际执行采用所选地块的完整边界。坐标为经纬度。", "muted")); const coords = node("div", "", "form-grid"), ring = access.selection?.geometry?.coordinates?.[0] || [];
  const bounds = ring.length ? [Math.min(...ring.map((p) => p[0])), Math.min(...ring.map((p) => p[1])), Math.max(...ring.map((p) => p[0])), Math.max(...ring.map((p) => p[1]))] : ["", "", "", ""];
  const box = ["最小经度", "最小纬度", "最大经度", "最大纬度"].map((name, index) => input(coords, name, "number", bounds[index], { min: index % 2 ? -90 : -180, max: index % 2 ? 90 : 180, step: "any" })); region.append(coords); controls.append(region);
  const candidates = node("div"), selection = new Map(); let resolvedQuery = null, busy = false;
  const run = async (action) => { if (busy) return; busy = true; main.setAttribute("aria-busy", "true"); try { await action(); } catch (exc) { reportError(exc); } finally { busy = false; main.setAttribute("aria-busy", "false"); } };
  const search = button("读取授权地块", () => { if (form.reportValidity()) run(loadFields); }); controls.append(node("div", "", "actions")); controls.lastChild.append(search); controls.append(candidates);
  const next = node("button", "继续确认采集计划", "button primary"); next.type = "submit"; next.disabled = !access.authorized; const actions = node("div", "", "actions"); actions.append(next, link("返回我的研究", "")); controls.append(actions); form.append(controls); panel.append(form);
  const queryBody = () => { const [x0, y0, x1, y1] = box.map((input) => Number(input.value)); if (!(x0 < x1 && y0 < y1)) throw Error("检索区域的最大经纬度应大于最小经纬度。"); return { geometry: { type: "Polygon", coordinates: [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]] }, crop_code: plan.crop_code, season_start: seasonStart.value, season_end: seasonEnd.value }; };
  async function loadFields() {
    const query = queryBody(); const result = await request(applicationsBase + "/plans/" + designId + "/field-selections", { method: "POST", body: query }); resolvedQuery = JSON.stringify(query); selection.clear(); candidates.replaceChildren();
    if (!result.candidates.length) { emptyState(candidates, "没有匹配的授权地块", "核对作物、种植季与检索区域，或由业务端补齐地块实施授权。"); return; }
    for (const field of result.candidates) {
      const unit = field.context.units[0], card = node("section", "", "selection-card"), label = node("label", "", "selection-title"), check = node("input"); check.type = "checkbox"; label.append(check, document.createTextNode(field.field_name)); card.append(label, node("p", "种植季 · " + field.context.season_start + " 至 " + field.context.season_end, "muted"), fieldMap(field)); const units = node("div", "", "units"), points = new Set();
      for (const point of field.context.units.slice(1)) { const option = node("label", "", "unit-option"), pick = node("input"); pick.type = "checkbox"; pick.disabled = true; pick.addEventListener("change", () => { if (pick.checked) points.add(point.unit_ref); else points.delete(point.unit_ref); }); option.append(pick, document.createTextNode(point.unit_ref)); units.append(option); }
      if (source.requires_sampling_points) card.append(node("p", "请明确选择本次需要采样的区域，至少一处。", "muted"), units);
      check.addEventListener("change", () => { card.classList.toggle("active", check.checked); for (const pick of units.querySelectorAll("input")) { pick.disabled = !check.checked; if (!check.checked) pick.checked = false; } points.clear(); if (check.checked) selection.set(unit.field_ref, { field, points }); else selection.delete(unit.field_ref); }); candidates.append(card);
    }
  }
  const pendingKey = "sono.application." + workspace + "." + source.design_version_id;
  async function submitPayload(payload, key) {
    const result = await request(applicationsBase + "/plans/" + designId + "/activate", { method: "POST", body: payload, key }); storage.removeItem(pendingKey); content.replaceChildren(); const done = node("section", "", "panel"); done.append(node("span", "已下达", "badge success"), node("h2", "研究已实施，采集任务已生成"), node("p", "已绑定 " + result.study.objects.length + " 块地、" + result.study.sampling_points.length + " 个采样区域，共 " + result.application.settings_json.occurrence_count + " 项日历安排。", "notice")); const ctas = node("div", "", "actions"); ctas.append(button("进入采集日历", () => run(() => navigate(result.study.study_id, "calendar")), "button primary"), link("查看实施研究", "applications.html")); done.append(ctas); content.append(done); steps.children[1].classList.add("current");
  }
  const pending = storage.getItem(pendingKey);
  if (pending) { controls.disabled = true; const saved = parseBusinessJSON(pending), notice = node("div", "", "notice warning"); notice.append(node("strong", "上次下达结果尚未确认"), node("p", "保持原请求回读或重试，避免重复创建研究。"), button("按原请求回读 / 重试", () => run(() => submitPayload(saved.payload, saved.key)), "button primary"), link("查看实施研究", "applications.html")); content.prepend(notice); }
  form.addEventListener("submit", (event) => { event.preventDefault(); run(async () => {
    if (!selection.size) throw Error("请选择至少一块实际地块。");
    if (resolvedQuery !== JSON.stringify(queryBody())) throw Error("检索条件已变化，请重新读取授权地块。");
    if (source.requires_sampling_points && [...selection.values()].some((row) => !row.points.size)) throw Error("请为每块地选择至少一个具体采样区域。");
    const study = { design_version_id: source.design_version_id, observation_start: start.value, observation_end: end.value, fields: { selection: queryBody(), field_refs: [...selection.keys()] }, point_refs: [...selection.values()].flatMap((row) => [...row.points]) };
    const required = await request(applicationsBase + "/plans/" + designId + "/preview", { method: "POST", body: study });
    panel.hidden = true; const confirm = node("section", "", "panel binding-section"), title = node("div", "", "panel-title"); title.append(node("h2", "确认采集与下达"), node("span", "2 / 2", "muted")); confirm.append(title, node("p", "计划、日期与采样区域已核对。品种来自业务端确认；负责人从已授权人员中选择。", "muted"));
    const back = button("返回修改研究对象", () => { confirm.remove(); panel.hidden = false; steps.children[0].classList.add("current"); steps.children[1].classList.remove("current"); }); confirm.append(back);
    confirm.append(bindingForm(required, plan.purpose, (collection) => run(async () => {
      const payload = { study, collection }, previous = storage.getItem(pendingKey), saved = previous ? parseBusinessJSON(previous) : null;
      if (saved && JSON.stringify(saved.payload) !== JSON.stringify(payload)) throw Error("上次下达结果尚未确认，请恢复原采集设置后重试，或从实施研究查看结果。");
      const key = saved?.key || crypto.randomUUID(); storage.setItem(pendingKey, stringifyBusinessJSON({ payload, key }));
      try { await submitPayload(payload, key); } catch (exc) { if (exc.status && exc.status < 500) storage.removeItem(pendingKey); throw exc; }
    }), { submitLabel: "确认下达采集任务", onError: reportError }));
    content.append(confirm); steps.children[0].classList.remove("current"); steps.children[1].classList.add("current"); confirm.scrollIntoView?.({ behavior: "smooth", block: "start" });
  }); });
  return { form, panel };
}

async function start() {
  const params = new URLSearchParams(location.search), fragment = new URLSearchParams(location.hash.slice(1)), ticket = fragment.get("application_ticket"), designId = params.get("design");
  if (ticket) history.replaceState(null, "", location.pathname + location.search);
  const main = shell({ title: "实施研究", description: "将发布版本绑定到实际研究对象，确认后统一生成采集任务。", active: "applications", actions: [link("返回我的研究", "")] }), reportError = createErrorDialog(main);
  try { const current = await session(); if (ticket) await api(applicationsBase + "/access", { method: "POST", body: { ticket } }); if (!designId || !/^[a-f0-9-]{36}$/i.test(designId)) { emptyState(main, "选择一份已发布的研究方案", "在方案列表中点击“实施研究”，核对准确版本后开始。", link("选择我的研究", "", "button primary")); return; }
    const [source, access, crops] = await Promise.all([api(applicationsBase + "/plans/" + designId), api(applicationsBase + "/access"), api("/api/v1/model-center/crop-types")]); for (const crop of crops.items) cropNames.set(crop.crop_code, crop.name); await mountApplication(main, { designId, source, access, workspace: current.workspace });
  } catch (exc) { reportError(exc); main.append(link("返回原方案", "create.html?study=" + encodeURIComponent(designId || ""))); }
}
if (typeof document !== "undefined" && document.getElementById("portal-root") && document.body.dataset.page === "apply") start();
