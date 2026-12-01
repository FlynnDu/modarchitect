# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 23:38
# @Author  : Codex
# @File    : export_collection_integration.py
"""从现行合同与真实只读接口导出业务采集文档、MySQL 字典及可导入 API。"""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modarchitect.contracts.identifiers import identity_sha256  # noqa: E402
from modarchitect.contracts.research.field_selection import FieldSelectionQuery, FieldSelectionResult  # noqa: E402

OUT = ROOT / "docs/collection-integration"
TABLES = []
SCOPE = [("provider_name", "VARCHAR(128)", False, "企业来源，业务后端认证范围"),
         ("company_id", "BIGINT", False, "企业 ID，正整数")]


def dump(name, value):
    """输出无凭据的完整 JSON。"""
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def literal(value):
    """使用 MySQL 标准单引号转义，目录内容不作为 SQL 代码。"""
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


def json_literal(value):
    """JSON 用 UTF-8 十六进制传入，避免 SQL 模式改变正则和反斜杠内容。"""
    encoded = json.dumps(value, ensure_ascii=False).encode("utf-8").hex()
    return "CONVERT(0x%s USING utf8mb4)" % encoded


def table(name, description, columns, constraints):
    """用同一列定义生成 DDL 与表词典，避免两份结构漂移。"""
    TABLES.append((name, description, columns, constraints))


def business_tables():
    """业务侧缓存和已验收镜像，企业字段参与全部业务外键。"""
    table("mc_form_version", "准确表单版本缓存", [
        ("form_code", "VARCHAR(96)", False, "form_code"), ("form_version", "VARCHAR(128)", False, "form_version"),
        ("definition_json", "JSON", False, "完整字段、尺度和质量规则，保留原版本")],
        ["PRIMARY KEY (form_code,form_version)", "CHECK(JSON_TYPE(definition_json)='OBJECT')"])
    table("mc_item_version", "人工及第三方采集项缓存", [
        ("item_code", "VARCHAR(96)", False, "采集项代码"), ("item_version", "VARCHAR(128)", False, "采集项版本"),
        ("form_code", "VARCHAR(96)", False, "表单代码"), ("form_version", "VARCHAR(128)", False, "准确表单版本"),
        ("collection_kind", "VARCHAR(16)", False, "manual/weather/soil/satellite"),
        ("definition_json", "JSON", False, "collection-items 中完整采集项，包括状态和指标")],
        ["PRIMARY KEY(item_code,item_version)", "FOREIGN KEY(form_code,form_version) REFERENCES mc_form_version(form_code,form_version)",
         "CHECK(collection_kind IN ('manual','weather','soil','satellite'))"])
    table("mc_indicator_mapping", "准确指标、作物、表单字段和采集项映射缓存", [
        ("mapping_id", "CHAR(64)", False, "下列准确关系的 SHA-256，缓存唯一键"),
        ("crop_code", "VARCHAR(96)", False, "第一步选择的作物代码"),
        ("catalog_key", "VARCHAR(128)", False, "含版本的准确指标 key"),
        ("item_code", "VARCHAR(96)", False, "采集项代码"), ("item_version", "VARCHAR(128)", False, "准确版本"),
        ("field_code", "VARCHAR(96)", True, "真实字段，待补字段允许空"),
        ("definition_json", "JSON", False, "完整 resolve.indicators 项；source_binding/单位/尺度/状态")],
        ["PRIMARY KEY(mapping_id)", "FOREIGN KEY(item_code,item_version) REFERENCES mc_item_version(item_code,item_version)"])
    table("mc_study_binding", "业务研究与平台实例关联，人工和纯第三方研究共用", SCOPE + [
        ("study_id", "CHAR(36)", False, "平台实例 UUID"),
        ("study_json", "JSON", False, "完整实例响应，含版本、对象、授权单元与观察日期")],
        ["PRIMARY KEY(provider_name,company_id,study_id)", "CHECK(company_id>0)"])
    table("mc_collection_plan", "实施实例冻结人工计划镜像", SCOPE + [
        ("study_id", "CHAR(36)", False, "实施实例 UUID"), ("design_id", "CHAR(36)", False, "方案 UUID"),
        ("design_version_id", "CHAR(36)", False, "固定版本 UUID"),
        ("plan_json", "JSON", False, "确认计划接口完整响应；不可改写 rules"),
        ("created_at", "DATETIME(6)", False, "UTC 时间")],
        ["PRIMARY KEY(provider_name,company_id,study_id)",
         "FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)"])
    table("mc_collection_task", "业务待办与平台任务关联", SCOPE + [
        ("task_id", "CHAR(36)", False, "平台任务 UUID"), ("study_id", "CHAR(36)", False, "实施实例 UUID"),
        ("rule_code", "VARCHAR(96)", False, "冻结规则代码"),
        ("crop_code", "VARCHAR(96)", False, "任务 object.crop_code"),
        ("field_ref", "TEXT", False, "准确地块引用"), ("season_ref", "TEXT", False, "种植季引用"),
        ("point_ref", "TEXT", True, "选定点或区域引用；整地块为空"),
        ("sample_ref", "TEXT", True, "plant/quadrat 必填；其余为空"),
        ("variety_no", "TEXT", False, "任务品种编号，业务端核验归属"),
        ("unit_kind", "VARCHAR(16)", False, "冻结测量对象 field_season/point/plant/quadrat"),
        ("business_date", "DATE", False, "北京时间业务日"),
        ("task_json", "JSON", False, "完整任务含 rule/form_contract/物候证据")],
        ["PRIMARY KEY(provider_name,company_id,task_id)",
         "UNIQUE(provider_name,company_id,task_id,unit_kind)",
         "UNIQUE(provider_name,company_id,task_id,unit_kind,crop_code)",
         "FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_collection_plan(provider_name,company_id,study_id)",
         "CHECK(unit_kind IN ('field_season','point','plant','quadrat'))",
         "CHECK((unit_kind='field_season' AND point_ref IS NULL) OR (unit_kind<>'field_season' AND point_ref IS NOT NULL AND CHAR_LENGTH(TRIM(point_ref))>0))",
         "CHECK((unit_kind IN ('plant','quadrat') AND sample_ref IS NOT NULL AND CHAR_LENGTH(TRIM(sample_ref))>0) OR (unit_kind IN ('field_season','point') AND sample_ref IS NULL))",
         "CHECK(CHAR_LENGTH(TRIM(variety_no))>0)"])
    table("mc_submission_attempt", "业务待发送及失败草稿，不属于已验收观测", SCOPE + [
        ("request_id", "CHAR(36)", False, "发送前持久化，作为 Idempotency-Key"),
        ("task_id", "CHAR(36)", False, "平台任务 UUID"),
        ("payload_json", "JSON", False, "原始请求，未知结果重试时保持不变"),
        ("payload_sha256", "CHAR(64)", False, "业务原请求摘要；不是平台标准化记录摘要"),
        ("send_state", "VARCHAR(16)", False, "pending/saved/rejected"),
        ("response_json", "JSON", True, "原始成功或失败响应，服务端去除敏感信息"),
        ("updated_at", "DATETIME(6)", False, "UTC 时间")],
        ["PRIMARY KEY(provider_name,company_id,request_id)",
         "UNIQUE(provider_name,company_id,request_id,task_id)",
         "FOREIGN KEY(provider_name,company_id,task_id) REFERENCES mc_collection_task(provider_name,company_id,task_id)",
         "CHECK(send_state IN ('pending','saved','rejected'))"])
    table("mc_collection_receipt", "唯一不可变成功回执，只有 HTTP200 completed 后写入", SCOPE + [
        ("task_id", "CHAR(36)", False, "一个任务至多一个已验收回执"),
        ("submission_id", "CHAR(36)", False, "平台回执 UUID"),
        ("request_id", "CHAR(36)", False, "成功请求 UUID"),
        ("accepted_records", "INT", False, "1..200"),
        ("response_json", "JSON", False, "完整成功回执")],
        ["PRIMARY KEY(provider_name,company_id,task_id)", "UNIQUE(provider_name,company_id,submission_id)",
         "FOREIGN KEY(provider_name,company_id,task_id) REFERENCES mc_collection_task(provider_name,company_id,task_id)",
         "FOREIGN KEY(provider_name,company_id,request_id,task_id) REFERENCES mc_submission_attempt(provider_name,company_id,request_id,task_id)",
         "CHECK(accepted_records BETWEEN 1 AND 200)"])
    table("mc_observation", "成功回执下的原始观测头与证据", SCOPE + [
        ("task_id", "CHAR(36)", False, "成功回执任务"),
        ("record_key", "CHAR(64)", False, "UTF-8 record_ref 的 SHA-256，本地长引用索引"),
        ("record_ref", "TEXT", False, "原始业务记录引用；同批不能重复"),
        ("unit_kind", "VARCHAR(16)", False, "与任务相同"),
        ("crop_code", "VARCHAR(96)", False, "与任务的作物相同，由复合外键约束"),
        ("observed_on", "DATE", True, "新最终值协议的实际采集日期；不伪造时刻"),
        ("observed_at", "DATETIME(6)", True, "旧时刻协议转 UTC 保存；与 observed_on 必须且只能填写一个"),
        ("observation_json", "JSON", False, "保持成功观测原文；新日期协议不含补充记录，旧回执不重写")],
        ["PRIMARY KEY(provider_name,company_id,task_id,record_key)",
         "UNIQUE(provider_name,company_id,task_id,record_key,unit_kind,crop_code)",
         "FOREIGN KEY(provider_name,company_id,task_id) REFERENCES mc_collection_receipt(provider_name,company_id,task_id)",
         "FOREIGN KEY(provider_name,company_id,task_id,unit_kind,crop_code) REFERENCES mc_collection_task(provider_name,company_id,task_id,unit_kind,crop_code)",
         "CHECK(CHAR_LENGTH(TRIM(record_ref))>0)",
         "CONSTRAINT mc_observation_actual_date_ck CHECK((observed_on IS NOT NULL AND observed_at IS NULL) OR (observed_on IS NULL AND observed_at IS NOT NULL))"])
    table("mc_source_acquisition", "第三方采集请求和快照引用，不能用人工任务替代", SCOPE + [
        ("acquisition_id", "CHAR(36)", False, "平台采集 UUID"),
        ("study_id", "CHAR(36)", False, "实施实例 UUID"),
        ("request_id", "CHAR(36)", False, "Idempotency-Key"),
        ("request_json", "JSON", False, "原始范围、对象及需求代码"),
        ("response_json", "JSON", False, "原始 status/snapshot_ids/error，空快照不代表成功")],
        ["PRIMARY KEY(provider_name,company_id,acquisition_id)",
         "FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)"])


def field_type(field):
    """保留浮点数值范围，文本、日期与枚举按原始控件映射。"""
    if field["control"] == "integer":
        return "BIGINT"
    if field["control"] == "decimal":
        return "DOUBLE"
    return "DATE" if field["control"] == "date" else "TEXT"


def crop_tables(forms):
    """每作物独立宽表，所有可选测量列可空；必填由冻结任务确定。"""
    for form in forms.values():
        columns = SCOPE + [("task_id", "CHAR(36)", False, "平台任务"),
                           ("record_key", "CHAR(64)", False, "对应 mc_observation.record_key"),
                           ("crop_code", "VARCHAR(96)", False, "固定作物，必须与任务及记录相同"),
                           ("unit_kind", "VARCHAR(16)", False, "精确测量对象，来自任务")]
        constraints = ["PRIMARY KEY(provider_name,company_id,task_id,record_key)",
                       "FOREIGN KEY(provider_name,company_id,task_id,record_key,unit_kind,crop_code) REFERENCES mc_observation(provider_name,company_id,task_id,record_key,unit_kind,crop_code)",
                       "CHECK(crop_code=%s)" % literal(form["crop_code"])]
        for field in form["fields"]:
            code = field["code"]
            assert re.fullmatch(r"[a-z][a-z0-9_]{0,95}", code)
            note = "%s；单位=%s；测量=%s%s" % (field["label"], field.get("unit_code", "文本"),
                                                    "/".join(field["scales"]), "；只读计算" if field.get("read_only") else "")
            columns.append((code, field_type(field), True, note))
            checks = ["unit_kind IN (%s)" % ",".join(literal(value) for value in field["scales"])]
            if "min" in field:
                checks.append("`%s`%s%s" % (code, ">" if field.get("exclusive_min") is True else ">=", field["min"]))
            if "max" in field:
                checks.append("`%s`<=%s" % (code, field["max"]))
            if field.get("options"):
                choices = [value["value"] if isinstance(value, dict) else value for value in field["options"]]
                checks.append("`%s` IN (%s)" % (code, ",".join(literal(value) for value in choices)))
            constraints.append("CHECK(`%s` IS NULL OR (%s))" % (code, " AND ".join(checks)))
        field_codes = {field["code"] for field in form["fields"]}
        for rule in form.get("conditional_validation", []):
            if rule.get("rule") == "lte" and {rule["left"], rule["right"]} <= field_codes:
                constraints.append("CHECK(`%s` IS NULL OR `%s` IS NULL OR `%s`<=`%s`)" % (
                    rule["left"], rule["right"], rule["left"], rule["right"]))
        table(form["form_code"], form["title"], columns, constraints)


def write_mysql():
    """从单一表定义生成可执行 DDL 及完整列词典。"""
    sql = ["-- MySQL 8.4 / InnoDB / utf8mb4，业务端新建独立 schema 后执行。",
           "-- 不修改模型中心 PostgreSQL；无 DROP/DELETE；动态质量以平台冻结合同为准。",
           "SET NAMES utf8mb4;\n"]
    md = ["# MySQL 表词典", "", "MySQL 8.4；业务端接入建议结构。模型中心仍使用 PostgreSQL。",
          "所有业务关联含 provider_name/company_id；标识符区分大小写。时间保存 UTC，业务日期按 Asia/Shanghai。",
          "表单宽表可选列均允许 NULL；当前最终值录入按任务 entry_form 验证必填、单位及质量规则，旧原始测量合同保留。",
          "启用严格 SQL 模式（含 STRICT_TRANS_TABLES、NO_ZERO_DATE、NO_ZERO_IN_DATE），保持外键与 CHECK 生效；禁止用宽松日期转换绕过校验。",
          "回执和观测在同一业务事务写入；未收到成功回执只保存 mc_submission_attempt，不写已验收表。",
          "字段全目录见 [form-fields.md](form-fields.md)。DDL：[mysql-schema.sql](mysql-schema.sql)。", ""]
    for name, description, columns, constraints in TABLES:
        body = ["  `%s` %s%s COMMENT %s" % (code, kind, " NULL" if nullable else " NOT NULL", literal(note))
                for code, kind, nullable, note in columns]
        body.extend("  " + value for value in constraints)
        sql.append("CREATE TABLE `%s` (\n%s\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT=%s;\n" % (
            name, ",\n".join(body), literal(description)))
        md.extend(["## " + name, "", description, "", "|字段|MySQL类型|可空|来源/规则|", "|---|---|---|---|"])
        md.extend("|%s|%s|%s|%s|" % (code, kind, "是" if nullable else "否", note) for code, kind, nullable, note in columns)
        md.extend(["", "约束：", "", *["- `%s`" % value for value in constraints], ""])
    md.extend(["## 动态检查及数据库边界", "",
               "- 先核对可信企业、任务/实例及地块/作物/种植季/品种/单元；再按任务 entry_form 核对实际录入字段、类型、单位、范围和配对依据。",
               "- 任一记录不合法，整批拒绝；HTTP200 completed 后才能写 receipt/observation/作物表。HTTP409 不覆盖旧记录。",
               "- 当前 indicator_results_v1 直接提交已测定或核算的最终指标，平台校验任务合同；legacy_raw_v1 仅按历史原始字段及只读计算规则执行。宽表只镜像平台已验收值，不根据历史 read_only 推测当前录入字段。",
               "- 新冻结全天规则 entry_protocol=date_results_v1 只接受 observed_on 和显式最终值协议；无标记历史规则保留 observed_at/原证据及摘要。MySQL 日期列互斥只约束日期形态，不能替代平台任务协议校验。",
               "- MySQL CHECK 不跨表检查任务 JSON；业务服务必须执行上述流程。外键只保证企业及记录归属，不能替代字段必填/授权/质量规则。",
               "- 表单缓存同时保留准确历史字段；当前是否可采用以 API selectable_keys 和 planning_status 为准。种子 SQL 不批准待审核关系。",
               "- company/用户/地块/采样区域/品种表复用业务系统；其真实主键未知，本交付不伪造外键。", "",
               "MySQL 行为依据：[CHECK](https://dev.mysql.com/doc/refman/8.4/en/create-table-check-constraints.html)、[JSON](https://dev.mysql.com/doc/refman/8.4/en/json.html)。", ""])
    (OUT / "mysql-schema.sql").write_text("\n".join(sql), encoding="utf-8")
    (OUT / "mysql-dictionary.md").write_text("\n".join(md), encoding="utf-8")


def export_api(openapi, exchanges):
    """截取真实 OpenAPI，保留全部引用及安全声明，不手造请求模型。"""
    suffixes = ("/crop-types", "/research-inputs", "/collection-items", "/collection-items/resolve",
                "/collection-indicators", "/growth-stages")
    selected = {path: value for path, value in openapi["paths"].items()
                if path.startswith("/api/v1/model-center/") and path.endswith(suffixes)
                or path in ("/api/v1/research/studies", "/api/v1/research/studies/{study_id}")
                or path.startswith("/api/v1/research/studies/{study_id}") and
                any(part in path for part in ("collection-", "/datasets", "/input-acquisitions"))}
    references = set()

    def visit(value):
        """递归追踪请求、响应的组件定义。"""
        if isinstance(value, list):
            for item in value:
                visit(item)
        if isinstance(value, dict):
            if "$ref" in value:
                name = value["$ref"].split("/")[-1]
                if name not in references:
                    references.add(name)
                    visit(openapi["components"]["schemas"][name])
            for item in value.values():
                visit(item)

    visit(selected)
    error = {"type": "object", "required": ["detail"], "properties": {
        "detail": {"type": "string"}, "issues": {"type": "array", "items": {"type": "object"}}}}
    for path, operations in selected.items():
        for method, operation in operations.items():
            if method not in {"get", "post"}:
                continue
            for status in (401, 403, 404, 409, 413, 422, 503):
                operation["responses"][str(status)] = {"description": "业务错误；规则见 API.md",
                                                     "content": {"application/json": {"schema": error}}}
            pattern = re.sub(r"\\\{[^}]+\\\}", r"[^/]+", re.escape(path))
            for position, case in enumerate(exchanges["exchanges"]):
                if case["method"].lower() != method or not re.fullmatch(pattern, case["path"]):
                    continue
                label = "case_%s" % position
                if case["request"] is not None and "requestBody" in operation:
                    operation["requestBody"]["content"]["application/json"].setdefault("examples", {})[label] = {"value": case["request"]}
                response = operation["responses"].setdefault(str(case["status"]), {"description": "实际响应"})
                response.setdefault("content", {}).setdefault("application/json", {}).setdefault("examples", {})[label] = {"value": case["response"]}
    result = {**openapi, "info": {**openapi["info"], "title": "业务采集表单、计划与任务 API"},
              "paths": selected, "servers": [{"url": "http://127.0.0.1:1121"}],
              "components": {**openapi["components"], "schemas": {name: openapi["components"]["schemas"][name] for name in sorted(references)}}}
    dump("openapi.json", result)
    return len(selected)


def export_examples(exchanges):
    """拆出关键流程的完整请求和响应，路径来自同一次实际验收。"""
    directory = OUT / "examples"
    directory.mkdir(exist_ok=True)
    names = {3: "study", 4: "plan", 5: "task", 6: "missing-field", 9: "pending-dataset",
             10: "submission", 12: "conflict", 14: "daily", 15: "dataset", 16: "dataset-detail"}
    index = []
    for position, name in names.items():
        case = exchanges["exchanges"][position]
        record = {key: case[key] for key in ("method", "path", "status")}
        record["name"] = name
        for side in ("request", "response"):
            if case[side] is not None:
                path = "%s-%s.json" % (name, side)
                dump("examples/" + path, case[side])
                record[side] = path
        index.append(record)
    dump("examples/index.json", index)


def export_business_gateway(exchanges):
    """补齐业务端反向授权合同，样例明确为合同构造而不是已接通的业务服务。"""
    selected = next(case["request"]["fields"]["selection"] for case in exchanges["exchanges"]
                    if case["path"] == "/api/v1/research/studies")
    query = FieldSelectionQuery.model_validate(selected).model_dump(mode="json")
    company = {"source": "integration_example", "company_id": 1}
    request = {"schema_version": "1.0", "audience": "configured_selection_audience", "company": company,
               "subject": "business_api", "query": query, "query_sha256": identity_sha256(query)}
    field = {"unit_ref": "field-a", "kind": "field_season", "field_ref": "field-a", "season_ref": "season",
             "crop_code": query["crop_code"], "experimental_unit_ref": "field-a", "parent_ref": None, "assignments": {}}
    candidate = {"field_name": "示例地块", "boundary_ref": "boundary-field-a", "geometry": query["geometry"],
                 "context": {"project_ref": "project", "season_start": query["season_start"], "season_end": query["season_end"],
                             "units": [field, {**field, "unit_ref": "field-a-point", "kind": "point", "parent_ref": "field-a"}]},
                 "sampling_geometries": {"field-a-point": {"type": "Point", "coordinates": [116.2, 39.1]}}}
    candidates = FieldSelectionResult.model_validate({"candidates": [candidate]}).model_dump(mode="json")
    now = datetime.now(timezone.utc)
    response = {"schema_version": "1.0", "audience": request["audience"], "company": company, "subject": request["subject"],
                "query_sha256": request["query_sha256"], "verified_at": now.isoformat(),
                "expires_at": (now + timedelta(minutes=1)).isoformat(), **candidates}
    dump("examples/business-selection-request.json", request)
    dump("examples/business-selection-response.json", response)
    dump("business-selection-schema.json", FieldSelectionResult.model_json_schema())


def main():
    """从当前运行实例获取目录；真实样例由独立 API 验收产生。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:1121")
    parser.add_argument("--exchanges", type=Path, required=True)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    contracts = ROOT / "modarchitect/contracts"
    forms = json.loads((contracts / "manual-collection-forms-v1.json").read_bytes())
    calculations = json.loads((contracts / "manual-collection-calculations-v1.json").read_bytes())
    dump("forms.json", forms)
    dump("calculations.json", calculations)
    exchanges = json.loads(args.exchanges.read_bytes())
    dump("examples.json", exchanges)
    export_examples(exchanges)
    export_business_gateway(exchanges)
    with httpx.Client(base_url=args.url, trust_env=False, timeout=45) as client:
        directory = client.get("/api/v1/model-center/collection-items").raise_for_status().json()
        crops = client.get("/api/v1/model-center/crop-types").raise_for_status().json()
        inputs = client.get("/api/v1/model-center/research-inputs").raise_for_status().json()
        entries = {entry["key"]: entry for entry in inputs["items"]}
        dump("research-inputs.json", inputs)
        dump("collection-items.json", directory)
        dump("crop-types.json", crops)
        bindings = []
        for crop in crops["items"]:
            code = crop["crop_code"]
            allowed = client.get("/api/v1/model-center/crop-types/%s/collection-indicators" % code).raise_for_status().json()
            dump("examples/%s-collection-indicators-response.json" % code, allowed)
            if code in {"potato", "sugarbeet", "maize", "tomato"}:
                stages = client.get("/api/v1/model-center/crop-types/%s/growth-stages" % code).raise_for_status().json()
                dump("examples/%s-growth-stages-response.json" % code, stages)
            hits = []
            keys = allowed["selectable_keys"]
            for start in range(0, len(keys), 100):
                resolved = client.post("/api/v1/model-center/collection-items/resolve", json={
                    "crop_code": code, "indicators": [{"key": value, "selectors": {
                        name: schema["enum"][0] for name, schema in entries[value]["source"]["selection_schema"].get("properties", {}).items()
                        if schema.get("enum")}} for value in keys[start:start + 100]]}).raise_for_status().json()
                assert not resolved["unresolved"], resolved["unresolved"]
                hits.extend(item for category in resolved["categories"] for item in category["items"])
            bindings.append({"crop_code": code, "selectable_keys": keys, "items": hits})
        dump("indicator-bindings.json", bindings)
        paths = export_api(client.get("/openapi.json").raise_for_status().json(), exchanges)
    business_tables()
    crop_tables(forms["forms"])
    write_mysql()
    dictionary = ["# 作物表单字段", "", "固定版本：`%s`。29 作物独立表；原始字段、只读结果、准确测量对象如下。" % forms["version"],
                  "字段存在不等于已审核；动态必填以任务 rule.form_contract 为准。只读结果不提交。", ""]
    for form in forms["forms"].values():
        dictionary.extend(["## %s — %s" % (form["crop_code"], form["title"]), "", "表：`%s`。" % form["form_code"], "",
                           "|字段|名称|控件/MySQL|单位|测量对象|范围/枚举|只读|", "|---|---|---|---|---|---|---|"])
        for field in form["fields"]:
            rules = {key: field[key] for key in ("min", "max", "exclusive_min", "options") if key in field}
            dictionary.append("|%s|%s|%s / %s|%s|%s|%s|%s|" % (
                field["code"], field["label"], field["control"], field_type(field), field.get("unit_code", "—"),
                "/".join(field["scales"]), json.dumps(rules, ensure_ascii=False), "是" if field.get("read_only") else "否"))
        dictionary.extend(["", "条件规则：`%s`" % json.dumps(form.get("conditional_validation", []), ensure_ascii=False), ""])
    (OUT / "form-fields.md").write_text("\n".join(dictionary), encoding="utf-8")
    automatic = [item for item in directory["items"] if item["collection_kind"] != "manual"]
    third_party = ["# 第三方采集表单字段", "",
                   "数值由平台不可变来源快照管理，业务 MySQL 的 mc_source_acquisition 保存请求、状态和快照引用；目录缓存见 mc_form_version/mc_item_version。",
                   "本页为自动来源字段字典，不通过人工 submission 录入。按实际研究 resolve 的命中指标展示。历史/内部字段不得作为新研究输入。", ""]
    for item in automatic:
        third_party.extend(["## %s — %s" % (item["form_code"], item["display_name"]), "",
                            "采集项：`%s@%s`；表单版本：`%s`。" % (item["item_code"], item["item_version"], item["form_version"]), "",
                            "|字段|名称|单位代码|尺度|准确指标/采用资格|单字段校验|", "|---|---|---|---|---|---|"])
        for field in item["indicators"]:
            standards = "; ".join("%s (%s)" % (standard["key"], "可采用" if standard["applicable_for_new_plan"] else "历史/内部/待核定")
                                  for standard in field["standards"])
            third_party.append("|%s|%s|%s|%s|%s|%s|" % (field["field_code"], field["name"], field["unit_code"],
                "/".join(field["observation_scales"]), standards, json.dumps(field["validation_schema"], ensure_ascii=False)))
        third_party.append("")
    third_party.extend(["取数属性按 research-inputs.json 的 source.selection_schema 选择；任务发布不等于已取到数据。",
                        "NDVI是自动第三方指标；B04/B08仅保留内部/历史证据，不能展示为当前可选模型输入。约60m×60m参考窗口不等于整地块均值。", ""])
    (OUT / "third-party-fields.md").write_text("\n".join(third_party), encoding="utf-8")
    seeds = ["-- 当前准确目录缓存，不修改审核状态。先执行 mysql-schema.sql。", "SET NAMES utf8mb4;"]
    exact_forms = {(name, forms["version"]): form for name, form in forms["forms"].items()}
    for item in directory["items"]:
        exact_forms.setdefault((item["form_code"], item["form_version"]), {"kind": "third_party_contract", "item": item})
    for (code, version), definition in exact_forms.items():
        seeds.append("INSERT INTO mc_form_version VALUES(%s,%s,%s);" % (
            literal(code), literal(version), json_literal(definition)))
    for item in directory["items"]:
        values = [literal(item[name]) for name in ("item_code", "item_version", "form_code", "form_version", "collection_kind")]
        seeds.append("INSERT INTO mc_item_version VALUES(%s);" % ",".join([*values, json_literal(item)]))
    for crop in bindings:
        for item in crop["items"]:
            for indicator in item["indicators"]:
                identity = [crop["crop_code"], indicator["key"], item["item_code"], item["item_version"], indicator.get("field_code"), indicator["source_binding"]]
                digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
                values = [digest, crop["crop_code"], indicator["key"], item["item_code"], item["item_version"], indicator.get("field_code")]
                encoded = ["NULL" if value is None else literal(value) for value in values]
                seeds.append("INSERT INTO mc_indicator_mapping VALUES(%s);" % ",".join([*encoded, json_literal(indicator)]))
    (OUT / "mysql-catalog-seed.sql").write_text("\n".join(seeds) + "\n", encoding="utf-8")
    manifest = {"evidence_kind": "synthetic_engineering_acceptance", "form_version": forms["version"],
                "forms": len(forms["forms"]), "fields": sum(len(form["fields"]) for form in forms["forms"].values()),
                "mapping_count": sum(len(item["indicators"]) for crop in bindings for item in crop["items"]),
                "automatic_forms": len(automatic), "automatic_fields": sum(item["indicator_count"] for item in automatic),
                "api_paths": paths, "mysql_tables": len(TABLES),
                "files": {path.relative_to(OUT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted(OUT.rglob("*")) if path.is_file() and path.name != "manifest.json"}}
    dump("manifest.json", manifest)
    print(json.dumps({key: value for key, value in manifest.items() if key != "files"}))


if __name__ == "__main__":
    main()
