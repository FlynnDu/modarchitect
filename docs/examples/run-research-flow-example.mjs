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
assert.equal(expanded.stages.length, 6);
assert.equal(expanded.edges.length, 6);
assert.equal(expanded.stages.filter(stage => stage.kind === 'data_entry').length, 1);
assert.equal(expanded.stages.find(stage => stage.kind === 'data_entry').status, '待接入');
assert.ok(expanded.edges.some(edge => edge.from === 'dataset' && edge.to === 'evaluation' && edge.kind === 'validation'));
assert.ok(expanded.edges.some(edge => edge.from === 'inputs' && edge.to === 'data-entry:observations'));
assert.ok(!expanded.edges.some(edge => edge.from === 'inputs' && edge.to === 'dataset'));
assert.strictEqual(expandDataEntry(expanded, fixture.inspection), expanded);
assert.strictEqual(expandDataEntry(base, null), base);
assert.equal(base.stages.length, 5);
assert.equal(JSON.stringify(fixture), before);
console.log(JSON.stringify({ base_stages: 5, expanded_stages: 6, expanded_edges: 6,
  input_immutable: true, idempotent: true, validation_branch: true,
  titles: expanded.stages.map(stage => stage.title) }, null, 2));
