import { button, node } from "./portal.js?v=applications1";

const same = (a, b) => {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object" || Array.isArray(a) !== Array.isArray(b)) return false;
  return Object.keys(a).length === Object.keys(b).length && Object.keys(a).every((key) => Object.hasOwn(b, key) && same(a[key], b[key]));
};

export function mountCollectionLocations(host, items, { settings = [] } = {}) {
  const root = node("section", "", "collection-locations"), groups = new Map(); let sequence = 0;
  root.append(node("h3", "采样位置（点或区域）与人员"), node("p", "在各采集项下接入业务端已有的采样位置编号与 GeoJSON（支持 Point 或 Polygon；不同编号不可重合或重叠），不在本系统创建业务采样点。人员默认沿用计划，可为本次实施更换。", "muted"));
  for (const item of items) {
    const setting = settings.find((row) => row.item_code === item.item_code && row.item_version === item.item_version);
    const card = node("section", "", "item-location-card"), title = node("div", "", "panel-title"); card.dataset.collectionItem = item.item_code;
    title.append(node("h3", item.display_name), node("span", item.is_automatic ? "平台自动（整地块）" : item.requires_sampling_points ? "逐位置指定人员" : "整地块人工", "badge"));
    card.append(title, node("p", item.indicators.map((row) => row.name + " · " + row.unit).join("、"), "muted"));
    const group = { item, setting, card, rows: [] }; groups.set(item, group);
    if (item.is_automatic) card.append(node("p", "按整地块边界自动拉取，建模时自动关联至地块内全部采样单元，无需指定人工采集人员。", "notice"));
    else if (item.requires_sampling_points) {
      const status = node("p", "请添加至少一个业务采样位置（点或区域）", "location-required missing"), rows = node("div");
      status.setAttribute("role", "status"); group.status = status; group.host = rows;
      group.add = button("添加采集点", () => addRow(group));
      card.append(status, rows, group.add);
    } else {
      card.append(node("p", "使用本次地块 geometry。", "notice"));
      group.collector = collectorField(card, setting);
    }
    root.append(card);
  }
  host.append(root);

  function inputField(host, label, name, value = "") {
    const wrap = node("label", label, "field"), input = node("input"); input.type = "text"; input.name = name; input.value = value; input.required = true; input.maxLength = 128; wrap.append(input); host.append(wrap); return input;
  }

  function collectorField(host, setting, value = null) {
    const input = inputField(host, "采集人员编号", "collector_ref", value ?? setting?.collector_ref ?? "");
    input.placeholder = setting?.collector_ref ? "默认计划人员，可修改" : "填写业务端实际人员编号";
    const choices = [...new Set(settings.map((row) => row.collector_ref).filter(Boolean))];
    if (choices.length) {
      const list = node("datalist"); list.id = "collector-options-" + (++sequence);
      for (const ref of choices) { const option = node("option", ref); option.value = ref; list.append(option); }
      host.append(list); input.setAttribute("list", list.id);
    }
    return input;
  }

  function update(group) {
    group.status.textContent = group.rows.length ? "已接入 " + group.rows.length + " 个采集点，请核对每点人员和几何" : "必填：请添加至少一个业务采集点";
    group.status.classList.toggle("missing", !group.rows.length);
  }

  function addRow(group, data = null) {
    if (group.rows.length >= 100) throw Error("每个采集项最多接入100个采集点。");
    const box = node("fieldset", "", "sampling-location-row"), grid = node("div", "", "form-grid");
    box.append(node("legend", "业务采集点"));
    const ref = inputField(grid, "采集点编号", "point_ref", data?.point_ref || ""), name = inputField(grid, "采集点名称", "point_name", data?.name || "");
    const collector = collectorField(grid, group.setting, data?.collector_ref);
    const label = node("label", "采集点 GeoJSON geometry", "field"), geometry = node("textarea"); geometry.name = "point_geometry"; geometry.rows = 5; geometry.required = true; geometry.spellcheck = false;
    geometry.placeholder = '{"type":"Point","coordinates":[119.86,50.48]}'; geometry.value = data ? JSON.stringify(data.geometry, null, 2) : ""; label.append(geometry);
    const error = node("p", "", "location-json-error"); error.hidden = true; error.setAttribute("role", "alert");
    const row = { box, ref, name, collector, geometry, error };
    box.append(grid, label, error, button("移除此接入行", () => { group.rows.splice(group.rows.indexOf(row), 1); box.remove(); update(group); }, "text-action"));
    group.rows.push(row); group.host.append(box); update(group);
    if (!data) ref.focus(); return row;
  }

  function value() {
    const pool = new Map(), assignments = [];
    for (const [item, group] of groups) {
      if (item.requires_sampling_points && !group.rows.length) { group.add.focus(); throw Error(item.display_name + "：请至少接入一个采集点并指定人员。"); }
      const people = [], refs = new Set();
      for (const row of group.rows) {
        try {
          if (!row.ref.value.trim() || !row.name.value.trim() || !row.collector.value.trim()) throw Error("采集点编号、名称、采集人员不能为空。");
          let geometry; try { geometry = JSON.parse(row.geometry.value); } catch { throw Error("请填写有效的 GeoJSON geometry。"); }
          if (!geometry || !["Point", "Polygon"].includes(geometry.type) || !Array.isArray(geometry.coordinates)) throw Error("采集点需使用 GeoJSON Point 或 Polygon。");
          const point = { point_ref: row.ref.value.trim(), name: row.name.value.trim(), geometry };
          if (refs.has(point.point_ref)) throw Error("同一采集项不能重复接入相同编号。");
          if (pool.has(point.point_ref) && !same(pool.get(point.point_ref), point)) throw Error("同一业务编号的名称或几何不一致。");
          refs.add(point.point_ref); pool.set(point.point_ref, point); people.push({ point_ref: point.point_ref, collector_ref: row.collector.value.trim() });
          row.error.hidden = true; row.geometry.removeAttribute("aria-invalid");
        } catch (exc) { row.error.textContent = exc.message; row.error.hidden = false; row.geometry.setAttribute("aria-invalid", "true"); throw exc; }
      }
      if (group.collector) {
        if (!group.collector.value.trim()) { group.collector.focus(); throw Error(item.display_name + "：请指定实际采集人员。"); }
        people.push({ point_ref: null, collector_ref: group.collector.value.trim() });
      }
      assignments.push({ item_code: item.item_code, item_version: item.item_version, point_refs: [...refs], ...(people.length ? { collectors: people } : {}) });
    }
    if (pool.size > 100) throw Error("本次实施最多接入100个不同采集点。");
    return { sampling_points: [...pool.values()], collection_locations: assignments };
  }

  function setExample() {
    for (const group of groups.values()) {
      for (const row of group.rows) row.box.remove(); group.rows.length = 0;
      if (group.item.requires_sampling_points) addRow(group, { point_ref: "P01", name: "业务样方点一", collector_ref: group.setting?.collector_ref || "sim-collector", geometry: { type: "Point", coordinates: [116.003,39.003] } });
      if (group.collector) group.collector.value = group.setting?.collector_ref || "sim-collector";
    }
  }
  function setValue(data) {
    const points = new Map((data.sampling_points || []).map((row) => [row.point_ref, row]));
    for (const group of groups.values()) {
      for (const row of group.rows) row.box.remove(); group.rows.length = 0;
      const assignment = data.collection_locations?.find((row) => row.item_code === group.item.item_code && row.item_version === group.item.item_version);
      if (group.item.requires_sampling_points && group.add) {
        const refs = assignment?.point_refs ?? (data.collection_locations ? [] : [...points.keys()]);
        for (const ref of refs) {
          const point = points.get(ref); if (!point) throw Error("默认采集位置缺少几何信息。");
          const collector_ref = assignment?.collectors?.find((row) => row.point_ref === ref)?.collector_ref;
          addRow(group, { ...point, collector_ref });
        }
        update(group);
      }
      if (group.collector) group.collector.value = assignment?.collectors?.find((row) => row.point_ref === null)?.collector_ref ?? group.setting?.collector_ref ?? "";
    }
  }
  return { value, setExample, setValue, root };
}
