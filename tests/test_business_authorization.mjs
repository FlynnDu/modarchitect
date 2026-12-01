import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { mountBusinessAuthorization } from "../modarchitect/web/designer/business-authorization.js";
import { api } from "../modarchitect/web/designer/portal.js";

function environment() {
  const dom = new JSDOM('<div id="account"></div>', { url: "https://example.org/modarchitect/designer/" });
  const previous = globalThis.document; globalThis.document = dom.window.document;
  dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  dom.window.HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new dom.window.Event("close")); };
  return { dom, host: document.querySelector("#account"), close() { globalThis.document = previous; dom.window.close(); } };
}
const tick = async () => { await new Promise(setImmediate); await new Promise(setImmediate); };
const click = (host, label) => [...host.querySelectorAll("button")].find((button) => button.textContent === label).click();
const submit = (env) => document.querySelector("form").dispatchEvent(new env.dom.window.Event("submit", { bubbles: true, cancelable: true }));

test("业务授权从页脚进入，Key 只提交本次请求，企业编号保持十进制文本", async () => {
  const env = environment(), calls = []; let changed = 0;
  try {
    const mounted = mountBusinessAuthorization(env.host, { request: async (path, options) => { calls.push({ path, options }); return options ? { authorized: true } : { authorized: false }; }, onChanged: () => changed++ });
    await mounted.ready; click(env.host, "业务授权");
    const key = document.querySelector('[name="api_key"]'); assert.equal(key.type, "password"); assert.equal(key.autocomplete, "current-password");
    document.querySelector('[name="provider_name"]').value = "my-provider";
    document.querySelector('[name="company_id"]').value = "9223372036854775806"; key.value = "one-request-only-key";
    submit(env); await tick();
    assert.deepEqual(calls[1], { path: "/api/v1/workspace/business-session", options: { method: "POST", body: { provider_name: "my-provider", company_id: "9223372036854775806" }, authorizationKey: "one-request-only-key" } });
    assert.equal(changed, 1); assert.equal(key.value, "");
    click(document.querySelector("dialog"), "取消"); assert.equal(document.querySelector("dialog"), null);
    assert.equal(document.activeElement, env.host.querySelector("button"));
    assert.equal(env.dom.window.localStorage.length, 0); assert.equal(env.dom.window.sessionStorage.length, 0);
  } finally { env.close(); }
});

test("错误授权保留可修正状态，关闭时清空 Key，取消未完成请求不会重载", async () => {
  const env = environment(); let changed = 0, finish;
  try {
    const mounted = mountBusinessAuthorization(env.host, { request: async (_path, options) => { if (!options) return { authorized: false }; if (options.authorizationKey === "wrong") throw Error("API Key 无效"); return new Promise((resolve) => { finish = resolve; }); }, onChanged: () => changed++ });
    await mounted.ready; click(env.host, "业务授权");
    document.querySelector('[name="provider_name"]').value = "provider"; document.querySelector('[name="company_id"]').value = "17";
    const key = document.querySelector('[name="api_key"]'); key.value = "wrong"; submit(env); await tick();
    assert.match(document.querySelector('[role="alert"]').textContent, /API Key 无效/); assert.equal(changed, 0); assert.equal(document.querySelector('[type="submit"]').disabled, false);
    key.value = "correct"; submit(env); await tick(); click(document.querySelector("dialog"), "取消"); assert.equal(key.value, "");
    finish({ authorized: true }); await tick(); assert.equal(changed, 0);
  } finally { env.close(); }
});

test("企业范围清晰展示，退出和过期状态均可返回个人工作区", async () => {
  for (const expired of [false, true]) {
    const env = environment(), calls = []; let changed = 0;
    try {
      const mounted = mountBusinessAuthorization(env.host, { request: async (path, options) => { calls.push({ path, options }); if (options) return { authorized: false }; if (expired) throw Object.assign(Error("expired"), { status: 401 }); return { authorized: true, provider_name: "provider", company_id: "9223372036854775806" }; }, onChanged: () => changed++ });
      await mounted.ready; assert.match(env.host.textContent, expired ? /业务授权已失效/ : /provider · 企业 9223372036854775806/);
      click(env.host, "授权设置"); click(document.querySelector("dialog"), "退出业务授权"); await tick();
      assert.equal(calls[1].options.method, "DELETE"); assert.equal(changed, 1);
    } finally { env.close(); }
  }
});

test("公共 HTTP 客户端只在显式兑换时发送服务 Key", async () => {
  const env = environment(), previous = globalThis.fetch, calls = [];
  globalThis.fetch = async (path, options) => { calls.push({ path, options }); return { ok: true, json: async () => ({ authorized: true }) }; };
  try {
    await api("/api/v1/workspace/business-session", { method: "POST", body: { provider_name: "provider", company_id: "17" }, authorizationKey: "key-only-once" });
    await api("/api/v1/workspace/plans");
    assert.equal(calls[0].options.headers["X-Modarchitect-Api-Key"], "key-only-once"); assert.equal(calls[1].options.headers["X-Modarchitect-Api-Key"], undefined);
    assert.ok(!calls[0].options.body.includes("key-only-once"));
  } finally { globalThis.fetch = previous; env.close(); }
});
