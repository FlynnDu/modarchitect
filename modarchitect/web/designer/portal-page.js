import { api, applicationsBase, allPlans, button, cropNames, dateText, emptyState, href, icon, link, node, openApplied, session, shell, showError, templateLibraryHost } from "./portal.js?v=applications1";
import { mountStudyLibrary, templateRelationships } from "./study-library.js?v=flow-contracts1";

export function renderPlanList(host, plans, { pageSize = 20 } = {}) {
  host.replaceChildren(); let page = 0;
  const stats = node("div", "", "stats");
  for (const [label, count, type] of [["全部研究方案", plans.length, "plans"], ["已发布方案", plans.filter((row) => row.draft_state === "published").length, "applications"], ["正在编辑", plans.filter((row) => row.draft_state !== "published").length, "templates"]]) { const card = node("div", "", "stat"), value = node("div"); value.append(node("strong", String(count)), node("small", label)); card.append(icon(type), value); stats.append(card); } host.append(stats);
  const panel = node("section", "", "panel table-panel"), filters = node("div", "", "filterbar");
  const searchLabel = node("label", "搜索研究方案", "field search"), search = node("input"); search.type = "search"; search.placeholder = "搜索方案名称或负责人"; searchLabel.append(search);
  const statusLabel = node("label", "发布状态", "field"), status = node("select"); for (const [value, label] of [["", "全部状态"], ["published", "已发布"], ["draft", "草稿"]]) { const option = node("option", label); option.value = value; status.append(option); } statusLabel.append(status);
  const cropLabel = node("label", "作物类型", "field"), crop = node("select"), all = node("option", "全部作物"); all.value = ""; crop.append(all); for (const code of [...new Set(plans.map((row) => row.crop_code).filter(Boolean))].sort()) { const option = node("option", cropNames.get(code) || code); option.value = code; crop.append(option); } cropLabel.append(crop);
  filters.append(searchLabel, statusLabel, cropLabel); const content = node("div", "", "table-scroll"), footer = node("div", "", "pagination"); panel.append(filters, content, footer); host.append(panel);
  const draw = () => {
    const query = search.value.trim().toLocaleLowerCase(); const rows = plans.filter((row) => (!query || [row.name, row.responsible_user_id, row.version_name].some((value) => (value || "").toLocaleLowerCase().includes(query))) && (!status.value || row.draft_state === status.value) && (!crop.value || row.crop_code === crop.value));
    page = Math.max(0, Math.min(page, Math.ceil(rows.length / pageSize) - 1)); content.replaceChildren(); footer.replaceChildren();
    if (!rows.length) emptyState(content, plans.length ? "没有找到符合条件的方案" : "开始你的第一项研究", plans.length ? "调整关键词或筛选条件后再试。" : "选择研究模板，配置指标、方法和采样计划，再保存为自己的方案。", plans.length ? null : link("选择研究模板", "templates.html", "button primary"));
    else { const table = node("table"), head = node("thead"), line = node("tr"); ["研究方案", "作物", "状态", "方案版本", "最近更新", "操作"].forEach((text) => line.append(node("th", text))); head.append(line); table.append(head); const body = node("tbody");
      for (const row of rows.slice(page * pageSize, (page + 1) * pageSize)) {
        const tr = node("tr"), title = node("td"), name = link(row.name, "create.html?study=" + encodeURIComponent(row.design_id), "plan-name"); title.append(name, node("p", row.question || "尚未填写研究问题", "plan-question"));
        const state = node("td"), published = row.draft_state === "published"; state.append(node("span", published ? "已发布" : "草稿", "badge " + (published ? "published" : "draft")));
        const actions = node("td"), group = node("div", "", "actions"); group.append(link(published ? "查看方案" : "继续编辑", "create.html?study=" + encodeURIComponent(row.design_id), "text-action"));
        if (row.published_version_id) group.append(link(published ? "实施研究" : "实施正式版", "apply.html?design=" + encodeURIComponent(row.design_id), "button small primary"));
        actions.append(group); const date = node("td", dateText(row.updated_at)); date.style.whiteSpace = "nowrap"; tr.append(title, node("td", cropNames.get(row.crop_code) || row.crop_code || "未选择"), state, node("td", row.version_name || "未命名版本"), date, actions); body.append(tr);
      } table.append(body); content.append(table);
    }
    const count = node("span", "共 " + rows.length + " 个方案 · 每页 " + pageSize + " 条"); count.setAttribute("role", "status"); const nav = node("div", "", "actions"), previous = button("上一页", () => { page--; draw(); }, "button small"), next = button("下一页", () => { page++; draw(); }, "button small"); previous.disabled = page === 0; next.disabled = (page + 1) * pageSize >= rows.length; nav.append(previous, node("span", (rows.length ? page + 1 : 0) + " / " + Math.ceil(rows.length / pageSize)), next); footer.append(count, nav);
  };
  for (const input of [search, status, crop]) input.addEventListener(input === search ? "input" : "change", () => { page = 0; draw(); }); draw();
}

export async function applicationPicker(host, { view = "applications" } = {}) {
  const error = node("div"); error.hidden = true; host.append(error);
  const access = await api(applicationsBase + "/access");
  if (!access.authorized) { emptyState(host, "等待业务端授权", "从业务系统进入后，可查看已实施的研究及其地块、采样区域和采集日历。个人方案仍保存在研究方案列表。", link("查看我的研究", "", "button primary")); return; }
  if (access.evidence_kind === "engineering_simulation") host.append(node("p", "隔离工程模拟环境 · 企业、田间与外部来源使用测试数据", "notice warning"));
  const { items, has_more: more } = await api(applicationsBase);
  if (!items.length) { emptyState(host, "还没有实施研究", "从已发布的研究方案出发，绑定实际地块与采样区域，再确认下达采集任务。", link("选择我的研究", "", "button primary")); return; }
  const panel = node("section", "", "panel table-panel"), scroll = node("div", "", "table-scroll"), table = node("table"), head = node("tr"); ["实施研究", "研究时间", "绑定对象", "采集状态", "操作"].forEach((text) => head.append(node("th", text))); table.append(head);
  for (const row of items) { const tr = node("tr"), title = node("td"); title.append(node("strong", row.name), node("p", row.version_name, "plan-question")); const scope = node("td", row.objects.length + " 块地 · " + row.sampling_points.length + " 个采样区域"), state = node("td"); state.append(node("span", row.application_status ? "已下达" : "待确认下达", "badge " + (row.application_status ? "success" : "warning"))); const actions = node("td"), group = node("div", "", "actions");
    const open = async (target) => { try { await openApplied(row.study_id, target); } catch (exc) { showError(error, exc); } };
    group.append(button("采集日历", () => open("calendar"), view === "calendar" ? "button primary small" : "button small"), button("训练详情", () => open("training"), view === "training" ? "button primary small" : "button small")); actions.append(group); tr.append(title, node("td", row.observation_start + " 至 " + row.observation_end), scope, state, actions); table.append(tr);
  } scroll.append(table); panel.append(scroll); host.append(panel); if (more) host.append(node("p", "当前显示最近200个实施实例，请通过业务端查询更早记录。", "notice"));
}

async function templatePage(main) {
  templateLibraryHost(main);
  let inputRequest;
  const inputs = () => inputRequest ??= api("/api/v1/model-center/research-inputs").catch((error) => { inputRequest = null; throw error; });
  await mountStudyLibrary({ getRelationships: async (template) => { const [exact, catalog] = await Promise.all([api("/api/v1/workspace/study-templates/" + template.id + "?sha256=" + template.sha256), inputs()]); return templateRelationships(exact.definition, exact.inspection, catalog); },
    openTemplate: async (id, adopt) => {
      if (adopt) { location.assign(href("create.html?template=" + encodeURIComponent(id))); return; }
      const exact = await api("/api/v1/workspace/study-templates/" + encodeURIComponent(id)), dialog = node("dialog", "", "template-preview"); const definition = exact.definition; dialog.append(node("p", "研究模板", "eyebrow"), node("h2", exact.title), node("p", definition.question || "", "notice"));
      for (const [label, variables] of [["模型输入 X", definition.variables.filter((row) => row.role === "covariate")], ["主要输出", definition.variables.filter((row) => row.role === "target")]]) { dialog.append(node("h3", label), node("p", variables.map((row) => row.name + " · " + row.unit).join("、"), "muted")); }
      const actions = node("div", "", "actions"); actions.append(link("采用并配置", "create.html?template=" + encodeURIComponent(id), "button primary"), button("返回模板目录", () => dialog.close())); dialog.append(actions); dialog.addEventListener("close", () => dialog.remove()); document.body.append(dialog); dialog.showModal();
    } });
}

async function start() {
  const page = document.body.dataset.page;
  if (page === "plans" && (["study", "template", "research", "example"].some((key) => new URLSearchParams(location.search).has(key)) || /^#(?:configure|review|sampling|initialize)/.test(location.hash))) { location.replace(href("create.html") + location.search + location.hash); return; }
  const title = { plans: "我的研究", templates: "研究模板", applications: "实施研究" }[page];
  const main = shell({ title, description: { plans: "管理自己的研究方案，从配置走向实际研究。", templates: "从研究问题出发，选择适合作物、资料和计算方式的模板。", applications: "查看已绑定地块和采样区域的研究实例。" }[page], active: page, actions: page === "plans" ? [link("＋ 新建研究", "templates.html", "button primary")] : [link("返回我的研究", "")] });
  const error = node("div"); error.hidden = true; main.append(error);
  try { if (page === "templates") { await templatePage(main); return; } await session(); if (page === "plans") { const crops = await api("/api/v1/model-center/crop-types"); for (const row of crops.items) cropNames.set(row.crop_code, row.name); const list = node("div"); main.append(list); renderPlanList(list, await allPlans()); } else await applicationPicker(main); }
  catch (exc) { showError(error, exc); main.append(button("重新读取", () => location.reload())); }
}
if (typeof document !== "undefined" && document.getElementById("portal-root") && ["plans", "templates", "applications"].includes(document.body.dataset.page)) start();
