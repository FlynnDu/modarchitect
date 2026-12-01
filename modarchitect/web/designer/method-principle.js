import { element } from "./visuals.js?v=continuous1";

const namespace = "http://www.w3.org/2000/svg";
const roles = new Set(["input", "sample", "model", "prediction", "result", "reference"]);
const notice = "原理示意，不代表本次训练数据或结果。";
let sequence = 0;

const text = (value, limit = 2000) => typeof value === "string" && value.length <= limit ? value : "";
const coordinate = (value, limit) => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= limit;
const point = (value) => Array.isArray(value) && value.length === 2 && coordinate(value[0], 240) && coordinate(value[1], 140);
// 图内只放短注；长中文保留为图注，不缩小字体或让文字越过画布。
const labelWidth = (value) => [...value].reduce((width, character) => width + (character.codePointAt(0) < 128 ? 6 : 10), 0);

function validMark(mark) {
  if (!mark || !roles.has(mark.role)) return false;
  if (mark.type === "line") return Array.isArray(mark.points) && mark.points.length >= 2 && mark.points.length <= 32 && mark.points.every(point) && typeof mark.arrow === "boolean";
  if (!coordinate(mark.x, 240) || !coordinate(mark.y, 140)) return false;
  if (mark.type === "dot") return true;
  if (mark.type === "text") return Boolean(text(mark.text, 120)) && labelWidth(mark.text) <= 236 - mark.x && mark.y >= 10 && mark.y <= 136;
  if (mark.type === "box") return coordinate(mark.width, 240) && coordinate(mark.height, 140) && mark.width > 0 && mark.height > 0
    && mark.x + mark.width <= 240 && mark.y + mark.height <= 140 && Boolean(text(mark.label, 80))
    && labelWidth(mark.label) <= mark.width - 8 && mark.height >= 14;
  return false;
}

function svgElement(tag, attributes = {}, content) {
  const node = document.createElementNS(namespace, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  if (content !== undefined) node.textContent = content;
  return node;
}

function diagramView(diagram, supported) {
  const alt = text(diagram?.alt);
  const valid = supported && alt && Array.isArray(diagram.marks) && diagram.marks.length > 0 && diagram.marks.length <= 80
    && diagram.marks.every(validMark) && Array.isArray(diagram.legend) && diagram.legend.length >= 1 && diagram.legend.length <= 6
    && diagram.legend.every((entry) => entry && roles.has(entry.role) && text(entry.label, 80))
    && new Set(diagram.legend.map((entry) => entry.role)).size === diagram.legend.length;
  if (!valid) {
    if (!alt) return null;
    const fallback = element("div", "method-principle-fallback"); fallback.append(element("p", "", alt));
    const labels = Array.isArray(diagram.marks) && diagram.marks.length <= 80
      ? [...new Set(diagram.marks.flatMap((mark) => mark?.type === "text" ? [text(mark.text, 120)] : mark?.type === "box" ? [text(mark.label, 80)] : []).filter(Boolean))] : [];
    if (labels.length) {
      const list = element("ul"); for (const label of labels) list.append(element("li", "", label)); fallback.append(list);
    }
    return fallback;
  }
  const figure = element("figure", "method-principle-diagram");
  const prefix = "method-principle-" + ++sequence;
  const svg = svgElement("svg", { viewBox: "0 0 240 140", role: "img", "aria-labelledby": prefix + "-title", focusable: "false" });
  svg.append(svgElement("title", { id: prefix + "-title" }, alt));
  const definitions = svgElement("defs");
  for (const role of new Set(diagram.marks.filter((mark) => mark.type === "line" && mark.arrow).map((mark) => mark.role))) {
    const marker = svgElement("marker", { id: prefix + "-" + role, viewBox: "0 0 8 8", refX: 6.5, refY: 4, markerWidth: 5, markerHeight: 5, orient: "auto", markerUnits: "strokeWidth" });
    marker.append(svgElement("path", { d: "M 0 1 L 7 4 L 0 7 Z", class: "principle-arrow principle-role-" + role }));
    definitions.append(marker);
  }
  svg.append(definitions);
  for (const mark of diagram.marks) {
    const className = "principle-role-" + mark.role;
    if (mark.type === "dot") svg.append(svgElement("circle", { cx: mark.x, cy: mark.y, r: mark.role === "reference" ? 2.5 : 3.5, class: "principle-dot " + className }));
    if (mark.type === "line") {
      const line = svgElement("polyline", { points: mark.points.map((value) => value.join(",")).join(" "), class: "principle-line " + className });
      if (mark.arrow) line.setAttribute("marker-end", "url(#" + prefix + "-" + mark.role + ")");
      svg.append(line);
    }
    if (mark.type === "box") {
      svg.append(svgElement("rect", { x: mark.x, y: mark.y, width: mark.width, height: mark.height, rx: 5, class: "principle-box " + className }));
      svg.append(svgElement("text", { x: mark.x + mark.width / 2, y: mark.y + mark.height / 2, "text-anchor": "middle", "dominant-baseline": "middle", class: "principle-box-label " + className }, mark.label));
    }
    if (mark.type === "text") svg.append(svgElement("text", { x: mark.x, y: mark.y, class: "principle-text " + className }, mark.text));
  }
  figure.append(svg);
  if (diagram.legend.length) {
    const legend = element("ul", "method-principle-legend");
    for (const entry of diagram.legend) {
      const item = element("li");
      const key = element("span", "principle-legend-key principle-role-" + entry.role); key.setAttribute("aria-hidden", "true");
      item.append(key, document.createTextNode(entry.label)); legend.append(item);
    }
    figure.append(legend);
  }
  return figure;
}

export function methodPrinciple(presentation, methodName = "") {
  if (!presentation || typeof presentation !== "object") return null;
  const title = text(presentation.title, 200), summary = text(presentation.summary);
  const steps = Array.isArray(presentation.steps) && presentation.steps.length <= 6 ? presentation.steps.filter((step) => step && text(step.title, 200) && text(step.description)) : [];
  if (!title && !summary && !steps.length) return null;
  const section = element("section", "method-principle");
  section.setAttribute("aria-label", (text(methodName, 200) || title) + "方法原理");
  const heading = element("div", "method-principle-heading");
  heading.append(element("h3", "", "方法原理"), element("p", "method-principle-notice", text(presentation.notice) || notice));
  section.append(heading);
  if (title) section.append(element("h4", "method-principle-title", title));
  if (summary) section.append(element("p", "method-principle-summary", summary));
  if (steps.length) {
    const list = element("ol", "method-principle-steps");
    list.style.setProperty("--principle-columns", String(Math.min(steps.length, steps.length > 4 ? 3 : 4)));
    const supported = presentation.schema_version === "1.0" && presentation.kind === "method_principle";
    for (const [index, step] of steps.entries()) {
      const item = element("li", "method-principle-step");
      const number = element("span", "method-principle-number", String(index + 1).padStart(2, "0")); number.setAttribute("aria-hidden", "true");
      const stepHeading = element("div", "method-principle-step-heading"); stepHeading.append(number, element("h4", "", step.title));
      item.append(stepHeading);
      const graphic = diagramView(step.diagram, supported);
      if (graphic) item.append(graphic);
      item.append(element("p", "method-principle-description", step.description)); list.append(item);
    }
    section.append(list);
  }
  if (Array.isArray(presentation.boundaries) && presentation.boundaries.length <= 12) {
    const boundaries = presentation.boundaries.filter((item) => text(item));
    if (boundaries.length) {
      const notes = element("ul", "method-principle-boundaries");
      for (const item of boundaries) notes.append(element("li", "", item));
      section.append(notes);
    }
  }
  return section;
}
