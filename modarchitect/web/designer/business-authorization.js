const el = (tag, text = "", cls = "") => { const node = document.createElement(tag); node.textContent = text; if (cls) node.className = cls; return node; };
const path = "/api/v1/workspace/business-session";

export function mountBusinessAuthorization(host, { request, onChanged = () => location.reload() }) {
  const identity = el("div", "", "account-identity"), title = el("span", "个人研究工作区"), subtitle = el("small", "按当前授权访问方案与实例");
  const trigger = el("button", "业务授权", "text-action account-authorization"); trigger.type = "button";
  trigger.disabled = true;
  identity.append(title, subtitle, trigger); host.append(identity);
  let current = null, dialog, expired = false;
  const update = (value) => { current = value.authorized ? value : null; title.textContent = current ? "业务研究工作区" : "个人研究工作区"; subtitle.textContent = current ? current.provider_name + " · 企业 " + current.company_id : "按当前授权访问方案与实例"; trigger.textContent = current ? "授权设置" : "业务授权"; };
  const ready = request(path).then(update).catch((error) => { expired = error.status === 401; subtitle.textContent = expired ? "业务授权已失效，请重新设置" : "业务授权暂不可用"; if (expired) trigger.textContent = "授权设置"; }).finally(() => { trigger.disabled = false; });
  trigger.addEventListener("click", () => {
    if (dialog?.open) return;
    dialog = el("dialog", "", "business-authorization-dialog"); const activeDialog = dialog;
    const heading = el("h2", "业务授权"), description = el("p", "填写业务 API Key 和企业范围，访问该企业通过业务 API 保存的研究。", "muted");
    const id = "business-auth-" + crypto.randomUUID(); heading.id = id; description.id = id + "-description";
    dialog.setAttribute("aria-labelledby", heading.id); dialog.setAttribute("aria-describedby", description.id);
    const form = el("form"), fields = el("div", "", "authorization-fields");
    const field = (text, name, type, value = "") => { const label = el("label", text, "field"), input = el("input"); input.name = name; input.type = type; input.value = value; input.required = true; label.append(input); fields.append(label); return input; };
    const provider = field("业务来源（provider_name）", "provider_name", "text", current?.provider_name || ""); provider.maxLength = 128; provider.autocomplete = "organization";
    const company = field("企业编号（company_id）", "company_id", "text", current?.company_id || ""); company.inputMode = "numeric"; company.pattern = "[1-9][0-9]{0,18}"; company.maxLength = 19;
    const key = field("API Key", "api_key", "password"); key.autocomplete = "current-password"; key.maxLength = 8192; key.spellcheck = false;
    const message = el("p", "", "authorization-message"); message.hidden = true; message.setAttribute("role", "alert");
    const note = el("p", "授权有效期为 1 小时。Key 仅用于本次验证，请仅在受信任的设备上操作。个人工作区中的研究仍按原身份访问。", "caption");
    const actions = el("div", "", "actions"), close = el("button", "取消", "button"), save = el("button", current ? "更新授权" : "验证并进入", "button primary"); close.type = "button"; save.type = "submit";
    close.addEventListener("click", () => dialog.close()); actions.append(close, save);
    const report = (text) => { message.textContent = text; message.hidden = false; };
    const busy = (value) => { save.disabled = value; if (exit) exit.disabled = value; form.setAttribute("aria-busy", String(value)); };
    let exit;
    if (current || expired) { exit = el("button", "退出业务授权", "text-action"); exit.type = "button"; exit.addEventListener("click", async () => { busy(true); try { await request(path, { method: "DELETE" }); key.value = ""; if (activeDialog.isConnected) onChanged(); } catch (error) { if (activeDialog.isConnected) report(error.message); } finally { busy(false); } }); }
    form.addEventListener("submit", async (event) => {
      event.preventDefault(); if (!form.reportValidity()) return; busy(true); message.hidden = true;
      try { await request(path, { method: "POST", body: { provider_name: provider.value.trim(), company_id: company.value }, authorizationKey: key.value }); key.value = ""; if (activeDialog.isConnected) onChanged(); }
      catch (error) { if (activeDialog.isConnected) { report(error.message); key.focus(); } }
      finally { busy(false); }
    });
    form.append(fields, note, message, actions); if (exit) form.append(exit); dialog.append(heading, description, form); document.body.append(dialog);
    dialog.addEventListener("close", () => { key.value = ""; provider.value = ""; company.value = ""; activeDialog.remove(); trigger.focus({ preventScroll: true }); });
    dialog.showModal(); (current ? key : provider).focus();
  });
  return { ready };
}
