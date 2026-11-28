import { nodeRecord, requestInput, sourceFor } from "./editor.js?v=continuous1";

// 旧合同按准确表单身份补读展示声明，不改写已登记的组件版本或科学单位。
const legacyFields = {
  operation: { title: "操作", default: "fit", labels: { fit: "拟合", evaluate: "求值" } },
  axis_kind: { title: "时间轴", default: "elapsed_days", labels: { elapsed_days: "天数（按驱动指标的起点）", growing_degree_days: "生长度日" } },
  x_code: { title: "驱动变量", "x-research-variables": { table_port: "observations", roles: ["driver"] } },
  target_code: { title: "目标变量", "x-research-variables": { table_port: "observations", roles: ["target"], observed: true } },
  cutoff: { title: "拟合截止日期" },
  degree_day_definition: { title: "积温定义" },
  allow_extrapolation: { title: "允许外推" },
  simulation_only: { title: "仅用于模拟" },
};

export function requestProperties(schema, value = {}) {
  return Object.entries(schema?.properties || {}).map(([name, field]) => {
    const reference = field.$ref?.match(/^#\/\$defs\/([\w]+)$/)?.[1];
    const resolved = reference ? { ...schema.$defs[reference], ...field } : field;
    const property = schema.title === "LogisticGrowthRequest" ? { ...resolved, ...legacyFields[name] } : resolved;
    if (schema.title === "LogisticGrowthRequest" && name === "x_code") {
      return [name, { ...property, "x-research-variables": { ...property["x-research-variables"], unit: value?.axis_kind === "growing_degree_days" ? "deg_c_day" : "day" } }];
    }
    return [name, property];
  });
}

export function defaults(schema) {
  if (!schema) return null;
  return Object.fromEntries(requestProperties(schema).filter(([, field]) => field.default !== undefined)
    .map(([name, field]) => [name, structuredClone(field.default)]));
}

// 用准确组件的输出声明展开编辑器已知的列。null 表示当前无法确定表结构。
export function observationColumns(definition, source, records, visited = new Set()) {
  if (!source) return null;
  if (!source.node) {
    const recipe = definition.input_recipes[source.port];
    return recipe ? new Map((recipe.variable_codes || []).map((code) => [code, { origin: code }])) : null;
  }
  const key = `${source.node}:${source.port}`;
  if (visited.has(key)) return null;
  const node = definition.composition.nodes.find((entry) => entry.code === source.node);
  if (!node) return null;
  const component = nodeRecord(node, records)?.definition;
  const next = new Set(visited).add(key);
  const input = (port) => observationColumns(definition, sourceFor(node, port), records, next);
  if (source.port === "table" && component?.code === "research_table_upgrade") return input("table");
  if (source.port === "table" && component?.code === "research_table_join") {
    const left = input("left"), right = input("right");
    return left && right ? new Map([...left, ...right]) : null;
  }
  const declaration = component?.configuration?.research_model?.table_outputs?.[source.port];
  if (!declaration) return null;
  const values = definition.input_recipes[requestInput(definition, node)]?.value || {};
  const generated = { origin: null, node: node.code, dateAxis: false };
  if (declaration.predicted) {
    return new Map(declaration.predicted.flatMap((field) => values[field] || []).map((code) => [code, generated]));
  }
  const tables = [declaration.inherit, ...(declaration.merge || [])].map(input);
  if (tables.some((table) => !table)) return null;
  const columns = new Map(tables.flatMap((table) => [...table]));
  for (const field of declaration.computed || []) {
    if (values[field]) columns.set(values[field], { ...generated, dateAxis: declaration.exact_dates?.includes(field) || false });
  }
  if (declaration.append) {
    const append = declaration.append, column = input(append.port)?.get(values[append.column]);
    if (!column || !values[append.as]) return null;
    columns.set(values[append.as], column);
  }
  return columns;
}

export function variableCandidates(definition, node, spec, records = new Map()) {
  const columns = observationColumns(definition, node && sourceFor(node, spec.table_port), records);
  const reportOnly = new Set((definition.report?.summaries || []).map((item) => item.variable_code));
  const pending = new Set(definition.pending_input_bindings || []);
  const primaryTargets = definition.crop_code && spec.roles?.join() === "target" ? new Set(definition.evaluation.target_codes) : null;
  return definition.variables.filter((item) => {
    const column = columns?.get(item.code);
    const origin = column ? column.origin : item.code;
    const requirement = definition.collection_requirements.find((row) => row.variable_code === origin);
    return !reportOnly.has(item.code) && (!pending.has(item.code) || column && !spec.new_column) && (!primaryTargets || primaryTargets.has(item.code)) &&
    (definition.schema_version === "1.5" || spec.roles?.includes(item.role)) && (!spec.unit || item.unit === spec.unit)
    && (!spec.observed || (spec.roles?.join() === "driver" && (!column || column.dateAxis || origin !== null) || requirement)
      && (!requirement?.catalog_binding?.value_nature || requirement.catalog_binding.value_nature === "observed"))
    && (!columns || (spec.new_column ? !column : Boolean(column)));
  });
}
