const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; el.className = cls; return el; };

export function collectionImport({ rules, start, end, api, onAccepted }) {
  const panel = node("section", "", "panel"), heading = node("h2", "补齐历史人工采集"), message = node("p", "", "status");
  message.setAttribute("role", "status"); message.setAttribute("aria-live", "polite"); message.tabIndex = -1;
  panel.append(heading, node("p", "按已经下达的任务下载表格。每行对应一个日期和采样单元，只填写真实观测；未下达或未来任务不能补录。", "caption"), message);
  const form = node("form"), grid = node("div", "", "form-grid");
  const field = (title, input) => { const label = node("label", title, "field"); label.append(input); grid.append(label); return input; };
  const rule = field("采集项", node("select")); rule.required = true;
  for (const item of rules) {
    const indicators = (item.indicators || []).map((indicator) => indicator.display_name).join("、");
    const option = node("option", item.display_name + (indicators ? "（" + indicators + "）" : ""));
    option.value = item.rule_code; rule.append(option);
  }
  const first = field("开始日期", node("input")), last = field("结束日期", node("input"));
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai" }).format(new Date()), finalDay = [end, today].sort()[0];
  for (const input of [first, last]) { input.type = "date"; input.required = true; input.min = start; input.max = finalDay; }
  first.value = start; last.value = finalDay;
  const download = node("button", "下载待补任务模板", "button"); download.type = "submit";
  form.append(grid, download); panel.append(form);
  const uploadLabel = node("label", "填写后上传 Excel（.xlsx，最大4 MB）", "field"), file = node("input"); file.type = "file"; file.accept = ".xlsx," + XLSX; uploadLabel.append(file);
  const actions = node("div", "", "toolbar"), preview = node("button", "预检文件", "button"), commit = node("button", "确认入库", "button primary");
  preview.type = commit.type = "button"; preview.disabled = commit.disabled = true;
  actions.append(preview, commit); panel.append(uploadLabel, actions, node("p", "整批通过才入库，已完成回执不能覆盖。入库后仍须检查配对、样本数量和计算方式的训练条件。", "caption"));
  let busy = false, validated = null;
  const invalidate = () => { validated = null; commit.disabled = true; preview.disabled = !file.files?.length; message.textContent = ""; };
  [rule, first, last, file].forEach((input) => input.addEventListener("change", invalidate));
  const work = async (action) => {
    if (busy) return; busy = true; panel.setAttribute("aria-busy", "true");
    for (const input of [rule, first, last, file, download, preview, commit]) input.disabled = true;
    try { message.classList.remove("error"); await action(); }
    catch (error) { validated = null; message.textContent = error.message; message.classList.add("error"); message.focus(); }
    finally { busy = false; panel.setAttribute("aria-busy", "false"); for (const input of [rule, first, last, file, download]) input.disabled = false; preview.disabled = !file.files?.length; commit.disabled = !validated; }
  };
  form.addEventListener("submit", (event) => { event.preventDefault(); work(async () => {
    if (first.value > last.value) throw Error("结束日期不能早于开始日期；尚未开始的研究没有可补录任务。");
    const blob = await api("/collection-import/template?" + new URLSearchParams({ rule_code: rule.value, start_date: first.value, end_date: last.value }), { responseType: "blob" });
    const url = URL.createObjectURL(blob), link = node("a"); link.href = url; link.download = "采集补录-" + first.value + "-" + last.value + ".xlsx"; panel.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    message.textContent = "模板已下载。黄色列填写真实资料，保留任务身份和单位；填写后先预检。";
  }); });
  preview.addEventListener("click", () => work(async () => {
    validated = null;
    const selected = file.files?.[0]; if (!selected || !selected.name.toLowerCase().endsWith(".xlsx") || selected.size > 4000000) throw Error("请选择不超过4 MB的 .xlsx 文件。");
    const bytes = await selected.arrayBuffer(), result = await api("/collection-import?" + new URLSearchParams({ rule_code: rule.value, preview: "true" }), { method: "POST", binary: bytes });
    validated = { bytes, rule: rule.value };
    message.textContent = "预检通过：" + result.tasks + " 项任务、" + result.records + " 条观测；" + result.blank_rows + " 行空白保留待补。尚未入库。";
  }));
  commit.addEventListener("click", () => work(async () => {
    if (!validated) return;
    const { bytes, rule: code } = validated; validated = null;
    const result = await api("/collection-import?" + new URLSearchParams({ rule_code: code, preview: "false" }), { method: "POST", binary: bytes });
    file.value = ""; message.textContent = "已验收入库：" + result.tasks + " 项任务、" + result.records + " 条观测。";
    try { await onAccepted(result); } catch { message.textContent += "数据已保存，进度刷新失败，请刷新日历查看。"; }
  }));
  return panel;
}
