// All charts consume sealed observations; sample identity is never reduced to a date.
export const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; if (cls) el.className = cls; return el; };
export const numeric = (value) => Number.isFinite(value) ? Number(value.toPrecision(5)).toString() : "—";
export const unit = (value) => ({ kg_ha: "kg/ha", m2_m2: "m²/m²", celsius: "°C", kj_m2: "kJ/m²", percent: "%", g_kg: "g/kg" })[value] || value || "";
export const objectKey = (row) => JSON.stringify([row.object.field_ref, row.object.crop_code, row.object.season_ref,
  row.sample ? [row.sample.kind, row.sample.point_ref, row.sample.sample_ref, row.sample.variety_no] : null]);
const identity = (row) => objectKey(row) + ":" + row.business_date;
export const colors = { observed: "#4b74dc", train: "#21855a", holdout: "#c47a22" };

export function pairedRows(observed, entry, code, scope) {
  const references = new Map((observed?.rows || []).filter((r) => Number.isFinite(r.values[code])).map((r) => [identity(r), r]));
  return [["train", entry.fitted_values], ["holdout", entry.holdout_values]].flatMap(([use, table]) => (table?.rows || []).flatMap((r) => {
    const reference = references.get(identity(r));
    return reference && (!scope || objectKey(r) === scope) && Number.isFinite(r.values[code]) ? [{ ...r, use, observed: reference.values[code], predicted: r.values[code], residual: r.values[code] - reference.values[code] }] : [];
  })).sort((a, b) => a.business_date.localeCompare(b.business_date));
}

function canvas(label) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 720 300"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", label); svg.classList.add("training-chart");
  const shape = (tag, attrs, text = "") => { const el = document.createElementNS(svg.namespaceURI, tag); for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value); el.textContent = text; svg.append(el); return el; };
  return { svg, shape };
}
const extent = (values) => { const low = Math.min(...values), high = Math.max(...values), pad = (high - low) * .12 || 1; return [low - pad, high + pad]; };

export function chart(rows, type, cutoff, scientificUnit) {
  const names = { time: "实测、训练拟合与留出预测", scatter: "实测与模型值对照", residual: "残差分布：模型值减实测值" };
  if (!rows.length) return node("p", "所选对象暂无可配对数值。", "empty");
  // Limit SVG cost without aggregating measurements; metrics and tables retain every pair.
  if (rows.length > 500) rows = ["train", "holdout"].flatMap((use) => {
    const group = rows.filter((r) => r.use === use);
    return group.length <= 250 ? group : Array.from({ length: 250 }, (_, i) => group[Math.round(i * (group.length - 1) / 249)]);
  }).sort((a, b) => a.business_date.localeCompare(b.business_date));
  const { svg, shape } = canvas(names[type]);
  svg.setAttribute("data-plotted-pairs", rows.length);
  const [xmin, xmax] = type === "time" ? extent(rows.map((r) => Date.parse(r.business_date))) : extent(rows.flatMap((r) => type === "scatter" ? [r.observed, r.predicted] : [r.predicted]));
  const [ymin, ymax] = extent(rows.flatMap((r) => type === "residual" ? [r.residual, 0] : [r.observed, r.predicted]));
  const x = (v) => 66 + (v - xmin) / (xmax - xmin) * 625, y = (v) => 250 - (v - ymin) / (ymax - ymin) * 220;
  for (let i = 0; i <= 4; i++) { const v = ymin + (ymax - ymin) * i / 4; shape("path", { d: "M66," + y(v) + " H691", stroke: "#e8eceb" }); shape("text", { x: 55, y: y(v) + 4, "text-anchor": "end" }, numeric(v)); }
  for (let i = 0; i <= 4; i++) { const v = xmin + (xmax - xmin) * i / 4; shape("text", { x: x(v), y: 273, "text-anchor": "middle" }, type === "time" ? new Date(v).toISOString().slice(5, 10) : numeric(v)); }
  shape("text", { x: 66, y: 17 }, scientificUnit);
  if (type === "time" && Date.parse(cutoff) >= xmin && Date.parse(cutoff) <= xmax) { const pos = x(Date.parse(cutoff)); shape("path", { d: "M" + pos + ",28 V250", stroke: "#8c9f94", "stroke-dasharray": "5 5" }); shape("text", { x: Math.min(pos + 5, 510), y: 17 }, "训练截止 " + cutoff); }
  if (type === "scatter") { const lo = Math.max(xmin, ymin), hi = Math.min(xmax, ymax); shape("path", { d: "M" + x(lo) + "," + y(lo) + " L" + x(hi) + "," + y(hi), stroke: "#89968f", "stroke-dasharray": "5 4" }); shape("text", { x: 540, y: 17 }, "虚线：理想一致线"); }
  if (type === "residual") shape("path", { d: "M66," + y(0) + " H691", stroke: "#89968f", "stroke-dasharray": "5 4" });
  const point = (r, v, name, color, marker) => {
    const cx = x(type === "time" ? Date.parse(r.business_date) : type === "scatter" ? r.observed : r.predicted), cy = y(v);
    const el = shape(marker ? "rect" : "circle", marker ? { x: cx - 3, y: cy - 3, width: 6, height: 6, fill: color } : { cx, cy, r: 3.5, fill: name === "实测" ? "white" : color, stroke: color, "stroke-width": 1.5 });
    const title = document.createElementNS(svg.namespaceURI, "title"); title.textContent = r.business_date + " · " + name + " " + numeric(v) + " " + scientificUnit; el.append(title);
  };
  if (type === "time") {
    // Each input already belongs to one exact sampling identity; lines never connect different objects.
    for (const [use, key, color] of [[null, "observed", colors.observed], ["train", "predicted", colors.train], ["holdout", "predicted", colors.holdout]]) {
      const members = rows.filter((r) => !use || r.use === use);
      shape("polyline", { points: members.map((r) => x(Date.parse(r.business_date)) + "," + y(r[key])).join(" "), stroke: color, fill: "none", "stroke-width": 2, ...(use === "holdout" ? { "stroke-dasharray": "6 4" } : {}) });
      for (const r of members) point(r, r[key], use === "train" ? "训练拟合" : use ? "留出预测" : "实测", color, false);
    }
  } else for (const r of rows) point(r, type === "scatter" ? r.predicted : r.residual, r.use === "train" ? "训练拟合" : "留出预测", colors[r.use], r.use === "holdout");
  shape("text", { x: 380, y: 295, "text-anchor": "middle" }, type === "time" ? "观测日期" : type === "scatter" ? "实测值" : "模型值");
  return svg;
}

export function legend(rows) {
  const el = node("div", "", "comparison-legend");
  for (const [key, label, count] of [["observed", "实测", rows.length], ["train", "训练拟合", rows.filter((r) => r.use === "train").length], ["holdout", "留出预测", rows.filter((r) => r.use === "holdout").length]]) {
    const marker = node("span", label + " · " + count + " 条", "legend-dot"); marker.style.setProperty("--dot", colors[key]); el.append(marker);
  }
  return el;
}
