import { element } from "./visuals.js?v=continuous1";
import { derivedModelInputs, editStudy, formatUnit, studySettings, inputUsageRows, resourceInputs, productRows, matchesStudyTemplate, studyInputDetails } from "./modeling.js?v=flow-contracts1";
export { inputUsageRows } from "./modeling.js?v=flow-contracts1";
import { issueMessage } from "./panels.js?v=model-settings2";
import { researchTitle, researchQuestion } from "./study-library.js?v=flow-contracts1";
import { inputName, inputProvision, observationScopes } from "./input-provision.js?v=fixed-sampling1";
import { calendarAxes } from "./calendar-axis.js?v=continuous1";
import { selectableMethodNodes, trainingPreparationNames } from "./methods.js?v=curve-cardinality1";
import { collectionSignature, dailyAggregationName, mountCollectionSettings } from "./collection-settings.js?v=static-training1";
import { clearPendingInput, confirmPendingInput, pendingInputPlacement } from "./system-inputs.js?v=flow-contracts1";

const sectionNames = new Map([
  ["basic", "研究目标"], ["inputs", "模型输入与观测口径"], ["calculation", "计算与检验设置"],
]);
const sections = [...sectionNames.keys()];
const researchObjectives = { association: "探索关联", prediction: "预测", treatment_effect: "估计处理效应", mechanistic: "机理与情景" };
const stages = ["select", "basic", "inputs", "calculation", "sampling", "review", "initialize"];
const byId = (id) => document.getElementById(id);
const samplingKey = (plan) => plan?.collection_plan ? JSON.stringify([collectionSignature(plan), plan.collection_plan, plan.observation_windows, plan.collection_timing, plan.observation_alignment]) : null;

function reviewSection(issue, plan) {
  const [section, index] = issue.path || [];
  if (issue.type === "pending_input_binding") return "inputs";
  if (["name", "question", "objective", "responsible_user_id", "crop_code", "crop_variety_no"].includes(section)) return "basic";
  if (section === "variables") return plan.variables[index]?.role === "target" ? "basic" : "inputs";
  if (section === "collection_requirements") return "inputs";
  if (["collection_plan", "observation_windows", "collection_timing", "observation_alignment"].includes(section)) return "sampling";
  if (section === "evaluation" && index === "target_codes") return "basic";
  if (section === "evaluation") return "calculation";
  return "calculation";
}

export function changeInputRole(plan, code, role, records = new Map()) {
  const draft = structuredClone(plan), row = inputUsageRows(draft, records).find((r) => r.variable.code === code);
  if (!row?.editable || !["target", "covariate"].includes(role)) throw new Error("此用途由当前组件合同决定，请在组件设置中修改。");
  const binding = draft.collection_requirements.find((r) => r.variable_code === code)?.catalog_binding;
  if (role === "target" && binding && binding.value_nature !== "observed") throw new Error("预测目标必须采用实测来源。");
  const context = studySettings(draft, records);
  if (context) {
    const targets = context.parameters.targets.filter((c) => c !== code), features = context.parameters.features.filter((c) => c !== code);
    (role === "target" ? targets : features).push(code);
    return editStudy(draft, { targets, features }, records);
  }
  row.variable.role = role;
  draft.evaluation.target_codes = draft.variables.filter((v) => v.role === "target").map((v) => v.code);
  return draft;
}

function ioTable(title, labels) {
  const view = element("table", "research-table"); view.setAttribute("aria-label", title);
  const head = element("thead"), heading = element("tr"), body = element("tbody");
  for (const label of labels) { const cell = element("th", "", label); cell.scope = "col"; heading.append(cell); }
  head.append(heading); view.append(head, body);
  const wrap = element("div", "research-table-wrap"); wrap.append(view);
  return { wrap, body };
}

function readonlyInputTable(title, items, sample = null) {
  const labels = ["数据项", "数据提供方式", "科学单位", "当前用途"];
  if (sample) labels.push("合成示例值");
  const { wrap, body } = ioTable(title, labels);
  for (const item of items) {
    const line = element("tr"); line.dataset.variableCode = item.code; if (item.port) line.dataset.inputPort = item.port;
    for (const content of [item.name, item.source, formatUnit(item.unit) || "—", item.use]) line.append(element("td", "", content));
    if (sample) line.append(element("td", "", String(sample[item.code] ?? "—")));
    body.append(line);
  }
  return wrap;
}

function showFacts(host, facts) {
  host.replaceChildren();
  for (const [label, value] of facts) {
    const row = element("dl");
    row.append(element("dt", "", label), element("dd", "", value));
    host.append(row);
  }
}

export function mountWizard({ getDefinition, getRecords, getMethod, getInputCatalog, getInspection, onEdit, onExample, onTechnical, onChooseIndicators, onSave, validate, request, onCropChange }) {
  const initial = location.hash.slice(1).split("/");
  const previousResultsPage = initial[0] === "configure" && initial[1] === "outputs";
  let stage = previousResultsPage ? "review" : initial[0] === "configure" ? "configure" : stages.includes(initial[0]) ? initial[0] : "select";
  const legacySections = { sources: "inputs", samples: "inputs", validation: "calculation" };
  let section = previousResultsPage ? "calculation" : legacySections[initial[1]] || (sections.includes(initial[1]) ? initial[1] : "basic");
  let template = "growth", table = null, dataKind = "user_supplied", checkedPlan = null, checking = false;
  let templateInfo = null, saving = false, confirmedSampling = samplingKey(getDefinition());
  const saveControl = byId("wizard-save-design");
  saveControl.disabled = !onSave;
  const stageBar = document.querySelector(".wizard-stages");
  function revealCurrentStep() {
    const active = stageBar?.querySelector('[aria-current="step"]');
    if (!active || stageBar.scrollWidth <= stageBar.clientWidth) return;
    const box = active.getBoundingClientRect(), viewport = stageBar.getBoundingClientRect();
    stageBar.scrollLeft += box.left - viewport.left - (viewport.width - box.width) / 2;
  }
  if (globalThis.ResizeObserver && stageBar) new ResizeObserver(revealCurrentStep).observe(stageBar);
  const collection = mountCollectionSettings({ getDefinition, onEdit, request, getInputCatalog, onCropChange, requiresCrop, cropPolicy, removeTarget,
    onIssue(sectionName) { navigate("configure", sectionName); if (sectionName === "basic") byId("wizard-crop").focus(); },
    promoteTarget(code) {
      try { error(""); onEdit(changeInputRole(getDefinition(), code, "target", getRecords())); }
      catch (exc) { error(exc.message); render(); }
    },
  });

  function cropPolicy() { return templateInfo?.crop_policy || null; }
  function requiresCrop(plan) { return plan?.layout?.crop_required === true || Boolean(cropPolicy()?.required); }
  function variableLabel(plan, code) {
    const variable = plan.variables.find((item) => item.code === code);
    return variable ? `${inputName(plan, code, getInputCatalog?.())} · ${formatUnit(variable.unit)}` : code;
  }

  function checkCrop(plan) {
    if (requiresCrop(plan) && !plan.crop_code) throw new Error("请选择研究方案的作物类型。");
    const policy = cropPolicy();
    if (policy && !policy.crops.some((item) => item.crop_code === plan.crop_code)) throw new Error("请选择当前模板支持的作物类型。");
  }

  function error(message) {
    byId("wizard-error").textContent = message || "";
    byId("wizard-error").hidden = !message;
  }
  function navigate(nextStage, nextSection = section) {
    if (nextStage === "configure") nextStage = nextSection;
    if (sections.includes(nextStage)) nextSection = nextStage;
    const changed = nextStage !== stage || nextSection !== section;
    stage = nextStage; section = nextSection; error("");
    for (const name of ["select", "configure", "review", "sampling", "initialize"]) byId("wizard-" + name).hidden = name === "configure" ? !sections.includes(stage) : stage !== name;
    for (const button of document.querySelectorAll("[data-stage]")) {
      if (button.dataset.stage === stage) {
        button.setAttribute("aria-current", "step");
        byId("wizard-stage-title").textContent = button.lastChild.textContent.trim();
      } else button.removeAttribute("aria-current");
    }
    revealCurrentStep();
    byId("return-model-center").hidden = stage === "select";
    for (const panel of document.querySelectorAll("[data-wizard-section]")) panel.hidden = panel.dataset.wizardSection !== section;
    byId("wizard-position").textContent = sectionNames.get(section);
    byId("wizard-context-section").textContent = byId("wizard-position").textContent;
    byId("wizard-next").textContent = section === "calculation" ? "下一步 · 观察与采集计划 →" : "下一步 →";
    const url = new URL(location.href); url.hash = stage;
    history.replaceState(history.state, "", url);
    render();
    if (stage === "sampling") collection.open(getDefinition());
    if (changed) byId("workspace").scrollIntoView?.({ block: "start" });
  }
  function draftField(key, value) {
    const draft = structuredClone(getDefinition());
    if (key === "success_criteria") draft.evaluation[key] = value;
    else if (value === undefined) delete draft[key];
    else draft[key] = value;
    onEdit(draft);
  }
  function removeVariable(draft, code) {
    draft.variables = draft.variables.filter((variable) => variable.code !== code);
    draft.collection_requirements = draft.collection_requirements.filter((requirement) => requirement.variable_code !== code);
    draft.evaluation.target_codes = draft.evaluation.target_codes.filter((target) => target !== code);
    clearPendingInput(draft, code);
    if (draft.report?.summaries) draft.report.summaries = draft.report.summaries.filter((item) => item.variable_code !== code);
    for (const recipe of Object.values(draft.input_recipes)) if (recipe.variable_codes) recipe.variable_codes = recipe.variable_codes.filter((item) => item !== code);
    delete draft.collection_plan;
    return draft;
  }
  function removeTarget(code) {
    try {
      const draft = getDefinition(), context = studySettings(draft, getRecords());
      if (context && context.parameters.targets.includes(code)) {
        if (context.parameters.targets.length === 1) throw new Error("请先添加替代目标，再移除当前唯一目标。");
        onEdit(editStudy(draft, { targets: context.parameters.targets.filter((target) => target !== code) }, getRecords()));
      } else onEdit(removeVariable(draft, code));
    } catch (exc) { error(exc.message); }
  }
  function pendingActions(plan, variable, action) {
    const records = getRecords(), catalog = getInputCatalog?.();
    const placement = pendingInputPlacement(plan, variable.code, catalog, records);
    function confirm(options) {
      try { error(""); onEdit(confirmPendingInput(getDefinition(), variable.code, getInputCatalog?.(), getRecords(), options)); }
      catch (exc) { error(exc.message); }
    }
    function button(label, handler) {
      const control = element("button", "text-button", label);
      control.type = "button";
      control.addEventListener("click", handler);
      action.append(control);
    }
    action.append(element("span", "usage-chip", "待绑定计算用途"));
    if (placement.reason) action.append(element("small", "field-note", placement.reason));
    if (placement.choices?.length) {
      const select = element("select");
      select.setAttribute("aria-label", "选择计算入口");
      select.add(new Option("选择计算入口", ""));
      for (const [index, item] of placement.choices.entries()) {
        const port = plan.composition.inputs.find((input) => input.code === item.port);
        const node = plan.composition.nodes.find((entry) => entry.code === item.node);
        const method = records.get(`${node.component.code}@${node.component.revision}`)?.definition.name || node.code;
        select.add(new Option(`${port?.name || item.port} · ${method}`, String(index)));
      }
      select.addEventListener("change", () => {
        if (select.value !== "") confirm({ choice: placement.choices[Number(select.value)] });
      });
      action.append(select);
    } else if (!placement.reason) button("确认计算绑定", () => confirm());
    else if (onTechnical) button("查看组件输入", () => onTechnical());
    if (placement.canSummarize) button("改为报告汇总", () => confirm({ reportOnly: true }));
  }
  function roleTable(plan) {
    const inputHost = byId("wizard-role-table"), outputHost = byId("wizard-output-table"), rows = inputUsageRows(plan, getRecords(), getInspection?.());
    const details = [...studyInputDetails(plan, templateInfo).values()].flat();
    const nativeInputs = details.filter((item) => item.kind === "input");
    const nativeTargets = details.filter((item) => item.kind === "target");
    const expanded = new Set([...document.querySelectorAll(".input-provision details[open]")].map((item) => item.closest("[data-variable-code]")?.dataset.variableCode));
    inputHost.replaceChildren(); outputHost.replaceChildren();
    if (dataKind === "synthetic") for (const host of [inputHost, outputHost]) host.append(element("p", "input-channel-pending", "当前数据为合成示例；下列说明是正式研究的数据提供要求，不表示已经获取真实资料。"));
    const training = plan.purpose === "train", summaryCodes = new Set((plan.report?.summaries || []).map((item) => item.variable_code));
    const summaryRows = rows.filter((row) => summaryCodes.has(row.variable.code));
    const pending = new Set(plan.pending_input_bindings || []);
    const modelRows = rows.filter((row) => !pending.has(row.variable.code) && !summaryCodes.has(row.variable.code));
    const preparationRows = modelRows.filter((row) => row.preparation?.length);
    const directRows = modelRows.filter((row) => !row.preparation?.length);
    const groups = training ? [
      ["input", "模型输入 X", "直接进入模型的已知条件。", directRows.filter((r) => r.role === "covariate")],
      ["output", "预测输出", "希望模型预测的指标。训练和验证时需要提供对应实测值；预测时由模型生成。", directRows.filter((r) => r.role === "target")],
      ["other", "尚未用于计算的资料", "可在计算与检验设置中配置用途。", directRows.filter((r) => !["target", "covariate"].includes(r.role))],
    ] : [["input", "研究输入", "提供给当前方法分析、拟合或模拟的资料。", directRows]];
    if (preparationRows.length) groups.push(["preparation", "资料处理所需输入", "提供给前置计算步骤，用于生成或配对模型资料。", preparationRows]);
    if (pending.size) groups.push(["pending", "待绑定的指标", "确认计算入口，或调整指标用途后再检查方案。", rows.filter((r) => pending.has(r.variable.code))]);
    if (summaryRows.length) groups.push(["report", "仅报告汇总", "此类指标不会进入模型输入和训练目标。", summaryRows]);
    for (const [code, title, description, items] of groups) {
      if (code === "other" && !items.length) continue;
      if (code === "input" && !items.length && (nativeInputs.length || calendarAxes(plan).length)) continue;
      const host = code === "output" ? outputHost : inputHost;
      const group = element("section", "model-io-group"); group.dataset.ioGroup = code;
      const heading = element("h3", "", title); heading.id = "model-io-" + code;
      group.setAttribute("aria-labelledby", heading.id);
      group.append(heading, element("p", "modeling-muted", description));
      if (!items.length) { group.append(element("p", "information-note", code === "output" ? "点击上方添加目标指标，选择希望预测的生长指标。" : "点击上方添加研究资料，选择本研究可提供的已知条件。")); host.append(group); continue; }
      const { wrap, body } = ioTable(title, ["数据项", "数据提供方式", "科学单位", training ? "训练时提供" : "当前用途", training ? "预测时提供" : "计算时提供", "调整"]);
      for (const row of items) {
        const line = element("tr"), action = element("td"); line.dataset.variableCode = row.variable.code;
        const requirement = plan.collection_requirements.find((r) => r.variable_code === row.variable.code);
        const provision = inputProvision(requirement, getInputCatalog?.()), source = element("td", "input-provision");
        source.append(element("strong", "", provision.label));
        if (requirement?.unit_kind) source.append(element("small", "", observationScopes[requirement.unit_kind] || requirement.unit_kind));
        const disclosure = element("details");
        disclosure.open = expanded.has(row.variable.code);
        const summary = element("summary", "text-button", "查看来源");
        summary.setAttribute("aria-label", "查看" + row.variable.name + "来源");
        disclosure.append(summary);
        for (const detail of provision.details) disclosure.append(element("small", "", detail));
        if (requirement?.daily_aggregation || provision.entry?.daily_aggregation_options?.length) {
          disclosure.append(element("small", "", "同日多条观测 · " + dailyAggregationName(requirement.daily_aggregation, code === "report")));
        }
        source.append(disclosure);
        const observed = !requirement?.catalog_binding || requirement.catalog_binding.value_nature === "observed";
        if (code === "pending") {
          pendingActions(plan, row.variable, action);
          if (!row.used) {
            const remove = element("button", "text-button", "移除指标"); remove.type = "button";
            remove.addEventListener("click", () => onEdit(removeVariable(getDefinition(), row.variable.code))); action.append(remove);
          }
        } else if (code === "preparation") {
          action.append(element("span", "usage-chip", row.preparation.join("、")));
        } else if (code === "output" || plan.evaluation.target_codes.includes(row.variable.code)) {
          action.append(element("span", "usage-chip", "在研究目标调整"));
        } else if (code === "report") {
          const remove = element("button", "text-button", "移除汇总指标"); remove.type = "button";
          remove.addEventListener("click", () => onEdit(removeVariable(getDefinition(), row.variable.code)));
          action.append(remove);
        } else if (!row.used) {
          const configure = element("button", "text-button", "配置用途"); configure.type = "button";
          configure.addEventListener("click", () => navigate("configure", "calculation")); action.append(configure);
          const referenced = Object.values(plan.input_recipes).some((recipe) => recipe.kind === "configuration" && Object.values(recipe.value).some((value) => value === row.variable.code || Array.isArray(value) && value.includes(row.variable.code)));
          const remove = element("button", "text-button", "移除资料"); remove.type = "button";
          remove.disabled = referenced || plan.composition.nodes.some((node) => !getRecords().has(node.component.code + "@" + node.component.revision));
          if (referenced) remove.title = "当前参数仍引用此指标，请先在计算与检验设置中调整引用。";
          remove.addEventListener("click", () => onEdit(removeVariable(getDefinition(), row.variable.code))); action.append(remove);
        } else if (!plan.composition.nodes.length) {
          const remove = element("button", "text-button", "移除资料"); remove.type = "button";
          remove.addEventListener("click", () => onEdit(removeVariable(getDefinition(), row.variable.code)));
          action.append(remove);
        } else action.append(element("span", "usage-chip", training && !observed ? "仅可作为输入" : "当前方法已采用"));
        line.append(element("td", "", provision.entry?.variable.name || row.variable.name), source, element("td", "", formatUnit(row.variable.unit)),
          element("td", "", code === "pending" ? row.variable.role === "target" ? "拟作为实测目标" : "拟作为模型输入" : code === "preparation" ? "提供原始资料" : code === "report" ? "仅报告使用" : !training ? row.used ? row.analysis ? "分析资料" : row.role === "target" ? "实测目标" : "计算输入" : "尚未用于计算" : row.train ? row.role === "target" ? "实测值" : "输入记录" : "不参与训练"),
          element("td", "", code === "pending" ? "待确认" : code === "report" ? "不参与预测" : !training ? row.used ? "需要提供" : "不参与计算" : row.application ? "需要提供" : row.role === "target" ? "模型生成" : "不参与预测"), action);
        body.append(line);
      }
      group.append(wrap); host.append(group);
    }
    const derived = derivedModelInputs(plan, getRecords(), getInspection?.());
    if (derived.length) {
      const title = "派生的模型输入", group = element("section", "model-io-group");
      group.dataset.ioGroup = "derived";
      const items = derived.map((item) => ({ ...item, use: item.phases.has("training") && item.phases.has("application")
        ? "训练与预测时自动生成" : "由前置步骤生成" }));
      group.append(element("h3", "", title), readonlyInputTable(title, items));
      inputHost.append(group);
    }
    if (nativeInputs.length) {
      const title = nativeTargets.length || training ? "模型输入 X" : "研究输入";
      const label = rows.length ? "指定资料中的" + title : title;
      const group = element("section", "model-io-group"); group.dataset.ioGroup = "input";
      group.append(element("h3", "", label), readonlyInputTable(label, nativeInputs)); inputHost.append(group);
    }
    for (const axis of calendarAxes(plan)) {
      const card = element("section", "model-io-group"); card.dataset.platformDateAxis = axis.code;
      card.append(element("h3", "", "时间轴 · 平台日期驱动"), element("p", "", "平台根据每条观测记录的日期自动换算时间坐标。按原记录日期建模，无需另采时间轴。"));
      inputHost.append(card);
    }
    if (nativeTargets.length) {
      const group = element("section", "model-io-group"); group.dataset.ioGroup = "output";
      group.append(element("h3", "", "目标指标（实测参照）"), readonlyInputTable("目标指标（实测参照）", nativeTargets));
      outputHost.append(group);
    } else if (!training) {
      outputHost.append(element("p", "modeling-muted", "预期成果可在「计算与检验设置」中查看。"));
    }
  }
  function sampleRecord() {
    return dataKind === "synthetic" ? table?.rows[0] ?? null : null;
  }
  function viewInputExample() {
    const sample = sampleRecord();
    if (!sample) return;
    const plan = getDefinition();
    const dialog = byId("study-input-example"), content = byId("study-input-example-content");
    content.replaceChildren();
    content.append(element("p", "modeling-muted", researchTitle(plan)));
    const observations = new Set(Object.values(plan.input_recipes).filter((recipe) => recipe.kind === "observations").flatMap((recipe) => recipe.variable_codes));
    const rows = inputUsageRows(plan, getRecords()).filter((row) => observations.has(row.variable.code));
    if (rows.length) {
      const items = rows.map(({ variable, role, used }) => ({ ...variable,
        name: inputName(plan, variable.code, getInputCatalog?.()),
        source: inputProvision(plan.collection_requirements.find((requirement) => requirement.variable_code === variable.code), getInputCatalog?.()).label,
        use: role === "target" ? "实测目标" : used ? "计算输入" : "候选资料",
      }));
      content.append(element("p", "information-note", "合成记录 · " + sample.business_date));
      content.append(readonlyInputTable("标准观测字段", items, sample.values));
    }
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute("open", "");
  }
  function plannedProducts(plan) {
    const host = byId("wizard-planned-products"), products = productRows(plan, getRecords());
    host.replaceChildren();
    if (!products.length) host.append(element("p", "modeling-muted", "选择计算方式并配置输出后，可在这里核对成果。"));
    for (const product of products) {
      const row = element("div", "product-row");
      row.append(element("strong", "", product.name), element("p", "", product.description));
      host.append(row);
    }
  }
  function review(plan, methodNames) {
    const host = byId("wizard-review-summary");
    byId("wizard-view-flow").hidden = !plan.composition.nodes.length;
    const context = studySettings(plan, getRecords()), used = inputUsageRows(plan, getRecords()), targets = context?.parameters.targets || plan.evaluation.target_codes;
    const resources = resourceInputs(plan, getRecords()).filter((item) => item.recipe.kind !== "configuration"), products = productRows(plan, getRecords());
    const data = table ? (dataKind === "synthetic" ? "示例观测数据" : "标准观测记录") + " · " + table.rows.length + " 条 · " + table.columns.length + " 项指标" : resources.some((item) => item.recipe.kind === "artifact") ? "已引用方案资料，尚未核验本次运行数据；请核对项目的数据来源" : "尚未提供本次运行观测数据（不影响检查设计定义）";
    const evaluation = getInspection?.()?.evaluation;
    const percent = evaluation?.training_percent;
    const strategy = percent != null ? `按观测日期划分 · 训练 ${percent}% / 验证 ${100 - percent}%`
      : evaluation?.strategy === "configured_window" ? "按方案指定的验证窗口"
      : context?.parameters.training_end ? "按已保存日期留出，训练至 " + context.parameters.training_end
      : "按方案与组件声明";
    const metrics = evaluation?.metrics.filter((metric) => metric.selected !== false).map((metric) => metric.name);
    showFacts(host, [
      ["研究问题", plan.question || "尚未填写"], ["当前方法", methodNames || "尚未建立模型"],
      ["目标指标与成果", [...targets.map((c) => variableLabel(plan, c)), ...products.map((product) => product.name)].join("、") || "尚未配置成果"],
      ["研究资料", [...used.map((r) => variableLabel(plan, r.variable.code)), ...resources.map((item) => item.port.name + (item.recipe.kind === "deferred" ? "（待配置/接入）" : ""))].join("、") || "尚未配置研究资料"],
      ["输入数据", data], ["评价方式", strategy], ["评价与结论适用范围", plan.evaluation.success_criteria || "待填写"],
      ["观察周期", plan.observation_windows?.map((row) => row.start_month_day + " 至 " + (row.start_month_day > row.end_month_day ? "次年 " : "") + row.end_month_day).join("；") || "沿用历史采集窗口"],
      ["采集安排", (plan.collection_plan || []).filter((row) => row.enabled).map((row) => (row.interval_days ? `每 ${row.interval_days} 天` : "按指标或事件规则") + (row.local_time ? " · " + row.local_time : "") + (row.growth_stages?.mode === "selected" ? ` · ${row.growth_stages.stage_codes.length} 个指定阶段` : " · 全周期")).join("；") || "待确认"],
      ...(metrics?.length ? [["评价指标", metrics.join("、")]] : []),
    ]);
  }
  function render() {
    const plan = getDefinition(); if (!plan) return;
    byId("wizard-objective").value = researchObjectives[plan.objective] || "待确认";
    for (const [id, value] of [["wizard-name", researchTitle(plan)], ["wizard-question", researchQuestion(plan)], ["wizard-responsible-user-id", plan.responsible_user_id], ["wizard-success", plan.evaluation.success_criteria]]) {
      if (document.activeElement !== byId(id)) byId(id).value = value || "";
    }
    const marker = plan.layout?.study_template;
    const matches = matchesStudyTemplate(plan, templateInfo);
    byId("wizard-template-version").value = !marker ? "自定义" : matches ? templateInfo.title + " · v" + templateInfo.revision : "模板版本待加载";
    const fixed = matches && templateInfo.input_policy?.mode === "approved_dataset";
    byId("open-indicator-library").hidden = fixed;
    byId("open-system-example").hidden = !sampleRecord();
    byId("open-output-library").hidden = fixed || plan.purpose !== "train";
    byId("open-report-library").hidden = fixed;
    const nodes = plan.composition.nodes, registered = getRecords();
    const records = nodes.map((n) => registered.get(n.component.code + "@" + n.component.revision));
    const methods = nodes.map((node) => getMethod?.(node.component));
    const stepNames = records.map((record, index) => methods[index]?.name || record?.definition.name || "准确组件");
    const training = plan.purpose === "train", models = new Set(selectableMethodNodes(plan, registered));
    const methodNames = stepNames.filter((_, index) => training ? models.has(nodes[index])
      : !records[index]?.definition.configuration.research_model?.automatic_date_axis).join("、");
    byId("wizard-method-label").textContent = training ? "当前训练模型" : "当前计算方式";
    byId("wizard-method").textContent = methodNames || "尚未选择计算方法";
    const preparation = trainingPreparationNames(plan, registered).join("、");
    byId("wizard-method-preparation").hidden = !preparation;
    byId("wizard-method-preparation").textContent = preparation ? "资料处理：" + preparation : "";
    const reusable = records.some((record) => (record?.research_contract.capabilities || record?.definition.configuration.research_model?.execution)?.state_output);
    byId("wizard-method-note").textContent = reusable
      ? "可以先保存方案，收集到观测资料后再开始训练。" : "在下方查看这项研究如何从资料得到结果。";
    const inspection = getInspection?.();
    const enabled = records.length && records.every((record, index) => (methods[index]?.execution || record?.research_contract.execution.status) === "available");
    byId("wizard-method-state").textContent = !records.length ? "待选择" : inspection?.checks.operation.status === "blocked" ? "操作不兼容" : enabled ? "制品已登记 · 启动前检查" : "可设计 · 运行待启用";
    byId("wizard-method-state").dataset.state = enabled ? "ready" : "pending";
    if (checkedPlan && checkedPlan !== JSON.stringify(plan)) {
      checkedPlan = null;
      byId("wizard-check-result").replaceChildren(); byId("wizard-save-result").replaceChildren();
    }
    byId("wizard-context-outputs").textContent = plan.evaluation.target_codes.map((code) => variableLabel(plan, code)).join("、") || "待选择";
    byId("wizard-crop").required = requiresCrop(plan);
    byId("wizard-crop-required").hidden = !requiresCrop(plan);
    roleTable(plan); plannedProducts(plan);
    review(plan, stepNames.join("、")); collection.render(plan);
    byId("study-run").textContent = plan.purpose === "explore" ? "检查并开始分析" : plan.purpose === "simulate" ? "检查并开始模拟" : "检查并开始训练";
  }
  async function check({ finalize = false } = {}) {
    if (checking) return false;
    try { checkCrop(getDefinition()); }
    catch (exc) { navigate("configure", "basic"); error(exc.message); byId("wizard-crop").focus(); return false; }
    checking = true; byId("wizard-check").disabled = true; error("");
    byId("wizard-next-sampling").disabled = true;
    const snapshot = getDefinition(), fingerprint = JSON.stringify(snapshot), host = byId("wizard-check-result");
    checkedPlan = fingerprint;
    host.replaceChildren(element("p", "information-note", "正在核对准确组件、变量用途与连接…"));
    try {
      const result = await validate(snapshot);
      if (fingerprint !== JSON.stringify(getDefinition())) throw new Error("检查期间方案已变化，请重新检查当前方案。");
      host.replaceChildren();
      if (!result.valid) {
        if (stage !== "review") navigate("review");
        const list = element("div", "check-issues");
        list.append(element("strong", "", "请先补齐以下配置"));
        for (const issue of result.issues) {
          const node = snapshot.composition.nodes.find((node) => node.code === issue.node);
          const item = element("div", "review-issue"), section = reviewSection(issue, snapshot);
          const criteria = issue.path?.[0] === "evaluation" && issue.path[1] === "success_criteria";
          const edit = element("button", "text-button", section === "sampling" ? "前往采样计划" : "前往" + sectionNames.get(section));
          edit.type = "button";
          edit.addEventListener("click", () => {
            if (section === "sampling") { navigate("sampling"); return; }
            navigate("configure", section);
            if (criteria) byId("wizard-success").focus();
            else document.querySelector('[data-stage="' + section + '"]')?.focus();
          });
          const message = issue.type === "pending_input_binding" ? "「" + inputName(snapshot, snapshot.variables[issue.path[1]].code, getInputCatalog?.()) + "」待绑定计算用途，请确认计算入口或调整指标用途。"
            : criteria ? "请填写评价与结论适用范围。" : issueMessage(issue, node && getRecords().get(node.component.code + "@" + node.component.revision));
          item.append(element("span", "", message), edit);
          list.append(item);
        }
        host.append(list); return false;
      }
      if (finalize && !samplingReady()) return false;
      host.append(element("p", "check-success", "方案配置检查通过，可以保存准确版本。"));
      return true;
    } catch (exc) { error(exc.message); return false; }
    finally { checking = false; byId("wizard-check").disabled = false; byId("wizard-next-sampling").disabled = false; }
  }
  function samplingReady() {
    const plan = getDefinition();
    if (!plan?.crop_code || (confirmedSampling && confirmedSampling === samplingKey(plan) && !collection.blocked())) return true;
    navigate("sampling");
    error("请在第 04 步确认当前采样计划后继续。");
    return false;
  }
  function canLeave() {
    const plan = getDefinition();
    if (section === "basic" && (!plan.name.trim() || !plan.question.trim())) throw new Error("请填写研究方案名称和研究问题。");
    if (section === "basic") checkCrop(plan);
    if (section === "calculation" && !plan.composition.nodes.length) throw new Error("请从模型目录选择适合本研究的方法并完成参数配置。");
  }
  for (const button of document.querySelectorAll("[data-stage]")) button.addEventListener("click", () => {
    if (["sampling", "initialize"].includes(button.dataset.stage) && getDefinition()?.pending_input_bindings?.length) {
      navigate("review"); check();
    } else navigate(button.dataset.stage);
  });
  for (const button of document.querySelectorAll("[data-template]:not(:disabled)")) button.addEventListener("click", () => {
    template = button.dataset.template;
    for (const item of document.querySelectorAll("[data-template]")) { item.classList.toggle("selected", item === button); item.setAttribute("aria-pressed", String(item === button)); }
  });
  byId("select-model-next").addEventListener("click", () => { navigate("configure", "basic"); if (template === "custom") onTechnical(); });
  byId("wizard-back").addEventListener("click", () => section === "basic" ? navigate("select") : navigate("configure", sections[sections.indexOf(section) - 1]));
  byId("wizard-next").addEventListener("click", () => {
    try { canLeave(); section === "calculation" ? navigate("sampling") : navigate("configure", sections[sections.indexOf(section) + 1]); }
    catch (exc) { error(exc.message); }
  });
  byId("wizard-edit-again").addEventListener("click", () => navigate("sampling"));
  byId("wizard-back-review").addEventListener("click", () => navigate("calculation"));
  byId("wizard-edit-sampling").addEventListener("click", () => navigate("sampling"));
  byId("wizard-select-crop").addEventListener("click", () => { navigate("configure", "basic"); byId("wizard-crop").focus(); });
  byId("wizard-restore-template-crop").addEventListener("click", () => {
    const policy = cropPolicy();
    if (!policy?.locked) return;
    const plan = getDefinition();
    plan.crop_code = policy.default_crop_code;
    delete plan.collection_plan;
    onEdit(plan);
  });
  byId("wizard-save-draft").addEventListener("click", () => byId("cloud-save").click());
  byId("wizard-check").addEventListener("click", () => check());
  byId("wizard-next-sampling").addEventListener("click", async () => { if (await check({ finalize: true }) && stage === "review") navigate("initialize"); });
  byId("wizard-next-initialize").addEventListener("click", () => {
    if (collection.blocked()) return;
    confirmedSampling = samplingKey(getDefinition());
    navigate("review"); check();
  });
  byId("wizard-view-flow").addEventListener("click", (event) => {
    event.preventDefault(); byId("wizard-review-references").open = true;
    byId("research-flow-section").scrollIntoView?.({ block: "start" });
  });
  saveControl.addEventListener("click", async () => {
    if (saving || !onSave) return;
    saving = true; saveControl.disabled = true;
    try {
      if (!await check({ finalize: true })) return;
      const saved = await onSave();
      if (saved) byId("wizard-save-result").replaceChildren(element("p", "check-success", "研究方案已保存 · " + (saved.version_name || "修订 " + saved.revision) + "。可从已保存的方案重新打开。"));
    } catch (exc) { error(exc.message); }
    finally { saving = false; saveControl.disabled = false; }
  });
  byId("wizard-name").addEventListener("change", (event) => draftField("name", event.target.value));
  byId("wizard-question").addEventListener("change", (event) => draftField("question", event.target.value));
  byId("wizard-responsible-user-id").addEventListener("change", (event) => draftField("responsible_user_id", event.target.value || undefined));
  byId("wizard-success").addEventListener("change", (event) => draftField("success_criteria", event.target.value));
  byId("wizard-standard-example").addEventListener("click", async () => {
    try { await onExample("system"); }
    catch (exc) { error(exc.message); }
  });
  byId("open-system-example").addEventListener("click", viewInputExample);
  byId("close-study-input-example").addEventListener("click", (event) => {
    event.preventDefault();
    const dialog = byId("study-input-example");
    if (dialog.close) dialog.close(); else dialog.removeAttribute("open");
    byId("open-system-example").focus();
  });
  const dialog = byId("indicator-dialog");
  for (const [id, role, title] of [["open-indicator-library", "covariate", "选择模型输入"], ["open-output-library", "target", "选择主要输出"], ["open-report-library", "report", "选择仅用于报告汇总的指标"]]) {
    byId(id).addEventListener("click", () => {
      try { checkCrop(getDefinition()); }
      catch (exc) { navigate("configure", "basic"); error(exc.message); byId("wizard-crop").focus(); return; }
      onChooseIndicators?.(role); byId("indicator-dialog-title").textContent = title;
      if (dialog.showModal) dialog.showModal(); else dialog.setAttribute("open", "");
    });
  }
  byId("close-indicator-library").addEventListener("click", () => { if (dialog.close) dialog.close(); else dialog.removeAttribute("open"); });
  navigate(stage, section);
  return { render, showError: error, check,
    setTemplate(value) { templateInfo = value; render(); },
    loaded() {
      collection.reset();
      confirmedSampling = samplingKey(getDefinition());
      checkedPlan = null; byId("wizard-check-result").replaceChildren(); byId("wizard-save-result").replaceChildren();
      if (getDefinition()?.composition.nodes.length && stage === "select") navigate("configure", "basic");
      else { render(); if (stage === "sampling") collection.open(getDefinition()); }
    },
    reset() { collection.reset(); confirmedSampling = null; checkedPlan = null; byId("wizard-check-result").replaceChildren(); byId("wizard-save-result").replaceChildren(); navigate("select", "basic"); },
    setData(value, kind) { table = value; dataKind = kind; render(); },
    setRun(run) { if (run) navigate("initialize"); },
    openReview() { navigate("review"); },
    openInitialization() { navigate("initialize"); },
    openBasic() { navigate("configure", "basic"); },
    openInputs() { navigate("configure", "inputs"); },
    async beforeRun() { navigate("initialize"); if (!await check({ finalize: true })) throw new Error("请先完成检查与采样计划确认。"); },
  };
}
