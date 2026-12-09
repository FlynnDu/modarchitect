import { element } from "./visuals.js?v=continuous1";
import { inputName } from "./input-provision.js?v=fixed-sampling1";
import { mountObservationWindows } from "./observation-windows.js?v=static-training1";
import { mountObservationAlignment } from "./observation-alignment.js?v=frequency1";
import { frequencyAlignmentCard } from "./frequency-alignment.js?v=frequency1";

const reportAggregations = [["mean", "平均值"], ["median", "中位数"]];
const dailyAggregationNames = { mean: "平均数", max: "最大数", min: "最小数", median: "中位数", std: "标准差" };
const byId = (id) => document.getElementById(id);
const itemKey = (item) => `${item.item_code}@${item.item_version}`;
const isEnabled = (item) => item.enabled !== false;
function arrangementValue(field, value) {
  if (value == null) return "未设置";
  if (field === "growth_stages") return value.mode === "all" ? "全周期" : "阶段 " + (value.stage_codes || []).join("、");
  if (field === "execution_window") return `${value.start_date} 至 ${value.end_date}`;
  if (field === "completion_window") return `${value.duration_days || 1} 天`;
  if (field === "assignment") return value === "specified_collector" ? "指定采集人员" : "地块负责人";
  if (field === "enabled") return value ? "启用" : "停用";
  return String(value);
}
const issueText = {
  no_mapping_for_crop: "当前作物与已确认采集项中未找到映射，可先更新采集项再核对来源",
  ambiguous_mapping: "存在多条采集映射，请核对来源",
  missing_source_selectors: "缺少必要的取数属性",
  invalid_source_selectors: "取数属性无法使用",
  conflicting_source_selectors: "取数属性有冲突",
  source_binding_changed: "来源版本已变化",
  unknown_indicator: "指标已不在当前目录",
  unsupported_category: "该来源需要独立的采集流程",
};

function selectField(title, choices, value, change) {
  const input = element("select"), label = element("label", "", title);
  for (const [code, name] of choices) input.add(new Option(name, code));
  input.value = value;
  if (change) input.addEventListener("change", () => change(input.value));
  label.append(input);
  return label;
}

export function dailyAggregationName(value, reportOnly = false) {
  return value ? dailyAggregationNames[value] || value : reportOnly ? "沿用报告汇总方式" : "未设置";
}

export function dailyAggregationField(entry, value) {
  const choices = entry.daily_aggregation_options.map((code) => [code, dailyAggregationName(code)]);
  const label = selectField("同日多条观测", choices, value || "");
  const input = label.querySelector("select");
  input.dataset.dailyAggregation = "";
  input.setAttribute("aria-label", entry.variable.name + "的日内聚合");
  return label;
}

export function collectionSignature(plan) {
  return JSON.stringify([plan.crop_code, plan.collection_requirements.map((item) => [item.code, item.catalog_binding, item.unit_kind])]);
}

export function mountCollectionSettings({ getDefinition, onEdit, request, getInputCatalog, onCropChange, onIssue, requiresCrop, cropPolicy, removeTarget, promoteTarget }) {
  const crop = byId("wizard-crop"), cropStatus = byId("wizard-crop-status"), status = byId("wizard-collection-status");
  const prepare = byId("wizard-prepare-collection");
  const regroup = byId("wizard-regroup-collection");
  const editor = byId("wizard-collection-editor"), itemsHost = byId("wizard-collection-items");
  const issueHost = byId("wizard-collection-issues");
  const advance = byId("wizard-next-initialize");
  let knownCrops = [], selectedSignature = null, resolvedItems = [], pending = false, error = "", loadedCrop = null;
  let selectedItem = null, editorKey = "", tableKey = "", issuesKey = "", cropOptionsKey = "", dirty = false, unresolved = [], generation = 0;
  let stages = null, stageRequest = 0;
  const pendingRules = new Map();
  let windowsDirty = false, alignmentDirty = false;
  let regroupSession = null;
  const conflictHost = element("section", "sampling-panel");
  conflictHost.hidden = true;
  status.after(conflictHost);
  const windows = mountObservationWindows(byId("wizard-observation-windows"), { getDefinition,
    onEdit(plan) { pendingRules.clear(); onEdit(plan); },
    onDirty(value) { windowsDirty = value; updateControls(getDefinition()); } });
  const alignmentHost = element("section", "sampling-panel");
  byId("wizard-observation-windows").after(alignmentHost);
  const frequencyHost = element("div");
  alignmentHost.before(frequencyHost);
  let frequencyKey = null, frequencyGeneration = 0;
  const alignment = mountObservationAlignment(alignmentHost, { getDefinition, onEdit,
    onDirty(value) { alignmentDirty = value; updateControls(getDefinition()); } });

  function showFrequency(plan, matched) {
    const hasModelPair = plan.evaluation.target_codes.length && Object.values(plan.input_recipes)
      .some((recipe) => recipe.kind === "observations" && recipe.variable_codes?.some((code) => !plan.evaluation.target_codes.includes(code)));
    const key = matched && hasModelPair && plan.collection_plan?.filter(isEnabled).length > 1
      ? JSON.stringify([collectionSignature(plan), plan.collection_plan, plan.collection_timing,
        plan.purpose, plan.objective, plan.input_recipes, plan.evaluation.target_codes, plan.observation_alignment]) : null;
    if (key === frequencyKey) return;
    frequencyKey = key;
    const token = ++frequencyGeneration;
    frequencyHost.replaceChildren();
    alignment.setFrequencyGuidance(null);
    if (!key || !request) return;
    request("./validate?include_frequency_alignment=true", plan).then(({ frequency_alignment: data } = {}) => {
      if (token !== frequencyGeneration) return;
      const card = frequencyAlignmentCard(data, { onAction(action, code, input) {
        if (action === "sync_intervals") {
          const control = [...itemsHost.querySelectorAll("[data-collection-edit]")].find((button) =>
            button.dataset.collectionEdit === input.item_code && button.dataset.collectionVersion === input.item_version);
          control?.click();
        } else alignment.open(action, code);
      } });
      frequencyHost.replaceChildren(...(card ? [card] : []));
      alignment.setFrequencyGuidance(data);
    }).catch(() => {
      if (token === frequencyGeneration) frequencyKey = null;
    });
  }

  function edit(update) {
    const plan = structuredClone(getDefinition());
    update(plan);
    onEdit(plan);
  }

  async function loadCrops() {
    if (!request) return;
    try {
      const result = await request("/api/v1/model-center/crop-types");
      knownCrops = result.items;
      render(getDefinition());
    } catch (exc) { cropStatus.textContent = exc.message; }
  }

  crop.addEventListener("change", () => {
    const policy = cropPolicy();
    if (policy?.locked || (crop.value && policy && !policy.crops.some((item) => item.crop_code === crop.value))) return;
    generation++; pending = false; pendingRules.clear();
    edit((plan) => {
      delete plan.collection_plan;
      delete plan.crop_variety_no;
      if (crop.value) plan.crop_code = crop.value;
      else delete plan.crop_code;
    });
  });

  async function loadStages(code, force = false) {
    if (!request || (stages?.crop_code === code && (stages.status === "loading" || !force && stages.status !== "unavailable"))) return;
    const token = ++stageRequest;
    stages = { crop_code: code, status: "loading", items: [] };
    try {
      const result = await request(`/api/v1/model-center/crop-types/${encodeURIComponent(code)}/growth-stages`);
      if (token !== stageRequest || getDefinition()?.crop_code !== code) return;
      stages = result?.crop_code === code ? result : { crop_code: code, status: "unavailable", items: [] };
    } catch {
      if (token !== stageRequest || getDefinition()?.crop_code !== code) return;
      stages = { crop_code: code, status: "unavailable", items: [] };
    }
    render(getDefinition());
  }

  async function resolve(plan, save, currentArchive = false) {
    if (pending || !plan?.crop_code || !request) return;
    const signature = collectionSignature(plan), requestGeneration = generation;
    if (selectedSignature !== null && selectedSignature !== signature) pendingRules.clear();
    const entries = getInputCatalog?.()?.items || [];
    const indicators = plan.collection_requirements.filter((row) => row.catalog_binding && ["manual", "third_party"].includes(row.source)).map((row) => {
      const binding = row.catalog_binding;
      const entry = entries.find((item) => item.source.binding?.contract_sha256 === binding.contract_sha256 && item.source.binding?.code === binding.code);
      return { key: entry?.key || `${binding.kind}:${binding.code}@${binding.definition_version}`, source_binding: binding };
    });
    pending = true; error = ""; render(plan);
    try {
      const itemRefs = !currentArchive && plan.collection_plan?.map(({ item_code, item_version }) => ({ item_code, item_version }));
      const regrouping = currentArchive && plan.collection_plan?.length;
      const response = indicators.length ? await request("/api/v1/model-center/collection-items/" + (regrouping ? "regroup" : "resolve"), {
        crop_code: plan.crop_code, indicators, ...(itemRefs ? { item_refs: itemRefs } : {}),
        ...(regrouping ? { previous_rules: regroupSession?.previousRules || plan.collection_plan.map(rule => pendingRules.get(itemKey(rule)) || rule), choices: regroupSession?.choices || [], keep_separate: regroupSession?.keepSeparate || [] } : {}),
      }) : { categories: [], unresolved: [] };
      const result = regrouping ? response.resolution : response;
      if (requestGeneration !== generation || signature !== collectionSignature(getDefinition())) return;
      selectedSignature = signature;
      resolvedItems = result.categories.flatMap((category) => category.items);
      unresolved = result.unresolved.map(({ key, reason }) => ({ name: entries.find((item) => item.key === key)?.variable.name || key, reason }));
      if (regrouping && response.conflicts.length) {
        regroupSession ||= { previousRules: structuredClone(plan.collection_plan), choices: [] };
        conflictHost.replaceChildren(element("h3", "", "合并后的采集安排有冲突"), element("p", "field-note", "原计划保持原样。请为下列作业明确采用一份安排，再核对并保存。"));
        for (const conflict of response.conflicts) {
          const group = element("div", "collection-rule");
          group.append(element("strong", "", conflict.display_name));
          const names = { interval_days: "采样间隔", completion_window: "完成窗口", collector_ref: "采集人员", assignment: "分配方式", enabled: "启停", growth_stages: "生育阶段", execution_window: "执行日期范围", local_time: "历史时刻", frequency_mode: "历史频率模式" };
          group.append(element("p", "field-note", "存在差异：" + conflict.fields.map(field => names[field] || field).join("、")));
          for (const [index, rule] of conflict.choices.entries()) {
            const details = element("p", "field-note", conflict.fields.map(field => `${names[field] || field}：${arrangementValue(field, rule[field])}`).join("；"));
            const button = element("button", "button button-secondary", `采用安排 ${index + 1} · ${rule.enabled === false ? "停用" : "启用"} · ${rule.collector_ref || "地块负责人"} · 每 ${rule.interval_days || "未定"} 天 · 完成窗口 ${rule.completion_window?.duration_days || 1} 天`);
            button.type = "button";
            button.addEventListener("click", () => {
              regroupSession.choices = [...regroupSession.choices.filter(choice => itemKey(choice) !== itemKey(conflict)),
                { item_code: conflict.item_code, item_version: conflict.item_version, rule }];
              resolve(getDefinition(), true, true);
            });
            group.append(details, button);
          }
          const keep = element("button", "button button-secondary", "保留这些项目各自的安排");
          keep.type = "button";
          keep.addEventListener("click", () => {
            regroupSession.keepSeparate = [...(regroupSession.keepSeparate || []), { item_code: conflict.item_code, item_version: conflict.item_version }];
            resolve(getDefinition(), true, true);
          });
          group.append(keep);
          conflictHost.append(group);
        }
        conflictHost.hidden = false;
        error = "请先处理采集项合并后的人员、频率或窗口冲突。";
        return;
      }
      conflictHost.hidden = true;
      if (currentArchive && resolvedItems.some((item) => !item.is_automatic && !item.archive)) {
        error = "当前目录尚未开放新的人工采集分类，原计划保持原样。";
        return;
      }
      if (save && !unresolved.length) edit((draft) => {
        if (!draft.collection_plan && !draft.collection_timing) draft.collection_timing = { version: "2.0" };
        if (currentArchive && draft.collection_timing?.version === "1.0") draft.collection_timing = { version: "2.0" };
        draft.collection_plan = regrouping ? response.collection_plan : activeRules(draft);
      });
      if (regrouping && !unresolved.length) regroupSession = null;
    } catch (exc) {
      if (requestGeneration === generation && signature === collectionSignature(getDefinition())) error = exc.message;
    } finally {
      if (requestGeneration === generation) { pending = false; render(getDefinition()); }
    }
  }

  function activeRules(plan) {
    return resolvedItems.map((item) => pendingRules.get(itemKey(item)) || plan.collection_plan?.find((rule) => itemKey(rule) === itemKey(item)) || {
      item_code: item.item_code, item_version: item.item_version, enabled: true, assignment: "field_manager",
      ...(item.is_automatic ? { interval_days: 1, local_time: "02:00" } : { interval_days: item.archive ? null : 3, completion_window: { duration_days: null },
        ...(item.archive ? { assignment: "specified_collector", collector_ref: null } : {}) }),
    });
  }

  function ruleEditor(item, detail, partial) {
    const row = element("form", "collection-rule"), title = detail?.display_name || item.item_code;
    row.append(element("h3", "", title));
    if (detail) {
      const summary = element("div", "sampling-source");
      summary.append(element("strong", "", detail.is_automatic ? "第三方自动" : "人工采集"), element("span", "", detail.indicators.map((indicator) => indicator.name).join("、")));
      row.append(summary);
      if (detail.archive && !detail.is_automatic) {
        row.append(element("p", "field-note", "本项独立设置采集人员、采样间隔和完成窗口；同一采样位置中的不同样株、样方仍分别记录。"));
        if (detail.archive.sampling_impact === "destructive") row.append(element("p", "field-note", "本项涉及破坏性取样或后续处理，请按测量规程保留真实样本及配对关系。"));
      }
    }
    const group = element("div", "wizard-fields"), enable = element("input"), interval = element("input"), duration = element("input"), who = element("input");
    enable.type = "checkbox"; enable.checked = isEnabled(item);
    interval.type = "number"; interval.name = "interval_days"; interval.min = "1"; interval.max = "366"; interval.step = "1";
    interval.value = item.frequency_mode === "event" ? "" : item.interval_days ?? (detail?.archive ? "" : getDefinition().collection_timing?.manual_interval_days) ?? "";
    duration.type = "number"; duration.name = "duration_days"; duration.min = "1"; duration.max = "366"; duration.step = "1";
    duration.value = item.completion_window?.duration_days ?? "";
    who.type = "text"; who.name = "collector_ref"; who.maxLength = 128; who.value = item.collector_ref ?? "";
    interval.placeholder = "填写本项每隔几天采集一次";
    function field(label, input) {
      const control = element("label", "", label); control.append(input); group.append(control); return control;
    }
    const timing = getDefinition().collection_timing, platform = Boolean(detail?.is_automatic);
    const staticReference = platform && detail.indicators.length > 0 && detail.indicators.every((entry) => entry.temporal_support === "static");
    const mixedReferences = platform && !staticReference && detail.indicators.some((entry) => entry.temporal_support === "static");
    const editable = Boolean(detail), manual = editable && !platform;
    if (detail?.independent_item_refs?.length > 1) {
      const separate = element("button", "button button-secondary", "需要不同频率或人员？分别安排成员项目");
      separate.type = "button";
      separate.dataset.splitWork = "";
      separate.disabled = pending;
      separate.addEventListener("click", () => {
        regroupSession = { previousRules: structuredClone(getDefinition().collection_plan), choices: [],
          keepSeparate: [{ item_code: item.item_code, item_version: item.item_version }] };
        resolve(getDefinition(), true, true);
      });
      row.append(separate);
    }
    const cadence = element("div", "collection-cadence-summary");
    cadence.append(element("strong", "", platform ? "平台自动采集" : "人工采样频率"));
    cadence.append(element("p", "", staticReference ? "实施时获取一次 · 观察周期内复用" : platform && !timing ? "沿用历史方案的自动采集安排" : mixedReferences ? "静态资料一次获取 · 日值资料每日 02:00 获取" : platform ? "每天 02:00 · 获取前一天资料" :
      item.frequency_mode === "event" ? "历史事件日期安排；填写间隔并保存后改为固定采样" : interval.value ? `本项每 ${interval.value} 天采集一次` : "请为本项填写采样间隔"));
    if (platform) cadence.append(element("small", "field-note", staticReference ? "保存准确土层和参考像元的来源记录，按采用窗口用于构表；不表示每日实测。失败可补采。" : !timing ? "保留已存频率与时刻，实施前核对展开的日历；修改人工项不会改变自动项安排。" : "北京时间，由系统调度；频率和时刻不可修改。来源尚未发布时按规则补采。"));
    if (manual && detail.indicators.some(indicator => indicator.code === "irrigation_depth_daily")) cadence.append(element("small", "field-note", "每条日灌溉值只代表所选业务日。间隔多天会缺少中间日期，不代表多日累计；需要连续每日资料时请设为每天，补录时选择灌溉所属日期。"));
    if (manual && !detail?.archive && timing?.manual_interval_days && !item.interval_days && item.frequency_mode !== "event") cadence.append(element("small", "field-note", "当前显示原方案继承的间隔。保存本项后按单项设置，其他采集项保持不变。"));
    if (!detail) cadence.append(element("small", "field-note", "采集项来源核对完成后才能编辑。"));
    group.append(cadence);
    const frequency = element("div", "collection-item-frequency");
    const intervalControl = field("采样间隔（天）", interval);
    frequency.append(intervalControl, element("p", "field-note", "每隔这些天开始一次采集，只设置当前采集项，其他采集项的间隔不变。"));
    frequency.hidden = !manual; group.append(frequency);
    interval.disabled = !manual; interval.required = manual;
    const durationControl = field("采集持续天数（选填）", duration); durationControl.hidden = !detail || platform; duration.disabled = !manual;
    duration.placeholder = "留空：仅计划当天";
    const durationHint = element("small", "field-note", "全天采集。留空表示仅计划当天；填写 3 天表示含开始日在内的 3 天内完成一次。持续天数不能超过采样间隔，避免与下次任务重叠。过后补录仍须填写窗口内的真实采样日期。");
    durationHint.id = "collection-duration-hint"; duration.setAttribute("aria-describedby", durationHint.id); durationControl.append(durationHint);
    const syncDuration = () => {
      const days = Number(interval.value);
      duration.max = Number.isInteger(days) && days >= 1 && days <= 366 ? String(days) : "366";
      duration.setCustomValidity(manual && days >= 1 && duration.value && Number(duration.value) > days ? "采集持续天数不能超过采样间隔，请缩短持续天数或增加间隔。" : "");
    };
    interval.addEventListener("input", syncDuration); duration.addEventListener("input", syncDuration); syncDuration();
    if (manual && item.local_time) durationControl.append(element("small", "field-note", "原计划时刻为 " + item.local_time + "，保存本项后改为全天。已发布版本和已实施任务保持原规则。"));
    if (detail) {
      const subject = element("input"); subject.readOnly = true; subject.value = samplingSubject(detail);
      field("采样对象", subject);
      if (detail.requires_sampling_points) group.append(element("p", "field-note", "实施计划时，每块地必须选择一个或多个已授权采样单元，可以是点或圈定区域。测量所需的样本编号、面积等证据按表单填写。"));
      if (detail.legacy_field_scope) {
        group.append(element("p", "sampling-warning", "当前方案保留历史地块来源。请采用新版模板创建现场采样研究，已有记录保持原口径。"));
      }
    }
    const syncCollector = () => { who.required = manual && enable.checked; };
    enable.addEventListener("change", syncCollector); syncCollector();
    if (!detail?.is_automatic) {
      who.disabled = !manual;
      who.placeholder = "填写业务系统中的采集人员 ID";
      field("指定采集人员 ID", who);
      group.append(element("p", "field-note", "作为本方案的默认采集人员；实施时按实际地块、采样位置核对或调整，并检查人员授权。"));
    }
    group.append(element("p", "field-note", "观察日期统一使用本研究的共享周期，无需为此采集项单独设定年份和日期。"));
    const stageMode = element("select");
    stageMode.add(new Option("全周期", "all"));
    stageMode.add(new Option("选择生育阶段", "selected"));
    stageMode.value = item.growth_stages?.mode || (detail?.requires_tuber_formation ? "selected" : "all");
    stageMode.options[0].disabled = Boolean(detail?.requires_tuber_formation);
    stageMode.options[1].disabled = (Boolean(detail?.is_automatic) && !getDefinition().observation_windows) || stages?.status !== "approved";
    stageMode.disabled = Boolean(detail?.legacy_field_scope);
    field("作物生长周期", stageMode);
    const stageOptions = element("fieldset", "sampling-stage-options"), legend = element("legend", "", "生育阶段（可多选）");
    stageOptions.append(legend);
    const stageItems = (stages?.items || []).filter((stage) => !detail?.requires_tuber_formation
      || stages.potato_tuber_formation_codes?.includes(stage.code));
    for (const stage of stageItems) {
      const label = element("label", "", stage.name), option = element("input");
      option.type = "checkbox"; option.value = stage.code;
      option.checked = item.growth_stages?.stage_codes?.includes(stage.code) || false;
      label.title = [stage.description, stage.applicability].filter(Boolean).join("；");
      label.prepend(option); stageOptions.append(label);
    }
    const ready = !stageMode.options[1].disabled && Boolean(stageItems.length);
    const stageNote = detail?.legacy_field_scope ? "当前方案保留历史地块来源；新版模板按固定采样范围配置生育阶段。"
      : detail?.is_automatic && !getDefinition().observation_windows ? "保存统一观察周期后，可按品种参考时长限定自动采集的阶段。"
      : stages?.status === "approved" ? detail?.requires_tuber_formation ? "只可选择 MLGrowth 已审核的马铃薯块茎形成阶段。" : "阶段来自第一步所选作物的 MLGrowth 模板。"
      : stages?.status === "loading" ? "正在读取 MLGrowth 作物生育阶段…"
      : stages?.status === "unavailable" ? "暂时无法读取 MLGrowth 阶段。可先保存日期，重新核对后再选阶段。"
      : "MLGrowth 尚未发布该作物可用的田间阶段。可先保存日期。";
    function showStages() { stageOptions.hidden = stageMode.value !== "selected" || !ready || stageMode.disabled; }
    stageMode.addEventListener("change", showStages); showStages();
    group.append(stageOptions, element("p", "field-note", stageNote));
    if (stages?.status === "approved" && !detail?.legacy_field_scope) {
      group.append(element("p", "field-note", "阶段清单由作物类型规定，各阶段参考天数在品种登记时填写。实际执行日期和阶段以本次任务为准。"));
      if (stages.note) group.append(element("p", "field-note", stages.note));
      for (const source of stages.sources || []) {
        const link = element(source.url ? "a" : "p", "field-note", source.title);
        if (source.url) { link.href = source.url; link.target = "_blank"; link.rel = "noopener noreferrer"; }
        group.append(link);
      }
    }
    field("启用此采集项", enable);
    const save = element("button", "button button-primary", "保存当前采集项"); save.type = "submit";
    save.disabled = !editable;
    const cancel = element("button", "button button-secondary", "取消"); cancel.type = "button";
    function finish() {
      dirty = false; editorKey = ""; render(getDefinition());
      [...itemsHost.querySelectorAll("[data-collection-edit]")].find((button) => button.dataset.collectionEdit === item.item_code)?.focus();
    }
    function markDirty() { dirty = true; cancel.disabled = false; updateControls(getDefinition()); }
    cancel.disabled = true;
    cancel.addEventListener("click", finish);
    const actions = element("div", "research-actions"); actions.append(cancel, save);
    row.addEventListener("input", markDirty);
    row.addEventListener("change", markDirty);
    row.addEventListener("submit", (event) => {
      event.preventDefault();
      if (!editable) return;
      syncDuration(); syncCollector();
      if (!row.reportValidity()) return;
      const changes = { enabled: enable.checked };
      if (manual) Object.assign(changes, { interval_days: Number(interval.value),
        local_time: null, completion_window: { duration_days: duration.value ? Number(duration.value) : null } });
      if (platform && timing) Object.assign(changes, { frequency_mode: "inherit", interval_days: null, local_time: null });
      if (!detail?.is_automatic) {
        if (who.required && !who.value.trim()) { who.value = ""; who.reportValidity(); return; }
        const collector = who.value.trim();
        changes.assignment = collector ? "specified_collector" : "field_manager";
        changes.collector_ref = collector || null;
      }
      const next = { ...item, ...changes };
      if (manual) delete next.frequency_mode;
      if (getDefinition().observation_windows) delete next.execution_window;
      if (!stageMode.disabled && stageMode.value === "all") next.growth_stages = { mode: "all" };
      if (!stageOptions.hidden) {
        const codes = [...stageOptions.querySelectorAll("input:checked")].map((input) => input.value);
        if (!codes.length) {
          stageOptions.querySelector("input")?.focus();
          stageError.hidden = false;
          return;
        }
        next.growth_stages = { mode: "selected", template_sha256: stages.template_sha256, stage_codes: codes };
      }
      pendingRules.set(itemKey(item), next);
      if (!partial) edit((plan) => { plan.collection_plan = plan.collection_plan.map((setting) => itemKey(setting) === itemKey(item) ? next : setting); });
      finish();
    });
    const stageError = element("p", "wizard-error", "请至少选择一个适用生育阶段。");
    stageError.setAttribute("role", "alert"); stageError.hidden = true;
    stageOptions.addEventListener("change", () => { stageError.hidden = true; });
    row.append(group, stageError, actions);
    return row;
  }

  function samplingSubject(detail) {
    if (detail.legacy_field_scope && !detail.requires_sampling_points) return "地块汇总（旧口径）";
    if (!detail.requires_sampling_points) return "整地块";
    return detail.indicators.some((indicator) => indicator.unit_kind === "field_season")
      ? "整地块与地块内指定采样单元" : "地块内指定采样单元（点或区域）";
  }

  function collectionTable(items, matched) {
    const table = element("table", "research-table sampling-table"); table.setAttribute("aria-label", "采集项与执行频率");
    const head = element("thead"), header = element("tr"), body = element("tbody");
    for (const name of ["采集项与指标", "方式", "频率 / 时间", "采样对象", "状态", "操作"]) {
      const cell = element("th", "", name); cell.scope = "col"; header.append(cell);
    }
    head.append(header); table.append(head, body);
    for (const item of items) {
      const detail = matched ? resolvedItems.find((entry) => entry.item_code === item.item_code && entry.item_version === item.item_version) : undefined;
      const active = selectedItem === itemKey(item);
      const row = element("tr"); row.classList.toggle("sampling-row-active", active);
      const label = element("th"); label.scope = "row"; label.append(element("strong", "", detail?.display_name || item.item_code));
      if (detail?.indicators.length) label.append(element("small", "", detail.indicators.map((entry) => entry.name).join("、")));
      if (detail?.indicators.some((entry) => ["field_missing", "pending_review"].includes(entry.planning_status))) label.append(element("small", "sampling-warning", "部分指标待审核或补字段"));
      const mode = element("td", "", detail ? detail.is_automatic ? "自动" : "人工" : "—");
      const timing = getDefinition().collection_timing, automatic = detail?.is_automatic;
      const staticReference = automatic && detail.indicators.length > 0 && detail.indicators.every((entry) => entry.temporal_support === "static");
      const mixedReferences = automatic && !staticReference && detail.indicators.some((entry) => entry.temporal_support === "static");
      const days = item.interval_days || timing?.manual_interval_days;
      const period = element("td", "", staticReference ? "实施时获取一次" : automatic && !timing ? "沿用历史自动采集安排" : mixedReferences ? "静态一次 · 日值每日" : automatic ? "平台每日采集前一日" : item.frequency_mode === "event" ? "历史事件日期 · 待填写间隔" : days ? `每 ${days} 天 · 本项频率` : "待填写采样间隔");
      if (automatic || item.local_time) period.append(element("small", "", staticReference ? "观察周期内复用" : automatic ? timing ? "02:00（北京时间）" : "实施前核对日历" : item.local_time));
      if (!automatic && item.completion_window) period.append(element("small", "", item.completion_window.duration_days ? "全天 · " + item.completion_window.duration_days + " 天内完成一次" : "计划当天全天"));
      if (item.execution_window) period.append(element("small", "", `${item.execution_window.start_date} 至 ${item.execution_window.end_date}`));
      if (item.growth_stages?.mode === "selected") period.append(element("small", "", item.growth_stages.stage_codes.map((code) =>
        stages?.items?.find((stage) => stage.code === code)?.name || code).join("、")));
      const scope = element("td", "", detail ? samplingSubject(detail) : "—");
      if (detail && !detail.is_automatic) scope.append(element("small", "", item.collector_ref ? `采集人 ${item.collector_ref}` : "待指定采集人员"));
      const state = element("td"); state.append(element("span", isEnabled(item) ? "sampling-state is-enabled" : "sampling-state", isEnabled(item) ? "启用" : "停用"));
      const actions = element("td"), button = element("button", "button button-secondary", automatic ? "配置范围" : "编辑"); button.type = "button";
      for (const [cell, label] of [[mode, "方式"], [period, "频率 / 时间"], [scope, "采样对象"], [state, "状态"]]) cell.dataset.label = label;
      button.dataset.collectionEdit = item.item_code;
      button.dataset.collectionVersion = item.item_version;
      button.setAttribute("aria-label", "编辑 " + (detail?.display_name || item.item_code));
      button.setAttribute("aria-pressed", String(active));
      button.addEventListener("click", () => {
        selectedItem = itemKey(item); render(getDefinition()); editor.querySelector("input")?.focus();
      });
      actions.append(button); row.append(label, mode, period, scope, state, actions); body.append(row);
    }
    return table;
  }

  function audit(plan) {
    const matched = selectedSignature === collectionSignature(plan);
    const issues = matched ? unresolved : [];
    const saved = plan.collection_plan;
    const stale = matched && !issues.length && Boolean(saved) && (saved.length !== resolvedItems.length || saved.some((item) => !resolvedItems.some((entry) => itemKey(entry) === itemKey(item))));
    return { matched, issues, stale };
  }

  function updateControls(plan, state = audit(plan)) {
    for (const button of editor.querySelectorAll("[data-split-work]")) button.disabled = pending || dirty || windowsDirty || alignmentDirty;
    prepare.disabled = pending || !plan.crop_code || dirty;
    if (regroup) {
      const legacyManual = resolvedItems.some((item) => !item.is_automatic && (!item.archive || item.current_for_new_plan === false));
      regroup.hidden = !plan.collection_plan || !legacyManual && !state.issues.length && !state.stale;
      regroup.textContent = legacyManual ? "按作业重新分组" : "按当前指标更新采集项";
      regroup.disabled = pending || dirty || windowsDirty || alignmentDirty;
    }
    const missingFrequency = state.matched && (plan.collection_plan || []).some((item) => {
      const detail = resolvedItems.find((row) => itemKey(row) === itemKey(item));
      return detail && !detail.is_automatic && (!item.interval_days || ["event", "inherit"].includes(item.frequency_mode));
    });
    const overlappingWindow = state.matched && (plan.collection_plan || []).some((item) => {
      const detail = resolvedItems.find((row) => itemKey(row) === itemKey(item));
      return detail && !detail.is_automatic && item.interval_days && item.completion_window?.duration_days > item.interval_days;
    });
    const missingCollector = state.matched && (plan.collection_plan || []).some((item) => {
      const detail = resolvedItems.find((row) => itemKey(row) === itemKey(item));
      return isEnabled(item) && detail && !detail.is_automatic && !item.collector_ref?.trim();
    });
    advance.disabled = windowsDirty || alignmentDirty || missingFrequency || overlappingWindow || missingCollector || Boolean(plan.crop_code && !plan.observation_windows) || Boolean(plan.pending_input_bindings?.length) || (plan.crop_code
      ? pending || dirty || !plan.collection_plan || Boolean(error || state.stale || state.issues.length) : requiresCrop(plan));
    const policy = cropPolicy();
    if (policy && !policy.crops.some((item) => item.crop_code === plan.crop_code)) advance.disabled = true;
    advance.textContent = missingCollector ? "请先指定采集人员" : missingFrequency ? "请先填写采样间隔" : overlappingWindow ? "请先修正采集持续天数" : "确认计划并检查 →";
    for (const button of itemsHost.querySelectorAll("[data-collection-edit]")) button.disabled = pending || dirty;
  }

  function renderCrop(plan) {
    const policy = cropPolicy(), options = policy?.crops || knownCrops;
    const chosen = knownCrops.find((item) => item.crop_code === plan.crop_code) || options.find((item) => item.crop_code === plan.crop_code);
    const outsideScope = plan.crop_code && !options.some((item) => item.crop_code === plan.crop_code);
    const initial = policy ? "请选择模板适用作物" : "请选择作物";
    const key = JSON.stringify([options, initial, outsideScope ? plan.crop_code : null, chosen?.name]);
    if (key !== cropOptionsKey) {
      cropOptionsKey = key;
      crop.replaceChildren(new Option(initial, ""), ...options.map((item) => new Option(item.name, item.crop_code)));
      if (outsideScope) {
        const previous = new Option((chosen?.name || plan.crop_code) + (policy ? "（超出模板范围）" : "（原方案）"), plan.crop_code);
        previous.disabled = true; crop.add(previous);
      }
    }
    crop.value = plan.crop_code || "";
    crop.disabled = Boolean(policy?.locked);
    const restore = byId("wizard-restore-template-crop");
    restore.hidden = !policy?.locked || policy.default_crop_code === plan.crop_code;
    if (policy?.locked) restore.textContent = "恢复模板作物 · " + policy.default_crop_name;
    byId("wizard-context-crop").textContent = chosen?.name || plan.crop_code || "待选择";
    return Boolean(policy && outsideScope);
  }

  function showIssues(issues) {
    const key = JSON.stringify(issues);
    if (key === issuesKey) return;
    issuesKey = key;
    issueHost.hidden = !issues.length;
    issueHost.replaceChildren();
    if (!issues.length) return;
    issueHost.append(element("strong", "", `${issues.length} 项指标待处理`));
    const list = element("ul");
    for (const issue of issues) list.append(element("li", "", `${issue.name} · ${issueText[issue.reason] || "请核对指标与数据来源"}`));
    const actions = element("div", "research-actions");
    for (const [section, label] of [["basic", "检查作物与主要输出"], ["inputs", "检查指标与来源"]]) {
      const button = element("button", "text-button", label); button.type = "button";
      button.addEventListener("click", () => onIssue?.(section)); actions.append(button);
    }
    issueHost.append(list, actions);
  }

  function render(plan) {
    if (!plan) return;
    windows.render(plan);
    alignment.render(plan);
    const outsideScope = renderCrop(plan);
    if (loadedCrop !== plan.crop_code) {
      loadedCrop = plan.crop_code;
      stageRequest++; stages = null;
      onCropChange?.(plan.crop_code);
      error = "";
    }
    const outputs = byId("wizard-primary-outputs"); outputs.replaceChildren();
    const pendingInputs = new Set(plan.pending_input_bindings || []);
    const targetCodes = new Set([...plan.evaluation.target_codes, ...plan.variables.filter((item) => item.role === "target" && pendingInputs.has(item.code)).map((item) => item.code)]);
    for (const code of targetCodes) {
      const variable = plan.variables.find((item) => item.code === code);
      const label = inputName(plan, code, getInputCatalog?.());
      const row = element("div", "collection-output", variable ? `${label}（${variable.unit}）` : label);
      if (variable?.description) {
        const detail = element("details");
        detail.append(element("summary", "text-button", "指标定义"), element("p", "", variable.description));
        row.append(detail);
      }
      if (pendingInputs.has(code)) row.append(element("small", "usage-chip", "待绑定计算用途"));
      const button = element("button", "text-button", "移除"); button.type = "button";
      button.setAttribute("aria-label", `移除主要输出 ${label}`);
      button.addEventListener("click", () => removeTarget?.(code)); row.append(button); outputs.append(row);
    }
    const summaries = new Set((plan.report?.summaries || []).map((item) => item.variable_code));
    const eligible = plan.variables.filter((variable) => !targetCodes.has(variable.code) && !pendingInputs.has(variable.code) &&
      !summaries.has(variable.code) && (variable.role === "covariate" || variable.role === "validation") &&
      plan.collection_requirements.some((item) => item.variable_code === variable.code &&
        (!item.catalog_binding || item.catalog_binding.value_nature === "observed")));
    if (eligible.length && plan.purpose === "train") {
      const choices = [["", "选择现有实测指标"], ...eligible.map((item) => [item.code, inputName(plan, item.code, getInputCatalog?.())])];
      outputs.append(selectField("将已有指标设为主要输出", choices, "", (value) => { if (value) promoteTarget?.(value); }));
    }
    const report = byId("wizard-report-summaries"); report.replaceChildren();
    for (const item of plan.report?.summaries || []) {
      const row = element("div", "wizard-fields");
      const update = (key, value) => edit((draft) => { draft.report.summaries.find((entry) => entry.variable_code === item.variable_code)[key] = value; });
      row.append(selectField(`${inputName(plan, item.variable_code, getInputCatalog?.())} · 报告汇总`, reportAggregations, item.operation, (value) => update("operation", value)),
        selectField("汇总周期", [["day", "按日"], ["week", "按周"]], item.period, (value) => update("period", value)));
      report.append(row);
    }
    const state = audit(plan), { matched, issues, stale } = state;
    showFrequency(plan, matched && !issues.length && !stale);
    const partial = Boolean(issues.length);
    const items = partial ? activeRules(plan) : plan.collection_plan || [];
    if (!items.some((item) => itemKey(item) === selectedItem)) { selectedItem = items[0] && itemKey(items[0]); dirty = false; }
    status.dataset.state = error || stale ? "error" : "";
    status.textContent = error || (pending ? "正在按已选指标归组…" : !plan.crop_code ? "请先为研究方案选择作物，再生成采集项。" : stale ? "采集项版本已变化，请重新核对指标。" : items.length ? `共 ${items.length} 个采集项，${items.filter(isEnabled).length} 个启用` : matched && !partial ? "已选指标无需生成独立采集项。" : "根据已选指标生成采集项。");
    showIssues(issues);
    const pickCrop = byId("wizard-select-crop");
    pickCrop.hidden = Boolean(plan.crop_code) && !outsideScope;
    pickCrop.textContent = cropPolicy()?.locked ? "前往研究目标恢复模板作物" : "前往研究目标选择作物";
    const nextTable = JSON.stringify([items, matched ? resolvedItems : null, selectedItem, partial, stages, plan.collection_timing]);
    if (nextTable !== tableKey) {
      tableKey = nextTable;
      itemsHost.replaceChildren(...(items.length ? [collectionTable(items, matched)] : []));
    }
    const item = items.find((rule) => itemKey(rule) === selectedItem);
    const detail = item && matched ? resolvedItems.find((entry) => itemKey(entry) === itemKey(item)) : undefined;
    const nextEditor = JSON.stringify([item, detail, partial, Boolean(plan.crop_code), pending, stages, plan.observation_windows, plan.collection_timing]);
    if (!dirty && nextEditor !== editorKey) {
      editorKey = nextEditor;
      editor.replaceChildren(...(item ? [ruleEditor(item, detail, partial)] : [element("h3", "", "采样规则"), element("p", "field-note", plan.crop_code ? "采集项归组后，可在这里设置频率、持续天数和负责人。" : "选择作物后显示可填写的采样规则。") ]));
    }
    updateControls(plan, state);
  }

  prepare.addEventListener("click", () => {
    const plan = getDefinition();
    if (plan?.crop_code) loadStages(plan.crop_code, true);
    resolve(plan, true);
  });
  regroup?.addEventListener("click", () => {
    generation++;
    regroupSession = null;
    resolve(getDefinition(), true, true);
  });
  loadCrops();
  return {
    render,
    blocked: () => advance.disabled,
    reset() {
      regroupSession = null; conflictHost.hidden = true;
      windows.reset();
      alignment.reset();
      frequencyGeneration++; frequencyKey = null; frequencyHost.replaceChildren();
      generation++; stageRequest++; stages = null;
      pendingRules.clear(); pending = false; dirty = false; selectedItem = null; selectedSignature = null; unresolved = []; resolvedItems = []; error = ""; editorKey = "";
    },
    open(plan) {
      if (!plan?.crop_code) return;
      loadStages(plan.crop_code);
      if (!plan.collection_plan || selectedSignature !== collectionSignature(plan)) resolve(plan, !plan.collection_plan);
    },
  };
}
