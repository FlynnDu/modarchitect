// 文档示例校验；只读公开设计与组件合同，不调用业务接口。
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { flowOverview } from '../../modarchitect/web/designer/flow-overview.js';
import { expandDataEntry } from './expand-research-data-entry.mjs';

const fixture = JSON.parse(await readFile(new URL('./research-flow-data-entry.fixture.json', import.meta.url), 'utf8'));
const before = JSON.stringify(fixture);
const records = new Map(fixture.component_records.map(record => [record.definition.code + '@' + record.definition.revision, record]));
const base = flowOverview(fixture.definition, records, { inputCatalog: fixture.input_catalog });
assert.equal(base.stages.length, 5);
const expanded = expandDataEntry(base, fixture.inspection);
const native = flowOverview(fixture.definition, records, { inputCatalog: fixture.input_catalog,
  inspection: fixture.inspection, definitionSha256: fixture.inspection.flow_presentation.definition_sha256 });
assert.deepEqual(native, expanded);
assert.equal(expanded.stages.length, 6);
assert.equal(expanded.edges.length, 6);
assert.equal(expanded.stages.filter(stage => stage.kind === 'data_entry').length, 1);
assert.equal(expanded.stages.find(stage => stage.kind === 'data_entry').status, '待接入');
assert.ok(expanded.edges.some(edge => edge.from === 'dataset' && edge.to === 'evaluation' && edge.kind === 'validation'));
assert.ok(expanded.edges.some(edge => edge.from === 'inputs' && edge.to === 'data-entry:observations'));
assert.ok(!expanded.edges.some(edge => edge.from === 'inputs' && edge.to === 'dataset'));
assert.strictEqual(expandDataEntry(expanded, fixture.inspection), expanded);
assert.strictEqual(expandDataEntry(base, null), base);
assert.strictEqual(expandDataEntry(base, fixture.inspection, '0'.repeat(64)), base);
const renamed = structuredClone(fixture.inspection);
renamed.flow_presentation.stages.find(stage => stage.code === 'dataset').title = '平台调整后的训练与验证数据';
assert.equal(expandDataEntry(base, renamed).stages.find(stage => stage.code === 'dataset').title, '平台调整后的训练与验证数据');
assert.equal(base.stages.length, 5);
assert.equal(JSON.stringify(fixture), before);
console.log(JSON.stringify({ base_stages: 5, expanded_stages: 6, native_stages: native.stages.length, expanded_edges: 6,
  input_immutable: true, idempotent: true, validation_branch: true, shared_consumer: true, api_titles: true, wrong_definition_rejected: true,
  titles: expanded.stages.map(stage => stage.title) }, null, 2));
