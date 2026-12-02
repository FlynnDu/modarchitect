const ID_KEYS = new Set(["company_id", "entity_id", "entity_info_id", "site_id"]);
const MAX_ID = "9223372036854775807";
const MAX_SAFE_ID = String(Number.MAX_SAFE_INTEGER);
const decimal = /^(0|[1-9][0-9]*)$/;
const exceeds = (value, limit) => value.length > limit.length || value.length === limit.length && value > limit;
const businessContainer = (value) => value && typeof value === "object" && !Array.isArray(value)
  && typeof value.provider_name === "string" && Object.hasOwn(value, "company_id");
// InputRecipe/inspection 参数、观测值和 JSON Schema 是任意科学内容，内部同名键没有业务身份语义。
const SCIENTIFIC_CONTENT = new Set(["input_recipes", "parameters", "values", "schema"]);

function semanticState(value, path, parentOpaque = false) {
  const key = path.at(-1), opaque = parentOpaque || SCIENTIFIC_CONTENT.has(key);
  const explicit = key === "business_context" || key === "business_binding"
    || path.length === 1 && (key === "implementation_defaults" || key === "study")
    || path.length === 2 && path[0] === "payload" && key === "study";
  return { path, opaque, business: !opaque && value && typeof value === "object" && !Array.isArray(value)
    && (path.length === 0 ? businessContainer(value) : explicit) };
}

function invalid(message) {
  const error = new Error(message); error.name = "BusinessJSONError"; return error;
}

export function businessIdValue(key, value) {
  if (!ID_KEYS.has(key)) throw invalid("不支持此业务编号字段。");
  if (typeof value === "number") {
    if (!Number.isSafeInteger(value)) throw invalid(key + " 已超出安全整数精度，请重新读取原始业务编号，不能使用已舍入的数值。");
    value = String(value);
  }
  if (typeof value !== "string" || !decimal.test(value)) throw invalid(key + " 必须填写规范的非负十进制整数编号。");
  if (exceeds(value, MAX_ID)) throw invalid(key + " 超出业务整数编号范围（最大 " + MAX_ID + "）。");
  if (key === "company_id" && value === "0") throw invalid("company_id 企业编号必须大于零。");
  return exceeds(value, MAX_SAFE_ID) ? value : Number(value);
}

export function parseBusinessJSON(text) {
  const tokens = new WeakMap();
  const parsed = JSON.parse(text, function (key, value, context) {
    if (ID_KEYS.has(key) && typeof value === "number") {
      if (!tokens.has(this)) tokens.set(this, {});
      tokens.get(this)[key] = context?.source;
    }
    return value;
  });
  const visit = (value, path = [], parentOpaque = false) => {
    if (!value || typeof value !== "object") return;
    const state = semanticState(value, path, parentOpaque);
    if (state.opaque) return;
    if (state.business) for (const key of ID_KEYS) {
      if (!Object.hasOwn(value, key) || value[key] === null) continue;
      const original = tokens.get(value)?.[key];
      if (typeof value[key] === "number" && !Number.isSafeInteger(value[key]) && original === undefined) throw invalid("当前浏览器无法无损读取业务整数编号，请升级浏览器后重试。");
      value[key] = businessIdValue(key, original ?? value[key]);
    }
    for (const [key, entry] of Object.entries(value)) visit(entry, [...path, key], state.opaque);
  };
  visit(parsed);
  return parsed;
}

export function stringifyBusinessJSON(value, space) {
  const states = new WeakMap();
  return JSON.stringify(value, function (key, entry) {
    const parent = states.get(this);
    if (parent?.business && ID_KEYS.has(key) && entry !== null && entry !== undefined) {
      const exact = businessIdValue(key, entry);
      if (typeof exact === "number") return exact;
      if (typeof JSON.rawJSON !== "function") throw invalid("当前浏览器无法无损发送或导出业务整数编号，请升级浏览器后重试。");
      return JSON.rawJSON(exact);
    }
    if (entry && typeof entry === "object") states.set(entry, semanticState(entry, parent ? [...parent.path, key] : [], parent?.opaque));
    return entry;
  }, space);
}
