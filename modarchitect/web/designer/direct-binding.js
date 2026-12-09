import { api, applicationsBase, button, cropNames, link, node, openApplied } from "./portal.js?v=applications1";
import { bindingEditor } from "./collection-bindings.js?v=v0528";
import { createErrorDialog } from "./feedback-dialog.js?v=binding-review1";
import { mountCollectionLocations } from "./collection-locations.js?v=v0528";
import { mountTaskPreview } from "./collection-task-preview.js?v=frequency1";
import { businessIdValue, parseBusinessJSON, stringifyBusinessJSON } from "./business-json.js?v=business-ids1";

const json = (value) => JSON.stringify(value, null, 2);

export async function mountDirectBinding(main, { designId, request = api, source, workspace, navigate = openApplied, storage = sessionStorage, renderMap, simulation = false }) {
  const plan = source.definition, reportError = createErrorDialog(main);
  main.append(node("p", simulation ? "本地模拟业务请求 · 接收业务地块种植周期和已有采样位置，校验后保存。" : "填写地块种植周期，按采集项绑定采样位置与人员，预览任务日历后确认实施。", simulation ? "notice warning" : "notice"));
  const layout = node("div", "", "apply-layout"), content = node("div"), summary = node("aside", "", "panel summary");
  summary.append(node("p", "本次实施的准确版本", "eyebrow"), node("h2", plan.name), node("p", source.version_name, "muted"), node("p", "研究作物：" + (cropNames.get(plan.crop_code) || plan.crop_code), "notice"));
  if (plan.crop_variety_no) summary.append(node("p", "此历史版本明确限定品种 " + plan.crop_variety_no + "，实际种植周期品种须与其一致。", "notice warning"));
  const settings = (plan.collection_plan || []).filter((row) => row.enabled !== false);
  const items = source.collection.categories.flatMap((row) => row.items).filter((item) => settings.some((setting) => setting.item_code === item.item_code && setting.item_version === item.item_version));
  if (plan.question) summary.append(node("h3", "研究问题"), node("p", plan.question, "muted"));
  const reportCodes = new Set((plan.report?.summaries || []).map((row) => row.variable_code));
  for (const [label, rows] of [["主要输出 Y", (plan.variables || []).filter((row) => row.role === "target")], ["模型输入 X", (plan.variables || []).filter((row) => row.role === "covariate" && !reportCodes.has(row.code))]]) {
    summary.append(node("h3", label), node("p", rows.map((row) => row.name + " · " + row.unit).join("、") || "见原方案", "muted"));
  }
  const methods = (source.inspection?.nodes || []).map((row) => row.method_name || row.name).filter(Boolean);
  if (methods.length) summary.append(node("h3", "计算方式"), node("p", methods.join("、"), "muted"));
  const materials = node("details", "", "implementation-materials"); materials.append(node("summary", "查看资料要求与最低数量"));
  for (const requirement of plan.collection_requirements || []) {
    const variable = plan.variables.find((row) => row.code === requirement.variable_code), box = node("div", "", "review-row");
    const scale = { point: "采样点或区域", plant: "采样位置内单株", quadrat: "采样位置内样方", field_season: "整地块种植季" }[requirement.unit_kind] || requirement.unit_kind;
    box.append(node("p", (variable?.name || requirement.variable_code) + " · " + (variable?.unit || "") + " · " + scale), node("p", "每单元至少 " + requirement.minimum_observations_per_unit + " 条，至少 " + requirement.minimum_independent_units + " 个独立单元", "muted")); materials.append(box);
  }
  for (const material of source.inspection?.materials || []) for (const input of material.sources || []) materials.append(node("p", input.source_name + "：" + (input.execution.available ? "来源通道已接通" : "来源通道待接通") + (input.data_available === true ? "；本次资料已取得" : "；本次资料仍需采集核验"), "muted"));
  summary.append(materials);
  summary.append(node("h3", "采集计划与资料"));
  if (plan.observation_windows) summary.append(node("p", "共享观察周期：" + plan.observation_windows.map((row) => row.start_month_day + " 至 " + (row.start_month_day > row.end_month_day ? "次年 " : "") + row.end_month_day).join("；"), "notice"));
  for (const item of settings) { const box = node("div", "", "review-row"), resolved = items.find((row) => row.item_code === item.item_code && row.item_version === item.item_version);
    const days = item.interval_days || plan.collection_timing?.manual_interval_days;
    const frequency = plan.collection_timing && resolved?.is_automatic ? "平台每日02:00获取前一日资料" : (item.frequency_mode === "event" ? "按明确事件日期" : days ? "每 " + days + " 天" : "按指标或事件规则") + (item.local_time ? " · " + item.local_time : "");
    box.append(node("div", resolved?.display_name || item.item_code), node("p", plan.observation_windows ? "沿用共享观察周期" : item.execution_window ? item.execution_window.start_date + " 至 " + item.execution_window.end_date : "执行范围未设置", "muted"), node("p", frequency, "muted"));
    if (resolved) box.append(node("p", resolved.indicators.map((row) => row.name + " · " + row.unit).join("、"), "muted"), node("p", resolved.requires_sampling_points ? "逐项指定采样点或区域" : "整地块资料", "muted"));
    if (item.growth_stages) box.append(node("p", item.growth_stages.mode === "all" ? "全生长周期" : "按源计划限定 " + (item.growth_stages.stage_codes || []).length + " 个生育阶段", "muted"));
    summary.append(box); }
  summary.append(node("p", "执行范围、频率和生育阶段沿用此计划，在实施时不能另设。", "notice"), link("查看或修改原方案", "create.html?study=" + designId, "text-action"));
  const pending = items.filter((item) => item.indicators?.some((row) => row.planning_status !== "selectable"));
  if (pending.length) summary.append(node("p", simulation ? "正式目录仍待审核。本地仅对已登记工程映射提供模拟预览和演练，未登记或变化的映射仍阻断。" : "部分采集字段映射尚未通过正式审核，预检通过后才能下达任务。", "notice warning"));
  layout.append(content, summary); main.append(layout);
  const panel = node("section", "", "panel"), form = node("form"), controls = node("fieldset"); controls.className = "business-fields"; controls.style.border = "0"; controls.style.padding = "0";
  const quickActions = node("div", "", "actions");
  panel.append(node("h2", "绑定研究对象"), node("p", "填写业务方传入的信息。地块采用完整 geometry；各采集项分别接入业务端已有的采样点或区域。", "muted"), quickActions); content.append(panel); panel.append(form); form.append(controls);
  const defaults = source.implementation_defaults;
  const fields = {}, grid = node("div", "", "form-grid"), seasonGrid = node("div", "", "form-grid field-season-grid"), initial = { ...plan.business_context, ...defaults };
  seasonGrid.dataset.fieldSeason = "";
  for (const [code, label, type] of [["name", "实施名称", "text"], ["provider_name", "业务来源", "text"], ["company_id", "企业 ID", "business-id"], ["entity_id", "实体 ID", "business-id"], ["entity_info_id", "实体信息 ID", "business-id"], ["site_id", "地块业务 ID", "business-id"], ["crop_variety_no", "作物品种编号", "text"], ["sowing_date", "播种日期", "date"], ["harvest_date", "预计或实际收获日期（选填）", "date"]]) {
    const wrap = node("label", label, "field"), field = node("input"); field.type = type === "business-id" ? "text" : type; field.name = code; field.required = code !== "harvest_date";
    field.value = initial[code] == null ? "" : type === "business-id" ? businessIdValue(code, initial[code]) : initial[code];
    if (type === "business-id") { field.inputMode = "numeric"; field.maxLength = 19; field.pattern = code === "company_id" ? "[1-9][0-9]{0,18}" : "0|[1-9][0-9]{0,18}"; }
    if (type === "text") field.maxLength = code === "crop_variety_no" ? 64 : 128;
    if (code === "crop_variety_no") field.pattern = "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,63}";
    wrap.append(field, node("small", code === "harvest_date" ? "harvest_date · 留空按品种种植周期+播种日自动推算" : code, "muted")); (["site_id", "crop_variety_no", "sowing_date", "harvest_date"].includes(code) ? seasonGrid : grid).append(wrap); fields[code] = field;
  }
  controls.append(node("h3", "业务基础信息"), grid, node("h3", "地块种植周期"), seasonGrid, node("p", "地块、品种、播种日期来自业务端同一种植周期；预计或实际收获日期可留空，系统将按作物品种种植周期与播种日期自动推算，再与研究观察周期匹配。", "muted"));
  const geometryLabel = node("label", "地块边界 · GeoJSON geometry", "field"), geometry = node("textarea"); geometry.name = "geometry"; geometry.rows = 6; geometry.required = true; geometryLabel.append(geometry);
  controls.append(node("h3", "地块与采样位置"), geometryLabel);
  const locations = mountCollectionLocations(controls, items, { settings }), map = node("div"); let busy = false;
  if (defaults) {
    geometry.value = json(defaults.geometry); locations.setValue(defaults);
    panel.insertBefore(node("p", "已填入统一默认值，可修改地块、种植周期与采集点，并补充采集人员。", "notice"), form);
  }
  const run = async (action) => { if (busy) return; busy = true; main.setAttribute("aria-busy", "true"); try { await action(); } catch (exc) { reportError(exc); } finally { busy = false; main.setAttribute("aria-busy", "false"); } };
  const readLocations = () => {
    const boundary = JSON.parse(geometry.value), selected = locations.value();
    map.replaceChildren(renderMap({ field_name: fields.name.value || "本次地块", geometry: boundary, sampling_geometries: Object.fromEntries(selected.sampling_points.map((row) => [row.point_ref, row.geometry])) }));
  };
  const locationActions = node("div", "", "actions"); locationActions.append(button("预览地块与已绑定位置", () => run(readLocations)), button("填入模拟业务请求", () => {
    const start = settings.map((row) => row.execution_window?.start_date).filter(Boolean).sort()[0] || defaults?.sowing_date || "", end = settings.map((row) => row.execution_window?.end_date).filter(Boolean).sort().at(-1) || defaults?.harvest_date || "";
    const values = { name: "模拟地块研究", provider_name: "local_simulation", company_id: 1, site_id: 101, entity_id: 201, entity_info_id: 301, crop_variety_no: plan.crop_variety_no || "sim-" + plan.crop_code, sowing_date: start, harvest_date: end && start === end ? new Date(Date.parse(end) + 86400000).toISOString().slice(0, 10) : end };
    for (const [key, value] of Object.entries(values)) fields[key].value = value;
    geometry.value = json({ type: "Polygon", coordinates: [[[116, 39], [116.01, 39], [116.01, 39.01], [116, 39.01], [116, 39]]] });
    locations.setExample(); map.replaceChildren();
  })); if (simulation) quickActions.append(locationActions.lastChild); else locationActions.lastChild.remove(); controls.append(locationActions, map);
  const next = node("button", "继续预览采集任务", "button primary"); next.type = "submit"; controls.append(next);
  const pendingKey = "sono.direct-application." + workspace + "." + source.design_version_id;
  async function submitPayload(payload, key) {
    const result = await request(applicationsBase + "/plans/" + designId + "/activate", { method: "POST", body: payload, key }); storage.removeItem(pendingKey); content.replaceChildren(); const done = node("section", "", "panel"); done.append(node("h2", "研究已实施，采集任务已生成"), node("p", "本次业务信息和几何已保存，共 " + result.application.settings_json.occurrence_count + " 项日历安排。", "notice"), button("进入采集日历", () => run(() => navigate(result.study.study_id, "calendar")), "button primary"), link("查看实施研究", "applications.html")); content.append(done);
  }
  const pendingRequest = storage.getItem(pendingKey);
  if (pendingRequest) { controls.disabled = true; const saved = parseBusinessJSON(pendingRequest); content.prepend(button("按原请求回读 / 重试", () => run(() => submitPayload(saved.payload, saved.key)), "button primary")); }
  form.addEventListener("submit", (event) => { event.preventDefault(); run(async () => {
    if (!form.reportValidity()) return;
    const rawFields = {};
    for (const [key, field] of Object.entries(fields)) {
      const text = field.value.trim();
      if (key === "harvest_date" && !text) continue;
      rawFields[key] = field.inputMode === "numeric" ? businessIdValue(key, text) : text;
    }
    const study = { design_id: designId, design_version_id: source.design_version_id, ...rawFields, geometry: JSON.parse(geometry.value), ...locations.value() };
    const required = await request(applicationsBase + "/plans/" + designId + "/preview", { method: "POST", body: study }); panel.hidden = true;
    study.design_version_id = required.design_version_id || source.design_version_id;
    const confirm = node("section", "", "panel binding-section"), heading = node("h2", "核对采集安排"), hint = node("p", "位置、品种与人员已沿用前一步。仅在有独立子样或事件采集时补充，确认日历后才下达。", "notice");
    confirm.append(heading, hint);
    if (required.harvest_date_derivation) {
      const d = required.harvest_date_derivation;
      confirm.append(node("p", "未填写收获日期，已按品种参考种植周期（" + d.cycle_days + " 天）与播种日期（" + d.sowing_date + "）自动推算预计收获日期为 " + d.derived_harvest_date + "，与研究观察周期匹配为 " + required.observation_start + " 至 " + required.observation_end + "。", "notice"));
    }
    confirm.append(button("返回修改研究对象", () => { confirm.remove(); panel.hidden = false; next.focus(); }));
    const showPreview = async (collection) => {
      const payload = { study, collection }, url = applicationsBase + "/plans/" + designId + "/collection-preview";
      const preview = await request(url, { method: "POST", body: payload });
      const view = await mountTaskPreview(confirm, { data: preview, payload, request, url, editHref: "create.html?study=" + encodeURIComponent(designId) + "#sampling", onBack() { view.remove(); editor.form.hidden = false; heading.hidden = hint.hidden = false; heading.focus(); }, onConfirm: (checksum) => run(async () => {
        const confirmed = { ...payload, preview_sha256: checksum }, previous = storage.getItem(pendingKey), saved = previous ? parseBusinessJSON(previous) : null;
        if (saved && JSON.stringify(saved.payload) !== JSON.stringify(confirmed)) throw Error("上次下达结果尚未确认，请恢复原设置后重试。");
        const key = saved?.key || crypto.randomUUID(); storage.setItem(pendingKey, stringifyBusinessJSON({ payload: confirmed, key }));
        try { await submitPayload(confirmed, key); } catch (exc) { if (exc.status && exc.status < 500) storage.removeItem(pendingKey); throw exc; }
      }) }); editor.form.hidden = true; heading.hidden = hint.hidden = true;
    };
    const editor = bindingEditor(required, plan.purpose, (collection) => run(() => showPreview(collection)), { submitLabel: "生成采集任务预览", onError: reportError });
    heading.tabIndex = -1; confirm.append(editor.form); content.append(confirm);
    heading.focus({ preventScroll: true });
    if (!editor.needsInput) await showPreview(editor.value());
    else { heading.focus({ preventScroll: true }); confirm.scrollIntoView?.({ block: "start" }); }
  }); });
  return { form, panel };
}
