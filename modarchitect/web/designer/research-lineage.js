import { stringifyBusinessJSON } from "./business-json.js?v=business-ids1";

const element = (tag, text = "", className = "") => {
  const node = document.createElement(tag); node.textContent = text;
  if (className) node.className = className;
  return node;
};

function field(host, title, value) {
  if (value === undefined || value === null || value === "") return;
  const row = element("p", "", "caption"); row.style.overflowWrap = "anywhere";
  row.append(element("strong", title + "："), document.createTextNode(String(value))); host.append(row);
}

function downloadButton(value, filename) {
  const button = element("button", "下载准确 JSON", "button"); button.type = "button";
  let message;
  button.addEventListener("click", () => {
    message?.remove();
    try {
      const url = URL.createObjectURL(new Blob([stringifyBusinessJSON(value, 2) + "\n"], { type: "application/json;charset=utf-8" }));
      const link = element("a"); link.href = url; link.download = filename.replace(/[^a-zA-Z0-9_.-]/g, "_");
      document.body.append(link);
      try { link.click(); } finally { link.remove(); setTimeout(() => URL.revokeObjectURL(url), 0); }
    } catch (error) {
      message = element("p", error.message || "无法导出准确 JSON，请稍后重试。", "status error");
      message.setAttribute("role", "alert"); button.after(message);
    }
  });
  return button;
}

function lazyPanel(title, load, render) {
  const panel = element("section", "", "lineage-panel"), button = element("button", title, "button");
  const content = element("div"), message = element("p", "", "status"); let loaded = false;
  button.style.maxWidth = "100%"; button.style.whiteSpace = "normal"; button.style.overflowWrap = "anywhere";
  button.type = "button"; button.setAttribute("aria-expanded", "false"); content.hidden = true;
  message.setAttribute("role", "status"); panel.append(button, message, content);
  button.addEventListener("click", async () => {
    if (loaded) { content.hidden = !content.hidden; button.setAttribute("aria-expanded", String(!content.hidden)); return; }
    button.disabled = true; message.className = "status"; message.textContent = "正在读取准确历史记录…";
    try {
      const value = await load(); content.replaceChildren(); render(content, value);
      loaded = true; content.hidden = false; button.setAttribute("aria-expanded", "true"); message.textContent = "";
    } catch (error) {
      content.replaceChildren(); content.hidden = true; button.setAttribute("aria-expanded", "false");
      message.textContent = "未能读取：" + (error.message || "请稍后重试"); message.className = "status error";
      button.textContent = "重试 · " + title;
    } finally { button.disabled = false; }
  });
  return panel;
}

function planSummary(host, plan) {
  if (!plan || typeof plan !== "object") { host.append(element("p", "该准确版本未声明研究计算方案，可下载原始合同查看。", "caption")); return; }
  host.append(element("h3", plan.name || "冻结研究方案"));
  field(host, "研究问题", plan.question);
  const inputs = element("ul"), methods = element("ul");
  for (const variable of plan.variables || []) {
    const requirement = (plan.collection_requirements || []).find((row) => row.variable_code === variable.code);
    const binding = requirement?.catalog_binding;
    const source = binding ? [binding.kind, binding.source_code || binding.indicator_code || variable.code, binding.definition_version].filter(Boolean).join(" / ") : "按冻结方案声明";
    inputs.append(element("li", (variable.name || variable.code) + " · " + variable.unit + " · " + source));
  }
  for (const node of plan.composition?.nodes || []) methods.append(element("li", node.code + "：" + node.component.code + " @ " + node.component.revision));
  host.append(element("h4", "冻结输入与单位"), inputs, element("h4", "准确计算步骤"), methods);
}

function observationSummary(host, table) {
  field(host, "记录数", table?.rows?.length ?? 0);
  const list = element("ul");
  for (const column of table?.columns || []) list.append(element("li", (column.name || column.code) + " · " + column.unit));
  if (list.childNodes.length) host.append(list);
}

export function researchEvidencePanel({ api, kind, id }) {
  if (!new Set(["submission", "source"]).has(kind)) throw new Error("不支持的研究证据类型");
  const suffix = kind === "submission" ? "/collection-submissions/" + encodeURIComponent(id) : "/input-snapshots/" + encodeURIComponent(id) + "/evidence";
  return lazyPanel((kind === "submission" ? "采集回执 · " : "来源快照 · ") + id, () => api(suffix), (host, value) => {
    field(host, "准确摘要 SHA256", value.sha256);
    if (kind === "submission") {
      field(host, "计划采集日", value.task?.business_date);
      field(host, "地块", value.task?.object?.field_ref);
      field(host, "作物", value.task?.object?.crop_code); field(host, "种植季", value.task?.object?.season_ref);
      field(host, "采样单元", value.task?.point_ref || "整地块");
      field(host, "样本", value.task?.sample_ref); field(host, "品种", value.task?.variety_no); field(host, "验收时间", value.created_at);
      field(host, "原始记录数", value.records?.length ?? 0);
      const list = element("ul");
      for (const record of (value.records || []).slice(0, 20)) {
        const row = element("li", (record.observed_on ? "实际采集日期 " + record.observed_on : "实际采集时刻 " + record.observed_at) + " · " + record.record_ref);
        const measures = element("ul");
        for (const [code, measurement] of Object.entries(record.measurements || {})) measures.append(element("li", code + "：" + measurement.value + " " + measurement.unit));
        row.append(measures); list.append(row);
      }
      host.append(list);
      if ((value.records?.length || 0) > 20) host.append(element("p", "页面展示前 20 条；下载可查看全部原始记录。", "caption"));
    } else {
      const snapshot = value.snapshot || {};
      field(host, "取得时间", snapshot.acquired_at);
      field(host, "来源", snapshot.source?.name || snapshot.source?.code);
      field(host, "快照格式", snapshot.format);
      if (snapshot.static_record) field(host, "静态资料", "按原快照适用窗口解释，不伪造每日重复采集。 ");
      observationSummary(host, snapshot.observations);
    }
    host.append(downloadButton(value, "research-" + kind + "-" + id + ".json"));
  });
}

function datasetPanel(api, datasetId, studyId) {
  return lazyPanel("封存数据集 · " + datasetId, () => api("/datasets/" + encodeURIComponent(datasetId)), (host, value) => {
    field(host, "准确摘要 SHA256", value.sha256); field(host, "资料性质", value.data_kind);
    observationSummary(host, value.observations);
    let sources = value.source_snapshot_ids || [], submissions = value.collection_submission_ids || [];
    const members = value.training_scope?.members;
    if (members?.length) {
      host.append(element("h4", "本次训练成员"));
      for (const member of members) field(host, "研究实施", member.study_id + " · " + member.rows + " 条记录");
      const own = members.find((member) => member.study_id === studyId);
      sources = own?.source_snapshot_ids || []; submissions = own?.collection_submission_ids || [];
      host.append(element("p", "其他成员的原始证据须通过对应实施的授权入口查看。", "caption"));
    }
    for (const id of sources) host.append(researchEvidencePanel({ api, kind: "source", id }));
    for (const id of submissions) host.append(researchEvidencePanel({ api, kind: "submission", id }));
    host.append(downloadButton(value, "research-dataset-" + datasetId + ".json"));
  });
}

export function researchLineagePanel({ api, runId = null }) {
  const path = runId ? "/runs/" + encodeURIComponent(runId) + "/plan" : "/plan";
  return lazyPanel(runId ? "查看本次运行方案与资料" : "查看历史方案与来源", () => api(path), (host, value) => {
    if (runId) {
      field(host, "运行", value.run_id); field(host, "运行创建时间", value.created_at);
      field(host, "方案版本", value.design_version_id); field(host, "本次方案摘要 SHA256", value.plan_sha256);
      field(host, "冻结输入摘要 SHA256", value.input_sha256); planSummary(host, value.plan);
      if (value.dataset_snapshot_id) host.append(datasetPanel(api, value.dataset_snapshot_id, value.study_id));
      host.append(downloadButton(value, "research-run-plan-" + runId + ".json"));
      return;
    }
    const version = value.version, study = value.study;
    field(host, "固定版本", version.version_name || "修订 " + version.revision);
    field(host, "发布时间", version.published_at);
    field(host, "观察周期", study.observation_start + " 至 " + study.observation_end);
    field(host, "准确合同摘要 SHA256", version.contract_sha256);
    const origin = value.source_origin || {};
    if (origin.source_version_id) {
      field(host, "原始方案", origin.source_name); field(host, "原始版本", origin.source_version_name || origin.source_version_id);
      field(host, "原始合同摘要 SHA256", origin.source_sha256);
    }
    planSummary(host, version.definition.research_plan);
    host.append(downloadButton(value, "research-study-plan-" + study.study_id + ".json"));
  });
}
