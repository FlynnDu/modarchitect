import { element } from "./visuals.js?v=continuous1";
import { addModel, addObservationInput, connectInput, recordKey, requestInput, setOutput, sourceFor } from "./editor.js?v=pending-inputs1";
import { editStudy, formatUnit, inputUsageRows, studySettings } from "./modeling.js?v=flow-contracts1";
import { canAddInput, collectionScopeLabel, inputGroup, inputProvision, observationScopes, spatialAggregations } from "./input-provision.js?v=fixed-sampling1";
import { dailyAggregationField } from "./collection-settings.js?v=work-groups2";

export const reportSummaryEligible = (entry) => entry?.variable.value_type === "number" && (
  entry.category === "manual" && ["point", "field_season"].includes(entry.unit_kind) ||
  entry.category === "third_party" && entry.unit_kind === "field_season");

function modelInputSources(plan, source, records, visited = new Set()) {
  if (!source) return [];
  if (!source.node) return [source.port];
  if (visited.has(source.node)) return [];
  const node = plan.composition.nodes.find((item) => item.code === source.node);
  const outputs = node && records.get(recordKey(node.component))?.definition.configuration?.research_model?.table_outputs;
  const table = outputs?.[source.port];
  if (!table?.inherit) return [];
  const upstream = new Set(visited).add(node.code);
  return [table.inherit, ...(table.merge || [])].flatMap((port) => modelInputSources(plan, sourceFor(node, port), records, upstream));
}

function inputPlacement(plan, entry, role, records) {
  const groups = Object.entries(plan.input_recipes).filter(([, recipe]) => recipe.kind === "observations");
  if (role === "report" || (!plan.composition.nodes.length && groups.length <= 1)) return {};

  const family = entry.category === "manual" ? "manual" : entry.source.binding?.source_system;
  const groupFamilies = new Map(plan.collection_requirements.map((item) => [item.variable_code,
    item.source === "manual" ? "manual" : item.catalog_binding?.source_system]));
  const candidates = groups.length === 1 ? groups : groups.filter(([, recipe]) =>
    family && recipe.variable_codes.some((code) => groupFamilies.get(code) === family));
  if (!candidates.length) return { reason: "当前模板缺少支持此来源的观测入口。" };
  const field = role === "target" ? "targets" : "features";
  const usage = role === "target" ? "label" : "feature";
  const destinations = plan.composition.nodes.flatMap((node) => {
    const record = records.get(recordKey(node.component));
    const model = record?.definition.configuration?.research_model;
    const schema = record?.research_contract?.request_schema || model?.request_schema;
    const uses = record?.research_contract?.input_uses || record?.research_contract?.capabilities?.input_uses || model?.execution?.input_uses;
    const table = schema?.properties?.[field]?.["x-research-variables"]?.table_port;
    const recipe = requestInput(plan, node);
    if (uses?.[field]?.role !== usage || !Array.isArray(plan.input_recipes[recipe]?.value?.[field])) return [];
    const connected = modelInputSources(plan, sourceFor(node, table), records);
    return candidates.filter(([port]) => connected.includes(port)).map(([port]) => ({ port, recipe, field, node: node.code }));
  });
  if (destinations.length === 1) return destinations[0];
  return { reason: destinations.length
    ? "请选择此指标使用的计算入口。"
    : "当前计算步骤缺少可接收此指标的参数。", choices: destinations };
}

export function pendingInputPlacement(plan, code, catalog, records) {
  const requirement = plan.collection_requirements.find((item) => item.variable_code === code);
  const entry = inputProvision(requirement, catalog).entry, variable = plan.variables.find((item) => item.code === code);
  if (!entry || !variable) return { reason: "请从指标库重新选择准确来源。" };
  const usage = inputUsageRows(plan, records).find((item) => item.variable.code === code && item.used);
  if (usage && usage.role === variable.role && plan.composition.nodes.length) return { alreadyBound: true };
  return { ...inputPlacement(plan, entry, variable.role, records), canSummarize: !usage && reportSummaryEligible(entry) };
}

export function clearPendingInput(plan, code) {
  if (!plan.pending_input_bindings?.includes(code)) return;
  plan.pending_input_bindings = plan.pending_input_bindings.filter((item) => item !== code);
  if (!plan.pending_input_bindings.length) delete plan.pending_input_bindings;
}

function summarizeInput(plan, code) {
  plan.report ||= { schema_version: "1.0" };
  plan.report.summaries = [...(plan.report.summaries || []), { variable_code: code, operation: "mean", period: "week" }];
}

function attachModelInput(plan, variable, port, records, placement = {}) {
  if (port) {
    const codes = plan.input_recipes[port].variable_codes;
    if (!codes.includes(variable.code)) codes.push(variable.code);
  }
  if (variable.role === "target" && !plan.evaluation.target_codes.includes(variable.code)) plan.evaluation.target_codes.push(variable.code);
  const context = studySettings(plan, records);
  if (context && port === context.observed) {
    const changes = variable.role === "target" ? { targets: [...context.parameters.targets, variable.code] }
      : { features: [...context.parameters.features, variable.code] };
    Object.assign(plan, editStudy(plan, changes, records));
  }
  if (placement.recipe) {
    const codes = plan.input_recipes[placement.recipe].value[placement.field];
    if (!codes.includes(variable.code)) codes.push(variable.code);
  }
}

export function confirmPendingInput(plan, code, catalog, records, { choice, reportOnly } = {}) {
  if (!plan.pending_input_bindings?.includes(code)) throw new Error("该指标已处理，请刷新当前配置。");
  const draft = structuredClone(plan), variable = draft.variables.find((item) => item.code === code);
  const placement = pendingInputPlacement(draft, code, catalog, records);
  if (reportOnly) {
    if (!placement.canSummarize) throw new Error("该指标当前不支持报告汇总。");
    variable.role = "covariate";
    draft.evaluation.target_codes = draft.evaluation.target_codes.filter((item) => item !== code);
    for (const recipe of Object.values(draft.input_recipes)) if (recipe.variable_codes) recipe.variable_codes = recipe.variable_codes.filter((item) => item !== code);
    summarizeInput(draft, code);
  } else {
    const route = choice ? placement.choices?.find((item) => item.port === choice.port && item.recipe === choice.recipe && item.node === choice.node) : placement;
    if (!route || route.reason) throw new Error(placement.reason || "计算入口已变化，请重新选择。");
    attachModelInput(draft, variable, route.port, records, route);
  }
  clearPendingInput(draft, code);
  delete draft.collection_plan;
  return draft;
}

export function addSystemInput(definition, configuration, inputPort = null, records = new Map(), reportOnly = false, placement = {}) {
  const { variable, requirement } = configuration;
  if (definition.variables.some((v) => v.code === variable.code)) throw new Error("这个指标已在方案中，不能重复添加；需要更换用途时，请先调整原选择。");
  if (reportOnly) {
    definition.variables.push(structuredClone(variable));
    definition.collection_requirements.push({ ...structuredClone(requirement), required_for: [definition.purpose] });
    summarizeInput(definition, variable.code);
    delete definition.collection_plan;
    return;
  }
  const ports = Object.entries(definition.input_recipes).filter(([, recipe]) => recipe.kind === "observations");
  if (ports.length > 1 && !inputPort && !placement.reason) throw new Error("请明确将指标加入哪一组研究数据。");
  const selected = inputPort ? ports.find(([port]) => port === inputPort) : ports[0];
  if (inputPort && !selected) throw new Error("请选择当前方案已有的观测输入组。");
  if (definition.schema_version !== "1.5") definition.schema_version = "1.4";
  definition.variables.push(structuredClone(variable));
  definition.collection_requirements.push({ ...structuredClone(requirement), required_for: [definition.purpose] });
  if (placement.reason) definition.pending_input_bindings = [...(definition.pending_input_bindings || []), variable.code];
  else attachModelInput(definition, variable, selected?.[0], records, placement);
  delete definition.collection_plan;
}

export function buildInputModel(definition, records, trainingEnd) {
  if (definition.composition.nodes.length) throw new Error("当前已有模型，请在研究设置中选择新增因素。");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(trainingEnd)) throw new Error("请明确训练截止日期。");
  const summaryCodes = new Set((definition.report?.summaries || []).map((item) => item.variable_code));
  const inputs = new Set(definition.collection_requirements.filter((r) => r.catalog_binding && !summaryCodes.has(r.variable_code)
    && !definition.pending_input_bindings?.includes(r.variable_code)).map((r) => r.variable_code));
  const targets = definition.variables.filter((v) => inputs.has(v.code) && v.role === "target").map((v) => v.code);
  const features = definition.variables.filter((v) => inputs.has(v.code) && ["driver", "covariate"].includes(v.role)).map((v) => v.code);
  if (!targets.length || !features.length) throw new Error("请从系统目录选择至少一个实测目标和一个已知因素。");
  const record = records.get(recordKey({ code: "multivariate_linear_training", revision: 1 }));
  if (!record) throw new Error("多变量训练组件尚未加载。");
  const code = Object.keys(definition.input_recipes).find((c) => definition.input_recipes[c].kind === "observations") || addObservationInput(definition);
  const node = addModel(definition, record, { features, targets, training_end: trainingEnd });
  connectInput(definition, records, node, "observations", { node: null, port: code });
  for (const port of record.definition.outputs) setOutput(definition, node.code, port.code, true);
  if (!definition.question.trim()) definition.question = "研究" + targets.map((c) => definition.variables.find((v) => v.code === c).name).join("、") + "与所选因素的预测关系";
}

export function mountSystemInputs({ catalog, getDefinition, getRecords, onEdit, configure, notify, getCropIndicators }) {
  let category = "manual", subcategory = "", query = "", adoptionRole = null, researchTopic = "";
  const host = document.getElementById("input-catalog-list");
  const subtabs = element("div", "input-subcategories"); subtabs.setAttribute("role", "group"); subtabs.setAttribute("aria-label", "细分输入类别");
  document.getElementById("input-categories").after(subtabs);
  const topicLabel = element("label", "", "研究内容"), topicSelect = element("select");
  topicSelect.add(new Option("全部研究内容", ""));
  for (const topic of catalog.research_topics || []) topicSelect.add(new Option(topic.name, topic.code));
  topicLabel.append(topicSelect); topicLabel.hidden = !catalog.research_topics?.length; subtabs.after(topicLabel);
  topicSelect.addEventListener("change", () => { researchTopic = topicSelect.value; render(); });
  const topicName = code => catalog.research_topics?.find(topic => topic.code === code)?.name || code;
  const groupName = (entry) => inputGroup(catalog, entry);
  const selectedVariable = (entry) => getDefinition().variables.find((variable) => variable.code === entry.variable.code);
  const applicable = (entry) => {
    const cropIndicators = getCropIndicators?.();
    return (cropIndicators == null || cropIndicators.has(entry.key)) &&
      (adoptionRole !== "target" || entry.source.binding?.value_nature === "observed") &&
      (adoptionRole !== "report" || reportSummaryEligible(entry));
  };
  const visible = (entry) => !["component_input", "historical"].includes(entry.status) && (entry.status === "disabled" || applicable(entry));
  const canAdopt = (entry) => applicable(entry) && canAddInput(entry) && !selectedVariable(entry);
  const counts = (items) => "已登记 " + items.length + " · 可添加 " + items.filter(canAdopt).length;
  function render() {
    host.replaceChildren();
    for (const button of document.querySelectorAll('#input-categories [data-category]')) {
      const item = catalog.categories.find((entry) => entry.code === button.dataset.category);
      button.textContent = item.name + " · " + counts(catalog.items.filter((entry) => entry.category === item.code && visible(entry)));
      button.setAttribute("aria-pressed", String(category === item.code));
    }
    subtabs.replaceChildren();
    const categories = catalog.categories.find((parent) => parent.code === category)?.children || [];
    const children = getCropIndicators?.() == null ? categories
      : categories.filter((child) => catalog.items.some((entry) => entry.category === category && entry.subcategory === child.code && visible(entry)));
    if (!children.some((child) => child.code === subcategory)) subcategory = "";
    subtabs.hidden = !children.length;
    for (const child of [{ code: "", name: "全部", count: null }, ...children]) {
      const items = catalog.items.filter((entry) => entry.category === category && visible(entry) && (!child.code || entry.subcategory === child.code));
      const button = element("button", "button button-secondary", child.name + " · " + counts(items)); button.type = "button";
      button.dataset.subcategory = child.code; button.setAttribute("aria-pressed", String(child.code === subcategory));
      if (child.count === 0) button.title = "暂无已登记指标，分类不代表来源已接通";
      button.addEventListener("click", () => { subcategory = child.code; render(); }); subtabs.append(button);
    }
    const filtered = catalog.items.filter((entry) => visible(entry) && entry.category === category && (!subcategory || entry.subcategory === subcategory)
      && (!researchTopic || entry.research_topics?.includes(researchTopic))
      && (entry.variable.name + entry.variable.code + entry.source.name + groupName(entry) + (entry.research_topics || []).map(topicName).join(" ")).toLowerCase().includes(query));
    for (const entry of filtered) {
      const card = element("article", "input-catalog-card"), variable = entry.variable;
      const observationScope = observationScopes[entry.unit_kind] || "报告覆盖范围";
      card.append(element("h3", "", variable.name), element("p", "", formatUnit(variable.unit) + " · " + collectionScopeLabel(entry)),
        element("small", "modeling-muted", "测量对象：" + observationScope),
        element("p", "modeling-muted", [groupName(entry), "来源：" + entry.source.name].filter(Boolean).join(" · ")), element("small", "modeling-muted", variable.description));
      const note = element("p", entry.execution.available ? "input-channel-ready" : "input-channel-pending", entry.execution.available
        ? entry.execution.channel === "source_snapshot" ? "由平台采集并引用来源快照。" : "按采样计划提供已验收的实测记录，运行前核对实际资料。" : entry.execution.reason);
      card.append(note);
      if (entry.research_topics?.length) card.append(element("small", "modeling-muted", "研究内容：" + entry.research_topics.map(topicName).join(" · ")));
      if (entry.status === "disabled") {
        const unavailable = element("button", "button button-secondary", "已禁用");
        unavailable.type = "button"; unavailable.disabled = true;
        unavailable.setAttribute("aria-label", variable.name + "已禁用");
        card.append(unavailable); host.append(card); continue;
      }
      if (entry.source.binding?.value_nature === "estimated") card.append(element("small", "modeling-muted", adoptionRole === "report"
        ? "报告汇总使用提供方数据，保留原始来源。" : "提供方估计值，可作为因素，不能替代实测训练目标。"));
      if (entry.source.definition?.support?.temporal_support === "static") card.append(element("small", "modeling-muted", "静态网格参考；用于多个日期不等于每天独立实测。"));
      if (entry.source.definition?.support?.temporal_support === "scene_observation") card.append(element("small", "modeling-muted", "仅实际清晰过境日期有记录；不是逐日都有影像，缺日不填补。"));
      const existingVariable = selectedVariable(entry);
      if (existingVariable) {
        const plan = getDefinition();
        const usage = inputUsageRows(plan, getRecords()).find((row) => row.variable.code === variable.code);
        const role = usage?.role === "target" ? "target" : usage?.role === "covariate" ? "covariate" : existingVariable.role;
        const reportOnly = plan.report?.summaries?.some((item) => item.variable_code === variable.code);
        const requirement = plan.collection_requirements.find((item) => item.variable_code === variable.code);
        const adopted = inputProvision(requirement, catalog).entry;
        const anotherScale = adopted && adopted.unit_kind !== entry.unit_kind;
        const label = anotherScale ? "已保存历史来源，请采用新版模板新建研究" : plan.pending_input_bindings?.includes(variable.code) ? "待绑定计算用途" : reportOnly ? "已选为报告汇总" : role === "target" ? "已选为主要输出" : ["covariate", "driver"].includes(role) ? "已选为研究资料" : "已在方案中采用";
        const selected = element("button", "button button-secondary", label); selected.type = "button"; selected.disabled = true;
        selected.dataset.inputRole = adoptionRole || role;
        card.append(element("p", "input-channel-pending", "不能重复添加；需要更换用途时，请先调整原选择。"), selected);
        if (entry.daily_aggregation_options?.length && adopted === entry) {
          const field = dailyAggregationField(entry, requirement.daily_aggregation);
          const input = field.querySelector("select");
          const initial = input.value;
          const save = element("button", "button button-secondary", "实施日内聚合");
          save.type = "button"; save.disabled = true; save.dataset.saveDailyAggregation = "";
          input.addEventListener("change", () => { save.disabled = !input.value || input.value === initial; });
          save.addEventListener("click", () => {
            const draft = structuredClone(getDefinition());
            const current = draft.collection_requirements.find((item) => item.variable_code === variable.code);
            if (inputProvision(current, catalog).entry !== entry) return;
            current.daily_aggregation = input.value;
            onEdit(draft); render();
            notify("已更新「" + variable.name + "」的日内聚合。");
          });
          card.append(field, save);
        }
        host.append(card); continue;
      }
      if (!canAddInput(entry)) {
        const unavailable = element("button", "button button-secondary", entry.selectable ? "采样尺度待适配" : "待接入");
        unavailable.type = "button"; unavailable.disabled = true;
        card.append(unavailable); host.append(card); continue;
      }
      const roles = adoptionRole ? [adoptionRole] : entry.source.binding?.value_nature === "observed" ? ["covariate", "target"] : ["covariate"];
      if (roles.some((role) => inputPlacement(getDefinition(), entry, role, getRecords()).reason)) {
        card.append(element("p", "input-channel-pending", "可以先加入草稿，再在输入与建模关系中确认计算用途。"));
      }
      const selectors = {};
      for (const [name, schema] of Object.entries(entry.source.selection_schema.properties)) {
        const names = { depth: "土层深度", statistic: "统计方式", spatial_aggregation: "同景有效像元空间聚合" };
        const label = element("label", "", names[name] || name), select = element("select");
        select.add(new Option("请选择", ""));
        for (const value of schema.enum) select.add(new Option(name === "spatial_aggregation" ? spatialAggregations[value] : value === "mean" ? "均值" : value, value));
        select.addEventListener("change", () => { selectors[name] = select.value; });
        label.append(select); card.append(label);
      }
      let aggregation = null;
      if (entry.daily_aggregation_options?.length) {
        const label = dailyAggregationField(entry, entry.daily_aggregation_options[0]);
        card.append(label);
        aggregation = label.querySelector("select");
      }
      const actions = element("div", "input-adopt-actions");
      for (const role of roles) {
        const add = element("button", "button button-secondary", role === "target" ? "添加为预测输出" : role === "report" ? "添加为报告汇总指标" : "添加为模型输入");
        add.type = "button"; add.dataset.inputRole = role;
        add.setAttribute("aria-label", "将" + variable.name + add.textContent);
        add.addEventListener("click", async () => {
          if (selectedVariable(entry)) { notify("该指标已在研究资料或目标指标中，不能重复添加。"); render(); return; }
          const dailyAggregation = aggregation?.value;
          for (const button of actions.querySelectorAll("button")) button.disabled = true;
          try {
            const configured = await configure({ key: entry.key, selectors, role: role === "report" ? "covariate" : role });
            if (!applicable(entry) || adoptionRole && adoptionRole !== role) throw new Error("当前作物或指标用途已变化，请重新选择。");
            if (dailyAggregation) configured.requirement = { ...configured.requirement, daily_aggregation: dailyAggregation };
            const plan = structuredClone(getDefinition()), records = getRecords();
            const current = inputPlacement(plan, entry, role, records);
            addSystemInput(plan, configured, current.port, records, role === "report", current);
            onEdit(plan); render();
            notify("已加入「" + variable.name + "」" + (current.reason ? "草稿，待绑定计算用途。" : "，单位与来源已固定。"));
          } catch (error) { notify(error.message); }
          finally { for (const button of actions.querySelectorAll("button")) button.disabled = !canAddInput(entry); }
        }); actions.append(add);
      }
      card.append(actions); host.append(card);
    }
    if (!filtered.length) {
      const message = !query && getCropIndicators?.() != null ? "当前作物在此分类暂无适用指标。" : "此类别中没有匹配指标。";
      host.append(element("p", "modeling-muted", children.find((child) => child.code === subcategory)?.count === 0 ? "此分类暂时没有可选指标，待真实来源和科学单位确认后提供。" : message));
    }
  }
  const tabs = document.getElementById("input-categories");
  for (const item of catalog.categories) {
    const button = element("button", "button button-secondary", item.name + " · " + counts(catalog.items.filter((entry) => entry.category === item.code))); button.type = "button";
    button.dataset.category = item.code; button.setAttribute("aria-pressed", String(category === item.code));
    button.addEventListener("click", () => { category = item.code; subcategory = ""; render(); });
    tabs.append(button);
  }
  document.getElementById("input-catalog-search").addEventListener("input", (event) => { query = event.target.value.toLowerCase().trim(); render(); });
  for (const id of ["open-indicator-library", "open-output-library", "open-report-library"]) {
    const control = document.getElementById(id); if (control) control.disabled = false;
  }
  render(); return { render, setAdoptionRole(role) { adoptionRole = role; if (role === "report") { category = "manual"; subcategory = ""; } render(); } };
}
