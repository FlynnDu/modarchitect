# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:42
# @Author  : Codex
# @File    : test_extended_tabular_integration.py
"""新算法的模板资格、真实页面换法、四作物任务到独立预测验收。"""

from copy import deepcopy
import json
from pathlib import Path
from hashlib import sha256

import pytest

from components.extended_tabular.specs import SPECS
from modarchitect.catalog import catalog
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.model_center.component_packages import ComponentPackageManifest
from modarchitect.execution_contracts import execution_capability, validate_execution_profile
from modarchitect.persistence.study_template_method_store import bundled_template_methods
from modarchitect.research_methods import method_directory
from modarchitect.study_templates import templates
from test_four_crop_acceptance import CROPS, adopt_methods, collection_cycle, crop_gateway, organ_case, report
from test_design_api import live_design_api  # noqa: F401
from test_research_runtime import BASE, runtime_clients  # noqa: F401
from test_research_methods import DIRECTORY
from test_growth_research_catalog import confirm_template_collection
from test_milestone_acceptance import _profiles, _train_and_predict

ROOT = Path(__file__).parents[1]


def test_all_new_packages_match_accurate_contracts_and_images():
    """三十份交付清单、源码身份、状态端口与真实镜像登记逐项一致。"""
    root = ROOT / "components/extended_tabular"
    profiles = json.loads((root / "runtime-profiles.json").read_bytes())
    assert len(profiles) == 30
    for key, profile in profiles.items():
        code, revision = key.split("@")
        definition = catalog()[code, int(revision)].definition
        manifest = ComponentPackageManifest.model_validate_json((root / "manifests" / (code + ".json")).read_bytes())
        assert definition.implementation.source_sha256 == sha256((root / "component.py").read_bytes()).hexdigest()
        assert manifest.artifact.manifest_digest == profile["image"]
        assert profile["manifest_digest"] == "sha256:" + identity_sha256(manifest.model_dump(mode="json"))
        assert [p.model_dump(mode="json") for p in manifest.contract.inputs] == [p.model_dump(mode="json") for p in definition.inputs if p.code != "request"]
        assert [p.model_dump(mode="json") for p in manifest.contract.outputs] == [p.model_dump(mode="json") for p in definition.outputs]
        capability = execution_capability({"code": code, "revision": int(revision)})
        assert manifest.contract.execution == capability
        validate_execution_profile(key, capability, profiles)
        if capability.state_output:
            assert manifest.contract.request_schema == definition.configuration["research_model"]["request_schema"]


def test_new_scopes_keep_exact_templates_and_preexisting_relations():
    """当前模板获得全部表格方法，历史归档不被批量扩权。"""
    scopes = json.loads((ROOT / "modarchitect/contracts/study-template-extended-methods-v1.json").read_bytes())
    curated = json.loads((ROOT / "modarchitect/contracts/study-template-curated-scopes-v2.json").read_bytes())
    actual = bundled_template_methods()
    expected = {(code + "_training", 1) for code in SPECS}
    current = {(t["id"], t["sha256"]) for t in templates()}
    fixed = json.loads((ROOT / "modarchitect/contracts/study-template-fixed-sampling-v1.json").read_bytes())
    assert len(scopes) == 25 and len(expected) == 15
    for row in templates():
        if row["id"] in scopes and row["id"] not in curated:
            scope = scopes[row["id"]]
            assert scope["sha256"] == fixed.get(row["id"], {}).get("previous_sha256", row["sha256"])
            before = {(m["code"], m["revision"]) for m in scope["previous_methods"]}
            assert before <= set(actual[row["id"], row["sha256"]])
        methods = method_directory({}, allowed_scope=set(actual[row["id"], row["sha256"]])).items
        assert len(methods) == (21 if row["id"] in {"canopy-lai-proxy", "potato-canopy-tuber-bulking-curve"} else 19)
        assert expected <= {(m.component.code, m.component.revision) for m in methods}
    previous_current = (
        {(name, row["sha256"]) for name, row in scopes.items()}
        | {(name, row["sha256"]) for name, row in fixed.items()}
        | {(name, row["previous_sha256"]) for name, row in curated.items() if row.get("previous_sha256")}
    )
    assert all(not expected.intersection(methods) for key, methods in actual.items() if key not in current | previous_current)
    inventory = json.loads((ROOT / "coding/algorithm-component-inventory-20261126.json").read_bytes())
    assert all(catalog()[r["code"], r["revision"]].contract_sha256 == r["contract_sha256"] for r in inventory["entries"])


def test_every_current_template_selects_new_methods_without_changing_collection(runtime_clients):  # noqa: F811
    """375 个真实页面换法保留全部指标、来源、尺度和采集要求，并经后端检查。"""
    client, _ = runtime_clients
    methods = [m for m in client.get(DIRECTORY).json()["items"] if m["component"]["code"].removesuffix("_training") in SPECS]
    results = []
    for row in client.get(BASE + "/study-templates").json()["items"]:
        detail = client.get(BASE + "/study-templates/" + row["id"], params={"sha256": row["sha256"]}).raise_for_status().json()
        detail["definition"]["crop_code"] = detail["crop_policy"]["crops"][0]["crop_code"]
        before = deepcopy(detail["definition"])
        for candidate in adopt_methods(client, [detail], methods):
            assert "configuration_error" not in candidate, candidate
            definition = candidate["definition"]
            assert definition["variables"] == before["variables"]
            assert definition["collection_requirements"] == before["collection_requirements"]
            assert definition["evaluation"]["target_codes"] == before["evaluation"]["target_codes"]
            confirm_template_collection(client, definition)
            result = client.post("/designer/validate", json=definition).raise_for_status().json()
            assert result["check"]["valid"], result["check"]
            results.append({"template": row["id"], "method": candidate["method"], "status": "passed_contract_and_collection"})
    assert len(results) == 375
    report("extended-template-selection", {"results": results})


@pytest.mark.parametrize("crop", CROPS)
@pytest.mark.parametrize("algorithm", SPECS)
def test_every_new_algorithm_uses_each_crop_collection_chain(live_design_api, monkeypatch, tmp_path, crop, algorithm):  # noqa: F811
    """15 方法×4 作物从原始表单任务回执构表，经正式训练、存模型与独立应用。"""
    client, state = live_design_api
    crop_gateway(monkeypatch, state, crop)
    definition, table = organ_case(crop)
    proof = collection_cycle(client, monkeypatch, tmp_path, crop, definition, table, algorithm + "_training")
    report("extended-%s-%s" % (crop, algorithm), proof)


@pytest.mark.parametrize("template_id", [row["id"] for row in templates()])
def test_each_current_template_runs_all_new_algorithms(runtime_clients, template_id):  # noqa: F811
    """逐模板实际执行十五种方法，合法未来样本独立应用；配置作物矩阵由前一用例覆盖。"""
    client, _ = runtime_clients
    methods = [m for m in _profiles(client) if m["component"]["code"].removesuffix("_training") in SPECS]
    detail = client.get(BASE + "/study-templates/" + template_id).raise_for_status().json()
    detail["definition"]["crop_code"] = detail["crop_policy"]["crops"][0]["crop_code"]
    results = []
    for candidate in adopt_methods(client, [detail], methods):
        assert "configuration_error" not in candidate, candidate
        plan = candidate["definition"]
        confirm_template_collection(client, plan)
        results.append({"template_id": template_id, "method": candidate["method"],
                        **_train_and_predict(client, plan), "status": "passed_synthetic_execution"})
    assert len(results) == 15
    report("extended-execution-" + template_id, {"results": results})
