const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; el.className = cls; return el; };

export function collectionImport({ api, onAccepted }) {
  const panel = node("section", "", "panel collection-import-panel"), heading = node("h2", "补齐历史人工采集"), message = node("p", "", "status");
  message.setAttribute("role", "status"); message.setAttribute("aria-live", "polite"); message.tabIndex = -1;
  panel.append(heading, node("p", "按已经下达的任务下载表格。每行对应一个日期和采样单元，只填写真实观测；未下达或未来任务不能补录。", "caption"), message);
  const form = node("form");
  const download = node("button", "下载本研究待补模板", "button primary"); download.type = "submit";
  form.append(node("p", "① 下载模板 · 系统自动整理截至今天的待补任务", "import-step"), download); panel.append(form);
  panel.append(node("p", "② 填写指标最终值 · 日期、位置、人员与生长阶段已带入", "import-step"));
  const uploadLabel = node("label", "填写后上传 Excel（.xlsx，最大4 MB）", "field"), file = node("input"); file.type = "file"; file.accept = ".xlsx," + XLSX; uploadLabel.append(file);
  const actions = node("div", "", "toolbar"), preview = node("button", "预检文件", "button"), commit = node("button", "确认入库", "button primary");
  preview.type = commit.type = "button"; preview.disabled = commit.disabled = true;
  actions.append(preview, commit); panel.append(uploadLabel, node("p", "③ 预检通过后确认入库", "import-step"), actions, node("p", "整批通过才入库，已完成回执不能覆盖。入库后仍须检查配对、样本数量和计算方式的训练条件。", "caption"));
  let busy = false, validated = null;
  const invalidate = () => { validated = null; commit.disabled = true; preview.disabled = !file.files?.length; message.textContent = ""; };
  [file].forEach((input) => input.addEventListener("change", invalidate));
  const work = async (action) => {
    if (busy) return; busy = true; panel.setAttribute("aria-busy", "true");
    for (const input of [file, download, preview, commit]) input.disabled = true;
    try { message.classList.remove("error"); await action(); }
    catch (error) { validated = null; message.textContent = error.message; message.classList.add("error"); message.focus(); }
    finally { busy = false; panel.setAttribute("aria-busy", "false"); for (const input of [file, download]) input.disabled = false; preview.disabled = !file.files?.length; commit.disabled = !validated; }
  };
  form.addEventListener("submit", (event) => { event.preventDefault(); work(async () => {
    const blob = await api("/collection-import/group-template", { responseType: "blob" });
    const url = URL.createObjectURL(blob), link = node("a"); link.href = url; link.download = "研究历史采集补录.xlsx"; panel.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    message.textContent = "模板已下载。黄色列直接填写最终指标值，保留任务身份和单位；填写后先预检。";
  }); });
  preview.addEventListener("click", () => work(async () => {
    validated = null;
    const selected = file.files?.[0]; if (!selected || !selected.name.toLowerCase().endsWith(".xlsx") || selected.size > 4000000) throw Error("请选择不超过4 MB的 .xlsx 文件。");
    const bytes = await selected.arrayBuffer(), result = await api("/collection-import/groups?preview=true", { method: "POST", binary: bytes });
    validated = { bytes };
    message.textContent = "预检通过：" + result.tasks + " 项任务、" + result.records + " 条观测；" + result.blank_rows + " 行空白保留待补。尚未入库。";
  }));
  commit.addEventListener("click", () => work(async () => {
    if (!validated) return;
    const { bytes } = validated; validated = null;
    const result = await api("/collection-import/groups?preview=false", { method: "POST", binary: bytes });
    file.value = ""; message.textContent = "已验收入库：" + result.tasks + " 项任务、" + result.records + " 条观测。";
    try { await onAccepted(result); } catch { message.textContent += "数据已保存，进度刷新失败，请刷新日历查看。"; }
  }));
  return panel;
}
