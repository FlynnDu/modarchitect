import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";
import { methodPrinciple } from "../modarchitect/web/designer/method-principle.js";

function presentation() {
  return {
    schema_version: "1.0", kind: "method_principle", code: "example", revision: 1,
    title: "平台返回的中文方法说明", summary: "通过三个步骤理解方法。", notice: "原理示意，不代表本次训练数据或结果。",
    steps: ["准备资料", "拟合关系", "生成预测"].map((title, index) => ({ code: "step_" + index, title, description: "第 " + (index + 1) + " 步的解释。",
      diagram: { alt: title + "的图形含义", legend: [{ role: "input", label: "输入资料" }, { role: "model", label: "计算关系" }],
        marks: [{ type: "dot", x: 30, y: 40, role: "input" },
          { type: "line", points: [[36, 40], [100, 40]], role: "model", arrow: true },
          { type: "box", x: 108, y: 24, width: 90, height: 32, label: "中文模型", role: "model" },
          { type: "text", x: 20, y: 110, text: "说明文字", role: "reference" }] } })),
    boundaries: ["示意不能代替独立评价。"],
  };
}

function environment() {
  const dom = new JSDOM("<!doctype html><main></main>");
  globalThis.document = dom.window.document;
  return dom;
}

test("共享原理图安全展示四类标记、中文图例及可朗读步骤，两实例标识独立", () => {
  const dom = environment();
  try {
    const data = presentation(), original = structuredClone(data);
    document.body.append(methodPrinciple(data, "当前方法"), methodPrinciple(data, "弹窗方法"));
    assert.deepEqual(data, original, "渲染不能修改接口内容");
    assert.equal(document.querySelectorAll(".method-principle").length, 2);
    assert.equal(document.querySelectorAll("ol.method-principle-steps > li").length, 6);
    assert.equal(document.querySelectorAll('svg[role="img"]').length, 6);
    assert.equal(document.querySelectorAll("circle, polyline, rect, text").length, 30);
    assert.match(document.body.textContent, /方法原理.*原理示意，不代表本次训练数据或结果/);
    assert.match(document.body.textContent, /准备资料.*输入资料.*计算关系.*第 1 步的解释/);
    const ids = [...document.querySelectorAll("[id]")].map((node) => node.id);
    assert.equal(new Set(ids).size, ids.length);
    for (const svg of document.querySelectorAll("svg")) {
      assert.equal(svg.getAttribute("viewBox"), "0 0 240 140");
      assert.ok(document.getElementById(svg.getAttribute("aria-labelledby")).textContent);
      const reference = svg.querySelector("polyline").getAttribute("marker-end").slice(5, -1);
      assert.ok(svg.querySelector("#" + reference));
    }
    assert.equal(document.querySelector("button, input, a"), null, "只读示意不增加操作或外链");
  } finally { dom.window.close(); }
});

for (const [name, change] of [
  ["未来版本", (value) => { value.schema_version = "2.0"; }],
  ["未知图解类型", (value) => { value.kind = "future_diagram"; }],
]) test(`不支持的${name}保留平台中文说明并隐藏图形`, () => {
  const dom = environment();
  try {
    const data = presentation(); change(data); document.body.append(methodPrinciple(data));
    assert.equal(document.querySelector("svg"), null);
    assert.equal(document.querySelectorAll(".method-principle-fallback").length, 3);
    assert.match(document.body.textContent, /平台返回的中文方法说明.*准备资料.*准备资料的图形含义.*第 1 步的解释/);
  } finally { dom.window.close(); }
});

for (const [name, damage] of [
  ["未知标记", (diagram) => { diagram.marks[0].type = "image"; diagram.marks[0].url = "https://example.invalid/pixel"; }],
  ["坐标越界", (diagram) => { diagram.marks[0].x = 241; }],
  ["非有限坐标", (diagram) => { diagram.marks[0].y = Infinity; }],
  ["框超出画布", (diagram) => { diagram.marks[2].width = 240; }],
  ["非法角色", (diagram) => { diagram.marks[0].role = 'input" onload="alert(1)'; }],
  ["损坏图例", (diagram) => { diagram.legend = [null]; }],
  ["标记超量", (diagram) => { diagram.marks = Array(81).fill(diagram.marks[0]); }],
]) test(`${name}只回退受影响步骤，不隐藏其它步骤或中文边界`, () => {
  const dom = environment();
  try {
    const data = presentation(); damage(data.steps[0].diagram); document.body.append(methodPrinciple(data));
    assert.equal(document.querySelectorAll("svg").length, 2);
    assert.match(document.querySelector(".method-principle-fallback").textContent, /准备资料的图形含义/);
    assert.match(document.body.textContent, /示意不能代替独立评价/);
    assert.equal(document.querySelector("image, img, iframe"), null);
  } finally { dom.window.close(); }
});

test("缺字段兼容旧API；接口文本与恶意标记不作为HTML、事件或外部资源执行", () => {
  const dom = environment();
  try {
    for (const missing of [undefined, null, {}, "invalid"]) assert.equal(methodPrinciple(missing), null);
    const data = presentation(), injection = '<img src=x onerror="alert(1)">';
    data.title = injection; data.summary = injection; data.boundaries = [injection];
    data.steps[0].title = injection; data.steps[0].description = injection;
    data.steps[0].diagram.alt = injection; data.steps[0].diagram.legend[0].label = injection;
    data.steps[0].diagram.marks[2].label = injection; data.steps[0].diagram.marks[3].text = injection;
    data.steps[0].diagram.marks[3].onload = "alert(1)";
    data.steps[0].diagram.marks[3].url = "https://example.invalid/";
    document.body.append(methodPrinciple(data));
    assert.match(document.body.textContent, /<img src=x onerror=/);
    assert.equal(document.querySelector("img, script, iframe, image, foreignObject, [onload], [onerror], [href], [src]"), null);
    assert.equal(document.querySelectorAll("svg").length, 2, "超长图中文字回退为完整文本，不挤入图形");
  } finally { dom.window.close(); }
});

test("长中文标注回退完整文字且不缩小字体，其他图形保持可读", () => {
  const dom = environment();
  try {
    const data = presentation(), longLabel = "用于说明新组件完整输入和计算关系的较长中文标注";
    data.steps[1].diagram.marks[2].label = longLabel;
    data.steps[2].diagram.marks[3].text = longLabel;
    document.body.append(methodPrinciple(data));
    assert.equal(document.querySelectorAll("svg").length, 1);
    assert.equal(document.querySelectorAll("svg rect").length, 1);
    assert.equal(document.querySelector(".principle-box-label").textContent, "中文模型");
    assert.equal(document.querySelectorAll(".method-principle-fallback").length, 2);
    for (const fallback of document.querySelectorAll(".method-principle-fallback")) assert.ok(fallback.textContent.includes(longLabel));
  } finally { dom.window.close(); }
});

test("平台全部真实原理资源能绘制完整图形，不因坐标、中文宽度或标记兼容退化", () => {
  const dom = environment();
  try {
    const records = JSON.parse(readFileSync(new URL("../modarchitect/contracts/research-method-presentations-v1.json", import.meta.url), "utf8"));
    assert.ok(records.length > 0);
    for (const record of records) {
      const view = methodPrinciple(record.presentation);
      assert.ok(view, record.presentation.code);
      assert.equal(view.querySelectorAll(".method-principle-step").length, record.presentation.steps.length, record.presentation.code);
      assert.equal(view.querySelectorAll("svg").length, record.presentation.steps.length, record.presentation.code);
      assert.equal(view.querySelector(".method-principle-fallback"), null, record.presentation.code);
      for (const [index, graphic] of [...view.querySelectorAll("svg")].entries()) {
        assert.equal(graphic.querySelector("title").textContent, record.presentation.steps[index].diagram.alt);
      }
    }
  } finally { dom.window.close(); }
});
