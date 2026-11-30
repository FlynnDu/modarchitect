import { formatUnit } from "./modeling.js?v=flow-contracts1";
import { renderAgronomicResult } from "./agronomic-results.js?v=flow-contracts1";

export const evaluationLabels = { rmse: "RMSE", mae: "MAE", r2: "R²", bias: "平均偏差" };

export function evaluationValues(metric) {
  return Object.entries(evaluationLabels).filter(([code]) => Object.hasOwn(metric, code)).map(([code, label]) => {
    const number = metric[code];
    const value = Number.isFinite(number) ? number.toFixed(4) + (code === "r2" ? "" : " " + formatUnit(metric.unit)) : "暂不可计算";
    return [label, value];
  });
}

export function renderEvaluation(host, metric, targetName) {
  const text = (tag, value) => { const item = document.createElement(tag); item.textContent = value; return item; };
  const item = text("div", ""); item.className = "research-metric";
  item.append(text("span", targetName));
  if (metric.status === "evaluated") {
    for (const [name, value] of evaluationValues(metric)) item.append(text("strong", name + " " + value));
  } else {
    const status = { reference_unit_mismatch: "单位不一致，无法评价", no_paired_observations: "没有可配对实测" };
    item.append(text("strong", status[metric.status] || "待实测评价"));
  }
  if (Number.isFinite(metric.coverage)) {
    const pairs = metric.rows + (Number.isInteger(metric.expected_rows) ? " / " + metric.expected_rows : "");
    item.append(text("span", pairs + " 条配对 · 覆盖 " + (metric.coverage * 100).toFixed(0) + "%"));
  }
  if (Number.isInteger(metric.observation_units)) item.append(text("span", metric.observation_units + " 个观测对象；重复观测不代表独立试验重复。"));
  for (const [key, label] of [["missing_prediction_rows", " 条实测缺少预测"], ["unmatched_prediction_rows", " 条预测未匹配本批实测"], ["excluded_prediction_rows", " 条预测在本次评价时段外"]]) {
    if (metric[key] > 0) item.append(text("span", metric[key] + label));
  }
  host.append(item);
}

// 旧方案省略操作以保持请求身份；新方案把研究目的明确送往服务端核验。
export function runOperation(plan) {
  if (plan.schema_version !== "1.5") return {};
  const operation = { train: "train", explore: "analyze", simulate: "simulate", fit: "calibrate" }[plan.purpose];
  if (!operation) throw new Error("这个研究目的尚未接入执行，请选择已保存模型预测或调整研究设置。");
  return { operation };
}

export function renderSummary(host, value) {
  if (renderAgronomicResult(host, value)) return true;
  if (value?.format !== "research_descriptive_summary_v1") return renderNativeResult(host, value);
  const text = (tag, content) => { const item = document.createElement(tag); item.textContent = content; return item; };
  host.append(text("p", `${value.business_date_start} — ${value.business_date_end} · ${value.row_count} 条观测 · ${value.object_count} 个地块作物种植季。多天观测不等于多个独立试验单位。`));
  const table = document.createElement("table"); table.className = "research-table";
  const heading = document.createElement("tr");
  for (const title of ["指标与单位", "记录数", "最小值", "最大值", "均值", "样本标准差"]) heading.append(text("th", title));
  table.append(heading);
  for (const variable of value.variables) {
    const row = document.createElement("tr");
    row.append(text("td", variable.name + " · " + formatUnit(variable.unit)));
    for (const key of ["count", "minimum", "maximum", "mean", "sample_std"]) row.append(text("td", variable[key] === null ? "样本不足" : Number(variable[key].toFixed(6)).toString()));
    table.append(row);
  }
  host.append(table); return true;
}

export function renderCollectionReport(host, report, variables) {
  if (!report) return;
  const text = (tag, content) => { const item = document.createElement(tag); item.textContent = content; return item; };
  const label = (code) => variables?.find((variable) => variable.code === code)?.name || code;
  const section = document.createElement("section");
  section.append(text("h4", "采集指标汇总"));
  if (report.report_summaries.length) {
    const table = document.createElement("table"); table.className = "research-table";
    const heading = document.createElement("tr");
    for (const title of ["指标", "观测对象", "周期起始日", "统计口径", "结果"]) heading.append(text("th", title));
    table.append(heading);
    for (const item of report.report_summaries) {
      const sample = item.sample_ref && item.sample_ref !== item.point_ref ?
        (({ plant: "单株", quadrat: "样方" }[item.unit_kind] || "样本") + " " + item.sample_ref) : null;
      const object = [item.object.field_ref, item.object.season_ref, item.point_ref, sample, item.variety_no].filter(Boolean).join(" · ");
      const operation = item.temporal_support === "static" ? "静态参考" :
        (item.period === "week" ? "每周" : "每日") + ({ mean: "均值", median: "中位数" }[item.operation] || item.operation);
      const row = document.createElement("tr");
      for (const value of [label(item.variable_code), object, item.period_start, operation,
        Number(item.value.toPrecision(6)) + " " + formatUnit(item.unit)]) row.append(text("td", value));
      table.append(row);
    }
    const container = document.createElement("div"); container.className = "research-table-wrap";
    container.append(table); section.append(container);
  }
  if (report.missing_report_indicators.length) {
    section.append(text("p", "待补资料 · " + report.missing_report_indicators.map(label).join("、")));
  }
  host.append(section);
}

export function renderModelRelationships(host, pipeline) {
  host.replaceChildren();
  const text = (tag, content) => { const item = document.createElement(tag); item.textContent = content; return item; };
  for (const bundle of Object.values(pipeline.states || {})) {
    if (bundle.format !== "linear_state_v1") continue;
    const state = bundle.state, group = document.createElement("section");
    group.append(text("h4", "模型学到的因素与生长目标关系"));
    for (const [index, target] of bundle.target_columns.entries()) {
      group.append(text("p", target.name + " · " + formatUnit(target.unit) + "；截距 " + Number(state.intercepts[target.code].toPrecision(6))));
      const table = document.createElement("table"); table.className = "research-table";
      const heading = document.createElement("tr");
      for (const title of ["候选因素", "因素单位", "拟合系数（目标单位 / 因素单位）"]) heading.append(text("th", title));
      table.append(heading);
      for (const feature of bundle.feature_columns) {
        const row = document.createElement("tr");
        row.append(text("td", feature.name), text("td", formatUnit(feature.unit)), text("td", Number(state.coefficients[feature.code][index].toPrecision(6))));
        table.append(row);
      }
      group.append(table);
    }
    group.append(text("p", "这些参数描述控制其他已选因素后的线性拟合关系，不代表因果；不同单位的系数大小不能直接当作因素重要性。预测可靠性须结合留出观测误差判断。"));
    if (pipeline.training_data_kind === "synthetic") group.append(text("p", "当前关系来自合成演示数据，不能作为真实农业结论。"));
    host.append(group);
  }
  host.hidden = !host.childElementCount;
}

function renderNativeResult(host, value) {
  const text = (tag, content) => { const item = document.createElement(tag); item.textContent = content; return item; };
  const payload = value?.payload;
  if (payload && value.product) {
    const productNames = { greenhouse_reference_et: "温室日参考蒸散", greenhouse_weighing_crop_et_day: "完整 24 小时称重耗水", greenhouse_crop_et_comparison: "气象估算与称重实测对照" };
    host.append(text("h4", payload.algorithm ? "方法的独立留出评价" : productNames[value.product.code] || value.product.code));
    if (payload.algorithm && Array.isArray(payload.rows)) {
      const methods = { random_forest: "随机森林", xgboost: "XGBoost", gaussian_process: "高斯过程", lstm: "LSTM", convlstm: "ConvLSTM" };
      host.append(text("p", `方法 ${methods[payload.algorithm] || "所选预测方法"} · 训练 ${payload.training_count} 条 · 留出 ${payload.rows.length} 条 · MAE ${payload.mae.toFixed(5)} · RMSE ${payload.rmse.toFixed(5)} ${formatUnit(payload.target.unit)}`));
      const table = document.createElement("table"); table.className = "research-table";
      const heading = document.createElement("tr"); for (const label of ["试验对象", "预测目标时刻", "预测值", "实测值"]) heading.append(text("th", label)); table.append(heading);
      for (const row of payload.rows) {
        const line = document.createElement("tr");
        for (const item of [row.unit_ref, row.target_at, row.estimated.map((v) => v.toFixed(4)).join("、"), row.observed.map((v) => v.toFixed(4)).join("、")]) line.append(text("td", item));
        table.append(line);
      } host.append(table);
    } else if (Array.isArray(payload.hours)) {
      const table = document.createElement("table"); table.className = "research-table";
      const heading = document.createElement("tr"); for (const label of ["小时开始", "耗水（g/h）", "蒸腾（g/h）"]) heading.append(text("th", label)); table.append(heading);
      for (const hour of payload.hours) {
        const line = document.createElement("tr"); line.append(text("td", hour.scope.started_at), text("td", Number(hour.evapotranspiration_g_h.toFixed(4))), text("td", hour.transpiration_g_h === null ? "缺少蒸发分离证据" : Number(hour.transpiration_g_h.toFixed(4)))); table.append(line);
      } host.append(table);
    } else {
      const names = { reference_et_mm_d: "日参考蒸散（mm/d）", estimated_crop_et_mm_d: "模型日耗水（mm/d）", weighing_crop_et_mm_d: "称重日耗水（mm/d）", ground_area_m2: "栽培地面面积（m²）", et0_mm_d: "日参考蒸散（mm/d）", crop_et_mm_d: "作物日耗水（mm/d）", model_crop_et_mm_d: "模型日耗水（mm/d）", measured_crop_et_mm_d: "称重日耗水（mm/d）", difference_mm_d: "模型减实测（mm/d）", et_mm_d: "日蒸散（mm/d）", business_date: "业务日期" };
      const table = document.createElement("table"); table.className = "research-table";
      for (const [key, item] of Object.entries(payload)) if (typeof item === "number" || key === "business_date") {
        const line = document.createElement("tr"); line.append(text("th", names[key] || key), text("td", typeof item === "number" ? Number(item.toFixed(6)).toString() : item)); table.append(line);
      } host.append(table);
    }
  } else if (Array.isArray(value?.module_scores) && value.overall) {
    host.append(text("h4", "地块条件与结论适用性"), text("p", value.overall.comment));
    const table = document.createElement("table"); table.className = "research-table";
    const heading = document.createElement("tr"); for (const title of ["模块", "分数 / 状态", "依据与缺项"]) heading.append(text("th", title)); table.append(heading);
    for (const module of value.module_scores) {
      const line = document.createElement("tr"); line.append(text("td", module.name), text("td", module.score === null ? module.grade : module.score), text("td", module.unscored_reason || module.overall_exclusion_reason || module.score_scope)); table.append(line);
    } host.append(table);
  } else return false;
  return true;
}
