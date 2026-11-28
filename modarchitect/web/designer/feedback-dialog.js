import { button, node } from "./portal.js?v=applications1";

export function createErrorDialog(host) {
  const dialog = node("dialog", "", "feedback-dialog");
  const title = node("h2", "暂时无法继续"), message = node("p"), issues = node("ul"), close = button("返回修改", () => dialog.close(), "button primary");
  const id = "feedback-" + crypto.randomUUID(); title.id = id; message.id = id + "-message";
  dialog.setAttribute("aria-labelledby", title.id); dialog.setAttribute("aria-describedby", message.id); dialog.setAttribute("role", "alertdialog");
  const actions = node("div", "", "actions"); actions.append(close); dialog.append(title, message, issues, actions); host.append(dialog);
  let previous;
  dialog.addEventListener("close", () => { if (previous?.isConnected) previous.focus({ preventScroll: true }); });
  return (error) => {
    message.textContent = error.message || "操作未完成，请核对资料后重试。";
    issues.replaceChildren(...(error.issues || []).map((issue) => node("li", issue.message || "请检查必填字段"))); issues.hidden = !issues.children.length;
    if (!dialog.open) { previous = document.activeElement; dialog.showModal(); }
    close.focus({ preventScroll: true });
  };
}
