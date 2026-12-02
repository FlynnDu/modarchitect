# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 12:15
# @Author  : Codex
# @File    : build_collection_archives.py
"""从公开科学基线与逐指标审查清单生成采集作业合同、盘点和字段字典。"""

import argparse
from collections import Counter, defaultdict
import csv
from io import StringIO
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modarchitect.collection_forms import freeze_form  # noqa: E402
from modarchitect.contracts.identifiers import identity_sha256  # noqa: E402
from modarchitect.persistence.qualify_collection import LIFECYCLE, qualification_manifest  # noqa: E402


VERSION = "2026-12-02.1"
INPUT = ROOT / "coding/collection-activity-classification-20261202.json"
MANIFEST = ROOT / "modarchitect/contracts/collection-activity-archives-v1.json"
IDENTITY = ("item_code", "item_version", "catalog_key", "field_code", "unit_kind")
MAPPING_FIELDS = ("catalog_key", "field_code", "unit_kind", "source_kind", "source_code",
                  "source_version", "source_sha256", "mapping_kind")
SOURCES = {
    "S1": ("FAO 2008，植物营养分析实验室指南", "https://www.fao.org/4/i0131e/i0131e.pdf"),
    "S2": ("FAO 56，第8章土壤水量平衡", "https://www.fao.org/4/X0490E/x0490e0e.htm"),
    "S3": ("CIMMYT 2012，小麦表型田间指南", "https://knowledgecenter.cimmyt.org/cgi-bin/koha/opac-MARCdetail.pl?biblionumber=48698"),
    "S4": ("LI-COR，LAI-2200C测量理论", "https://www.licor.com/support/LAI-2200C/topics/theory.html"),
    "S5": ("LI-COR，瞬时PPFD记录与DLI", "https://www.licor.com/support/LI-180/topics/automated-logging.html"),
}
SCENARIOS = {
    "field_observation": "现场观测，按准确规程使用测尺、图像或现场观测工具",
    "in_situ_instrument": "现场仪器测定，核对探头、布设和真实测量条件",
    "instrument_or_direct_measurement": "按实际采用的仪器或直接测量技术；不固定型号",
    "daily_operation_record": "完整业务日作业计量及实际面积换算，不能向各点复制",
    "soil_sampling_and_lab": "按固定土层取土、样本标识和准确浸提检测规程",
    "destructive_sample_and_drying": "独立样方破坏性取样、干燥称量与面积口径",
    "plant_observation": "指定样株及部位的形态观测，量具和计数判据按方法",
    "selected_organ_measurement": "指定样株的准确穗、荚或果实，不能以同位置推定同器官",
    "direct_leaf_area_measurement": "直接叶面积测定，保持样株与叶片范围，破坏性依方法",
    "destructive_fresh_weighing": "独立样株器官分离称鲜，按原规程区分茎、叶、总鲜重",
    "harvest_and_fresh_weighing": "按准确器官和清选标准采收称鲜，保留实际样方和批次",
    "whole_harvest_drying": "全样干燥称重，不得以代表样干重替代",
    "harvest_drying": "准确采收批次干燥称重，规程与原样本关系保持",
    "juice_refractometry": "准确根汁样本与校准折光测量；°Bx不等同蔗糖纯度",
    "harvest_counting": "按准确成熟和取舍判据采收计数",
    "quadrat_counting": "在实际样方按准确器官、生育阶段和有效面积计数",
    "postharvest_processing_and_weighing": "准确批次脱粒/脱壳/干燥后的称量，保留实际状态",
    "grain_moisture_analysis": "按同一水分口径与检定规程测定粒样水分",
    "counted_grain_weighing": "代表粒样计数称量，保持粒数与水分口径",
    "sample_grain_classification": "同一粒样的充实判据与分母范围",
    "marketable_pod_harvest": "明示商品标准下的完整鲜荚采收与称量",
    "fresh_seed_harvest_processing": "鲜籽粒剥荚称量，不能作为完整鲜荚重",
    "seed_cotton_harvest": "本批未轧花籽棉采收称量",
    "ginning": "与原籽棉准确批次关联的轧花后称量",
    "fruit_harvest": "同一成熟/商品判据的本次果实采收称量",
    "period_yield_result": "按准确统计期和面积记录产量；批次量、累计量不混用",
    "marketable_organ_harvest": "先确认实际物种和商品器官，再按实际样方采收称鲜",
    "curing": "原叶片与烤调批次关联后称量，不把处理日当采样日",
    "identified_medicinal_organ_harvest": "确认物种、药用器官和规程后的采收称鲜",
    "identified_medicinal_organ_drying": "准确药用器官及批次按登记规程干燥称重",
    "same_sample_final_result_chain": "同一样本链的最终结果归档，保留鲜干重/分母/面积闭包；不表示平台LIMS",
}


def read_json(path: Path) -> dict:
    """只读明确公开文件，不访问网络、环境凭据或生产数据库。"""
    return json.loads(path.read_text(encoding="utf-8"))


def qualified_rows(baseline: dict) -> list[tuple[dict, str]]:
    """逐行复核已封存父合同及人工原始表单摘要，不复制批准状态作为新资格。"""
    expected = {tuple(row[key] for key in IDENTITY): row for row in qualification_manifest()["mappings"]}
    if len(expected) != 379:
        raise ValueError("Unexpected qualification baseline member count")
    found = set()
    approved = []
    for row in baseline["rows"]:
        identity = tuple(row[key] for key in IDENTITY)
        if identity not in expected:
            if row["eligible_for_new_plan"]:
                raise ValueError("Approved catalog row has no exact qualification")
            continue
        if identity in found or not row["eligible_for_new_plan"]:
            raise ValueError("Qualified catalog row is duplicate or unavailable")
        digest = identity_sha256({key: value for key, value in row.items() if key not in LIFECYCLE})
        proof = expected[identity]
        if digest != proof["contract_sha256"]:
            raise ValueError("Qualified parent collection contract has changed")
        if proof["form_sha256"] is not None:
            form = freeze_form(row["form_code"], row["form_version"], row["unit_kind"], [row], row["validation_rules"])
            if form["sha256"] != proof["form_sha256"]:
                raise ValueError("Qualified parent executable form has changed")
        found.add(identity)
        approved.append((row, digest))
    if found != expected.keys():
        raise ValueError("Qualified collection catalog baseline is incomplete")
    return approved


def union_columns(rows: list[dict]) -> list[dict]:
    """共表数值列采用各精确合同的宽松并集，任务仍按自己的原合同检查。"""
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["field_code"]].append(row)
    columns = []
    for code, variants in sorted(grouped.items()):
        units = {row["unit_code"] for row in variants}
        types = {row["validation_schema"]["type"] for row in variants}
        if len(units) != 1 or not types <= {"integer", "number"}:
            raise ValueError("Shared archive field has incompatible units or types")
        schema = {"type": "number" if "number" in types else "integer"}
        for key in ("minimum", "exclusiveMinimum", "maximum", "exclusiveMaximum"):
            if all(key in row["validation_schema"] for row in variants):
                values = [row["validation_schema"][key] for row in variants]
                schema[key] = min(values) if key in {"minimum", "exclusiveMinimum"} else max(values)
        columns.append({"code": code, "name": variants[0]["field_label"], "unit": next(iter(units)), "schema": schema})
    return columns


def build_manifest(classification: dict) -> dict:
    """由已审逐键分类形成唯一作物/活动项，自动来源保留原准确身份。"""
    baseline = classification["baseline_catalog"]
    indicators = {row["key"]: row for row in classification["indicators"]}
    if len(indicators) != 111 or sum(not row["legacy_only"] for row in indicators.values()) != 107:
        raise ValueError("Manual classification coverage has changed")
    if len(classification["profiles"]) != 53:
        raise ValueError("Activity profile dependency review is incomplete")
    profile_index = {row["activity_code"]: row for row in classification["profiles"]}
    if len(profile_index) != 53:
        raise ValueError("Activity profile codes are not unique")
    member_owner = {}
    for code, profile in profile_index.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*", code) or len("research_obs_" + code) > 63:
            raise ValueError("Activity storage table identifier is invalid")
        for member in profile["member_codes"]:
            if member in member_owner:
                raise ValueError("Manual variable belongs to repeated activity profiles")
            member_owner[member] = code
    current = [row for row in indicators.values() if not row["legacy_only"]]
    if len(member_owner) != 107 or set(member_owner) != {row["variable_code"] for row in current}:
        raise ValueError("Activity profile members differ from current exact manual inputs")
    if any(member_owner[row["variable_code"]] != row["activity_code"] for row in current):
        raise ValueError("Manual classification differs from reviewed profile members")
    forms = read_json(ROOT / "docs/collection-integration/forms.json")["forms"]
    crop_names = {row["crop_code"]: row.get("crop_name", row["crop_code"]) for row in forms.values() if row.get("crop_code")}
    profile_rows = defaultdict(list)
    items = {}
    approved = qualified_rows(baseline)
    check_dependency_closure(approved, indicators)
    for row, digest in approved:
        manual = row["collection_kind"] == "manual"
        assigned = indicators[row["catalog_key"]] if manual else None
        if assigned and assigned["legacy_only"]:
            raise ValueError("Historical manual scale cannot enter new archives")
        code = assigned["activity_code"] if manual else row["collection_kind"]
        key = (row["crop_code"], code)
        if key not in items:
            items[key] = {
                "item_code": "manual_" + row["crop_code"] + "_" + code if manual else row["item_code"],
                "item_version": VERSION if manual else row["item_version"],
                "display_name": crop_names[row["crop_code"]] + " · " + assigned["activity_name"] if manual else row["display_name"],
                "crop_code": row["crop_code"], "profile_code": code,
                "parent_item_code": row["item_code"], "parent_item_version": row["item_version"],
                "form_code": row["form_code"], "form_version": row["form_version"], "mappings": [],
            }
        item = items[key]
        if (item["parent_item_code"], item["parent_item_version"], item["form_code"], item["form_version"]) != (
                row["item_code"], row["item_version"], row["form_code"], row["form_version"]):
            raise ValueError("An activity item spans incompatible exact parent forms")
        item["mappings"].append({**{field: row[field] for field in MAPPING_FIELDS}, "parent_contract_sha256": digest})
        profile_rows[code].append(row)
    profiles = []
    for profile in classification["profiles"]:
        code = profile["activity_code"]
        if not profile_rows[code]:
            raise ValueError("Activity profile has no qualified exact mapping")
        profiles.append({"code": code, "name": profile["activity_name"], "process": profile["process"],
                         "sampling_impact": profile["sampling_impact"], "storage_table": "research_obs_" + code,
                         "columns": union_columns(profile_rows[code])})
    automatic_profiles = [
        {"code": code, "name": {"weather": "气象自动资料", "soil": "土壤自动资料", "satellite": "卫星自动资料"}[code],
         "process": "exact_automatic_source_snapshot", "sampling_impact": "no_manual_sampling",
         "storage_table": "research_obs_" + code, "columns": union_columns(profile_rows[code])}
        for code in ("weather", "soil", "satellite")
    ]
    for item in items.values():
        item["mappings"].sort(key=lambda row: (row["catalog_key"], row["field_code"], row["unit_kind"]))
    manual_items = sorted((row for row in items.values() if row["crop_code"] is not None), key=lambda row: row["item_code"])
    automatic_items = sorted((row for row in items.values() if row["crop_code"] is None), key=lambda row: row["item_code"])
    if sum(len(row["mappings"]) for row in manual_items) != 349 or sum(len(row["mappings"]) for row in automatic_items) != 30:
        raise ValueError("Archive mapping coverage has changed")
    return {"version": VERSION, "profiles": sorted(profiles, key=lambda row: row["code"]), "items": manual_items,
            "automatic_items": automatic_items, "automatic_profiles": automatic_profiles}


def check_dependency_closure(approved: list[tuple[dict, str]], indicators: dict) -> None:
    """实际展开当前精确表单闭包，防止分类变动再次割断成对质量和派生分母。"""
    manual = [row for row, _ in approved if row["collection_kind"] == "manual"]
    owners = defaultdict(set)
    for row in manual:
        owners[row["form_code"], row["form_version"], row["unit_kind"], row["field_code"]].add(
            indicators[row["catalog_key"]]["activity_code"])
    for row in manual:
        profile = indicators[row["catalog_key"]]["activity_code"]
        form = freeze_form(row["form_code"], row["form_version"], row["unit_kind"], [row], row["validation_rules"])
        for field in form["fields"]:
            related = owners.get((row["form_code"], row["form_version"], row["unit_kind"], field), set())
            if related - {profile}:
                raise ValueError("Activity classification splits an exact executable form dependency")


def cell(value) -> str:
    """转义Markdown单元格，准确科学文本不作为表格结构。"""
    if value is None:
        return "—"
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value).replace("|", "\\|").replace("\n", " ")


def table(headers: tuple[str, ...], rows) -> str:
    """以同一转义方法渲染确定顺序的表格。"""
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines) + "\n"


def activity_reason(indicator: dict) -> str:
    """优先采用逐项复审理由，缺省说明仍要求真实方法与样本一致。"""
    return indicator.get("grouping_review") or (
        "按准确方法归入" + indicator["activity_name"] + "；同类仅在样本、方法、人员和日程相容时共作业，不以同位置代替同样本。")


def temporal_guidance(indicator: dict) -> str:
    """仅解释已声明方法的时间含义，不给目录新增时刻或固定采样频率。"""
    if indicator["legacy_only"]:
        return "保留准确历史版本的时间与尺度，不重新解释"
    if indicator["variable_code"] == "irrigation_depth_daily":
        return "完整业务日总值；间隔不能改变每值代表的一日"
    if indicator["variable_code"] in {"root_zone_temperature_10cm", "canopy_ppfd_observed", "canopy_air_co2_ppm", "substrate_water_content_observed"}:
        return "仪器实测条件与时刻按方法；全天窗口不代表日内等价，日期协议不核验时刻"
    if indicator["process"] == "same_sample_final_result_chain":
        return "保留真实采样日及同一样本链；处理/结果取得/录入日不替代采样日"
    return "真实采样日期及准确阶段/批次按方法；不推断固定农艺间隔"


def field_disposition(field: dict, mappings: list[dict], assigned: dict) -> str:
    """解释所有既有字段的采用、历史或原始闭包去向，不将上下文伪装成指标。"""
    current = [row for row in mappings if row["eligible_for_new_plan"]]
    if current:
        activities = sorted({assigned[row["catalog_key"]]["activity_code"] if row["collection_kind"] == "manual" else row["collection_kind"] for row in current})
        return "当前准确映射 → " + ", ".join(activities)
    if mappings:
        return "历史或未批准准确映射，保留原字段/版本，不开放新执行"
    if field["field_role"] in {"configuration", "evidence"}:
        return "原表单配置/证据字段；原始协议闭包按需保留，不强加最终值录入"
    return "无当前准确指标绑定的既有字段，保留目录记录，不擅自补采用资格"


def render_inventory(classification: dict, manifest: dict) -> str:
    """逐键、逐作物、逐关系及逐字段生成完整盘点和科学边界。"""
    baseline = classification["baseline_catalog"]
    assigned = {row["key"]: row for row in classification["indicators"]}
    inputs = {row["key"]: row for row in baseline["inputs"]}
    profiles = {row["activity_code"]: row for row in classification["profiles"]}
    parts = ["# 采集作业归档逐项盘点\n", "合同版本：`%s`。由公开分类输入和随包准确科学合同生成；不是生产准入批准或田间效果结论。\n" % VERSION,
             "入口为 `scripts/build_collection_archives.py`，`--check` 可离线复核输出；公共构建不读取私有部署目录、数据库、账号或凭据。\n",
             "## 总量与口径\n",
             "111个人工准确键（107当前、4历史）；381条人工映射（349批准、32历史/未批准）；29作物；463既有字段（401观测、12派生、25证据、25配置）。53人工活动产生318个实际作物/活动项，另有3自动项和30批准字段；不生成53×29个空项。\n",
             "## 科学依据与共同判据\n",
             "作物限制指标和器官适用；表单描述准确字段/校验，采集项描述可独立安排的工作。工具、人员、日程或过程不同是拆分候选，准确样本、公式和质量闭包是不可割断的关系。\n"]
    for code, (name, url) in SOURCES.items():
        parts.append("- %s：[ %s ](%s)。\n" % (code, name, url))
    parts.extend(["\n证据支持方法分类，不赋予固定人员、统一采样天数或跨作物资格。瞬时PPFD/CO₂/温度/基质水分不因全天可录入而任意时刻等价；日灌溉每值仍代表完整业务日。原始测定由准确规程负责，最终值协议不收集未选原始依赖。\n",
                  "## 53个活动的分合评价\n"])
    parts.append(table(("活动", "工作与工具场景", "取样影响", "成员code", "归档理由/闭包", "依据"), (
        (row["activity_code"] + " · " + row["activity_name"], SCENARIOS.get(row["process"], "按逐指标准确规程"),
         row["sampling_impact"], row["member_codes"], row.get("quality_dependency_reason") or row.get("grouping_review") or "保留准确作物、样本、方法；不默认固定人员与频率", row["evidence"])
        for row in sorted(profiles.values(), key=lambda value: value["activity_code"]))))
    parts.append("\n## 111个人工准确指标逐项\n")
    parts.append(table(("准确键", "名称/单位", "尺度", "适用作物", "活动/历史", "时间支持与过程", "准确方法与分合评价", "依据"), (
        (row["key"], row["name"] + " / " + row["unit"], row["unit_kind"], row["mapped_crops"], row["activity_code"],
         temporal_guidance(row), row["method"]["instructions"] + " " + activity_reason(row), row["evidence"])
        for row in sorted(assigned.values(), key=lambda value: value["key"]))))
    parts.append("\n每项实际人员由企业授权和工作组织确定；本项采集人是最终提交负责人，不表示平台已实现取样/送检/检测交接。频率、窗口和阶段独立配置，持续天数不大于间隔；类别不内置固定农艺频率。\n")
    parts.append("\n## 29作物的实际归档\n")
    by_crop = defaultdict(list)
    for item in manifest["items"]:
        by_crop[item["crop_code"]].append(item)
    for crop, items in sorted(by_crop.items()):
        parts.append("\n### %s（%s个实际活动）\n" % (crop, len(items)))
        parts.append(table(("采集项", "准确字段/尺度", "过程与不应合并的条件"), (
            (item["display_name"] + " / " + item["item_code"],
             [mapping["field_code"] + ":" + mapping["unit_kind"] for mapping in item["mappings"]],
             SCENARIOS.get(profiles[item["profile_code"]]["process"], "按准确方法") + "；样本/日期/人员不同不合次，准确依赖闭包不拆断")
            for item in items)))
    manual = [row for row in baseline["rows"] if row["collection_kind"] == "manual"]
    automatic = [row for row in baseline["rows"] if row["collection_kind"] != "manual"]
    parts.append("\n## 381条人工准确关系（含32条历史/未批准）\n")
    parts.append(table(("作物", "准确键", "旧项/表单", "字段/尺度", "状态", "新归档或保留理由"), (
        (row["crop_code"], row["catalog_key"], row["item_code"] + "@" + row["item_version"] + " / " + row["form_code"] + "@" + row["form_version"],
         row["field_code"] + ":" + row["unit_kind"], row["binding_state"],
         assigned[row["catalog_key"]]["activity_code"] if row["eligible_for_new_plan"] else "历史准确身份继续保留，不新执行")
        for row in manual)))
    parts.append("\n## 32条自动准确关系（30批准，2内部/未采用）\n")
    parts.append(table(("原采集项", "准确指标", "来源/字段", "尺度", "时间支持", "当前采用", "边界"), (
        (row["item_code"] + "@" + row["item_version"], row["catalog_key"], row["source_code"] + " / " + row["field_code"],
         row["unit_kind"], inputs[row["catalog_key"]]["source"].get("support", {}).get("temporal_support"),
         "批准" if row["eligible_for_new_plan"] else "不开放", "沿原来源合同与静态/日值语义，不以人工上传替代")
        for row in automatic)))
    parts.append("\n## 463个既有字段逐一解释\n")
    field_mappings = defaultdict(list)
    for row in baseline["rows"]:
        field_mappings[row["item_code"], row["item_version"], row["field_code"]].append(row)
    parts.append(table(("原项", "字段", "名称/角色", "单位/尺度", "精确校验", "归档/保留去向"), (
        (field["item_code"] + "@" + field["item_version"], field["field_code"], field["field_label"] + " / " + field["field_role"],
         str(field["unit_code"]) + " / " + ",".join(field["observation_scales"]), field["validation_schema"],
         field_disposition(field, field_mappings[field["item_code"], field["item_version"], field["field_code"]], assigned))
        for field in baseline["fields"])))
    parts.append("\n## 第三轮质量闭包复审：59 → 53\n")
    audit = classification["dependency_audit"]
    parts.append("对349个当前人工准确映射调用真实freeze_form，原59分类有8条跨类依赖。5组合并共减少6个活动后跨类依赖为0；没有靠同位置/同日查找另一条记录补数。\n")
    parts.append(table(("作物", "依赖结果", "原活动", "被依赖指标", "原被依赖活动"), (
        (row["crop_code"], row["dependent_key"], row["dependent_profile"], row["required_key"], row["required_profile"])
        for row in audit["cross_profile_edges_before"])))
    parts.append(table(("归并后活动", "来源活动", "为什么必须保留闭包"), (
        (row["activity_code"], row["merged_from"], row["quality_dependency_reason"]) for row in audit["merges"])))
    parts.append("\n原始协议仍展开代表样、面积及配对字段；最终值协议只要求所选指标，当鲜/干双方被选时保留原lte。3个直接反例（马铃薯代表样、甜菜代表样、甜菜全样）均拒绝干重2大于鲜重1。粒样检查没有发现现有跨当前指标公式，不据此发明隐式同粒样匹配。\n")
    parts.append("\n## 数据安全与验收边界\n\n五业务列保留原始company/entity/entity_info/site/品种身份，site_id不等于point_ref；整地块point_ref为空。每值仍追溯准确任务、表单、记录和实际日期。typed列与回执须同事务，不能以本清单生成成功代替实际建表/写入/RLS/幂等/构表验收。历史方案、回执和数据集不改写；该清单不证明农业效果或供应商实时可用性。\n")
    if len(manual) != 381 or len(automatic) != 32 or len(baseline["fields"]) != 463 or len(by_crop) != 29 or len(inputs) != 173:
        raise ValueError("Inventory coverage has changed")
    return "\n".join(parts)


def render_csv(classification: dict) -> str:
    """单个可筛选CSV覆盖所有指标、映射和字段，记录种类明确不混计。"""
    output = StringIO(newline="")
    headers = ["record_kind", "crop_code", "catalog_key", "item_code", "item_version", "field_code", "name", "unit", "unit_kind",
               "field_role", "activity_code", "eligible_for_new_plan", "schema", "reason"]
    writer = csv.DictWriter(output, fieldnames=headers, lineterminator="\n")
    writer.writeheader()
    assigned = {row["key"]: row for row in classification["indicators"]}
    for row in sorted(assigned.values(), key=lambda value: value["key"]):
        writer.writerow({"record_kind": "manual_indicator", "catalog_key": row["key"], "name": row["name"], "unit": row["unit"],
                         "unit_kind": row["unit_kind"], "activity_code": row["activity_code"], "reason": activity_reason(row)})
    for row in classification["baseline_catalog"]["rows"]:
        manual = row["collection_kind"] == "manual"
        writer.writerow({"record_kind": "manual_mapping" if manual else "automatic_mapping",
                         **{key: row[key] for key in ["crop_code", "catalog_key", "item_code", "item_version", "field_code", "unit_kind", "eligible_for_new_plan"]},
                         "name": row["field_label"], "unit": row["unit_code"], "schema": json.dumps(row["validation_schema"], ensure_ascii=False),
                         "activity_code": assigned[row["catalog_key"]]["activity_code"] if manual else row["collection_kind"],
                         "reason": "批准映射仍须新归档行为验收" if row["eligible_for_new_plan"] else "历史或未批准映射保留，不新执行"})
    for row in classification["baseline_catalog"]["fields"]:
        writer.writerow({"record_kind": "catalog_field", **{key: row[key] for key in ["item_code", "item_version", "field_code", "field_role"]},
                         "name": row["field_label"], "unit": row["unit_code"], "unit_kind": ",".join(row["observation_scales"]),
                         "schema": json.dumps(row["validation_schema"], ensure_ascii=False), "reason": "完整字段基线；具体当前/历史/闭包去向见Markdown盘点"})
    return output.getvalue()


def archive_column_descriptions() -> dict[str, str]:
    """词典与结构快照共用身份列说明，不重复维护一套DDL或业务约束。"""
    return {
        "archive_id": "不可变结构化归档身份", "study_id": "准确研究实例",
        "provider_name": "企业来源，不能省略后仅按company_id配对", "company_id": "原始企业编号",
        "entity_id": "原始业务entity编号，不推测主档语义", "entity_info_id": "原始业务entity_info编号",
        "site_id": "原始业务site编号，不等同point_ref", "crop_variety_no": "准确MLGrowth品种编号",
        "evidence_kind": "真实或工程模拟等来源性质，保留原标签", "source_kind": "人工或第三方准确来源类别",
        "profile_code": "已登记活动身份", "archive_contract_sha256": "准确版本归档合同摘要，防止同名活动重新解释已存值",
        "item_code": "准确采集项目录代码", "item_version": "准确采集项版本",
        "form_code": "原科学表单代码", "form_version": "准确科学表单版本", "task_id": "人工冻结任务",
        "submission_id": "原人工成功回执", "acquisition_id": "第三方准确取数身份", "snapshot_id": "第三方不可变来源快照",
        "record_index": "原回执或快照内准确行序号", "record_ref": "原记录引用，不能用来替代业务五列",
        "field_ref": "准确地块引用", "season_ref": "准确种植季引用", "crop_code": "实际作物代码",
        "point_ref": "授权采样单元引用，整地块为NULL", "sample_ref": "真实独立样株或样方引用",
        "unit_kind": "准确科学尺度", "collector_ref": "最终提交责任人，自动来源不伪造人员",
        "planned_date": "人工任务计划日期", "observed_on": "真实采样日期，不等同结果录入日期",
        "recorded_at": "平台记录接收时间", "record_context": "原记录上下文，用于回读一致性而非唯一数值存储",
        "reference_windows": "第三方资料准确有效时间窗；静态资料不伪造每日独立观测",
    }


def render_dictionary(manifest: dict) -> str:
    """从唯一归档合同生成活动数值列词典，不复制运行时数据库建表规则。"""
    from sqlalchemy.dialects import postgresql

    from modarchitect.persistence.collection_archive_store import archive_tables
    from modarchitect.persistence.source_store import snapshots

    tables = archive_tables(manifest["version"])
    common_help = archive_column_descriptions()
    parts = ["# 采集作业归档字段词典\n", "版本：`%s`。本词典从同一版本化归档合同生成，%s人工活动表与3自动来源表；实际DDL以项目Alembic元数据为准，不另维护一套可漂移的建表实现。\n" % (manifest["version"], len(manifest["profiles"])),
             "具体表结构见[结构审阅SQL快照](collection-activity-schema.sql)。该文件由同一archive_tables()元数据生成，不能代替正式Alembic 0033的RLS、原始证据核验触发器、不可变保护和最小授权。\n",
             "每个表须保存 company_id、entity_id、entity_info_id、site_id、crop_variety_no 原始业务来源，并保留企业范围、准确任务/回执/表单/来源及实际日期。site_id是完整业务关联ID，不是point_ref；整地块不伪造采样点。五列非空不能代替授权核验。\n",
             "数值列可空，因任务只采选定子集；必填、精确范围、样本配对及跨字段校验由冻结任务的原合同负责。共表列schema是精确合同的宽松并集，不能把某作物的上限强加给另一作物；未定义上限不补一个通用上限。\n",
             "## 公共身份列（从实际SQLAlchemy元数据导出）\n"]
    first_profile = manifest["profiles"][0]
    first_table = tables[first_profile["code"]]
    result_codes = {column["code"] for column in first_profile["columns"]}
    common = [column for column in first_table.c if column.name not in result_codes]
    parts.append(table(("列名", "PostgreSQL类型", "允许NULL", "外键", "含义"), (
        (column.name, str(column.type.compile(dialect=postgresql.dialect())), "是" if column.nullable else "否",
         sorted(foreign.target_fullname for foreign in column.foreign_keys), common_help.get(column.name, "按当前元数据定义"))
        for column in common)))
    marker = snapshots.c.archive_contract_sha256
    parts.append("\n## 来源快照归档标记（原表的可空增量列）\n")
    parts.append(table(("表", "列", "PostgreSQL类型", "允许NULL", "含义"), [
        (snapshots.name, marker.name, str(marker.type.compile(dialect=postgresql.dialect())), "是" if marker.nullable else "否",
         "NULL为原历史路径；新非空标记固定准确归档合同，读取时必须有完整类型行并核对数值与原摘要，不能缺行回退JSON"),
    ]))
    parts.append("\n该列独立于snapshot_json和原snapshot_sha256；迁移不修改旧JSON或重算旧摘要，不依据当前业务身份猜测历史应有类型行。\n")
    parts.append("\n## 物理结果列与实际约束\n")
    for profile in [*manifest["profiles"], *manifest["automatic_profiles"]]:
        actual = tables[profile["code"]]
        if actual.name != profile["storage_table"] or not {field["code"] for field in profile["columns"]} <= set(actual.c.keys()):
            raise ValueError("Archive dictionary metadata differs from the generated contract")
        parts.append("\n### %s · %s\n" % (profile["storage_table"], profile["name"]))
        parts.append("过程：`%s`；取样影响：`%s`。\n" % (profile["process"], profile["sampling_impact"]))
        parts.append(table(("列名", "PostgreSQL类型", "含义", "单位", "共表最宽校验", "可空/准确约束"), (
            (column["code"], str(actual.c[column["code"]].type.compile(dialect=postgresql.dialect())), column["name"], column["unit"], column["schema"],
             "可空；本次所选必填及精确范围按原冻结任务" if actual.c[column["code"]].nullable else "非空；按实际元数据")
            for column in profile["columns"])))
        constraints = []
        for constraint in actual.constraints:
            kind = type(constraint).__name__
            definition = str(constraint.sqltext) if kind == "CheckConstraint" else ", ".join(column.name for column in constraint.columns)
            if kind == "ForeignKeyConstraint":
                definition += " → " + ", ".join(element.target_fullname for element in constraint.elements)
            constraints.append((kind, definition))
        parts.append(table(("实际约束种类", "约束定义"), sorted(constraints)))
    parts.append("\n## 准确项与来源关系\n")
    parts.append(table(("采集项", "作物/活动", "原项/表单", "准确指标 → 结果列"), (
        (item["item_code"] + "@" + item["item_version"], str(item["crop_code"]) + " / " + item["profile_code"],
         item["parent_item_code"] + "@" + item["parent_item_version"] + " / " + item["form_code"] + "@" + item["form_version"],
         [mapping["catalog_key"] + " → " + mapping["field_code"] for mapping in item["mappings"]])
        for item in [*manifest["items"], *manifest["automatic_items"]])))
    parts.append("\n每个mapping保存parent_contract_sha256和完整准确来源版本/摘要，生成时与379条旧资格及人工表单摘要逐条核对。这个核对仅证明父合同未漂移；新目录/新物理归档的行为准入须另有实际验收。自动项原item版本不变，30批准字段按原取数合同落地，内部卫星字段不开放为新输入。\n")
    return "\n".join(parts)


def render_schema(manifest: dict) -> str:
    """用实际表元数据编译结构审阅SQL及全部列说明，不连接或修改数据库。"""
    from sqlalchemy import Text, literal
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable

    from modarchitect.persistence.collection_archive_store import archive_tables
    from modarchitect.persistence.collection_task_store import submissions, tasks
    from modarchitect.persistence.schema import studies
    from modarchitect.persistence.source_store import acquisitions, snapshots

    dialect = postgresql.dialect()
    preparer = dialect.identifier_preparer
    tables = archive_tables(manifest["version"])
    first = next(iter(tables.values()))
    bases = (studies, tasks, submissions, acquisitions, snapshots)
    if any(table.metadata is not first.metadata for table in bases):
        raise ValueError("Archive foreign-key base tables use inconsistent metadata")
    expected = {row["storage_table"] for row in manifest["profiles"] + manifest["automatic_profiles"]}
    if len(tables) != len(manifest["profiles"]) + len(manifest["automatic_profiles"]) or {table.name for table in tables.values()} != expected:
        raise ValueError("Archive structure snapshot table membership differs")
    parts = [
        "-- 采集作业归档：仅结构审阅快照，不是独立安装或升级脚本。",
        "-- 版本：%s；合同SHA-256：%s。" % (manifest["version"], identity_sha256(manifest)),
        "-- 生成入口：python scripts/build_collection_archives.py；校验：加 --check。",
        "-- 来源：modarchitect.persistence.collection_archive_store.archive_tables() 的同一实际SQLAlchemy metadata。",
        "-- 范围：%s个人工活动观测表、3个自动来源观测表，共%s表；不包含任何观测数据。" % (len(manifest["profiles"]), len(tables)),
        "-- 外键前置基表：public.research_studies、public.research_collection_tasks、public.research_collection_submissions、",
        "--              public.input_acquisitions、public.input_source_snapshots；本文件不会创建这些基表。",
        "-- 正式安装必须执行 Alembic 0033；该迁移另行安装来源快照marker、资格表、强制RLS、",
        "-- 原始证据核验guard、不可变trigger和最小grants。这些保护不能用本SQL替代。",
        "-- 不得仅执行这些CREATE TABLE便开放采集或业务写入；本快照不是生产资格批准。",
        "-- 五来源列为真实业务ID；site_id不是point_ref，整地块观测不伪造采样点。",
        "-- 结果列允许本次未选子集为NULL；精确必填、单位、范围与配对仍依冻结任务合同。",
        "SET search_path = public, pg_catalog;",
        "",
    ]
    common_help = archive_column_descriptions()
    for table in sorted(tables.values(), key=lambda value: value.name):
        name = preparer.format_table(table)
        ddl = str(CreateTable(table).compile(dialect=dialect)).strip()
        parts.extend(["-- " + table.name, "\n".join(line.rstrip() for line in ddl.splitlines()) + ";"])
        description = str(literal(table.comment or table.name, type_=Text()).compile(dialect=dialect, compile_kwargs={"literal_binds": True}))
        parts.append("COMMENT ON TABLE %s IS %s;" % (name, description))
        for column in table.c:
            description = column.comment or common_help.get(column.name)
            if description is None:
                raise ValueError("Archive structure column description is missing: %s / %s" % (table.name, column.name))
            value = str(literal(description, type_=Text()).compile(dialect=dialect, compile_kwargs={"literal_binds": True}))
            parts.append("COMMENT ON COLUMN %s.%s IS %s;" % (name, preparer.quote(column.name), value))
        parts.append("")
    return "\n".join(parts)


def main() -> None:
    """离线生成或逐字节检查全部交付文件，所有依赖均来自公开仓库。"""
    parser = argparse.ArgumentParser(description="Build exact collection archive catalog and inventory offline")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    classification = read_json(INPUT)
    manifest = build_manifest(classification)
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    # 实际表元数据由同份随包合同装配；先生成准确合同才能在首次构建时导出真实列。
    if args.check:
        if not MANIFEST.exists() or MANIFEST.read_bytes() != manifest_text.encode("utf-8"):
            raise ValueError("Generated collection archive output differs: %s" % MANIFEST.relative_to(ROOT))
    else:
        MANIFEST.write_bytes(manifest_text.encode("utf-8"))
    outputs = {
        MANIFEST: manifest_text,
        ROOT / "coding/collection-activity-inventory-20261202.md": render_inventory(classification, manifest),
        ROOT / "coding/collection-activity-inventory-20261202.csv": render_csv(classification),
        ROOT / "docs/collection-activity-dictionary.md": render_dictionary(manifest),
        ROOT / "docs/collection-activity-schema.sql": render_schema(manifest),
    }
    for path, content in outputs.items():
        encoded = content.encode("utf-8")
        if args.check:
            if not path.exists() or path.read_bytes() != encoded:
                raise ValueError("Generated collection archive output differs: %s" % path.relative_to(ROOT))
        else:
            path.write_bytes(encoded)
    kinds = Counter(row["collection_kind"] for row in classification["baseline_catalog"]["rows"])
    print(json.dumps({"status": "checked" if args.check else "generated", "version": VERSION, "manual_profiles": len(manifest["profiles"]),
                      "manual_items": len(manifest["items"]), "manual_mappings": kinds["manual"], "automatic_items": len(manifest["automatic_items"]),
                      "qualified_mappings": 379, "fields": len(classification["baseline_catalog"]["fields"])}))


if __name__ == "__main__":
    main()
