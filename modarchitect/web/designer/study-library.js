import { dependencyLayers } from "./graph-layout.js?v=continuous1";
import { applicationPath } from "./http-path.js?v=proxy1";
import { researchFlow } from "./research-flow.js?v=flow-contracts1";
import { studySettings } from "./study-settings.js?v=continuous1";
import { calendarAxes } from "./calendar-axis.js?v=continuous1";
import { inputProvision } from "./input-provision.js?v=continuous1";

const environmentTopic = "环境因素与生长";
const topicLabel = (template) => template.researcher?.category || "已有研究";

const element = (tag, text = "", className = "") => {
  const value = document.createElement(tag); value.textContent = text;
  if (className) value.className = className; return value;
};

export function researchTitle(plan) {
  return plan?.layout?.study_template?.id === "survey-658b" ? "已有地块综合研究" : plan?.name || "未命名研究方案";
}

export function researchQuestion(plan) {
  return plan?.layout?.study_template?.id === "survey-658b" ? "已有研究保留供历史查看；开展新研究时，请按问题分别选择独立方案。" : plan?.question || "";
}

export function templateRelationships(definition, inspection, catalog) {
  if (inspection?.operation !== "train") return [];
  const names = new Map(definition.variables.map((variable) => [variable.code, variable.name]));
  const axes = new Map(calendarAxes(definition).map((axis) => [axis.node.code, axis.code]));
  const reusable = new Set(inspection.outputs.filter((item) => item.reusable_model).map((item) => item.source.node));
  const targets = new Set(definition.evaluation.target_codes);
  const requirements = new Map(definition.collection_requirements.map((row) => [row.variable_code, row]));
  return inspection.nodes.filter((node) => reusable.has(node.code)).flatMap((node) => {
    const inputs = new Map(), environment = new Map(), timeAxes = new Set(), labels = new Map();
    for (const use of node.input_usages) {
      const code = use.variable_code;
      if (!names.has(code) || !use.phases.includes("training")) continue;
      if (use.role === "label" && targets.has(code)) labels.set(code, names.get(code));
      if (["feature", "driver"].includes(use.role) && use.phases.includes("application")) {
        const source = node.bindings.find((binding) => binding.port === use.port)?.source;
        if (axes.get(source?.node) === code) {
          timeAxes.add("观测日期（平台换算为天数）");
        } else {
          const category = inputProvision(requirements.get(code), catalog).entry?.subcategory;
          const group = ["third_party_weather", "third_party_soil"].includes(category) ? environment : inputs;
          group.set(code, names.get(code));
        }
      }
    }
    return labels.size && (inputs.size || environment.size || timeAxes.size) ? [{
      environment: [...environment.values()], inputs: [...inputs.values()], timeAxes: [...timeAxes], targets: [...labels.values()],
    }] : [];
  });
}

async function showRelationships(anchor, template, getRelationships) {
  if (!getRelationships) return [];
  try {
    const pairs = await getRelationships(template);
    if (!pairs.length) return pairs;
    const group = element("div", "", "study-template-relationship");
    group.setAttribute("aria-label", "模板研究关系");
    for (const pair of pairs) {
      const list = element("dl");
      for (const [label, names] of [["模型输入 X", [...pair.environment, ...pair.inputs]], ["时间轴", pair.timeAxes], ["预测指标 Y", pair.targets]]) {
        if (names.length) list.append(element("dt", label), element("dd", names.join("、")));
      }
      group.append(list);
    }
    anchor.replaceWith(group);
    return pairs;
  } catch { return null; }
}

// 归档流程仍读取冻结依赖；它与下方实际执行的组件图有明确的范围说明。
export function archivedFlow(host, workflow) {
  const items = workflow.steps.map((step) => ({ key: step.code, title: step.title }));
  const edges = workflow.steps.flatMap((step) => step.depends_on.map((parent) => [parent, step.code]));
  const { layers } = dependencyLayers(items, edges), positions = new Map();
  const ns = "http://www.w3.org/2000/svg", width = 900, rowHeight = 78;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${layers.length * rowHeight + 12}`);
  svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "原冻结勘察方案完整依赖；这些归档步骤本次不重新执行");
  layers.forEach((layer, depth) => layer.forEach((item, index) => positions.set(item.key, { x: width / layer.length * (index + .5), y: 12 + depth * rowHeight })));
  for (const [from, to] of edges) {
    const a = positions.get(from), b = positions.get(to), mid = (a.y + 48 + b.y) / 2;
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", `M${a.x},${a.y + 48} V${mid} H${b.x} V${b.y} m-4,-6 l4,6 l4,-6`);
    path.setAttribute("class", "archive-edge"); svg.append(path);
  }
  for (const item of items) {
    const { x, y } = positions.get(item.key), group = document.createElementNS(ns, "g");
    const rect = document.createElementNS(ns, "rect");
    for (const [key, value] of Object.entries({ x: x - 145, y, width: 290, height: 48, rx: 6 })) rect.setAttribute(key, value);
    const text = document.createElementNS(ns, "text"); text.setAttribute("x", x); text.setAttribute("y", y + 29); text.setAttribute("text-anchor", "middle");
    text.textContent = item.title.length > 22 ? item.title.slice(0, 21) + "…" : item.title;
    const title = document.createElementNS(ns, "title"); title.textContent = item.title;
    group.append(title, rect, text); svg.append(group);
  }
  host.append(svg);
}

export function showTemplateSummary(value, options = {}) {
  const host = document.getElementById("study-template-summary"); host.replaceChildren(); host.hidden = !value;
  if (!value) return;
  const info = value.researcher || { question: "查看已有研究的输入、方法与结果。", needed: "按当前方案的数据要求", method: "保留该研究采用的方法", outcome: "该研究实际产生的结果", limits: [], data_description: "历史研究数据" };
  host.append(element("h2", value.researcher ? value.title : "已有研究方案"), element("p", info.question));
  const relation = element("div"); relation.hidden = true; host.append(relation);
  showRelationships(relation, value, options.getRelationships);
  const facts = element("div", "", "study-research-facts");
  for (const [title, content] of [["需要哪些数据", info.needed], ["采用什么方法", info.method], ["可以得到什么", info.outcome]]) {
    const item = element("section"); item.append(element("h3", title), element("p", content)); facts.append(item);
  } host.append(facts);
  host.append(element("p", info.data_description, "study-data-description"), element("p", info.data_usage || "请核对所选研究数据与当前对象的关系。", "study-data-usage"));
  studySettings(host, value, options);
  const notes = element("details"), title = element("summary", "数据要求与结论适用范围"); notes.append(title);
  const limits = element("ul"); for (const note of info.limits) limits.append(element("li", note)); notes.append(limits); host.append(notes);
}

export function showStudyFlow(context, records = new Map()) {
  const section = document.getElementById("research-flow-section"), host = document.getElementById("public-research-flow");
  section.hidden = !context.definition?.composition?.nodes?.length;
  if (section.hidden) { host.classList.remove("research-flow-expanded"); host.replaceChildren(); return; }
  try { researchFlow(host, context.definition, records, context); }
  catch {
    host.classList.remove("research-flow-expanded");
    const message = element("p", "流程暂无法显示，请先补齐输入和连接，再检查方案。", "research-flow-error");
    message.setAttribute("role", "alert"); host.replaceChildren(message);
  }
}

function cropFilter(items, selected, onChange) {
  const crops = new Map(items.flatMap((item) => (item.crop_policy?.crops || []).map((crop) => [crop.crop_code, crop.name])));
  if (!crops.size) return null;
  const filter = element("details", "", "study-crop-filter");
  const summary = element("summary", "按作物筛选");
  const fields = element("fieldset");
  fields.append(element("legend", "适用作物（匹配任一已选作物）"));
  const options = element("div", "", "study-crop-options");
  const clear = element("button", "清除作物筛选", "text-button");
  clear.type = "button"; clear.disabled = true;

  function update() {
    const names = Array.from(selected, (code) => crops.get(code));
    summary.textContent = names.length ? "作物 · " + (names.length <= 2 ? names.join("、") : `已选 ${names.length} 种`) : "按作物筛选";
    clear.disabled = !names.length;
    onChange();
  }
  for (const [code, name] of [...crops].sort((left, right) => left[1].localeCompare(right[1], "zh-CN"))) {
    const option = element("label");
    const input = element("input"); input.type = "checkbox"; input.value = code;
    input.addEventListener("change", () => {
      if (input.checked) selected.add(code); else selected.delete(code);
      update();
    });
    option.append(input, element("span", name)); options.append(option);
  }
  clear.addEventListener("click", () => {
    selected.clear();
    for (const input of options.querySelectorAll("input")) input.checked = false;
    update(); summary.focus();
  });
  fields.append(options, clear); filter.append(summary, fields);
  return filter;
}

export async function mountStudyLibrary({ openTemplate, getRelationships }) {
  const host = document.getElementById("study-template-list"), status = document.getElementById("study-library-status");
  const retry = document.getElementById("retry-study-library");
  let loading = false;
  let observer;
  async function load() {
    if (loading) return;
    loading = true; retry.hidden = true; retry.disabled = true;
    status.textContent = "正在读取现成方案…"; status.dataset.state = "loading";
    try {
      const response = await fetch(applicationPath("/api/v1/workspace/study-templates"), { signal: AbortSignal.timeout(15000) });
      if (!response.ok) throw new Error("现成方案暂时无法读取，请刷新重试。");
      const { items: listed } = await response.json();
      // 旧预览进程短期仍可能返回已撤下的日期曲线。
      const items = listed.filter((template) => topicLabel(template) !== "生长趋势");
      host.replaceChildren();
      const cards = [], selected = new Set();
      const loadRelationships = new Map();
      observer?.disconnect();
      const loadRelationship = (card) => {
        const load = loadRelationships.get(card);
        if (load) { loadRelationships.delete(card); load(); }
      };
      if (getRelationships && typeof IntersectionObserver === "function") {
        observer = new IntersectionObserver((entries, current) => {
          for (const entry of entries) if (entry.isIntersecting) {
            current.unobserve(entry.target);
            loadRelationship(entry.target);
          }
        });
      }
      let topic = null;
      function applyFilters() {
        let visible = 0, pending = 0, unavailable = 0;
        for (const { card, crops, hasEnvironment } of cards) {
          const cropMatches = !selected.size || crops.some((crop) => selected.has(crop.crop_code));
          const environmentOnly = topic === environmentTopic;
          if (environmentOnly && cropMatches) {
            if (hasEnvironment === undefined) { pending++; loadRelationship(card); }
            if (hasEnvironment === null) unavailable++;
          }
          const match = cropMatches && (!topic || (environmentOnly ? hasEnvironment === true : card.dataset.category === topic));
          card.hidden = !match;
          if (match) {
            visible++;
            if (!observer) loadRelationship(card);
          }
        }
        const count = visible ? `显示 ${visible} / ${cards.length} 个模板` : "没有符合当前筛选条件的模板。";
        status.textContent = pending ? "正在核对模板实际使用的环境因素…" : unavailable ? `${count} ${unavailable} 个模板未能核对环境输入。` : count;
      }

      const toolbar = element("div", "", "study-library-filters");
      const filters = element("div", "", "study-topic-filters"); filters.setAttribute("role", "group"); filters.setAttribute("aria-label", "按研究主题筛选");
      const categories = [...new Set(items.map(topicLabel))];
      if (getRelationships) categories.unshift(environmentTopic);
      for (const category of [null, ...categories]) {
        const button = element("button", category || "全部研究", "button button-secondary"); button.type = "button"; button.setAttribute("aria-pressed", String(category === null));
        button.addEventListener("click", () => {
          topic = category;
          for (const control of filters.querySelectorAll("button")) control.setAttribute("aria-pressed", String(control === button));
          applyFilters();
        }); filters.append(button);
      }
      toolbar.append(filters);
      const cropControls = cropFilter(items, selected, applyFilters);
      if (cropControls) toolbar.append(cropControls);
      host.parentElement.querySelector(".study-library-filters")?.remove(); host.before(toolbar, status);
      for (const value of items) {
        const card = element("article", "", "study-template-card"); card.dataset.studyTemplate = value.id;
        const info = value.researcher;
        card.dataset.category = topicLabel(value);
        const heading = element("div", "", "study-template-heading"), titles = element("div");
        const image = element("img", "", "study-template-icon");
        const fallback = "crop-growth-prediction.svg";
        const name = typeof value.icon_name === "string" ? value.icon_name.replace(/\.svg$/, "") : "";
        const filename = /^[a-z0-9-]+$/.test(name) ? name + ".svg" : fallback;
        image.alt = "";
        image.width = 24; image.height = 24;
        if (filename !== fallback) image.addEventListener("error", () => {
          image.src = new URL("./study-icons/" + fallback, import.meta.url).href;
        }, { once: true });
        image.src = new URL("./study-icons/" + filename, import.meta.url).href;
        titles.append(element("span", card.dataset.category, "study-template-kind"), element("h3", value.title));
        heading.append(image, titles);
        const relation = element("p", info?.outcome || "查看研究结果", "study-template-result");
        card.append(heading, element("p", info?.question || "查看该研究的数据、方法与成果"), relation);
        const crops = value.crop_policy?.crops || [];
        const entry = { card, crops };
        cards.push(entry);
        if (getRelationships) loadRelationships.set(card, async () => {
          const pairs = await showRelationships(relation, value, getRelationships);
          entry.hasEnvironment = pairs?.some((pair) => pair.environment.length > 0) ?? null;
          if (topic === environmentTopic && card.isConnected) applyFilters();
        });
        if (crops.length) {
          const names = crops.map((item) => item.name).join("、");
          const scope = element("p", "适用作物 · " + (crops.length <= 3 ? names : crops.length + " 种"), "study-template-kind");
          scope.title = names; card.append(scope);
        }
        let method = null;
        if (value.method_options) {
          const label = element("label", "研究方法" ); method = document.createElement("select"); method.setAttribute("aria-label", value.title + "的方法");
          for (const item of value.method_options) method.add(new Option(item.name, item.id)); label.append(method); card.append(label);
        }
        const actions = element("div", "", "research-actions");
        for (const [save, label] of [[false, "查看研究流程"], [true, "使用这个方案"]]) {
          const button = element("button", label, save ? "button button-primary" : "button button-secondary"); button.type = "button";
          button.addEventListener("click", async () => {
            for (const action of host.querySelectorAll("button")) action.disabled = true;
            try {
              await openTemplate(method?.value || value.id, save);
              for (const entry of host.children) {
                if (entry === card) entry.setAttribute("aria-current", "true");
                else entry.removeAttribute("aria-current");
              }
            }
            catch (error) { status.textContent = error.message; }
            finally { for (const action of host.querySelectorAll("button")) action.disabled = false; }
          }); actions.append(button);
        }
        card.append(actions); host.append(card); observer?.observe(card);
      }
      applyFilters();
      status.dataset.state = "ready";
    } catch {
      status.textContent = "现成方案读取失败，请点击重新读取方案。";
      status.dataset.state = "error"; retry.hidden = false;
    } finally { loading = false; retry.disabled = false; }
  }
  retry.onclick = load;
  return load();
}
