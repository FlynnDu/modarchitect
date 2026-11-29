# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:31
# @Author  : Codex
# @File    : generate_adaptive_regression.py
"""从准确旧合同生成独立新修订，旧合同与制品保持不变。"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "modarchitect/contracts"


def read(path: Path):
    """读取仓库内准确JSON资源。"""
    return json.loads(path.read_bytes())


def write(path: Path, value) -> None:
    """生成稳定格式的可审查资源，不改历史文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def generate() -> None:
    """登记训练、预测和诊断新版本及已有准确模板的新增采用关系。"""
    definitions = []
    for raw in read(CONTRACTS / "sample-learning-components-v2.json"):
        if not raw["code"].startswith("multivariate_linear_"):
            continue
        row = deepcopy(raw)
        row["revision"] = 3
        row["summary"] = "保留实际采样身份，仅在训练成员中自动识别常量背景；预测复用封存特征。"
        row["limitations"] = ["全常量或剩余因子不满秩时拒绝训练。", "固定背景不代表无影响；预测背景改变需代表性数据重新训练。", "按日期留出只评价时间预测，不代表跨地块泛化。"]
        row["implementation"].update(module="components.adaptive_regression.component",
            source_sha256=sha256((ROOT / "components/adaptive_regression/component.py").read_bytes()).hexdigest())
        row["configuration"]["call_kwargs"] = {}
        row["native_parameters"] = [parameter for parameter in row["native_parameters"] if parameter["code"] != "algorithm"]
        row["configuration"]["new_design_compatible_revisions"] = [1, 2]
        row["configuration"]["constant_features"] = "training_constants_v1"
        execution = row["configuration"]["research_model"]["execution"]
        if execution.get("inference"):
            execution["inference"]["revision"] = 3
        for port in row["inputs"] + row["outputs"]:
            if port["data_type"]["semantic"] == "multivariate_linear_model":
                port["data_type"]["version"] = 3
        definitions.append(row)
        manifest = read(ROOT / ("components/sample_learning/manifests/%s.json" % row["code"]))
        manifest["component"]["revision"] = 3
        manifest["contract"].update(summary=row["summary"], limitations=row["limitations"], execution=execution)
        for port in manifest["contract"]["inputs"] + manifest["contract"]["outputs"]:
            if port["data_type"]["semantic"] == "multivariate_linear_model":
                port["data_type"]["version"] = 3
        # 制品摘要由实际构建验收回填；零值不得登记为可运行制品。
        path = ROOT / ("components/adaptive_regression/manifests/%s.json" % row["code"])
        manifest["artifact"]["manifest_digest"] = read(path)["artifact"]["manifest_digest"] if path.exists() else "sha256:" + "0" * 64
        write(path, manifest)
    diagnostic = deepcopy(read(CONTRACTS / "training-diagnostics-v1.json")[0])
    diagnostic["revision"] = 2
    diagnostic["configuration"]["research_model"]["request_schema"]["properties"]["training_component"]["properties"]["revision"]["maximum"] = 3
    diagnostic["implementation"].update(module="components.training_diagnostics.adaptive",
        source_sha256=sha256((ROOT / "components/training_diagnostics/adaptive.py").read_bytes()).hexdigest())
    diagnostic["configuration"]["supported_training_components"].append({"code": "multivariate_linear_training", "revision": 3})
    definitions.append(diagnostic)
    write(CONTRACTS / "adaptive-regression-components-v3.json", definitions)
    declaration = next(row for row in read(CONTRACTS / "sample-research-methods-v2.json") if row["component"]["code"] == "multivariate_linear_training")
    declaration["component"]["revision"] = 3
    declaration["name"] = "多变量线性回归（自动识别固定背景）"
    write(CONTRACTS / "adaptive-regression-methods-v3.json", [declaration])
    scopes = {**read(CONTRACTS / "study-template-extended-methods-v1.json"),
              **read(CONTRACTS / "study-template-fixed-sampling-v1.json")}
    selected = {}
    for name, scope in scopes.items():
        if {"code": "multivariate_linear_training", "revision": 2} in scope["methods"]:
            selected[name] = {**scope, "methods": [*scope["methods"], {"code": "multivariate_linear_training", "revision": 3}]}
    write(CONTRACTS / "study-template-adaptive-methods-v3.json", selected)


if __name__ == "__main__":
    generate()
