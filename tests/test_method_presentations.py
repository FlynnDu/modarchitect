# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 20:46
# @Author  : Codex
# @File    : test_method_presentations.py
"""验证原理图的安全合同、准确修订绑定和不影响研究执行的只读投影。"""

from copy import deepcopy
import json
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from modarchitect.api import create_app
from modarchitect.catalog import catalog
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.model_center.method_presentation import MethodPresentation, PRINCIPLE_NOTICE
from modarchitect.contracts.research.drafts import draft_file
from modarchitect.inspection import inspect_definition
from modarchitect import method_presentations
from modarchitect.research_methods import method_declarations, method_directory


ROOT = Path(__file__).parents[1]
REFERENCE = {"code": "multivariate_linear_training", "revision": 1}
HISTORICAL_DIGESTS = {
    ("multivariate_linear_training", 1): "1f9b0d9d4396d5ca2817df712a8dbb1f57efc31f73d9277b2a18914c1fe4c4d8",
    ("multivariate_linear_training", 2): "e84ad9d69ab610f5938203e881a0ded45117a24ad93f03f75640fcae6e926e3a",
    ("multivariate_linear_training", 3): "6c67c0a934b03e09f13b250506e4c11cc7ccbac9aa6bb7eff3bfa9244aa034cb",
    ("random_forest_training", 1): "6617b156b6433a0fd94428b7323483f796d824f704845fae33f0b54d5eb31c19",
    ("random_forest_training", 2): "a61697e1bbeda22ab9ea6b4415d50ff3398ff8169a3e0de8197f421303e0fe1a",
}


@pytest.fixture(autouse=True)
def clean_presentation_cache():
    """每例清理可选展示缓存，使坏资源替身不污染其它入口验收。"""
    method_presentations._available_presentations.cache_clear()
    yield
    method_presentations._available_presentations.cache_clear()


@pytest.fixture
def presentation_record():
    """最小合法数据只供合同正反例使用，不代替包中真实算法说明。"""
    diagram = {"alt": "输入样本经过计算得到预测的原理示意。", "marks": [
        {"type": "dot", "x": 12, "y": 70, "role": "sample"},
        {"type": "line", "points": [[20, 70], [80, 70]], "role": "input", "arrow": True},
        {"type": "box", "x": 80, "y": 40, "width": 80, "height": 40, "label": "计算方法", "role": "model"},
        {"type": "text", "x": 170, "y": 70, "text": "预测值", "role": "prediction"},
    ], "legend": [{"role": "sample", "label": "示意样本"}, {"role": "model", "label": "方法"}]}
    return {"components": [{"component": REFERENCE, "contract_sha256": HISTORICAL_DIGESTS[("multivariate_linear_training", 1)]}],
            "presentation": {"schema_version": "1.0", "kind": "method_principle", "code": "linear_principle", "revision": 1,
                             "title": "线性关系原理", "summary": "说明输入、拟合和预测的关系。", "notice": PRINCIPLE_NOTICE,
                             "steps": [{"code": code, "title": title, "description": "步骤含义由文字和示意共同说明。", "diagram": deepcopy(diagram)}
                                       for code, title in (("prepare", "准备资料"), ("fit", "拟合关系"), ("predict", "输出预测"))],
                             "boundaries": ["示意不代表农业效果或因果关系。"]}}


def install_resource(monkeypatch, tmp_path, rows) -> None:
    """仅替换展示文件位置，组件原合同、研究规则和 API 继续真实执行。"""
    (tmp_path / method_presentations.RESOURCE).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(method_presentations, "files", lambda package: tmp_path)
    method_presentations._available_presentations.cache_clear()


def test_all_safe_marks_preserve_numbers_text_and_fixed_notice(presentation_record):
    """标准点线框文字可往返，声明的示意性质不能由上传者更改。"""
    value = MethodPresentation.model_validate(presentation_record["presentation"])
    assert value.model_dump(mode="json") == presentation_record["presentation"]
    assert {mark.type for mark in value.steps[0].diagram.marks} == {"dot", "line", "box", "text"}


@pytest.mark.parametrize(("path", "value"), [
    (("schema_version",), "2.0"), (("kind",), "actual_training_result"), (("notice",), "训练已完成"),
    (("revision",), True), (("title",), " "), (("summary",), "x" * 801),
    (("steps", 1, "code"), "prepare"), (("steps", 0, "diagram", "legend", 1, "role"), "sample"),
    (("steps", 0, "diagram", "marks", 0, "type"), "svg"),
    (("steps", 0, "diagram", "marks", 0, "x"), -1), (("steps", 0, "diagram", "marks", 0, "y"), 141),
    (("steps", 0, "diagram", "marks", 0, "x"), "12"), (("steps", 0, "diagram", "marks", 0, "x"), True),
    (("steps", 0, "diagram", "marks", 0, "y"), float("nan")), (("steps", 0, "diagram", "marks", 0, "x"), float("inf")),
    (("steps", 0, "diagram", "marks", 1, "points"), [[1, 1]]),
    (("steps", 0, "diagram", "marks", 1, "points"), [[1, 1]] * 33),
    (("steps", 0, "diagram", "marks", 1, "points"), [[1, 1], [241, 1]]),
    (("steps", 0, "diagram", "marks", 1, "arrow"), "true"),
    (("steps", 0, "diagram", "marks", 2, "width"), 161),
    (("steps", 0, "diagram", "marks", 2, "height"), 101),
    (("steps", 0, "diagram", "marks", 2, "width"), 0),
    (("steps", 0, "diagram", "marks", 3, "text"), "<svg onload=alert(1)>"),
    (("steps", 0, "diagram", "marks", 3, "text"), "javascript:alert(1)"),
    (("steps", 0, "diagram", "marks", 3, "text"), "https://example.invalid/image.svg"),
    (("steps", 0, "diagram", "marks", 3, "onclick"), "alert(1)"),
    (("steps", 0, "diagram", "marks", 3, "text"), "x" * 121),
    (("boundaries",), []), (("outputs",), ["feature_importance"]),
])
def test_malformed_or_executable_presentations_are_rejected(presentation_record, path, value):
    """错误版本、越界、歧义身份及主动内容在严格合同入口被拒绝。"""
    content = deepcopy(presentation_record["presentation"])
    target = content
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        MethodPresentation.model_validate(content)


@pytest.mark.parametrize("size", [0, 2, 7])
def test_step_count_is_bounded(presentation_record, size):
    """步骤范围固定，防止无内容或无界图形进入页面。"""
    content = deepcopy(presentation_record["presentation"])
    content["steps"] = [{**content["steps"][0], "code": "step_%s" % index} for index in range(size)]
    with pytest.raises(ValidationError):
        MethodPresentation.model_validate(content)


def test_mark_count_is_bounded(presentation_record):
    """单图节点数限制在实际渲染预算内。"""
    content = deepcopy(presentation_record["presentation"])
    content["steps"][0]["diagram"]["marks"] = [content["steps"][0]["diagram"]["marks"][0]] * 81
    with pytest.raises(ValidationError):
        MethodPresentation.model_validate(content)


@pytest.mark.parametrize("failure", ["digest", "component", "duplicate_component", "duplicate_identity", "future_schema"])
def test_strict_package_rejects_bad_bindings_but_runtime_downgrades(presentation_record, monkeypatch, tmp_path, caplog, failure):
    """坏图必须使包验收失败，但当前研究说明退回原文字且不授予执行资格。"""
    rows = [deepcopy(presentation_record)]
    if failure == "digest":
        rows[0]["components"][0]["contract_sha256"] = "0" * 64
    elif failure == "component":
        rows[0]["components"][0]["component"] = {"code": "unknown_component", "revision": 1}
    elif failure == "duplicate_component":
        rows[0]["components"].append(deepcopy(rows[0]["components"][0]))
    elif failure == "duplicate_identity":
        rows.append(deepcopy(rows[0]))
    else:
        rows[0]["presentation"]["schema_version"] = "2.0"
    install_resource(monkeypatch, tmp_path, rows)
    with pytest.raises(ValueError):
        method_presentations.load_presentations()
    assert method_presentations.presentation_for(REFERENCE) is None
    assert "Method presentations unavailable" in caplog.text
    assert all(method.presentation is None and method.execution == "design_only" for method in method_directory({}).items)


def test_missing_resource_does_not_block_inspection(monkeypatch, tmp_path, caplog):
    """文件缺失不改变检查结果、冻结方案或组件摘要，历史仍按准确修订解释。"""
    plan = json.loads((ROOT / "modarchitect/web/designer/system-study.json").read_bytes())["definition"]
    original = deepcopy(plan)
    before = inspect_definition(plan).model_dump(mode="json")
    draft_before = draft_file(plan)
    monkeypatch.setattr(method_presentations, "files", lambda package: tmp_path)
    method_presentations._available_presentations.cache_clear()
    after = inspect_definition(plan).model_dump(mode="json")
    for node in before["nodes"]:
        node["presentation"] = None
    assert after == before and plan == original and draft_file(plan) == draft_before
    assert "Method presentations unavailable" in caplog.text
    assert {key: catalog()[key].contract_sha256 for key in HISTORICAL_DIGESTS} == HISTORICAL_DIGESTS


def test_installed_presentations_cover_exact_methods_without_changing_eligibility():
    """真实包覆盖当前与历史准确版本，展示不改变采用范围和原合同身份。"""
    declarations = method_declarations()
    registered = method_presentations.load_presentations()
    assert len(declarations) == len(registered) == 27
    assert set(registered) == set(declarations)
    assert len({(value.code, value.revision) for value in registered.values()}) == 23
    before = {key: (entry.contract_sha256, entry.available_for_new_design) for key, entry in catalog().items()}
    directory = method_directory({})
    assert directory.schema_version == "1.0" and len(directory.items) == 22
    for item in directory.items:
        assert item.presentation == registered[(item.component.code, item.component.revision)]
        assert item.execution == "design_only"
    selected = directory.items[0].component
    scoped = method_directory({}, allowed_scope={(selected.code, selected.revision)})
    assert len(scoped.items) == 1 and scoped.items[0].component == selected
    assert before == {key: (entry.contract_sha256, entry.available_for_new_design) for key, entry in catalog().items()}
    assert {key: catalog()[key].contract_sha256 for key in HISTORICAL_DIGESTS} == HISTORICAL_DIGESTS
    assert method_presentations.presentation_for({"code": selected.code, "revision": 999}) is None
    assert method_presentations.presentation_for({"code": "research_descriptive_statistics", "revision": 1}) is None
    assert registered[("multivariate_linear_training", 3)] != registered[("multivariate_linear_training", 2)]


def test_directory_and_inspection_http_share_read_only_presentation(monkeypatch):
    """现有两个正式 API 返回相同说明，旧正文摘要和未启用制品状态保持不变。"""
    monkeypatch.delenv("MODARCHITECT_DATABASE_URL", raising=False)
    monkeypatch.delenv("MODARCHITECT_RUNTIME_PROFILES", raising=False)
    plan = json.loads((ROOT / "modarchitect/web/designer/system-study.json").read_bytes())["definition"]
    selected = {"code": "multivariate_linear_training", "revision": 3}
    model = catalog()[(selected["code"], selected["revision"])].definition
    plan["composition"]["nodes"][0]["component"] = selected
    for binding in plan["composition"]["nodes"][0]["bindings"]:
        port = next(port for port in model.inputs if port.code == binding["port"])
        external = next(value for value in plan["composition"]["inputs"] if value["code"] == binding["source"]["port"])
        external["data_type"] = port.data_type.model_dump(mode="json")
    before = identity_sha256(plan)
    headers = {"X-Modarchitect-Api-Key": "presentation-test"}
    with TestClient(create_app(api_key=headers["X-Modarchitect-Api-Key"])) as client:
        directory = client.get("/api/v1/model-center/research-methods").raise_for_status().json()
        method = next(item for item in directory["items"] if item["component"] == selected)
        inspected = client.post("/api/v1/research/definitions/inspect", headers=headers, json=plan).raise_for_status().json()
        checked = client.post("/designer/validate", json=plan).raise_for_status().json()["inspection"]
    assert method["presentation"] is not None
    assert inspected == checked and inspected["nodes"][0]["presentation"] == method["presentation"]
    assert method["execution"] == "design_only" and inspected["checks"]["execution"]["status"] == "not_checked"
    assert identity_sha256(plan) == before and "presentation" not in draft_file(plan)["definition"]
