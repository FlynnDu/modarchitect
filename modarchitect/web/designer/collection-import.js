const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; el.className = cls; return el; };

export function collectionImport({ api, onAccepted }) {
  const panel = node("section", "", "panel collection-import-panel"), heading = node("h2", "补齐历史人工采集"), message = node("p", "", "status");
  message.setAttribute("role", "status"); message.setAttribute("aria-live", "polite"); message.tabIndex = -1;
  panel.append(heading, node("p", "按已经下达的任务下载表格。每行对应一个日期和采样单元，只填写真实观测；未下达或未来任务不能补录。", "caption"), message);
  const form = node("form");
  const itemLabel = node("label", "选择待补采集项", "field"), itemChoice = node("select"), itemStatus = node("p", "正在读取待补采集项…", "caption");
  itemChoice.name = "collection_import_item"; itemChoice.required = true; itemChoice.disabled = true; itemLabel.append(itemChoice);
  const download = node("button", "下载所选采集项模板", "button primary"); download.type = "submit"; download.disabled = true;
  form.append(node("p", "① 选择采集项并下载 · 系统整理该项截至今天的待补任务", "import-step"), itemLabel, itemStatus, download); panel.append(form);
  panel.append(node("p", "② 填写实际采样日期与最终指标值，位置、人员、计划日期已带入", "import-step"));
  const uploadLabel = node("label", "填写后上传 Excel（.xlsx，最大4 MB）", "field"), file = node("input"); file.type = "file"; file.accept = ".xlsx," + XLSX; uploadLabel.append(file);
  const actions = node("div", "", "toolbar"), preview = node("button", "预检文件", "button"), commit = node("button", "确认入库", "button primary");
  preview.type = commit.type = "button"; preview.disabled = commit.disabled = true;
  const identified = node("div"); identified.setAttribute("aria-live", "polite");
  actions.append(preview, commit); panel.append(uploadLabel, node("p", "③ 按文件自动识别采集项，预检通过后确认入库", "import-step"), identified, actions, node("p", "上传不受上方下载选择限制。整批通过才入库，已完成回执不能覆盖。入库后仍须检查配对、样本数量和计算方式的训练条件。", "caption"));
  let busy = false, validated = null, items = [], loaded = false;
  const selectedItem = () => items[Number(itemChoice.value)];
  const setControls = () => { file.disabled = busy; itemChoice.disabled = busy || !loaded || !items.length; download.disabled = busy || itemChoice.value === "" || !selectedItem()?.ready_groups; preview.disabled = busy || !file.files?.length; commit.disabled = busy || !validated; };
  const showIdentified = (result) => {
    identified.replaceChildren();
    if (!Array.isArray(result.items) || !result.items.length) return;
    identified.append(node("p", "文件已识别的采集项", "caption"));
    const list = node("ul");
    for (const item of result.items) list.append(node("li", item.display_name + " · 采集项版本 " + item.item_version + " · 表单 " + item.form_code + " / " + item.form_version));
    identified.append(list);
  };
  const invalidate = () => { validated = null; identified.replaceChildren(); message.textContent = ""; setControls(); };
  [file].forEach((input) => input.addEventListener("change", invalidate));
  itemChoice.addEventListener("change", setControls);
  Promise.resolve().then(() => api("/collection-import/items")).then((result) => {
    items = Array.isArray(result.items) ? result.items : []; loaded = true;
    const placeholder = node("option", "请选择采集项"); placeholder.value = ""; itemChoice.replaceChildren(placeholder);
    items.forEach((item, index) => { const option = node("option", item.display_name + " · 采集项版本 " + item.item_version + " · 表单 " + item.form_code + " / " + item.form_version + " · 待补 " + item.pending_groups + " 次 / 可补 " + item.ready_groups + " 次"); option.value = String(index); itemChoice.append(option); });
    itemStatus.textContent = items.length ? "按采集项与表单准确版本生成字段；未下达的任务不能补录。" : "当前没有待补人工采集项。仍可上传已有文件预检。"; setControls();
  }).catch((error) => { itemStatus.textContent = "待补采集项读取失败：" + error.message + "。已有文件仍可上传预检。"; setControls(); });
  const work = async (action) => {
    if (busy) return; busy = true; panel.setAttribute("aria-busy", "true");
    setControls();
    try { message.classList.remove("error"); await action(); }
    catch (error) { validated = null; message.textContent = error.message; message.classList.add("error"); message.focus(); }
    finally { busy = false; panel.setAttribute("aria-busy", "false"); setControls(); }
  };
  form.addEventListener("submit", (event) => { event.preventDefault(); work(async () => {
    const item = itemChoice.value === "" ? null : selectedItem(); if (!item || !item.ready_groups) throw Error("请先选择有已下达待补任务的采集项。");
    const parameters = new URLSearchParams(Object.fromEntries(["item_code", "item_version", "form_code", "form_version"].map((key) => [key, item[key]])));
    const blob = await api("/collection-import/group-template?" + parameters, { responseType: "blob" });
    const url = URL.createObjectURL(blob), link = node("a"); link.href = url; link.download = item.display_name + "-历史采集补录.xlsx"; panel.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    message.textContent = "模板已下载。黄色列直接填写最终指标值，保留任务身份和单位；填写后先预检。";
  }); });
  preview.addEventListener("click", () => work(async () => {
    validated = null; identified.replaceChildren();
    const selected = file.files?.[0]; if (!selected || !selected.name.toLowerCase().endsWith(".xlsx") || selected.size > 4000000) throw Error("请选择不超过4 MB的 .xlsx 文件。");
    const bytes = await selected.arrayBuffer(), result = await api("/collection-import/groups?preview=true", { method: "POST", binary: bytes });
    validated = { bytes };
    showIdentified(result);
    message.textContent = "预检通过：" + result.tasks + " 项任务、" + result.records + " 条观测；" + result.blank_rows + " 行空白保留待补。尚未入库。";
  }));
  commit.addEventListener("click", () => work(async () => {
    if (!validated) return;
    const { bytes } = validated; validated = null;
    const result = await api("/collection-import/groups?preview=false", { method: "POST", binary: bytes });
    showIdentified(result);
    file.value = ""; message.textContent = "已验收入库：" + result.tasks + " 项任务、" + result.records + " 条观测。";
    try { await onAccepted(result); } catch { message.textContent += "数据已保存，进度刷新失败，请刷新日历查看。"; }
  }));
  return panel;
}
