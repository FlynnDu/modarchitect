import { element } from "./visuals.js?v=continuous1";

export function mountObservationAlignment(host, { getDefinition, onEdit, onDirty }) {
  let signature, dirty = false;
  let openEditor, cautionByCode = new Map();
  function render(plan) {
    const key = JSON.stringify([plan.purpose, plan.objective, plan.input_recipes, plan.observation_alignment, plan.collection_requirements, plan.evaluation.target_codes, [...cautionByCode]]);
    if (dirty || key === signature) return;
    signature = key;
    host.replaceChildren();
    openEditor = undefined;
    if (!["train", "fit", "explore"].includes(plan.purpose) || Object.values(plan.input_recipes).some((r) => !["observations", "configuration"].includes(r.kind))) return;
    const panel = element("details", "sampling-alignment"), summary = element("summary", "", "数据配对与缺测处理"), form = element("form", "alignment-form");
    panel.open = Boolean(plan.observation_alignment); panel.append(summary);
    panel.append(element("p", "field-note", "默认要求同日完整资料。下列规则用于回顾性建模；跨日输入必须说明允许时效的依据，且需要同一品种、位置和预计生长阶段。不会补造目标值，也不证明历史起报时已取得这些资料。"));
    panel.append(element("p", "field-note", "采用跨日输入的模型暂不开放独立预测。发生灌溉、施肥或其他会使旧值失效的处理时，应保持同日配对；本规则不自动识别管理事件。"));
    const enabled = element("input"); enabled.type = "checkbox"; enabled.checked = Boolean(plan.observation_alignment);
    const label = element("label", "alignment-toggle", "启用明确的配对规则"); label.prepend(enabled); form.append(label);
    const fields = element("fieldset"), missing = element("select");
    for (const [v, name] of [["reject", "有必需资料缺失时等待补齐"], ["exclude", "仅采用完整目标样本，记录排除原因"]]) missing.add(new Option(name, v));
    missing.value = plan.observation_alignment?.incomplete_rows || "reject";
    const missingLabel = element("label", "", "不完整样本"); missingLabel.append(missing); fields.append(missingLabel);
    const targets = new Set(plan.evaluation.target_codes), needed = new Set(Object.values(plan.input_recipes).flatMap((r) => r.kind === "observations" ? r.variable_codes : []));
    const entries = [];
    for (const req of plan.collection_requirements.filter((r) => plan.objective !== "treatment_effect" && r.source === "manual" && ["point", "field_season"].includes(r.unit_kind) && needed.has(r.variable_code) && !targets.has(r.variable_code))) {
      const variable = plan.variables.find((v) => v.code === req.variable_code), prior = plan.observation_alignment?.past_inputs?.find((r) => r.variable_code === req.variable_code);
      const group = element("div", "alignment-input"), age = element("input"), rationale = element("textarea");
      age.type = "number"; age.min = "1"; age.max = "366"; age.step = "1"; age.value = prior?.max_age_days ?? ""; age.placeholder = "留空仅允许同日";
      rationale.value = prior?.rationale || ""; rationale.maxLength = 2000;
      const ageLabel = element("label", "", `${variable?.name || req.variable_code}：最多采用此前几天的值`), reasonLabel = element("label", "", "时效依据与适用限制");
      ageLabel.append(age); reasonLabel.append(rationale); group.append(ageLabel, reasonLabel);
      if (cautionByCode.has(req.variable_code)) group.append(element("p", "field-note sampling-warning", cautionByCode.get(req.variable_code)));
      fields.append(group);
      entries.push({ code: req.variable_code, age, rationale });
    }
    const sync = () => { fields.disabled = !enabled.checked; for (const row of entries) row.rationale.required = enabled.checked && Boolean(row.age.value); };
    sync(); form.addEventListener("input", () => { sync(); dirty = true; onDirty(true); });
    openEditor = (action, code) => {
      panel.open = true;
      if (action === "exclude_incomplete") {
        enabled.checked = true; missing.value = "exclude"; sync(); dirty = true; onDirty(true);
        missing.focus();
      } else {
        const field = enabled.checked ? entries.find((row) => row.code === code)?.age : enabled;
        field?.focus();
      }
      panel.scrollIntoView?.({ block: "nearest" });
    };
    const error = element("p", "wizard-error"); error.hidden = true; error.setAttribute("role", "alert");
    const save = element("button", "button button-primary", "保存配对规则"); save.type = "submit";
    const cancel = element("button", "text-button", "撤销未保存修改"); cancel.type = "button";
    cancel.addEventListener("click", () => { dirty = false; signature = null; onDirty(false); render(getDefinition()); });
    const actions = element("div", "research-actions"); actions.append(save, cancel);
    form.append(fields, error, actions); panel.append(form); host.append(panel);
    form.addEventListener("submit", (event) => {
      event.preventDefault(); error.hidden = true;
      if (!form.reportValidity()) return;
      const next = structuredClone(getDefinition());
      const rules = entries.filter((row) => row.age.value).map((row) => ({ variable_code: row.code, max_age_days: Number(row.age.value), rationale: row.rationale.value.trim() }));
      if (enabled.checked && rules.some((r) => !Number.isInteger(r.max_age_days) || r.max_age_days < 1 || r.max_age_days > 366 || !r.rationale)) { error.hidden = false; error.textContent = "请填写有效整数天数及采用依据。"; return; }
      if (enabled.checked) next.observation_alignment = { ...next.observation_alignment, version: "1.0", purpose: "retrospective", incomplete_rows: missing.value, past_inputs: rules };
      else delete next.observation_alignment;
      dirty = false; signature = null; onDirty(false); onEdit(next); render(next);
    });
  }
  return { render, open(action, code) { openEditor?.(action, code); },
    setFrequencyGuidance(data) {
      const inputs = data?.suggestions?.find((row) => row.action === "configure_past_inputs")?.inputs || [];
      cautionByCode = new Map(inputs.filter((row) => row.caution).map((row) => [row.variable_code, row.caution]));
      render(getDefinition());
    },
    reset() { dirty = false; signature = null; cautionByCode = new Map(); onDirty(false); } };
}
