import { node, numeric, unit, objectKey, pairedRows, chart, legend } from "./training-charts.js?v=training-detail1";
import { featureSelectionPanel } from "./training-scope.js?v=independent-test1";

const labels = { features: "输入因素 X", targets: "目标 Y", training_end: "训练截止日", fit_intercept: "拟合截距", alpha: "正则强度", n_estimators: "树数量", max_depth: "最大深度", random_state: "随机种子", learning_rate: "学习率", kernel: "核函数", C: "惩罚参数 C", epsilon: "误差容忍 ε", n_neighbors: "邻居数", n_components: "潜变量数", max_iter: "迭代上限" };
const status = { succeeded: "已完成", failed: "失败", queued: "排队中", running: "执行中", submitted: "已调度", dispatching: "投递中", uncertain: "待对账" };
function card(title, subtitle = "", cls = "") { const el = node("section", "", "training-card " + cls), head = node("header"); head.append(node("h3", title), node("p", subtitle, "caption")); el.append(head); return el; }
function table(headings, lines) { const scroll = node("div", "", "table-scroll"), el = node("table"), head = node("thead"), tr = node("tr"); headings.forEach((h) => tr.append(node("th", h))); head.append(tr); el.append(head); const body = node("tbody"); for (const values of lines) { const row = node("tr"); values.forEach((v) => row.append(node("td", v))); body.append(row); } el.append(body); scroll.append(el); return scroll; }
function plot(rows, type, cutoff, scientificUnit) { const viewport = node("div", "", "training-plot"); viewport.tabIndex = 0; viewport.setAttribute("aria-label", "图表，可横向滚动查看"); viewport.append(chart(rows, type, cutoff, scientificUnit)); if (rows.length > 500) viewport.append(node("p", "图表按训练/留出分别等距选取最多500组配对点；评价与明细仍使用全部 " + rows.length + " 组。", "caption")); return viewport; }
const formatDate = (v) => v ? new Date(v).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false }) : "—";
const value = (v, columns) => Array.isArray(v) ? v.map((x) => columns.get(x)?.name || x).join("、") : v === null ? "未设置" : typeof v === "object" ? JSON.stringify(v) : String(v);

function configuration(data, columns) {
  const el = card("训练配置与学习结果", "使用本次运行封存的配置，后续修改方案不会改写这里的参数。");
  for (const entry of data.training_detail?.nodes || []) {
    el.append(node("h4", entry.name + " · 修订 " + entry.component.revision));
    const lines = entry.configurations.flatMap((c) => Object.entries(c.values).map(([k, v]) => [labels[k] || k, value(v, columns)]));
    if (entry.training_cutoff) lines.push(["实际训练截止日", entry.training_cutoff]);
    el.append(table(["参数", "采用值"], lines));
    for (const learned of entry.learned_coefficients) {
      el.append(node("h4", learned.target.name + " · 拟合系数"));
      el.append(table(["项", "系数", "解释"], [["截距", numeric(learned.intercept), "其余因素为0时的数学截距"], ...learned.terms.map((t) => [t.feature.name, numeric(t.coefficient), "因素每增加1 " + unit(t.feature.unit) + "，模型值变化 " + numeric(t.coefficient) + " " + unit(learned.target.unit)])]));
      el.append(node("p", "系数基于原始单位，大小不可直接当作重要性排名，也不代表因果效应。", "caption"));
    }
    if (!entry.learned_coefficients.length) el.append(node("p", "此方法未提供可直接解释的线性系数；模型状态仍按准确制品封存。", "caption"));
  }
  if (!data.training_detail?.nodes?.length) el.append(node("p", "本历史运行尚未提供配置摘要。可保留已有评价结果，参数不可用默认值替代。", "empty"));
  return el;
}

function history(data) {
  const el = card("训练运行记录", "最近20次 · 同一实施与准确训练范围 · 北京时间");
  const filter = node("select"); filter.setAttribute("aria-label", "筛选训练运行状态");
  for (const [v, label] of [["", "全部运行状态"], ["succeeded", "已完成"], ["failed", "失败"], ["queued", "排队中"]]) { const option = node("option", label); option.value = v; filter.append(option); }
  const body = node("div"); el.append(filter, body);
  const draw = () => { const rows = (data.training_detail?.history || []).filter((r) => !filter.value || r.status === filter.value); body.replaceChildren(rows.length ? table(["运行 / 数据集", "状态", "留出 RMSE", "模型", "海豚实例", "创建时间"], rows.map((r) => [r.run_id + " / " + r.dataset_snapshot_id, status[r.status] || r.status, r.evaluation.flatMap((e) => e.metrics.map((m) => m.target + ": " + numeric(m.rmse) + " " + unit(m.unit))).join("；") || "尚无评价", r.model_id || "尚未保存", r.scheduler_id || "尚未调度", formatDate(r.created_at)])) : node("p", "没有匹配的训练记录。", "empty")); };
  filter.addEventListener("change", draw); draw(); return el;
}

export function renderTrainingDetail(host, data) {
  host.replaceChildren(); host.classList.add("training-detail");
  const all = Object.entries(data.results?.training_diagnostics || {}), columns = new Map((data.observations?.columns || []).map((c) => [c.code, c]));
  const heading = card("模型训练成果", "训练拟合与留出预测分别评价，保留实测作为比较依据。", "training-result-heading");
  const controls = node("div", "", "training-filters"), target = node("select"), scope = node("select");
  target.setAttribute("aria-label", "选择训练节点与目标"); scope.setAttribute("aria-label", "选择地块与采样对象");
  for (const [key, entry] of all) for (const column of entry.fitted_values?.columns || []) { const option = node("option", column.name + " · " + unit(column.unit) + (all.length > 1 ? " · " + key : "")); option.value = JSON.stringify([key, column.code]); target.append(option); }
  const targets = node("label", "目标指标"), objects = node("label", "采样对象"); targets.append(target); objects.append(scope); controls.append(targets, objects); heading.append(controls); host.append(heading);
  const analysis = node("div"), settings = configuration(data, columns), records = history(data); analysis.id = "training-results"; settings.id = "training-parameters"; records.id = "training-history";
  const navigation = node("nav", "", "training-section-nav"); navigation.setAttribute("aria-label", "训练详情分区");
  for (const [id, text] of [["training-results", "结果与拟合诊断"], ["training-parameters", "训练参数"], ["training-history", "运行记录"]]) { const anchor = node("a", text); anchor.href = "#" + id; navigation.append(anchor); } heading.append(navigation); host.append(analysis, settings, records);
  const audit = card("数据集与运行追溯", "封存资料可用于复跑和核对，查看页面不会重新拟合。");
  audit.append(table(["内容", "准确身份 / 说明"], [["训练运行", data.run?.run_id || "尚未开始"], ["数据集快照", data.training_detail?.dataset?.dataset_id || "尚未封存"], ["来源快照", data.training_detail?.dataset?.source_count ?? "未记录"], ["资料截止日", data.training_detail?.dataset?.through_date || "未记录"], ["保存模型", data.application?.model_id || "尚未保存"], ["数据性质", ({ user_supplied: "任务验收或用户提供的观测资料", synthetic: "合成验收资料" })[data.training_detail?.dataset?.data_kind] || data.evidence_kind || "未记录"], ["验证边界", data.independent_validation && data.independent_validation.status !== "not_configured" ? "时间留出与独立测试地块分开评分" : "按日期留出；尚未提供独立地块 / 季节测试"], ["训练过程", "当前制品未记录逐轮损失或学习曲线，不能从最终误差反推"]])); host.append(audit);
  if (data.independent_validation) {
    const evidence = data.independent_validation, pane = card("独立地块验证", evidence.recommendation || "仅对已冻结独立测试资料只读评分。");
    pane.append(node("p", ({not_configured: "未指定独立验证地块", pending: "等待独立验证", completed: "独立验证已完成", failed: "独立验证失败"})[evidence.status] || evidence.status));
    pane.append(node("p", (evidence.fields || []).join("、") + " · " + (evidence.independent_test_rows || 0) + " 组独立测试样本", "caption"));
    if (evidence.metric_details?.length) pane.append(table(["目标", "MAE", "RMSE", "R²", "覆盖"], evidence.metric_details.map((m) => [columns.get(m.target)?.name || m.target, numeric(m.mae) + " " + unit(m.unit), numeric(m.rmse) + " " + unit(m.unit), numeric(m.r2), m.rows + " / " + m.expected_rows])));
    host.append(pane);
  }
  if (!all.length) { controls.hidden = true; analysis.append(node("p", data.run?.status === "succeeded" ? "本历史运行没有保存训练拟合诊断，暂不能绘制可信的拟合曲线。" : "完成真实训练并取得诊断回执后，将显示拟合曲线、留出预测与误差分析。", "training-card empty")); const selections = (data.training?.nodes || []).map((entry) => entry.feature_selection).filter(Boolean); if (selections.length) analysis.append(featureSelectionPanel(selections, data.observations?.columns || [])); return; }
  function draw(reset = false) {
    analysis.replaceChildren(); const [key, code] = JSON.parse(target.value), entry = data.results.training_diagnostics[key];
    if (reset) { scope.replaceChildren(); const objects = new Map([...(entry.fitted_values?.rows || []), ...(entry.holdout_values?.rows || [])].map((r) => [objectKey(r), r])), fields = new Set([...objects.values()].map((r) => r.object.field_ref)); for (const [k, r] of objects) { const name = fields.size === 1 && data.business_context?.name ? data.business_context.name : r.object.field_ref; const option = node("option", name + (r.sample ? " / " + r.sample.point_ref + (r.sample.sample_ref !== r.sample.point_ref ? " / " + r.sample.sample_ref : "") : " / 整地块")); option.value = k; scope.append(option); } }
    const rows = pairedRows(data.observations, entry, code, scope.value), scientificUnit = unit(columns.get(code)?.unit), train = entry.training_metrics?.find((m) => m.target === code), held = entry.holdout_metrics?.find((m) => m.target === code), base = entry.baseline?.metrics?.find((m) => m.target === code);
    const metrics = node("div", "", "training-kpis");
    for (const [label, val, note] of [["训练 RMSE", numeric(train?.rmse), "训练集拟合误差"], ["留出 RMSE", numeric(held?.rmse), "未参与拟合的日期"], ["留出 R²", numeric(held?.r2), "可为负值，不截断为0"], ["留出覆盖", held ? held.rows + " / " + held.expected_rows : "—", "全部所选对象 · 已配对 / 应评价"]]) { const tile = node("section", "", "training-kpi"); tile.append(node("p", label), node("strong", val), node("small", note + (label.includes("RMSE") ? " · " + scientificUnit : ""))); metrics.append(tile); } analysis.append(metrics);
    const assessment = node("div", "", "training-assessment");
    const worse = Number.isFinite(held?.rmse) && Number.isFinite(base?.rmse) && held.rmse > base.rmse;
    assessment.append(node("strong", worse ? "留出表现未超过均值基线" : "训练与留出表现需结合验证范围判断"), node("p", "训练 RMSE " + numeric(train?.rmse) + "，留出 RMSE " + numeric(held?.rmse) + "。" + (worse ? "当前模型的留出误差高于简单基线，建议补充代表性样本并检查模型适配。" : "同时核对误差、覆盖和基线，不能仅凭拟合曲线判断精度。")), node("p", entry.interpretation || "单次日期留出不能单独证明或排除过拟合。")); analysis.append(assessment);
    const time = card("实测、拟合与留出预测", "当前采样对象 · 蓝色实测 / 绿色训练拟合 / 橙色虚线留出预测"); time.append(legend(rows), plot(rows, "time", entry.training_cutoff, scientificUnit)); analysis.append(time);
    const grid = node("div", "", "training-chart-grid");
    for (const [type, title, desc] of [["scatter", "实测与模型值对照", "越靠近理想一致线，配对误差越小"], ["residual", "残差与系统偏差", "残差 = 模型值 − 实测值；正值表示高估"]]) { const pane = card(title, desc); pane.append(plot(rows, type, entry.training_cutoff, scientificUnit)); grid.append(pane); } analysis.append(grid);
    const bottom = node("div", "", "training-chart-grid"), dataset = card("数据集与用途", "当前节点全部对象 · 统计实际诊断成员，不将留出称为独立测试");
    const ntrain = entry.fitted_values?.rows.length || 0, nhold = entry.holdout_values?.rows.length || 0, total = ntrain + nhold;
    dataset.append(node("strong", total + " 组训练地块样本", "sample-total")); const bar = node("div", "", "sample-bar"); for (const [count, cls] of [[ntrain, "train"], [nhold, "holdout"]]) { const part = node("span", "", cls); part.style.flexGrow = count; bar.append(part); } dataset.append(bar, node("p", "训练 " + ntrain + " · 留出 " + nhold + " · 独立测试：" + (data.independent_validation?.status && data.independent_validation.status !== "not_configured" ? data.independent_validation.independent_test_rows + " 组（另行评分）" : "未提供"), "caption"), node("p", "训练截止 " + entry.training_cutoff, "caption"));
    const evaluation = card("同一留出集 · 模型与基线", "均值基线只使用训练目标均值，未使用留出标签拟合");
    evaluation.append(table(["范围 / 方法", "RMSE", "MAE", "R²"], [["训练拟合", numeric(train?.rmse), numeric(train?.mae), numeric(train?.r2)], ["留出预测", numeric(held?.rmse), numeric(held?.mae), numeric(held?.r2)], ["均值基线", numeric(base?.rmse), numeric(base?.mae), numeric(base?.r2)]])); bottom.append(dataset, evaluation); analysis.append(bottom);
    const details = card("配对样本明细", "当前对象 · 包含日期、实测、模型值、误差和数据用途"), use = node("select"); use.setAttribute("aria-label", "筛选样本用途");
    for (const [v, l] of [["", "全部样本"], ["train", "仅训练集"], ["holdout", "仅留出集"]]) { const o = node("option", l); o.value = v; use.append(o); } const body = node("div"); details.append(use, body);
    let limit = 50;
    const drawRows = () => { const filtered = rows.filter((r) => !use.value || r.use === use.value); body.replaceChildren(table(["日期", "采样单元 / 样本", "实测值", "模型值", "误差", "相对误差", "用途"], filtered.slice(0, limit).map((r) => [r.business_date, r.sample ? r.sample.point_ref + " / " + r.sample.sample_ref : "整地块", numeric(r.observed), numeric(r.predicted), numeric(r.residual), r.observed === 0 ? "实测为0，不计算" : numeric(Math.abs(r.residual / r.observed) * 100) + "%", r.use === "train" ? "训练拟合" : "留出预测"]))); if (filtered.length > limit) { const more = node("button", "再显示50条", "button"); more.type = "button"; more.addEventListener("click", () => { limit += 50; drawRows(); }); body.append(more); } body.append(node("p", "显示 " + Math.min(limit, filtered.length) + " / " + filtered.length + " 条 · 数值单位 " + scientificUnit, "caption")); };
    use.addEventListener("change", () => { limit = 50; drawRows(); }); drawRows(); analysis.append(details);
    if (entry.feature_selection) analysis.append(featureSelectionPanel([entry.feature_selection], data.observations.columns));
    analysis.append(node("p", "版本趋势：当前历史记录未提供固定评价样本上的多版本比较，暂不绘制误差趋势，避免把更换数据集造成的差异当作模型提升。", "caption"));
  }
  target.addEventListener("change", () => draw(true)); scope.addEventListener("change", () => draw()); draw(true);
}
