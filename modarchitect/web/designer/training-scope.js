const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; if (cls) el.className = cls; return el; };

export function featureSelectionPanel(selections, columns = []) {
  const panel = node("section", "", "training-features"), names = new Map(columns.map((c) => [c.code, c.name + " · " + c.unit]));
  panel.append(node("h3", "本次模型使用的因素"));
  for (const selection of selections.filter(Boolean)) {
    const grid = node("div", "", "summary-grid"), active = node("div", "", "metric"), background = node("div", "", "metric");
    active.append(node("strong", "参与拟合"), node("p", selection.active_features.map((code) => names.get(code) || code).join("、") || "无变化输入"));
    background.append(node("strong", "固定背景"));
    for (const [code, value] of Object.entries(selection.constants)) background.append(node("p", (names.get(code) || code) + "：" + value));
    if (!Object.keys(selection.constants).length) background.append(node("p", "无"));
    grid.append(active, background); panel.append(grid);
  }
  panel.append(node("p", "仅根据训练成员判断常量。固定背景完整归档，本次未拟合其独立影响；新资料重新训练时会再次判断。", "caption"));
  return panel;
}

export function trainingScopePanel({ api, studyId, onChanged, report }) {
  const panel = node("section", "", "training-scope"), open = node("button", "配置训练数据范围", "button"); open.type = "button";
  const content = node("div"); content.hidden = true; panel.append(open, content);
  let busy = false;
  const action = async (work) => {
    if (busy) return; busy = true; panel.setAttribute("aria-busy", "true");
    try { await work(); } catch (error) { report(error.message, true); } finally { busy = false; panel.removeAttribute("aria-busy"); }
  };
  open.addEventListener("click", () => action(async () => {
    if (!content.hidden) { content.hidden = true; open.setAttribute("aria-expanded", "false"); return; }
    const data = await api("/training-scope"), scope = data.scope;
    if (data.candidates.find((member) => member.study_id === studyId)?.dataset_role === "independent_test") {
      content.replaceChildren(node("h3", "独立测试地块"), node("p", "该实施仅用于独立测试。请从训练地块的研究入口将它加入独立测试范围；田间采集继续按原计划执行。", "notice"));
      content.hidden = false; open.setAttribute("aria-expanded", "true"); return;
    }
    const selected = new Set(scope?.scope_json.study_ids || [studyId]);
    const independent = new Set(scope?.scope_json.independent_test_study_ids || []);
    content.replaceChildren(node("h3", "参与本次训练的实施"), node("p", "仅列出同一准确研究版本的受权实施。新加入的实施需要明确选中，已封存的数据集与模型保持原样。", "caption"));
    const choices = node("fieldset", "", "training-members"); choices.append(node("legend", "选择地块实施"));
    for (const member of data.candidates) {
      const label = node("label", "", "training-member"), check = node("input"); check.type = "checkbox"; check.value = member.study_id; check.checked = selected.has(member.study_id) || independent.has(member.study_id); check.disabled = member.study_id === studyId;
      const role = node("select"); role.setAttribute("aria-label", member.name + "的数据用途"); role.dataset.studyId = member.study_id;
      for (const [value, text] of [["train", "训练（含时间留出）"], ["independent_test", "独立测试地块"]]) { const option = node("option", text); option.value = value; role.append(option); }
      role.value = independent.has(member.study_id) ? "independent_test" : selected.has(member.study_id) ? "train" : member.dataset_role || "train";
      role.disabled = member.study_id === studyId || member.dataset_role === "independent_test";
      const info = node("span"); info.append(node("strong", member.name), node("small", member.observation_start + " 至 " + member.observation_end + " · " + member.fields.length + " 个地块")); label.append(check, info, role); choices.append(label);
    }
    content.append(choices);
    const method = data.methods.find((entry) => entry.code === "multivariate_linear_training"), upgrade = node("input"); upgrade.type = "checkbox";
    upgrade.checked = Boolean(scope?.scope_json.definition.composition.nodes.some((entry) => entry.component.code === "multivariate_linear_training" && entry.component.revision === 3));
    if (method && method.revision < 3) { const label = node("label", "采用新版线性回归：自动识别固定背景", "training-member"); label.prepend(upgrade); content.append(label); }
    content.append(node("p", "训练地块按日期留出做开发验证。独立测试地块须明确选择，与训练地块及原始观测隔离，只在训练完成后评分；未指定时仅有时间留出。固定背景变化仍需补充代表性资料。", "notice"));
    const actions = node("div", "", "actions"), save = node("button", "保存训练范围", "button primary"), train = node("button", "检查资料并训练", "button");
    save.type = train.type = "button"; train.disabled = !scope;
    let currentScope = scope;
    choices.addEventListener("change", () => { train.disabled = true; }); upgrade.addEventListener("change", () => { train.disabled = true; });
    save.addEventListener("click", () => action(async () => {
      const chosen = [...choices.querySelectorAll('input[type="checkbox"]')].filter((check) => check.checked);
      const roles = new Map([...choices.querySelectorAll("select")].map((select) => [select.dataset.studyId, select.value]));
      const study_ids = chosen.filter((check) => roles.get(check.value) === "train").map((check) => check.value);
      const independent_test_study_ids = chosen.filter((check) => roles.get(check.value) === "independent_test").map((check) => check.value);
      const body = { study_ids, expected_scope_id: currentScope?.scope_id || null, ...(independent_test_study_ids.length ? { independent_test_study_ids } : {}), ...(method && upgrade.checked ? { method: { code: method.code, revision: 3 } } : {}) };
      currentScope = await api("/training-scope", { method: "POST", body }); train.disabled = false;
      report("训练范围已保存，共 " + study_ids.length + " 个实施；尚未启动训练。");
    }));
    train.addEventListener("click", () => action(async () => { const result = await api("/scope-training", { method: "POST" }); report(result.message || (result.run_id ? "训练已提交，可查看实际执行进度。" : "资料尚未就绪。")); await onChanged(); }));
    actions.append(save, train); content.append(actions); content.hidden = false; open.setAttribute("aria-expanded", "true");
  }));
  open.setAttribute("aria-expanded", "false");
  return panel;
}
