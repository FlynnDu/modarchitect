# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 19:17
# @Author  : Codex
# @File    : test_sigmoid_integration.py
"""从准确目录、模板范围和真实页面替换入口验收新增曲线的完整研究链。"""

import json
from pathlib import Path
import subprocess
from hashlib import sha256

import pytest

from modarchitect.catalog import catalog
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.model_center.component_packages import ComponentPackageManifest
from modarchitect.execution_contracts import execution_capability, validate_execution_profile
from modarchitect.persistence.study_template_method_store import bundled_template_methods
from modarchitect.persistence.study_template_crop_store import study_template_crop_scopes
from modarchitect.study_templates import _current_template_rows, _featured_template_keys, check_study_methods, check_template_adoption, template, template_view, templates
from test_growth_research_catalog import confirm_template_collection
from test_milestone_acceptance import _train_and_predict
from test_research_methods import DIRECTORY
from test_research_runtime import BASE
from test_research_runtime import runtime_clients  # noqa: F401


ROOT = Path(__file__).parents[1]
CURVES = {("gompertz_curve_training", 1), ("richards_curve_training", 1)}


def test_new_curves_preserve_historical_components_and_all_template_boundaries():
    """新方法只增加两条已审查关系，全部历史合同和其他模板范围保持。"""
    before = json.loads((ROOT / "coding/algorithm-component-inventory-20261126.json").read_bytes())
    for row in before["entries"]:
        assert catalog()[row["code"], row["revision"]].contract_sha256 == row["contract_sha256"]
    scopes = bundled_template_methods()
    checked = []
    for row in templates():
        actual = CURVES & set(scopes.get((row["id"], row["sha256"]), ()))
        assert actual == (CURVES if row["id"] in {"canopy-lai-proxy", "potato-canopy-tuber-bulking-curve"} else set())
        checked.append(row["id"])
    assert len(checked) == 24


def test_packaged_curves_match_catalog_ports_and_accurate_deployment_profiles():
    """交付包、源码摘要和运行登记绑定同一合同，预测组件不接受拟合参数。"""
    root = ROOT / "components/sigmoid_curves"
    profiles = json.loads((root / "runtime-profiles.json").read_bytes())
    source = sha256((root / "component.py").read_bytes()).hexdigest()
    assert len(profiles) == 4
    for key, profile in profiles.items():
        code, revision = key.split("@")
        definition = catalog()[code, int(revision)].definition
        manifest = ComponentPackageManifest.model_validate_json((root / "manifests" / (code + ".json")).read_bytes())
        assert definition.implementation.source_sha256 == source
        assert profile["image"] == manifest.artifact.manifest_digest
        assert profile["manifest_digest"] == "sha256:" + identity_sha256(manifest.model_dump(mode="json"))
        assert [port.model_dump(mode="json") for port in manifest.contract.inputs] == [
            port.model_dump(mode="json") for port in definition.inputs if port.code != "request"]
        assert [port.model_dump(mode="json") for port in manifest.contract.outputs] == [
            port.model_dump(mode="json") for port in definition.outputs]
        cap = execution_capability({"code": code, "revision": int(revision)})
        assert manifest.contract.execution == cap
        validate_execution_profile(key, cap, profiles)
        if cap.state_output:
            assert manifest.contract.request_schema == definition.configuration["research_model"]["request_schema"]
        else:
            assert manifest.contract.request_schema == {"type": "object", "properties": {}, "additionalProperties": False}


def test_point_template_revision_preserves_exact_history_and_adoption_limits():
    """尺度变更必须创建新模板，旧方案保留来源及方法范围，不能借归档越过限制。"""
    [old] = json.loads((ROOT / "modarchitect/contracts/study-templates-archive-v5.json").read_bytes())
    current = template("canopy-lai-proxy")
    assert current["revision"] == 3 and template(old["id"], old["sha256"]) == old
    assert {rule["unit_kind"] for rule in old["definition"]["collection_requirements"]} == {"field_season"}
    assert {rule["catalog_binding"]["definition_version"] for rule in current["definition"]["collection_requirements"]} == {"1.1.0"}
    scopes = study_template_crop_scopes()
    assert scopes[old["id"], old["sha256"]] == ("maize", "potato", "sugarbeet")
    assert scopes[current["id"], current["sha256"]] == ("maize", "sugarbeet")
    current_keys = {(row["id"], row["sha256"]) for row in _current_template_rows()}
    assert _featured_template_keys() - current_keys <= scopes.keys() & bundled_template_methods().keys()
    previous = template_view(old, include_definition=True, for_adoption=True)["definition"]
    check_template_adoption(previous, previous)
    with pytest.raises(ValueError, match="no longer available"):
        check_template_adoption(previous)
    previous["composition"]["nodes"][0]["component"] = {"code": "gompertz_curve_training", "revision": 1}
    with pytest.raises(ValueError, match="does not allow method"):
        check_study_methods(previous, None)


def test_both_curves_use_real_editor_collection_training_and_saved_prediction(runtime_clients):  # noqa: F811
    """页面只按合同换方法，经过正式采集归组、发布、拟合、评价及保存后推理。"""
    client, _ = runtime_clients
    detail = client.get(BASE + "/study-templates/canopy-lai-proxy").raise_for_status().json()
    plan = detail["definition"]
    crops = [row["crop_code"] for row in detail["crop_policy"]["crops"]]
    plan["crop_code"] = crops[0]
    methods = client.get(DIRECTORY, params={"template_id": detail["id"], "template_sha256": detail["sha256"]}).raise_for_status().json()
    methods = [item for item in methods["items"] if (item["component"]["code"], item["component"]["revision"]) in CURVES]
    assert len(methods) == 2 and all(item["execution"] == "available" for item in methods)
    records = client.get("/api/v1/model-center/components", params={"page_size": 100}).raise_for_status().json()["items"]
    converted = subprocess.run(["node", str(ROOT / "tests/milestone_methods.mjs")],
        input=json.dumps({"templates": [detail], "methods": methods, "records": records}),
        text=True, encoding="utf-8", capture_output=True, check=True, cwd=ROOT)
    for candidate in json.loads(converted.stdout):
        assert "configuration_error" not in candidate, candidate
        definition = candidate["definition"]
        for crop in crops:
            definition["crop_code"] = crop
            confirm_template_collection(client, definition)
            assert {rule["unit_kind"] for rule in definition["collection_requirements"]} == {"point"}
            check = client.post("/designer/validate", json=definition).raise_for_status().json()
            assert check["check"]["valid"], check
        _train_and_predict(client, definition)
