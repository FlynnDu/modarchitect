// 业务流程图 ViewModel 参考；仅解释数据进入方式，不执行采集/构表/训练。
import { dependencyLayers } from '../../modarchitect/web/designer/graph-layout.js';

export function expandDataEntry(base, inspection) {
  const port = base.split?.context?.observed;
  if (!port || inspection?.operation !== 'train') return base;
  const source = base.stages.find(stage => stage.kind === 'input' && stage.inputCode === port);
  const dataset = base.stages.find(stage => stage.code === 'dataset' && stage.kind === 'partition');
  const material = inspection.materials?.find(item => item.code === port && item.kind === 'observations');
  const code = 'data-entry:' + port;
  if (!source || !dataset || !material || base.stages.some(stage => stage.code === code)) return base;
  const incoming = base.edges.find(edge => edge.from === source.code && edge.to === dataset.code && edge.kind === 'data');
  if (!incoming) return base; // 缺真实来源连接时不猜测一条新边。

  const sources = material.sources || [];
  const names = category => [...new Set(sources.filter(item => item.category === category).map(item => item.source_name))].join('、');
  const items = [];
  for (const [category, title] of [['third_party', '第三方取数'], ['manual', '人工录入'], ['platform_analysis', '平台分析记录'], ['iot_platform', '物联网监测']]) {
    const value = names(category);
    if (value) items.push([title, value]);
  }
  items.push(['进入前检查', '字段、单位、来源、范围与质量按服务端规则验收'],
    ['样本配对', '按真实采样身份和准确时间合同配对'], ['输出资料', '当前方法的观测表；本次数据集以实际回执为准']);
  const entry = {
    code, kind: 'data_entry', inputCode: port, title: '数据接入与样本构建',
    icon: 'database', accent: 'green', tone: 'neutral',
    status: Number.isInteger(base.split.rows) ? '待核对' : '待接入',
    headline: '取数 / 录入 → 校验 → 配对', description: '按准确来源进入当前方法',
    highlight: '通道可用不等于本次资料已就绪', items,
    note: '本卡解释进入方式；实际数量与成功状态以来源回执和数据集为准。',
    detailTitle: '查看数据进入方式',
    details: [...items.slice(6).map(([title, value]) => title + '：' + value),
      ...sources.map(item => item.source_name + ' · ' + item.variable_code + ' · ' +
        (item.execution.available ? '通道支持接入' : item.execution.reason || '来源待核对'))],
  };
  const edges = base.edges.filter(edge => edge !== incoming);
  edges.push({ from: source.code, to: code, kind: 'data', label: '按来源合同取数 / 录入', labels: ['按来源合同取数 / 录入'], ports: [] },
    { ...incoming, from: code, label: '验收并构建本次观测表', labels: ['验收并构建本次观测表'] });
  const stages = [...base.stages, entry];
  const { layers, depth } = dependencyLayers(stages.map(stage => ({ ...stage, key: stage.code })), edges.map(edge => [edge.from, edge.to]));
  return { ...base, stages: layers.flat(), edges, depth, layers: layers.map(layer => layer.map(stage => stage.code)) };
}
