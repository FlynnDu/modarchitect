# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 14:06
# @Author  : Codex
# @File    : export_collection_loop.py
"""导出闭环 API、真实协议样例及业务 MySQL 增量字典，保留原目录文档。"""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

import export_collection_integration as base

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs/collection-integration/loop"


def mirror_tables():
    """完整企业范围参与每条业务外键，原始回执仍由原采集表保存。"""
    scope = base.SCOPE
    study = [("study_id", "CHAR(36)", False, "平台研究实例 UUID")]
    fk_study = "FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_study_binding(provider_name,company_id,study_id)"
    base.table("mc_dataset_snapshot", "不可变训练数据集镜像", scope + study + [
        ("dataset_id", "CHAR(36)", False, "平台数据集 UUID"), ("dataset_json", "JSON", False, "完整数据集和输入来源证据")],
        ["PRIMARY KEY(provider_name,company_id,dataset_id)", "UNIQUE(provider_name,company_id,study_id,dataset_id)", fk_study])
    base.table("mc_training_run", "实际训练运行状态和结果", scope + study + [
        ("run_id", "CHAR(36)", False, "平台运行 UUID"), ("dataset_id", "CHAR(36)", False, "本轮封存数据集"),
        ("status", "VARCHAR(24)", False, "原运行状态；不根据页面进度推断"),
        ("run_json", "JSON", False, "原运行详情、海豚实例、结果和诊断证据；去除内部密钥")],
        ["PRIMARY KEY(provider_name,company_id,run_id)", "UNIQUE(provider_name,company_id,study_id,run_id)",
         "UNIQUE(provider_name,company_id,study_id,run_id,dataset_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id)",
         "CHECK(status IN ('queued','dispatching','submitted','running','succeeded','failed','uncertain','cancelled'))"])
    base.table("mc_trained_model", "可复用模型身份镜像", scope + study + [
        ("model_id", "CHAR(36)", False, "平台模型 UUID"), ("run_id", "CHAR(36)", False, "成功运行 UUID"),
        ("model_json", "JSON", False, "模型接口完整响应；业务端不自行反序列化执行")],
        ["PRIMARY KEY(provider_name,company_id,model_id)", "UNIQUE(provider_name,company_id,study_id,model_id,run_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,run_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id)"])
    base.table("mc_collection_application", "冻结应用设置与首轮训练关联", scope + study + [
        ("application_json", "JSON", False, "完整应用响应，settings_json 不允许业务端改写"),
        ("dataset_id", "CHAR(36)", True, "首轮数据集；未就绪为空"), ("run_id", "CHAR(36)", True, "首轮实际运行"),
        ("model_id", "CHAR(36)", True, "成功保存的模型")],
        ["PRIMARY KEY(provider_name,company_id,study_id)", fk_study,
         "FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,run_id,dataset_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id,dataset_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,model_id,run_id) REFERENCES mc_trained_model(provider_name,company_id,study_id,model_id,run_id)",
         "CHECK(run_id IS NULL OR dataset_id IS NOT NULL)", "CHECK(model_id IS NULL OR run_id IS NOT NULL)"])
    base.table("mc_daily_training", "每日训练检查、快照及准确运行关联", scope + study + [
        ("scheduled_date", "DATE", False, "北京时间逻辑检查日期；与研究共同唯一"),
        ("training_json", "JSON", False, "真实检查状态、数据截止日、等待原因和样本证据"),
        ("dataset_id", "CHAR(36)", True, "数据就绪后封存的快照"),
        ("run_id", "CHAR(36)", True, "同日只绑定一个训练运行"),
        ("model_id", "CHAR(36)", True, "成功训练后保存的模型")],
        ["PRIMARY KEY(provider_name,company_id,study_id,scheduled_date)", fk_study,
         "FOREIGN KEY(provider_name,company_id,study_id,dataset_id) REFERENCES mc_dataset_snapshot(provider_name,company_id,study_id,dataset_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,run_id,dataset_id) REFERENCES mc_training_run(provider_name,company_id,study_id,run_id,dataset_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,model_id,run_id) REFERENCES mc_trained_model(provider_name,company_id,study_id,model_id,run_id)",
         "CHECK(run_id IS NULL OR dataset_id IS NOT NULL)", "CHECK(model_id IS NULL OR run_id IS NOT NULL)"])
    base.table("mc_collection_calendar", "日历安排与真实任务/自动采集关联", scope + study + [
        ("event_id", "CHAR(36)", False, "平台日历 UUID，业务日历主键"),
        ("kind", "VARCHAR(16)", False, "manual/automatic"), ("business_date", "DATE", False, "观测归属业务日"),
        ("scheduled_at", "DATETIME(6)", False, "执行时刻，ISO8601 转 UTC 保存"),
        ("task_id", "CHAR(36)", True, "人工任务 UUID；等待阶段时可空"),
        ("acquisition_id", "CHAR(36)", True, "当前实际自动采集尝试，重试后更新；旧值保留重试表"),
        ("event_json", "JSON", False, "完整原日历项含实际状态、对象、阶段、规则及回执")],
        ["PRIMARY KEY(provider_name,company_id,event_id)", "UNIQUE(provider_name,company_id,study_id,event_id)",
         "FOREIGN KEY(provider_name,company_id,study_id) REFERENCES mc_collection_application(provider_name,company_id,study_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,task_id) REFERENCES mc_collection_task(provider_name,company_id,study_id,task_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id)",
         "CHECK(kind IN ('manual','automatic'))", "CHECK((task_id IS NULL OR kind='manual') AND (acquisition_id IS NULL OR kind='automatic'))"])
    base.table("mc_collection_source_retry", "失败重试追加记录，不删除前次证据", scope + study + [
        ("event_id", "CHAR(36)", False, "对应日历项"), ("previous_acquisition_id", "CHAR(36)", False, "前次已失败/已取消采集"),
        ("acquisition_id", "CHAR(36)", False, "新采集 UUID"), ("response_json", "JSON", False, "原重试接口响应")],
        ["PRIMARY KEY(provider_name,company_id,event_id,previous_acquisition_id)", "UNIQUE(provider_name,company_id,acquisition_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,event_id) REFERENCES mc_collection_calendar(provider_name,company_id,study_id,event_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,previous_acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id)",
         "FOREIGN KEY(provider_name,company_id,study_id,acquisition_id) REFERENCES mc_source_acquisition(provider_name,company_id,study_id,acquisition_id)",
         "CHECK(acquisition_id<>previous_acquisition_id)"])


def main():
    """仅导出当前规范和已验收协议，不访问业务数据或生产调度。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--exchanges", type=Path, required=True)
    parser.add_argument("--additional-exchanges", type=Path)
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    base.OUT = OUT
    base.TABLES.clear()
    mirror_tables()
    base.write_mysql()
    schema = OUT / "mysql-schema.sql"
    prefix = ("-- 先执行上级 mysql-schema.sql；已有39表加以下复合唯一键，再创建本7表。\n"
              "ALTER TABLE mc_collection_task ADD UNIQUE uq_task_study(provider_name,company_id,study_id,task_id);\n"
              "ALTER TABLE mc_source_acquisition ADD UNIQUE uq_source_study(provider_name,company_id,study_id,acquisition_id);\n")
    schema.write_text(prefix + schema.read_text(encoding="utf-8"), encoding="utf-8")
    dictionary = OUT / "mysql-dictionary.md"
    dictionary.write_text(dictionary.read_text(encoding="utf-8").replace("[form-fields.md](form-fields.md)", "[form-fields.md](../form-fields.md)") +
                          "\n先执行上级39表DDL，再执行本目录增量DDL；本目录7表，总计46表。训练镜像按数据集、运行、模型、实施及每日周期关联顺序在业务事务内保存。\n", encoding="utf-8")
    from modarchitect.api import app

    specification = deepcopy(app.openapi())
    specification["paths"] = {key: value for key, value in specification["paths"].items()
                              if key.startswith(("/api/v1/research/", "/api/v1/model-center/", "/api/v1/collection-workspace/", "/api/v1/workspace/research-"))}
    selected = {}
    captured = json.loads(args.exchanges.read_bytes())
    if args.additional_exchanges:
        captured["exchanges"].extend(json.loads(args.additional_exchanges.read_bytes())["exchanges"])
    for exchange in captured["exchanges"]:
        normalized = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}", "{id}", exchange["path"])
        body = exchange["request"]
        selected_body = body.get("study", body) if isinstance(body, dict) else None
        variant = "direct_business" if isinstance(selected_body, dict) and "entity_info_id" in selected_body else "default"
        selected[exchange["method"], normalized, variant] = exchange
    examples = list(selected.values())
    for exchange in examples:
        stable_name = {"/api/v1/research/studies": "direct-study", "/api/v1/research/design-saves": "direct-design-save",
                       "/api/v1/research/studies/collection-requirements": "implementation-requirements",
                       "/api/v1/research/studies/collection-preview": "implementation-preview",
                       "/api/v1/research/studies/implement": "implementation"}.get(exchange["path"])
        body = exchange["request"]
        selected_body = body.get("study", body) if isinstance(body, dict) else None
        if stable_name and isinstance(selected_body, dict) and "entity_info_id" in selected_body:
            for part in ("request", "response"):
                (OUT / (stable_name + "." + part + ".json")).write_text(json.dumps(exchange[part], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "exchanges.json").write_text(json.dumps(examples, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "examples").mkdir(exist_ok=True)
    index = ["# 实际请求与响应", "", "外部天气、田间和业务授权为模拟；海豚、数据校验和计算镜像实际执行。UUID 为本次隔离环境身份。", "", "|操作|HTTP|Request|Response|", "|---|---|---|---|"]
    for number, exchange in enumerate(examples, 1):
        files = {}
        for part in ("request", "response"):
            if exchange[part] is not None:
                name = "examples/%02d-%s.json" % (number, part)
                (OUT / name).write_text(json.dumps(exchange[part], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                files[part] = "[%s](%s)" % (part, name)
        index.append("|%s %s|%s|%s|%s|" % (exchange["method"], re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}", "{id}", exchange["path"]), exchange["status"], files.get("request", "无"), files["response"]))
        # 不混淆 study_id/event_id/task_id；用规范中的准确路径匹配。
        for candidate, methods in sorted(specification["paths"].items(), key=lambda entry: entry[0].count("{")):
            pattern = re.sub(r"\{[^}]+\}", "[^/]+", candidate)
            if re.fullmatch(pattern, exchange["path"]):
                operation = methods.get(exchange["method"].lower())
                if operation is not None:
                    status = str(exchange["status"])
                    operation["responses"].setdefault(status, {"description": "实际工程验收响应"}).setdefault("content", {}).setdefault("application/json", {})["example"] = exchange["response"]
                    if exchange["request"] is not None and "requestBody" in operation:
                        operation["requestBody"]["content"]["application/json"]["example"] = exchange["request"]
                    break
    (OUT / "examples.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    (OUT / "openapi.json").write_text(json.dumps(specification, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 按仓库eol=lf规则归一，交付ZIP、工作区与全新检出保持同一字节摘要。
    for path in OUT.parent.rglob("*"):
        if path.is_file() and path.suffix in {".md", ".json", ".sql", ".sh"}:
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
            if path.suffix == ".md":
                path.write_text(path.read_text(encoding="utf-8").replace("应用", "实施"), encoding="utf-8", newline="\n")
    manifest = {"evidence_kind": "real_local_scheduler_with_simulated_external_boundaries", "new_mysql_tables": len(base.TABLES),
                "files": {path.relative_to(OUT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted(OUT.rglob("*")) if path.is_file() and path.name != "manifest.json"}}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    root_manifest = OUT.parent / "manifest.json"
    combined = json.loads(root_manifest.read_bytes())
    combined["loop_extension"] = {"new_mysql_tables": len(base.TABLES), "api": "loop/openapi.json", "text_encoding": "UTF-8 LF"}
    combined["files"] = {path.relative_to(OUT.parent).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in sorted(OUT.parent.rglob("*")) if path.is_file() and path != root_manifest}
    root_manifest.write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    archive = ROOT / "coding/collection-business-integration-20261127.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for path in sorted(OUT.parent.rglob("*")):
            if path.is_file():
                output.write(path, path.relative_to(OUT.parent).as_posix())
    print(json.dumps({"new_tables": len(base.TABLES), "examples": len(examples), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()
