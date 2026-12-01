# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 01:22
# @Author  : Codex
# @File    : export_package.py
"""从当前已安装合同生成业务示例包，离线核对摘要和全部相对文档链接。"""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
from urllib.parse import unquote, urlsplit
import zipfile


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/business-integration-v0.5.23"
EXAMPLES = OUT / "examples"
ARCHIVE = ROOT / "docs/business-integration-upgrade-v0.5.23-20261202.zip"
LINK = re.compile(r"\]\(([^\s)]+)(?:\s+\"[^\"]*\")?\)")


def dump(path: Path, value: object) -> None:
    """写入可复核UTF-8 JSON，不包含服务凭据或真实企业数据。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def local_target(name: str, reference: str) -> str | None:
    """解析文档相对目标，锚点不作为独立文件。"""
    link = urlsplit(reference.strip("<>"))
    if link.scheme or link.netloc or not link.path:
        return None
    return posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(link.path)))


def verify_entries(entries: dict[str, bytes]) -> int:
    """验证包内每份Markdown的所有相对文件链接真实存在。"""
    checked = 0
    for name, content in entries.items():
        if not name.endswith(".md"):
            continue
        for match in LINK.finditer(content.decode("utf-8")):
            target = local_target(name, match.group(1))
            if target is not None:
                if target not in entries:
                    raise ValueError("Missing package document link: %s -> %s" % (name, target))
                checked += 1
    return checked


def verify_package(path: Path) -> dict:
    """无需数据库或安装平台即可验证已经生成的交付包。"""
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate package members")
        entries = {name: archive.read(name) for name in names}
    manifest = json.loads(entries["MANIFEST.json"])
    if set(entries) - {"MANIFEST.json"} != set(manifest["files"]):
        raise ValueError("Manifest membership mismatch")
    for name, expected in manifest["files"].items():
        if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
            raise ValueError("Unsafe archive member")
        if hashlib.sha256(entries[name]).hexdigest() != expected:
            raise ValueError("Package checksum mismatch: %s" % name)
    return {"files": len(entries), "relative_links": verify_entries(entries),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


def generate() -> None:
    """复用领域模型与只读检查生成当前样例，不创建企业资源或运行。"""
    sys.path.insert(0, str(ROOT))
    from pydantic import ValidationError
    from modarchitect.api import create_app
    from modarchitect.application_routes import DirectApplyResearch
    from modarchitect.business_workspace import BusinessLogin
    from modarchitect.collection_catalog import plan_selection
    from modarchitect.collection_groups import CollectionGroupSubmission
    from modarchitect.collection_tasks import DateTaskObservation
    from modarchitect.contracts.research.business_context import DirectStudyStart
    from modarchitect.contracts.research.collection_settings import PlannedCollectionItem
    from modarchitect.contracts.research.design_saves import DesignSave
    from modarchitect.contracts.research.drafts import draft_file, import_draft
    from modarchitect.contracts.research.plans import ResearchPlan
    from modarchitect.inspection import inspect_definition
    from modarchitect.runtime.contracts import ModelRequest, PredictionRequest
    from modarchitect.runtime.dataset_routes import CreateDataset
    from modarchitect.studies import StudyExecution
    from modarchitect.study_templates import template, template_view
    from modarchitect.validation import check_definition

    actual_version = version("modarchitect")
    if actual_version != "0.5.23":
        raise ValueError("Install the exact 0.5.23 package before exporting")
    spec = create_app(api_key="documentation-only-unused-key").openapi()
    assert spec["info"]["version"] == actual_version
    dump(OUT / "openapi.json", spec)
    plan = deepcopy(template_view(template("soil-weather-lai"), include_definition=True)["definition"])
    plan["crop_code"] = "maize"
    plan["collection_timing"] = {"version": "2.0"}
    plan["observation_windows"] = [{"start_month_day": "04-01", "end_month_day": "09-30"}]
    selection = plan_selection(plan)
    keys = {item.key for item in selection.indicators}
    qualified = json.loads((ROOT / "modarchitect/contracts/collection-execution-qualification-v1.json").read_bytes())["mappings"]
    identities = sorted({(item["item_code"], item["item_version"]) for item in qualified
                         if item["catalog_key"] in keys and (item["item_code"] == "manual_obs_maize" or item["item_code"].startswith("third_party_"))})
    assert len(identities) == 3
    plan["collection_plan"] = [{"item_code": code, "item_version": revision, "enabled": True,
        **({"interval_days": 3, "local_time": None, "assignment": "specified_collector",
            "collector_ref": "example-collector", "completion_window": {"duration_days": 3}}
           if code == "manual_obs_maize" else {})} for code, revision in identities]
    ResearchPlan.model_validate(plan)
    checked = check_definition(plan)
    assert checked["valid"], checked["issues"]
    configuration = draft_file(plan)
    assert import_draft(configuration)["definition"] == plan
    save = {"configuration": configuration, "provider_name": "example-business", "company_id": 17, "version_name": "采集窗口示例"}
    DesignSave.model_validate(save)
    study = {"name": "示例地块研究（替换为真实资料）", "provider_name": "example-business", "company_id": 17,
        "site_id": 101, "entity_id": 201, "entity_info_id": 301,
        "design_id": "11111111-1111-4111-8111-111111111111", "design_version_id": "22222222-2222-4222-8222-222222222222",
        "crop_variety_no": "REPLACE-WITH-ACTUAL-VARIETY", "sowing_date": "2026-04-01", "harvest_date": "2026-09-30",
        "geometry": {"type": "Polygon", "coordinates": [[[116, 39], [116.01, 39], [116.01, 39.01], [116, 39.01], [116, 39]]]},
        "sampling_points": [{"point_ref": "P01", "name": "示例点一", "geometry": {"type": "Point", "coordinates": [116.003, 39.003]}}],
        "collection_locations": [{"item_code": code, "item_version": revision, "point_refs": ["P01"] if code == "manual_obs_maize" else [],
            **({"collectors": [{"point_ref": "P01", "collector_ref": "example-collector"}]} if code == "manual_obs_maize" else {})}
            for code, revision in identities]}
    DirectStudyStart.model_validate(study)
    preview = {"study": study, "collection": {"auto_train": False, "bindings": [{"rule_code": "replace_from_requirements",
        "field_ref": "replace_from_requirements", "point_ref": "P01", "variety_no": study["crop_variety_no"], "collector_ref": "example-collector"}]}}
    DirectApplyResearch.model_validate(preview)
    implement = {**preview, "preview_sha256": "0" * 64}
    DirectApplyResearch.model_validate(implement)
    observation = {"record_ref": "example-observation-001", "observed_on": "2026-11-12",
                   "measurements": {"lai_point": {"value": 2.3, "unit": "m2_m2"}}}
    DateTaskObservation.model_validate(observation)
    group = {"event_ids": ["33333333-3333-4333-8333-333333333333"], "entry_format": "indicator_results_v1", "observations": [observation]}
    CollectionGroupSubmission.model_validate(group)
    dataset = {"source_snapshot_ids": [], "use_collection_tasks": True, "through_date": "2026-09-30"}
    run = {"dataset_snapshot_id": "44444444-4444-4444-8444-444444444444", "operation": "train", "include_training_diagnostics": True}
    model = {"run_id": "55555555-5555-4555-8555-555555555555", "name": "准确运行的示例模型"}
    prediction = {"model_id": "66666666-6666-4666-8666-666666666666", "dataset_snapshot_id": "77777777-7777-4777-8777-777777777777"}
    login = {"provider_name": "example-business", "company_id": 17}
    for contract, payload in [(CreateDataset, dataset), (StudyExecution, run), (ModelRequest, model), (BusinessLogin, login), (PredictionRequest, prediction)]:
        contract.model_validate(payload)
    payloads = {"definition.json": plan, "configuration.json": configuration, "design-save.request.json": save,
        "resolve.request.json": selection.model_dump(mode="json"), "publish.request.json": {"expected_revision": 1},
        "study.request.json": study, "preview.request.json": preview, "implement.request.json": implement,
        "group-submission.request.json": group, "dataset.request.json": dataset, "run.request.json": run,
        "model.request.json": model, "business-session.request.json": login, "prediction.request.json": prediction,
        "inspection.local-response.json": inspect_definition(plan).model_dump(mode="json")}
    for name, value in payloads.items():
        dump(EXAMPLES / name, value)
    manual = plan["collection_plan"][0]
    assert manual["item_code"] == "manual_obs_maize"
    accepted = []
    for duration in (None, 1, 3):
        item = PlannedCollectionItem.model_validate({**manual, "completion_window": {"duration_days": duration}})
        item.validate_fixed_schedule()
        accepted.append({"interval_days": 3, "duration_days": duration})
    negatives = []
    invalids = [("overlap", {"completion_window": {"duration_days": 4}}), ("missing_interval", {"interval_days": None}),
                ("event", {"interval_days": None, "frequency_mode": "event"}), ("inherit", {"interval_days": None, "frequency_mode": "inherit"}),
                ("string_interval", {"interval_days": "3"}), ("bool_interval", {"interval_days": True}),
                ("float_interval", {"interval_days": 3.0}), ("zero_interval", {"interval_days": 0}),
                ("large_interval", {"interval_days": 367}), ("float_duration", {"completion_window": {"duration_days": 2.0}})]
    for name, patch in invalids:
        invalid = {**manual, **patch}
        try:
            PlannedCollectionItem.model_validate(invalid).validate_fixed_schedule()
        except (ValidationError, ValueError):
            negatives.append({"case": name, "item": invalid, "expectation": "reject_new_write"})
        else:
            raise AssertionError("Invalid item accepted: %s" % name)
    for patch in ({"observed_on": "2026-11-12T09:00:00+08:00"}, {"observed_at": "2026-11-12T09:00:00+08:00"}, {"evidence_refs": []}):
        try:
            DateTaskObservation.model_validate({**observation, **patch})
        except ValidationError:
            pass
        else:
            raise AssertionError("Invalid date protocol accepted")
    dump(EXAMPLES / "negative-new-manual-items.json", negatives)
    operations = []
    for path, methods in spec["paths"].items():
        if path.startswith(("/api/v1/research/", "/api/v1/model-center/", "/api/v1/workspace/business-session")):
            for method, operation in methods.items():
                if method in {"get", "post", "put", "delete", "patch"}:
                    operations.append({"method": method.upper(), "path": path, "summary": operation.get("summary"),
                        "parameters": operation.get("parameters", []), "requestBody": operation.get("requestBody"), "responses": operation["responses"]})
    required = [("post", "/api/v1/research/definitions/inspect"), ("post", "/api/v1/research/design-saves"),
        ("post", "/api/v1/research/studies/collection-requirements"), ("post", "/api/v1/research/studies/collection-preview"),
        ("post", "/api/v1/research/studies/implement"), ("get", "/api/v1/model-center/research-methods"),
        ("post", "/api/v1/workspace/business-session")]
    required += [(method, "/api/v1/research/studies/{study_id}" + suffix) for method, suffix in [
        ("get", "/collection-calendar"), ("get", "/collection-calendar/{event_id}/form"),
        ("post", "/collection-calendar/{event_id}/submission"), ("get", "/collection-import/items"),
        ("get", "/collection-import/group-template"), ("post", "/collection-import/groups"),
        ("post", "/datasets"), ("post", "/runs"), ("post", "/models"), ("post", "/predictions"),
        ("get", "/plan"), ("get", "/runs/{run_id}/plan"), ("get", "/datasets/{dataset_id}"),
        ("get", "/collection-submissions/{submission_id}"), ("get", "/input-snapshots/{snapshot_id}/evidence")]]
    assert all(method in spec["paths"][path] for method, path in required)
    dump(OUT / "operations.json", operations)
    dump(OUT / "validation.json", {"generated_at": datetime.now(timezone.utc).isoformat(), "installed_version": actual_version,
        "openapi_paths": len(spec["paths"]), "openapi_operations": sum(method in {"get", "post", "put", "delete", "patch"} for row in spec["paths"].values() for method in row),
        "json_examples": len(payloads) + 1, "documented_changed_operations_verified": len(required),
        "valid_manual_boundaries": accepted, "rejected_new_manual_items": len(negatives), "rejected_date_shapes": 3,
        "configuration_check": "passed", "configuration_roundtrip": "unchanged", "pydantic_request_validation": "passed",
        "provenance": "Public template and installed 0.5.23 contracts; inspection is a local pure-function response, not production HTTP.",
        "limits": ["No database, catalog SQL resolution, real business scope, frozen event window, ingestion, HTTP or DolphinScheduler was exercised by this exporter.",
                   "Replace UUIDs, preview hash, actual variety, fields, rules, people and selected form measurements from the preceding real API responses.",
                   "OpenAPI compatibility unions do not replace write-time domain validation or date_results_v1 frozen-task enforcement."]})
    package()


def package() -> None:
    """仅收当前验证文件，完整校验相对链接，不嵌套历史交付包。"""
    selected = {Path("docs/business-integration-upgrade-v0.5.23.md"),
        Path("docs/manual-collection-completion-window-20261201.md"), Path("docs/collection-entry-and-item-import.md"),
        Path("docs/calculation-method-presentations.md"), Path("docs/collection-integration/mysql-schema.sql"),
        Path("docs/collection-integration/mysql-dictionary.md"), Path("docs/collection-integration/upgrade-observed-on-20261201.sql"),
        Path("docs/collection-integration/API.md"), Path("docs/collection-integration/loop/excel-backfill.md")}
    selected.update(path.relative_to(ROOT) for path in OUT.rglob("*") if path.is_file() and "__pycache__" not in path.parts)
    entries = {path.as_posix(): (ROOT / path).read_bytes() for path in sorted(selected)}
    external_links = []
    for name in list(entries):
        if not name.endswith(".md"):
            continue

        def replacement(match):
            """包外资料改为明确未收录说明，不造可能未公开的tag链接。"""
            target = local_target(name, match.group(1))
            if target is None or target in entries:
                return match.group(0)
            if not (ROOT / target).is_file():
                raise ValueError("Missing source document link: %s -> %s" % (name, target))
            external_links.append({"document": name, "source": match.group(1), "repository_path": target})
            return "]（包外参考：`%s`，未随包收录，请从对应项目文档查阅）" % target

        entries[name] = LINK.sub(replacement, entries[name].decode("utf-8")).encode("utf-8")
    entries["START-HERE.md"] = ("# v0.5.23 业务集成包\n\n打开[总指南](docs/business-integration-upgrade-v0.5.23.md)。\n\n"
        "本包只收当前合同、示例和相关说明，无旧ZIP嵌套。未收录资料均明确标为包外参考，不能误作可点击包内文件。"
        "除这些文档链接转换，包内源码/示例保持原字节。安装/生产状态按发布验收，不以包生成时刻代替。\n\n"
        "采集业务镜像：[新建DDL](docs/collection-integration/mysql-schema.sql)、"
        "[存量日期升级SQL](docs/collection-integration/upgrade-observed-on-20261201.sql)、"
        "[字段词典](docs/collection-integration/mysql-dictionary.md)。"
        "协议说明：[采集API](docs/collection-integration/API.md)、"
        "[按项Excel补录](docs/collection-integration/loop/excel-backfill.md)。"
        "旧验收记录及旧响应不随本包重发，SQL参考文件不表示已在业务数据库执行。\n\n"
        "离线核验：`python docs/business-integration-v0.5.23/export_package.py --verify-package 本包路径`。\n").encode("utf-8")
    checked = verify_entries(entries)
    manifest = {"target_version": "0.5.23", "relative_links_verified": checked, "unbundled_document_references": external_links,
                "files": {name: hashlib.sha256(content).hexdigest() for name, content in entries.items()}}
    entries["MANIFEST.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with zipfile.ZipFile(ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(entries.items()):
            archive.writestr(name, content)
    print(json.dumps(verify_package(ARCHIVE), ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-package", type=Path)
    args = parser.parse_args()
    if args.verify_package:
        print(json.dumps(verify_package(args.verify_package), ensure_ascii=False))
    else:
        generate()
