# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 14:15
# @Author  : Codex
# @File    : test_collection_loop_documentation.py
"""交付包协议与字节摘要检查，防止文档落后于实际接口。"""

import hashlib
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urlsplit
import zipfile

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
import pytest

ROOT = Path(__file__).parents[1]
DIRECTORY = ROOT / "docs/collection-integration"


def test_declared_validation_response_matches_real_request_error():
    """真实请求校验错误符合线上声明，不沿用框架未实际返回的数组格式。"""
    from modarchitect.api import create_app

    app = create_app(api_key="schema-test-key", authentication_mode="api_key")
    schema = app.openapi()["paths"]["/api/v1/model-center/components"]["get"]["responses"]["422"]["content"]["application/json"]["schema"]
    with TestClient(app) as client:
        for path, method, payload in [
            ("/api/v1/model-center/components", "get", {"params": {"page": 0}}),
            ("/designer/validate", "post", {"json": []}),
        ]:
            response = client.request(method, path, headers={"X-Modarchitect-Api-Key": "schema-test-key"}, **payload)
            assert response.status_code == 422
            assert isinstance(response.json()["detail"], str)
            Draft202012Validator({**schema, "components": app.openapi()["components"]}).validate(response.json())


def test_loop_documentation_matches_current_requests_and_complete_archive():
    """历史请求仍通过当前兼容规范，目录新摘要与归档原摘要分别准确。"""
    from modarchitect.api import app

    current = app.openapi()
    published = json.loads((DIRECTORY / "loop/openapi.json").read_bytes())
    exchanges = json.loads((DIRECTORY / "loop/exchanges.json").read_bytes())
    request_count = 0
    for exchange in exchanges:
        route = next(path for path in sorted(published["paths"], key=lambda path: path.count("{"))
                     if exchange["method"].lower() in published["paths"][path]
                     and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", path), exchange["path"]))
        operation = published["paths"][route][exchange["method"].lower()]
        assert str(exchange["status"]) in operation["responses"]
        if exchange["request"] is not None:
            schema = operation["requestBody"]["content"]["application/json"]["schema"]
            Draft202012Validator({**schema, "components": published["components"]}).validate(exchange["request"])
            current_operation = current["paths"][route][exchange["method"].lower()]
            current_schema = current_operation["requestBody"]["content"]["application/json"]["schema"]
            Draft202012Validator({**current_schema, "components": current["components"]},
                                 format_checker=FormatChecker()).validate(exchange["request"])
            request_count += 1
    assert request_count == 9
    for directory in (DIRECTORY / "loop", DIRECTORY):
        manifest = json.loads((directory / "manifest.json").read_bytes())
        assert manifest["current_contract_release"] == "0.5.23"
        assert manifest["contract_version"] == "0.5.19"
        for name, digest in manifest["files"].items():
            assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest
        for evidence in manifest["historical_acceptance"]["records"]:
            original = (directory / evidence["path"]).read_bytes()
            assert hashlib.sha256(original).hexdigest() == evidence["sha256"]
            assert json.loads(original)["accepted_at"] == evidence["accepted_at"]
            assert evidence["accepted_at"].startswith("2026-11-27T")
    assert "upgrade-observed-on-20261201.sql" in manifest["files"]
    historical_archive = ROOT / "coding/collection-business-integration-20261127.zip"
    assert hashlib.sha256(historical_archive.read_bytes()).hexdigest() == "24b263d1b0cf0aeff85c5dca0086f52731b5069da6749468451fee07917c6419"
    with zipfile.ZipFile(historical_archive) as archive:
        historical_manifest = json.loads(archive.read("manifest.json"))
        assert set(archive.namelist()) == set(historical_manifest["files"]) | {"manifest.json"}
        assert historical_manifest["accepted_at"].startswith("2026-11-27T")
        assert "current_contract_release" not in historical_manifest
        for name, digest in historical_manifest["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        for name in ("acceptance.json", "loop/acceptance.json"):
            assert archive.read(name) == (DIRECTORY / name).read_bytes()


def test_current_integration_archive_has_exact_contracts_and_valid_requests():
    """新版包含当前日期协议材料及完整规范，正反例不借历史归档放宽。"""
    from modarchitect.api import app
    from modarchitect.collection_tasks import DateTaskObservation
    from modarchitect.contracts.research.collection_settings import PlannedCollectionItem
    from modarchitect.contracts.research.drafts import import_draft
    from modarchitect.validation import check_definition

    with zipfile.ZipFile(ROOT / "docs/business-integration-upgrade-v0.5.23-20261202.zip") as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(entries["MANIFEST.json"])
    assert manifest["target_version"] == "0.5.23"
    assert set(entries) == set(manifest["files"]) | {"MANIFEST.json"}
    for name, digest in manifest["files"].items():
        assert hashlib.sha256(entries[name]).hexdigest() == digest
    assert not any(name.endswith(".zip") or name.endswith("/acceptance.json") for name in entries)
    for name in ("mysql-schema.sql", "mysql-dictionary.md", "upgrade-observed-on-20261201.sql", "API.md", "loop/excel-backfill.md"):
        path = "docs/collection-integration/" + name
        assert path in entries
        if name.endswith(".sql"):
            assert entries[path] == (DIRECTORY / name).read_bytes()
    assert b"date_results_v1" in entries["docs/collection-integration/API.md"]
    for name, content in entries.items():
        if not name.endswith(".md"):
            continue
        for reference in re.findall(r"\]\(([^\s)]+)(?:\s+\"[^\"]*\")?\)", content.decode("utf-8")):
            link = urlsplit(reference.strip("<>"))
            if not link.scheme and not link.netloc and link.path:
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(link.path)))
                assert target in entries, (name, target)
    prefix = "docs/business-integration-v0.5.23/"
    published = json.loads(entries[prefix + "openapi.json"])
    current = app.openapi()
    assert published["info"]["version"] == current["info"]["version"] == "0.5.23"
    assert published["components"]["schemas"] == current["components"]["schemas"]
    assert set(published["paths"]) == set(current["paths"])
    requests = {
        "business-session": "/api/v1/workspace/business-session",
        "design-save": "/api/v1/research/design-saves",
        "resolve": "/api/v1/model-center/collection-items/resolve",
        "publish": "/api/v1/research/design-drafts/{design_id}/publish",
        "study": "/api/v1/research/studies/collection-requirements",
        "preview": "/api/v1/research/studies/collection-preview",
        "implement": "/api/v1/research/studies/implement",
        "group-submission": "/api/v1/research/studies/{study_id}/collection-calendar/{event_id}/submission",
        "dataset": "/api/v1/research/studies/{study_id}/datasets",
        "run": "/api/v1/research/studies/{study_id}/runs",
        "model": "/api/v1/research/studies/{study_id}/models",
        "prediction": "/api/v1/research/studies/{study_id}/predictions",
    }
    for name, path in requests.items():
        payload = json.loads(entries[prefix + "examples/" + name + ".request.json"])
        schema = current["paths"][path]["post"]["requestBody"]["content"]["application/json"]["schema"]
        Draft202012Validator({**schema, "components": current["components"]},
                             format_checker=FormatChecker()).validate(payload)
    plan = json.loads(entries[prefix + "examples/definition.json"])
    assert check_definition(plan)["valid"]
    assert import_draft(json.loads(entries[prefix + "examples/configuration.json"]))["definition"] == plan
    manual = next(item for item in plan["collection_plan"] if item["item_code"] == "manual_obs_maize")
    for duration in (None, 1, 3):
        PlannedCollectionItem.model_validate({**manual, "completion_window": {"duration_days": duration}}).validate_fixed_schedule()
    negatives = json.loads(entries[prefix + "examples/negative-new-manual-items.json"])
    assert len(negatives) == 10
    for case in negatives:
        with pytest.raises(ValueError):
            PlannedCollectionItem.model_validate(case["item"]).validate_fixed_schedule()
    observation = json.loads(entries[prefix + "examples/group-submission.request.json"])["observations"][0]
    DateTaskObservation.model_validate(observation)
    for patch in ({"observed_on": "2026-11-12T09:00:00+08:00"},
                  {"observed_at": "2026-11-12T09:00:00+08:00"}, {"evidence_refs": []}):
        with pytest.raises(ValueError):
            DateTaskObservation.model_validate({**observation, **patch})
