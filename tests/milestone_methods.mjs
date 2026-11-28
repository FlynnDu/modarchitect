// 复用页面真实的方法替换逻辑，供跨前后端验收逐组合采用。
import { prepareMethodDraft, selectableMethodNodes } from "../modarchitect/web/designer/methods.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const payload = JSON.parse(input);
const records = new Map(payload.records.map((record) => [record.definition.code + "@" + record.definition.revision, record]));
const results = [];
for (const template of payload.templates) {
  const [node] = selectableMethodNodes(template.definition, records);
  if (!node) throw new Error("模板缺少可替换的训练组件：" + template.id);
  for (const method of payload.methods) {
    const identity = { template_id: template.id, method: method.component.code };
    try {
      const adopted = prepareMethodDraft(template.definition, records,
        method.component.code + "@" + method.component.revision, node.code, "", { configuration: method.configuration });
      results.push({ ...identity, definition: adopted.definition });
    } catch (error) {
      results.push({ ...identity, configuration_error: error.message });
    }
  }
}
process.stdout.write(JSON.stringify(results));
