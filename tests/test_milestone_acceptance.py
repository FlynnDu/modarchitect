# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 22:20
# @Author  : Codex
# @File    : test_milestone_acceptance.py
"""以正式入口逐模板、方法和作物验收，输出可复查的工程矩阵。"""

from datetime import date, timedelta
import json
import math
import os
from pathlib import Path
from random import Random
import subprocess
from uuid import uuid4

import httpx
import pytest
from alembic import command
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from modarchitect.execution_contracts import execution_capability, reference_key
from modarchitect.catalog import catalog
from modarchitect.collection_catalog import crop_types
from modarchitect.persistence.migrate import migration_config
from modarchitect.persistence.schema import study_template_crops, study_template_methods
from modarchitect.persistence.study_template_crop_store import study_template_crop_scopes
from modarchitect.persistence.study_template_method_store import bundled_template_methods
from modarchitect.sample_datasets import target_sampling_kind
from test_growth_research_catalog import confirm_template_collection
from test_research_methods import DIRECTORY, ReviewedMethodRunner
from test_research_runtime import BASE, WRITE, calculate_next
from test_research_runtime import runtime_clients  # noqa: F401


ROOT = Path(__file__).resolve().parents[1]


def _report(name: str, content: dict) -> None:
    """仅在显式要求验收报告时落盘，不保存会话、凭据及临时数据库身份。"""
    output = os.getenv("MODARCHITECT_ACCEPTANCE_REPORT_DIR")
    if output:
        path = Path(output) / ("milestone-%s-20261125.json" % name)
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _checkpoint(item: dict) -> None:
    """显式验收时逐组合保存结果，长矩阵中断仍保留准确完成证据。"""
    output = os.getenv("MODARCHITECT_ACCEPTANCE_REPORT_DIR")
    if output:
        with Path(output, "template-method-checkpoints.jsonl").open("a", encoding="utf-8") as target:
            target.write(json.dumps(item, ensure_ascii=False) + "\n")


def _profiles(client) -> list[dict]:
    """登记本地真实算法的测试传输制品，明确与生产镜像验收分开。"""
    path = Path(os.environ["MODARCHITECT_RUNTIME_PROFILES"])
    profiles = json.loads(path.read_text(encoding="utf-8"))
    methods = client.get(DIRECTORY).raise_for_status().json()["items"]
    for method in methods:
        selection = method["component"]
        capability = execution_capability(selection)
        profiles[reference_key(selection)].update(
            state_output=capability.state_output,
            inference=reference_key(capability.inference.model_dump(mode="json")),
        )
    path.write_text(json.dumps(profiles), encoding="utf-8")
    return client.get(DIRECTORY).raise_for_status().json()["items"]


def _observations(plan: dict) -> dict:
    """生成足够独立、范围合法的合成输入，只用于证明算法与保存复用路径。"""
    for node in plan["composition"]["nodes"]:
        reference = node["component"]
        definition = catalog()[reference["code"], reference["revision"]].definition
        if definition.implementation.module == "components.sigmoid_curves.component":
            # 曲线的可辨识性需专门真值，随机无关的 X/Y 不是合法正例。
            from test_sigmoid_curves import observations

            table = observations(definition.configuration["call_kwargs"]["algorithm"])
            for row in table["rows"]:
                row["object"]["crop_code"] = plan["crop_code"]
            return {"columns": table["columns"], "rows": table["rows"]}
    raw = {code for recipe in plan["input_recipes"].values() if recipe["kind"] == "observations"
           for code in recipe["variable_codes"]}
    requirements = {row["variable_code"]: row for row in plan["collection_requirements"]}
    variables = {row["code"]: row for row in plan["variables"] if row["code"] in raw}
    targets = set(plan["evaluation"]["target_codes"])
    sampling_kind = target_sampling_kind(plan)
    columns = [{"code": code, "name": variable["name"], "unit": variable["unit"],
                "value_kind": requirements[code]["catalog_binding"]["value_nature"]}
               for code, variable in variables.items()]
    random = Random(20261125)
    rows = []
    for field in range(9):
        soil = {code: random.uniform(1, 3) for code in variables if code.startswith("soil_")}
        for step in range(16):
            values = {}
            for code, variable in variables.items():
                value = soil[code] if code in soil else random.uniform(1, 3)
                low, high = variable.get("minimum"), variable.get("maximum")
                if code.startswith("sentinel2_") or code == "canopy_cover":
                    value = 0.15 + value * 0.1
                if low is not None and high is not None:
                    value = low + (high - low) * random.uniform(0.2, 0.6)
                if code in targets:
                    value = 0.8 / (1 + math.exp(-(step - 4)))
                    value *= {"lai": 6, "agb_kg_ha": 1200, "tuber_dm_kg_ha": 1800}.get(code, 1)
                if low is not None:
                    value = max(value, low)
                if high is not None:
                    value = min(value, high)
                values[code] = value
            # 正例使用有明确 X→Y 关系的合成真值；随机 X 配日期目标不能要求所有优化器收敛。
            factors = [value / (1 + abs(value)) for code, value in values.items() if code not in targets]
            signal = sum(factors) / len(factors)
            for code in targets & variables.keys():
                variable = variables[code]
                low = variable.get("minimum") if variable.get("minimum") is not None else 0.0
                high = variable.get("maximum")
                span = high - low if high is not None else {"lai": 6, "agb_kg_ha": 1200, "tuber_dm_kg_ha": 1800}.get(code, 1)
                values[code] = low + span * (0.2 + 0.5 * signal)
            row = {"object": {"field_ref": "acceptance-field-%s" % field,
                              "crop_code": plan["crop_code"], "season_ref": "synthetic-season"},
                   "business_date": (date(2025, 6, 1) + timedelta(days=step)).isoformat(), "values": values}
            if sampling_kind in {"point", "plant", "quadrat"}:
                point = "acceptance-point-%s" % field
                row["sample"] = {"kind": sampling_kind, "point_ref": point, "variety_no": "synthetic-variety",
                                 "sample_ref": "synthetic-plant-%s" % field if sampling_kind == "plant" else point}
            rows.append(row)
    return {"columns": columns, "rows": rows}


def _train_and_predict(client, plan: dict) -> dict:
    """按保存、发布、预检、训练、评价、存模型和独立预测验证一组配置。"""
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": plan, "data_kind": "synthetic"}).raise_for_status().json()
    path = BASE + "/plans/" + saved["design_id"]
    client.post(path + "/publish", headers=WRITE,
                json={"expected_revision": saved["revision"]}).raise_for_status()
    reopened = client.get(path).raise_for_status().json()
    assert reopened["configuration"]["definition"] == plan
    observations = _observations(plan)
    checked = client.post(BASE + "/check-execution", headers=WRITE, json={
        "definition": plan, "observations": observations, "data_kind": "synthetic", "operation": "train",
    })
    assert checked.status_code == 200, checked.text
    checked = checked.json()
    assert checked["can_execute"], checked
    client.post(BASE + "/runs", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={
        "design_id": saved["design_id"], "expected_revision": saved["revision"],
        "observations": observations, "data_kind": "synthetic",
    }).raise_for_status()
    runner = ReviewedMethodRunner()
    completed, _ = calculate_next(client, runner)
    assert completed["status"] == "succeeded", completed
    result = completed["result_json"]
    assert result["metrics"] and all(metric["status"] == "evaluated" for metric in result["metrics"]), result
    model = client.post(BASE + "/models", headers=WRITE,
                        json={"run_id": completed["run_id"], "name": "里程碑合成验收"}).raise_for_status().json()
    inputs = set(reopened["inspection"]["prediction"]["input_codes"])
    assert inputs and inputs.isdisjoint(plan["evaluation"]["target_codes"])
    cutoff = max(value for value in result["pipeline"]["cutoffs"].values() if value)
    future = [row for row in observations["rows"] if row["business_date"] > cutoff]
    assert future
    prediction = {"columns": [column for column in observations["columns"] if column["code"] in inputs],
                  "rows": [{**row, "values": {code: value for code, value in row["values"].items() if code in inputs}}
                           for row in future[-9:]]}
    runner.calls.clear()
    client.post(BASE + "/predictions", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={
        "model_id": model["model_id"], "observations": prediction, "data_kind": "synthetic",
    }).raise_for_status()
    predicted, _ = calculate_next(client, runner)
    assert predicted["status"] == "succeeded", predicted
    assert runner.calls and not any(code.endswith("_training") for code in runner.calls)
    return {"save_publish": "passed", "preflight": "passed", "training_evaluation": "passed",
            "saved_model_prediction": "passed", "prediction_components": runner.calls,
            "execution_crop": plan["crop_code"],
            "training_rows": len(observations["rows"])}


def test_every_template_method_and_crop_uses_real_configuration_and_algorithms(runtime_clients):  # noqa: F811
    """全目录逐作物核对映射，逐方法采用页面真实转换并执行所有允许的合同组合。"""
    client, _ = runtime_clients
    methods = _profiles(client)
    records = client.get("/api/v1/model-center/components", params={"page_size": 100}).raise_for_status().json()["items"]
    listing = client.get(BASE + "/study-templates").raise_for_status().json()["items"]
    if selected := os.getenv("MODARCHITECT_ACCEPTANCE_TEMPLATE_IDS"):
        identifiers = json.loads(selected)
        assert identifiers and set(identifiers) <= {row["id"] for row in listing}
        listing = [row for row in listing if row["id"] in identifiers]
    details, scopes, crops = [], {}, {}
    for summary in listing:
        detail = client.get(BASE + "/study-templates/" + summary["id"],
                            params={"sha256": summary["sha256"]}).raise_for_status().json()
        details.append(detail)
        crops[detail["id"]] = [row["crop_code"] for row in detail["crop_policy"]["crops"]]
        scopes[detail["id"]] = client.get(DIRECTORY, params={
            "template_id": detail["id"], "template_sha256": detail["sha256"],
        }).raise_for_status().json()["allowed_methods"]
        detail["definition"]["crop_code"] = crops[detail["id"]][0]
    process = subprocess.run(["node", str(ROOT / "tests/milestone_methods.mjs")],
                             input=json.dumps({"templates": details, "methods": methods, "records": records}),
                             text=True, encoding="utf-8", capture_output=True, check=True, cwd=ROOT)
    candidates = json.loads(process.stdout)
    assert len(candidates) == len(listing) * len(methods)
    results, failures = [], []
    for candidate in candidates:
        identifier, method = candidate["template_id"], candidate["method"]
        item = {"template_id": identifier, "method": method, "crops": crops[identifier]}
        results.append(item)
        selection = next(entry["component"] for entry in methods if entry["component"]["code"] == method)
        allowed = selection in scopes[identifier]
        item["allowed_by_registry"] = allowed
        if "configuration_error" in candidate:
            item.update(status="blocked_by_contract", reason=candidate["configuration_error"])
            if "一个预测目标" not in item["reason"] and "最多支持" not in item["reason"]:
                failures.append(item)
            _checkpoint(item)
            continue
        plan = candidate["definition"]
        try:
            for crop in crops[identifier]:
                plan["crop_code"] = crop
                confirm_template_collection(client, plan)
                checked = client.post("/designer/validate", json=plan).raise_for_status().json()
                if allowed:
                    assert checked["check"]["valid"], checked["check"]
                else:
                    assert not checked["check"]["valid"], checked["check"]
                saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                                    json={"definition": plan, "data_kind": "synthetic"})
                if allowed:
                    assert saved.status_code == 200, saved.text
                else:
                    assert saved.status_code == 422 and "method" in saved.json()["detail"].lower(), saved.text
            item["crop_configuration_checks"] = len(crops[identifier])
            if not allowed:
                item.update(status="blocked_by_registry", reason=saved.json()["detail"])
                continue
            item.update(_train_and_predict(client, plan), status="passed_synthetic_execution")
        except (AssertionError, ValueError, RuntimeError, httpx.HTTPStatusError) as exc:
            item.update(status="failed", reason=str(exc))
            failures.append(item)
        finally:
            _checkpoint(item)
    _report("template-matrix", {"evidence_kind": "synthetic_engineering_acceptance",
                                "template_count": len(listing), "method_count": len(methods), "results": results})
    assert not failures, json.dumps(failures, ensure_ascii=False, indent=2)


def test_every_crop_selectable_indicator_resolves_to_its_exact_form_and_source(runtime_clients):  # noqa: F811
    """审查全部作物可选集，缺字段和未审核映射明确登记，不能冒充执行资格。"""
    client, _ = runtime_clients
    inputs = client.get("/api/v1/model-center/research-inputs").raise_for_status().json()["items"]
    entries = {row["key"]: row for row in inputs}
    results = []
    for crop in crop_types()["items"]:
        code = crop["crop_code"]
        offered = client.get("/api/v1/model-center/crop-types/" + code + "/collection-indicators").raise_for_status().json()
        keys = offered["selectable_keys"]
        assert keys and len(keys) == len(set(keys))
        forms = client.get("/api/v1/model-center/collection-items", params={"crop_code": code}).raise_for_status().json()["items"]
        form_fields = {(form["item_code"], form["item_version"], field["field_code"]): field
                       for form in forms for field in form["indicators"]}
        mappings = []
        for key in keys:
            entry = entries[key]
            assert entry["selectable"] and entry["category"] in {"manual", "third_party"}
            selectors = {field: definition["enum"][0] for field, definition in entry["source"]["selection_schema"].get("properties", {}).items()
                         if definition.get("enum")}
            payload = {"crop_code": code, "indicators": [{"key": key, "selectors": selectors}]}
            resolved = client.post("/api/v1/model-center/collection-items/resolve", json=payload).raise_for_status().json()
            assert not resolved["unresolved"], (code, key, resolved)
            matched = [(item, indicator) for category in resolved["categories"] for item in category["items"]
                       for indicator in item["indicators"]]
            assert len(matched) == 1, (code, key, resolved)
            item, indicator = matched[0]
            assert indicator["unit"] == entry["variable"]["unit"]
            assert indicator["unit_kind"] == entry["unit_kind"]
            assert indicator["source_binding"]["contract_sha256"] == entry["source"]["binding"]["contract_sha256"]
            assert item.get("crop_code") in {None, code}
            assert item["is_automatic"] == (entry["category"] == "third_party")
            if indicator.get("field_code"):
                field = form_fields[item["item_code"], item["item_version"], indicator["field_code"]]
                assert field["unit_code"] == indicator["unit"]
                assert indicator["unit_kind"] in field["observation_scales"]
                assert key in {standard["key"] for standard in field["standards"]}
            else:
                raise AssertionError("Selectable indicator %s for %s has no physical form field" % (key, code))
            mappings.append({"key": key, "item_code": item["item_code"], "form_code": item["form_code"],
                             "form_version": item["form_version"], "field_code": indicator.get("field_code"),
                             "unit_kind": indicator["unit_kind"], "planning_status": indicator["planning_status"],
                             "source_channel_available": indicator["source_channel_available"]})
        results.append({"crop_code": code, "selectable_count": len(keys), "mappings": mappings})
    _report("crop-form-matrix", {"crop_count": len(results), "results": results})


def test_incremental_template_migrations_preserve_exact_historical_scopes():
    """在专用空库验证增量升级、回退及再次升级，不改用户方案或其他测试库。"""
    url = os.getenv("MODARCHITECT_TEST_MIGRATION_DATABASE_URL")
    if not url:
        pytest.skip("Requires a dedicated empty milestone migration database")
    if not (make_url(url).database or "").startswith("milestone_upgrade_"):
        raise ValueError("Migration acceptance requires a dedicated milestone_upgrade_ database")
    engine = create_engine(url, hide_parameters=True)

    def migrate(revision, *, downgrade=False):
        """每次迁移使用独立显式事务，禁止复用读事务造成假回退。"""
        with engine.begin() as connection:
            config = migration_config()
            config.attributes["connection"] = connection
            (command.downgrade if downgrade else command.upgrade)(config, revision)

    def rows():
        """同时读取准确模板的两张关系表，逐行比较历史身份。"""
        with engine.connect() as connection:
            numbered = connection.scalar(text("SELECT to_regclass('public.platform_codes') IS NOT NULL"))
            return tuple(set(connection.execute(select(table)) if numbered else
                             connection.execute(text(f"SELECT * FROM {table.name}")))
                         for table in (study_template_crops, study_template_methods))

    try:
        migrate("0019")
        before = rows()
        migrate("head")
        after = rows()
        assert before[0] <= after[0]
        removed = before[1] - after[1]
        assert removed and all(row[2:] == ("historical_logistic_training", 1) for row in removed)
        expected_crops = {(name, checksum, crop) for (name, checksum), crops in study_template_crop_scopes().items()
                          for crop in crops}
        expected_methods = {(name, checksum, method, revision)
                            for (name, checksum), methods in bundled_template_methods().items()
                            for method, revision in methods}
        assert after == (expected_crops, expected_methods)
        migrate("0019", downgrade=True)
        assert rows() == before
        migrate("head")
        assert rows() == after
        _report("migrations", {"from_revision": "0019", "to_revision": "0027", "status": "passed",
                               "historical_crop_links": len(before[0]), "historical_method_links": len(before[1]),
                               "current_crop_links": len(after[0]), "current_method_links": len(after[1]),
                               "withdrawn_date_only_methods": len(removed),
                               "downgrade_reupgrade": "passed"})
    finally:
        engine.dispose()
